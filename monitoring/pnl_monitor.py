"""
monitoring/pnl_monitor.py — Real-time PnL tracking.
"""
from typing import Dict

from core.logger import logger


class PnLMonitor:
    """Tracks per-symbol unrealized PnL and aggregates totals."""

    def __init__(self) -> None:
        self._state: Dict[str, float] = {}

    def update(self, symbol: str, pnl: float) -> None:
        prev = self._state.get(symbol, 0)
        self._state[symbol] = pnl

        # Log significant changes (> $1 or > 10% change)
        if abs(pnl - prev) > 1.0 or (prev != 0 and abs((pnl - prev) / prev) > 0.1):
            logger.info(f"PnLMonitor: {symbol} PnL={pnl:+.4f} (was {prev:+.4f})")

    def get(self, symbol: str) -> float:
        return self._state.get(symbol, 0)

    @property
    def total_unrealized(self) -> float:
        return sum(self._state.values())

    @property
    def positions(self) -> Dict[str, float]:
        return dict(self._state)

    def remove(self, symbol: str) -> None:
        self._state.pop(symbol, None)
