#!/usr/bin/env python3
"""
Camera usage examples for SmartGate v2.
Demonstrates how to use both USB and CSI MIPI cameras.
"""

import sys
import time
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent / "src"))

from src.hardware.camera_stream import CameraStream, CameraConfig, CameraManager
from src.core.logger import get_logger

logger = get_logger(__name__)


def example_usb_camera():
    """Example: Using USB camera."""
    print("=== USB Camera Example ===")
    
    # Configure USB camera
    config = CameraConfig(
        id="usb_example",
        name="USB Example Camera",
        device_id=0,  # First USB camera
        resolution=[640, 480],
        fps=30,
        camera_type="usb"
    )
    
    # Create and start camera
    camera = CameraStream(config)
    
    try:
        if camera.start():
            print("USB camera started successfully")
            
            # Capture frames for 5 seconds
            for i in range(50):  # 5 seconds at 10 FPS
                frame = camera.get_latest_frame()
                if frame is not None:
                    print(f"Frame {i+1}: {frame.shape}")
                time.sleep(0.1)
            
            camera.stop()
            print("USB camera stopped")
        else:
            print("Failed to start USB camera")
            
    except Exception as e:
        print(f"Error with USB camera: {e}")
    finally:
        camera.cleanup()


def example_csi_camera():
    """Example: Using CSI MIPI camera."""
    print("=== CSI Camera Example ===")
    
    # Configure CSI camera
    config = CameraConfig(
        id="csi_example",
        name="CSI Example Camera",
        device_id=0,
        resolution=[1920, 1080],
        fps=30,
        camera_type="csi",
        sensor_id=0,  # First CSI sensor
        capture_width=1920,
        capture_height=1080,
        display_width=1920,
        display_height=1080,
        framerate=30
    )
    
    # Create and start camera
    camera = CameraStream(config)
    
    try:
        if camera.start():
            print("CSI camera started successfully")
            
            # Capture frames for 5 seconds
            for i in range(50):  # 5 seconds at 10 FPS
                frame = camera.get_latest_frame()
                if frame is not None:
                    print(f"Frame {i+1}: {frame.shape}")
                time.sleep(0.1)
            
            camera.stop()
            print("CSI camera stopped")
        else:
            print("Failed to start CSI camera")
            
    except Exception as e:
        print(f"Error with CSI camera: {e}")
    finally:
        camera.cleanup()


def example_mixed_cameras():
    """Example: Using both USB and CSI cameras together."""
    print("=== Mixed Camera Example ===")
    
    # Create camera manager
    manager = CameraManager()
    
    # Add USB camera
    usb_config = CameraConfig(
        id="usb_mixed",
        name="USB Mixed Camera",
        device_id=0,
        resolution=[640, 480],
        fps=30,
        camera_type="usb"
    )
    
    # Add CSI camera
    csi_config = CameraConfig(
        id="csi_mixed",
        name="CSI Mixed Camera",
        device_id=0,
        resolution=[1920, 1080],
        fps=30,
        camera_type="csi",
        sensor_id=0,
        capture_width=1920,
        capture_height=1080,
        display_width=1920,
        display_height=1080,
        framerate=30
    )
    
    try:
        # Add cameras to manager
        manager.add_camera(usb_config)
        manager.add_camera(csi_config)
        
        # Start all cameras
        manager.start_all()
        print("All cameras started")
        
        # Capture frames from both cameras
        for i in range(30):  # 3 seconds at 10 FPS
            # Get frames from all cameras
            frames = manager.get_all_frames()
            
            for camera_id, frame in frames.items():
                if frame is not None:
                    print(f"Camera {camera_id}: Frame {i+1} - {frame.shape}")
            
            time.sleep(0.1)
        
        # Stop all cameras
        manager.stop_all()
        print("All cameras stopped")
        
    except Exception as e:
        print(f"Error with mixed cameras: {e}")
    finally:
        manager.cleanup_all()


def example_camera_with_callback():
    """Example: Using camera with frame callback."""
    print("=== Camera with Callback Example ===")
    
    def frame_callback(camera_id: str, frame):
        """Process frame when received."""
        print(f"Callback: Camera {camera_id} - Frame shape: {frame.shape}")
    
    # Configure camera
    config = CameraConfig(
        id="callback_example",
        name="Callback Example Camera",
        device_id=0,
        resolution=[640, 480],
        fps=30,
        camera_type="usb"
    )
    
    # Create camera with callback
    camera = CameraStream(config, frame_callback)
    
    try:
        if camera.start():
            print("Camera with callback started")
            
            # Let it run for 3 seconds
            time.sleep(3)
            
            camera.stop()
            print("Camera with callback stopped")
        else:
            print("Failed to start camera with callback")
            
    except Exception as e:
        print(f"Error with camera callback: {e}")
    finally:
        camera.cleanup()


def main():
    """Run all examples."""
    print("SmartGate v2 Camera Examples")
    print("=" * 40)
    
    # Run examples
    try:
        example_usb_camera()
        print()
        
        example_csi_camera()
        print()
        
        example_mixed_cameras()
        print()
        
        example_camera_with_callback()
        print()
        
        print("All examples completed!")
        
    except KeyboardInterrupt:
        print("\nExamples interrupted by user")
    except Exception as e:
        print(f"Error running examples: {e}")


if __name__ == "__main__":
    main()
