import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app


def test_all_api_endpoints():
    with TestClient(app) as client:
        endpoints = [
            "/health",
            "/metrics",
            "/api/overview/",
            "/api/infrastructure/nodes",
            "/api/infrastructure/host/live",
            "/api/infrastructure/metrics/history",
            "/api/infrastructure/endpoints",
            "/api/incidents/",
            "/api/agents/",
            "/api/topology/",
            "/api/remediation/plans?status=ALL",
            "/api/knowledge/runbooks",
            "/api/analytics/",
            "/api/audit/",
            "/api/integrations/status",
        ]
        for ep in endpoints:
            resp = client.get(ep)
            assert resp.status_code == 200, f"Endpoint {ep} returned {resp.status_code}: {resp.text}"
            print(f"  [200 OK] {ep}")

        # Verify Auth Login with seeded admin
        login_resp = client.post("/api/auth/login", json={"username": "admin", "password": "nexus_admin_2026"})
        assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
        token = login_resp.json().get("access_token")
        assert token
        print("  [200 OK] /api/auth/login (JWT issued)")

        # Verify real overview has real host node count & no fake defaults
        ov = client.get("/api/overview/").json()
        assert ov["total_nodes"] >= 4
        assert "live_telemetry" in ov
        print(f"  [PASS] Overview live telemetry: CPU={ov['live_telemetry']['cpu']}%, Mem={ov['live_telemetry']['memory']}%")

    print("[PASS] All FastAPI REST API integration checks passed!")


if __name__ == "__main__":
    test_all_api_endpoints()
