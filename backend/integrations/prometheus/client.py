import asyncio
import httpx
import logging
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from backend.core.config import settings, resolve_integration_url

logger = logging.getLogger("nexus.integrations.prometheus")


class PrometheusClient:
    """
    Asynchronous client for interacting with Prometheus HTTP API.
    Provides PromQL querying, range queries, target inspection, readiness/config
    checks, and cross-environment DNS resolution (Docker vs host).
    """
    def __init__(self, base_url: Optional[str] = None, timeout: int = 10):
        raw_url = base_url if base_url is not None else settings.PROMETHEUS_URL
        self.configured_url = (raw_url or "").strip().rstrip("/")
        self.base_url = resolve_integration_url(self.configured_url, "nexus-prometheus", 9090)
        self.timeout = timeout

    async def query(self, promql: str) -> Dict[str, Any]:
        """Execute an instant PromQL query."""
        if not self.base_url:
            return {"result": [], "error": "Prometheus URL not configured"}
        url = f"{self.base_url}/api/v1/query"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url, params={"query": promql})
                response.raise_for_status()
                data = response.json()
                if data.get("status") == "success":
                    return data.get("data", {})
                logger.warning(f"Prometheus query returned status: {data.get('status')}")
                return {"result": []}
            except Exception as e:
                logger.error(f"Error querying Prometheus ({promql}): {e}")
                return {"result": [], "error": str(e)}

    async def query_range(self, promql: str, start: float, end: float, step: str = "15s") -> Dict[str, Any]:
        """Execute a PromQL range query over a specified timeframe."""
        if not self.base_url:
            return {"result": [], "error": "Prometheus URL not configured"}
        url = f"{self.base_url}/api/v1/query_range"
        params = {
            "query": promql,
            "start": str(start),
            "end": str(end),
            "step": step
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
                if data.get("status") == "success":
                    return data.get("data", {})
                return {"result": []}
            except Exception as e:
                logger.error(f"Error executing range query ({promql}): {e}")
                return {"result": [], "error": str(e)}

    async def get_targets(self) -> List[Dict[str, Any]]:
        """Retrieve active Prometheus scrape targets and their health status."""
        if not self.base_url:
            return []
        url = f"{self.base_url}/api/v1/targets"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url)
                response.raise_for_status()
                data = response.json()
                if data.get("status") == "success":
                    return data.get("data", {}).get("activeTargets", [])
                return []
            except Exception as e:
                logger.error(f"Error fetching Prometheus targets: {e}")
                return []

    async def check_health(self, retries: int = 1, lightweight: bool = False) -> Dict[str, Any]:
        """Verify Prometheus readiness, config load, active scrape targets, and metrics collection."""
        if not self.base_url or self.base_url.lower() == "not configured":
            return {
                "connected": False,
                "url": self.configured_url,
                "resolved_url": "",
                "status": "Configuration missing",
                "config_loaded": False,
                "targets_total": 0,
                "targets_up": 0,
                "targets_down": 0,
                "targets": [],
                "diagnostic": "PROMETHEUS_URL is empty or not configured."
            }

        last_err = None
        for attempt in range(max(1, retries)):
            async with httpx.AsyncClient(timeout=min(float(self.timeout), 3.0)) as client:
                try:
                    ready_resp = await client.get(f"{self.base_url}/-/ready")
                    if ready_resp.status_code in (401, 403):
                        return {
                            "connected": False,
                            "url": self.configured_url,
                            "resolved_url": self.base_url,
                            "status": "Authentication failed",
                            "diagnostic": f"Prometheus returned HTTP {ready_resp.status_code}."
                        }
                    if ready_resp.status_code != 200:
                        return {
                            "connected": False,
                            "url": self.configured_url,
                            "resolved_url": self.base_url,
                            "status": "Degraded",
                            "diagnostic": f"Readiness endpoint returned HTTP {ready_resp.status_code}."
                        }
                    if lightweight:
                        return {
                            "connected": True,
                            "url": self.configured_url,
                            "resolved_url": self.base_url,
                            "status": "Connected",
                            "diagnostic": f"Ready at {self.base_url}"
                        }

                    cfg_resp, targets_resp, up_resp = await asyncio.gather(
                        client.get(f"{self.base_url}/api/v1/status/config"),
                        client.get(f"{self.base_url}/api/v1/targets"),
                        client.get(f"{self.base_url}/api/v1/query", params={"query": "up"}),
                        return_exceptions=True
                    )

                    config_loaded = (
                        not isinstance(cfg_resp, Exception)
                        and cfg_resp.status_code == 200
                        and cfg_resp.json().get("status") == "success"
                    )
                    raw_targets = []
                    if not isinstance(targets_resp, Exception) and targets_resp.status_code == 200:
                        raw_targets = targets_resp.json().get("data", {}).get("activeTargets", [])

                    simplified_targets = [
                        {
                            "job": t.get("labels", {}).get("job", "unknown"),
                            "instance": t.get("labels", {}).get("instance", t.get("scrapeUrl", "unknown")),
                            "health": t.get("health", "unknown"),
                            "last_error": t.get("lastError", ""),
                            "last_scrape": t.get("lastScrape", ""),
                            "scrape_url": t.get("scrapeUrl", ""),
                        }
                        for t in raw_targets
                    ]
                    targets_up = sum(1 for t in simplified_targets if t["health"] == "up")
                    targets_down = sum(1 for t in simplified_targets if t["health"] != "up")
                    metrics_series = 0
                    if not isinstance(up_resp, Exception) and up_resp.status_code == 200:
                        metrics_series = len(up_resp.json().get("data", {}).get("result", []))

                    if targets_up > 0 and config_loaded:
                        status_label = "Connected"
                        diag = (
                            f"Ready at {self.base_url}; config loaded; "
                            f"{targets_up}/{len(simplified_targets)} scrape target(s) UP ({metrics_series} 'up' series)."
                        )
                    else:
                        status_label = "Degraded"
                        diag = (
                            f"Prometheus reachable at {self.base_url}, but {targets_down}/{len(simplified_targets)} targets are DOWN "
                            f"(config_loaded={config_loaded})."
                        )

                    return {
                        "connected": True,
                        "url": self.configured_url,
                        "resolved_url": self.base_url,
                        "status": status_label,
                        "config_loaded": config_loaded,
                        "targets_total": len(simplified_targets),
                        "targets_up": targets_up,
                        "targets_down": targets_down,
                        "targets": simplified_targets,
                        "metrics_series": metrics_series,
                        "diagnostic": diag
                    }
                except Exception as e:
                    last_err = str(e)
                    if attempt + 1 < retries:
                        await asyncio.sleep(0.5 * (attempt + 1))

        return {
            "connected": False,
            "url": self.configured_url,
            "resolved_url": self.base_url,
            "status": "Disconnected",
            "config_loaded": False,
            "targets_total": 0,
            "targets_up": 0,
            "targets_down": 0,
            "targets": [],
            "error": last_err,
            "diagnostic": f"Cannot reach Prometheus at {self.base_url} (configured: {self.configured_url}): {last_err}"
        }

    async def get_system_metrics(self, skip_health_check: bool = False) -> Dict[str, Any]:
        """
        Gathers comprehensive telemetry across host and containers concurrently.
        Queries CPU, Memory, Disk, Network, and application metrics.
        """
        import asyncio
        if not skip_health_check:
            health = await self.check_health()
            if not health.get("connected"):
                return {}

        queries = {
            "host_cpu_utilization": "100 - (avg(irate(node_cpu_seconds_total{mode='idle'}[1m])) * 100)",
            "host_memory_utilization": "(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100",
            "host_disk_utilization": "(1 - (node_filesystem_free_bytes{mountpoint='/'} / node_filesystem_size_bytes{mountpoint='/'})) * 100",
            "container_cpu": "sum(rate(container_cpu_usage_seconds_total[1m])) by (name)",
            "container_memory": "sum(container_memory_working_set_bytes) by (name)",
            "http_error_rate": "sum(rate(http_requests_total{status=~'5..'}[1m])) / sum(rate(http_requests_total[1m])) * 100",
            "http_latency_p95": "histogram_quantile(0.95, sum(rate(http_request_duration_seconds_bucket[1m])) by (le))"
        }

        keys = list(queries.keys())
        responses = await asyncio.gather(*(self.query(queries[k]) for k in keys))
        return {k: resp.get("result", []) for k, resp in zip(keys, responses)}
