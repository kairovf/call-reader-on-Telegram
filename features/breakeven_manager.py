"""
features/breakeven_manager.py — Moves stop loss to break-even when in profit.
"""
from typing import Set

from config.settings import BREAKEVEN_TRIGGER_PCT
from connectors.binance_rest import BinanceREST
from core.logger import logger


class BreakEvenManager:
    """
    When unrealized PnL exceeds the trigger threshold,
    cancels the current stop and replaces it at the entry price.
    """

    def __init__(self) -> None:
        self._rest = BinanceREST()
        self._moved: Set[str] = set()

    def check(self, symbol: str, entry_price: float) -> None:
        if symbol in self._moved:
            return

        try:
            pos = self._rest.get_position(symbol)
            if pos is None:
                return

            unrealized = float(pos.get("unRealizedProfit", 0))
            notional = abs(float(pos["positionAmt"]) * entry_price)

            if notional == 0:
                return

            pnl_pct = unrealized / notional

            if pnl_pct >= BREAKEVEN_TRIGGER_PCT:
                # Cancel existing stops
                self._rest.cancel_all_orders(symbol)

                # Place new stop at entry
                side = "SELL" if float(pos["positionAmt"]) > 0 else "BUY"
                self._rest.place_order(
                    symbol=symbol,
                    side=side,
                    type="STOP_MARKET",
                    stopPrice=round(entry_price, 6),
                    closePosition=True,
                )
                self._moved.add(symbol)
                logger.info(f"BreakEvenManager: moved stop to BE for {symbol} @{entry_price}")

        except Exception as exc:
            logger.error(f"BreakEvenManager: error for {symbol} → {exc}")

    def reset(self, symbol: str) -> None:
        """Reset BE state when a position is closed."""
        self._moved.discard(symbol)
