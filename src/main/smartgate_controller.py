"""
Main SmartGate controller for Jetson Orin Nano.
Coordinates all system components and manages the detection pipeline.
"""

import time
import threading
import signal
import sys
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass
from enum import Enum
import numpy as np

from src.core.config import SmartGateConfig, ConfigManager
from src.core.logger import get_logger, setup_logging
from src.core.authorization import AuthorizationManager, AuthorizationDecision, AuthorizationAction
from src.hardware.pir_sensor import PIRSensorManager, PIRSensorConfig, MotionState
from src.hardware.camera_stream import CameraManager, CameraConfig
from src.hardware.gate_control import GateManager, GateControlConfig, GateState
from src.ai.yolo_detector import DetectionManager, ModelConfig, Detection

logger = get_logger(__name__)


class SystemState(Enum):
    """System states."""
    INITIALIZING = "initializing"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    ERROR = "error"


@dataclass
class GateSystem:
    """Complete gate system configuration."""
    gate_id: str
    pir_sensor: PIRSensorConfig
    cameras: List[CameraConfig]
    gate_control: GateControlConfig
    model_config: ModelConfig


class SmartGateController:
    """
    Main controller for SmartGate v2 system.
    
    Features:
    - Multi-gate management
    - Motion detection pipeline
    - Real-time object detection
    - Authorization-based gate control
    - System monitoring and health checks
    """
    
    def __init__(self, config_path: str = "config/config.json"):
        self.config_manager = ConfigManager(config_path)
        self.config: Optional[SmartGateConfig] = None
        
        # Component managers
        self.pir_manager = PIRSensorManager()
        self.camera_manager = CameraManager()
        self.gate_manager = GateManager()
        self.detection_manager = DetectionManager()
        self.auth_manager = AuthorizationManager()
        
        # System state
        self._state = SystemState.INITIALIZING
        self._running = False
        self._lock = threading.Lock()
        
        # Gate systems
        self.gate_systems: Dict[str, GateSystem] = {}
        
        # Detection pipeline
        self._detection_threads: Dict[str, threading.Thread] = {}
        self._detection_running = False
        
        # Statistics
        self._start_time = 0.0
        self._total_detections = 0
        self._total_authorizations = 0
        
        # Callbacks
        self._system_callbacks: List[Callable] = []
        self._detection_callbacks: List[Callable] = []
    
    def initialize(self) -> bool:
        """Initialize the SmartGate system."""
        try:
            logger.info("Initializing SmartGate v2 system...")
            
            # Load configuration
            self.config = self.config_manager.load_config()
            
            # Validate configuration
            errors = self.config_manager.validate_config()
            if errors:
                logger.error(f"Configuration validation failed: {errors}")
                return False
            
            # Setup logging
            setup_logging(self.config.logging.__dict__)
            logger.info("Logging system initialized")
            
            # Initialize components
            self._initialize_components()
            
            # Setup gate systems
            self._setup_gate_systems()
            
            # Initialize authorization engines
            self._initialize_authorization()
            
            self._state = SystemState.RUNNING
            logger.info("SmartGate v2 system initialized successfully")
            
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize SmartGate system: {e}")
            self._state = SystemState.ERROR
            return False
    
    def _initialize_components(self):
        """Initialize hardware and AI components."""
        # Initialize detection model
        model_config = ModelConfig(
            engine_path=self.config.model.path,
            classes_path=self.config.model.classes,
            confidence_threshold=self.config.model.confidence,
            nms_threshold=0.4,
            input_size=tuple(self.config.model.input_size),
            max_detections=100
        )
        
        self.detection_manager.add_detector("main", model_config)
        logger.info("Detection model initialized")
    
    def _setup_gate_systems(self):
        """Setup individual gate systems."""
        for gate_config in self.config.gates:
            if not gate_config.enabled:
                continue
            
            gate_id = gate_config.id
            
            # Create PIR sensor
            pir_config = PIRSensorConfig(
                pin=gate_config.pir_sensor.pin,
                debounce_time=gate_config.pir_sensor.debounce_time
            )
            
            # Create camera configs
            camera_configs = [
                CameraConfig(
                    id=cam.id,
                    name=cam.name,
                    device_id=cam.device_id,
                    resolution=cam.resolution,
                    fps=cam.fps,
                    camera_type=getattr(cam, 'camera_type', 'usb'),
                    sensor_id=getattr(cam, 'sensor_id', 0),
                    capture_width=getattr(cam, 'capture_width', cam.resolution[0]),
                    capture_height=getattr(cam, 'capture_height', cam.resolution[1]),
                    display_width=getattr(cam, 'display_width', cam.resolution[0]),
                    display_height=getattr(cam, 'display_height', cam.resolution[1]),
                    framerate=getattr(cam, 'framerate', cam.fps)
                )
                for cam in gate_config.cameras
            ]
            
            # Create gate control config
            gate_control_config = GateControlConfig(
                open_pin=gate_config.gate_control.open_pin,
                close_pin=gate_config.gate_control.close_pin,
                stop_pin=gate_config.gate_control.stop_pin,
                open_sensor_pin=gate_config.gate_control.open_sensor_pin,
                close_sensor_pin=gate_config.gate_control.close_sensor_pin,
                open_duration=gate_config.gate_control.open_duration,
                close_duration=gate_config.gate_control.close_duration
            )
            
            # Create gate system
            gate_system = GateSystem(
                gate_id=gate_id,
                pir_sensor=pir_config,
                cameras=camera_configs,
                gate_control=gate_control_config,
                model_config=ModelConfig(
                    engine_path=self.config.model.path,
                    classes_path=self.config.model.classes,
                    confidence_threshold=self.config.model.confidence,
                    nms_threshold=0.4,
                    input_size=tuple(self.config.model.input_size),
                    max_detections=100
                )
            )
            
            self.gate_systems[gate_id] = gate_system
            
            # Add components to managers
            self.pir_manager.add_sensor(gate_id, pir_config, self._on_motion_detected)
            
            for camera_config in camera_configs:
                self.camera_manager.add_camera(camera_config)
            
            self.gate_manager.add_gate(gate_id, gate_control_config, self._on_gate_state_changed)
            
            logger.info(f"Setup gate system: {gate_id}")
    
    def _initialize_authorization(self):
        """Initialize authorization engines for each gate."""
        from src.core.authorization import AuthorizationRule
        
        for gate_id in self.gate_systems.keys():
            # Convert config rules to authorization rules
            auth_rules = []
            for rule_config in self.config.authorization.rules:
                auth_rule = AuthorizationRule(
                    objects=rule_config.objects,
                    action=AuthorizationAction(rule_config.action.upper()),
                    priority=rule_config.priority,
                    cooldown_period=self.config.authorization.cooldown_period
                )
                auth_rules.append(auth_rule)
            
            default_action = AuthorizationAction(self.config.authorization.default_action.upper())
            self.auth_manager.add_engine(gate_id, auth_rules, default_action)
            
            logger.info(f"Initialized authorization engine for gate: {gate_id}")
    
    def start(self) -> bool:
        """Start the SmartGate system."""
        with self._lock:
            if self._running:
                logger.warning("SmartGate system is already running")
                return True
            
            if self._state != SystemState.RUNNING:
                logger.error("System not in running state")
                return False
            
            try:
                logger.info("Starting SmartGate system...")
                
                # Start PIR sensors
                self.pir_manager.start_all()
                
                # Start cameras
                self.camera_manager.start_all()
                
                # Start detection pipeline
                self._start_detection_pipeline()
                
                self._running = True
                self._start_time = time.time()
                
                logger.info("SmartGate system started successfully")
                return True
                
            except Exception as e:
                logger.error(f"Failed to start SmartGate system: {e}")
                self._state = SystemState.ERROR
                return False
    
    def stop(self):
        """Stop the SmartGate system."""
        with self._lock:
            if not self._running:
                return
            
            logger.info("Stopping SmartGate system...")
            self._running = False
            self._state = SystemState.STOPPING
            
            # Stop detection pipeline
            self._stop_detection_pipeline()
            
            # Stop cameras
            self.camera_manager.stop_all()
            
            # Stop PIR sensors
            self.pir_manager.stop_all()
            
            self._state = SystemState.STOPPED
            logger.info("SmartGate system stopped")
    
    def _start_detection_pipeline(self):
        """Start the detection pipeline for all gates."""
        self._detection_running = True
        
        for gate_id in self.gate_systems.keys():
            thread = threading.Thread(
                target=self._detection_loop,
                args=(gate_id,),
                daemon=True
            )
            thread.start()
            self._detection_threads[gate_id] = thread
        
        logger.info("Detection pipeline started")
    
    def _stop_detection_pipeline(self):
        """Stop the detection pipeline."""
        self._detection_running = False
        
        # Wait for detection threads to finish
        for gate_id, thread in self._detection_threads.items():
            if thread.is_alive():
                thread.join(timeout=2.0)
        
        self._detection_threads.clear()
        logger.info("Detection pipeline stopped")
    
    def _detection_loop(self, gate_id: str):
        """Main detection loop for a specific gate."""
        logger.debug(f"Starting detection loop for gate: {gate_id}")
        
        while self._detection_running:
            try:
                # Check for motion
                if not self.pir_manager.is_motion_detected(gate_id):
                    time.sleep(0.1)
                    continue
                
                # Get latest frames from gate cameras
                gate_system = self.gate_systems[gate_id]
                frames = []
                
                for camera_config in gate_system.cameras:
                    frame = self.camera_manager.get_latest_frame(camera_config.id)
                    if frame is not None:
                        frames.append((camera_config.id, frame))
                
                if not frames:
                    time.sleep(0.1)
                    continue
                
                # Process frames with detection
                all_detections = []
                for camera_id, frame in frames:
                    detections = self.detection_manager.detect("main", frame)
                    all_detections.extend(detections)
                    
                    # Notify detection callbacks
                    for callback in self._detection_callbacks:
                        try:
                            callback(gate_id, camera_id, frame, detections)
                        except Exception as e:
                            logger.error(f"Error in detection callback: {e}")
                
                # Make authorization decision
                if all_detections:
                    decision = self.auth_manager.authorize(gate_id, all_detections)
                    if decision:
                        self._handle_authorization_decision(gate_id, decision)
                        self._total_authorizations += 1
                
                self._total_detections += 1
                
                # Control frame rate
                time.sleep(1.0 / self.config.performance.max_fps)
                
            except Exception as e:
                logger.error(f"Error in detection loop for gate {gate_id}: {e}")
                time.sleep(1.0)
        
        logger.debug(f"Detection loop ended for gate: {gate_id}")
    
    def _handle_authorization_decision(self, gate_id: str, decision: AuthorizationDecision):
        """Handle authorization decision for a gate."""
        logger.info(
            f"Authorization decision for gate {gate_id}: {decision.result.value} -> {decision.action.value}",
            confidence=decision.confidence,
            objects=decision.matched_objects,
            reasoning=decision.reasoning
        )
        
        # Execute gate action
        if decision.action == AuthorizationAction.OPEN:
            self.gate_manager.open_gate(gate_id)
        elif decision.action == AuthorizationAction.CLOSE:
            self.gate_manager.close_gate(gate_id)
        # IGNORE action does nothing
    
    def _on_motion_detected(self, motion_state: MotionState):
        """Handle motion detection events."""
        logger.debug(f"Motion state changed: {motion_state.value}")
        
        # Notify system callbacks
        for callback in self._system_callbacks:
            try:
                callback("motion", motion_state.value)
            except Exception as e:
                logger.error(f"Error in system callback: {e}")
    
    def _on_gate_state_changed(self, gate_state: GateState):
        """Handle gate state changes."""
        logger.debug(f"Gate state changed: {gate_state.value}")
        
        # Notify system callbacks
        for callback in self._system_callbacks:
            try:
                callback("gate_state", gate_state.value)
            except Exception as e:
                logger.error(f"Error in system callback: {e}")
    
    def add_system_callback(self, callback: Callable):
        """Add a system event callback."""
        self._system_callbacks.append(callback)
    
    def add_detection_callback(self, callback: Callable):
        """Add a detection event callback."""
        self._detection_callbacks.append(callback)
    
    def get_system_status(self) -> Dict:
        """Get comprehensive system status."""
        uptime = time.time() - self._start_time if self._start_time > 0 else 0
        
        return {
            "state": self._state.value,
            "running": self._running,
            "uptime": uptime,
            "gates": {
                gate_id: {
                    "motion_detected": self.pir_manager.is_motion_detected(gate_id),
                    "gate_state": self.gate_manager.get_gate_state(gate_id).value if self.gate_manager.get_gate_state(gate_id) else None,
                    "cameras": {
                        cam.id: {
                            "running": self.camera_manager.get_camera(cam.id).is_running() if self.camera_manager.get_camera(cam.id) else False,
                            "fps": self.camera_manager.get_camera(cam.id).get_fps() if self.camera_manager.get_camera(cam.id) else 0
                        }
                        for cam in self.gate_systems[gate_id].cameras
                    }
                }
                for gate_id in self.gate_systems.keys()
            },
            "statistics": {
                "total_detections": self._total_detections,
                "total_authorizations": self._total_authorizations,
                "detection_fps": self._total_detections / max(uptime, 1)
            },
            "authorization": self.auth_manager.get_all_statistics()
        }
    
    def manual_gate_control(self, gate_id: str, action: str) -> bool:
        """Manually control a gate."""
        if action == "open":
            return self.gate_manager.open_gate(gate_id)
        elif action == "close":
            return self.gate_manager.close_gate(gate_id)
        elif action == "stop":
            return self.gate_manager.stop_gate(gate_id)
        else:
            logger.error(f"Invalid gate action: {action}")
            return False
    
    def cleanup(self):
        """Clean up all system resources."""
        logger.info("Cleaning up SmartGate system...")
        
        self.stop()
        
        # Cleanup all managers
        self.pir_manager.cleanup_all()
        self.camera_manager.cleanup_all()
        self.gate_manager.cleanup_all()
        self.detection_manager.cleanup_all()
        
        logger.info("SmartGate system cleanup completed")


def signal_handler(sig, frame):
    """Handle keyboard interrupt signal."""
    logger.info("Received interrupt signal, shutting down...")
    if 'controller' in globals():
        controller.cleanup()
    sys.exit(0)


def main():
    """Main entry point for SmartGate v2."""
    global controller
    
    # Set up signal handler
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Create and initialize controller
        controller = SmartGateController()
        
        if not controller.initialize():
            logger.error("Failed to initialize SmartGate system")
            return 1
        
        # Start the system
        if not controller.start():
            logger.error("Failed to start SmartGate system")
            return 1
        
        # Keep the main thread alive
        logger.info("SmartGate v2 system is running. Press Ctrl+C to exit.")
        
        while controller._running:
            time.sleep(1)
            
            # Log system status periodically
            if int(time.time()) % 60 == 0:  # Every minute
                status = controller.get_system_status()
                logger.info(f"System status: {status['state']}, Uptime: {status['uptime']:.1f}s")
        
        return 0
        
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
        return 0
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        return 1
    finally:
        if 'controller' in globals():
            controller.cleanup()


if __name__ == "__main__":
    sys.exit(main())
