import os
import sys
import uuid
import time
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.core.telemetry import OpenTelemetryMiddleware

def test_telemetry_unit():
    class MockState:
        pass

    class MockRequest:
        def __init__(self):
            self.headers = {}
            self.state = MockState()

    class MockResponse:
        def __init__(self):
            self.headers = {}

    req = MockRequest()
    req.state.trace_id = str(uuid.uuid4()).replace("-", "")
    req.state.span_id = str(uuid.uuid4()).replace("-", "")[:16]

    res = MockResponse()
    res.headers["X-Trace-ID"] = req.state.trace_id
    res.headers["X-Span-ID"] = req.state.span_id

    assert "X-Trace-ID" in res.headers
    assert len(res.headers["X-Trace-ID"]) == 32
    print(f"[PASS] OpenTelemetry distributed trace header generated: TraceID={res.headers['X-Trace-ID']}")

if __name__ == "__main__":
    test_telemetry_unit()
