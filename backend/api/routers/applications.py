import asyncio
from typing import Optional
from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import WatchedApplication
from backend.monitoring.process_monitor import process_monitor
from backend.core.audit import AuditLogger
from backend.core.security import get_current_user

router = APIRouter(prefix="/applications", tags=["Application & Process Monitoring"])


@router.get("/processes")
async def list_processes(
    node_name: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = "cpu_percent",
    limit: int = 300,
    offset: int = 0,
    status: Optional[str] = None,
    min_memory_mb: float = 0.0,
    refresh: bool = False
):
    """Retrieve live running OS applications and processes (non-surveillance metrics only)."""
    if (refresh or not process_monitor.latest_processes) and (not node_name or node_name == process_monitor.host_name):
        await asyncio.to_thread(process_monitor.collect_local_processes, 500, 2.0 if refresh else 15.0)
    procs = process_monitor.get_processes(
        node_name=node_name, search=search, sort_by=sort_by, limit=limit,
        status_filter=status, min_memory_mb=min_memory_mb, offset=offset
    )
    if not procs and not search and not status and min_memory_mb == 0 and offset == 0 and not node_name:
        await asyncio.to_thread(process_monitor.collect_local_processes, 500, 1.0)
        procs = process_monitor.get_processes(
            node_name=node_name, search=search, sort_by=sort_by, limit=limit
        )
    return procs


@router.get("/grouped")
async def list_grouped_applications(node_name: Optional[str] = None, search: Optional[str] = None):
    """Group multi-instance OS applications with learned baselines and privacy-safe runtime categories."""
    if not process_monitor.latest_processes:
        await asyncio.to_thread(process_monitor.collect_local_processes, 500, 2.0)
    return process_monitor.get_grouped_applications(node_name=node_name, search=search)


@router.get("/tree")
async def get_process_hierarchy(node_name: Optional[str] = None):
    """Return parent-child OS process tree relationships."""
    if not process_monitor.latest_processes:
        await asyncio.to_thread(process_monitor.collect_local_processes, 500, 2.0)
    return process_monitor.get_process_tree(node_name=node_name)


@router.get("/processes/detail/{pid}")
def get_process_detail(pid: int, node_name: Optional[str] = None):
    """Inspect detailed telemetry, parent PID, executable path, and history for a single PID."""
    procs = process_monitor.get_processes(node_name=node_name, limit=1000)
    match = next((p for p in procs if int(p.get("pid", -1)) == pid), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"Process PID {pid} not found in live snapshot")
    hist = process_monitor.get_process_history(match["process_name"], match.get("node_name"))
    return {**match, "history": hist}


@router.get("/processes/{process_name}/history")
def get_process_resource_history(process_name: str, node_name: Optional[str] = None):
    """Retrieve CPU % and Memory MB time-series history for a selected application/process."""
    return {
        "process_name": process_name,
        "node_name": node_name or process_monitor.host_name,
        "history": process_monitor.get_process_history(process_name=process_name, node_name=node_name)
    }


@router.get("/services")
async def list_os_services(node_name: Optional[str] = None):
    """Retrieve OS background services (Windows Services / Linux systemd units)."""
    svcs = process_monitor.get_services(node_name=node_name)
    if not svcs and not node_name:
        svcs = await asyncio.to_thread(process_monitor.collect_local_services, 40)
    return svcs


@router.get("/watched")
def list_watched_applications(db: Session = Depends(get_db)):
    """List critical applications configured for crash/stop detection."""
    rows = db.query(WatchedApplication).all()
    return [
        {
            "id": w.id,
            "process_name": w.process_name,
            "node_name": w.node_name,
            "last_known_status": w.last_known_status,
            "last_seen": w.last_seen.isoformat() if w.last_seen else None
        }
        for w in rows
    ]


@router.post("/watched")
def add_watched_application(
    process_name: str = Body(..., embed=True),
    node_name: Optional[str] = Body(default=None, embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Register a critical application/process to alert immediately if it crashes or stops."""
    clean_name = process_name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="process_name is required")
    existing = db.query(WatchedApplication).filter(WatchedApplication.process_name == clean_name).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"'{clean_name}' is already watched")

    w = WatchedApplication(process_name=clean_name, node_name=node_name, last_known_status="UNKNOWN")
    db.add(w)
    db.commit()
    db.refresh(w)

    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "operator"),
        action="WATCH_APPLICATION",
        target_type="APPLICATION",
        target_id=clean_name
    )
    return {"id": w.id, "process_name": w.process_name, "status": w.last_known_status}


@router.delete("/watched/{watch_id}")
def delete_watched_application(watch_id: str, db: Session = Depends(get_db)):
    w = db.query(WatchedApplication).filter(WatchedApplication.id == watch_id).first()
    if not w:
        raise HTTPException(status_code=404, detail="Watched application not found")
    db.delete(w)
    db.commit()
    return {"status": "DELETED", "id": watch_id}
