"""
monitoring/health_monitor.py — System health monitoring and auto-recovery.

Responsibilities:
  • Periodic heartbeat checks on all subsystems
  • WebSocket connection monitoring
  • Database connectivity checks
  • Automatic reconnection triggers
  • Health state logging and persistence
"""
import asyncio
import time
from datetime import datetime, timezone
from typing import Dict, Optional

from core.logger import logger


class ComponentHealth:
    """Health state for a single component."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.status: str = "UNKNOWN"
        self.last_heartbeat: float = 0
        self.consecutive_failures: int = 0
        self.total_failures: int = 0
        self.details: str = ""

    def beat(self, details: str = "") -> None:
        """Record a successful heartbeat."""
        self.status = "HEALTHY"
        self.last_heartbeat = time.time()
        self.consecutive_failures = 0
        self.details = details

    def fail(self, reason: str = "") -> None:
        """Record a failure."""
        self.status = "UNHEALTHY"
        self.consecutive_failures += 1
        self.total_failures += 1
        self.details = reason

    @property
    def seconds_since_heartbeat(self) -> float:
        if self.last_heartbeat == 0:
            return float("inf")
        return time.time() - self.last_heartbeat

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "status": self.status,
            "last_heartbeat": self.last_heartbeat,
            "seconds_ago": round(self.seconds_since_heartbeat, 1),
            "consecutive_failures": self.consecutive_failures,
            "total_failures": self.total_failures,
            "details": self.details,
        }


class HealthMonitor:
    """
    Central health monitor that checks all system components.

    Components register themselves, and the monitor periodically
    checks their health and triggers recovery actions.
    """

    STALE_THRESHOLD = 60  # seconds without heartbeat = stale

    def __init__(self, check_interval: int = 30) -> None:
        self._components: Dict[str, ComponentHealth] = {}
        self._check_interval = check_interval
        self._running = False
        self._recovery_handlers: Dict[str, callable] = {}
        self._db = None

    # ── Component Registration ────────────────────────────

    def register(self, name: str, recovery_handler: callable = None) -> ComponentHealth:
        """Register a component for monitoring."""
        component = ComponentHealth(name)
        self._components[name] = component
        if recovery_handler:
            self._recovery_handlers[name] = recovery_handler
        logger.info(f"HealthMonitor: registered component '{name}'")
        return component

    def heartbeat(self, name: str, details: str = "") -> None:
        """Record a heartbeat for a component."""
        if name in self._components:
            self._components[name].beat(details)

    def report_failure(self, name: str, reason: str = "") -> None:
        """Report a failure for a component."""
        if name in self._components:
            self._components[name].fail(reason)
            logger.warning(f"HealthMonitor: {name} failure #{self._components[name].consecutive_failures} — {reason}")

    # ── Health Checks ─────────────────────────────────────

    def get_status(self) -> Dict:
        """Get full system health status."""
        components = {}
        overall = "HEALTHY"

        for name, comp in self._components.items():
            # Mark stale components
            if comp.seconds_since_heartbeat > self.STALE_THRESHOLD:
                comp.status = "STALE"

            components[name] = comp.to_dict()

            if comp.status != "HEALTHY":
                overall = "DEGRADED"

        return {
            "overall": overall,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "components": components,
        }

    def is_healthy(self) -> bool:
        return self.get_status()["overall"] == "HEALTHY"

    # ── Async Monitor Loop ────────────────────────────────

    async def start(self) -> None:
        """Start the monitoring loop."""
        self._running = True
        logger.info(f"HealthMonitor: started (interval={self._check_interval}s)")

        while self._running:
            try:
                await self._check_all()
            except Exception as exc:
                logger.error(f"HealthMonitor: check loop error → {exc}")

            await asyncio.sleep(self._check_interval)

    def stop(self) -> None:
        self._running = False
        logger.info("HealthMonitor: stopping")

    async def _check_all(self) -> None:
        """Check all components and trigger recovery if needed."""
        status = self.get_status()

        unhealthy = [
            name for name, comp in status["components"].items()
            if comp["status"] != "HEALTHY"
        ]

        if unhealthy:
            logger.warning(
                f"HealthMonitor: unhealthy components: {unhealthy} "
                f"(overall={status['overall']})"
            )

            # Trigger recovery for components with handlers
            for name in unhealthy:
                if name in self._recovery_handlers:
                    comp = self._components[name]
                    if comp.consecutive_failures >= 3:
                        logger.info(f"HealthMonitor: triggering recovery for '{name}'")
                        try:
                            handler = self._recovery_handlers[name]
                            if asyncio.iscoroutinefunction(handler):
                                await handler()
                            else:
                                handler()
                        except Exception as exc:
                            logger.error(f"HealthMonitor: recovery failed for '{name}' → {exc}")
        else:
            logger.debug(f"HealthMonitor: all systems healthy")

    # ── Database Persistence ──────────────────────────────

    def persist_status(self, db) -> None:
        """Write current health status to the system_health table."""
        try:
            for name, comp in self._components.items():
                db.execute(
                    """
                    INSERT INTO system_health (component, status, last_heartbeat, details)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (component)
                    DO UPDATE SET status = EXCLUDED.status,
                                  last_heartbeat = EXCLUDED.last_heartbeat,
                                  details = EXCLUDED.details
                    """,
                    (
                        name,
                        comp.status,
                        datetime.fromtimestamp(comp.last_heartbeat, tz=timezone.utc)
                        if comp.last_heartbeat
                        else None,
                        comp.details,
                    ),
                )
        except Exception as exc:
            logger.error(f"HealthMonitor: persist failed → {exc}")
