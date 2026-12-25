from collections import defaultdict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.database.session import get_db
from backend.database.models import (
    Incident, Alert, ExecutionRecord, ApprovalRequest, AgentExecution, InfrastructureNode
)

router = APIRouter(prefix="/analytics", tags=["AIOps Analytics"])


@router.get("/")
def get_analytics(db: Session = Depends(get_db)):
    """Compute 100% real AIOps metrics directly from database incident, execution, and agent records."""
    all_incidents = db.query(Incident).order_by(Incident.detection_time.asc()).all()
    total_incidents = len(all_incidents)
    resolved_rows = [inc for inc in all_incidents if inc.status == "RESOLVED"]
    resolved_count = len(resolved_rows)

    # Real MTTD in seconds
    mttd_secs = []
    for inc in all_incidents:
        first_alert = db.query(Alert).filter(Alert.incident_id == inc.id).order_by(Alert.timestamp.asc()).first()
        if first_alert and first_alert.timestamp and inc.detection_time:
            diff = abs((inc.detection_time - first_alert.timestamp).total_seconds())
            mttd_secs.append(diff)
    avg_mttd_seconds = round(sum(mttd_secs) / len(mttd_secs), 1) if mttd_secs else 0.0

    # Real MTTR in seconds
    mttr_secs = []
    for inc in resolved_rows:
        if inc.detection_time and inc.resolved_time:
            diff = (inc.resolved_time - inc.detection_time).total_seconds()
            if diff >= 0:
                mttr_secs.append(diff)
    avg_mttr_seconds = round(sum(mttr_secs) / len(mttr_secs), 1) if mttr_secs else 0.0

    # Real Severity Distribution
    sev_query = db.query(Incident.severity, func.count(Incident.id)).group_by(Incident.severity).all()
    severity_distribution = {row[0]: row[1] for row in sev_query}

    # Real Remediation Success Rate
    total_execs = db.query(func.count(ExecutionRecord.id)).scalar() or 0
    success_execs = db.query(func.count(ExecutionRecord.id)).filter(ExecutionRecord.status == "SUCCESS").scalar() or 0
    success_rate = round((success_execs / total_execs) * 100.0, 1) if total_execs > 0 else 0.0

    # Real Autonomous Resolution Rate
    auto_approved = db.query(func.count(ApprovalRequest.id)).filter(
        ApprovalRequest.status == "APPROVED",
        ApprovalRequest.approved_by.ilike("%Auto%")
    ).scalar() or 0
    autonomous_rate = round((auto_approved / resolved_count) * 100.0, 1) if resolved_count > 0 else 0.0

    # Real Incident Frequency by Date
    by_date = defaultdict(lambda: {"count": 0, "mttr_list": []})
    for inc in all_incidents:
        if inc.detection_time:
            d_key = inc.detection_time.strftime("%Y-%m-%d")
            by_date[d_key]["count"] += 1
            if inc.resolved_time and inc.status == "RESOLVED":
                mttr_m = (inc.resolved_time - inc.detection_time).total_seconds() / 60.0
                if mttr_m >= 0:
                    by_date[d_key]["mttr_list"].append(mttr_m)

    incident_frequency_history = [
        {
            "date": d_key,
            "incidents": vals["count"],
            "mttr_mins": round(sum(vals["mttr_list"]) / len(vals["mttr_list"]), 2) if vals["mttr_list"] else 0.0
        }
        for d_key, vals in sorted(by_date.items())
    ]

    # Real Recurring Resource Counts
    resource_counts = defaultdict(int)
    for inc in all_incidents:
        for res in (inc.affected_resources or []):
            resource_counts[res] += 1
    recurring_resources = [
        {"resource": k, "incident_count": v}
        for k, v in sorted(resource_counts.items(), key=lambda x: x[1], reverse=True)[:5]
    ]

    # Real Agent Performance Breakdown
    agent_perf_rows = db.query(
        AgentExecution.agent_name,
        func.count(AgentExecution.id),
        func.avg(AgentExecution.duration_ms)
    ).group_by(AgentExecution.agent_name).all()
    agent_performance = [
        {
            "agent_name": row[0],
            "executions": row[1],
            "avg_duration_ms": round(float(row[2] or 0.0), 2)
        }
        for row in agent_perf_rows
    ]

    # Infrastructure availability
    nodes = db.query(InfrastructureNode).all()
    online_nodes = sum(1 for n in nodes if n.status == "ONLINE")
    availability_pct = round((online_nodes / len(nodes)) * 100.0, 1) if nodes else 0.0

    return {
        "mttd_seconds": avg_mttd_seconds,
        "mttr_seconds": avg_mttr_seconds,
        "resolution_success_rate": success_rate,
        "total_incidents_handled": total_incidents,
        "resolved_incidents": resolved_count,
        "total_executions": total_execs,
        "autonomous_resolution_rate": autonomous_rate,
        "infrastructure_availability": availability_pct,
        "severity_distribution": severity_distribution,
        "incident_frequency_history": incident_frequency_history,
        "recurring_resources": recurring_resources,
        "agent_performance": agent_performance
    }


@router.get("/rio-map")
async def get_rio_map_predictions():
    """Return live 5-layer RIO-MAP Multivariate Adaptive Prediction output for the active host."""
    import socket
    from backend.monitoring.collector import telemetry_collector
    from backend.detection.rio_map import rio_map_engine

    history = telemetry_collector.get_history(limit=20)
    if not history:
        snap = await telemetry_collector.collect_snapshot()
        history = [snap]
    else:
        snap = history[-1]

    host_name = socket.gethostname()
    prediction = rio_map_engine.evaluate_snapshot(host_name, snap)
    return {"prediction": prediction, "samples_in_window": len(history)}
