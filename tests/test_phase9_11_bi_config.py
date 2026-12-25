import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from scripts.validate_config import validate_environment


def run_tests():
    # 1. Config & Environment validator
    rep = validate_environment()
    assert rep["status"] == "VALID" and not rep["missing_packages"]
    print(f"[OK] validate_config.py status={rep['status']} profile={rep['profile']}")

    # 2. Verify all 14 RIO_*.md documents exist
    expected_docs = [
        "RIO_ARCHITECTURE.md", "RIO_IMPLEMENTATION_STATUS.md", "RIO_AGENT_GUIDE.md",
        "RIO_INTEGRATION_GUIDE.md", "RIO_API_REFERENCE.md", "RIO_DATABASE_SCHEMA.md",
        "RIO_AI_AGENT_DESIGN.md", "RIO_PREDICTIVE_MODEL_DESIGN.md", "RIO_RESEARCH_METHODOLOGY.md",
        "RIO_TESTING_GUIDE.md", "RIO_DEPLOYMENT_GUIDE.md", "RIO_SECURITY_MODEL.md",
        "RIO_TROUBLESHOOTING.md", "RIO_CHANGELOG.md"
    ]
    docs_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "docs"))
    for doc in expected_docs:
        p = os.path.join(docs_dir, doc)
        assert os.path.exists(p) and os.path.getsize(p) > 80, f"Missing/empty {doc}"
    print(f"[OK] All {len(expected_docs)} RIO_*.md documentation files verified")

    # 3. Business Intelligence & Dynamic Topology endpoints
    with TestClient(app) as client:
        r_bi = client.get("/api/analytics/business-intelligence")
        assert r_bi.status_code == 200
        bi = r_bi.json()
        assert "reliability" in bi and "error_budget_remaining_pct" in bi["reliability"]
        assert bi["utilization_and_cost"]["cloud_cost_estimates_available"] is False
        print(f"[OK] Business Intelligence health={bi['reliability']['executive_health_score']}, error_budget={bi['reliability']['error_budget_remaining_pct']}%")

        r_dyn = client.post("/api/topology/discover-dynamic")
        assert r_dyn.status_code == 200 and r_dyn.json()["status"] == "SYNCED"
        print("[OK] Dynamic topology discovery endpoint verified")

    print("[PASS] Phases 9-12 Digital Twin, Business BI, Portability & RIO Docs verified!")


if __name__ == "__main__":
    run_tests()
