import asyncio
from collections import deque
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, Header, HTTPException, Body, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.session import get_db
from backend.database.models import InfrastructureNode, NodeMetricsSnapshot, Incident
from backend.core.config import settings
from backend.core.security import get_current_user, generate_node_token, hash_node_token
from backend.core.audit import AuditLogger
from backend.monitoring.process_monitor import process_monitor
from backend.correlation.correlator import IncidentCorrelator
from backend.workflows.orchestrator import get_orchestrator
from backend.api.websocket_hub import ws_hub

router = APIRouter(prefix="/nodes", tags=["Multi-Node Distributed Infrastructure"])
node_correlator = IncidentCorrelator(correlation_window_seconds=300)
_SEEN_EVENT_IDS: deque = deque(maxlen=1500)


class NodeRegisterRequest(BaseModel):
    hostname: str = Field(..., min_length=1, max_length=128)
    machine_id: Optional[str] = Field(default=None, max_length=128)
    os_platform: str = Field(default="Linux", max_length=128)
    ip_address: Optional[str] = Field(default=None, max_length=64)
    node_type: str = Field(default="remote_node", max_length=64)
    agent_version: str = Field(default="2.1.0", max_length=32)
    host_group: str = Field(default="default", max_length=64)
    labels: Dict[str, str] = {}


class BulkNodeRegisterRequest(BaseModel):
    nodes: List[NodeRegisterRequest] = Field(..., min_length=1, max_length=50)


class NodeTelemetryPayload(BaseModel):
    event_id: Optional[str] = None
    collected_at: Optional[str] = None
    machine_id: Optional[str] = None
    cpu_pct: float
    memory_pct: float
    disk_pct: float
    disk_read_kbps: float = 0.0
    disk_write_kbps: float = 0.0
    net_kbps: float = 0.0
    process_count: int = 0
    cpu_cores: Optional[int] = None
    physical_cores: Optional[int] = None
    memory_total_gb: Optional[float] = None
    disk_total_gb: Optional[float] = None
    network_interfaces: List[Dict[str, Any]] = []
    docker_containers: List[Dict[str, Any]] = []
    installed_apps: List[str] = []
    processes: List[Dict[str, Any]] = []
    services: List[Dict[str, Any]] = []
    agent_health: Optional[Dict[str, Any]] = None


def _authenticate_node(x_node_token: Optional[str], db: Session) -> InfrastructureNode:
    if not x_node_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Node-Token header")
    token_hash = hash_node_token(x_node_token)
    node = db.query(InfrastructureNode).filter(InfrastructureNode.node_token_hash == token_hash).first()
    if not node:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid node authentication token")
    return node


@router.post("/register")
def register_node(
    payload: NodeRegisterRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """
    Register a remote Windows or Linux machine and issue a unique per-node API token.
    The raw token is returned once and stored hashed in the database.
    """
    raw_token = generate_node_token()
    token_hash = hash_node_token(raw_token)
    now = datetime.now(timezone.utc)

    node = db.query(InfrastructureNode).filter(InfrastructureNode.name == payload.hostname).first()
    if node:
        node.os_platform = payload.os_platform
        node.ip_address = payload.ip_address or node.ip_address
        node.agent_version = payload.agent_version
        node.host_group = payload.host_group or node.host_group or "default"
        node.labels_json = {**(node.labels_json or {}), **(payload.labels or {})}
        node.is_remote = True
        node.node_token_hash = token_hash
        node.last_heartbeat = None
        node.last_seen = None
        node.status = "AGENT NOT CONNECTED"
        if payload.machine_id:
            node.metadata_json = {**(node.metadata_json or {}), "machine_id": payload.machine_id}
    else:
        node = InfrastructureNode(
            name=payload.hostname,
            node_type=payload.node_type,
            status="AGENT NOT CONNECTED",
            ip_address=payload.ip_address,
            os_platform=payload.os_platform,
            agent_version=payload.agent_version,
            host_group=payload.host_group or "default",
            labels_json=payload.labels or {},
            is_remote=True,
            node_token_hash=token_hash,
            last_heartbeat=None,
            last_seen=None,
            metadata_json={
                "registered_by": current_user.get("username", "admin"),
                "machine_id": payload.machine_id
            }
        )
        db.add(node)

    db.commit()
    db.refresh(node)

    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "admin"),
        action="REGISTER_REMOTE_NODE",
        target_type="NODE",
        target_id=node.id,
        details={"hostname": node.name, "os": payload.os_platform, "ip": payload.ip_address}
    )

    return {
        "node_id": node.id,
        "hostname": node.name,
        "host_group": node.host_group,
        "labels": node.labels_json or {},
        "node_token": raw_token,
        "heartbeat_interval_seconds": max(5, settings.NODE_HEARTBEAT_TIMEOUT_SECONDS // 3)
    }


@router.post("/bulk-register")
def bulk_register_nodes(
    payload: BulkNodeRegisterRequest,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Bulk register multiple authorized hosts in one request and return per-host onboarding tokens."""
    registered = []
    for item in payload.nodes:
        registered.append(register_node(item, db=db, current_user=current_user))
    return {"count": len(registered), "nodes": registered}


@router.put("/{node_id}/labels")
def update_node_labels(
    node_id: str,
    host_group: str = Body(default="default", embed=True),
    labels: Dict[str, str] = Body(default={}, embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Assign host_group and key-value labels to any monitored host."""
    node = db.query(InfrastructureNode).filter(InfrastructureNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    node.host_group = host_group.strip() or "default"
    node.labels_json = labels
    db.commit()
    return {"id": node.id, "name": node.name, "host_group": node.host_group, "labels": node.labels_json}


@router.post("/heartbeat")
async def node_heartbeat(
    x_node_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db)
):
    """Receive signed heartbeat from an authenticated RIO Node Agent."""
    node = _authenticate_node(x_node_token, db)
    now = datetime.now(timezone.utc)
    was_offline = node.status == "OFFLINE"
    node.last_heartbeat = now
    node.last_seen = now
    node.status = "ONLINE"
    db.commit()

    if was_offline:
        await ws_hub.broadcast("node_status", {"node": node.name, "status": "ONLINE"})
    remote_cfg = (node.metadata_json or {}).get("remote_config", {})
    return {"status": "ACK", "node": node.name, "timestamp": now.isoformat(), "config": remote_cfg}


@router.post("/telemetry")
async def ingest_node_telemetry(
    payload: NodeTelemetryPayload,
    x_node_token: Optional[str] = Header(default=None),
    db: Session = Depends(get_db)
):
    """
    Ingest live OS, disk I/O, process, service, Docker & health telemetry from a RIO Node Agent.
    Prevents duplicate offline-replay events via event_id deduplication and returns remote config.
    """
    node = _authenticate_node(x_node_token, db)
    if payload.event_id:
        dedup_token = f"{node.id}:{payload.event_id}"
        if dedup_token in _SEEN_EVENT_IDS:
            return {"status": "DUPLICATE_IGNORED", "node": node.name, "event_id": payload.event_id}
        _SEEN_EVENT_IDS.append(dedup_token)

    now = datetime.now(timezone.utc)
    node.last_heartbeat = now
    node.last_seen = now
    node.status = "ONLINE"
    if payload.agent_health and payload.agent_health.get("version"):
        node.agent_version = str(payload.agent_health["version"])
    node.metadata_json = {
        **(node.metadata_json or {}),
        "machine_id": payload.machine_id or (node.metadata_json or {}).get("machine_id"),
        "cpu_percent": payload.cpu_pct,
        "memory_percent": payload.memory_pct,
        "disk_percent": payload.disk_pct,
        "disk_read_kbps": payload.disk_read_kbps,
        "disk_write_kbps": payload.disk_write_kbps,
        "net_kbps": payload.net_kbps,
        "process_count": payload.process_count,
        "cpu_cores": payload.cpu_cores,
        "physical_cores": payload.physical_cores,
        "memory_total_gb": payload.memory_total_gb,
        "disk_total_gb": payload.disk_total_gb,
        "network_interfaces": payload.network_interfaces[:12],
        "docker_containers": payload.docker_containers[:25],
        "installed_apps_count": len(payload.installed_apps),
        "installed_apps_sample": payload.installed_apps[:30],
        "agent_health": payload.agent_health or {}
    }

    db.add(NodeMetricsSnapshot(
        node_name=node.name,
        cpu_pct=payload.cpu_pct,
        memory_pct=payload.memory_pct,
        disk_pct=payload.disk_pct,
        net_kbps=payload.net_kbps,
        process_count=payload.process_count,
        timestamp=now
    ))
    db.commit()

    # Store remote process & service telemetry
    if payload.processes or payload.services:
        process_monitor.ingest_remote_processes(node.name, payload.processes, payload.services)

    # Evaluate per-node dynamic statistical baselines
    orchestrator = get_orchestrator()
    anomalies = []
    for m_name, m_val in (
        ("cpu_utilization_pct", payload.cpu_pct),
        ("memory_utilization_pct", payload.memory_pct),
        ("disk_utilization_pct", payload.disk_pct)
    ):
        eval_res = orchestrator.baseline_estimator.update_and_evaluate(f"{node.name}:{m_name}", float(m_val))
        if eval_res.get("is_anomalous"):
            anomalies.append({
                "type": "REMOTE_NODE_STATISTICAL_DEVIATION",
                "metric": m_name,
                "value": float(m_val),
                "baseline_value": eval_res.get("median"),
                "z_score": eval_res.get("z_score"),
                "severity": eval_res.get("severity", "HIGH")
            })

    if anomalies:
        primary = anomalies[0]
        corr = node_correlator.correlate_alert({
            "service": node.name,
            "title": f"Remote Node Anomaly: {primary['metric']} on {node.name}",
            "severity": primary["severity"],
            "metric_name": primary["metric"],
            "current_value": primary["value"],
            "baseline_value": primary.get("baseline_value"),
            "z_score": primary.get("z_score"),
            "source": "RIO-Node-Agent"
        }, db)
        if corr["action"] == "CREATED_NEW_INCIDENT":
            await ws_hub.broadcast("new_incident", {
                "incident_id": corr["incident_id"],
                "title": corr["incident_title"],
                "severity": corr["severity"]
            })
            asyncio.create_task(orchestrator.run_investigation_and_persist(corr["incident_id"], seed_anomalies=anomalies))

    await ws_hub.broadcast("node_telemetry", {
        "node": node.name,
        "cpu": payload.cpu_pct,
        "memory": payload.memory_pct,
        "disk": payload.disk_pct,
        "timestamp": now.isoformat()
    })
    remote_cfg = (node.metadata_json or {}).get("remote_config", {})
    return {
        "status": "INGESTED",
        "node": node.name,
        "anomalies_detected": len(anomalies),
        "config": remote_cfg
    }


@router.put("/{node_id}/config")
def update_node_remote_config(
    node_id: str,
    collection_interval_seconds: int = Body(..., embed=True, ge=3, le=300),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Update remote agent collection interval propagated on next heartbeat/telemetry ACK."""
    node = db.query(InfrastructureNode).filter(InfrastructureNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    meta = dict(node.metadata_json or {})
    meta["remote_config"] = {"collection_interval_seconds": collection_interval_seconds}
    node.metadata_json = meta
    db.commit()
    return {"status": "UPDATED", "node": node.name, "config": meta["remote_config"]}


@router.get("/")
def list_all_nodes(host_group: Optional[str] = None, label: Optional[str] = None, db: Session = Depends(get_db)):
    """List all local and remote nodes with live connection status, host groups, labels, and incident counts."""
    query = db.query(InfrastructureNode)
    if host_group and host_group != "ALL":
        query = query.filter(InfrastructureNode.host_group == host_group)
    nodes = query.all()
    open_incidents = db.query(Incident).filter(
        Incident.status.notin_(["RESOLVED", "ROLLED_BACK", "ESCALATED"])
    ).all()
    now = datetime.now(timezone.utc)
    hb_cutoff = now - timedelta(seconds=settings.NODE_HEARTBEAT_TIMEOUT_SECONDS)

    result = []
    for n in nodes:
        conn_status = n.status
        if n.is_remote:
            if not n.last_heartbeat:
                conn_status = "AGENT NOT CONNECTED"
            else:
                hb = n.last_heartbeat if n.last_heartbeat.tzinfo else n.last_heartbeat.replace(tzinfo=timezone.utc)
                if hb < hb_cutoff:
                    conn_status = "OFFLINE"

        node_labels = n.labels_json or {}
        if label:
            k, _, v = label.partition("=")
            if v:
                if node_labels.get(k) != v:
                    continue
            elif k not in node_labels:
                continue

        active_cnt = sum(1 for inc in open_incidents if n.name in (inc.affected_resources or []))
        result.append({
            "id": n.id,
            "name": n.name,
            "node_type": n.node_type,
            "status": conn_status,
            "ip_address": n.ip_address,
            "os_platform": n.os_platform or (n.metadata_json or {}).get("os"),
            "agent_version": n.agent_version,
            "host_group": n.host_group or "default",
            "labels": node_labels,
            "is_remote": bool(n.is_remote),
            "last_heartbeat": n.last_heartbeat.isoformat() if n.last_heartbeat else None,
            "last_seen": n.last_seen.isoformat() if n.last_seen else None,
            "active_incidents": active_cnt,
            "metadata": n.metadata_json or {}
        })
    return result


@router.get("/{node_name}/history")
def get_node_metrics_history(node_name: str, limit: int = 60, db: Session = Depends(get_db)):
    """Retrieve historical resource metrics snapshots for a specific local or remote node."""
    rows = db.query(NodeMetricsSnapshot).filter(
        NodeMetricsSnapshot.node_name == node_name
    ).order_by(NodeMetricsSnapshot.timestamp.desc()).limit(limit).all()
    return [
        {
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            "time": r.timestamp.strftime("%H:%M:%S") if r.timestamp else "",
            "cpu": r.cpu_pct,
            "memory": r.memory_pct,
            "disk": r.disk_pct,
            "net_kbps": r.net_kbps,
            "process_count": r.process_count
        }
        for r in reversed(rows)
    ]


@router.delete("/{node_id}")
def delete_node(node_id: str, db: Session = Depends(get_db), current_user: dict = Depends(get_current_user)):
    node = db.query(InfrastructureNode).filter(InfrastructureNode.id == node_id).first()
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    db.delete(node)
    db.commit()
    return {"status": "REMOVED", "id": node_id}
