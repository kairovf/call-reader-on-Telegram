"""
connectors/binance_ws.py — Async Binance Futures WebSocket client.
Manages both user data stream (ORDER_TRADE_UPDATE) and market streams (ticker, kline).
"""
import asyncio
import json
import time
from typing import Any, Callable, Coroutine, Dict, Optional

import websockets

from config.settings import (
    BINANCE_WS_BASE,
    RECONNECT_DELAY,
    WS_PING_INTERVAL,
    WS_PING_TIMEOUT,
)
from connectors.binance_rest import BinanceREST
from core.logger import logger


class BinanceWS:
    """
    Async WebSocket manager for Binance Futures.

    Supports:
      • User data stream (listen key) — fills, order updates, account updates
      • Market data streams — individual symbol tickers
    """

    def __init__(self) -> None:
        self._rest = BinanceREST()
        self._listen_key: Optional[str] = None
        self._connections: Dict[str, Any] = {}
        self._running = False
        self._keepalive_task: Optional[asyncio.Task] = None

    # ── User Data Stream ──────────────────────────────────
    async def start_user_stream(
        self, callback: Callable[[Dict], Coroutine]
    ) -> None:
        """Connect to the user data stream and dispatch events to *callback*."""
        self._running = True
        while self._running:
            try:
                self._listen_key = self._rest.get_listen_key()
                url = f"{BINANCE_WS_BASE}/ws/{self._listen_key}"
                logger.info(f"BinanceWS: connecting user stream → {url[:60]}…")

                self._keepalive_task = asyncio.create_task(self._keepalive_loop())

                async with websockets.connect(
                    url,
                    ping_interval=WS_PING_INTERVAL,
                    ping_timeout=WS_PING_TIMEOUT,
                ) as ws:
                    self._connections["user_stream"] = ws
                    logger.info("BinanceWS: user data stream connected")

                    async for raw in ws:
                        try:
                            data = json.loads(raw)
                            await callback(data)
                        except json.JSONDecodeError:
                            logger.warning("BinanceWS: malformed JSON on user stream")

            except websockets.ConnectionClosed as exc:
                logger.warning(f"BinanceWS: user stream closed ({exc.code}), reconnecting…")
            except Exception as exc:
                logger.error(f"BinanceWS: user stream error → {exc}")
            finally:
                self._connections.pop("user_stream", None)
                if self._keepalive_task:
                    self._keepalive_task.cancel()
                if self._running:
                    await asyncio.sleep(RECONNECT_DELAY)

    # ── Market Ticker Stream ──────────────────────────────
    async def subscribe_ticker(
        self, symbol: str, callback: Callable[[Dict], Coroutine]
    ) -> None:
        """Subscribe to a single symbol's mini-ticker stream."""
        stream = f"{symbol.lower()}@miniTicker"
        url = f"{BINANCE_WS_BASE}/ws/{stream}"
        conn_key = f"ticker_{symbol}"

        while self._running:
            try:
                logger.info(f"BinanceWS: subscribing ticker → {symbol}")
                async with websockets.connect(
                    url,
                    ping_interval=WS_PING_INTERVAL,
                    ping_timeout=WS_PING_TIMEOUT,
                ) as ws:
                    self._connections[conn_key] = ws
                    async for raw in ws:
                        try:
                            data = json.loads(raw)
                            await callback(data)
                        except json.JSONDecodeError:
                            pass
            except websockets.ConnectionClosed:
                logger.warning(f"BinanceWS: ticker {symbol} disconnected, reconnecting…")
            except Exception as exc:
                logger.error(f"BinanceWS: ticker {symbol} error → {exc}")
            finally:
                self._connections.pop(conn_key, None)
                if self._running:
                    await asyncio.sleep(RECONNECT_DELAY)

    # ── Combined Multi-Stream ─────────────────────────────
    async def subscribe_streams(
        self, streams: list, callback: Callable[[Dict], Coroutine]
    ) -> None:
        """Subscribe to multiple Binance combined streams."""
        combined = "/".join(streams)
        url = f"{BINANCE_WS_BASE}/stream?streams={combined}"

        while self._running:
            try:
                logger.info(f"BinanceWS: combined stream → {len(streams)} streams")
                async with websockets.connect(
                    url,
                    ping_interval=WS_PING_INTERVAL,
                    ping_timeout=WS_PING_TIMEOUT,
                ) as ws:
                    self._connections["combined"] = ws
                    async for raw in ws:
                        try:
                            envelope = json.loads(raw)
                            data = envelope.get("data", envelope)
                            await callback(data)
                        except json.JSONDecodeError:
                            pass
            except websockets.ConnectionClosed:
                logger.warning("BinanceWS: combined stream disconnected, reconnecting…")
            except Exception as exc:
                logger.error(f"BinanceWS: combined stream error → {exc}")
            finally:
                self._connections.pop("combined", None)
                if self._running:
                    await asyncio.sleep(RECONNECT_DELAY)

    # ── Listen Key Keep-Alive ─────────────────────────────
    async def _keepalive_loop(self) -> None:
        """Ping Binance every 30 min to keep the listen key alive."""
        while self._running:
            await asyncio.sleep(30 * 60)
            try:
                self._rest.keepalive_listen_key()
                logger.debug("BinanceWS: listen key refreshed")
            except Exception as exc:
                logger.warning(f"BinanceWS: keepalive failed → {exc}")

    # ── Lifecycle ─────────────────────────────────────────
    def stop(self) -> None:
        self._running = False
        for key, ws in list(self._connections.items()):
            asyncio.ensure_future(ws.close())
        logger.info("BinanceWS: all connections closing")

    @property
    def is_connected(self) -> bool:
        return len(self._connections) > 0

    @property
    def connection_count(self) -> int:
        return len(self._connections)
