"""
main.py — Entry point for the Crypto Signal Bot.

Launches:
  1. Telegram listener          (thread — blocking long-poll)
  2. Position engine             (thread — blocking poll loop)
  3. Async execution engine      (asyncio — user data stream WS)
  4. WebSocket price feed        (asyncio — market data WS)
  5. Health monitor              (asyncio — periodic checks)
  6. Partial fill detector       (event-bus driven)

Signal flow:
  Telegram → parse → validate → duplicate guard → slippage → risk → execute → DB
"""
import asyncio
import signal
import sys
import threading
import time

from config.settings import TELEGRAM_TOKEN, BINANCE_API_KEY

from core.logger import logger
from core.event_bus import event_bus

from connectors.telegram_connector import TelegramConnector

from strategy.signal_parser import parse_signal
from strategy.signal_validator import validate_signal

from execution.duplicate_guard import DuplicateGuard
from execution.slippage_control import SlippageControl
from execution.order_manager import OrderManager
from execution.async_execution_engine import AsyncExecutionEngine

from risk.position_sizer import PositionSizer

from portfolio.position_engine import PositionEngine

from monitoring.partial_fill_detector import PartialFillDetector
from monitoring.health_monitor import HealthMonitor
from monitoring.websocket_price_feed import WebSocketPriceFeed

from database.db import get_db


# ── Global component references ───────────────────────────
duplicate_guard = DuplicateGuard()
slippage_control = SlippageControl()
order_manager = OrderManager()
position_sizer = PositionSizer()
execution_engine = AsyncExecutionEngine()
price_feed = WebSocketPriceFeed()
health_monitor = HealthMonitor(check_interval=30)
fill_detector = PartialFillDetector()


# ── Signal Handler ────────────────────────────────────────

def handle_signal(text: str) -> None:
    """
    Full execution pipeline for a Telegram signal.
    Called synchronously from the Telegram listener thread.
    """
    try:
        # 1. Parse
        parsed = parse_signal(text)
        if parsed is None:
            logger.warning("Pipeline: signal parsing failed, skipping")
            return

        symbol = parsed["symbol"]

        # 2. Validate
        if not validate_signal(parsed):
            logger.warning(f"Pipeline: signal validation failed for {symbol}")
            return

        # 3. Duplicate guard
        if not duplicate_guard.can_trade(symbol):
            return

        # 4. Slippage control (use entry midpoint as proxy for current price check)
        # In production, fetch current price from the price feed or REST
        mid_price = (parsed["entry_low"] + parsed["entry_high"]) / 2.0
        if not slippage_control.validate(mid_price, parsed["entry_low"], parsed["entry_high"]):
            return

        # 5. Position sizing
        entry_mid = (parsed["entry_low"] + parsed["entry_high"]) / 2.0
        size = position_sizer.calculate_size(entry_mid, parsed["stop"])
        if size <= 0:
            logger.warning(f"Pipeline: zero size calculated for {symbol}")
            return

        # 6. Execute
        trade_id = order_manager.execute_signal(parsed, size)
        if trade_id:
            logger.info(f"Pipeline: ✓ signal executed → trade #{trade_id} {symbol} size={size}")

            # Subscribe price feed for this symbol
            price_feed.subscribe(symbol, lambda data: None)  # passive tracking
        else:
            logger.error(f"Pipeline: ✗ execution failed for {symbol}")

    except Exception as exc:
        logger.error(f"Pipeline: unhandled error → {exc}", exc_info=True)


# ── Thread: Telegram Listener ─────────────────────────────

def start_telegram_listener() -> None:
    """Run the Telegram polling loop in a dedicated thread."""
    health = health_monitor.register("telegram")

    telegram = TelegramConnector()

    # Wrap callback to include heartbeat
    def callback_with_health(text):
        health.beat("signal received")
        handle_signal(text)

    try:
        health.beat("started")
        telegram.listen(callback_with_health)
    except Exception as exc:
        health.fail(str(exc))
        logger.error(f"Telegram listener crashed → {exc}")


# ── Thread: Position Engine ───────────────────────────────

def start_position_engine() -> None:
    """Run the position management loop in a dedicated thread."""
    health = health_monitor.register("position_engine")

    engine = PositionEngine()

    try:
        health.beat("started")
        engine.run()
    except Exception as exc:
        health.fail(str(exc))
        logger.error(f"Position engine crashed → {exc}")


# ── Async: All WebSocket components ───────────────────────

async def run_async_components() -> None:
    """Start all async components concurrently."""
    # Register health components
    ws_health = health_monitor.register("execution_engine_ws")
    feed_health = health_monitor.register("price_feed_ws")

    # Start fill detector (event-bus driven, no task needed)
    fill_detector.start()

    # Run all async tasks
    tasks = [
        asyncio.create_task(execution_engine.start()),
        asyncio.create_task(price_feed.start()),
        asyncio.create_task(health_monitor.start()),
    ]

    logger.info("Async components started: execution engine, price feed, health monitor")

    try:
        await asyncio.gather(*tasks)
    except asyncio.CancelledError:
        logger.info("Async components shutting down…")
    except Exception as exc:
        logger.error(f"Async component error → {exc}")
    finally:
        execution_engine.stop()
        price_feed.stop()
        health_monitor.stop()


# ── Entry Point ───────────────────────────────────────────

def main() -> None:
    logger.info("=" * 60)
    logger.info("  CRYPTO SIGNAL BOT — STARTING")
    logger.info("=" * 60)

    # Validate config
    if not TELEGRAM_TOKEN or TELEGRAM_TOKEN == "CHANGE_ME":
        logger.warning("TELEGRAM_TOKEN not configured — Telegram listener will fail")

    if not BINANCE_API_KEY or BINANCE_API_KEY == "CHANGE_ME":
        logger.warning("BINANCE_API_KEY not configured — exchange operations will fail")

    # Test database connection
    try:
        db = get_db()
        logger.info("Database connection: OK")
    except Exception as exc:
        logger.error(f"Database connection FAILED → {exc}")
        logger.error("Ensure PostgreSQL is running and credentials are correct")
        sys.exit(1)

    # Start threaded components
    telegram_thread = threading.Thread(
        target=start_telegram_listener, name="telegram-listener", daemon=True
    )
    position_thread = threading.Thread(
        target=start_position_engine, name="position-engine", daemon=True
    )

    telegram_thread.start()
    logger.info("Thread started: telegram-listener")

    position_thread.start()
    logger.info("Thread started: position-engine")

    # Start async components in the main thread's event loop
    try:
        asyncio.run(run_async_components())
    except KeyboardInterrupt:
        logger.info("Shutting down (KeyboardInterrupt)…")
    finally:
        logger.info("=" * 60)
        logger.info("  CRYPTO SIGNAL BOT — STOPPED")
        logger.info("=" * 60)


if __name__ == "__main__":
    main()
