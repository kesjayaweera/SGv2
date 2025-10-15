"""
YOLOv5 detection engine with TensorRT optimization for SmartGate v2.
Optimized for Jetson Orin Nano with latest JetPack 6.2.
"""

import cv2
import numpy as np
import time
import threading
from typing import List, Dict, Optional, Callable, Tuple
from dataclasses import dataclass
from enum import Enum
import json
from pathlib import Path

try:
    import tensorrt as trt
    import pycuda.autoinit
    import pycuda.driver as cuda
    TENSORRT_AVAILABLE = True
except ImportError:
    TENSORRT_AVAILABLE = False
    print("Warning: TensorRT not available. YOLO detector will run in simulation mode.")

from src.core.logger import get_logger

logger = get_logger(__name__)


class DetectionState(Enum):
    """Detection states."""
    IDLE = "idle"
    PROCESSING = "processing"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass
class Detection:
    """Detection result."""
    class_name: str
    confidence: float
    bbox: Tuple[int, int, int, int]  # x1, y1, x2, y2
    center: Tuple[int, int]  # center_x, center_y
    area: int


@dataclass
class ModelConfig:
    """YOLO model configuration."""
    engine_path: str
    classes_path: str
    confidence_threshold: float
    nms_threshold: float
    input_size: Tuple[int, int]
    max_detections: int


class YOLODetector:
    """
    YOLOv5 detector with TensorRT optimization.
    
    Features:
    - TensorRT engine optimization
    - Real-time inference
    - Non-Maximum Suppression
    - Batch processing support
    - GPU memory management
    """
    
    def __init__(self, config: ModelConfig):
        self.config = config
        self.logger = get_logger(__name__)
        
        # TensorRT components
        self.engine = None
        self.context = None
        self.runtime = None
        self.logger_trt = None
        
        # Memory management
        self.host_inputs = []
        self.cuda_inputs = []
        self.host_outputs = []
        self.cuda_outputs = []
        self.bindings = []
        self.stream = None
        
        # Model metadata
        self.class_names = []
        self.input_shape = None
        self.output_shape = None
        self.batch_size = 1
        
        # State management
        self._state = DetectionState.IDLE
        self._lock = threading.Lock()
        self._tensorrt_available = TENSORRT_AVAILABLE
        
        # Statistics
        self._inference_count = 0
        self._total_inference_time = 0.0
        self._last_inference_time = 0.0
        
        # Initialize model
        self._initialize_model()
    
    def _initialize_model(self):
        """Initialize TensorRT model."""
        if not self._tensorrt_available:
            self.logger.warning("TensorRT not available, running in simulation mode")
            self._load_classes()
            return
        
        try:
            # Load class names
            self._load_classes()
            
            # Initialize TensorRT logger
            self.logger_trt = trt.Logger(trt.Logger.INFO)
            self.runtime = trt.Runtime(self.logger_trt)
            
            # Load engine
            if not Path(self.config.engine_path).exists():
                raise FileNotFoundError(f"Engine file not found: {self.config.engine_path}")
            
            with open(self.config.engine_path, 'rb') as f:
                engine_data = f.read()
            
            self.engine = self.runtime.deserialize_cuda_engine(engine_data)
            self.context = self.engine.create_execution_context()
            
            # Get model info
            self.batch_size = self.engine.max_batch_size
            self.input_shape = self.engine.get_binding_shape(0)
            self.output_shape = self.engine.get_binding_shape(1)
            
            # Allocate memory
            self._allocate_memory()
            
            # Create CUDA stream
            self.stream = cuda.Stream()
            
            self.logger.info(
                "YOLO detector initialized",
                engine_path=self.config.engine_path,
                input_shape=self.input_shape,
                output_shape=self.output_shape,
                batch_size=self.batch_size,
                num_classes=len(self.class_names)
            )
            
        except Exception as e:
            self.logger.error(f"Failed to initialize YOLO detector: {e}")
            self._tensorrt_available = False
    
    def _load_classes(self):
        """Load class names from file."""
        try:
            with open(self.config.classes_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if ':' in line:
                        _, class_name = line.split(':', 1)
                        self.class_names.append(class_name.strip())
                    else:
                        self.class_names.append(line)
            
            self.logger.info(f"Loaded {len(self.class_names)} classes")
            
        except Exception as e:
            self.logger.error(f"Failed to load classes: {e}")
            self.class_names = []
    
    def _allocate_memory(self):
        """Allocate GPU memory for inference."""
        for binding in self.engine:
            size = trt.volume(self.engine.get_binding_shape(binding)) * self.batch_size
            dtype = trt.nptype(self.engine.get_binding_dtype(binding))
            
            # Allocate host memory
            host_mem = cuda.pagelocked_empty(size, dtype)
            
            # Allocate device memory
            device_mem = cuda.mem_alloc(host_mem.nbytes)
            
            self.bindings.append(int(device_mem))
            
            if self.engine.binding_is_input(binding):
                self.host_inputs.append(host_mem)
                self.cuda_inputs.append(device_mem)
            else:
                self.host_outputs.append(host_mem)
                self.cuda_outputs.append(device_mem)
    
    def detect(self, image: np.ndarray) -> List[Detection]:
        """Perform object detection on image."""
        with self._lock:
            self._state = DetectionState.PROCESSING
        
        try:
            if self._tensorrt_available:
                detections = self._detect_tensorrt(image)
            else:
                detections = self._detect_simulation(image)
            
            with self._lock:
                self._state = DetectionState.COMPLETED
            
            return detections
            
        except Exception as e:
            self.logger.error(f"Detection failed: {e}")
            with self._lock:
                self._state = DetectionState.ERROR
            return []
    
    def _detect_tensorrt(self, image: np.ndarray) -> List[Detection]:
        """Perform detection using TensorRT."""
        start_time = time.time()
        
        # Preprocess image
        input_image = self._preprocess_image(image)
        
        # Copy to GPU
        np.copyto(self.host_inputs[0], input_image.ravel())
        cuda.memcpy_htod_async(self.cuda_inputs[0], self.host_inputs[0], self.stream)
        
        # Run inference
        self.context.execute_async_v2(bindings=self.bindings, stream_handle=self.stream.handle)
        
        # Copy results back
        cuda.memcpy_dtoh_async(self.host_outputs[0], self.cuda_outputs[0], self.stream)
        self.stream.synchronize()
        
        # Postprocess results
        detections = self._postprocess_results(self.host_outputs[0], image.shape)
        
        # Update statistics
        inference_time = time.time() - start_time
        self._update_statistics(inference_time)
        
        return detections
    
    def _detect_simulation(self, image: np.ndarray) -> List[Detection]:
        """Simulate detection for testing without TensorRT."""
        # Simulate processing time
        time.sleep(0.1)
        
        # Create mock detections
        detections = []
        if len(self.class_names) > 0:
            # Randomly select a class
            class_name = np.random.choice(self.class_names)
            confidence = np.random.uniform(0.6, 0.95)
            
            # Random bounding box
            h, w = image.shape[:2]
            x1 = np.random.randint(0, w//2)
            y1 = np.random.randint(0, h//2)
            x2 = x1 + np.random.randint(50, w//2)
            y2 = y1 + np.random.randint(50, h//2)
            
            detection = Detection(
                class_name=class_name,
                confidence=confidence,
                bbox=(x1, y1, x2, y2),
                center=((x1 + x2) // 2, (y1 + y2) // 2),
                area=(x2 - x1) * (y2 - y1)
            )
            detections.append(detection)
        
        return detections
    
    def _preprocess_image(self, image: np.ndarray) -> np.ndarray:
        """Preprocess image for YOLO input."""
        # Get input dimensions
        input_h, input_w = self.config.input_size
        
        # Resize image
        resized = cv2.resize(image, (input_w, input_h))
        
        # Convert BGR to RGB
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
        
        # Normalize to [0, 1]
        normalized = rgb.astype(np.float32) / 255.0
        
        # Transpose to CHW format
        transposed = np.transpose(normalized, (2, 0, 1))
        
        # Add batch dimension
        batched = np.expand_dims(transposed, axis=0)
        
        return np.ascontiguousarray(batched)
    
    def _postprocess_results(self, output: np.ndarray, original_shape: Tuple[int, int, int]) -> List[Detection]:
        """Postprocess YOLO output to get detections."""
        detections = []
        
        # Reshape output
        output = output.reshape(-1, 85)  # Assuming YOLOv5 format: [x, y, w, h, conf, class_probs...]
        
        # Filter by confidence
        confidences = output[:, 4]
        mask = confidences > self.config.confidence_threshold
        filtered_output = output[mask]
        
        if len(filtered_output) == 0:
            return detections
        
        # Get class predictions
        class_scores = filtered_output[:, 5:]
        class_ids = np.argmax(class_scores, axis=1)
        class_confidences = np.max(class_scores, axis=1)
        
        # Calculate final confidences
        final_confidences = confidences[mask] * class_confidences
        
        # Filter by final confidence
        final_mask = final_confidences > self.config.confidence_threshold
        if not np.any(final_mask):
            return detections
        
        # Get bounding boxes
        boxes = filtered_output[final_mask, :4]
        final_confidences = final_confidences[final_mask]
        class_ids = class_ids[final_mask]
        
        # Convert to absolute coordinates
        original_h, original_w = original_shape[:2]
        input_h, input_w = self.config.input_size
        
        # Scale factors
        scale_x = original_w / input_w
        scale_y = original_h / input_h
        
        # Convert from center format to corner format
        x_center, y_center, width, height = boxes.T
        
        x1 = (x_center - width / 2) * scale_x
        y1 = (y_center - height / 2) * scale_y
        x2 = (x_center + width / 2) * scale_x
        y2 = (y_center + height / 2) * scale_y
        
        # Clip to image bounds
        x1 = np.clip(x1, 0, original_w)
        y1 = np.clip(y1, 0, original_h)
        x2 = np.clip(x2, 0, original_w)
        y2 = np.clip(y2, 0, original_h)
        
        # Apply NMS
        boxes_nms = np.column_stack([x1, y1, x2, y2])
        indices = self._apply_nms(boxes_nms, final_confidences)
        
        # Create detection objects
        for idx in indices:
            if idx < len(self.class_names):
                detection = Detection(
                    class_name=self.class_names[class_ids[idx]],
                    confidence=float(final_confidences[idx]),
                    bbox=(int(x1[idx]), int(y1[idx]), int(x2[idx]), int(y2[idx])),
                    center=(int((x1[idx] + x2[idx]) / 2), int((y1[idx] + y2[idx]) / 2)),
                    area=int((x2[idx] - x1[idx]) * (y2[idx] - y1[idx]))
                )
                detections.append(detection)
        
        return detections
    
    def _apply_nms(self, boxes: np.ndarray, scores: np.ndarray) -> List[int]:
        """Apply Non-Maximum Suppression."""
        if len(boxes) == 0:
            return []
        
        # Sort by scores
        indices = np.argsort(scores)[::-1]
        
        keep = []
        while len(indices) > 0:
            # Pick the box with highest score
            current = indices[0]
            keep.append(current)
            
            if len(indices) == 1:
                break
            
            # Calculate IoU with remaining boxes
            current_box = boxes[current]
            remaining_boxes = boxes[indices[1:]]
            
            ious = self._calculate_iou(current_box, remaining_boxes)
            
            # Keep boxes with IoU less than threshold
            mask = ious < self.config.nms_threshold
            indices = indices[1:][mask]
        
        return keep
    
    def _calculate_iou(self, box1: np.ndarray, boxes2: np.ndarray) -> np.ndarray:
        """Calculate IoU between box1 and boxes2."""
        x1 = np.maximum(box1[0], boxes2[:, 0])
        y1 = np.maximum(box1[1], boxes2[:, 1])
        x2 = np.minimum(box1[2], boxes2[:, 2])
        y2 = np.minimum(box1[3], boxes2[:, 3])
        
        intersection = np.maximum(0, x2 - x1) * np.maximum(0, y2 - y1)
        
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (boxes2[:, 2] - boxes2[:, 0]) * (boxes2[:, 3] - boxes2[:, 1])
        
        union = area1 + area2 - intersection
        
        return intersection / (union + 1e-6)
    
    def _update_statistics(self, inference_time: float):
        """Update inference statistics."""
        self._inference_count += 1
        self._total_inference_time += inference_time
        self._last_inference_time = inference_time
    
    def get_state(self) -> DetectionState:
        """Get current detection state."""
        with self._lock:
            return self._state
    
    def get_statistics(self) -> Dict[str, float]:
        """Get inference statistics."""
        avg_time = self._total_inference_time / max(self._inference_count, 1)
        fps = 1.0 / max(avg_time, 1e-6)
        
        return {
            "inference_count": self._inference_count,
            "total_time": self._total_inference_time,
            "average_time": avg_time,
            "last_time": self._last_inference_time,
            "fps": fps
        }
    
    def cleanup(self):
        """Clean up resources."""
        if self._tensorrt_available and self.stream:
            self.stream.synchronize()
        
        self.logger.info("YOLO detector cleaned up")


class DetectionManager:
    """Manages multiple YOLO detectors."""
    
    def __init__(self):
        self.detectors: Dict[str, YOLODetector] = {}
        self.logger = get_logger(__name__)
    
    def add_detector(self, detector_id: str, config: ModelConfig) -> YOLODetector:
        """Add a detector to the manager."""
        if detector_id in self.detectors:
            self.logger.warning(f"Detector {detector_id} already exists, replacing")
            self.detectors[detector_id].cleanup()
        
        detector = YOLODetector(config)
        self.detectors[detector_id] = detector
        
        self.logger.info(f"Added detector: {detector_id}")
        return detector
    
    def remove_detector(self, detector_id: str):
        """Remove a detector from the manager."""
        if detector_id in self.detectors:
            self.detectors[detector_id].cleanup()
            del self.detectors[detector_id]
            self.logger.info(f"Removed detector: {detector_id}")
    
    def detect(self, detector_id: str, image: np.ndarray) -> List[Detection]:
        """Perform detection using a specific detector."""
        detector = self.detectors.get(detector_id)
        if detector:
            return detector.detect(image)
        else:
            self.logger.error(f"Detector {detector_id} not found")
            return []
    
    def get_detector(self, detector_id: str) -> Optional[YOLODetector]:
        """Get a specific detector by ID."""
        return self.detectors.get(detector_id)
    
    def cleanup_all(self):
        """Clean up all detectors."""
        for detector_id, detector in self.detectors.items():
            detector.cleanup()
        self.detectors.clear()
        self.logger.info("Cleaned up all detectors")
