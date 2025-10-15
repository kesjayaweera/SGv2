# SmartGate v2 Dockerfile for Jetson Orin Nano
# Based on NVIDIA L4T PyTorch image with JetPack 6.2

FROM nvcr.io/nvidia/l4t-pytorch:r35.2.1-pth2.0-py3

# Set environment variables
ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
ENV CUDA_VISIBLE_DEVICES=0

# Install system dependencies
RUN apt-get update && apt-get install -y \
    python3-pip \
    python3-dev \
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
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt /tmp/requirements.txt
RUN pip3 install --no-cache-dir -r /tmp/requirements.txt

# Install Jetson-specific packages
RUN pip3 install jetson-stats

# Install TensorRT Python bindings
RUN pip3 install tensorrt

# Install PyCUDA
RUN pip3 install pycuda

# Create application directory
WORKDIR /app

# Copy application code
COPY . /app/

# Create necessary directories
RUN mkdir -p logs data models models/classes web/static web/templates config

# Set up permissions
RUN groupadd -f -r gpio && \
    usermod -a -G gpio root

# Configure nginx
COPY docker/nginx.conf /etc/nginx/sites-available/default

# Configure MQTT
COPY docker/mosquitto.conf /etc/mosquitto/conf.d/smartgate.conf

# Create startup script
COPY docker/start.sh /start.sh
RUN chmod +x /start.sh

# Expose ports
EXPOSE 8000 1883

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/api/health || exit 1

# Start services
CMD ["/start.sh"]
