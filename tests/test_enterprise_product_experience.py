import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import asyncio
from fastapi.testclient import TestClient

from backend.integrations.opentelemetry.client import OpenTelemetryClient
from backend.main import app, init_db


def run_all():
    init_db()
    # 1. Honest OpenTelemetry External Collector Check (must not falsely report Connected when collector offline)
    otel_offline = OpenTelemetryClient(endpoint="http://127.0.0.1:59995")
    res_otel = asyncio.run(otel_offline.check_health())
    assert res_otel["connected"] is False, f"Expected disconnected when collector offline, got {res_otel}"
    assert res_otel["status"] == "Disconnected"
    assert res_otel.get("in_process_tracing") is True
    print("[PASS] Honest OTel collector vs in-process tracing separation verified.")

    client = TestClient(app)

    # 2. Operations Command Center condition summary & live/demo separation
    ov = client.get("/api/overview/").json()
    for key in ("condition_summary", "operations_timeline", "live_vs_demo", "investigating_incidents", "verified_recoveries"):
        assert key in ov, f"Missing overview key: {key}"
    assert "broken" in ov["condition_summary"] and "requires_attention" in ov["condition_summary"]
    print("[PASS] Operations Command Center condition summary & timeline verified.")

    # 3. Infrastructure Digital Twin deep component inspector
    topo = client.get("/api/topology/").json()
    assert len(topo["nodes"]) >= 1
    first_node = topo["nodes"][0]["id"]
    insp = client.get(f"/api/topology/node/{first_node}").json()
    for k in ("name", "node_type", "upstream_callers", "downstream_dependencies", "related_incidents"):
        assert k in insp, f"Missing inspector key: {k}"
    print(f"[PASS] Digital Twin component inspector verified for node '{first_node}'.")

    # 4. Unified Observability Explorer endpoints
    obs_sum = client.get("/api/observability/summary").json()
    assert "prometheus" in obs_sum and "loki" in obs_sum and "otel" in obs_sum
    traces = client.get("/api/observability/traces").json()
    assert "spans" in traces
    logs = client.get("/api/observability/logs").json()
    assert "runtime_logs" in logs and "loki_logs" in logs
    prom_q = client.get("/api/observability/prometheus/query", params={"promql": "up"}).json()
    assert prom_q["promql"] == "up"
    print("[PASS] Observability Explorer (Metrics, Traces, Logs, PromQL) verified.")

    # 5. Predictive Intelligence detailed anomaly breakdown
    rio = client.get("/api/analytics/rio-map").json()
    assert "prediction" in rio and "anomalies_detailed" in rio
    assert "severity" in rio["prediction"] and "exhaustion_predictions" in rio["prediction"]
    print("[PASS] Predictive Intelligence structured anomaly narratives verified.")

    # 6. 11-Stage Evidence-Driven Autonomous Recovery Loop on incidents
    incs = client.get("/api/incidents/?limit=1").json()
    assert len(incs) >= 1
    detail = client.get(f"/api/incidents/{incs[0]['id']}").json()
    stages = detail.get("recovery_loop_stages", [])
    assert len(stages) == 11, f"Expected 11 recovery loop stages, got {len(stages)}"
    print("[PASS] 11-stage Evidence-Driven Autonomous Recovery Loop verified.")


if __name__ == "__main__":
    run_all()
