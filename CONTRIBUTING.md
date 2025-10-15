# Contributing to SmartGate v2

Thank you for your interest in contributing to SmartGate v2! This document provides guidelines and information for contributors.

## Getting Started

### Prerequisites

- NVIDIA Jetson Orin Nano with JetPack 6.2
- Python 3.10+
- Git
- Basic understanding of computer vision and embedded systems

### Development Setup

1. **Fork and Clone**
   ```bash
   git clone https://github.com/your-username/SGv2.git
   cd SGv2
   ```

2. **Create Development Environment**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   pip install -r requirements-dev.txt  # Development dependencies
   ```

3. **Install Pre-commit Hooks**
   ```bash
   pre-commit install
   ```

## Development Guidelines

### Code Style

We follow Python PEP 8 style guidelines with some modifications:

- **Line Length**: 100 characters maximum
- **Indentation**: 4 spaces
- **Imports**: Grouped and sorted using isort
- **Type Hints**: Required for all function signatures
- **Documentation**: Docstrings for all public functions and classes

### Code Formatting

We use automated tools for code formatting:

```bash
# Format code
black src/
isort src/

# Check formatting
flake8 src/
mypy src/
```

### Testing

All code must include appropriate tests:

```bash
# Run tests
pytest tests/

# Run with coverage
pytest --cov=src tests/

# Run specific test
pytest tests/test_detection.py::test_yolo_detector
```

### Documentation

- **Code Documentation**: Use Google-style docstrings
- **API Documentation**: Update when adding new endpoints
- **User Documentation**: Update installation and usage guides
- **README**: Keep project overview current

## Contribution Types

### Bug Reports

When reporting bugs, please include:

1. **Environment Information**
   - Jetson model and JetPack version
   - Python version
   - Operating system details

2. **Reproduction Steps**
   - Clear, numbered steps
   - Expected vs actual behavior
   - Minimal reproduction case

3. **Logs and Screenshots**
   - Relevant log files
   - Error messages
   - Screenshots if applicable

4. **Additional Context**
   - Hardware configuration
   - Custom modifications
   - Related issues

### Feature Requests

For new features, please provide:

1. **Use Case Description**
   - Problem being solved
   - Target users
   - Expected benefits

2. **Proposed Solution**
   - High-level design
   - Implementation approach
   - Alternative solutions considered

3. **Implementation Details**
   - API changes required
   - Configuration changes
   - Backward compatibility

### Code Contributions

#### Pull Request Process

1. **Create Feature Branch**
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make Changes**
   - Write code following style guidelines
   - Add appropriate tests
   - Update documentation

3. **Test Changes**
   ```bash
   # Run all tests
   pytest tests/
   
   # Test on hardware
   python src/main/smartgate_controller.py
   ```

4. **Submit Pull Request**
   - Clear description of changes
   - Reference related issues
   - Include test results

#### Code Review Process

1. **Automated Checks**
   - Code formatting (Black, isort)
   - Linting (flake8, mypy)
   - Tests passing
   - Documentation updated

2. **Manual Review**
   - Code quality and style
   - Architecture and design
   - Performance implications
   - Security considerations

3. **Hardware Testing**
   - Test on Jetson Orin Nano
   - Verify all components work
   - Performance benchmarks

## Development Areas

### Core Components

#### Hardware Interfaces
- **GPIO Control**: PIR sensors, gate motors
- **Camera Integration**: USB camera support
- **Sensor Management**: Position feedback, safety sensors

#### AI/ML Pipeline
- **Object Detection**: YOLOv5 integration
- **Model Optimization**: TensorRT conversion
- **Performance Tuning**: Jetson-specific optimizations

#### System Architecture
- **Configuration Management**: JSON-based config
- **Logging System**: Structured logging
- **Error Handling**: Robust error recovery

### Web Application

#### Frontend
- **Dashboard**: Real-time monitoring
- **Gate Control**: Manual override interface
- **Statistics**: Performance metrics
- **Responsive Design**: Mobile-friendly interface

#### Backend
- **REST API**: HTTP endpoints
- **WebSocket**: Real-time communication
- **Authentication**: User management
- **Database**: SQLite integration

### Communication

#### MQTT Integration
- **Message Publishing**: System events
- **Topic Management**: Organized messaging
- **Reliability**: Connection handling

#### Network Services
- **Reverse Proxy**: Nginx configuration
- **SSL/TLS**: Secure communication
- **Load Balancing**: Multiple gate support

## Testing Guidelines

### Unit Tests

Test individual components in isolation:

```python
def test_pir_sensor_detection():
    """Test PIR sensor motion detection."""
    config = PIRSensorConfig(pin=7, debounce_time=0.5)
    sensor = PIRSensor(config)
    
    # Test motion detection
    assert not sensor.is_motion_detected()
    # Simulate motion
    sensor._handle_motion_state_change(True)
    assert sensor.is_motion_detected()
```

### Integration Tests

Test component interactions:

```python
def test_detection_pipeline():
    """Test complete detection pipeline."""
    controller = SmartGateController()
    controller.initialize()
    
    # Simulate motion detection
    # Verify camera activation
    # Check detection processing
    # Validate authorization decision
```

### Hardware Tests

Test on actual Jetson hardware:

```python
def test_gate_control_hardware():
    """Test gate control with real hardware."""
    # Requires actual gate hardware
    # Test motor control
    # Verify position sensors
    # Check safety features
```

### Performance Tests

Benchmark system performance:

```python
def test_detection_performance():
    """Test detection FPS and latency."""
    detector = YOLODetector(config)
    
    # Measure inference time
    # Check memory usage
    # Verify accuracy
```

## Documentation Standards

### Code Documentation

Use Google-style docstrings:

```python
def detect_objects(self, image: np.ndarray) -> List[Detection]:
    """
    Perform object detection on input image.
    
    Args:
        image: Input image as numpy array
        
    Returns:
        List of detected objects with bounding boxes and confidence scores
        
    Raises:
        ValueError: If image is invalid
        RuntimeError: If detection fails
    """
```

### API Documentation

Document all REST endpoints:

```python
@self.app.get("/api/gates/{gate_id}")
async def get_gate(gate_id: str):
    """
    Get specific gate information.
    
    Parameters:
        gate_id: Unique identifier for the gate
        
    Returns:
        JSON response with gate status and configuration
        
    Raises:
        HTTPException: 404 if gate not found
        HTTPException: 500 for server errors
    """
```

### User Documentation

Keep installation and usage guides current:

- **Installation**: Step-by-step setup instructions
- **Configuration**: Hardware and software configuration
- **Usage**: How to operate the system
- **Troubleshooting**: Common issues and solutions

## Release Process

### Version Numbering

We use semantic versioning (MAJOR.MINOR.PATCH):

- **MAJOR**: Breaking changes
- **MINOR**: New features, backward compatible
- **PATCH**: Bug fixes, backward compatible

### Release Checklist

1. **Code Quality**
   - All tests passing
   - Code formatted and linted
   - Documentation updated

2. **Hardware Testing**
   - Tested on Jetson Orin Nano
   - All components verified
   - Performance benchmarks

3. **Documentation**
   - Installation guide updated
   - Usage guide current
   - API documentation complete

4. **Release Notes**
   - New features listed
   - Bug fixes documented
   - Breaking changes highlighted

## Community Guidelines

### Code of Conduct

- **Be Respectful**: Treat all contributors with respect
- **Be Constructive**: Provide helpful feedback
- **Be Patient**: Allow time for responses
- **Be Professional**: Maintain professional communication

### Communication Channels

- **GitHub Issues**: Bug reports and feature requests
- **GitHub Discussions**: General questions and ideas
- **Pull Requests**: Code contributions and reviews
- **Documentation**: Help improve guides and examples

### Getting Help

1. **Check Documentation**: Review existing guides
2. **Search Issues**: Look for similar problems
3. **Ask Questions**: Use GitHub discussions
4. **Provide Context**: Include relevant information

## License

By contributing to SmartGate v2, you agree that your contributions will be licensed under the GPL v3 License.

## Recognition

Contributors will be recognized in:

- **README**: Listed as contributors
- **Release Notes**: Acknowledged for contributions
- **Documentation**: Credited for significant work

Thank you for contributing to SmartGate v2!
