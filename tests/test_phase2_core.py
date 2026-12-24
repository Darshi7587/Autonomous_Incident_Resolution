import os
import sys
import uuid
import shutil
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi import FastAPI, Depends
from fastapi.testclient import TestClient
from backend.core.config import settings
from backend.core.security import get_current_user, require_role, create_access_token, generate_node_token, hash_node_token
from backend.core.rate_limiter import RateLimitMiddleware
from backend.core.telemetry import live_telemetry_store
from backend.detection.dynamic_baseline import DynamicBaselineEstimator
from backend.correlation.correlator import IncidentCorrelator
from backend.database.session import init_db, SessionLocal
from backend.database.models import Incident, TraceSpan
from scripts.backup_db import backup_database


def test_contamination_free_baseline():
    est = DynamicBaselineEstimator(window_size=20, k_factor=2.5)
    for _ in range(15):
        res = est.update_and_evaluate("cpu_test", 20.0)
        assert not res["is_anomalous"]

    # Feed 20 sustained extreme spikes (e.g. 95%)
    for _ in range(20):
        spike = est.update_and_evaluate("cpu_test", 95.0)
        assert spike["is_anomalous"], "Contamination occurred: sustained spike stopped being detected!"
        assert spike["median"] == 20.0, f"Baseline median drifted to {spike['median']}!"
    print("[PASS] Contamination-free dynamic baseline verified.")


def test_incident_deduplication():
    init_db()
    correlator = IncidentCorrelator(correlation_window_seconds=300)
    unique_host = f"dedup-test-host-{uuid.uuid4().hex[:6]}"
    with SessionLocal() as db:
        first = correlator.correlate_alert({
            "service": unique_host,
            "metric_name": "disk_utilization_pct",
            "current_value": 92.0,
            "baseline_value": 60.0,
            "severity": "HIGH"
        }, db)
        assert first["action"] == "CREATED_NEW_INCIDENT"
        inc_id = first["incident_id"]

        for i in range(5):
            nxt = correlator.correlate_alert({
                "service": unique_host,
                "metric_name": "disk_utilization_pct",
                "current_value": 92.5 + i * 0.1,
                "baseline_value": 60.0,
                "severity": "HIGH"
            }, db)
            assert nxt["incident_id"] == inc_id
            assert nxt["action"] in ("DEDUPLICATED_OPEN_INCIDENT", "ATTACHED_TO_EXISTING_INCIDENT")

        # Cleanup
        row = db.query(Incident).filter(Incident.id == inc_id).first()
        if row:
            db.delete(row)
            db.commit()
    print("[PASS] Open-incident deduplication verified (zero duplicate incident storm).")


def test_strict_auth_and_rate_limiter():
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, max_requests_per_minute=4)

    @app.get("/protected")
    def protected(user=Depends(get_current_user)):
        return {"user": user}

    @app.get("/admin-only")
    def admin_only(user=Depends(require_role(["admin"]))):
        return {"ok": True}

    old_strict = settings.STRICT_AUTH
    settings.STRICT_AUTH = True
    try:
        client = TestClient(app)
        # 1. Missing token -> 401
        r1 = client.get("/protected")
        assert r1.status_code == 401, f"Expected 401, got {r1.status_code}"

        # 2. Operator token on admin route -> 403
        op_tok = create_access_token({"username": "op1", "role": "operator"})
        r2 = client.get("/admin-only", headers={"Authorization": f"Bearer {op_tok}"})
        assert r2.status_code == 403, f"Expected 403, got {r2.status_code}"

        # 3. Admin token on admin route -> 200
        adm_tok = create_access_token({"username": "adm1", "role": "admin"})
        r3 = client.get("/admin-only", headers={"Authorization": f"Bearer {adm_tok}"})
        assert r3.status_code == 200

        # 4. Rate limiter -> 429 on 5th request
        r4 = client.get("/protected")
        r5 = client.get("/protected")
        assert r5.status_code == 429, f"Expected 429 rate limit, got {r5.status_code}"
    finally:
        settings.STRICT_AUTH = old_strict

    raw_nt = generate_node_token()
    assert raw_nt.startswith("rio_node_") and len(hash_node_token(raw_nt)) == 64
    print("[PASS] Strict JWT auth, RBAC 403, rate limiter 429, and node token hashing verified.")


def test_trace_span_persistence_and_backup():
    init_db()
    tid = uuid.uuid4().hex
    live_telemetry_store.record_span(tid, "span1234", "nexus-ai-backend", "GET /test", 200, 12.3)
    with SessionLocal() as db:
        flushed = live_telemetry_store.flush_spans_to_db(db)
        assert flushed >= 1
        found = db.query(TraceSpan).filter(TraceSpan.trace_id == tid).first()
        assert found is not None and found.duration_ms == 12.3
        db.delete(found)
        db.commit()

    tmp_bk = "./data/test_backups"
    res = backup_database(backup_dir=tmp_bk, retain_count=2)
    assert len(res["artifacts"]) >= 1
    shutil.rmtree(tmp_bk, ignore_errors=True)
    print("[PASS] TraceSpan SQL persistence and DB/Chroma backup verified.")


if __name__ == "__main__":
    test_contamination_free_baseline()
    test_incident_deduplication()
    test_strict_auth_and_rate_limiter()
    test_trace_span_persistence_and_backup()
    print("=== PHASE 2 TESTS ALL PASSED ===")
