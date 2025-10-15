"""
Authorization system for SmartGate v2.
Handles animal authorization rules and decision making.
"""

import time
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
import threading

from src.core.logger import get_logger
from src.ai.yolo_detector import Detection

logger = get_logger(__name__)


class AuthorizationAction(Enum):
    """Authorization actions."""
    OPEN = "open"
    CLOSE = "close"
    IGNORE = "ignore"


class AuthorizationResult(Enum):
    """Authorization results."""
    AUTHORIZED = "authorized"
    UNAUTHORIZED = "unauthorized"
    NO_DETECTION = "no_detection"
    CONFLICT = "conflict"


@dataclass
class AuthorizationRule:
    """Authorization rule configuration."""
    objects: List[str]
    action: AuthorizationAction
    priority: int
    cooldown_period: float = 0.0
    enabled: bool = True


@dataclass
class AuthorizationDecision:
    """Authorization decision result."""
    result: AuthorizationResult
    action: AuthorizationAction
    confidence: float
    matched_objects: List[str]
    matched_rule: Optional[AuthorizationRule]
    reasoning: str
    timestamp: float


class AuthorizationEngine:
    """
    Authorization engine for animal detection decisions.
    
    Features:
    - Rule-based authorization
    - Priority-based decision making
    - Cooldown periods
    - Conflict resolution
    - Decision logging
    """
    
    def __init__(self, rules: List[AuthorizationRule], default_action: AuthorizationAction = AuthorizationAction.CLOSE):
        self.rules = sorted(rules, key=lambda r: r.priority, reverse=True)  # Higher priority first
        self.default_action = default_action
        self.logger = get_logger(__name__)
        
        # Cooldown tracking
        self._cooldowns: Dict[str, float] = {}
        self._lock = threading.Lock()
        
        # Statistics
        self._decision_count = 0
        self._authorized_count = 0
        self._unauthorized_count = 0
    
    def authorize(self, detections: List[Detection], gate_id: str = "default") -> AuthorizationDecision:
        """
        Authorize based on detected objects.
        
        Args:
            detections: List of detected objects
            gate_id: Gate identifier for cooldown tracking
            
        Returns:
            AuthorizationDecision with result and reasoning
        """
        with self._lock:
            self._decision_count += 1
            
            # Handle no detections
            if not detections:
                return AuthorizationDecision(
                    result=AuthorizationResult.NO_DETECTION,
                    action=self.default_action,
                    confidence=0.0,
                    matched_objects=[],
                    matched_rule=None,
                    reasoning="No objects detected",
                    timestamp=time.time()
                )
            
            # Extract object classes
            detected_classes = [det.class_name for det in detections]
            self.logger.debug(f"Detected objects: {detected_classes}")
            
            # Find matching rules
            matching_rules = self._find_matching_rules(detected_classes)
            
            if not matching_rules:
                # No matching rules - use default action
                return AuthorizationDecision(
                    result=AuthorizationResult.UNAUTHORIZED,
                    action=self.default_action,
                    confidence=0.0,
                    matched_objects=detected_classes,
                    matched_rule=None,
                    reasoning=f"No matching rules for objects: {detected_classes}",
                    timestamp=time.time()
                )
            
            # Check for conflicts
            if len(matching_rules) > 1:
                return self._resolve_conflict(matching_rules, detected_classes)
            
            # Single matching rule
            rule = matching_rules[0]
            
            # Check cooldown
            if self._is_in_cooldown(rule, gate_id):
                return AuthorizationDecision(
                    result=AuthorizationResult.UNAUTHORIZED,
                    action=AuthorizationAction.IGNORE,
                    confidence=0.0,
                    matched_objects=detected_classes,
                    matched_rule=rule,
                    reasoning=f"Rule in cooldown period",
                    timestamp=time.time()
                )
            
            # Calculate confidence based on detection confidences
            confidence = self._calculate_confidence(detections, rule)
            
            # Set cooldown
            if rule.cooldown_period > 0:
                self._set_cooldown(rule, gate_id)
            
            # Determine result
            if rule.action == AuthorizationAction.OPEN:
                result = AuthorizationResult.AUTHORIZED
                self._authorized_count += 1
            else:
                result = AuthorizationResult.UNAUTHORIZED
                self._unauthorized_count += 1
            
            return AuthorizationDecision(
                result=result,
                action=rule.action,
                confidence=confidence,
                matched_objects=detected_classes,
                matched_rule=rule,
                reasoning=f"Matched rule: {rule.objects} -> {rule.action.value}",
                timestamp=time.time()
            )
    
    def _find_matching_rules(self, detected_classes: List[str]) -> List[AuthorizationRule]:
        """Find rules that match the detected objects."""
        matching_rules = []
        
        for rule in self.rules:
            if not rule.enabled:
                continue
            
            # Check if any detected object matches the rule
            if any(obj in detected_classes for obj in rule.objects):
                matching_rules.append(rule)
        
        return matching_rules
    
    def _resolve_conflict(self, matching_rules: List[AuthorizationRule], 
                         detected_classes: List[str]) -> AuthorizationDecision:
        """Resolve conflicts between multiple matching rules."""
        # Rules are already sorted by priority
        highest_priority_rule = matching_rules[0]
        
        # Check if all rules have the same action
        actions = [rule.action for rule in matching_rules]
        if len(set(actions)) == 1:
            # All rules have the same action - use highest priority
            action = actions[0]
            confidence = self._calculate_confidence_from_rules(matching_rules)
            
            return AuthorizationDecision(
                result=AuthorizationResult.AUTHORIZED if action == AuthorizationAction.OPEN else AuthorizationResult.UNAUTHORIZED,
                action=action,
                confidence=confidence,
                matched_objects=detected_classes,
                matched_rule=highest_priority_rule,
                reasoning=f"Multiple rules with same action, using highest priority: {highest_priority_rule.objects}",
                timestamp=time.time()
            )
        
        # Conflicting actions - use highest priority rule
        confidence = self._calculate_confidence_from_rules([highest_priority_rule])
        
        return AuthorizationDecision(
            result=AuthorizationResult.CONFLICT,
            action=highest_priority_rule.action,
            confidence=confidence,
            matched_objects=detected_classes,
            matched_rule=highest_priority_rule,
            reasoning=f"Conflicting rules, using highest priority: {highest_priority_rule.objects}",
            timestamp=time.time()
        )
    
    def _calculate_confidence(self, detections: List[Detection], rule: AuthorizationRule) -> float:
        """Calculate confidence based on detection confidences."""
        matching_detections = [
            det for det in detections 
            if det.class_name in rule.objects
        ]
        
        if not matching_detections:
            return 0.0
        
        # Use average confidence of matching detections
        return sum(det.confidence for det in matching_detections) / len(matching_detections)
    
    def _calculate_confidence_from_rules(self, rules: List[AuthorizationRule]) -> float:
        """Calculate confidence from multiple rules."""
        # Simple average for now - could be more sophisticated
        return 0.8  # Default confidence for rule-based decisions
    
    def _is_in_cooldown(self, rule: AuthorizationRule, gate_id: str) -> bool:
        """Check if a rule is in cooldown period."""
        if rule.cooldown_period <= 0:
            return False
        
        cooldown_key = f"{gate_id}:{id(rule)}"
        last_triggered = self._cooldowns.get(cooldown_key, 0)
        
        return time.time() - last_triggered < rule.cooldown_period
    
    def _set_cooldown(self, rule: AuthorizationRule, gate_id: str):
        """Set cooldown for a rule."""
        if rule.cooldown_period > 0:
            cooldown_key = f"{gate_id}:{id(rule)}"
            self._cooldowns[cooldown_key] = time.time()
    
    def add_rule(self, rule: AuthorizationRule):
        """Add a new authorization rule."""
        with self._lock:
            self.rules.append(rule)
            self.rules.sort(key=lambda r: r.priority, reverse=True)
            self.logger.info(f"Added authorization rule: {rule.objects} -> {rule.action.value}")
    
    def remove_rule(self, rule: AuthorizationRule):
        """Remove an authorization rule."""
        with self._lock:
            if rule in self.rules:
                self.rules.remove(rule)
                self.logger.info(f"Removed authorization rule: {rule.objects} -> {rule.action.value}")
    
    def update_rule(self, old_rule: AuthorizationRule, new_rule: AuthorizationRule):
        """Update an existing authorization rule."""
        with self._lock:
            if old_rule in self.rules:
                index = self.rules.index(old_rule)
                self.rules[index] = new_rule
                self.rules.sort(key=lambda r: r.priority, reverse=True)
                self.logger.info(f"Updated authorization rule: {new_rule.objects} -> {new_rule.action.value}")
    
    def get_rules(self) -> List[AuthorizationRule]:
        """Get all authorization rules."""
        with self._lock:
            return self.rules.copy()
    
    def get_statistics(self) -> Dict[str, int]:
        """Get authorization statistics."""
        with self._lock:
            return {
                "total_decisions": self._decision_count,
                "authorized": self._authorized_count,
                "unauthorized": self._unauthorized_count,
                "active_rules": len([r for r in self.rules if r.enabled])
            }
    
    def clear_cooldowns(self):
        """Clear all cooldowns."""
        with self._lock:
            self._cooldowns.clear()
            self.logger.info("Cleared all authorization cooldowns")
    
    def get_cooldown_status(self, gate_id: str) -> Dict[str, float]:
        """Get cooldown status for a gate."""
        with self._lock:
            gate_cooldowns = {}
            current_time = time.time()
            
            for cooldown_key, last_triggered in self._cooldowns.items():
                if cooldown_key.startswith(f"{gate_id}:"):
                    rule_id = cooldown_key.split(":", 1)[1]
                    remaining = max(0, self._get_rule_cooldown_period(rule_id) - (current_time - last_triggered))
                    if remaining > 0:
                        gate_cooldowns[rule_id] = remaining
            
            return gate_cooldowns
    
    def _get_rule_cooldown_period(self, rule_id: str) -> float:
        """Get cooldown period for a rule by ID."""
        for rule in self.rules:
            if str(id(rule)) == rule_id:
                return rule.cooldown_period
        return 0.0


class AuthorizationManager:
    """Manages authorization engines for multiple gates."""
    
    def __init__(self):
        self.engines: Dict[str, AuthorizationEngine] = {}
        self.logger = get_logger(__name__)
    
    def add_engine(self, gate_id: str, rules: List[AuthorizationRule], 
                   default_action: AuthorizationAction = AuthorizationAction.CLOSE) -> AuthorizationEngine:
        """Add an authorization engine for a gate."""
        if gate_id in self.engines:
            self.logger.warning(f"Authorization engine for gate {gate_id} already exists, replacing")
        
        engine = AuthorizationEngine(rules, default_action)
        self.engines[gate_id] = engine
        
        self.logger.info(f"Added authorization engine for gate: {gate_id}")
        return engine
    
    def remove_engine(self, gate_id: str):
        """Remove an authorization engine for a gate."""
        if gate_id in self.engines:
            del self.engines[gate_id]
            self.logger.info(f"Removed authorization engine for gate: {gate_id}")
    
    def authorize(self, gate_id: str, detections: List[Detection]) -> Optional[AuthorizationDecision]:
        """Authorize detections for a specific gate."""
        engine = self.engines.get(gate_id)
        if engine:
            return engine.authorize(detections, gate_id)
        else:
            self.logger.error(f"No authorization engine found for gate: {gate_id}")
            return None
    
    def get_engine(self, gate_id: str) -> Optional[AuthorizationEngine]:
        """Get authorization engine for a specific gate."""
        return self.engines.get(gate_id)
    
    def get_all_statistics(self) -> Dict[str, Dict[str, int]]:
        """Get statistics for all authorization engines."""
        return {
            gate_id: engine.get_statistics()
            for gate_id, engine in self.engines.items()
        }
    
    def clear_all_cooldowns(self):
        """Clear cooldowns for all engines."""
        for engine in self.engines.values():
            engine.clear_cooldowns()
        self.logger.info("Cleared all authorization cooldowns")
