"""
monitoring/partial_fill_detector.py — WebSocket-based fill detection.

Subscribes to the event bus for fill events from AsyncExecutionEngine
instead of polling REST. This achieves sub-second detection latency.
"""
from typing import Callable, Dict, List, Optional

from core.event_bus import event_bus
from core.logger import logger
from execution.async_execution_engine import EVT_FILL, EVT_PARTIAL_FILL


class PartialFillDetector:
    """
    Detects partial and complete fills via WebSocket events.

    Replaces the old REST-polling approach with event-driven detection:
      • Subscribes to EVT_PARTIAL_FILL and EVT_FILL on the event bus
      • Maintains per-order fill state
      • Triggers callbacks when thresholds are crossed

    Usage:
        detector = PartialFillDetector()
        detector.on_partial_fill = my_handler
        detector.on_full_fill = my_handler
        detector.start()  # registers with event bus
    """

    def __init__(self) -> None:
        self._order_fills: Dict[str, Dict] = {}  # order_id → fill state
        self._partial_fill_callbacks: List[Callable] = []
        self._full_fill_callbacks: List[Callable] = []
        self._started = False

        # Metrics
        self.total_partial_fills = 0
        self.total_full_fills = 0

    # ── Public API ────────────────────────────────────────

    def start(self) -> None:
        """Register with event bus to receive fill events."""
        if self._started:
            return

        event_bus.subscribe(EVT_PARTIAL_FILL, self._handle_partial_fill)
        event_bus.subscribe(EVT_FILL, self._handle_full_fill)
        self._started = True
        logger.info("PartialFillDetector: registered on event bus (ws-driven)")

    def on_partial_fill(self, callback: Callable[[Dict], None]) -> None:
        """Register a callback for partial fill events."""
        self._partial_fill_callbacks.append(callback)

    def on_full_fill(self, callback: Callable[[Dict], None]) -> None:
        """Register a callback for full fill events."""
        self._full_fill_callbacks.append(callback)

    def get_fill_state(self, order_id: str) -> Optional[Dict]:
        return self._order_fills.get(order_id)

    @property
    def stats(self) -> Dict:
        return {
            "total_partial_fills": self.total_partial_fills,
            "total_full_fills": self.total_full_fills,
            "tracked_orders": len(self._order_fills),
        }

    # ── Event Handlers ────────────────────────────────────

    def _handle_partial_fill(self, data: Dict) -> None:
        """Called by event bus when a partial fill is detected."""
        self.total_partial_fills += 1
        order_id = data.get("order_id", "")
        symbol = data.get("symbol", "")
        cumulative = data.get("cumulative", 0)
        last_qty = data.get("last_qty", 0)
        last_price = data.get("last_price", 0)

        # Update fill state
        if order_id not in self._order_fills:
            self._order_fills[order_id] = {
                "symbol": symbol,
                "fills": [],
                "total_filled": 0,
            }

        state = self._order_fills[order_id]
        state["fills"].append({
            "qty": last_qty,
            "price": last_price,
        })
        state["total_filled"] = cumulative

        logger.info(
            f"PartialFillDetector: PARTIAL {symbol} order={order_id} "
            f"last_qty={last_qty} cumulative={cumulative}"
        )

        # Notify callbacks
        for cb in self._partial_fill_callbacks:
            try:
                cb(data)
            except Exception as exc:
                logger.error(f"PartialFillDetector: callback error → {exc}")

    def _handle_full_fill(self, data: Dict) -> None:
        """Called by event bus when a full fill is detected."""
        self.total_full_fills += 1
        order_id = data.get("order_id", "")
        symbol = data.get("symbol", "")

        # Clean up fill state
        self._order_fills.pop(order_id, None)

        logger.info(
            f"PartialFillDetector: FILLED {symbol} order={order_id} "
            f"qty={data.get('quantity', 0)} @{data.get('price', 0)}"
        )

        # Notify callbacks
        for cb in self._full_fill_callbacks:
            try:
                cb(data)
            except Exception as exc:
                logger.error(f"PartialFillDetector: callback error → {exc}")
