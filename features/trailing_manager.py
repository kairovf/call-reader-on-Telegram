"""
features/trailing_manager.py — Dynamic trailing stop management.
"""
from typing import Dict

from config.settings import TRAILING_DISTANCE
from connectors.binance_rest import BinanceREST
from core.logger import logger


class TrailingManager:
    """
    Tracks the highest price since entry and adjusts the stop loss
    to trail behind by TRAILING_DISTANCE.
    """

    def __init__(self) -> None:
        self._rest = BinanceREST()
        self._high_watermarks: Dict[str, float] = {}

    def update(self, symbol: str) -> None:
        try:
            ticker = self._rest.get_ticker(symbol)
            price = float(ticker["price"])

            # Update high watermark
            prev_high = self._high_watermarks.get(symbol, 0)
            if price > prev_high:
                self._high_watermarks[symbol] = price

                # Calculate new trailing stop
                new_stop = price * (1 - TRAILING_DISTANCE)

                logger.debug(
                    f"TrailingManager: {symbol} new high={price:.6f} "
                    f"trailing stop={new_stop:.6f}"
                )

                # Note: In production, only update stop if new_stop > current_stop.
                # For now we log the update. The actual stop replacement should be
                # coordinated with BreakEvenManager to avoid conflicting orders.

        except Exception as exc:
            logger.error(f"TrailingManager: error for {symbol} → {exc}")

    def reset(self, symbol: str) -> None:
        self._high_watermarks.pop(symbol, None)
