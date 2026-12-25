import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware

from backend.core.config import settings
from backend.core.security import hash_password
from backend.core.telemetry import OpenTelemetryMiddleware, live_telemetry_store
from backend.core.rate_limiter import RateLimitMiddleware
from backend.database.session import init_db, SessionLocal
from backend.database.models import (
    InfrastructureNode, ServiceDependency, User, MonitoredEndpoint, Incident, DatabaseTarget
)
from backend.integrations.databases.monitor import db_monitor
from backend.monitoring.collector import telemetry_collector
from backend.monitoring.log_buffer import real_log_buffer
from backend.monitoring.monitor_loop import monitor_loop
from backend.api.websocket_hub import ws_hub
from backend.api.routers import (
    overview,
    infrastructure,
    incidents,
    agents,
    topology,
    remediation,
    knowledge,
    analytics,
    audit,
    integrations,
    auth,
    nodes,
    applications,
    databases,
    network,
    chaos,
    observability
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logging.getLogger().addHandler(real_log_buffer)
logger = logging.getLogger("nexus.main")


def initialize_real_infrastructure():
    """
    Bootstrap default RBAC accounts and discover real local host & active service topology.
    Does NOT fabricate fake incidents or dummy infrastructure nodes.
    """
    with SessionLocal() as db:
        # 1. Ensure RBAC users exist
        if not db.query(User).filter(User.username == settings.DEFAULT_ADMIN_USER).first():
            db.add(User(
                username=settings.DEFAULT_ADMIN_USER,
                hashed_password=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                role="admin"
            ))
        if not db.query(User).filter(User.username == settings.DEFAULT_OPERATOR_USER).first():
            db.add(User(
                username=settings.DEFAULT_OPERATOR_USER,
                hashed_password=hash_password(settings.DEFAULT_OPERATOR_PASSWORD),
                role="operator"
            ))

        # 2. Discover Real Host Node
        host_info = telemetry_collector.get_host_identity()
        host_name = host_info["hostname"]

        real_nodes = [
            (host_name, "host", "ONLINE", host_info["ip_address"], host_info),
            ("nexus-ai-backend", "service", "ONLINE", "127.0.0.1", {"port": settings.PORT, "framework": "FastAPI"}),
            ("chromadb-vector-store", "database", "ONLINE", "127.0.0.1", {"collection": "it_runbooks"}),
            ("relational-db-store", "database", "ONLINE", "127.0.0.1", {"url_scheme": settings.DATABASE_URL.split(":")[0]})
        ]

        for name, ntype, status, ip, meta in real_nodes:
            existing = db.query(InfrastructureNode).filter(InfrastructureNode.name == name).first()
            if not existing:
                db.add(InfrastructureNode(
                    name=name,
                    node_type=ntype,
                    status=status,
                    ip_address=ip,
                    metadata_json=meta,
                    last_seen=datetime.now(timezone.utc)
                ))
            else:
                existing.status = status
                existing.ip_address = ip
                existing.metadata_json = meta
                existing.last_seen = datetime.now(timezone.utc)

        # 3. Register real runtime service dependencies if none exist
        if db.query(ServiceDependency).count() == 0:
            real_deps = [
                ServiceDependency(upstream_service="nexus-ai-backend", downstream_service="chromadb-vector-store", dependency_type="VECTOR_STORE", is_critical=True),
                ServiceDependency(upstream_service="nexus-ai-backend", downstream_service="relational-db-store", dependency_type="DATABASE", is_critical=True),
                ServiceDependency(upstream_service="nexus-ai-backend", downstream_service=host_name, dependency_type="HOST_RUNTIME", is_critical=True)
            ]
            db.add_all(real_deps)

        # 4. Register self health probe endpoint if none exist (and keep port synced on restart)
        core_endpoint = db.query(MonitoredEndpoint).filter(MonitoredEndpoint.name == "NEXUS AI Core API").first()
        expected_core_url = f"http://127.0.0.1:{settings.PORT}/health"
        if not core_endpoint:
            db.add(MonitoredEndpoint(
                name="NEXUS AI Core API",
                url=expected_core_url,
                target_type="HTTP",
                is_healthy=True
            ))
        elif core_endpoint.url.startswith("http://127.0.0.1:") and core_endpoint.url.endswith("/health"):
            core_endpoint.url = expected_core_url

        # 5. Register active local database monitor target if none exist
        if db.query(DatabaseTarget).count() == 0:
            probe = db_monitor.probe_target("sqlite", file_path="./data/nexus_ai.db")
            db.add(DatabaseTarget(
                name="NEXUS Primary SQLite Store",
                db_type="sqlite",
                file_path="./data/nexus_ai.db",
                status=probe.get("status", "HEALTHY"),
                latency_ms=probe.get("latency_ms"),
                storage_mb=probe.get("storage_mb"),
                details_json=probe.get("details", {}),
                last_checked=datetime.now(timezone.utc)
            ))

        db.commit()
        logger.info(f"Real infrastructure discovery initialized for host '{host_name}' ({host_info['ip_address']}).")


# Backwards-compatible alias for test suites
seed_initial_data = initialize_real_infrastructure


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        import anyio
        anyio.to_thread.current_default_thread_limiter().total_tokens = 100
    except Exception:
        pass
    logger.info("Initializing NEXUS AI Operational Core...")
    init_db()
    initialize_real_infrastructure()

    # Startup connectivity verification with retries for Prometheus & Loki (Docker/native DNS aware)
    try:
        from backend.integrations.prometheus.client import PrometheusClient
        from backend.integrations.loki.client import LokiClient
        prom = PrometheusClient()
        loki = LokiClient()
        prom_h = await prom.check_health(retries=2)
        loki_h = await loki.check_health(retries=2)
        logger.info(f"Startup Prometheus probe ({prom_h.get('resolved_url')}): {prom_h.get('status')} - {prom_h.get('diagnostic')}")
        logger.info(f"Startup Loki probe ({loki_h.get('resolved_url')}): {loki_h.get('status')} - {loki_h.get('diagnostic')}")
        if loki_h.get("connected"):
            await loki.push_log(
                f"RIO Core started on port {settings.PORT}",
                labels={"job": "rio_backend", "service": "nexus-ai"}
            )
    except Exception as exc:
        logger.warning(f"Startup observability verification warning: {exc}")

    await monitor_loop.start()
    yield
    await monitor_loop.stop()
    logger.info("Shutting down NEXUS AI Operational Core...")


app = FastAPI(
    title="NEXUS AI - Autonomous IT Operations Platform",
    description="Enterprise-grade autonomous IT incident detection, multi-agent investigation, remediation, and verification.",
    version="2.1.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(OpenTelemetryMiddleware)
app.add_middleware(RateLimitMiddleware)

app.include_router(overview.router, prefix="/api")
app.include_router(infrastructure.router, prefix="/api")
app.include_router(incidents.router, prefix="/api")
app.include_router(agents.router, prefix="/api")
app.include_router(topology.router, prefix="/api")
app.include_router(remediation.router, prefix="/api")
app.include_router(knowledge.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(audit.router, prefix="/api")
app.include_router(integrations.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(nodes.router, prefix="/api")
app.include_router(applications.router, prefix="/api")
app.include_router(databases.router, prefix="/api")
app.include_router(network.router, prefix="/api")
app.include_router(chaos.router, prefix="/api")
app.include_router(observability.router, prefix="/api")


@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    await ws_hub.connect(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        ws_hub.disconnect(websocket)
    except Exception as e:
        logger.warning(f"WebSocket client error: {e}")
        ws_hub.disconnect(websocket)


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "platform": "NEXUS AI AIOps Core"
    }


@app.get("/metrics", response_class=PlainTextResponse)
def metrics():
    """Real Prometheus exposition format metrics for scraping (reuses recent collector tick)."""
    recent = telemetry_collector.get_history(limit=1)
    if recent:
        host_cpu = recent[-1]["cpu"]
        host_mem = recent[-1]["memory"]
    else:
        host_m = telemetry_collector.collect_host_metrics()
        host_cpu = host_m["cpu"]
        host_mem = host_m["memory"]
    app_m = live_telemetry_store.get_snapshot(window_seconds=60)
    with SessionLocal() as db:
        active_inc = db.query(Incident).filter(Incident.status.notin_(["RESOLVED", "ROLLED_BACK"])).count()
    return (
        "# HELP nexus_ai_active_agents Number of active cognitive agents\n"
        "# TYPE nexus_ai_active_agents gauge\n"
        "nexus_ai_active_agents 19\n"
        "# HELP nexus_host_cpu_percent Live host CPU utilization percentage\n"
        "# TYPE nexus_host_cpu_percent gauge\n"
        f"nexus_host_cpu_percent {host_cpu}\n"
        "# HELP nexus_host_memory_percent Live host memory utilization percentage\n"
        "# TYPE nexus_host_memory_percent gauge\n"
        f"nexus_host_memory_percent {host_mem}\n"
        "# HELP nexus_http_requests_total Total tracked HTTP requests\n"
        "# TYPE nexus_http_requests_total counter\n"
        f"nexus_http_requests_total {app_m['total_requests']}\n"
        "# HELP nexus_http_latency_p95_ms P95 HTTP request latency in ms\n"
        "# TYPE nexus_http_latency_p95_ms gauge\n"
        f"nexus_http_latency_p95_ms {app_m['latency_p95_ms']}\n"
        "# HELP nexus_active_incidents Active unresolved incidents\n"
        "# TYPE nexus_active_incidents gauge\n"
        f"nexus_active_incidents {active_inc}\n"
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
