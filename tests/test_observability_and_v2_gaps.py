import os
import sys
import asyncio
import json

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient

from backend.core.config import resolve_integration_url, settings
from backend.main import app, init_db
from chaos_lab.runner import chaos_runner


def run_all():
    init_db()
    assert settings.PORT == 8888, f"Expected safe default port 8888, got {settings.PORT}"

    # 1. Cross-environment URL resolution checks
    resolved_prom = resolve_integration_url("http://nexus-prometheus:9090", "nexus-prometheus", 9090)
    assert resolved_prom == "http://127.0.0.1:9090", f"Unexpected resolved prom URL: {resolved_prom}"
    resolved_loki = resolve_integration_url("http://nexus-loki:3100", "nexus-loki", 3100)
    assert resolved_loki == "http://127.0.0.1:3100", f"Unexpected resolved loki URL: {resolved_loki}"
    print("[PASS] Cross-environment DNS resolution & default port 8888 verified.")

    client = TestClient(app)

    # 2. Bulk node registration + labels + filtering
    bulk_resp = client.post("/api/nodes/bulk-register", json={
        "nodes": [
            {"hostname": "test-node-alpha", "ip_address": "10.0.0.21", "os_platform": "Linux", "host_group": "prod-eu", "labels": {"tier": "api"}},
            {"hostname": "test-node-beta", "ip_address": "10.0.0.22", "os_platform": "Windows", "host_group": "prod-us", "labels": {"tier": "db"}}
        ]
    })
    assert bulk_resp.status_code == 200, bulk_resp.text
    bulk_data = bulk_resp.json()
    assert bulk_data["count"] == 2
    alpha_id = bulk_data["nodes"][0]["node_id"]
    beta_id = bulk_data["nodes"][1]["node_id"]

    eu_nodes = client.get("/api/nodes/", params={"host_group": "prod-eu"}).json()
    assert any(n["name"] == "test-node-alpha" and n["status"] == "AGENT NOT CONNECTED" for n in eu_nodes)

    client.delete(f"/api/nodes/{alpha_id}")
    client.delete(f"/api/nodes/{beta_id}")
    print("[PASS] Multi-host bulk registration, host groups, labels & honest AGENT NOT CONNECTED verified.")

    # 3. Knowledge runbook feedback tracking
    fb_resp = client.post("/api/knowledge/feedback", json={"runbook_id": "runbook-cpu-saturation", "success": True})
    assert fb_resp.status_code == 200, fb_resp.text
    assert fb_resp.json()["success_count"] >= 1
    assert fb_resp.json()["effectiveness_rate"] > 0
    print("[PASS] Knowledge RAG feedback & effectiveness tracking verified.")

    # 4. Expanded Chaos Lab (>= 12 scenarios + live isolated scenario execution)
    assert len(chaos_runner.SCENARIOS) >= 12, f"Expected >= 12 scenarios, got {len(chaos_runner.SCENARIOS)}"
    for sc in ("disk_pressure", "application_crash", "network_failure", "service_latency", "log_error_spike"):
        res = asyncio.run(chaos_runner.run_experiment(sc, target="pytest-chaos-target"))
        assert res["scenario"] == sc
        assert res["status"] != "FAILED", f"Scenario {sc} failed: {res}"
    print(f"[PASS] Chaos Lab {len(chaos_runner.SCENARIOS)} scenarios + isolated tests verified.")

    # 5. Live 19-agent catalog & 10-question structured RCA via simulated incident
    agents_payload = client.get("/api/agents/").json()
    agents = agents_payload.get("agents", [])
    assert len(agents) >= 19, f"Expected >= 19 agents including specialist stages, got {len(agents)}"

    sim_resp = client.post("/api/incidents/simulate", params={"scenario": "cpu_saturation", "target": "test-node-rca"})
    assert sim_resp.status_code == 200, sim_resp.text
    inc_id = sim_resp.json()["incident_id"]
    inv_resp = client.post(f"/api/incidents/trigger-investigation/{inc_id}")
    assert inv_resp.status_code == 200, inv_resp.text
    inc_detail = client.get(f"/api/incidents/{inc_id}").json()
    assert inc_detail["rca"] is not None
    assert "what_happened" in (inc_detail["rca"].get("structured_rca") or {}), f"Missing 10-Q RCA: {inc_detail['rca']}"
    assert len(inc_detail["rca"].get("alternative_hypotheses") or []) >= 1
    print("[PASS] 19-agent pipeline, 10-question structured RCA & alternative hypotheses verified.")


if __name__ == "__main__":
    run_all()
