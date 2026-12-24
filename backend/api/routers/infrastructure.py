from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Body
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import InfrastructureNode, MonitoredEndpoint
from backend.integrations.docker.client import DockerClient
from backend.integrations.prometheus.client import PrometheusClient
from backend.integrations.kubernetes.client import KubernetesClient
from backend.integrations.blackbox.prober import BlackboxProber
from backend.monitoring.collector import telemetry_collector
from backend.core.audit import AuditLogger
from backend.core.security import get_current_user

router = APIRouter(prefix="/infrastructure", tags=["Live Infrastructure"])
docker_client = DockerClient()
prom_client = PrometheusClient()
k8s_client = KubernetesClient()
blackbox_prober = BlackboxProber()


@router.get("/nodes")
def get_nodes(db: Session = Depends(get_db)):
    """Retrieve all discovered and registered infrastructure nodes."""
    nodes = db.query(InfrastructureNode).all()
    return [
        {
            "id": n.id,
            "name": n.name,
            "type": n.node_type,
            "status": n.status,
            "ip_address": n.ip_address,
            "metadata": n.metadata_json,
            "last_seen": n.last_seen.isoformat() if n.last_seen else None
        }
        for n in nodes
    ]


@router.get("/host/live")
async def get_host_live():
    """Return real-time host identity, CPU, Memory, Disk, Network I/O, and top OS processes."""
    import asyncio
    identity = telemetry_collector.get_host_identity()
    metrics = await asyncio.to_thread(telemetry_collector.collect_host_metrics)
    return {"identity": identity, "metrics": metrics}


@router.get("/metrics/history")
async def get_metrics_history(limit: int = 60):
    """Return genuine collected time-series telemetry samples for live dashboard charts."""
    history = telemetry_collector.get_history(limit=limit)
    if not history:
        snap = await telemetry_collector.collect_snapshot()
        history = [snap]
    return history


@router.get("/containers")
async def get_containers():
    """Discover real running and stopped Docker containers with live status."""
    return await docker_client.list_containers(all_containers=True)


@router.get("/containers/{container_id}/stats")
async def get_container_stats(container_id: str):
    """Retrieve instantaneous CPU and memory metrics for a Docker container."""
    return await docker_client.get_container_stats(container_id)


@router.post("/containers/{container_id}/restart")
async def restart_container_endpoint(
    container_id: str,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Trigger a real Docker container restart via Docker Engine API / CLI."""
    res = await docker_client.restart_container(container_id)
    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "operator"),
        action="MANUAL_CONTAINER_RESTART",
        target_type="CONTAINER",
        target_id=container_id,
        details=res
    )
    if not res.get("success"):
        raise HTTPException(status_code=503, detail=res.get("error", "Docker restart failed"))
    return res


@router.get("/metrics/live")
async def get_live_metrics():
    """Fetch live Prometheus PromQL metrics and host snapshot."""
    prom_metrics = await prom_client.get_system_metrics()
    snap = await telemetry_collector.collect_snapshot()
    return {"snapshot": snap, "prometheus": prom_metrics}


@router.get("/endpoints")
def list_monitored_endpoints(db: Session = Depends(get_db)):
    """List real Blackbox HTTP/HTTPS monitored endpoints and their latest probe telemetry."""
    eps = db.query(MonitoredEndpoint).all()
    return [
        {
            "id": e.id,
            "name": e.name,
            "url": e.url,
            "target_type": e.target_type,
            "last_status_code": e.last_status_code,
            "last_latency_ms": e.last_latency_ms,
            "ssl_days_remaining": e.ssl_days_remaining,
            "dns_resolved": e.dns_resolved,
            "is_healthy": e.is_healthy,
            "error_message": e.error_message,
            "last_checked": e.last_checked.isoformat() if e.last_checked else None
        }
        for e in eps
    ]


@router.post("/endpoints")
async def add_monitored_endpoint(
    name: str = Body(..., embed=True),
    url: str = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Register and immediately probe a new real HTTP/HTTPS endpoint."""
    existing = db.query(MonitoredEndpoint).filter(MonitoredEndpoint.name == name).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"Endpoint '{name}' already exists.")

    probe = await blackbox_prober.probe_http(url, timeout=4.0)
    ep = MonitoredEndpoint(
        name=name,
        url=url,
        target_type="HTTP",
        last_status_code=probe.get("status_code"),
        last_latency_ms=probe.get("latency_ms"),
        ssl_days_remaining=probe.get("ssl_days_remaining"),
        dns_resolved=probe.get("dns_resolved", True),
        is_healthy=probe.get("is_healthy", False),
        error_message=probe.get("error_message"),
        last_checked=datetime.now(timezone.utc)
    )
    db.add(ep)
    db.commit()
    db.refresh(ep)

    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "operator"),
        action="ADD_MONITORED_ENDPOINT",
        target_type="ENDPOINT",
        target_id=ep.id,
        details={"name": name, "url": url, "healthy": ep.is_healthy}
    )
    return {"id": ep.id, "name": ep.name, "url": ep.url, "probe": probe}


@router.delete("/endpoints/{endpoint_id}")
def delete_monitored_endpoint(endpoint_id: str, db: Session = Depends(get_db)):
    ep = db.query(MonitoredEndpoint).filter(MonitoredEndpoint.id == endpoint_id).first()
    if not ep:
        raise HTTPException(status_code=404, detail="Endpoint not found")
    db.delete(ep)
    db.commit()
    return {"status": "DELETED", "id": endpoint_id}


@router.get("/kubernetes/pods")
def get_k8s_pods(namespace: str = "default"):
    """Retrieve real Kubernetes pods if cluster is connected."""
    return k8s_client.list_pods(namespace)


@router.get("/kubernetes/nodes")
def get_k8s_nodes():
    """Retrieve real Kubernetes node pressure diagnostics if cluster is connected."""
    return k8s_client.check_node_pressure()


@router.get("/kubernetes/deployments")
def get_k8s_deployments(namespace: str = "default"):
    """Retrieve real Kubernetes deployments if cluster is connected."""
    return k8s_client.list_deployments(namespace)


@router.get("/kubernetes/services")
def get_k8s_services(namespace: str = "default"):
    """Retrieve real Kubernetes services if cluster is connected."""
    return k8s_client.list_services(namespace)
