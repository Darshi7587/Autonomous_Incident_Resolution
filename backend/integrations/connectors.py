import os
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List

import httpx
from backend.monitoring.collector import telemetry_collector
from backend.monitoring.process_monitor import process_monitor
from backend.integrations.docker.client import DockerClient
from backend.integrations.kubernetes.client import KubernetesClient
from backend.integrations.databases.monitor import db_monitor
from backend.database.session import SessionLocal
from backend.database.models import DatabaseTarget, AuditLog

logger = logging.getLogger("nexus.integrations.connectors")


class ConnectorPlugin:
    """Base contract for modular universal infrastructure connectors (Part 5)."""
    plugin_id: str = "base"
    name: str = "Base Connector"
    category: str = "GENERAL"
    description: str = ""

    def __init__(self):
        self.enabled: bool = True
        self.last_error: str = ""
        self.last_checked: str = ""

    async def test_connection(self) -> Dict[str, Any]:
        raise NotImplementedError

    async def collect(self) -> Dict[str, Any]:
        raise NotImplementedError

    def to_metadata(self, status_info: Dict[str, Any] = None) -> Dict[str, Any]:
        return {
            "id": self.plugin_id,
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "enabled": self.enabled,
            "last_checked": self.last_checked or None,
            "last_error": self.last_error or None,
            **(status_info or {})
        }


class OSHostPlugin(ConnectorPlugin):
    plugin_id = "os_host"
    name = "OS Host & Process Collector"
    category = "OS"
    description = "Windows/Linux/macOS system, disk, network, and psutil process intelligence."

    async def test_connection(self) -> Dict[str, Any]:
        self.last_checked = datetime.now(timezone.utc).isoformat()
        ident = telemetry_collector.get_host_identity()
        return {"connected": True, "status": "ONLINE", "host": ident["hostname"], "os": ident["os"]}

    async def collect(self) -> Dict[str, Any]:
        return telemetry_collector.collect_host_metrics()


class DockerRuntimePlugin(ConnectorPlugin):
    plugin_id = "docker_runtime"
    name = "Docker Engine Connector"
    category = "CONTAINER"
    description = "Docker API/CLI container discovery, stats, logs, and restart lifecycle."

    def __init__(self):
        super().__init__()
        self.client = DockerClient()

    async def test_connection(self) -> Dict[str, Any]:
        self.last_checked = datetime.now(timezone.utc).isoformat()
        ok = await self.client.ping()
        self.last_error = "" if ok else "Docker daemon unreachable or Docker Desktop stopped."
        return {"connected": ok, "status": "ONLINE" if ok else "OFFLINE", "error": self.last_error or None}

    async def collect(self) -> Dict[str, Any]:
        containers = await self.client.list_containers(all_containers=True)
        return {"containers": containers, "count": len(containers)}


class KubernetesPlugin(ConnectorPlugin):
    plugin_id = "kubernetes"
    name = "Kubernetes Cluster Connector"
    category = "ORCHESTRATOR"
    description = "Nodes, pods, deployments, services, and CrashLoopBackOff diagnostics."

    async def test_connection(self) -> Dict[str, Any]:
        self.last_checked = datetime.now(timezone.utc).isoformat()
        res = await asyncio.to_thread(KubernetesClient().check_health)
        self.last_error = res.get("error", "") if not res.get("connected") else ""
        return res

    async def collect(self) -> Dict[str, Any]:
        client = KubernetesClient()
        pods = await asyncio.to_thread(client.list_pods)
        return {"pods": pods, "count": len(pods)}


class WebAppRuntimePlugin(ConnectorPlugin):
    plugin_id = "web_app_runtimes"
    name = "Web & Application Runtimes"
    category = "WEB_RUNTIME"
    description = "Detects running Nginx, Apache, IIS, Node.js, Python, and Java processes honestly."

    SIGNATURES = {
        "nginx": "Nginx",
        "httpd": "Apache HTTPD",
        "apache2": "Apache HTTPD",
        "w3wp.exe": "IIS Worker",
        "node": "Node.js Runtime",
        "python": "Python App Runtime",
        "java": "JVM Runtime"
    }

    async def test_connection(self) -> Dict[str, Any]:
        self.last_checked = datetime.now(timezone.utc).isoformat()
        data = await self.collect()
        return {"connected": True, "status": "ONLINE", "detected_count": len(data["runtimes"])}

    async def collect(self) -> Dict[str, Any]:
        procs = process_monitor.get_processes(limit=500)
        if not procs:
            procs = await asyncio.to_thread(process_monitor.collect_local_processes, 500, 2.0)
        found: Dict[str, Dict[str, Any]] = {}
        for p in procs:
            pname = str(p.get("process_name", "")).lower()
            for sig, label in self.SIGNATURES.items():
                if sig in pname:
                    entry = found.setdefault(label, {"runtime": label, "instances": 0, "cpu_percent": 0.0, "memory_mb": 0.0})
                    entry["instances"] += 1
                    entry["cpu_percent"] = round(entry["cpu_percent"] + float(p.get("cpu_percent", 0.0)), 2)
                    entry["memory_mb"] = round(entry["memory_mb"] + float(p.get("memory_mb", 0.0)), 2)
        return {"runtimes": list(found.values())}


class DatabasePlugin(ConnectorPlugin):
    plugin_id = "databases"
    name = "Universal Database Collector"
    category = "DATABASE"
    description = "Read-only PostgreSQL, MySQL/MariaDB, Redis, MongoDB, MSSQL, and SQLite probes."

    async def test_connection(self) -> Dict[str, Any]:
        self.last_checked = datetime.now(timezone.utc).isoformat()
        with SessionLocal() as db:
            targets = db.query(DatabaseTarget).all()
            healthy = sum(1 for t in targets if t.status == "HEALTHY")
        return {"connected": len(targets) > 0, "status": "ONLINE" if healthy > 0 else "DEGRADED", "targets": len(targets), "healthy": healthy}

    async def collect(self) -> Dict[str, Any]:
        results = []
        with SessionLocal() as db:
            for t in db.query(DatabaseTarget).all():
                pwd = os.environ.get(t.password_env_var) if t.password_env_var else None
                res = await asyncio.to_thread(
                    db_monitor.probe_target,
                    t.db_type, t.host, t.port, t.db_name, t.username, pwd, t.file_path
                )
                results.append({"name": t.name, "db_type": t.db_type, **res})
        return {"databases": results}


class CloudConnectorPlugin(ConnectorPlugin):
    plugin_id = "cloud_providers"
    name = "Cloud Connectors (AWS / Azure / GCP)"
    category = "CLOUD"
    description = "Optional cloud telemetry; reports UNCONFIGURED unless free-tier/env credentials exist."

    def _detect_configured(self) -> Dict[str, bool]:
        return {
            "aws": bool(os.environ.get("AWS_ACCESS_KEY_ID") or os.environ.get("AWS_PROFILE")),
            "azure": bool(os.environ.get("AZURE_SUBSCRIPTION_ID")),
            "gcp": bool(os.environ.get("GOOGLE_CLOUD_PROJECT") or os.environ.get("GCP_PROJECT_ID"))
        }

    async def test_connection(self) -> Dict[str, Any]:
        self.last_checked = datetime.now(timezone.utc).isoformat()
        providers = self._detect_configured()
        any_cfg = any(providers.values())
        self.last_error = "" if any_cfg else "No AWS/Azure/GCP credentials configured (optional cloud module)."
        return {
            "connected": any_cfg,
            "status": "CONFIGURED" if any_cfg else "UNCONFIGURED",
            "providers": providers,
            "error": self.last_error or None
        }

    async def collect(self) -> Dict[str, Any]:
        return {"providers": self._detect_configured(), "note": "Cloud APIs disabled until explicit optional credentials are provided."}


class SecurityMonitorPlugin(ConnectorPlugin):
    plugin_id = "security_events"
    name = "Security Events & Wazuh Connector"
    category = "SECURITY"
    description = "Monitors failed authentication spikes, RBAC denials, audit events, and optional Wazuh API."

    async def test_connection(self) -> Dict[str, Any]:
        self.last_checked = datetime.now(timezone.utc).isoformat()
        wazuh_url = os.environ.get("WAZUH_API_URL")
        wazuh_status = "UNCONFIGURED"
        if wazuh_url:
            try:
                async with httpx.AsyncClient(timeout=2.0, verify=False) as client:
                    r = await client.get(wazuh_url.rstrip("/"))
                    wazuh_status = "ONLINE" if r.status_code < 500 else "UNREACHABLE"
            except Exception:
                wazuh_status = "UNREACHABLE"

        sec_data = await self.collect()
        return {
            "connected": True,
            "status": "ALERT" if sec_data["failed_logins_15m"] >= 5 else "ONLINE",
            "wazuh_status": wazuh_status,
            "failed_logins_15m": sec_data["failed_logins_15m"]
        }

    async def collect(self) -> Dict[str, Any]:
        cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
        with SessionLocal() as db:
            recent = db.query(AuditLog).filter(
                AuditLog.action.in_(["AUTH_LOGIN_FAILED", "RBAC_DENIED"]),
                AuditLog.timestamp >= cutoff
            ).order_by(AuditLog.timestamp.desc()).limit(50).all()
            return {
                "failed_logins_15m": sum(1 for r in recent if r.action == "AUTH_LOGIN_FAILED"),
                "rbac_denials_15m": sum(1 for r in recent if r.action == "RBAC_DENIED"),
                "events": [
                    {
                        "id": r.id,
                        "actor": r.actor,
                        "action": r.action,
                        "target": f"{r.target_type}:{r.target_id or ''}",
                        "timestamp": r.timestamp.isoformat() if r.timestamp else None
                    }
                    for r in recent[:15]
                ]
            }


class CollectorRegistry:
    """Central registry allowing dynamic connector registration, toggling, and health verification."""
    def __init__(self):
        self._plugins: Dict[str, ConnectorPlugin] = {}
        for p in (
            OSHostPlugin(),
            DockerRuntimePlugin(),
            KubernetesPlugin(),
            WebAppRuntimePlugin(),
            DatabasePlugin(),
            CloudConnectorPlugin(),
            SecurityMonitorPlugin(),
        ):
            self.register(p)

    def register(self, plugin: ConnectorPlugin):
        self._plugins[plugin.plugin_id] = plugin

    def get(self, plugin_id: str) -> ConnectorPlugin:
        return self._plugins.get(plugin_id)

    async def list_with_status(self) -> List[Dict[str, Any]]:
        out = []
        for pid, p in self._plugins.items():
            if not p.enabled:
                out.append(p.to_metadata({"connected": False, "status": "DISABLED"}))
                continue
            try:
                st = await asyncio.wait_for(p.test_connection(), timeout=2.5)
            except Exception as exc:
                st = {"connected": False, "status": "ERROR", "error": str(exc)}
            out.append(p.to_metadata(st))
        return out


collector_registry = CollectorRegistry()
