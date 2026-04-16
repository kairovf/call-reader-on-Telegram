"""
strategy/signal_validator.py — Validates parsed signals before execution.
"""
import time
from typing import Dict

from config.settings import MAX_SIGNAL_AGE
from core.logger import logger


def is_signal_fresh(timestamp: float) -> bool:
    """Check if a signal timestamp is within the allowed age window."""
    age = time.time() - timestamp
    if age > MAX_SIGNAL_AGE:
        logger.warning(f"SignalValidator: signal too old ({age:.0f}s > {MAX_SIGNAL_AGE}s)")
        return False
    return True


def validate_signal(signal: Dict) -> bool:
    """
    Run basic sanity checks on a parsed signal dict.
    Returns True if the signal is valid for execution.
    """
    required = ["symbol", "entry_low", "entry_high", "stop", "side"]
    for key in required:
        if key not in signal or signal[key] is None:
            logger.warning(f"SignalValidator: missing field '{key}'")
            return False

    if signal["entry_low"] >= signal["entry_high"]:
        logger.warning("SignalValidator: entry_low >= entry_high")
        return False

    if signal["side"] == "BUY" and signal["stop"] >= signal["entry_low"]:
        logger.warning("SignalValidator: LONG stop above entry_low")
        return False

    if signal["side"] == "SELL" and signal["stop"] <= signal["entry_high"]:
        logger.warning("SignalValidator: SHORT stop below entry_high")
        return False

    if not signal.get("targets"):
        logger.warning("SignalValidator: no targets defined")
        return False

    return True
