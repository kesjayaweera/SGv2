"""
Gate control system for SmartGate v2.
Handles motor control, position sensing, and safety features.
"""

import time
import threading
from typing import Optional, Callable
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
        print("Warning: GPIO library not available. Gate control will run in simulation mode.")

from src.core.logger import get_logger

logger = get_logger(__name__)


class GateState(Enum):
    """Gate states."""
    CLOSED = "closed"
    OPENING = "opening"
    OPEN = "open"
    CLOSING = "closing"
    STOPPED = "stopped"
    ERROR = "error"


class GateCommand(Enum):
    """Gate commands."""
    OPEN = "open"
    CLOSE = "close"
    STOP = "stop"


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
    safety_timeout: float = 30.0
    motor_delay: float = 0.1


class GateController:
    """
    Gate controller with motor control and position sensing.
    
    Features:
    - Motor control (open/close/stop)
    - Position sensing with Hall effect sensors
    - Safety timeouts
    - State management
    - Callback support for state changes
    """
    
    def __init__(self, config: GateControlConfig, state_callback: Optional[Callable] = None):
        self.config = config
        self.state_callback = state_callback
        self.logger = get_logger(f"{__name__}.{config.open_pin}")
        
        # State management
        self._state = GateState.CLOSED
        self._lock = threading.Lock()
        self._gpio_available = JETSON_AVAILABLE
        
        # Motor control
        self._motor_active = False
        self._motor_thread: Optional[threading.Thread] = None
        self._motor_stop_event = threading.Event()
        
        # Safety
        self._safety_timer: Optional[threading.Timer] = None
        self._last_command_time = 0.0
        
        # Initialize GPIO
        if self._gpio_available:
            self._setup_gpio()
        else:
            self.logger.warning("Running in simulation mode - GPIO not available")
    
    def _setup_gpio(self):
        """Set up GPIO pins for gate control."""
        try:
            # Set GPIO mode
            GPIO.setmode(GPIO.BOARD)
            
            # Configure motor control pins as outputs
            GPIO.setup(self.config.open_pin, GPIO.OUT, initial=GPIO.LOW)
            GPIO.setup(self.config.close_pin, GPIO.OUT, initial=GPIO.LOW)
            GPIO.setup(self.config.stop_pin, GPIO.OUT, initial=GPIO.LOW)
            
            # Configure sensor pins as inputs with pull-up
            GPIO.setup(self.config.open_sensor_pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            GPIO.setup(self.config.close_sensor_pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            
            self.logger.info(
                f"Gate control GPIO initialized",
                open_pin=self.config.open_pin,
                close_pin=self.config.close_pin,
                stop_pin=self.config.stop_pin,
                open_sensor=self.config.open_sensor_pin,
                close_sensor=self.config.close_sensor_pin
            )
            
        except Exception as e:
            self.logger.error(f"Failed to setup GPIO for gate control: {e}")
            self._gpio_available = False
    
    def open_gate(self) -> bool:
        """Open the gate."""
        with self._lock:
            if self._state in [GateState.OPENING, GateState.OPEN]:
                self.logger.warning("Gate is already open or opening")
                return True
            
            if self._state == GateState.ERROR:
                self.logger.error("Cannot open gate - gate is in error state")
                return False
            
            self.logger.info("Opening gate")
            return self._execute_command(GateCommand.OPEN)
    
    def close_gate(self) -> bool:
        """Close the gate."""
        with self._lock:
            if self._state in [GateState.CLOSING, GateState.CLOSED]:
                self.logger.warning("Gate is already closed or closing")
                return True
            
            if self._state == GateState.ERROR:
                self.logger.error("Cannot close gate - gate is in error state")
                return False
            
            self.logger.info("Closing gate")
            return self._execute_command(GateCommand.CLOSE)
    
    def stop_gate(self) -> bool:
        """Stop the gate."""
        with self._lock:
            if self._state in [GateState.CLOSED, GateState.OPEN, GateState.STOPPED]:
                self.logger.warning("Gate is not moving")
                return True
            
            self.logger.info("Stopping gate")
            return self._execute_command(GateCommand.STOP)
    
    def _execute_command(self, command: GateCommand) -> bool:
        """Execute a gate command."""
        try:
            # Stop any existing motor operation
            self._stop_motor()
            
            # Cancel safety timer
            if self._safety_timer:
                self._safety_timer.cancel()
            
            # Update state
            if command == GateCommand.OPEN:
                self._state = GateState.OPENING
            elif command == GateCommand.CLOSE:
                self._state = GateState.CLOSING
            elif command == GateCommand.STOP:
                self._state = GateState.STOPPED
            
            # Notify state change
            self._notify_state_change()
            
            # Execute command
            if command == GateCommand.OPEN:
                return self._start_opening()
            elif command == GateCommand.CLOSE:
                return self._start_closing()
            elif command == GateCommand.STOP:
                return self._stop_motor()
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error executing command {command}: {e}")
            self._set_error_state()
            return False
    
    def _start_opening(self) -> bool:
        """Start opening the gate."""
        if not self._gpio_available:
            return self._simulate_motor_operation(GateState.OPENING, self.config.open_duration)
        
        try:
            # Activate open motor
            GPIO.output(self.config.open_pin, GPIO.HIGH)
            time.sleep(self.config.motor_delay)
            GPIO.output(self.config.close_pin, GPIO.LOW)
            GPIO.output(self.config.stop_pin, GPIO.LOW)
            
            # Start motor monitoring thread
            self._motor_stop_event.clear()
            self._motor_thread = threading.Thread(target=self._monitor_opening, daemon=True)
            self._motor_thread.start()
            
            # Set safety timer
            self._safety_timer = threading.Timer(
                self.config.safety_timeout,
                self._safety_timeout_callback
            )
            self._safety_timer.start()
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error starting gate opening: {e}")
            self._set_error_state()
            return False
    
    def _start_closing(self) -> bool:
        """Start closing the gate."""
        if not self._gpio_available:
            return self._simulate_motor_operation(GateState.CLOSING, self.config.close_duration)
        
        try:
            # Activate close motor
            GPIO.output(self.config.close_pin, GPIO.HIGH)
            time.sleep(self.config.motor_delay)
            GPIO.output(self.config.open_pin, GPIO.LOW)
            GPIO.output(self.config.stop_pin, GPIO.LOW)
            
            # Start motor monitoring thread
            self._motor_stop_event.clear()
            self._motor_thread = threading.Thread(target=self._monitor_closing, daemon=True)
            self._motor_thread.start()
            
            # Set safety timer
            self._safety_timer = threading.Timer(
                self.config.safety_timeout,
                self._safety_timeout_callback
            )
            self._safety_timer.start()
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error starting gate closing: {e}")
            self._set_error_state()
            return False
    
    def _monitor_opening(self):
        """Monitor gate opening process."""
        self.logger.debug("Monitoring gate opening")
        
        while not self._motor_stop_event.is_set():
            try:
                # Check if gate is fully open
                if self._is_fully_open():
                    self.logger.info("Gate fully open")
                    self._stop_motor()
                    with self._lock:
                        self._state = GateState.OPEN
                    self._notify_state_change()
                    break
                
                time.sleep(0.1)
                
            except Exception as e:
                self.logger.error(f"Error monitoring gate opening: {e}")
                self._set_error_state()
                break
    
    def _monitor_closing(self):
        """Monitor gate closing process."""
        self.logger.debug("Monitoring gate closing")
        
        while not self._motor_stop_event.is_set():
            try:
                # Check if gate is fully closed
                if self._is_fully_closed():
                    self.logger.info("Gate fully closed")
                    self._stop_motor()
                    with self._lock:
                        self._state = GateState.CLOSED
                    self._notify_state_change()
                    break
                
                time.sleep(0.1)
                
            except Exception as e:
                self.logger.error(f"Error monitoring gate closing: {e}")
                self._set_error_state()
                break
    
    def _stop_motor(self) -> bool:
        """Stop the motor."""
        try:
            # Signal motor thread to stop
            self._motor_stop_event.set()
            
            if self._gpio_available:
                # Stop motor
                GPIO.output(self.config.open_pin, GPIO.LOW)
                GPIO.output(self.config.close_pin, GPIO.LOW)
                GPIO.output(self.config.stop_pin, GPIO.HIGH)
                time.sleep(self.config.motor_delay)
                GPIO.output(self.config.stop_pin, GPIO.LOW)
            
            # Wait for motor thread to finish
            if self._motor_thread and self._motor_thread.is_alive():
                self._motor_thread.join(timeout=1.0)
            
            # Cancel safety timer
            if self._safety_timer:
                self._safety_timer.cancel()
                self._safety_timer = None
            
            return True
            
        except Exception as e:
            self.logger.error(f"Error stopping motor: {e}")
            return False
    
    def _simulate_motor_operation(self, target_state: GateState, duration: float) -> bool:
        """Simulate motor operation for testing."""
        self.logger.info(f"Simulating gate operation: {target_state.value}")
        
        def simulate():
            time.sleep(duration)
            with self._lock:
                if target_state == GateState.OPENING:
                    self._state = GateState.OPEN
                elif target_state == GateState.CLOSING:
                    self._state = GateState.CLOSED
            self._notify_state_change()
        
        simulation_thread = threading.Thread(target=simulate, daemon=True)
        simulation_thread.start()
        
        return True
    
    def _is_fully_open(self) -> bool:
        """Check if gate is fully open."""
        if not self._gpio_available:
            return self._state == GateState.OPEN
        
        try:
            return GPIO.input(self.config.open_sensor_pin) == GPIO.LOW
        except Exception as e:
            self.logger.error(f"Error reading open sensor: {e}")
            return False
    
    def _is_fully_closed(self) -> bool:
        """Check if gate is fully closed."""
        if not self._gpio_available:
            return self._state == GateState.CLOSED
        
        try:
            return GPIO.input(self.config.close_sensor_pin) == GPIO.LOW
        except Exception as e:
            self.logger.error(f"Error reading close sensor: {e}")
            return False
    
    def _safety_timeout_callback(self):
        """Handle safety timeout."""
        self.logger.warning("Gate operation timeout - stopping motor")
        self._stop_motor()
        self._set_error_state()
    
    def _set_error_state(self):
        """Set gate to error state."""
        with self._lock:
            self._state = GateState.ERROR
        self._notify_state_change()
    
    def _notify_state_change(self):
        """Notify state change callback."""
        if self.state_callback:
            try:
                self.state_callback(self._state)
            except Exception as e:
                self.logger.error(f"Error in state callback: {e}")
    
    def get_state(self) -> GateState:
        """Get current gate state."""
        with self._lock:
            return self._state
    
    def is_fully_open(self) -> bool:
        """Check if gate is fully open."""
        return self._is_fully_open()
    
    def is_fully_closed(self) -> bool:
        """Check if gate is fully closed."""
        return self._is_fully_closed()
    
    def is_moving(self) -> bool:
        """Check if gate is currently moving."""
        with self._lock:
            return self._state in [GateState.OPENING, GateState.CLOSING]
    
    def cleanup(self):
        """Clean up resources."""
        self._stop_motor()
        
        if self._gpio_available:
            try:
                GPIO.cleanup([
                    self.config.open_pin,
                    self.config.close_pin,
                    self.config.stop_pin,
                    self.config.open_sensor_pin,
                    self.config.close_sensor_pin
                ])
            except Exception as e:
                self.logger.error(f"Error cleaning up GPIO: {e}")
        
        self.logger.info("Gate controller cleaned up")
    
    def __enter__(self):
        """Context manager entry."""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.cleanup()


class GateManager:
    """Manages multiple gate controllers."""
    
    def __init__(self):
        self.gates: dict[str, GateController] = {}
        self.logger = get_logger(__name__)
    
    def add_gate(self, gate_id: str, config: GateControlConfig, 
                 state_callback: Optional[Callable] = None) -> GateController:
        """Add a gate controller to the manager."""
        if gate_id in self.gates:
            self.logger.warning(f"Gate {gate_id} already exists, replacing")
            self.gates[gate_id].cleanup()
        
        gate = GateController(config, state_callback)
        self.gates[gate_id] = gate
        
        self.logger.info(f"Added gate controller: {gate_id}")
        return gate
    
    def remove_gate(self, gate_id: str):
        """Remove a gate controller from the manager."""
        if gate_id in self.gates:
            self.gates[gate_id].cleanup()
            del self.gates[gate_id]
            self.logger.info(f"Removed gate controller: {gate_id}")
    
    def open_gate(self, gate_id: str) -> bool:
        """Open a specific gate."""
        gate = self.gates.get(gate_id)
        if gate:
            return gate.open_gate()
        else:
            self.logger.error(f"Gate {gate_id} not found")
            return False
    
    def close_gate(self, gate_id: str) -> bool:
        """Close a specific gate."""
        gate = self.gates.get(gate_id)
        if gate:
            return gate.close_gate()
        else:
            self.logger.error(f"Gate {gate_id} not found")
            return False
    
    def stop_gate(self, gate_id: str) -> bool:
        """Stop a specific gate."""
        gate = self.gates.get(gate_id)
        if gate:
            return gate.stop_gate()
        else:
            self.logger.error(f"Gate {gate_id} not found")
            return False
    
    def get_gate(self, gate_id: str) -> Optional[GateController]:
        """Get a specific gate controller by ID."""
        return self.gates.get(gate_id)
    
    def get_gate_state(self, gate_id: str) -> Optional[GateState]:
        """Get state of a specific gate."""
        gate = self.get_gate(gate_id)
        return gate.get_state() if gate else None
    
    def get_all_gate_states(self) -> dict[str, GateState]:
        """Get states of all gates."""
        return {
            gate_id: gate.get_state()
            for gate_id, gate in self.gates.items()
        }
    
    def cleanup_all(self):
        """Clean up all gate controllers."""
        for gate_id, gate in self.gates.items():
            gate.cleanup()
        self.gates.clear()
        self.logger.info("Cleaned up all gate controllers")
