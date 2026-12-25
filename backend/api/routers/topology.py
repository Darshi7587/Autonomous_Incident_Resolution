from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import Incident, InfrastructureNode, ServiceDependency
from backend.monitoring.collector import telemetry_collector

router = APIRouter(prefix="/topology", tags=["Service Dependency Topology"])


@router.get("/")
def get_topology(db: Session = Depends(get_db)):
    """
    Build real service dependency graph dynamically from InfrastructureNode and ServiceDependency tables.
    Highlights nodes impacted by active incidents.
    """
    active_incidents = db.query(Incident).filter(
        Incident.status.notin_(["RESOLVED", "ROLLED_BACK"])
    ).all()
    affected_nodes = set()
    for inc in active_incidents:
        for res in (inc.affected_resources or []):
            affected_nodes.add(res)

    db_nodes = db.query(InfrastructureNode).all()
    db_deps = db.query(ServiceDependency).all()
    history = telemetry_collector.get_history(limit=1)
    latest_snap = history[0] if history else {}

    # Compute hierarchical layer positions based on dependency depth
    in_degree = {n.name: 0 for n in db_nodes}
    for dep in db_deps:
        if dep.downstream_service in in_degree:
            in_degree[dep.downstream_service] += 1

    # Ensure any service referenced in dependencies is represented
    known_names = {n.name for n in db_nodes}
    for dep in db_deps:
        if dep.upstream_service not in known_names:
            known_names.add(dep.upstream_service)
            in_degree[dep.upstream_service] = 0
        if dep.downstream_service not in known_names:
            known_names.add(dep.downstream_service)
            in_degree[dep.downstream_service] = 1

    tier_counters = {}
    node_map = {n.name: n for n in db_nodes}
    nodes = []

    for name in sorted(known_names):
        node_obj = node_map.get(name)
        tier = min(3, in_degree.get(name, 0))
        col_idx = tier_counters.get(tier, 0)
        tier_counters[tier] = col_idx + 1

        node_status = "CRITICAL" if name in affected_nodes else (node_obj.status if node_obj else "ONLINE")
        node_type = node_obj.node_type if node_obj else "service"
        meta = (node_obj.metadata_json or {}) if node_obj else {}

        nodes.append({
            "id": name,
            "type": "default",
            "data": {
                "label": f"{name} ({node_type})",
                "service": name,
                "node_type": node_type,
                "status": node_status,
                "ip_address": node_obj.ip_address if node_obj else None,
                "cpu_percent": meta.get("cpu_percent", latest_snap.get("cpu") if node_type == "host" else None),
                "latency_ms": latest_snap.get("latency", 0.0) if "backend" in name else None
            },
            "position": {"x": 80 + (col_idx * 250), "y": 60 + (tier * 140)}
        })

    edges = [
        {
            "id": f"e-{dep.id}",
            "source": dep.upstream_service,
            "target": dep.downstream_service,
            "label": dep.dependency_type,
            "animated": dep.upstream_service in affected_nodes or dep.downstream_service in affected_nodes
        }
        for dep in db_deps
    ]

    return {"nodes": nodes, "edges": edges}


@router.post("/dependencies")
def add_dependency(
    upstream_service: str = Body(..., embed=True),
    downstream_service: str = Body(..., embed=True),
    dependency_type: str = Body(default="HTTP_API", embed=True),
    is_critical: bool = Body(default=True, embed=True),
    db: Session = Depends(get_db)
):
    """Register a real directed dependency edge between two services/nodes."""
    if upstream_service == downstream_service:
        raise HTTPException(status_code=400, detail="Upstream and downstream cannot be identical")

    dep = ServiceDependency(
        upstream_service=upstream_service,
        downstream_service=downstream_service,
        dependency_type=dependency_type,
        is_critical=is_critical
    )
    db.add(dep)
    db.commit()
    db.refresh(dep)
    return {"id": dep.id, "upstream_service": dep.upstream_service, "downstream_service": dep.downstream_service}


@router.get("/simulate-failure/{node_name}")
def simulate_digital_twin_failure(node_name: str):
    """Simulate cascading Digital Twin failure propagation when a component degrades."""
    from backend.rca.graph_ranker import graph_ranker
    return graph_ranker.simulate_failure_propagation(node_name)


@router.post("/discover-dynamic")
def discover_dynamic_dependencies(db: Session = Depends(get_db)):
    """Dynamically synchronize dependency edges from active DB targets and remote RIO agents."""
    from backend.database.models import DatabaseTarget
    import socket
    host_name = socket.gethostname()
    added = 0
    for dbt in db.query(DatabaseTarget).all():
        exists = db.query(ServiceDependency).filter(
            ServiceDependency.upstream_service == "nexus-ai-backend",
            ServiceDependency.downstream_service == dbt.name
        ).first()
        if not exists:
            db.add(ServiceDependency(
                upstream_service="nexus-ai-backend",
                downstream_service=dbt.name,
                dependency_type=dbt.db_type.upper(),
                is_critical=True
            ))
            added += 1
    for rn in db.query(InfrastructureNode).filter(InfrastructureNode.is_remote == True).all():
        exists = db.query(ServiceDependency).filter(
            ServiceDependency.upstream_service == rn.name,
            ServiceDependency.downstream_service == host_name
        ).first()
        if not exists:
            db.add(ServiceDependency(
                upstream_service=rn.name,
                downstream_service=host_name,
                dependency_type="RIO_TELEMETRY_STREAM",
                is_critical=False
            ))
            added += 1
    db.commit()
    return {"status": "SYNCED", "new_edges_added": added}


@router.get("/node/{node_name}")
def inspect_topology_node(node_name: str, db: Session = Depends(get_db)):
    """Deep Digital Twin inspector for a selected host, service, database, container, or endpoint."""
    from backend.database.models import DatabaseTarget, MonitoredEndpoint
    from backend.monitoring.process_monitor import process_monitor

    node = db.query(InfrastructureNode).filter(InfrastructureNode.name == node_name).first()
    deps = db.query(ServiceDependency).all()
    upstream_callers = [
        {"service": d.upstream_service, "type": d.dependency_type, "critical": d.is_critical}
        for d in deps if d.downstream_service == node_name
    ]
    downstream_deps = [
        {"service": d.downstream_service, "type": d.dependency_type, "critical": d.is_critical}
        for d in deps if d.upstream_service == node_name
    ]

    all_incidents = db.query(Incident).order_by(Incident.detection_time.desc()).limit(40).all()
    related_incidents = [
        {
            "id": inc.id,
            "title": inc.title,
            "severity": inc.severity,
            "status": inc.status,
            "detection_time": inc.detection_time.isoformat() if inc.detection_time else None
        }
        for inc in all_incidents
        if node_name in (inc.affected_resources or []) or node_name.lower() in (inc.title or "").lower()
    ][:8]

    db_target = db.query(DatabaseTarget).filter(DatabaseTarget.name == node_name).first()
    endpoint = db.query(MonitoredEndpoint).filter(MonitoredEndpoint.name == node_name).first()
    top_apps = process_monitor.get_processes(node_name=node_name, sort_by="memory_mb", limit=8)

    history = telemetry_collector.get_history(limit=1)
    latest_snap = history[0] if history else {}

    return {
        "name": node_name,
        "node_type": node.node_type if node else ("database" if db_target else "service"),
        "status": node.status if node else (db_target.status if db_target else "ONLINE"),
        "ip_address": node.ip_address if node else "127.0.0.1",
        "os_platform": node.os_platform if node else None,
        "host_group": node.host_group if node else "default",
        "labels": (node.labels_json or {}) if node else {},
        "last_seen": node.last_seen.isoformat() if (node and node.last_seen) else None,
        "metadata": (node.metadata_json or {}) if node else {},
        "live_metrics": latest_snap if (node and node.node_type == "host") else None,
        "upstream_callers": upstream_callers,
        "downstream_dependencies": downstream_deps,
        "related_incidents": related_incidents,
        "top_processes": top_apps,
        "database_health": {
            "db_type": db_target.db_type,
            "status": db_target.status,
            "latency_ms": db_target.latency_ms,
            "storage_mb": db_target.storage_mb
        } if db_target else None,
        "endpoint_health": {
            "url": endpoint.url,
            "is_healthy": endpoint.is_healthy,
            "status_code": endpoint.last_status_code,
            "latency_ms": endpoint.last_latency_ms,
            "error": endpoint.error_message
        } if endpoint else None
    }
