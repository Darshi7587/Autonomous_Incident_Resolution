import os
import sys
import uuid
import shutil
import asyncio
import tempfile
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.detection.changepoint import ChangePointAndTrendAnalyzer
from backend.detection.isolation_forest import MultivariateAnomalyDetector
from backend.detection.dynamic_baseline import DynamicBaselineEstimator
from backend.detection.evaluator import compute_classification_metrics
from backend.agents.anomaly_agent import AnomalyDetectionAgent
from backend.agents.dependency_agent import ServiceDependencyAgent
from backend.agents.rca_agent import RootCauseAnalysisAgent
from backend.database.session import init_db, SessionLocal
from backend.database.models import InfrastructureNode, ServiceDependency


async def run_tests():
    init_db()

    # 1. ChangePointAndTrendAnalyzer (CUSUM + Trend Forecast + Drift)
    cp = ChangePointAndTrendAnalyzer(window_size=30, cusum_threshold=4.5)
    for i in range(15):
        r0 = cp.evaluate("cpu_utilization_pct", 22.0 + (i % 3) * 0.5)
        assert not r0["change_point_detected"]

    shifted = False
    last_cp = None
    for _ in range(6):
        last_cp = cp.evaluate("cpu_utilization_pct", 88.0)
        if last_cp["change_point_detected"]:
            shifted = True
    assert shifted, f"Expected CUSUM change point on sudden shift, got {last_cp}"
    assert last_cp["trend_slope"] > 0.0
    assert last_cp["drift_detected"] is True
    assert last_cp["forecast_next"] > 30.0
    print("[OK] ChangePointAndTrendAnalyzer CUSUM + trend + drift passed")

    # 2. Isolation Forest Persistence + Top Contributing Features
    tmp_dir = tempfile.mkdtemp(prefix="rio_if_test_")
    try:
        detector = MultivariateAnomalyDetector(contamination=0.05, model_dir=tmp_dir)
        rng = np.random.default_rng(42)
        healthy = np.column_stack([
            rng.normal(25.0, 3.0, 40),
            rng.normal(48.0, 4.0, 40),
            rng.normal(55.0, 2.0, 40),
            rng.normal(120.0, 15.0, 40),
            rng.normal(18.0, 3.0, 40),
            rng.normal(0.2, 0.1, 40),
            rng.normal(45.0, 5.0, 40),
        ])
        assert detector.fit_baseline(healthy) is True
        model_file = os.path.join(tmp_dir, "isolation_forest_v1.joblib")
        assert os.path.exists(model_file), "Expected joblib model artifact on disk"

        # Reload in fresh detector instance
        reloaded = MultivariateAnomalyDetector(contamination=0.05, model_dir=tmp_dir)
        assert reloaded.is_fitted is True
        out = reloaded.score_vector([97.0, 93.0, 88.0, 3200.0, 250.0, 28.0, 1450.0])
        assert out["is_anomalous"] is True
        assert out["model_status"] == "ONLINE"
        assert len(out.get("top_contributing_features", [])) == 3
        print(f"[OK] IsolationForest persistence + attribution passed (top={out['top_contributing_features'][0]['feature']})")
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    # 3. AnomalyDetectionAgent integration with CUSUM & IsolationForest
    base_est = DynamicBaselineEstimator(window_size=30)
    for i in range(12):
        base_est.update_and_evaluate("cpu_utilization_pct", 20.0 + (i % 2))
    anom_agent = AnomalyDetectionAgent(base_est, MultivariateAnomalyDetector(model_dir=tmp_dir))
    state = {
        "incident_id": f"inc-test-{uuid.uuid4().hex[:6]}",
        "incident_title": "Test Spike",
        "affected_resources": ["primary-postgres"],
        "active_metrics": {
            "live_snapshot": {
                "cpu": 96.0, "memory": 82.0, "disk": 60.0,
                "net_rate_kbps": 400.0, "request_rate_rps": 30.0,
                "error_rate_pct": 12.0, "latency": 850.0
            }
        },
        "anomaly_findings": [],
        "log_evidence": [],
        "trace_evidence": [],
        "recent_deployments": [],
        "matched_runbooks": [],
        "agent_logs": []
    }
    state = await anom_agent.execute(state)
    assert len(state["anomaly_findings"]) >= 1
    assert "changepoint.evaluate" in state["agent_logs"][-1]["tool_calls"]
    print(f"[OK] AnomalyDetectionAgent integrated evaluation passed ({len(state['anomaly_findings'])} findings)")

    # 4. Evaluation Metrics Computation
    metrics = compute_classification_metrics([1, 1, 0, 0, 1, 0], [1, 1, 0, 1, 1, 0])
    assert metrics["tp"] == 3 and metrics["fp"] == 1 and metrics["tn"] == 2 and metrics["fn"] == 0
    assert metrics["recall"] == 1.0
    assert metrics["precision"] == 0.75
    print(f"[OK] Evaluation metrics passed (precision={metrics['precision']}, recall={metrics['recall']}, f1={metrics['f1_score']})")

    # 5. DependencyGraphRanker + ServiceDependencyAgent + RootCauseAnalysisAgent
    tag = uuid.uuid4().hex[:6]
    n_fe = f"test-fe-{tag}"
    n_api = f"test-api-{tag}"
    n_db = f"test-db-{tag}"
    with SessionLocal() as db:
        db.add_all([
            InfrastructureNode(name=n_fe, node_type="service", status="DEGRADED"),
            InfrastructureNode(name=n_api, node_type="service", status="DEGRADED"),
            InfrastructureNode(name=n_db, node_type="database", status="CRITICAL"),
            ServiceDependency(upstream_service=n_fe, downstream_service=n_api, dependency_type="HTTP", is_critical=True),
            ServiceDependency(upstream_service=n_api, downstream_service=n_db, dependency_type="SQL", is_critical=True),
        ])
        db.commit()

    try:
        state["affected_resources"] = [n_fe, n_api, n_db]
        state["log_evidence"] = [{"source": "test", "container": n_db, "line": f"FATAL connection pool exhausted on {n_db}"}]
        dep_agent = ServiceDependencyAgent()
        state = await dep_agent.execute(state)
        ranked = state["dependency_graph"]["ranked_candidates"]
        assert ranked[0]["component"] == n_db, f"Expected {n_db} ranked #1 root cause, got {ranked}"

        rca_agent = RootCauseAnalysisAgent()
        state = await rca_agent.execute(state)
        assert any(e["type"] == "DEPENDENCY_GRAPH_RCA" for e in state["supporting_evidence"])
        assert n_db in state["rca_hypothesis"] or len(state["supporting_evidence"]) > 0
        print(f"[OK] Dependency-Aware RCA ranked '{ranked[0]['component']}' #1 with score={ranked[0]['score']}")
    finally:
        with SessionLocal() as db:
            db.query(ServiceDependency).filter(ServiceDependency.upstream_service.in_([n_fe, n_api])).delete(synchronize_session=False)
            db.query(InfrastructureNode).filter(InfrastructureNode.name.in_([n_fe, n_api, n_db])).delete(synchronize_session=False)
            db.commit()

    print("[PASS] Phase 8 & 9 ML Anomaly Detection + Dependency-Aware RCA verified!")


if __name__ == "__main__":
    asyncio.run(run_tests())
