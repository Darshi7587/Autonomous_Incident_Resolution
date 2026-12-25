from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Body, HTTPException
from sqlalchemy.orm import Session
from backend.database.session import get_db
from backend.database.models import IntegrationConfig
from backend.integrations.prometheus.client import PrometheusClient
from backend.integrations.loki.client import LokiClient
from backend.integrations.docker.client import DockerClient
from backend.integrations.opentelemetry.client import OpenTelemetryClient
from backend.integrations.blackbox.prober import BlackboxProber
from backend.integrations.kubernetes.client import KubernetesClient
from backend.core.llm_client import llm_client
from backend.core.config import settings
from backend.core.audit import AuditLogger
from backend.core.security import get_current_user

router = APIRouter(prefix="/integrations", tags=["Integrations Configuration & Health"])
_STATUS_CACHE = {"ts": 0.0, "data": None}
_STATUS_LOCK = None
_INTEGRATIONS_DOCKER_CLIENT = DockerClient()


def _normalize_local_probe(url: str) -> str:
    return url.replace("://localhost:", "://127.0.0.1:") if url else url


def _ensure_integration_configs(db: Session):
    defaults = [
        ("prometheus", "METRICS", settings.PROMETHEUS_URL),
        ("loki", "LOGS", settings.LOKI_URL),
        ("docker", "CONTAINER_RUNTIME", settings.DOCKER_HOST or "npipe:////./pipe/docker_engine"),
        ("opentelemetry", "TRACES", settings.OTEL_COLLECTOR_URL),
        ("blackbox", "SYNTHETICS", settings.BLACKBOX_EXPORTER_URL),
        ("kubernetes", "ORCHESTRATOR", settings.KUBERNETES_API_URL or "Not configured"),
        ("ollama", "LOCAL_LLM", settings.OLLAMA_BASE_URL)
    ]
    for name, itype, url in defaults:
        existing = db.query(IntegrationConfig).filter(IntegrationConfig.name == name).first()
        if not existing:
            db.add(IntegrationConfig(name=name, integration_type=itype, endpoint_url=url))
    db.commit()


@router.get("/status")
async def get_integrations_status(db: Session = Depends(get_db)):
    """Execute concurrent live health probes with single-flight coalescing and bounded timeouts."""
    import asyncio
    import time
    global _STATUS_LOCK
    if _STATUS_LOCK is None:
        _STATUS_LOCK = asyncio.Lock()

    now_ts = time.time()
    if _STATUS_CACHE["data"] is not None and (now_ts - _STATUS_CACHE["ts"]) < 20.0:
        return _STATUS_CACHE["data"]

    async with _STATUS_LOCK:
        now_ts = time.time()
        if _STATUS_CACHE["data"] is not None and (now_ts - _STATUS_CACHE["ts"]) < 20.0:
            return _STATUS_CACHE["data"]

        _ensure_integration_configs(db)
        configs = {c.name: c for c in db.query(IntegrationConfig).all()}

        prom_url = configs["prometheus"].endpoint_url
        loki_url = configs["loki"].endpoint_url
        otel_url = configs["opentelemetry"].endpoint_url
        bb_url = configs["blackbox"].endpoint_url
        k8s_url = configs["kubernetes"].endpoint_url
        ollama_url = configs["ollama"].endpoint_url

        llm_client.ollama_url = _normalize_local_probe(ollama_url.rstrip("/"))

        async def _guarded(coro, fallback):
            try:
                return await asyncio.wait_for(coro, timeout=2.2)
            except Exception:
                return fallback

        prom_health, loki_health, docker_ping, otel_health, bb_health, ollama_health, k8s_health = await asyncio.gather(
            _guarded(PrometheusClient(base_url=_normalize_local_probe(prom_url), timeout=1.5).check_health(), {"connected": False, "status": "UNREACHABLE"}),
            _guarded(LokiClient(base_url=_normalize_local_probe(loki_url), timeout=1.5).check_health(), {"connected": False, "status": "UNREACHABLE"}),
            _guarded(_INTEGRATIONS_DOCKER_CLIENT.ping(), False),
            _guarded(OpenTelemetryClient(endpoint=_normalize_local_probe(otel_url)).check_health(), {"connected": True, "status": "IN_PROCESS_TRACING"}),
            _guarded(BlackboxProber(exporter_url=_normalize_local_probe(bb_url)).check_exporter_health(), {"connected": False, "status": "STANDBY"}),
            _guarded(llm_client.check_ollama_health(), {"connected": False, "status": "STANDBY", "models": []}),
            _guarded(asyncio.to_thread(KubernetesClient(api_server=None if k8s_url == "Not configured" else k8s_url).check_health), {"connected": False, "status": "DISCONNECTED"})
        )

        items = [
            {
                "id": "prometheus",
                "name": "Prometheus Monitoring Server",
                "type": "METRICS",
                "endpoint": prom_url,
                "connected": prom_health.get("connected", False),
                "status": prom_health.get("status", "UNREACHABLE"),
                "description": "Scrapes PromQL metrics from Node Exporter, cAdvisor, and services."
            },
            {
                "id": "loki",
                "name": "Grafana Loki Log Store",
                "type": "LOGS",
                "endpoint": loki_url,
                "connected": loki_health.get("connected", False),
                "status": loki_health.get("status", "UNREACHABLE"),
                "description": "Centralized LogQL stream indexing for containers and applications."
            },
            {
                "id": "docker",
                "name": "Docker Engine Daemon",
                "type": "CONTAINER_RUNTIME",
                "endpoint": configs["docker"].endpoint_url,
                "connected": docker_ping,
                "status": "ONLINE" if docker_ping else "OFFLINE",
                "description": "Real-time container discovery, stats, logs, and controlled restarts."
            },
            {
                "id": "opentelemetry",
                "name": "OpenTelemetry Tracing",
                "type": "TRACES",
                "endpoint": otel_url,
                "connected": otel_health.get("connected", True),
                "status": otel_health.get("status", "IN_PROCESS_TRACING"),
                "description": "Distributed W3C TraceContext spans and request latency tracking."
            },
            {
                "id": "blackbox",
                "name": "Blackbox & HTTP Prober",
                "type": "SYNTHETICS",
                "endpoint": bb_url,
                "connected": bb_health.get("connected", False),
                "status": bb_health.get("status", "STANDBY"),
                "description": "HTTP availability, DNS resolution, and SSL certificate expiration probes."
            },
            {
                "id": "kubernetes",
                "name": "Kubernetes Cluster API",
                "type": "ORCHESTRATOR",
                "endpoint": k8s_url,
                "connected": k8s_health.get("connected", False),
                "status": k8s_health.get("status", "DISCONNECTED"),
                "description": "Pod health, crash-loop detection, and node resource pressure checks."
            },
            {
                "id": "ollama",
                "name": "Ollama Local LLM Engine",
                "type": "LOCAL_LLM",
                "endpoint": ollama_url,
                "connected": ollama_health.get("connected", False),
                "status": ollama_health.get("status", "STANDBY"),
                "models": ollama_health.get("models", []),
                "description": f"Local LLM RCA reasoning ({len(ollama_health.get('models', []))} model(s) loaded)."
            }
        ]

        # Persist last health status
        now = datetime.now(timezone.utc)
        for item in items:
            cfg = configs.get(item["id"])
            if cfg:
                cfg.health_status = item["status"]
                cfg.last_health_check = now
        db.commit()

        _STATUS_CACHE["ts"] = time.time()
        _STATUS_CACHE["data"] = items
        return items


@router.put("/{integration_id}")
async def update_integration_endpoint(
    integration_id: str,
    endpoint_url: str = Body(..., embed=True),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user)
):
    """Update and persist an integration endpoint URL."""
    _ensure_integration_configs(db)
    cfg = db.query(IntegrationConfig).filter(IntegrationConfig.name == integration_id).first()
    if not cfg:
        raise HTTPException(status_code=404, detail=f"Integration '{integration_id}' not found")

    old_url = cfg.endpoint_url
    cfg.endpoint_url = endpoint_url.strip()
    db.commit()
    _STATUS_CACHE["ts"] = 0.0
    _STATUS_CACHE["data"] = None

    # Sync runtime settings
    if integration_id == "prometheus":
        settings.PROMETHEUS_URL = cfg.endpoint_url
    elif integration_id == "loki":
        settings.LOKI_URL = cfg.endpoint_url
    elif integration_id == "opentelemetry":
        settings.OTEL_COLLECTOR_URL = cfg.endpoint_url
    elif integration_id == "blackbox":
        settings.BLACKBOX_EXPORTER_URL = cfg.endpoint_url
    elif integration_id == "kubernetes":
        settings.KUBERNETES_API_URL = cfg.endpoint_url
    elif integration_id == "ollama":
        settings.OLLAMA_BASE_URL = cfg.endpoint_url
        llm_client.ollama_url = cfg.endpoint_url.rstrip("/")

    AuditLogger.log_event(
        session=db,
        actor=current_user.get("username", "admin"),
        action="UPDATE_INTEGRATION_ENDPOINT",
        target_type="INTEGRATION",
        target_id=integration_id,
        details={"old_url": old_url, "new_url": cfg.endpoint_url}
    )
    return {"id": integration_id, "endpoint_url": cfg.endpoint_url, "status": "UPDATED"}


@router.get("/plugins")
async def list_collector_plugins():
    """List modular universal infrastructure connector plugins with live health & errors."""
    from backend.integrations.connectors import collector_registry
    return {"plugins": await collector_registry.list_with_status()}


@router.post("/plugins/{plugin_id}/test")
async def test_collector_plugin(plugin_id: str):
    """Run an on-demand connection check for a specific universal collector plugin."""
    from backend.integrations.connectors import collector_registry
    plugin = collector_registry.get(plugin_id)
    if not plugin:
        raise HTTPException(status_code=404, detail=f"Plugin '{plugin_id}' not found")
    res = await plugin.test_connection()
    return plugin.to_metadata(res)


@router.put("/plugins/{plugin_id}/toggle")
def toggle_collector_plugin(plugin_id: str, enabled: bool = Body(..., embed=True)):
    """Enable or disable a modular connector plugin cleanly."""
    from backend.integrations.connectors import collector_registry
    plugin = collector_registry.get(plugin_id)
    if not plugin:
        raise HTTPException(status_code=404, detail=f"Plugin '{plugin_id}' not found")
    plugin.enabled = enabled
    return plugin.to_metadata({"status": "ENABLED" if enabled else "DISABLED"})


@router.get("/security-events")
async def get_security_events():
    """Retrieve live security monitoring findings (failed auth spikes, RBAC denials, optional Wazuh)."""
    from backend.integrations.connectors import collector_registry
    sec_plugin = collector_registry.get("security_events")
    return await sec_plugin.collect()


@router.get("/event-bus")
def get_recent_bus_events(topic: str = None, limit: int = 40):
    """Inspect recent normalized messages processed by TelemetryEventBus."""
    from backend.core.event_bus import event_bus
    return {"events": event_bus.recent_events(topic=topic, limit=limit)}
