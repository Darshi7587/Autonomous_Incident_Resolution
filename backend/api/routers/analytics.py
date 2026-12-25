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

    # Real MTTD in seconds (single grouped SQL query avoids N+1 slowdown)
    first_alert_map = {
        row[0]: row[1]
        for row in db.query(Alert.incident_id, func.min(Alert.timestamp)).filter(Alert.incident_id.isnot(None)).group_by(Alert.incident_id).all()
    }
    mttd_secs = []
    for inc in all_incidents:
        first_ts = first_alert_map.get(inc.id)
        if first_ts and inc.detection_time:
            diff = abs((inc.detection_time - first_ts).total_seconds())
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
async def get_rio_map_predictions(db: Session = Depends(get_db)):
    """Return live 5-layer RIO-MAP Multivariate Adaptive Prediction output + detailed anomaly narratives."""
    import socket
    from backend.monitoring.collector import telemetry_collector
    from backend.monitoring.log_buffer import real_log_buffer
    from backend.detection.rio_map import rio_map_engine

    history = telemetry_collector.get_history(limit=25)
    if not history:
        snap = await telemetry_collector.collect_snapshot()
        history = [snap]
    else:
        snap = history[-1]

    host_name = socket.gethostname()
    prediction = rio_map_engine.evaluate_snapshot(host_name, snap)

    # Build structured, evidence-backed anomaly narratives from recent real Alert rows
    recent_alerts = db.query(Alert).order_by(Alert.timestamp.desc()).limit(10).all()
    recent_errs = [l for l in real_log_buffer.get_recent(limit=20) if l.get("level") in ("ERROR", "WARNING", "CRITICAL")][:3]
    anomalies_detailed = []
    for al in recent_alerts:
        anomalies_detailed.append({
            "id": al.id,
            "what_changed": f"{al.metric_name} observed at {al.current_value} (baseline: {al.baseline_value if al.baseline_value is not None else 'learning window'})",
            "where": host_name,
            "started_at": al.timestamp.isoformat() if al.timestamp else None,
            "historical_baseline": al.baseline_value,
            "observed_value": al.current_value,
            "supporting_metrics": {"metric": al.metric_name, "anomaly_score": al.anomaly_score, "source": al.source},
            "related_logs": [e.get("line") for e in recent_errs[:2]],
            "affected_components": [host_name],
            "severity": al.severity,
            "confidence": round(min(0.99, float(al.anomaly_score or 0.65)), 2),
            "recommended_investigation": f"Inspect {al.metric_name} trend in Observability Explorer and correlate with recent deployments or process spikes."
        })

    return {
        "prediction": prediction,
        "samples_in_window": len(history),
        "insufficient_history": len(history) < 10,
        "anomalies_detailed": anomalies_detailed
    }


@router.get("/business-intelligence")
async def get_business_and_reliability_intelligence(db: Session = Depends(get_db)):
    """
    Reliability Intelligence (SLI / SLO / Error Budget / Health Score) & Utilization Efficiency (Part 13).
    Never fabricates cloud costs or fake savings when billing integrations are unconfigured.
    """
    import os
    from backend.database.models import MonitoredEndpoint
    from backend.monitoring.collector import telemetry_collector

    nodes = db.query(InfrastructureNode).all()
    total_nodes = max(1, len(nodes))
    online_nodes = sum(1 for n in nodes if n.status == "ONLINE")
    node_sli_pct = round((online_nodes / total_nodes) * 100.0, 2)

    eps = db.query(MonitoredEndpoint).all()
    ep_healthy = sum(1 for e in eps if e.is_healthy)
    ep_sli_pct = round((ep_healthy / max(1, len(eps))) * 100.0, 2) if eps else 100.0

    slo_target_pct = 99.5
    allowed_error_pct = 100.0 - slo_target_pct
    observed_error_pct = max(0.0, 100.0 - min(node_sli_pct, ep_sli_pct))
    error_budget_remaining_pct = round(max(0.0, ((allowed_error_pct - observed_error_pct) / allowed_error_pct) * 100.0), 1)

    open_crit = db.query(func.count(Incident.id)).filter(
        Incident.severity == "CRITICAL", Incident.status.notin_(["RESOLVED", "ROLLED_BACK"])
    ).scalar() or 0

    history = telemetry_collector.get_history(limit=20)
    avg_cpu = round(sum(float(h.get("cpu", 0.0)) for h in history) / max(1, len(history)), 2) if history else 0.0
    avg_mem = round(sum(float(h.get("memory", 0.0)) for h in history) / max(1, len(history)), 2) if history else 0.0
    avg_disk = round(sum(float(h.get("disk", 0.0)) for h in history) / max(1, len(history)), 2) if history else 0.0

    idle_hosts = []
    for n in nodes:
        if n.node_type in ("host", "remote_node"):
            c_pct = (n.metadata_json or {}).get("cpu_percent")
            if c_pct is not None and float(c_pct) < 15.0:
                idle_hosts.append({"node": n.name, "cpu_percent": c_pct, "status": "UNDERUTILIZED"})

    recommendations = []
    if avg_disk > 85.0:
        recommendations.append(f"Disk utilization averages {avg_disk}% across monitored root volume; prune temporary artifacts or expand volume.")
    if idle_hosts:
        recommendations.append(f"{len(idle_hosts)} host(s) show <15% CPU utilization; candidate for workload consolidation.")
    if not recommendations:
        recommendations.append("Resource utilization within balanced operating bands.")

    health_score = round(max(0.0, min(100.0, (0.5 * node_sli_pct) + (0.3 * ep_sli_pct) + (20.0 if open_crit == 0 else max(0.0, 20.0 - open_crit * 5.0)))), 1)
    cloud_configured = bool(os.environ.get("AWS_ACCESS_KEY_ID") or os.environ.get("AZURE_SUBSCRIPTION_ID") or os.environ.get("GCP_PROJECT_ID"))

    return {
        "reliability": {
            "node_availability_sli_pct": node_sli_pct,
            "endpoint_availability_sli_pct": ep_sli_pct,
            "slo_target_pct": slo_target_pct,
            "error_budget_remaining_pct": error_budget_remaining_pct,
            "executive_health_score": health_score,
            "open_critical_incidents": open_crit
        },
        "utilization_and_cost": {
            "avg_cpu_pct": avg_cpu,
            "avg_memory_pct": avg_mem,
            "avg_disk_pct": avg_disk,
            "underutilized_hosts": idle_hosts,
            "cloud_cost_estimates_available": cloud_configured,
            "cloud_cost_note": (
                "Cloud billing API active" if cloud_configured
                else "Cloud dollar cost estimates disabled until optional AWS/Azure/GCP credentials are configured (zero fabricated savings)."
            ),
            "recommendations": recommendations
        }
    }
