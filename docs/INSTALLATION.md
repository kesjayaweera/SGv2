# SmartGate v2 Installation Guide

This guide will help you install and configure SmartGate v2 on your NVIDIA Jetson Orin Nano with JetPack 6.2.

## Prerequisites

### Hardware Requirements
- NVIDIA Jetson Orin Nano
- Compatible camera modules (2 per gate)
- PIR motion sensors
- Gate control hardware (motors, sensors, relays)
- Network connectivity
- Adequate power supply

### Software Requirements
- JetPack 6.2 or later
- Ubuntu 22.04 LTS
- Python 3.10+
- CUDA 11.8+
- TensorRT 8.6+

## Installation Methods

### Method 1: Automated Installation (Recommended)

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd SGv2
   ```

2. **Run the installation script**
   ```bash
   chmod +x setup/install_requirements.sh
   ./setup/install_requirements.sh
   ```

3. **Configure the system**
   ```bash
   cp config/config.example.json config/config.json
   # Edit config/config.json with your hardware configuration
   ```

4. **Start the system**
   ```bash
   ./start_smartgate.sh
   ```

### Method 2: Docker Installation

1. **Build the Docker image**
   ```bash
   docker build -t smartgate-v2 .
   ```

2. **Run with Docker Compose**
   ```bash
   docker-compose up -d
   ```

3. **Access the web interface**
   - Open browser to `http://localhost:8000`

### Method 3: Manual Installation

1. **Install system dependencies**
   ```bash
   sudo apt update && sudo apt upgrade -y
   sudo apt install -y python3-pip python3-dev build-essential cmake git
   sudo apt install -y libopencv-dev python3-opencv nginx mosquitto
   ```

2. **Install Python dependencies**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Configure services**
   - Follow the configuration sections below

## Hardware Configuration

### GPIO Pin Configuration

The system uses the following GPIO pins by default:

| Component | Pin | Function |
|-----------|-----|----------|
| PIR Sensor | 7 | Motion detection input |
| Gate Open | 11 | Motor control output |
| Gate Close | 13 | Motor control output |
| Gate Stop | 15 | Motor control output |
| Open Sensor | 16 | Position feedback input |
| Close Sensor | 18 | Position feedback input |

### Camera Configuration

SmartGate v2 supports both USB and CSI MIPI cameras:

#### USB Cameras

1. **Connect cameras to USB ports**
2. **Test camera detection**
   ```bash
   ls /dev/video*
   ```

3. **Update camera configuration in `config/config.json`**
   ```json
   {
     "cameras": [
       {
         "id": "cam_001_1",
         "name": "USB Camera",
         "device_id": 0,
         "resolution": [1920, 1080],
         "fps": 30,
         "camera_type": "usb"
       }
     ]
   }
   ```

#### CSI MIPI Cameras

1. **Connect CSI cameras to MIPI CSI connector**
2. **Test camera detection**
   ```bash
   # Check if CSI cameras are detected
   ls /dev/video*
   # Test with GStreamer
   gst-launch-1.0 nvarguscamerasrc sensor-id=0 ! nvvidconv ! autovideosink
   ```

3. **Update camera configuration in `config/config.json`**
   ```json
   {
     "cameras": [
       {
         "id": "cam_001_1",
         "name": "CSI Camera",
         "device_id": 0,
         "resolution": [1920, 1080],
         "fps": 30,
         "camera_type": "csi",
         "sensor_id": 0,
         "capture_width": 1920,
         "capture_height": 1080,
         "display_width": 1920,
         "display_height": 1080,
         "framerate": 30
       }
     ]
   }
   ```

#### Camera Testing

Test both camera types:
```bash
# Test USB cameras
python src/test/test_cameras.py --type usb --device-id 0

# Test CSI cameras
python src/test/test_cameras.py --type csi --sensor-id 0

# List available cameras
python src/test/test_cameras.py --list

# Check CSI support
python src/test/test_cameras.py --check-csi
```

### Gate Control Hardware

1. **Motor Control**
   - Connect motor control relays to GPIO pins
   - Ensure proper power supply for motors
   - Install limit switches for position feedback

2. **Safety Features**
   - Install emergency stop switches
   - Configure safety timeouts in software
   - Test manual override functionality

## Configuration

### Main Configuration File

Edit `config/config.json` to match your hardware setup:

```json
{
  "system": {
    "name": "SmartGate v2",
    "debug": false,
    "log_level": "INFO"
  },
  "gates": [
    {
      "id": "gate_001",
      "name": "Main Entrance",
      "enabled": true,
      "pir_sensor": {
        "pin": 7,
        "debounce_time": 0.5
      },
      "cameras": [
        {
          "id": "cam_001_1",
          "device_id": 0,
          "resolution": [1920, 1080],
          "fps": 30
        }
      ],
      "gate_control": {
        "open_pin": 11,
        "close_pin": 13,
        "stop_pin": 15,
        "open_sensor_pin": 16,
        "close_sensor_pin": 18,
        "open_duration": 5.0,
        "close_duration": 5.0
      }
    }
  ],
  "authorization": {
    "rules": [
      {
        "objects": ["dog", "authorized_dog"],
        "action": "OPEN",
        "priority": 1
      },
      {
        "objects": ["cat", "unauthorized_cat"],
        "action": "CLOSE",
        "priority": 2
      }
    ],
    "default_action": "CLOSE"
  }
}
```

### Model Configuration

1. **Download YOLOv5 model**
   ```bash
   # Download pre-trained model
   wget https://github.com/ultralytics/yolov5/releases/download/v7.0/yolov5s.pt
   
   # Convert to TensorRT engine (requires TensorRT)
   python convert_to_tensorrt.py yolov5s.pt
   ```

2. **Update model configuration**
   ```json
   {
     "model": {
       "path": "models/yolov5s.engine",
       "classes": "models/classes/yolov5s.txt",
       "confidence": 0.5,
       "input_size": [640, 640]
     }
   }
   ```

### Network Configuration

1. **MQTT Configuration**
   ```json
   {
     "network": {
       "mqtt": {
         "broker_host": "localhost",
         "broker_port": 1883,
         "client_id": "smartgate_v2"
       }
     }
   }
   ```

2. **Web Server Configuration**
   ```json
   {
     "network": {
       "web_server": {
         "host": "0.0.0.0",
         "port": 8000
       }
     }
   }
   ```

## Service Management

### Systemd Service

The installation script creates a systemd service for automatic startup:

```bash
# Start service
sudo systemctl start smartgate

# Stop service
sudo systemctl stop smartgate

# Enable auto-start
sudo systemctl enable smartgate

# Check status
sudo systemctl status smartgate

# View logs
journalctl -u smartgate -f
```

### Manual Control

```bash
# Start manually
./start_smartgate.sh

# Stop manually
./stop_smartgate.sh

# View logs
tail -f logs/smartgate.log
```

## Testing and Validation

### Hardware Tests

1. **Test PIR sensors**
   ```bash
   python src/test/test_pir_sensor.py
   ```

2. **Test cameras**
   ```bash
   python src/test/test_cameras.py
   ```

3. **Test gate control**
   ```bash
   python src/test/test_gate_control.py
   ```

### System Tests

1. **Test detection pipeline**
   ```bash
   python src/test/test_detection.py
   ```

2. **Test web interface**
   - Open browser to `http://localhost:8000`
   - Verify all gates are visible
   - Test manual gate control

3. **Test MQTT communication**
   ```bash
   mosquitto_sub -h localhost -t "smartgate/#"
   ```

## Troubleshooting

### Common Issues

1. **GPIO Permission Errors**
   ```bash
   sudo usermod -a -G gpio $USER
   # Log out and back in
   ```

2. **Camera Not Detected**
   ```bash
   # Check USB connections
   lsusb
   # Check video devices
   ls /dev/video*
   ```

3. **TensorRT Model Issues**
   ```bash
   # Verify TensorRT installation
   python -c "import tensorrt; print(tensorrt.__version__)"
   # Check model file
   ls -la models/yolov5s.engine
   ```

4. **Web Interface Not Accessible**
   ```bash
   # Check if service is running
   sudo systemctl status smartgate
   # Check port binding
   netstat -tlnp | grep 8000
   ```

### Log Analysis

1. **System logs**
   ```bash
   tail -f logs/smartgate.log
   ```

2. **Service logs**
   ```bash
   journalctl -u smartgate -f
   ```

3. **Nginx logs**
   ```bash
   tail -f /var/log/nginx/access.log
   tail -f /var/log/nginx/error.log
   ```

## Performance Optimization

### GPU Optimization

1. **Enable maximum performance mode**
   ```bash
   sudo nvpmodel -m 0
   sudo jetson_clocks
   ```

2. **Monitor GPU usage**
   ```bash
   sudo tegrastats
   ```

### Memory Optimization

1. **Increase swap space**
   ```bash
   sudo fallocate -l 4G /swapfile
   sudo chmod 600 /swapfile
   sudo mkswap /swapfile
   sudo swapon /swapfile
   ```

2. **Optimize Python memory usage**
   - Adjust `gpu_memory_fraction` in config
   - Use frame skipping for lower FPS requirements

## Security Considerations

1. **Change default passwords**
2. **Enable MQTT authentication**
3. **Use HTTPS for web interface**
4. **Restrict network access**
5. **Regular security updates**

## Support

For additional support:
- Check the troubleshooting section
- Review system logs
- Consult the documentation
- Open an issue on GitHub
