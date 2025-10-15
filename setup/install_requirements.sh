#!/bin/bash

# SmartGate v2 - Installation Script for Jetson Orin Nano
# Compatible with JetPack 6.2 and Python 3.10+

set -e

echo "=========================================="
echo "SmartGate v2 Installation Script"
echo "Jetson Orin Nano - JetPack 6.2"
echo "=========================================="

# Check if running on Jetson
if [ ! -f /etc/nv_tegra_release ]; then
    echo "Warning: This script is designed for NVIDIA Jetson devices"
    echo "Some features may not work on non-Jetson systems"
fi

# Update system packages
echo "Updating system packages..."
sudo apt update && sudo apt upgrade -y

# Install system dependencies
echo "Installing system dependencies..."
sudo apt install -y \
    python3-pip \
    python3-dev \
    python3-venv \
    build-essential \
    cmake \
    git \
    curl \
    wget \
    unzip \
    libjpeg-dev \
    libpng-dev \
    libtiff-dev \
    libavcodec-dev \
    libavformat-dev \
    libswscale-dev \
    libv4l-dev \
    libxvidcore-dev \
    libx264-dev \
    libgtk-3-dev \
    libatlas-base-dev \
    gfortran \
    libhdf5-dev \
    pkg-config \
    libopencv-dev \
    python3-opencv \
    nginx \
    mosquitto \
    mosquitto-clients \
    sqlite3 \
    libsqlite3-dev \
    gstreamer1.0-tools \
    gstreamer1.0-plugins-base \
    gstreamer1.0-plugins-good \
    gstreamer1.0-plugins-bad \
    gstreamer1.0-plugins-ugly \
    gstreamer1.0-libav \
    libgstreamer1.0-dev \
    libgstreamer-plugins-base1.0-dev \
    libgstreamer-plugins-bad1.0-dev

# Install Python dependencies
echo "Installing Python dependencies..."

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install PyTorch for Jetson (if available)
echo "Installing PyTorch for Jetson..."
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118

# Install other Python packages
pip install -r requirements.txt

# Install Jetson-specific packages
echo "Installing Jetson-specific packages..."
pip install jetson-stats

# Install TensorRT Python bindings (if available)
echo "Installing TensorRT Python bindings..."
pip install tensorrt

# Install PyCUDA
echo "Installing PyCUDA..."
pip install pycuda

# Create necessary directories
echo "Creating project directories..."
mkdir -p logs
mkdir -p data
mkdir -p models
mkdir -p models/classes
mkdir -p web/static
mkdir -p web/templates
mkdir -p config

# Set up permissions
echo "Setting up permissions..."
sudo usermod -a -G dialout $USER
sudo usermod -a -G gpio $USER

# Configure GPIO permissions
echo "Configuring GPIO permissions..."
sudo groupadd -f -r gpio
sudo usermod -a -G gpio $USER

# Create systemd service file
echo "Creating systemd service..."
sudo tee /etc/systemd/system/smartgate.service > /dev/null <<EOF
[Unit]
Description=SmartGate v2 Service
After=network.target

[Service]
Type=simple
User=$USER
WorkingDirectory=$(pwd)
Environment=PATH=$(pwd)/venv/bin
ExecStart=$(pwd)/venv/bin/python src/main/smartgate_controller.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# Configure nginx for reverse proxy
echo "Configuring nginx..."
sudo tee /etc/nginx/sites-available/smartgate > /dev/null <<EOF
server {
    listen 80;
    server_name smartgate.local;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }

    location /ws {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
}
EOF

# Enable nginx site
sudo ln -sf /etc/nginx/sites-available/smartgate /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx

# Configure MQTT broker
echo "Configuring MQTT broker..."
sudo tee /etc/mosquitto/conf.d/smartgate.conf > /dev/null <<EOF
# SmartGate MQTT Configuration
listener 1883
allow_anonymous true
persistence true
persistence_location /var/lib/mosquitto/
log_dest file /var/log/mosquitto/mosquitto.log
log_type error
log_type warning
log_type notice
log_type information
EOF

# Restart MQTT broker
sudo systemctl restart mosquitto
sudo systemctl enable mosquitto

# Create configuration file from example
echo "Creating configuration file..."
if [ ! -f config/config.json ]; then
    cp config/config.example.json config/config.json
    echo "Configuration file created from example"
    echo "Please edit config/config.json to match your hardware setup"
fi

# Set up log rotation
echo "Setting up log rotation..."
sudo tee /etc/logrotate.d/smartgate > /dev/null <<EOF
$(pwd)/logs/*.log {
    daily
    missingok
    rotate 7
    compress
    delaycompress
    notifempty
    create 644 $USER $USER
}
EOF

# Create startup script
echo "Creating startup script..."
tee start_smartgate.sh > /dev/null <<EOF
#!/bin/bash
cd $(pwd)
source venv/bin/activate
python src/main/smartgate_controller.py
EOF

chmod +x start_smartgate.sh

# Create stop script
echo "Creating stop script..."
tee stop_smartgate.sh > /dev/null <<EOF
#!/bin/bash
sudo systemctl stop smartgate
EOF

chmod +x stop_smartgate.sh

# Enable systemd service
echo "Enabling systemd service..."
sudo systemctl daemon-reload
sudo systemctl enable smartgate

echo "=========================================="
echo "Installation completed successfully!"
echo "=========================================="
echo ""
echo "Next steps:"
echo "1. Edit config/config.json to match your hardware setup"
echo "2. Test the system: ./start_smartgate.sh"
echo "3. Enable auto-start: sudo systemctl start smartgate"
echo "4. Access web interface: http://localhost:8000"
echo "5. View logs: tail -f logs/smartgate.log"
echo ""
echo "Hardware setup:"
echo "- Connect PIR sensors to GPIO pins as configured"
echo "- Connect cameras to USB ports"
echo "- Connect gate control hardware to GPIO pins"
echo "- Ensure proper power supply for all components"
echo ""
echo "For support, check the README.md file"
