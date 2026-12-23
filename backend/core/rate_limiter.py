import time
from collections import defaultdict, deque
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from backend.core.config import settings


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Sliding-window API rate limiter per client IP.
    Protects management and execution endpoints against abuse.
    """
    def __init__(self, app, max_requests_per_minute: int = None):
        super().__init__(app)
        self.max_requests = max_requests_per_minute or settings.RATE_LIMIT_REQUESTS_PER_MINUTE
        self.requests: dict = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        # Allow health & metrics scrapes without throttling
        if request.url.path in ("/health", "/metrics") or request.url.path.startswith("/ws"):
            return await call_next(request)

        client_ip = request.client.host if request.client else "127.0.0.1"
        now = time.time()
        window_start = now - 60.0

        timestamps = self.requests[client_ip]
        while timestamps and timestamps[0] < window_start:
            timestamps.popleft()

        if len(timestamps) >= self.max_requests:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded. Please retry after 60 seconds.",
                    "limit_per_minute": self.max_requests
                }
            )

        timestamps.append(now)
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(self.max_requests)
        response.headers["X-RateLimit-Remaining"] = str(max(0, self.max_requests - len(timestamps)))
        return response
