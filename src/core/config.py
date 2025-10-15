"""
Configuration management for SmartGate v2.
Handles loading and validation of configuration files.
"""

import json
import os
from typing import Dict, Any, List, Optional
from dataclasses import dataclass
from pathlib import Path


@dataclass
class ModelConfig:
    """Model configuration settings."""
    path: str
    classes: str
    confidence: float
    input_size: List[int]
    tensorrt_precision: str


@dataclass
class PIRSensorConfig:
    """PIR sensor configuration."""
    pin: int
    debounce_time: float


@dataclass
class CameraConfig:
    """Camera configuration."""
    id: str
    name: str
    device_id: int
    resolution: List[int]
    fps: int


@dataclass
class GateControlConfig:
    """Gate control configuration."""
    open_pin: int
    close_pin: int
    stop_pin: int
    open_sensor_pin: int
    close_sensor_pin: int
    open_duration: float
    close_duration: float


@dataclass
class GateConfig:
    """Complete gate configuration."""
    id: str
    name: str
    location: str
    enabled: bool
    pir_sensor: PIRSensorConfig
    cameras: List[CameraConfig]
    gate_control: GateControlConfig


@dataclass
class AuthorizationRule:
    """Authorization rule configuration."""
    objects: List[str]
    action: str
    priority: int


@dataclass
class AuthorizationConfig:
    """Authorization system configuration."""
    rules: List[AuthorizationRule]
    default_action: str
    cooldown_period: float


@dataclass
class MQTTConfig:
    """MQTT configuration."""
    broker_host: str
    broker_port: int
    username: str
    password: str
    client_id: str
    topics: Dict[str, str]


@dataclass
class WebServerConfig:
    """Web server configuration."""
    host: str
    port: int
    cors_origins: List[str]
    static_files: str
    templates: str


@dataclass
class NetworkConfig:
    """Network configuration."""
    mqtt: MQTTConfig
    web_server: WebServerConfig
    reverse_proxy: Dict[str, Any]


@dataclass
class DatabaseConfig:
    """Database configuration."""
    type: str
    path: str
    backup_interval: int
    retention_days: int


@dataclass
class LoggingConfig:
    """Logging configuration."""
    level: str
    file: str
    max_size: str
    backup_count: int
    format: str


@dataclass
class PerformanceConfig:
    """Performance configuration."""
    max_fps: int
    detection_interval: float
    frame_skip: int
    gpu_memory_fraction: float
    cpu_cores: int


@dataclass
class SystemConfig:
    """System configuration."""
    name: str
    version: str
    debug: bool
    log_level: str


@dataclass
class SmartGateConfig:
    """Complete SmartGate configuration."""
    system: SystemConfig
    model: ModelConfig
    gates: List[GateConfig]
    authorization: AuthorizationConfig
    network: NetworkConfig
    database: DatabaseConfig
    logging: LoggingConfig
    performance: PerformanceConfig


class ConfigManager:
    """Manages configuration loading and validation."""
    
    def __init__(self, config_path: str = "config/config.json"):
        self.config_path = Path(config_path)
        self.config: Optional[SmartGateConfig] = None
        
    def load_config(self) -> SmartGateConfig:
        """Load configuration from file."""
        if not self.config_path.exists():
            raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
            
        with open(self.config_path, 'r') as f:
            config_data = json.load(f)
            
        self.config = self._parse_config(config_data)
        return self.config
    
    def _parse_config(self, data: Dict[str, Any]) -> SmartGateConfig:
        """Parse configuration data into dataclasses."""
        # Parse system config
        system = SystemConfig(**data['system'])
        
        # Parse model config
        model = ModelConfig(**data['model'])
        
        # Parse gates config
        gates = []
        for gate_data in data['gates']:
            pir_sensor = PIRSensorConfig(**gate_data['pir_sensor'])
            cameras = [CameraConfig(**cam) for cam in gate_data['cameras']]
            gate_control = GateControlConfig(**gate_data['gate_control'])
            
            gate = GateConfig(
                id=gate_data['id'],
                name=gate_data['name'],
                location=gate_data['location'],
                enabled=gate_data['enabled'],
                pir_sensor=pir_sensor,
                cameras=cameras,
                gate_control=gate_control
            )
            gates.append(gate)
        
        # Parse authorization config
        auth_rules = [AuthorizationRule(**rule) for rule in data['authorization']['rules']]
        authorization = AuthorizationConfig(
            rules=auth_rules,
            default_action=data['authorization']['default_action'],
            cooldown_period=data['authorization']['cooldown_period']
        )
        
        # Parse network config
        mqtt = MQTTConfig(**data['network']['mqtt'])
        web_server = WebServerConfig(**data['network']['web_server'])
        network = NetworkConfig(
            mqtt=mqtt,
            web_server=web_server,
            reverse_proxy=data['network']['reverse_proxy']
        )
        
        # Parse other configs
        database = DatabaseConfig(**data['database'])
        logging = LoggingConfig(**data['logging'])
        performance = PerformanceConfig(**data['performance'])
        
        return SmartGateConfig(
            system=system,
            model=model,
            gates=gates,
            authorization=authorization,
            network=network,
            database=database,
            logging=logging,
            performance=performance
        )
    
    def get_gate_config(self, gate_id: str) -> Optional[GateConfig]:
        """Get configuration for a specific gate."""
        if not self.config:
            return None
            
        for gate in self.config.gates:
            if gate.id == gate_id:
                return gate
        return None
    
    def get_enabled_gates(self) -> List[GateConfig]:
        """Get list of enabled gates."""
        if not self.config:
            return []
            
        return [gate for gate in self.config.gates if gate.enabled]
    
    def validate_config(self) -> List[str]:
        """Validate configuration and return list of errors."""
        errors = []
        
        if not self.config:
            errors.append("Configuration not loaded")
            return errors
        
        # Validate model files exist
        if not Path(self.config.model.path).exists():
            errors.append(f"Model file not found: {self.config.model.path}")
            
        if not Path(self.config.model.classes).exists():
            errors.append(f"Classes file not found: {self.config.model.classes}")
        
        # Validate gate configurations
        for gate in self.config.gates:
            if not gate.enabled:
                continue
                
            # Check for duplicate gate IDs
            gate_ids = [g.id for g in self.config.gates]
            if gate_ids.count(gate.id) > 1:
                errors.append(f"Duplicate gate ID: {gate.id}")
            
            # Check for duplicate camera IDs
            camera_ids = [cam.id for cam in gate.cameras]
            if len(camera_ids) != len(set(camera_ids)):
                errors.append(f"Duplicate camera IDs in gate {gate.id}")
        
        return errors
    
    def save_config(self, config: SmartGateConfig, path: Optional[str] = None) -> None:
        """Save configuration to file."""
        save_path = Path(path) if path else self.config_path
        
        # Convert dataclasses back to dict
        config_dict = self._config_to_dict(config)
        
        with open(save_path, 'w') as f:
            json.dump(config_dict, f, indent=4)
    
    def _config_to_dict(self, config: SmartGateConfig) -> Dict[str, Any]:
        """Convert configuration dataclass to dictionary."""
        # This is a simplified version - in practice, you'd want a more robust conversion
        import dataclasses
        return dataclasses.asdict(config)


# Global config manager instance
config_manager = ConfigManager()
