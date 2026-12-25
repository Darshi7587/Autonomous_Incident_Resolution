import asyncio
import logging
from collections import deque
from datetime import datetime, timezone
from typing import Dict, Any, Callable, Awaitable, List

logger = logging.getLogger("nexus.core.event_bus")


class TelemetryEventBus:
    """
    Lightweight asynchronous event & telemetry processing bus (Phase 4).
    Normalizes host, agent, container, database, network, anomaly, and security events
    with bounded in-memory ring history and async subscriber dispatch.
    """
    def __init__(self, maxlen: int = 500):
        self._history: deque = deque(maxlen=maxlen)
        self._subscribers: Dict[str, List[Callable[[Dict[str, Any]], Awaitable[None]]]] = {}

    def subscribe(self, topic: str, handler: Callable[[Dict[str, Any]], Awaitable[None]]):
        self._subscribers.setdefault(topic, []).append(handler)

    async def publish(self, topic: str, payload: Dict[str, Any], source: str = "rio-core"):
        event = {
            "topic": topic,
            "source": source,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "payload": payload
        }
        self._history.append(event)
        handlers = list(self._subscribers.get(topic, [])) + list(self._subscribers.get("*", []))
        for h in handlers:
            try:
                await h(event)
            except Exception as exc:
                logger.debug(f"EventBus subscriber error on {topic}: {exc}")

    def recent_events(self, topic: str = None, limit: int = 50) -> List[Dict[str, Any]]:
        rows = list(self._history)
        if topic:
            rows = [r for r in rows if r["topic"] == topic]
        return list(reversed(rows[-limit:]))


event_bus = TelemetryEventBus(maxlen=500)
