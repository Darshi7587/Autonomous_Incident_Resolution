import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from backend.database.session import SessionLocal
from backend.database.models import ChaosExperiment


def run_tests():
    with TestClient(app) as client:
        # 1. Scenarios catalog
        r_scen = client.get("/api/chaos/scenarios")
        assert r_scen.status_code == 200
        scenarios = r_scen.json()["scenarios"]
        assert len(scenarios) >= 6
        assert r_scen.json()["source_type"] == "CONTROLLED_TEST_ENVIRONMENT"
        print(f"[OK] /api/chaos/scenarios returned {len(scenarios)} isolated scenarios")

        # 2. Run isolated dependency_cascade, database_unavailability, cpu_overload & agent_disconnection experiments
        created_ids = []
        try:
            for sc in ["dependency_cascade", "database_unavailability", "cpu_overload", "agent_disconnection"]:
                r_run = client.post("/api/chaos/experiments/run", json={"scenario": sc, "target": "isolated-test"})
                assert r_run.status_code == 200, f"{sc} failed: {r_run.text}"
                body = r_run.json()
                created_ids.append(body["id"])
                if sc == "database_unavailability":
                    assert body["status"] == "DETECTED_AND_ESCALATED"
                    assert body["recovery_verified"] is False
                    assert body["details"]["fault_detected"] is True
                else:
                    assert body["status"] == "COMPLETED"
                    assert body["recovery_verified"] is True, f"{sc} did not verify: {body}"
                print(f"[OK] Chaos scenario '{sc}': status={body['status']}, MTTD={body['mttd_seconds']}s, MTTR={body['mttr_seconds']}s, verified={body['recovery_verified']}")

            # 3. Verify persisted experiments endpoint
            r_list = client.get("/api/chaos/experiments")
            assert r_list.status_code == 200
            exp_ids = {e["id"] for e in r_list.json()["experiments"]}
            for cid in created_ids:
                assert cid in exp_ids

            # 4. Run 4-way comparative research benchmark & verify RESEARCH_RESULTS.md
            r_bench = client.post("/api/chaos/benchmark/run")
            assert r_bench.status_code == 200
            bench = r_bench.json()
            assert bench["source_type"] == "CONTROLLED_LABELED_BENCHMARK"
            assert len(bench["configurations"]) == 4
            static_cfg, ml_cfg, dep_cfg, full_cfg = bench["configurations"]
            assert ml_cfg["recall"] >= static_cfg["recall"], "Expected ML+CUSUM recall >= Static threshold recall"
            assert dep_cfg["rca_top1_accuracy_pct"] > static_cfg["rca_top1_accuracy_pct"], "Expected dependency-aware RCA > naive"
            res_md = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "docs", "RESEARCH_RESULTS.md"))
            assert os.path.exists(res_md)
            print(
                f"[OK] Comparative Benchmark: Static Recall={static_cfg['recall']}, ML Recall={ml_cfg['recall']}, "
                f"Naive RCA={static_cfg['rca_top1_accuracy_pct']}%, Dep-Aware RCA={dep_cfg['rca_top1_accuracy_pct']}%"
            )
        finally:
            if created_ids:
                with SessionLocal() as db:
                    db.query(ChaosExperiment).filter(ChaosExperiment.id.in_(created_ids)).delete(synchronize_session=False)
                    db.commit()

    print("[PASS] Phase 11 Chaos Engineering Lab & Comparative Research Benchmark verified!")


if __name__ == "__main__":
    run_tests()
