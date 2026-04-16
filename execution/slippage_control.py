"""
execution/slippage_control.py — Pre-trade slippage validation.
Ensures current price hasn't moved too far from the signal's entry zone.
"""
from config.settings import MAX_SLIPPAGE
from core.logger import logger


class SlippageControl:
    """Validates that current market price is within acceptable slippage of the entry zone."""

    def __init__(self, max_slippage: float = MAX_SLIPPAGE) -> None:
        self.max_slippage = max_slippage

    def validate(self, current_price: float, entry_low: float, entry_high: float) -> bool:
        """
        Returns True if current_price is within *max_slippage* of the entry zone midpoint.
        """
        midpoint = (entry_low + entry_high) / 2.0
        deviation = abs(current_price - midpoint) / midpoint

        if deviation > self.max_slippage:
            logger.warning(
                f"SlippageControl: rejected — price={current_price:.6f} "
                f"mid={midpoint:.6f} deviation={deviation:.4%} > {self.max_slippage:.4%}"
            )
            return False

        logger.debug(f"SlippageControl: accepted — deviation={deviation:.4%}")
        return True

    def validate_against_zone(self, current_price: float, entry_low: float, entry_high: float) -> bool:
        """
        More permissive: returns True if price is inside or near the entry zone.
        """
        buffer = (entry_high - entry_low) * self.max_slippage * 10
        if current_price < entry_low - buffer or current_price > entry_high + buffer:
            logger.warning(
                f"SlippageControl: price {current_price} outside zone "
                f"[{entry_low - buffer:.6f}, {entry_high + buffer:.6f}]"
            )
            return False
        return True
