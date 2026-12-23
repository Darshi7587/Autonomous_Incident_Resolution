from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.database.session import get_db
from backend.database.models import (
    Incident, Alert, InfrastructureNode, AuditLog, ApprovalRequest, AgentExecution
)
from backend.monitoring.collector import telemetry_collector

router = APIRouter(prefix="/overview", tags=["Command Center Overview"])


@router.get("/")
async def get_overview(db: Session = Depends(get_db)):
    """Fetch 100% real KPI metrics, live telemetry, and recent audit activity for Command Center."""
    total_incidents = db.query(func.count(Incident.id)).scalar() or 0

    active_incidents = db.query(func.count(Incident.id)).filter(
        Incident.status.notin_(["RESOLVED", "ROLLED_BACK"])
    ).scalar() or 0

    critical_incidents = db.query(func.count(Incident.id)).filter(
        Incident.severity == "CRITICAL", Incident.status != "RESOLVED"
    ).scalar() or 0

    resolved_incidents_rows = db.query(Incident).filter(Incident.status == "RESOLVED").all()
    resolved_incidents = len(resolved_incidents_rows)

    # Real MTTR calculation from detection_time -> resolved_time
    mttr_values = []
    for inc in resolved_incidents_rows:
        if inc.detection_time and inc.resolved_time:
            delta_mins = (inc.resolved_time - inc.detection_time).total_seconds() / 60.0
            if delta_mins >= 0:
                mttr_values.append(delta_mins)
    mttr_minutes = round(sum(mttr_values) / len(mttr_values), 2) if mttr_values else 0.0

    # Real MTTD calculation from Alert.timestamp -> Incident.detection_time
    mttd_values = []
    incidents_all = db.query(Incident).all()
    for inc in incidents_all:
        first_alert = db.query(Alert).filter(Alert.incident_id == inc.id).order_by(Alert.timestamp.asc()).first()
        if first_alert and first_alert.timestamp and inc.detection_time:
            delta_mins = abs((inc.detection_time - first_alert.timestamp).total_seconds()) / 60.0
            mttd_values.append(delta_mins)
    mttd_minutes = round(sum(mttd_values) / len(mttd_values), 2) if mttd_values else 0.0

    # Real Autonomous Resolution Rate
    auto_approved_count = db.query(func.count(ApprovalRequest.id)).filter(
        ApprovalRequest.status == "APPROVED",
        ApprovalRequest.approved_by.ilike("%Auto%")
    ).scalar() or 0
    autonomous_resolution_rate = round((auto_approved_count / resolved_incidents) * 100.0, 1) if resolved_incidents > 0 else 0.0

    # Real Infrastructure Availability
    nodes = db.query(InfrastructureNode).all()
    total_nodes = len(nodes)
    online_nodes = sum(1 for n in nodes if n.status == "ONLINE")
    availability_pct = round((online_nodes / total_nodes) * 100.0, 1) if total_nodes > 0 else 0.0

    # Latest Real Telemetry Snapshot
    history = telemetry_collector.get_history(limit=1)
    latest_telemetry = history[0] if history else await telemetry_collector.collect_snapshot()

    total_agent_runs = db.query(func.count(AgentExecution.id)).scalar() or 0
    recent_logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(10).all()

    return {
        "total_incidents": total_incidents,
        "active_incidents": active_incidents,
        "critical_incidents": critical_incidents,
        "resolved_incidents": resolved_incidents,
        "infrastructure_availability": availability_pct,
        "total_nodes": total_nodes,
        "online_nodes": online_nodes,
        "mttd_minutes": mttd_minutes,
        "mttr_minutes": mttr_minutes,
        "autonomous_resolution_rate": autonomous_resolution_rate,
        "total_agent_executions": total_agent_runs,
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
