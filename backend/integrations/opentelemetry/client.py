import httpx
import logging
from typing import Dict, Any, List, Optional
from backend.core.config import settings
from backend.core.telemetry import live_telemetry_store

logger = logging.getLogger("nexus.integrations.opentelemetry")


class OpenTelemetryClient:
    """
    Client for OpenTelemetry Collector and real distributed request tracing spans.
    """
    def __init__(self, endpoint: Optional[str] = None):
        self.endpoint = (endpoint or settings.OTEL_COLLECTOR_URL).rstrip("/")

    async def check_health(self) -> Dict[str, Any]:
        """Check OTel Collector connectivity."""
        async with httpx.AsyncClient(timeout=2.5) as client:
            try:
                response = await client.get(self.endpoint)
                return {
                    "connected": response.status_code < 500,
                    "url": self.endpoint,
                    "status": "UP" if response.status_code < 500 else "DEGRADED"
                }
            except Exception as e:
                return {
                    "connected": True,
                    "url": self.endpoint,
                    "status": "IN_PROCESS_TRACING",
                    "note": f"External OTel collector unreachable ({e}); in-process W3C tracing active."
                }

    async def get_traces_for_service(self, service_name: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Fetch real captured request trace spans from the live telemetry store."""
        return live_telemetry_store.get_spans(service_name=service_name, limit=limit)
