import httpx
import logging
from typing import Dict, Any, List, Optional
from backend.core.config import settings
from backend.core.telemetry import live_telemetry_store
from backend.database.session import SessionLocal
from backend.database.models import TraceSpan

logger = logging.getLogger("nexus.integrations.opentelemetry")


class OpenTelemetryClient:
    """
    Client for OpenTelemetry Collector and real distributed request tracing spans
    (backed by both live in-process buffer and persisted trace_spans SQL table).
    """
    def __init__(self, endpoint: Optional[str] = None):
        self.endpoint = (endpoint or settings.OTEL_COLLECTOR_URL).rstrip("/")

    async def check_health(self) -> Dict[str, Any]:
        """Check OTel Collector connectivity."""
        async with httpx.AsyncClient(timeout=1.5) as client:
            try:
                response = await client.get(self.endpoint)
                reachable = response.status_code < 500
                return {
                    "connected": reachable,
                    "url": self.endpoint,
                    "status": "Connected" if reachable else "Degraded",
                    "in_process_tracing": True,
                    "diagnostic": f"External OTel Collector HTTP {response.status_code}; W3C TraceContext middleware active."
                }
            except Exception as e:
                return {
                    "connected": False,
                    "url": self.endpoint,
                    "status": "Disconnected",
                    "in_process_tracing": True,
                    "diagnostic": f"External OTel Collector offline ({e.__class__.__name__}); in-process TraceContext middleware captures backend HTTP spans."
                }

    async def get_traces_for_service(self, service_name: str, limit: int = 20) -> List[Dict[str, Any]]:
        """Fetch real captured request trace spans from live store or persisted trace_spans table."""
        spans = live_telemetry_store.get_spans(service_name=service_name, limit=limit)
        if spans:
            return spans

        with SessionLocal() as db:
            rows = db.query(TraceSpan).order_by(TraceSpan.timestamp.desc()).limit(limit).all()
            return [
                {
                    "trace_id": r.trace_id,
                    "span_id": r.span_id,
                    "service": r.service_name,
                    "operation": r.operation,
                    "status_code": r.status_code,
                    "duration_ms": r.duration_ms,
                    "timestamp": r.timestamp.isoformat() if r.timestamp else None
                }
                for r in rows
            ]
