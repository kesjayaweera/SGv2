"""
Logging configuration for SmartGate v2.
Provides structured logging with file rotation and console output.
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Optional
import structlog
from colorama import init, Fore, Style

# Initialize colorama for colored console output
init(autoreset=True)


class ColoredFormatter(logging.Formatter):
    """Custom formatter with colored output for console."""
    
    COLORS = {
        'DEBUG': Fore.CYAN,
        'INFO': Fore.GREEN,
        'WARNING': Fore.YELLOW,
        'ERROR': Fore.RED,
        'CRITICAL': Fore.MAGENTA + Style.BRIGHT,
    }
    
    def format(self, record):
        log_color = self.COLORS.get(record.levelname, '')
        record.levelname = f"{log_color}{record.levelname}{Style.RESET_ALL}"
        return super().format(record)


class SmartGateLogger:
    """Centralized logging system for SmartGate v2."""
    
    def __init__(self, config: Optional[dict] = None):
        self.config = config or {
            'level': 'INFO',
            'file': 'logs/smartgate.log',
            'max_size': '10MB',
            'backup_count': 5,
            'format': '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        }
        
        self.logger = None
        self._setup_logging()
    
    def _setup_logging(self):
        """Set up logging configuration."""
        # Create logs directory if it doesn't exist
        log_file = Path(self.config['file'])
        log_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Configure structlog
        structlog.configure(
            processors=[
                structlog.stdlib.filter_by_level,
                structlog.stdlib.add_logger_name,
                structlog.stdlib.add_log_level,
                structlog.stdlib.PositionalArgumentsFormatter(),
                structlog.processors.TimeStamper(fmt="iso"),
                structlog.processors.StackInfoRenderer(),
                structlog.processors.format_exc_info,
                structlog.processors.UnicodeDecoder(),
                structlog.processors.JSONRenderer()
            ],
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )
        
        # Create logger
        self.logger = structlog.get_logger()
        
        # Set up file handler with rotation
        max_bytes = self._parse_size(self.config['max_size'])
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=self.config['backup_count']
        )
        file_handler.setLevel(getattr(logging, self.config['level'].upper()))
        file_handler.setFormatter(logging.Formatter(self.config['format']))
        
        # Set up console handler with colors
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, self.config['level'].upper()))
        console_handler.setFormatter(ColoredFormatter(self.config['format']))
        
        # Configure root logger
        root_logger = logging.getLogger()
        root_logger.setLevel(getattr(logging, self.config['level'].upper()))
        root_logger.addHandler(file_handler)
        root_logger.addHandler(console_handler)
        
        # Remove default handlers to avoid duplicate logs
        for handler in root_logger.handlers[:]:
            if isinstance(handler, logging.StreamHandler) and handler != console_handler:
                root_logger.removeHandler(handler)
    
    def _parse_size(self, size_str: str) -> int:
        """Parse size string like '10MB' to bytes."""
        size_str = size_str.upper()
        if size_str.endswith('KB'):
            return int(size_str[:-2]) * 1024
        elif size_str.endswith('MB'):
            return int(size_str[:-2]) * 1024 * 1024
        elif size_str.endswith('GB'):
            return int(size_str[:-2]) * 1024 * 1024 * 1024
        else:
            return int(size_str)
    
    def get_logger(self, name: str = None) -> structlog.BoundLogger:
        """Get a logger instance."""
        if name:
            return structlog.get_logger(name)
        return self.logger
    
    def set_level(self, level: str):
        """Set logging level."""
        level = level.upper()
        if hasattr(logging, level):
            logging.getLogger().setLevel(getattr(logging, level))
            self.config['level'] = level
    
    def add_file_handler(self, filename: str, level: str = 'INFO'):
        """Add additional file handler."""
        log_file = Path(filename)
        log_file.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.FileHandler(log_file)
        file_handler.setLevel(getattr(logging, level.upper()))
        file_handler.setFormatter(logging.Formatter(self.config['format']))
        
        logging.getLogger().addHandler(file_handler)
    
    def log_system_info(self):
        """Log system information."""
        import platform
        import psutil
        
        self.logger.info(
            "System information",
            platform=platform.platform(),
            python_version=platform.python_version(),
            cpu_count=psutil.cpu_count(),
            memory_total=psutil.virtual_memory().total,
            disk_usage=psutil.disk_usage('/').percent
        )


# Global logger instance
logger_manager = SmartGateLogger()


def get_logger(name: str = None) -> structlog.BoundLogger:
    """Get a logger instance."""
    return logger_manager.get_logger(name)


def setup_logging(config: dict):
    """Set up logging with custom configuration."""
    global logger_manager
    logger_manager = SmartGateLogger(config)
    return logger_manager
