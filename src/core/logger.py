"""
[SPEC 01] Logger - Unified Logging Module
Provides unified logging functionality for the entire system

Features:
- Session-based log files: logs/system/system_YYYYMMDD_HHMMSS.log
- Real-time log file: logs/system.log (latest session)
- Rich console output with colors
- Detailed file logging with timestamps
"""

import logging
from datetime import datetime
from pathlib import Path
from logging.handlers import RotatingFileHandler
from rich.logging import RichHandler
from typing import Optional

# Global variable to store current session log path
_current_session_log: Optional[Path] = None


def setup_logger(
    name: str = "ytauto",
    log_dir: str = "logs",
    level: str = "DEBUG",
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
) -> logging.Logger:
    """
    Setup logger with session-based log files

    Args:
        name: Logger name
        log_dir: Log directory
        level: Log level (DEBUG, INFO, WARNING, ERROR)
        max_bytes: Max size per log file (for rotation)
        backup_count: Number of backup files to keep

    Returns:
        Configured Logger instance

    Log Structure:
        logs/
        ├── system/
        │   ├── system_20251128_153000.log  # Session 1
        │   ├── system_20251128_160000.log  # Session 2
        │   └── ...
        └── system.log                       # Latest session (real-time)
    """
    global _current_session_log

    # Create log directories
    log_path = Path(log_dir)
    system_log_dir = log_path / "system"
    log_path.mkdir(parents=True, exist_ok=True)
    system_log_dir.mkdir(parents=True, exist_ok=True)

    # Generate session-based filename
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_log_file = system_log_dir / f"system_{timestamp}.log"
    _current_session_log = session_log_file

    # Real-time log file (for easy monitoring with tail -f)
    realtime_log_file = log_path / "system.log"

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper()))

    # Avoid duplicate handlers
    if not root_logger.handlers:
        # File Handler 1: Session-based log (detailed)
        session_handler = logging.FileHandler(session_log_file, encoding="utf-8")
        session_handler.setLevel(logging.DEBUG)
        file_formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        session_handler.setFormatter(file_formatter)

        # File Handler 2: Real-time log (for monitoring)
        realtime_handler = RotatingFileHandler(
            realtime_log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        realtime_handler.setLevel(logging.DEBUG)
        realtime_handler.setFormatter(file_formatter)

        # Console Handler (Rich formatted output)
        console_handler = RichHandler(
            rich_tracebacks=True, markup=True, show_time=False, show_path=False
        )
        console_handler.setLevel(getattr(logging, level.upper()))

        # Add handlers to root logger
        root_logger.addHandler(session_handler)
        root_logger.addHandler(realtime_handler)
        root_logger.addHandler(console_handler)

    # Return named logger
    logger = logging.getLogger(name)
    return logger


def get_current_session_log() -> Optional[Path]:
    """
    Get the current session log file path

    Returns:
        Path to current session log file, or None if not initialized
    """
    return _current_session_log


def get_module_logger(module_name: str) -> logging.Logger:
    """
    Get module-specific logger

    Args:
        module_name: Module name (e.g., 'network', 'subscription')

    Returns:
        Logger instance with module prefix
    """
    return logging.getLogger(f"ytauto.{module_name}")
