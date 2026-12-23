import time
import uuid
import logging
import threading
import numpy as np
from collections import deque
from datetime import datetime, timezone
from typing import Dict, Any, List
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("nexus.core.telemetry")


class LiveTelemetryStore:
    """
    Thread-safe store capturing real HTTP request telemetry, error rates,
    P95 latency quantiles, and recent OpenTelemetry distributed spans.
    """
    def __init__(self, max_spans: int = 200):
        self._lock = threading.Lock()
        self.request_timestamps = deque(maxlen=2000)
        self.error_timestamps = deque(maxlen=2000)
        self.latencies_ms = deque(maxlen=500)
        self.recent_spans: deque = deque(maxlen=max_spans)
        self.total_requests: int = 0
        self.total_errors: int = 0

    def record_span(
        self,
        trace_id: str,
        span_id: str,
        service_name: str,
        operation: str,
        status_code: int,
        duration_ms: float
    ):
        now = time.time()
        span_record = {
            "trace_id": trace_id,
            "span_id": span_id,
            "service": service_name,
            "operation": operation,
            "status_code": status_code,
            "duration_ms": duration_ms,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        with self._lock:
            self.total_requests += 1
            self.request_timestamps.append(now)
            self.latencies_ms.append(duration_ms)
            if status_code >= 500:
                self.total_errors += 1
                self.error_timestamps.append(now)
            self.recent_spans.appendleft(span_record)

    def get_snapshot(self, window_seconds: int = 60) -> Dict[str, Any]:
        now = time.time()
        cutoff = now - window_seconds
        with self._lock:
            req_in_window = sum(1 for ts in self.request_timestamps if ts >= cutoff)
            err_in_window = sum(1 for ts in self.error_timestamps if ts >= cutoff)
            lat_list = list(self.latencies_ms)
            p95_latency = float(np.percentile(lat_list, 95)) if lat_list else 0.0
            median_latency = float(np.median(lat_list)) if lat_list else 0.0

        req_rate_rps = round(req_in_window / float(window_seconds), 3)
        error_rate_pct = round((err_in_window / req_in_window * 100.0), 2) if req_in_window > 0 else 0.0

        return {
            "request_rate_rps": req_rate_rps,
            "error_rate_pct": error_rate_pct,
            "latency_p95_ms": round(p95_latency, 2),
            "latency_median_ms": round(median_latency, 2),
            "total_requests": self.total_requests,
            "total_errors": self.total_errors
        }

    def get_spans(self, service_name: str = None, limit: int = 25) -> List[Dict[str, Any]]:
        with self._lock:
            spans = list(self.recent_spans)
        if service_name:
            filtered = [s for s in spans if service_name.lower() in s["service"].lower() or service_name.lower() in s["operation"].lower()]
            return (filtered if filtered else spans)[:limit]
        return spans[:limit]


live_telemetry_store = LiveTelemetryStore()


class OpenTelemetryMiddleware(BaseHTTPMiddleware):
    """
    OpenTelemetry-compatible distributed tracing middleware.
    Attaches W3C trace context, measures real span latency, and populates live telemetry store.
    """
    async def dispatch(self, request: Request, call_next):
        trace_id = request.headers.get("x-trace-id", str(uuid.uuid4()).replace("-", ""))
        span_id = str(uuid.uuid4()).replace("-", "")[:16]
        start_time = time.time()

        request.state.trace_id = trace_id
        request.state.span_id = span_id

        status_code = 500
        try:
            response: Response = await call_next(request)
            status_code = response.status_code
            duration_ms = round((time.time() - start_time) * 1000, 2)

            response.headers["X-Trace-ID"] = trace_id
            response.headers["X-Span-ID"] = span_id
            response.headers["X-Response-Time-MS"] = str(duration_ms)

            live_telemetry_store.record_span(
                trace_id=trace_id,
                span_id=span_id,
                service_name="nexus-ai-backend",
                operation=f"{request.method} {request.url.path}",
                status_code=status_code,
                duration_ms=duration_ms
            )
            return response
        except Exception as exc:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            live_telemetry_store.record_span(
                trace_id=trace_id,
                span_id=span_id,
                service_name="nexus-ai-backend",
                operation=f"{request.method} {request.url.path}",
                status_code=500,
                duration_ms=duration_ms
            )
            logger.error(f"[TRACE:{trace_id}:{span_id}] Unhandled error on {request.method} {request.url.path} in {duration_ms}ms: {exc}")
            raise exc
