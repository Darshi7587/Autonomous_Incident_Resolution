from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import (
    RemediationPlan, ApprovalRequest, Incident, IncidentEvent, ExecutionRecord
)
from backend.workflows.orchestrator import get_orchestrator
from backend.monitoring.collector import telemetry_collector
from backend.core.audit import AuditLogger
from backend.core.security import get_current_user
from backend.api.websocket_hub import ws_hub

router = APIRouter(prefix="/remediation", tags=["Autonomous Remediation & Approvals"])


@router.get("/plans")
def list_plans(status: str = "ALL", db: Session = Depends(get_db)):
    """Fetch remediation plans along with latest execution records."""
    query = db.query(RemediationPlan).order_by(RemediationPlan.created_at.desc())
    if status != "ALL":
        query = query.filter(RemediationPlan.status == status)

    plans = query.all()
    results = []
    for p in plans:
        latest_exec = db.query(ExecutionRecord).filter(
            ExecutionRecord.plan_id == p.id
        ).order_by(ExecutionRecord.created_at.desc()).first()

        results.append({
            "id": p.id,
            "incident_id": p.incident_id,
            "action": p.action_name,
            "target": p.target_resource,
            "risk_level": p.risk_level,
            "reason": p.reason,
            "expected_result": p.expected_result,
            "preconditions": p.preconditions,
            "rollback_procedure": p.rollback_procedure,
            "verification_criteria": p.verification_criteria,
            "status": p.status,
            "created_at": p.created_at.isoformat() if p.created_at else None,
            "latest_execution": {
                "status": latest_exec.status,
                "exit_code": latest_exec.exit_code,
                "stdout": latest_exec.stdout,
                "stderr": latest_exec.stderr,
                "duration_ms": latest_exec.duration_ms,
                "pre_metrics": latest_exec.pre_metrics_json,
                "post_metrics": latest_exec.post_metrics_json
            } if latest_exec else None
        })
    return results


@router.post("/approve/{plan_id}")
async def approve_plan(
    plan_id: str,
    approved_by: str = Body(default="operator_admin", embed=True),
    comments: str = Body(default="Approved after reviewing RCA evidence.", embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Approve a pending remediation plan, execute real allowlisted action,
    independently verify recovery against baseline, and trigger rollback if failed.
    """
    plan = db.query(RemediationPlan).filter(RemediationPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Remediation plan not found")

    actor = current_user.get("username") or approved_by
    incident = db.query(Incident).filter(Incident.id == plan.incident_id).first()

    # Update pending approval request or create new record
    approval = db.query(ApprovalRequest).filter(
        ApprovalRequest.plan_id == plan.id, ApprovalRequest.status == "PENDING"
    ).first()
    if approval:
        approval.status = "APPROVED"
        approval.approved_by = actor
        approval.comments = comments
    else:
        db.add(ApprovalRequest(
            plan_id=plan.id,
            incident_id=plan.incident_id,
            status="APPROVED",
            approved_by=actor,
            risk_level=plan.risk_level,
            comments=comments
        ))

    plan.status = "APPROVED"
    if incident:
        incident.status = "REMEDIATING"
    db.commit()

    AuditLogger.log_event(
        session=db,
        actor=actor,
        action="APPROVE_REMEDIATION_PLAN",
        target_type="REMEDIATION_PLAN",
        target_id=plan.id,
        details={"incident_id": plan.incident_id, "action": plan.action_name, "target": plan.target_resource}
    )

    # Capture real pre-remediation snapshot
    pre_snap = await telemetry_collector.collect_snapshot()
    pre_metrics = {
        "cpu": pre_snap.get("cpu"),
        "memory": pre_snap.get("memory"),
        "disk": pre_snap.get("disk"),
        "latency_ms": pre_snap.get("latency")
    }

    orchestrator = get_orchestrator()
    exec_res = await orchestrator.agent_execution.execute_action(plan.action_name, plan.target_resource)

    exec_record = ExecutionRecord(
        plan_id=plan.id,
        incident_id=plan.incident_id,
        action=plan.action_name,
        target=plan.target_resource,
        exit_code=exec_res.get("exit_code", 1),
        stdout=exec_res.get("stdout", ""),
        stderr=exec_res.get("stderr", ""),
        duration_ms=exec_res.get("duration_ms", 0.0),
        status="SUCCESS" if exec_res.get("success") else "FAILED",
        pre_metrics_json=pre_metrics
    )

    if not exec_res.get("success"):
        plan.status = "FAILED"
        if incident:
            incident.status = "ESCALATED"
            db.add(IncidentEvent(
                incident_id=incident.id,
                event_type="REMEDIATION_FAILED",
                message=f"Execution failed: {exec_res.get('stderr')}",
                agent_name="Autonomous Execution Agent"
            ))
        db.add(exec_record)
        db.commit()
        await ws_hub.broadcast("incident_updated", {"incident_id": plan.incident_id, "status": "ESCALATED"})
        raise HTTPException(status_code=500, detail=exec_res.get("stderr", "Remediation execution failed"))

    # Independent Verification
    verification = await orchestrator.agent_validation.verify_recovery(plan.target_resource, pre_metrics)
    exec_record.post_metrics_json = verification.get("post_metrics", {})

    if verification.get("recovered"):
        plan.status = "VERIFIED"
        if incident:
            incident.status = "RESOLVED"
            incident.resolved_time = datetime.now(timezone.utc)
            db.add(IncidentEvent(
                incident_id=incident.id,
                event_type="RECOVERY_VERIFIED",
                message=(
                    f"Action '{plan.action_name}' verified. "
                    f"CPU: {pre_metrics.get('cpu')}% -> {verification['post_metrics'].get('cpu')}%, "
                    f"Memory: {pre_metrics.get('memory')}% -> {verification['post_metrics'].get('memory')}%."
                ),
                agent_name="Validation and Recovery Agent"
            ))
            orchestrator.chroma_store.index_historical_incident(
                incident_id=incident.id,
                title=incident.title,
                rca_hypothesis=incident.rca_summary or incident.title,
                resolution_action=plan.action_name
            )
        db.add(exec_record)
        db.commit()
        await ws_hub.broadcast("incident_resolved", {"incident_id": plan.incident_id, "status": "RESOLVED"})
        return {
            "status": "EXECUTED_AND_VERIFIED",
            "plan_id": plan.id,
            "incident_id": plan.incident_id,
            "execution": exec_record.status,
            "verification": verification
        }
    else:
        rb_res = await orchestrator.agent_execution.compensating_rollback(plan.action_name, plan.target_resource)
        exec_record.status = "ROLLED_BACK"
        exec_record.stdout = (exec_record.stdout or "") + f" | Rollback: {rb_res.get('details')}"
        plan.status = "ROLLED_BACK"
        if incident:
            incident.status = "ROLLED_BACK"
            db.add(IncidentEvent(
                incident_id=incident.id,
                event_type="ROLLBACK_TRIGGERED",
                message=(
                    f"Post-remediation verification failed; compensating rollback '{rb_res.get('rollback_action')}' "
                    f"executed: {rb_res.get('details')}"
                ),
                agent_name="Validation and Recovery Agent"
            ))
        db.add(exec_record)
        db.commit()
        await ws_hub.broadcast("incident_updated", {"incident_id": plan.incident_id, "status": "ROLLED_BACK"})
        return {
            "status": "ROLLED_BACK",
            "plan_id": plan.id,
            "incident_id": plan.incident_id,
            "verification": verification,
            "rollback": rb_res
        }


@router.post("/reject/{plan_id}")
async def reject_plan(
    plan_id: str,
    rejected_by: str = Body(default="operator_admin", embed=True),
    reason: str = Body(default="Remediation rejected by operator.", embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Reject a proposed plan and escalate the incident."""
    plan = db.query(RemediationPlan).filter(RemediationPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Remediation plan not found")

    actor = current_user.get("username") or rejected_by
    plan.status = "REJECTED"
    approval = db.query(ApprovalRequest).filter(
        ApprovalRequest.plan_id == plan.id, ApprovalRequest.status == "PENDING"
    ).first()
    if approval:
        approval.status = "REJECTED"
        approval.approved_by = actor
        approval.comments = reason

    incident = db.query(Incident).filter(Incident.id == plan.incident_id).first()
    if incident:
        incident.status = "ESCALATED"
        db.add(IncidentEvent(
            incident_id=incident.id,
            event_type="PLAN_REJECTED",
            message=f"Remediation plan rejected by {actor}: {reason}",
            agent_name=actor
        ))

    AuditLogger.log_event(
        session=db,
        actor=actor,
        action="REJECT_REMEDIATION_PLAN",
        target_type="REMEDIATION_PLAN",
        target_id=plan.id,
        details={"reason": reason}
    )

    db.commit()
    await ws_hub.broadcast("incident_updated", {"incident_id": plan.incident_id, "status": "ESCALATED"})
    return {"status": "REJECTED", "plan_id": plan.id}


@router.post("/rollback/{plan_id}")
async def rollback_plan(
    plan_id: str,
    reason: str = Body(default="Operator triggered manual rollback", embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Trigger manual rollback using real compensating action for an executed remediation plan."""
    plan = db.query(RemediationPlan).filter(RemediationPlan.id == plan_id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Remediation plan not found")

    orchestrator = get_orchestrator()
    rb_res = await orchestrator.agent_execution.compensating_rollback(plan.action_name, plan.target_resource)

    actor = current_user.get("username", "operator_admin")
    plan.status = "ROLLED_BACK"
    db.add(ExecutionRecord(
        plan_id=plan.id,
        incident_id=plan.incident_id,
        action=rb_res.get("rollback_action", f"rollback_{plan.action_name}"),
        target=plan.target_resource,
        exit_code=0 if rb_res.get("success") else 1,
        stdout=rb_res.get("details", ""),
        stderr="",
        duration_ms=rb_res.get("duration_ms", 0.0),
        status="ROLLED_BACK"
    ))
    incident = db.query(Incident).filter(Incident.id == plan.incident_id).first()
    if incident:
        incident.status = "ROLLED_BACK"
        db.add(IncidentEvent(
            incident_id=incident.id,
            event_type="MANUAL_ROLLBACK",
            message=f"Rollback executed by {actor}: {reason} ({rb_res.get('details')})",
            agent_name=actor
        ))

    AuditLogger.log_event(
        session=db,
        actor=actor,
        action="MANUAL_ROLLBACK",
        target_type="REMEDIATION_PLAN",
        target_id=plan.id,
        details={"reason": reason, "procedure": plan.rollback_procedure, "rollback_result": rb_res}
    )
    db.commit()
    await ws_hub.broadcast("incident_updated", {"incident_id": plan.incident_id, "status": "ROLLED_BACK"})
    return {"status": "ROLLED_BACK", "plan_id": plan.id, "rollback": rb_res}
