"""
PIR (Passive Infrared) sensor interface for SmartGate v2.
Handles motion detection with debouncing and callback support.
"""

import time
import threading
from typing import Callable, Optional
from dataclasses import dataclass
from enum import Enum

try:
    import Jetson.GPIO as GPIO
    JETSON_AVAILABLE = True
except ImportError:
    try:
        import RPi.GPIO as GPIO
        JETSON_AVAILABLE = True
    except ImportError:
        JETSON_AVAILABLE = False
        print("Warning: GPIO library not available. PIR sensor will run in simulation mode.")

from src.core.logger import get_logger

logger = get_logger(__name__)


class MotionState(Enum):
    """Motion detection states."""
    NO_MOTION = "no_motion"
    MOTION_DETECTED = "motion_detected"
    MOTION_ENDED = "motion_ended"


@dataclass
class PIRSensorConfig:
    """PIR sensor configuration."""
    pin: int
    debounce_time: float = 0.5
    pull_up_down: str = "PUD_DOWN"  # PUD_UP, PUD_DOWN, PUD_OFF
    edge_detection: str = "RISING"  # RISING, FALLING, BOTH


class PIRSensor:
    """
    PIR sensor interface with debouncing and callback support.
    
    Features:
    - Hardware debouncing
    - Motion start/end detection
    - Callback support for motion events
    - Thread-safe operation
    - Simulation mode for testing
    """
    
    def __init__(self, config: PIRSensorConfig, motion_callback: Optional[Callable] = None):
        self.config = config
        self.motion_callback = motion_callback
        self.logger = get_logger(f"{__name__}.{config.pin}")
        
        # State management
        self._motion_detected = False
        self._last_motion_time = 0.0
        self._debounce_timer = None
        self._lock = threading.Lock()
        self._running = False
        self._monitor_thread = None
        
        # GPIO setup
        self._gpio_available = JETSON_AVAILABLE
        if self._gpio_available:
            self._setup_gpio()
        else:
            self.logger.warning("Running in simulation mode - GPIO not available")
    
    def _setup_gpio(self):
        """Set up GPIO for PIR sensor."""
        try:
            # Set GPIO mode
            GPIO.setmode(GPIO.BOARD)
            
            # Configure pull up/down
            pud_map = {
                "PUD_UP": GPIO.PUD_UP,
                "PUD_DOWN": GPIO.PUD_DOWN,
                "PUD_OFF": GPIO.PUD_OFF
            }
            pud = pud_map.get(self.config.pull_up_down, GPIO.PUD_DOWN)
            
            # Set up pin as input
            GPIO.setup(self.config.pin, GPIO.IN, pull_up_down=pud)
            
            # Set up edge detection
            edge_map = {
                "RISING": GPIO.RISING,
                "FALLING": GPIO.FALLING,
                "BOTH": GPIO.BOTH
            }
            edge = edge_map.get(self.config.edge_detection, GPIO.RISING)
            
            # Add event detection
            GPIO.add_event_detect(
                self.config.pin,
                edge,
                callback=self._on_motion_detected,
                bouncetime=int(self.config.debounce_time * 1000)
            )
            
            self.logger.info(
                f"PIR sensor initialized on pin {self.config.pin}",
                debounce_time=self.config.debounce_time,
                pull_up_down=self.config.pull_up_down,
                edge_detection=self.config.edge_detection
            )
            
        except Exception as e:
            self.logger.error(f"Failed to setup GPIO for PIR sensor: {e}")
            self._gpio_available = False
    
    def start_monitoring(self):
        """Start motion monitoring."""
        with self._lock:
            if self._running:
                self.logger.warning("PIR sensor monitoring already running")
                return
            
            self._running = True
            
            if not self._gpio_available:
                # Start simulation thread
                self._monitor_thread = threading.Thread(
                    target=self._simulation_loop,
                    daemon=True
                )
                self._monitor_thread.start()
                self.logger.info("PIR sensor simulation started")
            else:
                self.logger.info("PIR sensor monitoring started")
    
    def stop_monitoring(self):
        """Stop motion monitoring."""
        with self._lock:
            if not self._running:
                return
            
            self._running = False
            
            if self._monitor_thread and self._monitor_thread.is_alive():
                self._monitor_thread.join(timeout=1.0)
            
            if self._gpio_available:
                try:
                    GPIO.remove_event_detect(self.config.pin)
                except Exception as e:
                    self.logger.error(f"Error removing event detection: {e}")
            
            self.logger.info("PIR sensor monitoring stopped")
    
    def _on_motion_detected(self, channel):
        """Handle motion detection event from GPIO."""
        if not self._running:
            return
        
        current_time = time.time()
        
        with self._lock:
            # Check if this is a new motion event (not within debounce time)
            if current_time - self._last_motion_time < self.config.debounce_time:
                return
            
            self._last_motion_time = current_time
            
            # Read current pin state
            try:
                pin_state = GPIO.input(self.config.pin)
                motion_detected = bool(pin_state)
            except Exception as e:
                self.logger.error(f"Error reading PIR sensor pin: {e}")
                return
        
        # Handle motion state change
        self._handle_motion_state_change(motion_detected)
    
    def _handle_motion_state_change(self, motion_detected: bool):
        """Handle motion state changes with proper callbacks."""
        with self._lock:
            if motion_detected and not self._motion_detected:
                # Motion started
                self._motion_detected = True
                self.logger.debug("Motion detected")
                
                if self.motion_callback:
                    try:
                        self.motion_callback(MotionState.MOTION_DETECTED)
                    except Exception as e:
                        self.logger.error(f"Error in motion callback: {e}")
                
                # Set timer for motion end detection
                if self._debounce_timer:
                    self._debounce_timer.cancel()
                
                self._debounce_timer = threading.Timer(
                    self.config.debounce_time,
                    self._check_motion_end
                )
                self._debounce_timer.start()
                
            elif not motion_detected and self._motion_detected:
                # Motion ended
                self._motion_detected = False
                self.logger.debug("Motion ended")
                
                if self.motion_callback:
                    try:
                        self.motion_callback(MotionState.MOTION_ENDED)
                    except Exception as e:
                        self.logger.error(f"Error in motion callback: {e}")
    
    def _check_motion_end(self):
        """Check if motion has ended after debounce period."""
        if not self._gpio_available or not self._running:
            return
        
        try:
            pin_state = GPIO.input(self.config.pin)
            if not bool(pin_state) and self._motion_detected:
                self._handle_motion_state_change(False)
        except Exception as e:
            self.logger.error(f"Error checking motion end: {e}")
    
    def _simulation_loop(self):
        """Simulation loop for testing without hardware."""
        import random
        
        self.logger.info("Starting PIR sensor simulation")
        
        while self._running:
            try:
                # Simulate random motion events
                if random.random() < 0.1:  # 10% chance of motion per cycle
                    self._handle_motion_state_change(True)
                    time.sleep(random.uniform(1, 5))  # Motion duration
                    self._handle_motion_state_change(False)
                
                time.sleep(0.1)  # Check every 100ms
                
            except Exception as e:
                self.logger.error(f"Error in simulation loop: {e}")
                time.sleep(1.0)
    
    def is_motion_detected(self) -> bool:
        """Check if motion is currently detected."""
        with self._lock:
            return self._motion_detected
    
    def get_pin_state(self) -> bool:
        """Get current pin state."""
        if not self._gpio_available:
            return self._motion_detected
        
        try:
            return bool(GPIO.input(self.config.pin))
        except Exception as e:
            self.logger.error(f"Error reading pin state: {e}")
            return False
    
    def cleanup(self):
        """Clean up resources."""
        self.stop_monitoring()
        
        if self._gpio_available:
            try:
                GPIO.cleanup(self.config.pin)
            except Exception as e:
                self.logger.error(f"Error cleaning up GPIO: {e}")
        
        self.logger.info("PIR sensor cleaned up")
    
    def __enter__(self):
        """Context manager entry."""
        self.start_monitoring()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.cleanup()


class PIRSensorManager:
    """Manages multiple PIR sensors."""
    
    def __init__(self):
        self.sensors: dict[str, PIRSensor] = {}
        self.logger = get_logger(__name__)
    
    def add_sensor(self, sensor_id: str, config: PIRSensorConfig, 
                   motion_callback: Optional[Callable] = None) -> PIRSensor:
        """Add a PIR sensor to the manager."""
        if sensor_id in self.sensors:
            self.logger.warning(f"Sensor {sensor_id} already exists, replacing")
        
        sensor = PIRSensor(config, motion_callback)
        self.sensors[sensor_id] = sensor
        
        self.logger.info(f"Added PIR sensor: {sensor_id}")
        return sensor
    
    def remove_sensor(self, sensor_id: str):
        """Remove a PIR sensor from the manager."""
        if sensor_id in self.sensors:
            self.sensors[sensor_id].cleanup()
            del self.sensors[sensor_id]
            self.logger.info(f"Removed PIR sensor: {sensor_id}")
    
    def start_all(self):
        """Start monitoring all sensors."""
        for sensor_id, sensor in self.sensors.items():
            sensor.start_monitoring()
        self.logger.info("Started all PIR sensors")
    
    def stop_all(self):
        """Stop monitoring all sensors."""
        for sensor_id, sensor in self.sensors.items():
            sensor.stop_monitoring()
        self.logger.info("Stopped all PIR sensors")
    
    def cleanup_all(self):
        """Clean up all sensors."""
        for sensor_id, sensor in self.sensors.items():
            sensor.cleanup()
        self.sensors.clear()
        self.logger.info("Cleaned up all PIR sensors")
    
    def get_sensor(self, sensor_id: str) -> Optional[PIRSensor]:
        """Get a specific sensor by ID."""
        return self.sensors.get(sensor_id)
    
    def is_motion_detected(self, sensor_id: str) -> bool:
        """Check if motion is detected on a specific sensor."""
        sensor = self.get_sensor(sensor_id)
        return sensor.is_motion_detected() if sensor else False
    
    def get_all_motion_status(self) -> dict[str, bool]:
        """Get motion status for all sensors."""
        return {
            sensor_id: sensor.is_motion_detected()
            for sensor_id, sensor in self.sensors.items()
        }
