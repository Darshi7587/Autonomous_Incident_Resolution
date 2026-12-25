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


def _map_status(raw_status: str, connected: bool, endpoint: str = "") -> str:
    """Normalize internal integration health statuses into canonical operator labels."""
    if not endpoint or endpoint.strip().lower() in ("", "not configured", "none"):
        return "Not configured" if endpoint and endpoint.strip().lower() == "not configured" else "Configuration missing"
    s = (raw_status or "").upper()
    if s in ("CONNECTED", "DISCONNECTED", "DEGRADED", "AUTHENTICATION FAILED", "CONFIGURATION MISSING", "CHECKING", "NOT CONFIGURED"):
        return raw_status
    if s in ("UP", "READY", "ONLINE", "IN_PROCESS_TRACING", "HEALTHY"):
        return "Connected"
    if s in ("NOT_READY", "DEGRADED", "PARTIAL"):
        return "Degraded"
    if s in ("AUTH_FAILED", "UNAUTHORIZED", "FORBIDDEN"):
        return "Authentication failed"
    return "Connected" if connected else "Disconnected"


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
                return await asyncio.wait_for(coro, timeout=3.5)
            except Exception as exc:
                return {**fallback, "error": str(exc)} if isinstance(fallback, dict) else fallback

        prom_client = PrometheusClient(base_url=prom_url, timeout=3)
        loki_client = LokiClient(base_url=loki_url, timeout=3)

        prom_health, loki_health, docker_ping, otel_health, bb_health, ollama_health, k8s_health = await asyncio.gather(
            _guarded(prom_client.check_health(retries=1), {"connected": False, "status": "Disconnected", "diagnostic": "Prometheus health probe timed out."}),
            _guarded(loki_client.check_health(retries=1), {"connected": False, "status": "Disconnected", "diagnostic": "Loki health probe timed out."}),
            _guarded(_INTEGRATIONS_DOCKER_CLIENT.ping(), False),
            _guarded(OpenTelemetryClient(endpoint=_normalize_local_probe(otel_url)).check_health(), {"connected": False, "status": "Disconnected", "in_process_tracing": True}),
            _guarded(BlackboxProber(exporter_url=_normalize_local_probe(bb_url)).check_exporter_health(), {"connected": False, "status": "Disconnected"}),
            _guarded(llm_client.check_ollama_health(), {"connected": False, "status": "Disconnected", "models": []}),
            _guarded(asyncio.to_thread(KubernetesClient(api_server=None if k8s_url == "Not configured" else k8s_url).check_health), {"connected": False, "status": "Not configured"})
        )

        items = [
            {
                "id": "prometheus",
                "name": "Prometheus Monitoring Server",
                "type": "METRICS",
                "endpoint": prom_url,
                "resolved_endpoint": prom_health.get("resolved_url", prom_client.base_url),
                "connected": prom_health.get("connected", False),
                "status": _map_status(prom_health.get("status", ""), prom_health.get("connected", False), prom_url),
                "targets_total": prom_health.get("targets_total", 0),
                "targets_up": prom_health.get("targets_up", 0),
                "targets_down": prom_health.get("targets_down", 0),
                "config_loaded": prom_health.get("config_loaded", False),
                "targets": prom_health.get("targets", []),
                "diagnostic": prom_health.get("diagnostic") or prom_health.get("error", ""),
                "description": "Scrapes PromQL metrics from Node Exporter, cAdvisor, Blackbox, and RIO Backend."
            },
            {
                "id": "loki",
                "name": "Grafana Loki Log Store",
                "type": "LOGS",
                "endpoint": loki_url,
                "resolved_endpoint": loki_health.get("resolved_url", loki_client.base_url),
                "connected": loki_health.get("connected", False),
                "status": _map_status(loki_health.get("status", ""), loki_health.get("connected", False), loki_url),
                "labels": loki_health.get("labels", []),
                "diagnostic": loki_health.get("diagnostic") or loki_health.get("error", ""),
                "description": "Centralized HTTP Push & LogQL stream indexing for containers and applications."
            },
            {
                "id": "docker",
                "name": "Docker Engine Daemon",
                "type": "CONTAINER_RUNTIME",
                "endpoint": configs["docker"].endpoint_url,
                "connected": bool(docker_ping),
                "status": "Connected" if docker_ping else "Disconnected",
                "diagnostic": "Docker Engine socket reachable." if docker_ping else "Docker Engine unreachable; ensure Docker Desktop / daemon is running.",
                "description": "Real-time container discovery, stats, logs, and controlled restarts."
            },
            {
                "id": "opentelemetry",
                "name": "OpenTelemetry Tracing",
                "type": "TRACES",
                "endpoint": otel_url,
                "connected": otel_health.get("connected", False),
                "in_process_tracing": otel_health.get("in_process_tracing", True),
                "status": _map_status(otel_health.get("status", ""), otel_health.get("connected", False), otel_url),
                "diagnostic": otel_health.get("diagnostic", "External OTel collector unreachable; in-process W3C TraceContext middleware active."),
                "description": "External OpenTelemetry Collector health & in-process W3C TraceContext spans."
            },
            {
                "id": "blackbox",
                "name": "Blackbox & HTTP Prober",
                "type": "SYNTHETICS",
                "endpoint": bb_url,
                "connected": bb_health.get("connected", False),
                "status": _map_status(bb_health.get("status", ""), bb_health.get("connected", False), bb_url),
                "diagnostic": bb_health.get("error", "Native Python HTTP/TLS/DNS prober active; external Blackbox Exporter optional."),
                "description": "HTTP availability, DNS resolution, and SSL certificate expiration probes."
            },
            {
                "id": "kubernetes",
                "name": "Kubernetes Cluster API",
                "type": "ORCHESTRATOR",
                "endpoint": k8s_url,
                "connected": k8s_health.get("connected", False),
                "status": _map_status(k8s_health.get("status", ""), k8s_health.get("connected", False), k8s_url),
                "diagnostic": k8s_health.get("error", "Configure kubeconfig or API endpoint when monitoring Kubernetes."),
                "description": "Pod health, crash-loop detection, and node resource pressure checks."
            },
            {
                "id": "ollama",
                "name": "Ollama Local LLM Engine",
                "type": "LOCAL_LLM",
                "endpoint": ollama_url,
                "connected": ollama_health.get("connected", False),
                "status": _map_status(ollama_health.get("status", ""), ollama_health.get("connected", False), ollama_url),
                "models": ollama_health.get("models", []),
                "diagnostic": ollama_health.get("error", f"{len(ollama_health.get('models', []))} local Ollama model(s) loaded." if ollama_health.get("connected") else "Start Ollama locally for LLM RCA; deterministic fallback stays active."),
                "description": f"Local LLM RCA reasoning ({len(ollama_health.get('models', []))} model(s) loaded)."
            }
        ]

        # Persist last health status only when status changes (avoids unnecessary SQLite write locks)
        now = datetime.now(timezone.utc)
        changed = False
        for item in items:
            cfg = configs.get(item["id"])
            if cfg and cfg.health_status != item["status"]:
                cfg.health_status = item["status"]
                cfg.last_health_check = now
                changed = True
        if changed:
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


@router.get("/prometheus/targets")
async def get_prometheus_targets(db: Session = Depends(get_db)):
    """Return live Prometheus config status, scrape targets, and active 'up' metrics."""
    _ensure_integration_configs(db)
    cfg = db.query(IntegrationConfig).filter(IntegrationConfig.name == "prometheus").first()
    prom = PrometheusClient(base_url=cfg.endpoint_url if cfg else settings.PROMETHEUS_URL, timeout=4)
    return await prom.check_health(retries=1)


@router.post("/loki/verify-ingestion")
async def verify_loki_ingestion(db: Session = Depends(get_db)):
    """Push a real timestamped test log to Loki and query it back via LogQL."""
    _ensure_integration_configs(db)
    cfg = db.query(IntegrationConfig).filter(IntegrationConfig.name == "loki").first()
    loki = LokiClient(base_url=cfg.endpoint_url if cfg else settings.LOKI_URL, timeout=5)
    return await loki.verify_log_ingestion()


@router.get("/loki/logs")
async def query_loki_logs(query: str = '{job=~".+"}', limit: int = 50, db: Session = Depends(get_db)):
    """Query recent real logs from Grafana Loki."""
    _ensure_integration_configs(db)
    cfg = db.query(IntegrationConfig).filter(IntegrationConfig.name == "loki").first()
    loki = LokiClient(base_url=cfg.endpoint_url if cfg else settings.LOKI_URL, timeout=5)
    logs = await loki.query_range(query=query, limit=limit)
    return {"resolved_url": loki.base_url, "count": len(logs), "logs": logs}
