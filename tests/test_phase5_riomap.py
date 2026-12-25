import os
import sys
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from backend.detection.rio_map import RIOMAPEngine


def test_rio_map_layers():
    engine = RIOMAPEngine(sample_interval_seconds=5.0)
    rng = np.random.default_rng(7)
    healthy = np.column_stack([
        rng.normal(22.0, 2.0, 35),
        rng.normal(50.0, 2.0, 35),
        rng.normal(60.0, 0.5, 35),
        rng.normal(100.0, 10.0, 35),
        rng.normal(15.0, 2.0, 35),
        rng.normal(0.2, 0.1, 35),
        rng.normal(40.0, 4.0, 35),
    ])
    engine.fit_healthy_reference(healthy)

    # Feed steadily rising memory values to trigger Layer 3 exhaustion forecast + Layer 1/2 anomaly
    for step in range(18):
        out = engine.evaluate_snapshot("test-host", {
            "cpu": 24.0 + step * 3.8,
            "memory": 52.0 + step * 1.9,
            "disk": 60.0,
            "net_rate_kbps": 110.0 + step * 25.0,
            "request_rate_rps": 16.0,
            "error_rate_pct": 0.3 + step * 0.5,
            "latency": 45.0 + step * 18.0
        })

    assert out["engine"] == "RIO-MAP"
    assert out["is_anomalous"] is True
    assert out["risk_score"] >= 30.0
    assert len(out["exhaustion_predictions"]) >= 1
    assert out["exhaustion_predictions"][0]["estimated_minutes_to_threshold"] > 0
    assert len(out["supporting_evidence"]) >= 2
    print(f"[OK] RIO-MAP 5-layer engine risk={out['risk_score']} ({out['severity']}), exhaustion={out['exhaustion_predictions'][0]}")


def test_rio_map_api():
    with TestClient(app) as client:
        r = client.get("/api/analytics/rio-map")
        assert r.status_code == 200
        body = r.json()
        assert body["prediction"]["engine"] == "RIO-MAP"
        assert "risk_score" in body["prediction"]
        print(f"[OK] GET /api/analytics/rio-map returned risk={body['prediction']['risk_score']}")


if __name__ == "__main__":
    test_rio_map_layers()
    test_rio_map_api()
    print("[PASS] Phase 5 RIO-MAP Predictive Intelligence Engine verified!")
