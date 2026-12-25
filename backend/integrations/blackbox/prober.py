import ssl
import socket
import time
import asyncio
import logging
from datetime import datetime, timezone
from urllib.parse import urlparse
from typing import Dict, Any, Optional
import httpx
from backend.core.config import settings

logger = logging.getLogger("nexus.integrations.blackbox")


class BlackboxProber:
    """
    Real synthetic endpoint & network prober (HTTP, DNS, SSL/TLS, and Blackbox Exporter).
    """
    def __init__(self, exporter_url: Optional[str] = None):
        self.exporter_url = (exporter_url or settings.BLACKBOX_EXPORTER_URL).rstrip("/")

    async def check_exporter_health(self) -> Dict[str, Any]:
        """Verify if Prometheus Blackbox Exporter daemon is reachable."""
        async with httpx.AsyncClient(timeout=2.5) as client:
            try:
                resp = await client.get(f"{self.exporter_url}/health")
                return {
                    "connected": resp.status_code == 200,
                    "url": self.exporter_url,
                    "status": "UP" if resp.status_code == 200 else "DOWN"
                }
            except Exception as e:
                return {
                    "connected": False,
                    "url": self.exporter_url,
                    "status": "STANDBY",
                    "note": str(e)
                }

    async def probe_http(self, url: str, timeout: float = 5.0) -> Dict[str, Any]:
        """
        Execute a real HTTP probe measuring availability, latency, DNS resolution,
        and SSL/TLS certificate expiration days remaining.
        """
        parsed = urlparse(url)
        hostname = parsed.hostname or "localhost"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)

        # 1. DNS Resolution Check (off event loop)
        dns_resolved = False
        resolved_ip = None
        try:
            resolved_ip = await asyncio.to_thread(socket.gethostbyname, hostname)
            dns_resolved = True
        except Exception as e:
            logger.debug(f"DNS lookup failed for {hostname}: {e}")

        # 2. SSL Certificate Expiry Check (off event loop)
        def _check_ssl_days():
            ctx = ssl.create_default_context()
            with socket.create_connection((hostname, port), timeout=2.5) as sock:
                with ctx.wrap_socket(sock, server_hostname=hostname) as ssock:
                    cert = ssock.getpeercert()
                    not_after = cert.get("notAfter")
                    if not_after:
                        expiry_dt = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                        return (expiry_dt - datetime.now(timezone.utc)).days
            return None

        ssl_days_remaining = None
        if parsed.scheme == "https" and dns_resolved:
            try:
                ssl_days_remaining = await asyncio.to_thread(_check_ssl_days)
            except Exception as e:
                logger.debug(f"SSL inspection skipped/failed for {hostname}: {e}")

        # 3. HTTP Request Probe
        start = time.time()
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
                resp = await client.get(url)
                latency_ms = round((time.time() - start) * 1000.0, 2)
                is_healthy = 200 <= resp.status_code < 400
                return {
                    "url": url,
                    "status_code": resp.status_code,
                    "latency_ms": latency_ms,
                    "dns_resolved": dns_resolved,
                    "resolved_ip": resolved_ip,
                    "ssl_days_remaining": ssl_days_remaining,
                    "is_healthy": is_healthy,
                    "error_message": None if is_healthy else f"HTTP {resp.status_code}",
                    "checked_at": datetime.now(timezone.utc).isoformat()
                }
        except Exception as e:
            latency_ms = round((time.time() - start) * 1000.0, 2)
            err_str = str(e)
            is_tls_err = "CERTIFICATE_VERIFY_FAILED" in err_str or "SSL" in err_str.upper()
            return {
                "url": url,
                "status_code": None,
                "latency_ms": latency_ms,
                "dns_resolved": dns_resolved,
                "resolved_ip": resolved_ip,
                "ssl_days_remaining": ssl_days_remaining,
                "tls_verified": False if is_tls_err else None,
                "is_healthy": False,
                "error_message": f"TLS Certificate Verification Failed ({err_str[:140]})" if is_tls_err else err_str[:180],
                "checked_at": datetime.now(timezone.utc).isoformat()
            }
