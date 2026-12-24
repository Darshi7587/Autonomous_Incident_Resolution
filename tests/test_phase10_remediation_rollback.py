import os
import sys
import uuid
import asyncio

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from fastapi.testclient import TestClient
from backend.main import app
from backend.workflows.orchestrator import get_orchestrator
from backend.database.session import init_db, SessionLocal
from backend.database.models import InfrastructureNode, Incident, IncidentEvent, ApprovalRequest, RemediationPlan, ExecutionRecord


async def run_unit_checks():
    init_db()
    orch = get_orchestrator()
    exec_agent = orch.agent_execution

    # 1. Strict allowlist enforcement (no arbitrary shell execution)
    bad = await exec_agent.execute_action("rm -rf /", "localhost")
    assert bad["success"] is False and bad["exit_code"] == 126
    print("[OK] Arbitrary command rejected by ALLOWED_ACTIONS (exit_code=126)")

    # 2. Parameterized SSH & Ansible path traversal / missing config guards
    bad_ssh = await exec_agent.execute_action("ssh_safe_restart", "nginx;rm -rf /@host")
    assert bad_ssh["success"] is False and bad_ssh["exit_code"] == 126

    unconf_ssh = await exec_agent.execute_action("ssh_safe_restart", "nginx@10.0.0.5")
    assert unconf_ssh["success"] is False and "unconfigured" in unconf_ssh["stderr"].lower()

    bad_ans = await exec_agent.execute_action("ansible_playbook", "../../etc/passwd")
    assert bad_ans["success"] is False and bad_ans["exit_code"] == 126
    print("[OK] SSH & Ansible injection/path-traversal guards passed")

    # 3. Real reconnect_agent + compensating rollback on InfrastructureNode
    node_name = f"remote-phase10-{uuid.uuid4().hex[:6]}"
    with SessionLocal() as db:
        db.add(InfrastructureNode(name=node_name, node_type="host", ip_address="127.0.0.1", status="OFFLINE", is_remote=True))
        db.commit()

    try:
        rc = await exec_agent.execute_action("reconnect_agent", node_name)
        assert rc["success"] is True and "reconnect signal" in rc["stdout"].lower()

        rb = await exec_agent.compensating_rollback("reconnect_agent", node_name)
        assert rb["success"] is True and rb["rollback_action"] == "compensate_reconnect_agent"
        print("[OK] reconnect_agent + compensating_rollback verified")
    finally:
        with SessionLocal() as db:
            db.query(InfrastructureNode).filter(InfrastructureNode.name == node_name).delete()
            db.commit()


def run_api_rollback_check():
    tag = uuid.uuid4().hex[:6]
    inc_id = f"INC-TEST-{tag}"
    plan_id = f"PLAN-TEST-{tag}"
    with SessionLocal() as db:
        db.add(Incident(
            id=inc_id, title="Phase 10 Rollback Test Incident",
            severity="HIGH", status="AWAITING_APPROVAL",
            source="TestSuite", affected_resources=["localhost"]
        ))
        db.add(RemediationPlan(
            id=plan_id, incident_id=inc_id,
            action_name="clear_disk_cache", target_resource="localhost",
            risk_level="LOW", reason="Test cache clear", status="PENDING_APPROVAL"
        ))
        db.commit()

    try:
        with TestClient(app) as client:
            r_app = client.post(f"/api/remediation/approve/{plan_id}", json={"comments": "Phase 10 test"})
            assert r_app.status_code == 200, r_app.text

            r_rb = client.post(f"/api/remediation/rollback/{plan_id}", json={"reason": "Verify compensating rollback API"})
            assert r_rb.status_code == 200, r_rb.text
            body = r_rb.json()
            assert body["status"] == "ROLLED_BACK"
            assert body["rollback"]["rollback_action"] == "compensate_clear_disk_cache"
            print("[OK] Remediation approve -> rollback API workflow verified")
    finally:
        with SessionLocal() as db:
            db.query(IncidentEvent).filter(IncidentEvent.incident_id == inc_id).delete()
            db.query(ApprovalRequest).filter(ApprovalRequest.plan_id == plan_id).delete()
            db.query(ExecutionRecord).filter(ExecutionRecord.plan_id == plan_id).delete()
            db.query(RemediationPlan).filter(RemediationPlan.id == plan_id).delete()
            db.query(Incident).filter(Incident.id == inc_id).delete()
            db.commit()


if __name__ == "__main__":
    asyncio.run(run_unit_checks())
    run_api_rollback_check()
    print("[PASS] Phase 10 Safe Remediation & Compensating Rollback verified!")
