#!/usr/bin/env python3
"""
Camera test script for SmartGate v2.
Tests both USB and CSI MIPI cameras.
"""

import sys
import time
import cv2
import argparse
from pathlib import Path

# Add src to path
sys.path.append(str(Path(__file__).parent.parent))

from src.hardware.camera_stream import CameraStream, CameraConfig, CameraManager
from src.core.logger import get_logger

logger = get_logger(__name__)


def test_usb_camera(device_id: int, resolution: tuple = (1920, 1080), fps: int = 30):
    """Test USB camera."""
    print(f"Testing USB camera on device {device_id}")
    
    config = CameraConfig(
        id=f"test_usb_{device_id}",
        name=f"USB Camera {device_id}",
        device_id=device_id,
        resolution=list(resolution),
        fps=fps,
        camera_type="usb"
    )
    
    camera = CameraStream(config)
    
    try:
        if camera.start():
            print(f"USB camera {device_id} started successfully")
            
            # Test frame capture
            for i in range(10):
                frame = camera.get_latest_frame()
                if frame is not None:
                    print(f"Frame {i+1}: {frame.shape}")
                else:
                    print(f"Frame {i+1}: No frame received")
                time.sleep(0.5)
            
            camera.stop()
            print(f"USB camera {device_id} test completed")
            return True
        else:
            print(f"Failed to start USB camera {device_id}")
            return False
            
    except Exception as e:
        print(f"Error testing USB camera {device_id}: {e}")
        return False
    finally:
        camera.cleanup()


def test_csi_camera(sensor_id: int, resolution: tuple = (1920, 1080), fps: int = 30):
    """Test CSI MIPI camera."""
    print(f"Testing CSI camera sensor {sensor_id}")
    
    config = CameraConfig(
        id=f"test_csi_{sensor_id}",
        name=f"CSI Camera {sensor_id}",
        device_id=sensor_id,
        resolution=list(resolution),
        fps=fps,
        camera_type="csi",
        sensor_id=sensor_id,
        capture_width=resolution[0],
        capture_height=resolution[1],
        display_width=resolution[0],
        display_height=resolution[1],
        framerate=fps
    )
    
    camera = CameraStream(config)
    
    try:
        if camera.start():
            print(f"CSI camera {sensor_id} started successfully")
            
            # Test frame capture
            for i in range(10):
                frame = camera.get_latest_frame()
                if frame is not None:
                    print(f"Frame {i+1}: {frame.shape}")
                else:
                    print(f"Frame {i+1}: No frame received")
                time.sleep(0.5)
            
            camera.stop()
            print(f"CSI camera {sensor_id} test completed")
            return True
        else:
            print(f"Failed to start CSI camera {sensor_id}")
            return False
            
    except Exception as e:
        print(f"Error testing CSI camera {sensor_id}: {e}")
        return False
    finally:
        camera.cleanup()


def test_camera_manager():
    """Test camera manager with multiple cameras."""
    print("Testing camera manager with multiple cameras")
    
    manager = CameraManager()
    
    # Add USB camera
    usb_config = CameraConfig(
        id="test_usb_0",
        name="USB Test Camera",
        device_id=0,
        resolution=[640, 480],
        fps=30,
        camera_type="usb"
    )
    
    # Add CSI camera
    csi_config = CameraConfig(
        id="test_csi_0",
        name="CSI Test Camera",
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
        
        # Test for a few seconds
        time.sleep(5)
        
        # Get status
        status = manager.get_camera_status()
        print("Camera status:", status)
        
        # Stop all cameras
        manager.stop_all()
        
        print("Camera manager test completed")
        return True
        
    except Exception as e:
        print(f"Error testing camera manager: {e}")
        return False
    finally:
        manager.cleanup_all()


def list_available_cameras():
    """List available USB cameras."""
    print("Scanning for available USB cameras...")
    
    available_cameras = []
    
    for i in range(10):  # Check first 10 devices
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ret, frame = cap.read()
            if ret:
                height, width = frame.shape[:2]
                available_cameras.append({
                    'device_id': i,
                    'resolution': f"{width}x{height}",
                    'working': True
                })
                print(f"USB Camera {i}: {width}x{height} - Working")
            else:
                print(f"USB Camera {i}: Found but not working")
        cap.release()
    
    if not available_cameras:
        print("No USB cameras found")
    
    return available_cameras


def check_csi_camera_support():
    """Check if CSI camera support is available."""
    print("Checking CSI camera support...")
    
    try:
        # Try to create a simple GStreamer pipeline
        test_pipeline = (
            "nvarguscamerasrc sensor-id=0 sensor-mode=0 "
            "! video/x-raw(memory:NVMM), width=640, height=480, format=NV12, framerate=30/1 "
            "! nvvidconv ! video/x-raw, width=640, height=480, format=BGRx "
            "! videoconvert ! video/x-raw, format=BGR ! appsink"
        )
        
        cap = cv2.VideoCapture(test_pipeline, cv2.CAP_GSTREAMER)
        
        if cap.isOpened():
            ret, frame = cap.read()
            if ret:
                print("CSI camera support: Available")
                print(f"Test frame: {frame.shape}")
                cap.release()
                return True
            else:
                print("CSI camera support: Available but no frame received")
        else:
            print("CSI camera support: Not available")
        
        cap.release()
        return False
        
    except Exception as e:
        print(f"CSI camera support: Error - {e}")
        return False


def main():
    """Main test function."""
    parser = argparse.ArgumentParser(description="Test SmartGate v2 cameras")
    parser.add_argument("--type", choices=["usb", "csi", "all"], default="all",
                       help="Camera type to test")
    parser.add_argument("--device-id", type=int, default=0,
                       help="Device ID for USB camera")
    parser.add_argument("--sensor-id", type=int, default=0,
                       help="Sensor ID for CSI camera")
    parser.add_argument("--resolution", default="1920x1080",
                       help="Resolution (e.g., 1920x1080)")
    parser.add_argument("--fps", type=int, default=30,
                       help="Frames per second")
    parser.add_argument("--list", action="store_true",
                       help="List available cameras")
    parser.add_argument("--check-csi", action="store_true",
                       help="Check CSI camera support")
    
    args = parser.parse_args()
    
    # Parse resolution
    try:
        width, height = map(int, args.resolution.split('x'))
        resolution = (width, height)
    except ValueError:
        print("Invalid resolution format. Use WIDTHxHEIGHT (e.g., 1920x1080)")
        return 1
    
    print("SmartGate v2 Camera Test")
    print("=" * 40)
    
    if args.list:
        list_available_cameras()
        return 0
    
    if args.check_csi:
        check_csi_camera_support()
        return 0
    
    success = True
    
    if args.type in ["usb", "all"]:
        print("\nTesting USB cameras...")
        if not test_usb_camera(args.device_id, resolution, args.fps):
            success = False
    
    if args.type in ["csi", "all"]:
        print("\nTesting CSI cameras...")
        if not test_csi_camera(args.sensor_id, resolution, args.fps):
            success = False
    
    if args.type == "all":
        print("\nTesting camera manager...")
        if not test_camera_manager():
            success = False
    
    print("\n" + "=" * 40)
    if success:
        print("All camera tests passed!")
        return 0
    else:
        print("Some camera tests failed!")
        return 1


if __name__ == "__main__":
    sys.exit(main())
