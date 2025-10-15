# SmartGate v2 Usage Guide

This guide explains how to use and operate the SmartGate v2 system.

## System Overview

SmartGate v2 is an intelligent gate control system that uses computer vision and AI to automatically control gates based on detected animals. The system consists of:

- **Motion Detection**: PIR sensors detect movement
- **Computer Vision**: Dual cameras capture video feeds
- **AI Processing**: YOLOv5 with TensorRT processes images
- **Authorization**: Rule-based system determines gate actions
- **Gate Control**: Automated motor control with safety features
- **Web Interface**: Real-time monitoring and manual control
- **MQTT Communication**: Distributed system communication

## Web Interface

### Dashboard

Access the web interface at `http://your-jetson-ip:8000`

The dashboard provides:

1. **System Status**
   - Overall system state
   - Uptime information
   - Connection status

2. **Gate Overview**
   - All configured gates
   - Real-time status for each gate
   - Motion detection status
   - Camera feed status

3. **Statistics**
   - Total detections
   - Authorization decisions
   - Detection FPS
   - Active gates count

4. **System Logs**
   - Real-time log display
   - Filtered by log level
   - Timestamp information

### Gate Control

#### Manual Gate Control

1. **Access Control Panel**
   - Click "Control" button on any gate card
   - Modal dialog opens with control options

2. **Available Actions**
   - **Open Gate**: Manually open the gate
   - **Close Gate**: Manually close the gate
   - **Stop Gate**: Stop current gate operation

3. **Safety Features**
   - All manual commands are logged
   - Emergency stop functionality
   - Position feedback monitoring

#### Automatic Operation

The system operates automatically when:

1. **Motion Detected**
   - PIR sensor triggers
   - Cameras activate
   - Detection pipeline starts

2. **Object Detection**
   - YOLOv5 processes video frames
   - Objects are identified and classified
   - Confidence scores calculated

3. **Authorization Decision**
   - Rules engine evaluates detected objects
   - Priority-based decision making
   - Cooldown periods applied

4. **Gate Action**
   - Gate opens for authorized animals
   - Gate remains closed for unauthorized animals
   - Action logged to database

## Configuration Management

### Authorization Rules

Authorization rules determine how the system responds to detected objects:

```json
{
  "authorization": {
    "rules": [
      {
        "objects": ["dog", "authorized_dog"],
        "action": "OPEN",
        "priority": 1,
        "cooldown_period": 10.0
      },
      {
        "objects": ["cat", "unauthorized_cat"],
        "action": "CLOSE",
        "priority": 2,
        "cooldown_period": 5.0
      }
    ],
    "default_action": "CLOSE"
  }
}
```

#### Rule Properties

- **objects**: List of object classes that trigger this rule
- **action**: Action to take (OPEN, CLOSE, IGNORE)
- **priority**: Higher priority rules take precedence
- **cooldown_period**: Time to wait before rule can trigger again

#### Adding New Rules

1. **Edit Configuration**
   ```bash
   nano config/config.json
   ```

2. **Add Rule**
   ```json
   {
     "objects": ["deer", "wild_animal"],
     "action": "CLOSE",
     "priority": 3,
     "cooldown_period": 30.0
   }
   ```

3. **Restart System**
   ```bash
   sudo systemctl restart smartgate
   ```

### Camera Configuration

#### Adding Cameras

SmartGate v2 supports both USB and CSI MIPI cameras:

##### USB Cameras

1. **Physical Connection**
   - Connect camera to USB port
   - Note device ID: `ls /dev/video*`

2. **Update Configuration**
   ```json
   {
     "cameras": [
       {
         "id": "cam_001_1",
         "name": "Front Camera",
         "device_id": 0,
         "resolution": [1920, 1080],
         "fps": 30,
         "camera_type": "usb"
       }
     ]
   }
   ```

##### CSI MIPI Cameras

1. **Physical Connection**
   - Connect camera to MIPI CSI connector
   - Note sensor ID (typically 0, 1, 2, etc.)

2. **Update Configuration**
   ```json
   {
     "cameras": [
       {
         "id": "cam_001_1",
         "name": "Front Camera",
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

3. **Test Camera**
   ```bash
   # Test USB camera
   python src/test/test_cameras.py --type usb --device-id 0
   
   # Test CSI camera
   python src/test/test_cameras.py --type csi --sensor-id 0
   
   # List all available cameras
   python src/test/test_cameras.py --list
   ```

#### Camera Settings

##### USB Camera Settings
- **resolution**: Video resolution [width, height]
- **fps**: Frames per second
- **device_id**: USB device identifier
- **camera_type**: "usb"
- **auto_exposure**: Enable/disable auto exposure
- **brightness**: Brightness adjustment (-100 to 100)
- **contrast**: Contrast adjustment (-100 to 100)

##### CSI Camera Settings
- **camera_type**: "csi"
- **sensor_id**: CSI sensor identifier (0, 1, 2, etc.)
- **capture_width/height**: Native capture resolution
- **display_width/height**: Display/processing resolution
- **framerate**: Capture frame rate
- **resolution**: Legacy field (use capture_width/height)

### Gate Configuration

#### Hardware Setup

1. **Motor Control Pins**
   ```json
   {
     "gate_control": {
       "open_pin": 11,
       "close_pin": 13,
       "stop_pin": 15
     }
   }
   ```

2. **Position Sensors**
   ```json
   {
     "gate_control": {
       "open_sensor_pin": 16,
       "close_sensor_pin": 18
     }
   }
   ```

3. **Timing Configuration**
   ```json
   {
     "gate_control": {
       "open_duration": 5.0,
       "close_duration": 5.0,
       "safety_timeout": 30.0
     }
   }
   ```

## Monitoring and Maintenance

### Real-time Monitoring

#### Web Dashboard

- **Live Status**: Real-time gate and camera status
- **Statistics**: Detection and authorization metrics
- **Logs**: System events and errors
- **Controls**: Manual gate operation

#### Command Line Monitoring

```bash
# System status
sudo systemctl status smartgate

# Live logs
journalctl -u smartgate -f

# GPU monitoring
sudo tegrastats

# Network monitoring
netstat -tlnp | grep 8000
```

### Performance Monitoring

#### Detection Performance

- **FPS**: Frames processed per second
- **Latency**: Detection processing time
- **Accuracy**: Detection confidence scores
- **Throughput**: Objects detected per minute

#### System Performance

- **CPU Usage**: Processor utilization
- **GPU Usage**: Graphics processing utilization
- **Memory Usage**: RAM and VRAM consumption
- **Network**: MQTT and web traffic

### Maintenance Tasks

#### Daily Tasks

1. **Check System Status**
   - Verify all gates operational
   - Check camera feeds
   - Review error logs

2. **Monitor Performance**
   - Check detection FPS
   - Verify authorization accuracy
   - Monitor system resources

#### Weekly Tasks

1. **Clean Camera Lenses**
   - Remove dirt and debris
   - Check for condensation
   - Verify clear field of view

2. **Test Gate Operation**
   - Manual open/close test
   - Verify position sensors
   - Check safety features

3. **Review Logs**
   - Analyze detection patterns
   - Check for recurring errors
   - Review authorization decisions

#### Monthly Tasks

1. **Database Maintenance**
   ```bash
   # Clean old data
   python -c "from src.database.models import DatabaseManager; db = DatabaseManager(); db.cleanup_old_data(30)"
   ```

2. **System Updates**
   ```bash
   sudo apt update && sudo apt upgrade
   ```

3. **Hardware Inspection**
   - Check cable connections
   - Inspect motor operation
   - Verify sensor alignment

## Troubleshooting

### Common Issues

#### Gate Not Responding

1. **Check GPIO Connections**
   ```bash
   # Test GPIO pins
   python src/test/test_gate_control.py
   ```

2. **Verify Power Supply**
   - Check motor power
   - Verify relay operation
   - Test limit switches

3. **Review Logs**
   ```bash
   tail -f logs/smartgate.log | grep gate
   ```

#### Camera Issues

1. **Check USB Connection**
   ```bash
   lsusb
   ls /dev/video*
   ```

2. **Test Camera Access**
   ```bash
   python src/test/test_cameras.py
   ```

3. **Adjust Camera Settings**
   - Reduce resolution
   - Lower FPS
   - Adjust exposure

#### Detection Problems

1. **Check Model File**
   ```bash
   ls -la models/yolov5s.engine
   ```

2. **Verify TensorRT**
   ```bash
   python -c "import tensorrt; print(tensorrt.__version__)"
   ```

3. **Adjust Confidence Threshold**
   ```json
   {
     "model": {
       "confidence": 0.3
     }
   }
   ```

### Performance Issues

#### Low Detection FPS

1. **Reduce Input Resolution**
   ```json
   {
     "model": {
       "input_size": [416, 416]
     }
   }
   ```

2. **Enable Frame Skipping**
   ```json
   {
     "performance": {
       "frame_skip": 3
     }
   }
   ```

3. **Optimize GPU Settings**
   ```bash
   sudo nvpmodel -m 0
   sudo jetson_clocks
   ```

#### High Memory Usage

1. **Reduce GPU Memory Fraction**
   ```json
   {
     "performance": {
       "gpu_memory_fraction": 0.6
     }
   }
   ```

2. **Limit Detection History**
   - Reduce database retention
   - Clear old logs
   - Optimize model loading

## Advanced Usage

### Custom Models

#### Training Custom YOLOv5 Model

1. **Prepare Dataset**
   ```bash
   # Organize images and labels
   mkdir custom_dataset
   # Follow YOLOv5 format
   ```

2. **Train Model**
   ```bash
   python train.py --data custom_dataset.yaml --weights yolov5s.pt --epochs 100
   ```

3. **Convert to TensorRT**
   ```bash
   python convert_to_tensorrt.py custom_model.pt
   ```

#### Model Optimization

1. **Quantization**
   - Use FP16 precision
   - Enable INT8 quantization
   - Optimize for Jetson hardware

2. **Pruning**
   - Remove unnecessary layers
   - Reduce model size
   - Maintain accuracy

### API Integration

#### REST API Endpoints

```bash
# Get system status
curl http://localhost:8000/api/status

# Get gate information
curl http://localhost:8000/api/gates

# Control gate manually
curl -X POST "http://localhost:8000/api/gates/gate_001/control?action=open"

# Get statistics
curl http://localhost:8000/api/statistics
```

#### WebSocket API

```javascript
// Connect to WebSocket
const ws = new WebSocket('ws://localhost:8000/ws');

// Listen for status updates
ws.onmessage = function(event) {
    const message = JSON.parse(event.data);
    if (message.type === 'status_update') {
        console.log('System status:', message.data);
    }
};

// Send commands
ws.send(JSON.stringify({
    type: 'subscribe',
    events: ['gate_status', 'detection_results']
}));
```

### MQTT Integration

#### Publishing Data

The system automatically publishes:

- Gate status changes
- Detection results
- Authorization decisions
- System health metrics

#### Subscribing to Events

```bash
# Subscribe to all events
mosquitto_sub -h localhost -t "smartgate/#"

# Subscribe to specific gate
mosquitto_sub -h localhost -t "smartgate/gates/gate_001/status"

# Subscribe to detections
mosquitto_sub -h localhost -t "smartgate/detection/results"
```

## Best Practices

### Security

1. **Change Default Passwords**
2. **Enable MQTT Authentication**
3. **Use HTTPS for Web Interface**
4. **Restrict Network Access**
5. **Regular Security Updates**

### Performance

1. **Optimize Camera Settings**
2. **Use Appropriate Model Size**
3. **Monitor Resource Usage**
4. **Regular System Maintenance**
5. **Database Cleanup**

### Reliability

1. **Redundant Power Supplies**
2. **UPS for Critical Systems**
3. **Regular Backup Procedures**
4. **Monitoring and Alerting**
5. **Emergency Procedures**

## Support and Resources

- **Documentation**: Check docs/ directory
- **Logs**: Review system logs for errors
- **Community**: GitHub issues and discussions
- **Hardware**: NVIDIA Jetson documentation
- **Models**: YOLOv5 and TensorRT guides
