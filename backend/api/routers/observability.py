import asyncio
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import IntegrationConfig, MonitoredEndpoint, DatabaseTarget, TraceSpan
from backend.core.config import settings
from backend.core.telemetry import live_telemetry_store
from backend.integrations.prometheus.client import PrometheusClient
from backend.integrations.loki.client import LokiClient
from backend.integrations.docker.client import DockerClient
from backend.monitoring.log_buffer import real_log_buffer

router = APIRouter(prefix="/observability", tags=["Observability Explorer"])
_OBS_DOCKER = DockerClient()


@router.get("/summary")
async def get_observability_summary(db: Session = Depends(get_db)):
    """Unified Prometheus, Loki, OTel, Docker container, and HTTP/DB probe observability snapshot."""
    configs = {c.name: c.endpoint_url for c in db.query(IntegrationConfig).all()}
    prom_url = configs.get("prometheus", settings.PROMETHEUS_URL)
    loki_url = configs.get("loki", settings.LOKI_URL)

    prom = PrometheusClient(base_url=prom_url, timeout=3)
    loki = LokiClient(base_url=loki_url, timeout=3)

    prom_health, loki_health, containers = await asyncio.gather(
        prom.check_health(retries=1),
        loki.check_health(retries=1),
        _OBS_DOCKER.list_containers(all_containers=True),
        return_exceptions=True
    )
    if isinstance(prom_health, Exception):
        prom_health = {"connected": False, "status": "Disconnected", "targets": []}
    if isinstance(loki_health, Exception):
        loki_health = {"connected": False, "status": "Disconnected", "labels": []}
    if isinstance(containers, Exception):
        containers = []

    spans = live_telemetry_store.get_spans(limit=30)
    otel_snap = live_telemetry_store.get_snapshot(window_seconds=60)
    endpoints = db.query(MonitoredEndpoint).all()
    dbs = db.query(DatabaseTarget).all()

    return {
        "prometheus": prom_health,
        "loki": loki_health,
        "otel": {
            "in_process_tracing": True,
            "collector_url": configs.get("opentelemetry", settings.OTEL_COLLECTOR_URL),
            "snapshot": otel_snap,
            "recent_spans_count": len(spans)
        },
        "containers": containers,
        "endpoints": [
            {
                "id": e.id,
                "name": e.name,
                "url": e.url,
                "is_healthy": e.is_healthy,
                "status_code": e.last_status_code,
                "latency_ms": e.last_latency_ms,
                "ssl_days_remaining": e.ssl_days_remaining,
                "error": e.error_message
            }
            for e in endpoints
        ],
        "databases_count": len(dbs)
    }


@router.get("/prometheus/query")
async def execute_promql_query(promql: str = Query(default="up"), db: Session = Depends(get_db)):
    """Execute a live PromQL query against Prometheus HTTP API."""
    cfg = db.query(IntegrationConfig).filter(IntegrationConfig.name == "prometheus").first()
    prom = PrometheusClient(base_url=cfg.endpoint_url if cfg else settings.PROMETHEUS_URL, timeout=4)
    res = await prom.query(promql)
    return {"promql": promql, "resolved_url": prom.base_url, "data": res}


@router.get("/traces")
def list_observability_traces(service: str = None, limit: int = 40, db: Session = Depends(get_db)):
    """Inspect live distributed HTTP request spans and DB-persisted trace records."""
    live_spans = live_telemetry_store.get_spans(service_name=service, limit=limit)
    if live_spans:
        return {"source": "live_otel_middleware", "spans": live_spans}
    q = db.query(TraceSpan).order_by(TraceSpan.timestamp.desc())
    if service:
        q = q.filter(TraceSpan.service_name.ilike(f"%{service}%"))
    rows = q.limit(limit).all()
    return {
        "source": "persisted_trace_spans",
        "spans": [
            {
                "trace_id": r.trace_id,
                "span_id": r.span_id,
                "service": r.service_name,
                "operation": r.operation,
                "status_code": r.status_code,
                "duration_ms": r.duration_ms,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None
            }
            for r in rows
        ]
    }


@router.get("/logs")
async def search_observability_logs(query: str = '{job=~".+"}', limit: int = 60, db: Session = Depends(get_db)):
    """Search both Loki LogQL streams and in-process backend runtime logs."""
    cfg = db.query(IntegrationConfig).filter(IntegrationConfig.name == "loki").first()
    loki = LokiClient(base_url=cfg.endpoint_url if cfg else settings.LOKI_URL, timeout=3)
    loki_logs = await loki.query_range(query=query, limit=limit)
    runtime_logs = real_log_buffer.get_recent(limit=limit)
    return {
        "loki_url": loki.base_url,
        "loki_count": len(loki_logs),
        "loki_logs": loki_logs,
        "runtime_logs": runtime_logs
    }
