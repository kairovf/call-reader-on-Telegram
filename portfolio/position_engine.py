"""
portfolio/position_engine.py — Position management loop.
Periodically checks open positions and triggers:
  • Break-even adjustments
  • Trailing stop updates
  • PnL monitoring
"""
import time
from typing import Dict, List

from portfolio.position_sync import PositionSync
from monitoring.pnl_monitor import PnLMonitor
from features.breakeven_manager import BreakEvenManager
from features.trailing_manager import TrailingManager
from core.logger import logger


class PositionEngine:
    """
    Background loop that monitors positions and applies
    institutional trade management rules.
    """

    POLL_INTERVAL = 2  # seconds

    def __init__(self) -> None:
        self._sync = PositionSync()
        self._pnl = PnLMonitor()
        self._breakeven = BreakEvenManager()
        self._trailing = TrailingManager()
        self._running = False

    def run(self) -> None:
        """Blocking loop — run in a dedicated thread."""
        self._running = True
        logger.info("PositionEngine: started")

        while self._running:
            try:
                positions = self._sync.fetch_positions()

                for pos in positions:
                    symbol = pos["symbol"]
                    entry = pos["entry"]
                    pnl = pos["pnl"]
                    size = pos["size"]

                    # Break-even check
                    self._breakeven.check(symbol, entry)

                    # Trailing stop update
                    self._trailing.update(symbol)

                    # PnL tracking
                    self._pnl.update(symbol, pnl)

            except Exception as exc:
                logger.error(f"PositionEngine: loop error → {exc}")

            time.sleep(self.POLL_INTERVAL)

    def stop(self) -> None:
        self._running = False
        logger.info("PositionEngine: stopping")
