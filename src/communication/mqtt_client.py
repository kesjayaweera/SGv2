"""
MQTT client for SmartGate v2.
Handles communication between gate systems and central management.
"""

import json
import time
import threading
from typing import Dict, Optional, Callable, Any
from dataclasses import dataclass
from enum import Enum

try:
    import paho.mqtt.client as mqtt
    MQTT_AVAILABLE = True
except ImportError:
    MQTT_AVAILABLE = False
    print("Warning: paho-mqtt not available. MQTT client will run in simulation mode.")

from src.core.logger import get_logger

logger = get_logger(__name__)


class MQTTConnectionState(Enum):
    """MQTT connection states."""
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    ERROR = "error"


@dataclass
class MQTTConfig:
    """MQTT configuration."""
    broker_host: str
    broker_port: int
    username: str
    password: str
    client_id: str
    keepalive: int = 60
    clean_session: bool = True
    topics: Dict[str, str] = None


@dataclass
class MQTTMessage:
    """MQTT message structure."""
    topic: str
    payload: Dict[str, Any]
    qos: int = 0
    retain: bool = False
    timestamp: float = None


class SmartGateMQTTClient:
    """
    MQTT client for SmartGate v2 communication.
    
    Features:
    - Automatic reconnection
    - Message queuing
    - Topic management
    - Callback support
    - Connection state monitoring
    """
    
    def __init__(self, config: MQTTConfig):
        self.config = config
        self.logger = get_logger(__name__)
        
        # Connection state
        self._state = MQTTConnectionState.DISCONNECTED
        self._lock = threading.Lock()
        self._mqtt_available = MQTT_AVAILABLE
        
        # MQTT client
        self._client: Optional[mqtt.Client] = None
        self._reconnect_timer: Optional[threading.Timer] = None
        self._reconnect_delay = 5.0
        self._max_reconnect_delay = 60.0
        
        # Message handling
        self._message_queue: list[MQTTMessage] = []
        self._queue_lock = threading.Lock()
        self._message_callbacks: Dict[str, list[Callable]] = {}
        
        # Statistics
        self._messages_sent = 0
        self._messages_received = 0
        self._connection_attempts = 0
        self._last_connection_time = 0.0
        
        # Initialize client
        self._initialize_client()
    
    def _initialize_client(self):
        """Initialize MQTT client."""
        if not self._mqtt_available:
            self.logger.warning("MQTT not available, running in simulation mode")
            return
        
        try:
            # Create client
            self._client = mqtt.Client(
                client_id=self.config.client_id,
                clean_session=self.config.clean_session
            )
            
            # Set credentials if provided
            if self.config.username and self.config.password:
                self._client.username_pw_set(self.config.username, self.config.password)
            
            # Set callbacks
            self._client.on_connect = self._on_connect
            self._client.on_disconnect = self._on_disconnect
            self._client.on_message = self._on_message
            self._client.on_publish = self._on_publish
            self._client.on_subscribe = self._on_subscribe
            self._client.on_log = self._on_log
            
            self.logger.info("MQTT client initialized")
            
        except Exception as e:
            self.logger.error(f"Failed to initialize MQTT client: {e}")
            self._mqtt_available = False
    
    def connect(self) -> bool:
        """Connect to MQTT broker."""
        with self._lock:
            if self._state == MQTTConnectionState.CONNECTED:
                self.logger.warning("Already connected to MQTT broker")
                return True
            
            if not self._mqtt_available:
                self.logger.warning("MQTT not available, simulating connection")
                self._state = MQTTConnectionState.CONNECTED
                return True
            
            try:
                self._state = MQTTConnectionState.CONNECTING
                self._connection_attempts += 1
                
                self.logger.info(f"Connecting to MQTT broker: {self.config.broker_host}:{self.config.broker_port}")
                
                # Connect to broker
                self._client.connect(
                    self.config.broker_host,
                    self.config.broker_port,
                    self.config.keepalive
                )
                
                # Start network loop
                self._client.loop_start()
                
                return True
                
            except Exception as e:
                self.logger.error(f"Failed to connect to MQTT broker: {e}")
                self._state = MQTTConnectionState.ERROR
                self._schedule_reconnect()
                return False
    
    def disconnect(self):
        """Disconnect from MQTT broker."""
        with self._lock:
            if self._state == MQTTConnectionState.DISCONNECTED:
                return
            
            self.logger.info("Disconnecting from MQTT broker")
            
            # Cancel reconnect timer
            if self._reconnect_timer:
                self._reconnect_timer.cancel()
                self._reconnect_timer = None
            
            if self._mqtt_available and self._client:
                try:
                    self._client.loop_stop()
                    self._client.disconnect()
                except Exception as e:
                    self.logger.error(f"Error disconnecting from MQTT broker: {e}")
            
            self._state = MQTTConnectionState.DISCONNECTED
    
    def _on_connect(self, client, userdata, flags, rc):
        """Handle MQTT connection."""
        if rc == 0:
            self.logger.info("Connected to MQTT broker")
            self._state = MQTTConnectionState.CONNECTED
            self._last_connection_time = time.time()
            self._reconnect_delay = 5.0  # Reset reconnect delay
            
            # Subscribe to default topics
            self._subscribe_default_topics()
            
            # Process queued messages
            self._process_message_queue()
            
        else:
            self.logger.error(f"Failed to connect to MQTT broker: {mqtt.connack_string(rc)}")
            self._state = MQTTConnectionState.ERROR
            self._schedule_reconnect()
    
    def _on_disconnect(self, client, userdata, rc):
        """Handle MQTT disconnection."""
        if rc != 0:
            self.logger.warning(f"Unexpected MQTT disconnection: {mqtt.error_string(rc)}")
            self._state = MQTTConnectionState.RECONNECTING
            self._schedule_reconnect()
        else:
            self.logger.info("Disconnected from MQTT broker")
            self._state = MQTTConnectionState.DISCONNECTED
    
    def _on_message(self, client, userdata, msg):
        """Handle incoming MQTT messages."""
        try:
            self._messages_received += 1
            
            # Parse message payload
            try:
                payload = json.loads(msg.payload.decode('utf-8'))
            except json.JSONDecodeError:
                self.logger.warning(f"Received non-JSON message on topic {msg.topic}")
                payload = {"raw": msg.payload.decode('utf-8')}
            
            # Create message object
            message = MQTTMessage(
                topic=msg.topic,
                payload=payload,
                qos=msg.qos,
                retain=msg.retain,
                timestamp=time.time()
            )
            
            # Call registered callbacks
            self._handle_message_callbacks(message)
            
            self.logger.debug(f"Received message on topic {msg.topic}: {payload}")
            
        except Exception as e:
            self.logger.error(f"Error handling MQTT message: {e}")
    
    def _on_publish(self, client, userdata, mid):
        """Handle message publish confirmation."""
        self.logger.debug(f"Message published with mid: {mid}")
    
    def _on_subscribe(self, client, userdata, mid, granted_qos):
        """Handle subscription confirmation."""
        self.logger.debug(f"Subscribed with mid: {mid}, QoS: {granted_qos}")
    
    def _on_log(self, client, userdata, level, buf):
        """Handle MQTT client logs."""
        if level == mqtt.MQTT_LOG_ERR:
            self.logger.error(f"MQTT: {buf}")
        elif level == mqtt.MQTT_LOG_WARNING:
            self.logger.warning(f"MQTT: {buf}")
        else:
            self.logger.debug(f"MQTT: {buf}")
    
    def _subscribe_default_topics(self):
        """Subscribe to default topics."""
        if not self.config.topics:
            return
        
        for topic_name, topic_pattern in self.config.topics.items():
            self.subscribe(topic_pattern)
            self.logger.info(f"Subscribed to topic: {topic_pattern}")
    
    def _schedule_reconnect(self):
        """Schedule automatic reconnection."""
        if self._reconnect_timer:
            return
        
        self.logger.info(f"Scheduling reconnection in {self._reconnect_delay} seconds")
        
        self._reconnect_timer = threading.Timer(
            self._reconnect_delay,
            self._attempt_reconnect
        )
        self._reconnect_timer.start()
        
        # Exponential backoff
        self._reconnect_delay = min(self._reconnect_delay * 2, self._max_reconnect_delay)
    
    def _attempt_reconnect(self):
        """Attempt to reconnect to MQTT broker."""
        self._reconnect_timer = None
        
        if self._state == MQTTConnectionState.DISCONNECTED:
            return
        
        self.logger.info("Attempting to reconnect to MQTT broker")
        self.connect()
    
    def _process_message_queue(self):
        """Process queued messages."""
        with self._queue_lock:
            while self._message_queue:
                message = self._message_queue.pop(0)
                self._publish_message(message)
    
    def _publish_message(self, message: MQTTMessage):
        """Publish a message to MQTT broker."""
        if not self._mqtt_available or not self._client:
            self.logger.warning("MQTT not available, message not published")
            return
        
        try:
            # Serialize payload
            payload = json.dumps(message.payload)
            
            # Publish message
            result = self._client.publish(
                message.topic,
                payload,
                qos=message.qos,
                retain=message.retain
            )
            
            if result.rc == mqtt.MQTT_ERR_SUCCESS:
                self._messages_sent += 1
                self.logger.debug(f"Published message to topic {message.topic}")
            else:
                self.logger.error(f"Failed to publish message: {mqtt.error_string(result.rc)}")
                
        except Exception as e:
            self.logger.error(f"Error publishing message: {e}")
    
    def publish(self, topic: str, payload: Dict[str, Any], qos: int = 0, retain: bool = False):
        """Publish a message to a topic."""
        message = MQTTMessage(
            topic=topic,
            payload=payload,
            qos=qos,
            retain=retain,
            timestamp=time.time()
        )
        
        if self._state == MQTTConnectionState.CONNECTED:
            self._publish_message(message)
        else:
            # Queue message for later
            with self._queue_lock:
                self._message_queue.append(message)
            self.logger.debug(f"Queued message for topic {topic}")
    
    def subscribe(self, topic: str, qos: int = 0):
        """Subscribe to a topic."""
        if not self._mqtt_available or not self._client:
            self.logger.warning("MQTT not available, subscription not created")
            return
        
        try:
            result = self._client.subscribe(topic, qos)
            if result[0] == mqtt.MQTT_ERR_SUCCESS:
                self.logger.info(f"Subscribed to topic: {topic}")
            else:
                self.logger.error(f"Failed to subscribe to topic {topic}: {mqtt.error_string(result[0])}")
        except Exception as e:
            self.logger.error(f"Error subscribing to topic {topic}: {e}")
    
    def unsubscribe(self, topic: str):
        """Unsubscribe from a topic."""
        if not self._mqtt_available or not self._client:
            return
        
        try:
            result = self._client.unsubscribe(topic)
            if result[0] == mqtt.MQTT_ERR_SUCCESS:
                self.logger.info(f"Unsubscribed from topic: {topic}")
            else:
                self.logger.error(f"Failed to unsubscribe from topic {topic}: {mqtt.error_string(result[0])}")
        except Exception as e:
            self.logger.error(f"Error unsubscribing from topic {topic}: {e}")
    
    def add_message_callback(self, topic_pattern: str, callback: Callable):
        """Add a callback for messages on a specific topic pattern."""
        if topic_pattern not in self._message_callbacks:
            self._message_callbacks[topic_pattern] = []
        
        self._message_callbacks[topic_pattern].append(callback)
        self.logger.debug(f"Added callback for topic pattern: {topic_pattern}")
    
    def remove_message_callback(self, topic_pattern: str, callback: Callable):
        """Remove a callback for messages on a specific topic pattern."""
        if topic_pattern in self._message_callbacks:
            if callback in self._message_callbacks[topic_pattern]:
                self._message_callbacks[topic_pattern].remove(callback)
                self.logger.debug(f"Removed callback for topic pattern: {topic_pattern}")
    
    def _handle_message_callbacks(self, message: MQTTMessage):
        """Handle message callbacks."""
        for topic_pattern, callbacks in self._message_callbacks.items():
            if self._topic_matches(message.topic, topic_pattern):
                for callback in callbacks:
                    try:
                        callback(message)
                    except Exception as e:
                        self.logger.error(f"Error in message callback: {e}")
    
    def _topic_matches(self, topic: str, pattern: str) -> bool:
        """Check if a topic matches a pattern (supports wildcards)."""
        if pattern == topic:
            return True
        
        # Simple wildcard matching
        if '+' in pattern or '#' in pattern:
            # Convert MQTT wildcards to regex
            import re
            regex_pattern = pattern.replace('+', '[^/]+').replace('#', '.*')
            return re.match(regex_pattern, topic) is not None
        
        return False
    
    def get_connection_state(self) -> MQTTConnectionState:
        """Get current connection state."""
        with self._lock:
            return self._state
    
    def is_connected(self) -> bool:
        """Check if connected to MQTT broker."""
        return self.get_connection_state() == MQTTConnectionState.CONNECTED
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get MQTT client statistics."""
        with self._lock:
            return {
                "connection_state": self._state.value,
                "messages_sent": self._messages_sent,
                "messages_received": self._messages_received,
                "connection_attempts": self._connection_attempts,
                "last_connection_time": self._last_connection_time,
                "queued_messages": len(self._message_queue),
                "active_subscriptions": len(self._message_callbacks)
            }
    
    def cleanup(self):
        """Clean up MQTT client resources."""
        self.disconnect()
        self.logger.info("MQTT client cleaned up")


class MQTTManager:
    """Manages multiple MQTT clients."""
    
    def __init__(self):
        self.clients: Dict[str, SmartGateMQTTClient] = {}
        self.logger = get_logger(__name__)
    
    def add_client(self, client_id: str, config: MQTTConfig) -> SmartGateMQTTClient:
        """Add an MQTT client to the manager."""
        if client_id in self.clients:
            self.logger.warning(f"MQTT client {client_id} already exists, replacing")
            self.clients[client_id].cleanup()
        
        client = SmartGateMQTTClient(config)
        self.clients[client_id] = client
        
        self.logger.info(f"Added MQTT client: {client_id}")
        return client
    
    def remove_client(self, client_id: str):
        """Remove an MQTT client from the manager."""
        if client_id in self.clients:
            self.clients[client_id].cleanup()
            del self.clients[client_id]
            self.logger.info(f"Removed MQTT client: {client_id}")
    
    def get_client(self, client_id: str) -> Optional[SmartGateMQTTClient]:
        """Get a specific MQTT client by ID."""
        return self.clients.get(client_id)
    
    def connect_all(self):
        """Connect all MQTT clients."""
        for client_id, client in self.clients.items():
            client.connect()
        self.logger.info("Connected all MQTT clients")
    
    def disconnect_all(self):
        """Disconnect all MQTT clients."""
        for client_id, client in self.clients.items():
            client.disconnect()
        self.logger.info("Disconnected all MQTT clients")
    
    def cleanup_all(self):
        """Clean up all MQTT clients."""
        for client_id, client in self.clients.items():
            client.cleanup()
        self.clients.clear()
        self.logger.info("Cleaned up all MQTT clients")
