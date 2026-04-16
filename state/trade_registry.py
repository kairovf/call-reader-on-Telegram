"""
state/trade_registry.py — In-memory trade state for fast lookups.
"""
from typing import Any, Dict, Optional


class TradeRegistry:
    """Fast in-memory registry of active trades."""

    def __init__(self) -> None:
        self._active: Dict[str, Dict] = {}

    def register(self, symbol: str, data: Dict) -> None:
        self._active[symbol] = data

    def remove(self, symbol: str) -> None:
        self._active.pop(symbol, None)

    def exists(self, symbol: str) -> bool:
        return symbol in self._active

    def get(self, symbol: str) -> Optional[Dict]:
        return self._active.get(symbol)

    def all(self) -> Dict[str, Dict]:
        return dict(self._active)

    def count(self) -> int:
        return len(self._active)
