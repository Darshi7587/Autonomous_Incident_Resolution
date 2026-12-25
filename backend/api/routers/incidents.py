import uuid
import socket
import asyncio
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import Optional
from backend.database.session import get_db
from backend.database.models import (
    Incident, Alert, IncidentEvent, RCAReport, RemediationPlan,
    ExecutionRecord, AgentExecution, ApprovalRequest
)
from backend.integrations.chaos.simulator import chaos_simulator
from backend.integrations.loki.client import LokiClient
from backend.integrations.opentelemetry.client import OpenTelemetryClient
from backend.monitoring.collector import telemetry_collector
from backend.monitoring.log_buffer import real_log_buffer
from backend.workflows.orchestrator import get_orchestrator
from backend.api.websocket_hub import ws_hub

router = APIRouter(prefix="/incidents", tags=["Incident Management"])
loki_client = LokiClient(timeout=2)
otel_client = OpenTelemetryClient()


@router.get("/")
def list_incidents(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """Retrieve list of incidents with filtering and search."""
    query = db.query(Incident).order_by(Incident.detection_time.desc())

    if status:
        query = query.filter(Incident.status == status)
    if severity:
        query = query.filter(Incident.severity == severity)
    if search:
        query = query.filter(Incident.title.ilike(f"%{search}%") | Incident.description.ilike(f"%{search}%"))

    incidents = query.limit(limit).all()

    return [
        {
            "id": inc.id,
            "title": inc.title,
            "description": inc.description,
            "severity": inc.severity,
            "priority": inc.priority,
            "status": inc.status,
            "source": inc.source,
            "affected_resources": inc.affected_resources,
            "detection_time": inc.detection_time.isoformat() if inc.detection_time else None,
            "resolved_time": inc.resolved_time.isoformat() if inc.resolved_time else None,
            "assigned_agent": inc.assigned_agent,
            "confidence_score": inc.confidence_score
        }
        for inc in incidents
    ]


@router.get("/{incident_id}")
async def get_incident(incident_id: str, db: Session = Depends(get_db)):
    """Fetch complete incident intelligence including real alerts, logs, traces, RCA, approvals, and agent runs."""
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    alerts = db.query(Alert).filter(Alert.incident_id == incident_id).all()
    events = db.query(IncidentEvent).filter(IncidentEvent.incident_id == incident_id).order_by(IncidentEvent.created_at.asc()).all()
    rca = db.query(RCAReport).filter(RCAReport.incident_id == incident_id).order_by(RCAReport.created_at.desc()).first()
    plan = db.query(RemediationPlan).filter(RemediationPlan.incident_id == incident_id).order_by(RemediationPlan.created_at.desc()).first()
    executions = db.query(ExecutionRecord).filter(ExecutionRecord.incident_id == incident_id).order_by(ExecutionRecord.created_at.desc()).all()
    agent_runs = db.query(AgentExecution).filter(AgentExecution.incident_id == incident_id).order_by(AgentExecution.started_at.asc()).all()
    approvals = db.query(ApprovalRequest).filter(ApprovalRequest.incident_id == incident_id).order_by(ApprovalRequest.created_at.desc()).all()

    primary_svc = (incident.affected_resources or ["nexus-ai-backend"])[0]
    try:
        loki_logs = await asyncio.wait_for(
            loki_client.search_errors(container=primary_svc, window_seconds=1800),
            timeout=1.5
        )
    except Exception:
        loki_logs = []
    runtime_logs = real_log_buffer.get_recent(limit=25)
    combined_logs = [
        {"source": "Loki", "timestamp": l.get("timestamp_ns"), "line": l.get("line"), "labels": l.get("labels", {})}
        for l in loki_logs[:15]
    ] + [
        {"source": "RuntimeLog", "timestamp": l.get("timestamp_iso"), "level": l.get("level"), "line": l.get("line")}
        for l in runtime_logs
    ]

    traces = await otel_client.get_traces_for_service(primary_svc, limit=15)

    return {
        "id": incident.id,
        "title": incident.title,
        "description": incident.description,
        "severity": incident.severity,
        "priority": incident.priority,
        "status": incident.status,
        "source": incident.source,
        "affected_resources": incident.affected_resources,
        "detection_time": incident.detection_time.isoformat() if incident.detection_time else None,
        "resolved_time": incident.resolved_time.isoformat() if incident.resolved_time else None,
        "assigned_agent": incident.assigned_agent,
        "confidence_score": incident.confidence_score,
        "alerts": [
            {
                "id": a.id,
                "title": a.title,
                "severity": a.severity,
                "metric_name": a.metric_name,
                "current_value": a.current_value,
                "baseline_value": a.baseline_value,
                "anomaly_score": a.anomaly_score,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None
            }
            for a in alerts
        ],
        "events": [
            {
                "id": e.id,
                "type": e.event_type,
                "message": e.message,
                "agent": e.agent_name,
                "payload": e.payload_json,
                "created_at": e.created_at.isoformat() if e.created_at else None
            }
            for e in events
        ],
        "logs": combined_logs[:30],
        "traces": traces,
        "metrics_history": telemetry_collector.get_history(limit=30),
        "rca": {
            "id": rca.id,
            "hypothesis": rca.root_cause_hypothesis,
            "supporting_evidence": rca.supporting_evidence_json,
            "affected_services": rca.affected_services_json,
            "confidence_score": rca.confidence_score,
            "impact_assessment": rca.impact_assessment,
            "llm_model_used": rca.llm_model_used,
            "structured_rca": rca.structured_rca_json or {},
            "alternative_hypotheses": rca.alternative_hypotheses_json or []
        } if rca else None,
        "remediation_plan": {
            "id": plan.id,
            "action": plan.action_name,
            "target": plan.target_resource,
            "risk_level": plan.risk_level,
            "reason": plan.reason,
            "expected_result": plan.expected_result,
            "preconditions": plan.preconditions,
            "rollback_procedure": plan.rollback_procedure,
            "verification_criteria": plan.verification_criteria,
            "status": plan.status
        } if plan else None,
        "approvals": [
            {
                "id": ap.id,
                "status": ap.status,
                "requested_by": ap.requested_by,
                "approved_by": ap.approved_by,
                "risk_level": ap.risk_level,
                "comments": ap.comments,
                "created_at": ap.created_at.isoformat() if ap.created_at else None
            }
            for ap in approvals
        ],
        "executions": [
            {
                "id": ex.id,
                "action": ex.action,
                "target": ex.target,
                "exit_code": ex.exit_code,
                "stdout": ex.stdout,
                "stderr": ex.stderr,
                "duration_ms": ex.duration_ms,
                "status": ex.status,
                "pre_metrics": ex.pre_metrics_json,
                "post_metrics": ex.post_metrics_json,
                "created_at": ex.created_at.isoformat() if ex.created_at else None
            }
            for ex in executions
        ],
        "agent_executions": [
            {
                "id": ar.id,
                "agent_id": ar.agent_id,
                "agent_name": ar.agent_name,
                "status": ar.status,
                "current_task": ar.current_task,
                "input_summary": ar.input_summary,
                "output_summary": ar.output_summary,
                "tool_calls": ar.tool_calls_json,
                "duration_ms": ar.duration_ms,
                "error_message": ar.error_message,
                "started_at": ar.started_at.isoformat() if ar.started_at else None,
                "completed_at": ar.completed_at.isoformat() if ar.completed_at else None
            }
            for ar in agent_runs
        ],
        "recovery_loop_stages": [
            {"stage": 1, "name": "Real Telemetry", "status": "COMPLETED", "detail": f"{len(telemetry_collector.get_history(limit=30))} live telemetry sample(s) captured"},
            {"stage": 2, "name": "Anomaly Detection", "status": "COMPLETED" if alerts else "PENDING", "detail": f"{len(alerts)} statistical/ML alert(s) bound"},
            {"stage": 3, "name": "Incident Correlation", "status": "COMPLETED" if any(a.agent_id == 'agent-5' for a in agent_runs) else "PENDING", "detail": "Grouped alerts into incident record"},
            {"stage": 4, "name": "Dependency Analysis", "status": "COMPLETED" if any(a.agent_id == 'agent-8' for a in agent_runs) else "PENDING", "detail": f"Blast radius across {len(incident.affected_resources or [])} resource(s)"},
            {"stage": 5, "name": "Multi-Agent Investigation", "status": "COMPLETED" if agent_runs else "PENDING", "detail": f"{len(agent_runs)} specialist agent run(s)"},
            {"stage": 6, "name": "Evidence-Based RCA", "status": "COMPLETED" if rca else "PENDING", "detail": f"Confidence {round((rca.confidence_score or 0)*100)}%" if rca else "Awaiting RCA synthesis"},
            {"stage": 7, "name": "Risk Assessment", "status": "COMPLETED" if plan else "PENDING", "detail": f"{plan.risk_level} risk gate ({approvals[0].status if approvals else 'N/A'})" if plan else "Pending"},
            {"stage": 8, "name": "Remediation", "status": "COMPLETED" if executions else ("AWAITING_APPROVAL" if plan and plan.status == "PENDING" else "PENDING"), "detail": f"Action '{plan.action_name}' on {plan.target_resource}" if plan else "No plan yet"},
            {"stage": 9, "name": "Independent Verification", "status": "COMPLETED" if incident.status == "RESOLVED" else ("FAILED" if incident.status == "ROLLED_BACK" else "PENDING"), "detail": "Verified telemetry recovery" if incident.status == "RESOLVED" else "Pending independent check"},
            {"stage": 10, "name": "Recovery / Rollback", "status": "COMPLETED" if incident.status in ("RESOLVED", "ROLLED_BACK") else "PENDING", "detail": incident.status},
            {"stage": 11, "name": "Historical Learning", "status": "COMPLETED" if any(a.agent_id == 'agent-18' for a in agent_runs) else "PENDING", "detail": "Indexed outcome to ChromaDB it_runbooks" if incident.status == "RESOLVED" else "Awaiting verified outcome"}
        ]
    }


@router.post("/trigger-investigation/{incident_id}")
async def trigger_investigation(incident_id: str, db: Session = Depends(get_db)):
    """Execute the full 13-agent LangGraph investigation pipeline for an incident."""
    incident = db.query(Incident).filter(Incident.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail="Incident not found")

    orchestrator = get_orchestrator()
    final_state = await orchestrator.run_investigation_and_persist(incident_id)
    return {
        "status": final_state.get("status"),
        "incident_id": incident_id,
        "rca_confidence": final_state.get("rca_confidence"),
        "agents_executed": len(final_state.get("agent_logs", []))
    }


@router.post("/simulate")
async def simulate_incident(
    service: Optional[str] = None,
    incident_type: str = "cpu_saturation",
    db: Session = Depends(get_db)
):
    """
    Testing endpoint: injects real host CPU/memory load via ChaosSimulator,
    captures live telemetry snapshot, creates an incident, and runs the real 13-agent pipeline.
    """
    target_service = service or socket.gethostname()
    inc_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    # Start real measurable stress in background for 12s (remediable by Agent 12!)
    if incident_type == "memory_leak":
        asyncio.create_task(chaos_simulator.inject_memory_leak(target_mb=48, duration_seconds=12))
    else:
        asyncio.create_task(chaos_simulator.inject_cpu_stress(duration_seconds=12, intensity=0.85))

    await asyncio.sleep(0.3)
    snap = await telemetry_collector.collect_snapshot()

    metric_name = "memory_utilization_pct" if incident_type == "memory_leak" else "cpu_utilization_pct"
    current_val = snap["memory"] if incident_type == "memory_leak" else snap["cpu"]

    title = f"Chaos Test: {incident_type.replace('_', ' ').title()} on {target_service}"
    desc = (
        f"Controlled chaos scenario '{incident_type}' injected on {target_service}. "
        f"Observed live telemetry: CPU={snap['cpu']}%, Memory={snap['memory']}%, P95={snap['latency']}ms."
    )

    incident = Incident(
        id=inc_id,
        title=title,
        description=desc,
        severity="HIGH",
        priority="P2",
        status="NEW",
        source="Chaos Engineering Test",
        affected_resources=[target_service],
        detection_time=now,
        first_alert_time=now,
        assigned_agent="Incident Correlation Agent"
    )
    db.add(incident)

    alert = Alert(
        id=str(uuid.uuid4()),
        fingerprint=f"chaos-{inc_id[:8]}",
        incident_id=inc_id,
        title=f"Observed {metric_name} = {current_val}% on {target_service}",
        severity="HIGH",
        metric_name=metric_name,
        current_value=float(current_val),
        baseline_value=None,
        anomaly_score=None,
        source=snap["source"],
        status="ACTIVE"
    )
    db.add(alert)
    db.commit()

    await ws_hub.broadcast("new_incident", {"incident_id": inc_id, "title": title, "severity": "HIGH"})

    orchestrator = get_orchestrator()
    seed_anomaly = [{
        "type": "CHAOS_STRESS_TELEMETRY",
        "metric": metric_name,
        "value": float(current_val),
        "severity": "HIGH"
    }]
    final_state = await orchestrator.run_investigation_and_persist(inc_id, seed_anomalies=seed_anomaly)

    return {
        "status": final_state.get("status"),
        "incident_id": inc_id,
        "title": title,
        "rca_confidence": final_state.get("rca_confidence")
    }


@router.get("/chaos/scenarios")
def list_chaos_scenarios():
    """Retrieve list of available chaos injection scenarios."""
    return chaos_simulator.get_supported_scenarios()


@router.post("/chaos/stress-test")
async def trigger_chaos_stress(scenario: str = "cpu_saturation", duration_seconds: int = 10):
    """Trigger real background chaos stress test."""
    if scenario == "cpu_saturation":
        res = await chaos_simulator.inject_cpu_stress(duration_seconds=duration_seconds)
    elif scenario == "memory_leak":
        res = await chaos_simulator.inject_memory_leak(target_mb=48, duration_seconds=duration_seconds)
    else:
        res = {"scenario": scenario, "status": "UNSUPPORTED_SCENARIO"}
    return res
