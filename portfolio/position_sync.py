"""
portfolio/position_sync.py — Syncs active positions from Binance.
"""
from typing import Dict, List

from connectors.binance_rest import BinanceREST
from core.logger import logger


class PositionSync:
    """Fetches current positions from Binance and returns structured data."""

    def __init__(self) -> None:
        self._rest = BinanceREST()

    def fetch_positions(self) -> List[Dict]:
        """Return all non-zero positions as dicts."""
        try:
            positions = self._rest.get_all_positions()
            result = []
            for p in positions:
                result.append({
                    "symbol": p["symbol"],
                    "size": float(p["positionAmt"]),
                    "entry": float(p["entryPrice"]),
                    "pnl": float(p["unRealizedProfit"]),
                    "leverage": int(p.get("leverage", 1)),
                    "margin_type": p.get("marginType", "cross"),
                })
            return result
        except Exception as exc:
            logger.error(f"PositionSync: failed to fetch → {exc}")
            return []
