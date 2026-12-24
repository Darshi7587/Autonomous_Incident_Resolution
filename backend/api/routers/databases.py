import os
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import DatabaseTarget
from backend.integrations.databases.monitor import db_monitor
from backend.core.audit import AuditLogger
from backend.core.security import get_current_user

router = APIRouter(prefix="/databases", tags=["Database & Storage Monitoring"])


def _serialize_db(row: DatabaseTarget) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "db_type": row.db_type,
        "host": row.host,
        "port": row.port,
        "db_name": row.db_name,
        "file_path": row.file_path,
        "status": row.status,
        "latency_ms": row.latency_ms,
        "active_connections": row.active_connections,
        "max_connections": row.max_connections,
        "pool_utilization_pct": row.pool_utilization_pct,
        "storage_mb": row.storage_mb,
        "details": row.details_json or {},
        "last_checked": row.last_checked.isoformat() if row.last_checked else None
    }


@router.get("/")
def list_databases(db: Session = Depends(get_db)):
    """List all configured databases and their latest live telemetry (credentials omitted)."""
    rows = db.query(DatabaseTarget).all()
    return [_serialize_db(r) for r in rows]


@router.post("/")
def register_database(
    name: str = Body(..., embed=True),
    db_type: str = Body(..., embed=True),
    host: str = Body(default="127.0.0.1", embed=True),
    port: Optional[int] = Body(default=None, embed=True),
    db_name: Optional[str] = Body(default=None, embed=True),
    username: Optional[str] = Body(default=None, embed=True),
    password_env_var: Optional[str] = Body(default=None, embed=True),
    file_path: Optional[str] = Body(default=None, embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Register and immediately probe a database target (read-only metrics only)."""
    if db.query(DatabaseTarget).filter(DatabaseTarget.name == name).first():
        raise HTTPException(status_code=400, detail=f"Database target '{name}' already exists")

    pwd = os.environ.get(password_env_var) if password_env_var else None
    probe = db_monitor.probe_target(
        db_type=db_type,
        host=host,
        port=port,
        db_name=db_name,
        username=username,
        password=pwd,
        file_path=file_path
    )
    now = datetime.now(timezone.utc)
    target = DatabaseTarget(
        name=name,
        db_type=db_type.lower(),
        host=host,
        port=port,
        db_name=db_name,
        username=username,
        password_env_var=password_env_var,
        file_path=file_path,
        status=probe.get("status", "UNKNOWN"),
        latency_ms=probe.get("latency_ms"),
        active_connections=probe.get("active_connections"),
        max_connections=probe.get("max_connections"),
        pool_utilization_pct=probe.get("pool_utilization_pct"),
        storage_mb=probe.get("storage_mb"),
        details_json=probe.get("details") or ({"error": probe.get("error")} if probe.get("error") else {}),
        last_checked=now
    )
    db.add(target)
    db.commit()
    db.refresh(target)

    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "operator"),
        action="REGISTER_DATABASE_MONITOR",
        target_type="DATABASE",
        target_id=target.id,
        details={"name": name, "db_type": db_type, "status": target.status}
    )
    return _serialize_db(target)


@router.post("/{db_id}/probe")
def probe_database_now(db_id: str, db: Session = Depends(get_db)):
    """Execute an immediate health and performance probe against a registered database."""
    target = db.query(DatabaseTarget).filter(DatabaseTarget.id == db_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Database target not found")

    pwd = os.environ.get(target.password_env_var) if target.password_env_var else None
    probe = db_monitor.probe_target(
        db_type=target.db_type,
        host=target.host,
        port=target.port,
        db_name=target.db_name,
        username=target.username,
        password=pwd,
        file_path=target.file_path
    )
    target.status = probe.get("status", "UNKNOWN")
    target.latency_ms = probe.get("latency_ms")
    target.active_connections = probe.get("active_connections")
    target.max_connections = probe.get("max_connections")
    target.pool_utilization_pct = probe.get("pool_utilization_pct")
    target.storage_mb = probe.get("storage_mb")
    target.details_json = probe.get("details") or ({"error": probe.get("error")} if probe.get("error") else {})
    target.last_checked = datetime.now(timezone.utc)
    db.commit()
    db.refresh(target)
    return _serialize_db(target)


@router.delete("/{db_id}")
def delete_database(db_id: str, db: Session = Depends(get_db)):
    target = db.query(DatabaseTarget).filter(DatabaseTarget.id == db_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Database target not found")
    db.delete(target)
    db.commit()
    return {"status": "DELETED", "id": db_id}
