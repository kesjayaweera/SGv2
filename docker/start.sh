#!/bin/bash

# SmartGate v2 Docker startup script

set -e

echo "Starting SmartGate v2 services..."

# Start MQTT broker
echo "Starting MQTT broker..."
mosquitto -c /etc/mosquitto/conf.d/smartgate.conf -d

# Start nginx
echo "Starting nginx..."
nginx

# Wait for services to start
sleep 5

# Start SmartGate application
echo "Starting SmartGate application..."
cd /app
python3 src/main/smartgate_controller.py
