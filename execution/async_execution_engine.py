"""
execution/async_execution_engine.py — Ultra-low-latency async execution engine.

Connects to Binance user data stream via WebSocket and processes:
  • ORDER_TRADE_UPDATE  — fill / partial fill / cancellation detection
  • ACCOUNT_UPDATE      — position and balance state sync

This is the institutional core of the bot's execution layer.
All state transitions flow through this engine.
"""
import asyncio
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional, Set

from connectors.binance_ws import BinanceWS
from database.trade_repository import TradeRepository
from core.event_bus import event_bus
from core.logger import logger


# ── Event types published on the event bus ────────────────
EVT_FILL = "execution.fill"
EVT_PARTIAL_FILL = "execution.partial_fill"
EVT_ORDER_CANCELLED = "execution.order_cancelled"
EVT_ORDER_EXPIRED = "execution.order_expired"
EVT_POSITION_CLOSED = "execution.position_closed"
EVT_ACCOUNT_UPDATE = "execution.account_update"


class AsyncExecutionEngine:
    """
    Institutional-grade async execution engine.

    Lifecycle:
        engine = AsyncExecutionEngine()
        await engine.start()   # blocks, runs forever
        engine.stop()           # graceful shutdown

    The engine:
      1. Connects to Binance user data WebSocket
      2. Listens for ORDER_TRADE_UPDATE events
      3. Detects fills, partial fills, cancellations
      4. Updates DB (orders, fills, trades tables)
      5. Publishes events on the EventBus for downstream consumers
         (BreakEven, Trailing, PnL, etc.)
    """

    def __init__(self) -> None:
        self._ws = BinanceWS()
        self._repo = TradeRepository()
        self._running = False

        # In-memory order tracking for fast lookups
        self._tracked_orders: Dict[str, Dict] = {}  # order_id → metadata
        self._symbol_trade_map: Dict[str, int] = {}  # symbol → trade_id

        # Metrics
        self._fills_count = 0
        self._partial_fills_count = 0
        self._events_processed = 0

    # ── Public API ────────────────────────────────────────

    async def start(self) -> None:
        """Start the execution engine. Blocks until stop() is called."""
        self._running = True
        logger.info("AsyncExecutionEngine: starting user data stream listener")
        await self._ws.start_user_stream(self._on_user_event)

    def stop(self) -> None:
        """Signal the engine to shut down."""
        self._running = False
        self._ws.stop()
        logger.info(
            f"AsyncExecutionEngine: stopped — "
            f"processed {self._events_processed} events, "
            f"{self._fills_count} fills, {self._partial_fills_count} partial fills"
        )

    def track_order(self, order_id: str, trade_id: int, symbol: str, side: str,
                    order_type: str, quantity: float) -> None:
        """Register an order for tracking by the engine."""
        self._tracked_orders[order_id] = {
            "trade_id": trade_id,
            "symbol": symbol,
            "side": side,
            "order_type": order_type,
            "total_qty": quantity,
            "filled_qty": 0.0,
        }
        self._symbol_trade_map[symbol] = trade_id
        logger.debug(f"AsyncExecutionEngine: tracking order {order_id} for trade #{trade_id}")

    @property
    def stats(self) -> Dict:
        return {
            "events_processed": self._events_processed,
            "fills": self._fills_count,
            "partial_fills": self._partial_fills_count,
            "tracked_orders": len(self._tracked_orders),
            "ws_connected": self._ws.is_connected,
        }

    # ── Event Router ──────────────────────────────────────

    async def _on_user_event(self, data: Dict) -> None:
        """Route incoming WebSocket events to the appropriate handler."""
        self._events_processed += 1
        event_type = data.get("e")

        if event_type == "ORDER_TRADE_UPDATE":
            await self._handle_order_update(data)
        elif event_type == "ACCOUNT_UPDATE":
            await self._handle_account_update(data)
        elif event_type == "listenKeyExpired":
            logger.warning("AsyncExecutionEngine: listen key expired, reconnecting…")
        else:
            logger.debug(f"AsyncExecutionEngine: unhandled event type '{event_type}'")

    # ── ORDER_TRADE_UPDATE ────────────────────────────────

    async def _handle_order_update(self, data: Dict) -> None:
        """
        Process an ORDER_TRADE_UPDATE event.

        Key fields in data["o"]:
          s  — symbol
          i  — orderId
          S  — side (BUY/SELL)
          o  — order type
          X  — current order status
          l  — last filled quantity
          L  — last filled price
          z  — cumulative filled quantity
          q  — original quantity
          n  — commission amount
          N  — commission asset
          rp — realized profit
          T  — order trade time
        """
        order_data = data.get("o", {})

        symbol = order_data.get("s", "")
        order_id = str(order_data.get("i", ""))
        status = order_data.get("X", "")
        side = order_data.get("S", "")
        order_type = order_data.get("o", "")

        last_filled_qty = float(order_data.get("l", 0))
        last_filled_price = float(order_data.get("L", 0))
        cumulative_filled = float(order_data.get("z", 0))
        original_qty = float(order_data.get("q", 0))
        commission = float(order_data.get("n", 0))
        realized_pnl = float(order_data.get("rp", 0))
        trade_time = order_data.get("T", 0)

        logger.info(
            f"AsyncExecutionEngine: ORDER_TRADE_UPDATE "
            f"{symbol} {side} {order_type} status={status} "
            f"filled={cumulative_filled}/{original_qty} "
            f"last_price={last_filled_price} pnl={realized_pnl}"
        )

        # Resolve trade_id
        trade_id = self._resolve_trade_id(order_id, symbol)

        # ── Process by status ─────────────────────────────

        if status == "PARTIALLY_FILLED":
            await self._on_partial_fill(
                order_id=order_id,
                trade_id=trade_id,
                symbol=symbol,
                side=side,
                last_price=last_filled_price,
                last_qty=last_filled_qty,
                cumulative=cumulative_filled,
                commission=commission,
                realized_pnl=realized_pnl,
            )

        elif status == "FILLED":
            await self._on_fill(
                order_id=order_id,
                trade_id=trade_id,
                symbol=symbol,
                side=side,
                order_type=order_type,
                price=last_filled_price,
                quantity=cumulative_filled,
                commission=commission,
                realized_pnl=realized_pnl,
            )

        elif status == "CANCELED":
            await self._on_cancelled(order_id, trade_id, symbol)

        elif status == "EXPIRED":
            await self._on_expired(order_id, trade_id, symbol)

        elif status == "NEW":
            logger.debug(f"AsyncExecutionEngine: new order {order_id} {symbol}")

        # Update order in DB regardless of status
        self._repo.update_order_status(order_id, status, cumulative_filled)

    # ── Fill Handlers ─────────────────────────────────────

    async def _on_partial_fill(
        self,
        order_id: str,
        trade_id: Optional[int],
        symbol: str,
        side: str,
        last_price: float,
        last_qty: float,
        cumulative: float,
        commission: float,
        realized_pnl: float,
    ) -> None:
        self._partial_fills_count += 1

        # Record the fill
        self._repo.insert_fill(
            order_id=order_id,
            trade_id=trade_id,
            symbol=symbol,
            side=side,
            price=last_price,
            quantity=last_qty,
            commission=commission,
            realized_pnl=realized_pnl,
        )

        # Update in-memory tracker
        if order_id in self._tracked_orders:
            self._tracked_orders[order_id]["filled_qty"] = cumulative

        # Publish event
        await event_bus.publish_async(EVT_PARTIAL_FILL, {
            "order_id": order_id,
            "trade_id": trade_id,
            "symbol": symbol,
            "side": side,
            "last_price": last_price,
            "last_qty": last_qty,
            "cumulative": cumulative,
        })

        logger.info(
            f"AsyncExecutionEngine: PARTIAL FILL {symbol} "
            f"qty={last_qty} @{last_price} (cumulative={cumulative})"
        )

    async def _on_fill(
        self,
        order_id: str,
        trade_id: Optional[int],
        symbol: str,
        side: str,
        order_type: str,
        price: float,
        quantity: float,
        commission: float,
        realized_pnl: float,
    ) -> None:
        self._fills_count += 1

        # Record fill
        self._repo.insert_fill(
            order_id=order_id,
            trade_id=trade_id,
            symbol=symbol,
            side=side,
            price=price,
            quantity=quantity,
            commission=commission,
            realized_pnl=realized_pnl,
        )

        # Remove from tracked orders
        self._tracked_orders.pop(order_id, None)

        # Check if this fill closes the position (stop or TP hit)
        is_closing_order = order_type in ("STOP_MARKET", "TAKE_PROFIT", "TAKE_PROFIT_MARKET")
        if is_closing_order and trade_id:
            await self._check_position_closed(trade_id, symbol, realized_pnl)

        # Publish fill event
        await event_bus.publish_async(EVT_FILL, {
            "order_id": order_id,
            "trade_id": trade_id,
            "symbol": symbol,
            "side": side,
            "order_type": order_type,
            "price": price,
            "quantity": quantity,
            "realized_pnl": realized_pnl,
        })

        logger.info(
            f"AsyncExecutionEngine: FILLED {symbol} {side} "
            f"qty={quantity} @{price} pnl={realized_pnl}"
        )

    async def _on_cancelled(self, order_id: str, trade_id: Optional[int], symbol: str) -> None:
        self._tracked_orders.pop(order_id, None)
        await event_bus.publish_async(EVT_ORDER_CANCELLED, {
            "order_id": order_id, "trade_id": trade_id, "symbol": symbol,
        })
        logger.info(f"AsyncExecutionEngine: CANCELLED order {order_id} {symbol}")

    async def _on_expired(self, order_id: str, trade_id: Optional[int], symbol: str) -> None:
        self._tracked_orders.pop(order_id, None)
        await event_bus.publish_async(EVT_ORDER_EXPIRED, {
            "order_id": order_id, "trade_id": trade_id, "symbol": symbol,
        })
        logger.info(f"AsyncExecutionEngine: EXPIRED order {order_id} {symbol}")

    # ── Position Close Detection ──────────────────────────

    async def _check_position_closed(
        self, trade_id: int, symbol: str, realized_pnl: float
    ) -> None:
        """
        If all close-side orders for a trade are filled, mark the trade as closed.
        For simplicity, a STOP_MARKET or TP fill with closePosition=True closes the trade.
        """
        self._repo.close_trade(trade_id, realized_pnl)
        self._symbol_trade_map.pop(symbol, None)

        await event_bus.publish_async(EVT_POSITION_CLOSED, {
            "trade_id": trade_id,
            "symbol": symbol,
            "pnl": realized_pnl,
        })

        logger.info(
            f"AsyncExecutionEngine: POSITION CLOSED {symbol} "
            f"trade #{trade_id} pnl={realized_pnl}"
        )

    # ── ACCOUNT_UPDATE ────────────────────────────────────

    async def _handle_account_update(self, data: Dict) -> None:
        """
        Process ACCOUNT_UPDATE events for balance/position sync.
        """
        account_data = data.get("a", {})
        reason = account_data.get("m", "UNKNOWN")

        # Balance updates
        balances = account_data.get("B", [])
        for b in balances:
            asset = b.get("a", "")
            wallet_balance = float(b.get("wb", 0))
            cross_wallet = float(b.get("cw", 0))
            logger.debug(
                f"AsyncExecutionEngine: balance update {asset} "
                f"wallet={wallet_balance} cross={cross_wallet}"
            )

        # Position updates
        positions = account_data.get("P", [])
        for p in positions:
            symbol = p.get("s", "")
            pos_amt = float(p.get("pa", 0))
            entry_price = float(p.get("ep", 0))
            unrealized_pnl = float(p.get("up", 0))
            logger.debug(
                f"AsyncExecutionEngine: position update {symbol} "
                f"amt={pos_amt} entry={entry_price} upnl={unrealized_pnl}"
            )

        await event_bus.publish_async(EVT_ACCOUNT_UPDATE, {
            "reason": reason,
            "balances": balances,
            "positions": positions,
        })

    # ── Helpers ───────────────────────────────────────────

    def _resolve_trade_id(self, order_id: str, symbol: str) -> Optional[int]:
        """Resolve trade_id from tracked orders or symbol map."""
        if order_id in self._tracked_orders:
            return self._tracked_orders[order_id]["trade_id"]
        if symbol in self._symbol_trade_map:
            return self._symbol_trade_map[symbol]
        # Fallback: check DB
        trade = self._repo.get_trade_by_symbol(symbol)
        if trade:
            trade_id = trade["id"]
            self._symbol_trade_map[symbol] = trade_id
            return trade_id
        return None
