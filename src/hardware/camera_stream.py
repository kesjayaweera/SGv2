"""
Camera stream management for SmartGate v2.
Handles dual camera setup with frame capture and streaming.
"""

import cv2
import threading
import time
from typing import List, Optional, Callable, Dict, Any
from dataclasses import dataclass
from enum import Enum
import numpy as np

from src.core.logger import get_logger

logger = get_logger(__name__)


class CameraState(Enum):
    """Camera states."""
    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    ERROR = "error"


@dataclass
class CameraConfig:
    """Camera configuration."""
    id: str
    name: str
    device_id: int
    resolution: List[int]
    fps: int
    camera_type: str = "usb"  # "usb" or "csi"
    buffer_size: int = 1
    auto_exposure: bool = True
    brightness: int = 0
    contrast: int = 0
    saturation: int = 0
    # CSI-specific settings
    sensor_id: int = 0  # For CSI cameras
    capture_width: int = 1920
    capture_height: int = 1080
    display_width: int = 1920
    display_height: int = 1080
    framerate: int = 30


class CameraStream:
    """
    Individual camera stream handler.
    
    Features:
    - Real-time frame capture
    - Configurable resolution and FPS
    - Frame callback support
    - Error handling and recovery
    - Thread-safe operation
    """
    
    def __init__(self, config: CameraConfig, frame_callback: Optional[Callable] = None):
        self.config = config
        self.frame_callback = frame_callback
        self.logger = get_logger(f"{__name__}.{config.id}")
        
        # Camera state
        self._state = CameraState.STOPPED
        self._cap: Optional[cv2.VideoCapture] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._lock = threading.Lock()
        
        # Frame statistics
        self._frame_count = 0
        self._fps_counter = 0
        self._fps_start_time = time.time()
        self._current_fps = 0.0
        
        # Latest frame
        self._latest_frame: Optional[np.ndarray] = None
        self._frame_lock = threading.Lock()
    
    def start(self) -> bool:
        """Start camera stream."""
        with self._lock:
            if self._state == CameraState.RUNNING:
                self.logger.warning(f"Camera {self.config.id} already running")
                return True
            
            self._state = CameraState.STARTING
            self.logger.info(f"Starting camera {self.config.id}")
            
            # Initialize camera
            if not self._initialize_camera():
                self._state = CameraState.ERROR
                return False
            
            # Start capture thread
            self._running = True
            self._thread = threading.Thread(target=self._capture_loop, daemon=True)
            self._thread.start()
            
            self._state = CameraState.RUNNING
            self.logger.info(f"Camera {self.config.id} started successfully")
            return True
    
    def stop(self):
        """Stop camera stream."""
        with self._lock:
            if self._state == CameraState.STOPPED:
                return
            
            self.logger.info(f"Stopping camera {self.config.id}")
            self._running = False
            
            # Wait for thread to finish
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=2.0)
            
            # Release camera
            if self._cap:
                self._cap.release()
                self._cap = None
            
            self._state = CameraState.STOPPED
            self.logger.info(f"Camera {self.config.id} stopped")
    
    def _initialize_camera(self) -> bool:
        """Initialize camera with configuration."""
        try:
            if self.config.camera_type.lower() == "csi":
                return self._initialize_csi_camera()
            else:
                return self._initialize_usb_camera()
                
        except Exception as e:
            self.logger.error(f"Failed to initialize camera {self.config.id}: {e}")
            return False
    
    def _initialize_usb_camera(self) -> bool:
        """Initialize USB camera."""
        try:
            # Create video capture for USB camera
            self._cap = cv2.VideoCapture(self.config.device_id)
            
            if not self._cap.isOpened():
                self.logger.error(f"Failed to open USB camera {self.config.device_id}")
                return False
            
            # Set camera properties
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.config.resolution[0])
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.config.resolution[1])
            self._cap.set(cv2.CAP_PROP_FPS, self.config.fps)
            self._cap.set(cv2.CAP_PROP_BUFFERSIZE, self.config.buffer_size)
            
            # Set additional properties if available
            if self.config.auto_exposure:
                self._cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)  # Auto exposure
            else:
                self._cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)  # Manual exposure
            
            if self.config.brightness != 0:
                self._cap.set(cv2.CAP_PROP_BRIGHTNESS, self.config.brightness)
            
            if self.config.contrast != 0:
                self._cap.set(cv2.CAP_PROP_CONTRAST, self.config.contrast)
            
            if self.config.saturation != 0:
                self._cap.set(cv2.CAP_PROP_SATURATION, self.config.saturation)
            
            # Verify settings
            actual_width = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            actual_height = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            actual_fps = self._cap.get(cv2.CAP_PROP_FPS)
            
            self.logger.info(
                f"USB Camera {self.config.id} initialized",
                device_id=self.config.device_id,
                resolution=f"{actual_width}x{actual_height}",
                fps=actual_fps
            )
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize USB camera {self.config.id}: {e}")
            return False
    
    def _initialize_csi_camera(self) -> bool:
        """Initialize CSI MIPI camera."""
        try:
            # For CSI cameras, we need to use GStreamer pipeline
            # This is the standard approach for Jetson devices
            gst_pipeline = self._create_gstreamer_pipeline()
            
            # Create video capture with GStreamer pipeline
            self._cap = cv2.VideoCapture(gst_pipeline, cv2.CAP_GSTREAMER)
            
            if not self._cap.isOpened():
                self.logger.error(f"Failed to open CSI camera {self.config.id}")
                return False
            
            # For CSI cameras, we can't set properties the same way
            # The pipeline handles the configuration
            
            self.logger.info(
                f"CSI Camera {self.config.id} initialized",
                sensor_id=self.config.sensor_id,
                resolution=f"{self.config.capture_width}x{self.config.capture_height}",
                fps=self.config.framerate
            )
            
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to initialize CSI camera {self.config.id}: {e}")
            return False
    
    def _create_gstreamer_pipeline(self) -> str:
        """Create GStreamer pipeline for CSI camera."""
        # GStreamer pipeline for CSI camera on Jetson
        # This is optimized for Jetson Orin Nano with JetPack 6.2
        
        pipeline = (
            f"nvarguscamerasrc sensor-id={self.config.sensor_id} "
            f"sensor-mode={self._get_sensor_mode()} "
            f"! video/x-raw(memory:NVMM), "
            f"width={self.config.capture_width}, "
            f"height={self.config.capture_height}, "
            f"format=NV12, "
            f"framerate={self.config.framerate}/1 "
            f"! nvvidconv flip-method=0 "
            f"! video/x-raw, "
            f"width={self.config.display_width}, "
            f"height={self.config.display_height}, "
            f"format=BGRx "
            f"! videoconvert "
            f"! video/x-raw, format=BGR "
            f"! appsink"
        )
        
        self.logger.debug(f"GStreamer pipeline: {pipeline}")
        return pipeline
    
    def _get_sensor_mode(self) -> int:
        """Get appropriate sensor mode based on resolution and FPS."""
        # Common sensor modes for Jetson cameras
        # Mode 0: 1920x1080 @ 30fps
        # Mode 1: 1280x720 @ 60fps
        # Mode 2: 640x480 @ 120fps
        
        if self.config.capture_width >= 1920 and self.config.framerate <= 30:
            return 0
        elif self.config.capture_width >= 1280 and self.config.framerate <= 60:
            return 1
        else:
            return 2
    
    def _capture_loop(self):
        """Main capture loop running in separate thread."""
        self.logger.debug(f"Camera {self.config.id} capture loop started")
        
        while self._running:
            try:
                if not self._cap or not self._cap.isOpened():
                    self.logger.error(f"Camera {self.config.id} not available")
                    time.sleep(1.0)
                    continue
                
                # Capture frame
                ret, frame = self._cap.read()
                
                if not ret or frame is None:
                    self.logger.warning(f"Failed to capture frame from camera {self.config.id}")
                    time.sleep(0.1)
                    continue
                
                # Update frame statistics
                self._update_fps()
                
                # Store latest frame
                with self._frame_lock:
                    self._latest_frame = frame.copy()
                
                # Call frame callback
                if self.frame_callback:
                    try:
                        self.frame_callback(self.config.id, frame.copy())
                    except Exception as e:
                        self.logger.error(f"Error in frame callback: {e}")
                
                # Control frame rate
                time.sleep(1.0 / self.config.fps)
                
            except Exception as e:
                self.logger.error(f"Error in capture loop: {e}")
                time.sleep(1.0)
        
        self.logger.debug(f"Camera {self.config.id} capture loop ended")
    
    def _update_fps(self):
        """Update FPS statistics."""
        self._frame_count += 1
        self._fps_counter += 1
        
        current_time = time.time()
        if current_time - self._fps_start_time >= 1.0:
            self._current_fps = self._fps_counter / (current_time - self._fps_start_time)
            self._fps_counter = 0
            self._fps_start_time = current_time
    
    def get_latest_frame(self) -> Optional[np.ndarray]:
        """Get the latest captured frame."""
        with self._frame_lock:
            return self._latest_frame.copy() if self._latest_frame is not None else None
    
    def get_state(self) -> CameraState:
        """Get current camera state."""
        with self._lock:
            return self._state
    
    def get_fps(self) -> float:
        """Get current FPS."""
        return self._current_fps
    
    def get_frame_count(self) -> int:
        """Get total frame count."""
        return self._frame_count
    
    def is_running(self) -> bool:
        """Check if camera is running."""
        with self._lock:
            return self._state == CameraState.RUNNING
    
    def cleanup(self):
        """Clean up camera resources."""
        self.stop()
        self.logger.info(f"Camera {self.config.id} cleaned up")
    
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.cleanup()


class CameraManager:
    """Manages multiple camera streams."""
    
    def __init__(self):
        self.cameras: Dict[str, CameraStream] = {}
        self.logger = get_logger(__name__)
        self._frame_callbacks: List[Callable] = []
    
    def add_camera(self, config: CameraConfig) -> CameraStream:
        """Add a camera to the manager."""
        if config.id in self.cameras:
            self.logger.warning(f"Camera {config.id} already exists, replacing")
            self.cameras[config.id].cleanup()
        
        # Create frame callback that notifies all registered callbacks
        def frame_callback(camera_id: str, frame: np.ndarray):
            for callback in self._frame_callbacks:
                try:
                    callback(camera_id, frame)
                except Exception as e:
                    self.logger.error(f"Error in frame callback: {e}")
        
        camera = CameraStream(config, frame_callback)
        self.cameras[config.id] = camera
        
        self.logger.info(f"Added camera: {config.id}")
        return camera
    
    def remove_camera(self, camera_id: str):
        """Remove a camera from the manager."""
        if camera_id in self.cameras:
            self.cameras[camera_id].cleanup()
            del self.cameras[camera_id]
            self.logger.info(f"Removed camera: {camera_id}")
    
    def start_camera(self, camera_id: str) -> bool:
        """Start a specific camera."""
        camera = self.cameras.get(camera_id)
        if camera:
            return camera.start()
        else:
            self.logger.error(f"Camera {camera_id} not found")
            return False
    
    def stop_camera(self, camera_id: str):
        """Stop a specific camera."""
        camera = self.cameras.get(camera_id)
        if camera:
            camera.stop()
        else:
            self.logger.error(f"Camera {camera_id} not found")
    
    def start_all(self):
        """Start all cameras."""
        for camera_id, camera in self.cameras.items():
            camera.start()
        self.logger.info("Started all cameras")
    
    def stop_all(self):
        """Stop all cameras."""
        for camera_id, camera in self.cameras.items():
            camera.stop()
        self.logger.info("Stopped all cameras")
    
    def cleanup_all(self):
        """Clean up all cameras."""
        for camera_id, camera in self.cameras.items():
            camera.cleanup()
        self.cameras.clear()
        self.logger.info("Cleaned up all cameras")
    
    def get_camera(self, camera_id: str) -> Optional[CameraStream]:
        """Get a specific camera by ID."""
        return self.cameras.get(camera_id)
    
    def get_latest_frame(self, camera_id: str) -> Optional[np.ndarray]:
        """Get latest frame from a specific camera."""
        camera = self.get_camera(camera_id)
        return camera.get_latest_frame() if camera else None
    
    def get_all_frames(self) -> Dict[str, Optional[np.ndarray]]:
        """Get latest frames from all cameras."""
        return {
            camera_id: camera.get_latest_frame()
            for camera_id, camera in self.cameras.items()
        }
    
    def get_camera_status(self) -> Dict[str, Dict[str, Any]]:
        """Get status of all cameras."""
        return {
            camera_id: {
                "state": camera.get_state().value,
                "fps": camera.get_fps(),
                "frame_count": camera.get_frame_count(),
                "running": camera.is_running()
            }
            for camera_id, camera in self.cameras.items()
        }
    
    def add_frame_callback(self, callback: Callable):
        """Add a global frame callback."""
        self._frame_callbacks.append(callback)
    
    def remove_frame_callback(self, callback: Callable):
        """Remove a global frame callback."""
        if callback in self._frame_callbacks:
            self._frame_callbacks.remove(callback)
