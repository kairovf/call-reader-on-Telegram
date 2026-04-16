"""
monitoring/websocket_price_feed.py — Ultra-low-latency async price feed.

Uses Binance Futures WebSocket to stream real-time prices.
Feeds price updates to the PositionEngine and any registered consumers.
"""
import asyncio
import json
import time
from typing import Callable, Coroutine, Dict, List, Optional, Set

import websockets

from config.settings import BINANCE_WS_BASE, RECONNECT_DELAY, WS_PING_INTERVAL, WS_PING_TIMEOUT
from core.logger import logger


class WebSocketPriceFeed:
    """
    Async WebSocket price feed manager.

    Subscribes to Binance miniTicker streams for tracked symbols.
    Provides latest prices with microsecond update latency.

    Usage:
        feed = WebSocketPriceFeed()
        feed.subscribe("BTCUSDT", my_callback)
        await feed.start()  # blocks
    """

    def __init__(self) -> None:
        self._subscriptions: Dict[str, List[Callable]] = {}  # symbol → callbacks
        self._latest_prices: Dict[str, Dict] = {}  # symbol → price data
        self._running = False
        self._ws = None
        self._reconnect_count = 0

        # Performance tracking
        self._updates_received = 0
        self._last_update_time: Dict[str, float] = {}

    # ── Public API ────────────────────────────────────────

    def subscribe(self, symbol: str, callback: Callable) -> None:
        """Register a callback for price updates on a symbol."""
        self._subscriptions.setdefault(symbol.upper(), []).append(callback)
        logger.info(f"PriceFeed: subscribed to {symbol.upper()}")

    def unsubscribe(self, symbol: str) -> None:
        self._subscriptions.pop(symbol.upper(), None)

    def get_price(self, symbol: str) -> Optional[float]:
        """Get the latest known price for a symbol."""
        data = self._latest_prices.get(symbol.upper())
        return data["price"] if data else None

    def get_all_prices(self) -> Dict[str, float]:
        return {sym: d["price"] for sym, d in self._latest_prices.items()}

    @property
    def stats(self) -> Dict:
        return {
            "updates_received": self._updates_received,
            "symbols_tracked": len(self._subscriptions),
            "reconnect_count": self._reconnect_count,
            "connected": self._ws is not None,
        }

    # ── Lifecycle ─────────────────────────────────────────

    async def start(self) -> None:
        """Start the WebSocket price feed. Blocks until stop() is called."""
        self._running = True

        while self._running:
            if not self._subscriptions:
                logger.info("PriceFeed: no subscriptions, waiting…")
                await asyncio.sleep(2)
                continue

            streams = [f"{sym.lower()}@miniTicker" for sym in self._subscriptions]
            combined = "/".join(streams)
            url = f"{BINANCE_WS_BASE}/stream?streams={combined}"

            try:
                logger.info(f"PriceFeed: connecting to {len(streams)} streams")
                async with websockets.connect(
                    url,
                    ping_interval=WS_PING_INTERVAL,
                    ping_timeout=WS_PING_TIMEOUT,
                ) as ws:
                    self._ws = ws
                    self._reconnect_count += 1
                    logger.info("PriceFeed: connected")

                    async for raw in ws:
                        if not self._running:
                            break
                        await self._process_message(raw)

            except websockets.ConnectionClosed as exc:
                logger.warning(f"PriceFeed: disconnected ({exc.code}), reconnecting…")
            except Exception as exc:
                logger.error(f"PriceFeed: error → {exc}")
            finally:
                self._ws = None
                if self._running:
                    await asyncio.sleep(RECONNECT_DELAY)

    def stop(self) -> None:
        self._running = False
        logger.info("PriceFeed: stopping")

    # ── Message Processing ────────────────────────────────

    async def _process_message(self, raw: str) -> None:
        """Parse and dispatch a WebSocket message."""
        try:
            envelope = json.loads(raw)
            data = envelope.get("data", envelope)
        except json.JSONDecodeError:
            return

        symbol = data.get("s", "").upper()
        if not symbol:
            return

        self._updates_received += 1

        now = time.time()
        price_data = {
            "symbol": symbol,
            "price": float(data.get("c", 0)),  # close price
            "open": float(data.get("o", 0)),
            "high": float(data.get("h", 0)),
            "low": float(data.get("l", 0)),
            "volume": float(data.get("v", 0)),
            "quote_volume": float(data.get("q", 0)),
            "event_time": data.get("E", 0),
            "local_time": now,
        }

        self._latest_prices[symbol] = price_data
        self._last_update_time[symbol] = now

        # Dispatch to subscribers
        callbacks = self._subscriptions.get(symbol, [])
        for cb in callbacks:
            try:
                if asyncio.iscoroutinefunction(cb):
                    await cb(price_data)
                else:
                    cb(price_data)
            except Exception as exc:
                logger.error(f"PriceFeed: callback error for {symbol} → {exc}")

    # ── Dynamic Subscription ──────────────────────────────

    async def add_symbol(self, symbol: str, callback: Callable = None) -> None:
        """
        Add a symbol at runtime. If the feed is running, reconnects
        with the new stream included.
        """
        symbol = symbol.upper()
        if callback:
            self._subscriptions.setdefault(symbol, []).append(callback)
        elif symbol not in self._subscriptions:
            self._subscriptions[symbol] = []

        # Force reconnect to pick up new stream
        if self._ws is not None:
            await self._ws.close()
            logger.info(f"PriceFeed: reconnecting to add {symbol}")
