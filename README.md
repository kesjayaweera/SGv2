# SmartGate v2 - Jetson Orin Nano Architecture

[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB.svg?style=flat&logo=python&logoColor=white)](https://www.python.org)
[![JetPack](https://img.shields.io/badge/JetPack-6.2-green.svg)](https://developer.nvidia.com/embedded/jetpack)
[![Jetson Orin Nano](https://img.shields.io/badge/Jetson-Orin%20Nano-orange.svg)](https://developer.nvidia.com/embedded/jetson-orin-nano)

## Overview

SmartGate v2 is a next-generation intelligent gate control system designed for the NVIDIA Jetson Orin Nano. This system utilizes real-time object detection with YOLOv5 and TensorRT optimization to automatically control gates based on authorized animal detection.

## Features

- **Motion Detection**: PIR sensor integration for efficient motion detection
- **Dual Camera Support**: Two cameras per gate (USB or CSI MIPI) for comprehensive monitoring
- **YOLOv5 Detection**: Real-time animal detection with TensorRT optimization
- **Multi-Gate Management**: Web-based interface for managing multiple gates
- **Manual Override**: Remote control capabilities through web interface
- **Reverse Proxy**: Secure access to multiple gate systems
- **MQTT Communication**: Distributed system communication
- **Authorization System**: Configurable animal authorization rules

## Architecture

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Gate System 1 │    │   Gate System 2 │    │   Gate System N │
│                 │    │                 │    │                 │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │ PIR Sensor  │ │    │ │ PIR Sensor  │ │    │ │ PIR Sensor  │ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │ Camera 1&2  │ │    │ │ Camera 1&2  │ │    │ │ Camera 1&2  │ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │ YOLOv5 TRT  │ │    │ │ YOLOv5 TRT  │ │    │ │ YOLOv5 TRT  │ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
│ ┌─────────────┐ │    │ ┌─────────────┐ │    │ ┌─────────────┐ │
│ │ Gate Control│ │    │ │ Gate Control│ │    │ │ Gate Control│ │
│ └─────────────┘ │    │ └─────────────┘ │    │ └─────────────┘ │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────────┐
                    │   MQTT Broker   │
                    └─────────────────┘
                                 │
                    ┌─────────────────┐
                    │  Reverse Proxy  │
                    │   (Nginx)       │
                    └─────────────────┘
                                 │
                    ┌─────────────────┐
                    │   Web App       │
                    │   (FastAPI)     │
                    └─────────────────┘
```

## Requirements

### Hardware
- NVIDIA Jetson Orin Nano
- Compatible camera modules (2 per gate) - USB or CSI MIPI
- PIR motion sensors
- Gate control hardware (motors, sensors)
- Network connectivity

### Software
- JetPack 6.2 or later
- Python 3.10+
- Ubuntu 22.04 LTS
- Docker (optional)

## Quick Start

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd SGv2
   ```

2. **Install dependencies**
   ```bash
   ./setup/install_requirements.sh
   ```

3. **Configure the system**
   ```bash
   cp config/config.example.json config/config.json
   # Edit config.json with your specific settings
   ```

4. **Run the system**
   ```bash
   python src/main/main.py
   ```

## Configuration

The system is configured through `config/config.json`. Key configuration sections:

- **Model**: YOLOv5 model path and settings
- **Gates**: Individual gate configurations
- **Cameras**: Camera settings for each gate
- **Authorization**: Animal authorization rules
- **Network**: MQTT and web server settings

## Web Interface

Access the web interface at `http://your-jetson-ip:8000` to:
- Monitor all gates in real-time
- View camera feeds
- Manually control gates
- Configure authorization rules
- View system logs and statistics

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for development guidelines.

## License

This project is licensed under the GPL v3 License - see the [LICENSE](LICENSE) file for details.

## Support

For support and questions, please open an issue on GitHub or contact the development team.
