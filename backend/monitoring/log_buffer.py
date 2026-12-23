import logging
import threading
import time
from collections import deque
from typing import Dict, Any, List, Optional


class RealLogRingBuffer(logging.Handler):
    """
    Thread-safe logging handler capturing real runtime logs from NEXUS AI backend
    and monitored services for real-time Log Intelligence analysis.
    """
    def __init__(self, maxlen: int = 500):
        super().__init__()
        self._lock = threading.Lock()
        self._buffer = deque(maxlen=maxlen)

    def emit(self, record: logging.LogRecord):
        try:
            msg = self.format(record)
            entry = {
                "timestamp_ns": int(record.created * 1e9),
                "timestamp_iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(record.created)),
                "level": record.levelname,
                "logger": record.name,
                "line": msg,
                "labels": {"service": "nexus-ai-backend", "logger": record.name, "level": record.levelname}
            }
            with self._lock:
                self._buffer.appendleft(entry)
        except Exception:
            pass

    def query_logs(
        self,
        service: Optional[str] = None,
        levels: tuple = ("WARNING", "ERROR", "CRITICAL"),
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        with self._lock:
            items = list(self._buffer)
        results = []
        for item in items:
            if levels and item["level"] not in levels:
                continue
            if service and service.lower() not in item["line"].lower() and service.lower() not in item["logger"].lower():
                continue
            results.append(item)
            if len(results) >= limit:
                break
        return results

    def get_recent(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._buffer)[:limit]


real_log_buffer = RealLogRingBuffer(maxlen=1000)
real_log_buffer.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
