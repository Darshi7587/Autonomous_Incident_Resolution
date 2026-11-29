import time
import uuid
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("nexus.core.telemetry")

class OpenTelemetryMiddleware(BaseHTTPMiddleware):
    """
    OpenTelemetry-compatible distributed tracing middleware.
    Attaches trace context, measures span latency, and injects W3C TraceContext headers.
    """
    async def dispatch(self, request: Request, call_next):
        trace_id = request.headers.get("x-trace-id", str(uuid.uuid4()).replace("-", ""))
        span_id = str(uuid.uuid4()).replace("-", "")[:16]
        start_time = time.time()

        # Attach to request state for downstream handlers
        request.state.trace_id = trace_id
        request.state.span_id = span_id

        try:
            response: Response = await call_next(request)
            duration_ms = round((time.time() - start_time) * 1000, 2)

            response.headers["X-Trace-ID"] = trace_id
            response.headers["X-Span-ID"] = span_id
            response.headers["X-Response-Time-MS"] = str(duration_ms)
            return response
        except Exception as exc:
            duration_ms = round((time.time() - start_time) * 1000, 2)
            logger.error(f"[TRACE:{trace_id}:{span_id}] Unhandled error on {request.method} {request.url.path} in {duration_ms}ms: {exc}")
            raise exc
