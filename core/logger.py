"""
core/logger.py — Structured logging for the trading system.
Outputs to both console and rotating file.
"""
import logging
import sys
from logging.handlers import RotatingFileHandler


def setup_logger(name: str = "signal_bot") -> logging.Logger:
    _logger = logging.getLogger(name)

    if _logger.handlers:
        return _logger

    _logger.setLevel(logging.DEBUG)

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    _logger.addHandler(console)

    # File handler (rotate at 10 MB, keep 5 backups)
    try:
        file_handler = RotatingFileHandler(
            "trading_bot.log", maxBytes=10_485_760, backupCount=5
        )
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(fmt)
        _logger.addHandler(file_handler)
    except PermissionError:
        pass

    return _logger


logger = setup_logger()
