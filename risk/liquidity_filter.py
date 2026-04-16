"""
risk/liquidity_filter.py — Pre-trade liquidity validation.
"""
from config.settings import MIN_VOLUME_24H
from connectors.binance_rest import BinanceREST
from core.logger import logger


class LiquidityFilter:
    """Reject trades on symbols with insufficient 24h volume."""

    def __init__(self) -> None:
        self._rest = BinanceREST()

    def check(self, symbol: str) -> bool:
        try:
            ticker = self._rest.get_ticker(symbol)
            volume = float(ticker.get("quoteVolume", 0))
            if volume < MIN_VOLUME_24H:
                logger.warning(
                    f"LiquidityFilter: {symbol} volume {volume:,.0f} "
                    f"< {MIN_VOLUME_24H:,.0f} — rejected"
                )
                return False
            return True
        except Exception as exc:
            logger.error(f"LiquidityFilter: check failed for {symbol} → {exc}")
            return False
