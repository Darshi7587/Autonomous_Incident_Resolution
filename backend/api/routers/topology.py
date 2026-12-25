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
