"""
core/event_bus.py — Lightweight publish/subscribe event bus.
Supports both synchronous and asyncio handlers.
"""
import asyncio
from typing import Any, Callable, Dict, List

from core.logger import logger


class EventBus:
    """Thread-safe event bus supporting sync and async handlers."""

    def __init__(self) -> None:
        self._sync_listeners: Dict[str, List[Callable]] = {}
        self._async_listeners: Dict[str, List[Callable]] = {}

    # ── Registration ──────────────────────────────────────
    def subscribe(self, event_type: str, handler: Callable) -> None:
        if asyncio.iscoroutinefunction(handler):
            self._async_listeners.setdefault(event_type, []).append(handler)
        else:
            self._sync_listeners.setdefault(event_type, []).append(handler)
        logger.debug(f"EventBus: subscribed {handler.__name__} to [{event_type}]")

    def unsubscribe(self, event_type: str, handler: Callable) -> None:
        for store in (self._sync_listeners, self._async_listeners):
            if event_type in store and handler in store[event_type]:
                store[event_type].remove(handler)

    # ── Sync dispatch ─────────────────────────────────────
    def publish(self, event_type: str, data: Any = None) -> None:
        for handler in self._sync_listeners.get(event_type, []):
            try:
                handler(data)
            except Exception as exc:
                logger.error(f"EventBus sync handler error [{event_type}]: {exc}")

    # ── Async dispatch ────────────────────────────────────
    async def publish_async(self, event_type: str, data: Any = None) -> None:
        # Fire sync handlers first
        self.publish(event_type, data)
        # Then async
        for handler in self._async_listeners.get(event_type, []):
            try:
                await handler(data)
            except Exception as exc:
                logger.error(f"EventBus async handler error [{event_type}]: {exc}")


# Singleton instance
event_bus = EventBus()
