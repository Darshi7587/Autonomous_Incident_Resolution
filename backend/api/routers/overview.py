from datetime import datetime, timezone
import socket
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.database.session import get_db
from backend.database.models import (
    Incident, Alert, InfrastructureNode, AuditLog, ApprovalRequest,
    AgentExecution, DatabaseTarget, MonitoredEndpoint, IncidentEvent, ExecutionRecord
)
from backend.monitoring.collector import telemetry_collector
from backend.monitoring.process_monitor import process_monitor
from backend.detection.rio_map import rio_map_engine

router = APIRouter(prefix="/overview", tags=["Command Center Overview"])


@router.get("/")
async def get_overview(db: Session = Depends(get_db)):
    """Fetch 100% real SRE operational condition intelligence, KPIs, live telemetry, and timeline."""
    incidents_all = db.query(Incident).order_by(Incident.detection_time.desc()).all()
    total_incidents = len(incidents_all)
    open_incidents = [i for i in incidents_all if i.status not in ("RESOLVED", "ROLLED_BACK")]
    active_incidents = len(open_incidents)
    critical_incidents = sum(1 for i in open_incidents if i.severity == "CRITICAL")
    investigating_incidents = sum(1 for i in open_incidents if i.status in ("NEW", "INVESTIGATING", "RCA_COMPLETED"))
    remediating_count = sum(1 for i in open_incidents if i.status in ("REMEDIATING", "VERIFYING"))
    resolved_incidents_rows = [i for i in incidents_all if i.status == "RESOLVED"]
    resolved_incidents = len(resolved_incidents_rows)

    demo_incidents = sum(1 for i in incidents_all if "chaos" in (i.source or "").lower() or "chaos" in (i.title or "").lower())
    live_incidents = total_incidents - demo_incidents

    mttr_values = [
        (inc.resolved_time - inc.detection_time).total_seconds() / 60.0
        for inc in resolved_incidents_rows
        if inc.detection_time and inc.resolved_time and (inc.resolved_time - inc.detection_time).total_seconds() >= 0
    ]
    mttr_minutes = round(sum(mttr_values) / len(mttr_values), 2) if mttr_values else 0.0

    first_alert_map = {
        row[0]: row[1]
        for row in db.query(Alert.incident_id, func.min(Alert.timestamp)).filter(Alert.incident_id.isnot(None)).group_by(Alert.incident_id).all()
    }
    mttd_values = [
        abs((inc.detection_time - first_alert_map[inc.id]).total_seconds()) / 60.0
        for inc in incidents_all
        if inc.id in first_alert_map and inc.detection_time and first_alert_map[inc.id]
    ]
    mttd_minutes = round(sum(mttd_values) / len(mttd_values), 2) if mttd_values else 0.0

    auto_approved_count = db.query(func.count(ApprovalRequest.id)).filter(
        ApprovalRequest.status == "APPROVED",
        ApprovalRequest.approved_by.ilike("%Auto%")
    ).scalar() or 0
    pending_approvals = db.query(func.count(ApprovalRequest.id)).filter(ApprovalRequest.status == "PENDING").scalar() or 0
    autonomous_resolution_rate = round((auto_approved_count / resolved_incidents) * 100.0, 1) if resolved_incidents > 0 else 0.0

    nodes = db.query(InfrastructureNode).all()
    total_nodes = len(nodes)
    online_nodes = sum(1 for n in nodes if n.status == "ONLINE")
    offline_or_unconnected = [n for n in nodes if n.status in ("OFFLINE", "AGENT NOT CONNECTED", "DEGRADED")]
    availability_pct = round((online_nodes / total_nodes) * 100.0, 1) if total_nodes > 0 else 0.0

    db_targets = db.query(DatabaseTarget).all()
    endpoints = db.query(MonitoredEndpoint).all()
    down_dbs = [d for d in db_targets if d.status in ("DOWN", "UNREACHABLE", "ERROR")]
    failed_endpoints = [e for e in endpoints if not e.is_healthy]

    history = telemetry_collector.get_history(limit=1)
    latest_telemetry = history[0] if history else await telemetry_collector.collect_snapshot()

    host_name = socket.gethostname()
    active_processes_count = len(process_monitor.latest_processes.get(host_name, [])) or latest_telemetry.get("host_details", {}).get("process_count", 0)
    services_monitored_count = len(db_targets) + len(endpoints) + sum(1 for n in nodes if n.node_type in ("service", "container"))

    rio_pred = rio_map_engine.evaluate_snapshot(host_name, latest_telemetry)
    at_risk_items = []
    if rio_pred.get("risk_score", 0) >= 35 or rio_pred.get("exhaustion_predictions"):
        at_risk_items.append({
            "component": host_name,
            "risk_score": rio_pred.get("risk_score", 0),
            "severity": rio_pred.get("severity", "MEDIUM"),
            "reason": "; ".join(rio_pred.get("supporting_evidence", [])[:2]) or rio_pred.get("recommended_investigation", "Elevated multivariate risk trajectory")
        })

    # Structured answers to the 6 operational SRE questions
    broken_items = [
        {"kind": "INCIDENT", "id": i.id, "title": i.title, "severity": i.severity, "target": ", ".join(i.affected_resources or [])}
        for i in open_incidents if i.severity in ("CRITICAL", "HIGH")
    ][:5] + [
        {"kind": "DATABASE", "id": d.id, "title": f"{d.name} ({d.db_type}) {d.status}", "severity": "CRITICAL", "target": d.name}
        for d in down_dbs
    ] + [
        {"kind": "ENDPOINT", "id": e.id, "title": f"{e.name} HTTP Probe Failing", "severity": "HIGH", "target": e.url, "detail": e.error_message}
        for e in failed_endpoints
    ]

    degraded_items = [
        {"kind": "NODE", "id": n.id, "title": f"{n.name} ({n.status})", "target": n.name, "detail": n.os_platform}
        for n in offline_or_unconnected
    ] + [
        {"kind": "INCIDENT", "id": i.id, "title": i.title, "severity": i.severity, "target": ", ".join(i.affected_resources or [])}
        for i in open_incidents if i.severity not in ("CRITICAL", "HIGH")
    ][:4]

    recent_events = db.query(IncidentEvent).order_by(IncidentEvent.created_at.desc()).limit(10).all()
    recent_execs = db.query(ExecutionRecord).order_by(ExecutionRecord.created_at.desc()).limit(6).all()
    recent_logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(10).all()
    total_agent_runs = db.query(func.count(AgentExecution.id)).scalar() or 0
    verified_recoveries = db.query(func.count(ExecutionRecord.id)).filter(ExecutionRecord.status == "SUCCESS").scalar() or 0
    active_alerts_count = db.query(func.count(Alert.id)).filter(Alert.status == "ACTIVE").scalar() or 0

    operations_timeline = []
    for ev in recent_events:
        operations_timeline.append({
            "timestamp": ev.created_at.isoformat() if ev.created_at else None,
            "category": "INVESTIGATION",
            "title": ev.event_type,
            "detail": ev.message,
            "actor": ev.agent_name or "RIO Agent",
            "incident_id": ev.incident_id
        })
    for ex in recent_execs:
        operations_timeline.append({
            "timestamp": ex.created_at.isoformat() if ex.created_at else None,
            "category": "RECOVERY" if ex.status == "SUCCESS" else "ROLLBACK",
            "title": f"{ex.action} on {ex.target} ({ex.status})",
            "detail": (ex.stdout or ex.stderr or "")[:140],
            "actor": "Autonomous Execution Agent",
            "incident_id": ex.incident_id
        })
    operations_timeline.sort(key=lambda x: x["timestamp"] or "", reverse=True)

    return {
        "total_incidents": total_incidents,
        "active_incidents": active_incidents,
        "critical_incidents": critical_incidents,
        "investigating_incidents": investigating_incidents,
        "remediating_count": remediating_count,
        "resolved_incidents": resolved_incidents,
        "verified_recoveries": verified_recoveries,
        "active_alerts": active_alerts_count,
        "pending_approvals": pending_approvals,
        "infrastructure_availability": availability_pct,
        "total_nodes": total_nodes,
        "online_nodes": online_nodes,
        "active_applications": active_processes_count,
        "services_monitored": services_monitored_count,
        "mttd_minutes": mttd_minutes,
        "mttr_minutes": mttr_minutes,
        "autonomous_resolution_rate": autonomous_resolution_rate,
        "total_agent_executions": total_agent_runs,
        "live_vs_demo": {
            "live_incidents": live_incidents,
            "demo_incidents": demo_incidents
        },
        "condition_summary": {
            "broken": broken_items[:8],
            "degraded": degraded_items[:8],
            "at_risk": at_risk_items,
            "requires_attention": {
                "pending_approvals": pending_approvals,
                "offline_nodes": len(offline_or_unconnected),
                "escalated_incidents": sum(1 for i in open_incidents if i.status == "ESCALATED")
            }
        },
        "operations_timeline": operations_timeline[:14],
        "live_telemetry": {
            "cpu": latest_telemetry.get("cpu", 0.0),
            "memory": latest_telemetry.get("memory", 0.0),
            "disk": latest_telemetry.get("disk", 0.0),
            "net_rate_kbps": latest_telemetry.get("net_rate_kbps", 0.0),
            "request_rate_rps": latest_telemetry.get("request_rate_rps", 0.0),
            "error_rate_pct": latest_telemetry.get("error_rate_pct", 0.0),
            "latency_ms": latest_telemetry.get("latency", 0.0),
            "latency_median_ms": latest_telemetry.get("latency_median_ms", 0.0),
            "source": latest_telemetry.get("source", "HostOS+OTel")
        },
        "recent_activities": [
            {
                "id": log.id,
                "actor": log.actor,
                "action": log.action,
                "target": f"{log.target_type}:{log.target_id or ''}",
                "timestamp": log.timestamp.isoformat() if log.timestamp else None
            }
            for log in recent_logs
        ]
    }
