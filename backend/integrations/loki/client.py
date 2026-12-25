import asyncio
import httpx
import logging
import time
import uuid
from typing import Dict, Any, List, Optional
from backend.core.config import settings, resolve_integration_url

logger = logging.getLogger("nexus.integrations.loki")


class LokiClient:
    """
    Asynchronous client for Grafana Loki HTTP Push and LogQL APIs.
    Enables log pattern search, test log ingestion verification, and timestamp correlation.
    """
    def __init__(self, base_url: Optional[str] = None, timeout: int = 10):
        raw_url = base_url if base_url is not None else settings.LOKI_URL
        self.configured_url = (raw_url or "").strip().rstrip("/")
        self.base_url = resolve_integration_url(self.configured_url, "nexus-loki", 3100)
        self.timeout = timeout

    async def query_range(
        self,
        query: str,
        start_ns: Optional[int] = None,
        end_ns: Optional[int] = None,
        limit: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Execute a LogQL range query.
        Timestamps in nanoseconds. Defaults to last 1 hour if unspecified.
        """
        if not self.base_url:
            return []
        url = f"{self.base_url}/loki/api/v1/query_range"
        now_ns = int(time.time() * 1e9)
        start = start_ns or (now_ns - 3600 * int(1e9))
        end = end_ns or now_ns

        params = {
            "query": query,
            "start": str(start),
            "end": str(end),
            "limit": str(limit),
            "direction": "BACKWARD"
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url, params=params)
                response.raise_for_status()
                data = response.json()
                if data.get("status") == "success":
                    streams = data.get("data", {}).get("result", [])
                    extracted_logs = []
                    for stream in streams:
                        labels = stream.get("stream", {})
                        values = stream.get("values", [])
                        for val in values:
                            if len(val) >= 2:
                                extracted_logs.append({
                                    "timestamp_ns": int(val[0]),
                                    "line": val[1],
                                    "labels": labels
                                })
                    return extracted_logs
                return []
            except Exception as e:
                logger.error(f"Error executing Loki query ({query}): {e}")
                return []

    async def push_log(
        self,
        message: str,
        labels: Optional[Dict[str, str]] = None,
        timestamp_ns: Optional[int] = None
    ) -> Dict[str, Any]:
        """Push a structured log entry directly to Loki's HTTP Push API."""
        if not self.base_url:
            return {"pushed": False, "error": "Loki URL not configured"}
        ts_ns = timestamp_ns or time.time_ns()
        stream_labels = labels or {"job": "rio_backend", "service": "nexus-ai"}
        payload = {
            "streams": [
                {
                    "stream": stream_labels,
                    "values": [[str(ts_ns), message]]
                }
            ]
        }
        async with httpx.AsyncClient(timeout=min(float(self.timeout), 4.0)) as client:
            try:
                resp = await client.post(f"{self.base_url}/loki/api/v1/push", json=payload)
                if resp.status_code in (200, 204):
                    return {"pushed": True, "timestamp_ns": ts_ns, "labels": stream_labels}
                return {"pushed": False, "status_code": resp.status_code, "error": resp.text}
            except Exception as e:
                return {"pushed": False, "error": str(e)}

    async def verify_log_ingestion(self) -> Dict[str, Any]:
        """
        End-to-end verification: check readiness, push a unique timestamped log entry,
        and query it back via LogQL to confirm real log ingestion and indexing.
        """
        health = await self.check_health()
        if not health.get("connected"):
            return {"verified": False, "stage": "readiness", **health}

        token = uuid.uuid4().hex[:12]
        test_msg = f"RIO_LOKI_SELFCHECK_VERIFIED token={token}"
        ts_ns = time.time_ns()
        push_res = await self.push_log(
            message=test_msg,
            labels={"job": "rio_selfcheck", "service": "nexus-ai"},
            timestamp_ns=ts_ns
        )
        if not push_res.get("pushed"):
            return {"verified": False, "stage": "push", **push_res}

        retrieved = []
        for _ in range(4):
            await asyncio.sleep(0.35)
            retrieved = await self.query_range(
                query='{job="rio_selfcheck"} |= "' + token + '"',
                start_ns=ts_ns - int(60e9),
                end_ns=time.time_ns() + int(10e9),
                limit=10
            )
            if any(token in r.get("line", "") for r in retrieved):
                return {
                    "verified": True,
                    "url": self.base_url,
                    "token": token,
                    "pushed_timestamp_ns": ts_ns,
                    "retrieved_count": len(retrieved),
                    "sample_line": retrieved[0]["line"],
                    "diagnostic": f"Successfully pushed and queried back test log token={token} via Loki."
                }

        return {
            "verified": False,
            "stage": "query_roundtrip",
            "url": self.base_url,
            "token": token,
            "diagnostic": "Log pushed (HTTP 204), but not yet returned by query_range within timeout."
        }

    async def search_errors(self, service: Optional[str] = None, container: Optional[str] = None, window_seconds: int = 3600) -> List[Dict[str, Any]]:
        """Specialized search for error and exception logs."""
        health = await self.check_health()
        if not health.get("connected"):
            return []

        query_parts = []
        if container:
            query_parts.append(f'container=~".*{container}.*"')
        elif service:
            query_parts.append(f'service=~".*{service}.*"')

        selector = f"{{{','.join(query_parts)}}}" if query_parts else '{job=~".+"}'
        logql = f'{selector} |~ "(?i)(error|exception|fail|panic|fatal|timeout|refused)"'

        now_ns = int(time.time() * 1e9)
        start_ns = now_ns - window_seconds * int(1e9)
        return await self.query_range(logql, start_ns=start_ns, end_ns=now_ns, limit=200)

    async def check_health(self, retries: int = 1) -> Dict[str, Any]:
        """Verify Loki server readiness and query labels endpoint."""
        if not self.base_url or self.base_url.lower() == "not configured":
            return {
                "connected": False,
                "url": self.configured_url,
                "resolved_url": "",
                "status": "Configuration missing",
                "labels": [],
                "diagnostic": "LOKI_URL is empty or not configured."
            }

        last_err = None
        for attempt in range(max(1, retries)):
            async with httpx.AsyncClient(timeout=min(float(self.timeout), 4.0)) as client:
                try:
                    response, labels_resp = await asyncio.gather(
                        client.get(f"{self.base_url}/ready"),
                        client.get(f"{self.base_url}/loki/api/v1/labels"),
                        return_exceptions=True
                    )
                    if isinstance(response, Exception):
                        raise response
                    if response.status_code in (401, 403):
                        return {
                            "connected": False,
                            "url": self.configured_url,
                            "resolved_url": self.base_url,
                            "status": "Authentication failed",
                            "diagnostic": f"Loki returned HTTP {response.status_code}."
                        }
                    if response.status_code != 200:
                        return {
                            "connected": False,
                            "url": self.configured_url,
                            "resolved_url": self.base_url,
                            "status": "Degraded",
                            "diagnostic": f"Loki /ready returned HTTP {response.status_code} ({response.text.strip()})."
                        }

                    labels_list = []
                    if not isinstance(labels_resp, Exception) and labels_resp.status_code == 200:
                        labels_list = labels_resp.json().get("data", [])

                    return {
                        "connected": True,
                        "url": self.configured_url,
                        "resolved_url": self.base_url,
                        "status": "Connected",
                        "labels": labels_list,
                        "diagnostic": f"Loki ready at {self.base_url}; {len(labels_list)} indexed label(s) available."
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
            "labels": [],
            "error": last_err,
            "diagnostic": f"Cannot reach Loki at {self.base_url} (configured: {self.configured_url}): {last_err}"
        }
