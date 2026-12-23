import os
import sys
import asyncio
import uuid
from datetime import datetime, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.database.session import init_db, SessionLocal
from backend.database.models import Incident, Alert, RCAReport, RemediationPlan, AgentExecution
from backend.main import initialize_real_infrastructure
from backend.workflows.orchestrator import get_orchestrator
from backend.monitoring.collector import telemetry_collector


async def test_full_13_agent_pipeline():
    print("[E2E] Initializing DB and real host discovery...")
    init_db()
    initialize_real_infrastructure()

    snap = await telemetry_collector.collect_snapshot()
    assert "cpu" in snap and "memory" in snap and "disk" in snap
    print(f"  -> Real host snapshot: CPU={snap['cpu']}%, Mem={snap['memory']}%, Disk={snap['disk']}%")

    host_name = telemetry_collector.get_host_identity()["hostname"]
    inc_id = str(uuid.uuid4())
    with SessionLocal() as db:
        inc = Incident(
            id=inc_id,
            title=f"E2E Test: CPU Contention on {host_name}",
            description="End-to-end verification of 13-agent LangGraph cognitive investigation.",
            severity="HIGH",
            priority="P2",
            status="NEW",
            source="E2E Integration Test",
            affected_resources=[host_name],
            detection_time=datetime.now(timezone.utc),
            first_alert_time=datetime.now(timezone.utc)
        )
        db.add(inc)
        db.add(Alert(
            fingerprint=f"e2e-{inc_id[:8]}",
            incident_id=inc_id,
            title="CPU Utilization Spike",
            severity="HIGH",
            metric_name="cpu_utilization_pct",
            current_value=float(snap["cpu"]),
            source=snap["source"]
        ))
        db.commit()

    orchestrator = get_orchestrator()
    final_state = await orchestrator.run_investigation_and_persist(
        inc_id,
        seed_anomalies=[{
            "type": "STATISTICAL_BASELINE_DEVIATION",
            "metric": "cpu_utilization_pct",
            "value": float(snap["cpu"]),
            "z_score": 3.4,
            "severity": "HIGH"
        }]
    )

    assert len(final_state.get("agent_logs", [])) >= 11, "Expected at least 11 agents to execute"
    assert final_state.get("rca_hypothesis"), "RCA hypothesis missing"
    assert final_state.get("supporting_evidence"), "Supporting evidence missing"
    assert final_state.get("proposed_plan"), "Remediation plan missing"

    with SessionLocal() as db:
        rca = db.query(RCAReport).filter(RCAReport.incident_id == inc_id).first()
        plan = db.query(RemediationPlan).filter(RemediationPlan.incident_id == inc_id).first()
        execs = db.query(AgentExecution).filter(AgentExecution.incident_id == inc_id).all()
        assert rca is not None, "RCA report not persisted"
        assert plan is not None, "Remediation plan not persisted"
        assert len(execs) >= 11, f"Expected >=11 AgentExecution rows, found {len(execs)}"
        print(f"  -> Persisted RCA (model={rca.llm_model_used}, confidence={rca.confidence_score})")
        print(f"  -> Persisted Plan: action={plan.action_name}, risk={plan.risk_level}, status={plan.status}")
        print(f"  -> Persisted {len(execs)} real AgentExecution records.")

        # Clean up test incident so DB stays clean
        inc_row = db.query(Incident).filter(Incident.id == inc_id).first()
        if inc_row:
            db.delete(inc_row)
            db.commit()

    print("[PASS] Full 13-agent LangGraph end-to-end pipeline verified!")


if __name__ == "__main__":
    asyncio.run(test_full_13_agent_pipeline())
