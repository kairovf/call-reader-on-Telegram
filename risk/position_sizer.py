"""
risk/position_sizer.py — Risk-based position sizing.
"""
from config.settings import RISK_PER_TRADE, LEVERAGE
from connectors.binance_rest import BinanceREST
from core.logger import logger


class PositionSizer:
    """Calculate position size based on account balance and risk parameters."""

    def __init__(self) -> None:
        self._rest = BinanceREST()

    def calculate_size(self, entry_price: float, stop_price: float) -> float:
        """
        Calculate position size based on:
          • Account balance
          • Risk per trade (% of balance)
          • Distance to stop loss

        Returns quantity in base asset units.
        """
        balance = self._rest.get_balance()
        risk_capital = balance * RISK_PER_TRADE
        risk_per_unit = abs(entry_price - stop_price)

        if risk_per_unit == 0:
            logger.error("PositionSizer: stop == entry, cannot size")
            return 0.0

        # Size in base units (before leverage)
        size = (risk_capital * LEVERAGE) / risk_per_unit

        # Ensure minimum notional (Binance requires > $5 notional)
        notional = size * entry_price
        if notional < 5.0:
            logger.warning(f"PositionSizer: notional {notional:.2f} below minimum, adjusting")
            size = 6.0 / entry_price

        size = round(size, 3)
        logger.info(
            f"PositionSizer: balance={balance:.2f} risk={risk_capital:.2f} "
            f"size={size} notional={size * entry_price:.2f}"
        )
        return size
