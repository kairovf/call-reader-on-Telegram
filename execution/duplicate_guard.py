"""
execution/duplicate_guard.py — Prevents duplicate trades on the same symbol.
"""
from config.settings import MAX_TRADES
from database.trade_repository import TradeRepository
from core.logger import logger


class DuplicateGuard:
    """Check DB for existing open trades to prevent duplicates."""

    def __init__(self) -> None:
        self._repo = TradeRepository()

    def is_duplicate(self, symbol: str) -> bool:
        if self._repo.symbol_has_open_trade(symbol):
            logger.warning(f"DuplicateGuard: {symbol} already has an open trade")
            return True
        return False

    def is_at_capacity(self) -> bool:
        count = self._repo.count_open_trades()
        if count >= MAX_TRADES:
            logger.warning(f"DuplicateGuard: at capacity ({count}/{MAX_TRADES})")
            return True
        return False

    def can_trade(self, symbol: str) -> bool:
        return not self.is_duplicate(symbol) and not self.is_at_capacity()
