import os
import time
import socket
import platform
import logging
import threading
import psutil
from collections import deque
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from backend.core.telemetry import live_telemetry_store
from backend.integrations.prometheus.client import PrometheusClient
from backend.integrations.docker.client import DockerClient
from backend.integrations.blackbox.prober import BlackboxProber

logger = logging.getLogger("nexus.monitoring.collector")


class RealTelemetryCollector:
    """
    Collects genuine real-time host, container, Prometheus, and application metrics.
    Maintains a rolling time-series ring buffer of real observed samples.
    """
    def __init__(self, history_maxlen: int = 120):
        self._lock = threading.Lock()
        self.history: deque = deque(maxlen=history_maxlen)
        self.prom_client = PrometheusClient()
        self.docker_client = DockerClient()
        self.blackbox_prober = BlackboxProber()

        self._prev_net = psutil.net_io_counters()
        self._prev_net_ts = time.time()
        self._cached_prom_connected = False
        self._cached_prom_ts = 0.0
        self._cached_prom_metrics: Dict[str, Any] = {}
        self._cached_prom_metrics_ts = 0.0
        self._cached_top_procs: List[Dict[str, Any]] = []
        self._cached_top_procs_ts = 0.0
        # Prime psutil cpu_percent so first reading isn't 0.0
        psutil.cpu_percent(interval=None)

    def get_host_identity(self) -> Dict[str, Any]:
        hostname = socket.gethostname()
        try:
            ip_address = socket.gethostbyname(hostname)
        except Exception:
            ip_address = "127.0.0.1"
        mem = psutil.virtual_memory()
        disk_path = "C:\\" if platform.system() == "Windows" else "/"
        disk = psutil.disk_usage(disk_path)
        return {
            "hostname": hostname,
            "ip_address": ip_address,
            "os": f"{platform.system()} {platform.release()}",
            "architecture": platform.machine(),
            "cpu_cores": psutil.cpu_count(logical=True),
            "memory_total_gb": round(mem.total / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "python_version": platform.python_version()
        }

    def collect_host_metrics(self) -> Dict[str, Any]:
        """Collect live OS CPU, Memory, Disk, Network I/O, and Process counts via psutil."""
        cpu_pct = round(psutil.cpu_percent(interval=None), 2)
        mem = psutil.virtual_memory()
        disk_path = "C:\\" if platform.system() == "Windows" else "/"
        disk = psutil.disk_usage(disk_path)

        now = time.time()
        net = psutil.net_io_counters()
        dt = max(0.1, now - self._prev_net_ts)
        rx_kbps = round(((net.bytes_recv - self._prev_net.bytes_recv) / 1024.0) / dt, 2)
        tx_kbps = round(((net.bytes_sent - self._prev_net.bytes_sent) / 1024.0) / dt, 2)
        self._prev_net = net
        self._prev_net_ts = now

        # Top processes: reuse process_monitor cache when populated to avoid duplicate 350-proc psutil scans
        if now - self._cached_top_procs_ts > 12.0 or not self._cached_top_procs:
            try:
                from backend.monitoring.process_monitor import process_monitor
                cached_list = process_monitor.latest_processes.get(process_monitor.host_name)
                if cached_list:
                    sorted_cached = sorted(cached_list, key=lambda x: (x.get("memory_percent") or 0.0), reverse=True)
                    self._cached_top_procs = [
                        {
                            "pid": p["pid"],
                            "name": p["process_name"],
                            "cpu_percent": round(p.get("cpu_percent") or 0.0, 2),
                            "memory_percent": round(p.get("memory_percent") or 0.0, 2)
                        }
                        for p in sorted_cached[:8]
                    ]
                    self._cached_top_procs_ts = now
                else:
                    procs = []
                    for p in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
                        info = p.info
                        if info.get("name"):
                            procs.append(info)
                    procs.sort(key=lambda x: (x.get("memory_percent") or 0.0), reverse=True)
                    self._cached_top_procs = [
                        {
                            "pid": p["pid"],
                            "name": p["name"],
                            "cpu_percent": round(p.get("cpu_percent") or 0.0, 2),
                            "memory_percent": round(p.get("memory_percent") or 0.0, 2)
                        }
                        for p in procs[:8]
                    ]
                    self._cached_top_procs_ts = now
            except Exception:
                pass
        top_processes = self._cached_top_procs

        return {
            "cpu": cpu_pct,
            "memory": round(mem.percent, 2),
            "memory_used_gb": round(mem.used / (1024 ** 3), 2),
            "memory_total_gb": round(mem.total / (1024 ** 3), 2),
            "disk": round(disk.percent, 2),
            "disk_free_gb": round(disk.free / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "net_rx_kbps": max(0.0, rx_kbps),
            "net_tx_kbps": max(0.0, tx_kbps),
            "net_total_kbps": round(max(0.0, rx_kbps) + max(0.0, tx_kbps), 2),
            "process_count": len(psutil.pids()),
            "top_processes": top_processes
        }

    async def collect_snapshot(self) -> Dict[str, Any]:
        """
        Collect a unified real telemetry snapshot from host (psutil), Prometheus (when live),
        and OpenTelemetry request metrics. Appends sample to real history buffer.
        """
        import asyncio
        host_metrics = await asyncio.to_thread(self.collect_host_metrics)
        app_metrics = live_telemetry_store.get_snapshot(window_seconds=60)

        # Check Prometheus for live PromQL metrics (cache reachability 15s to prevent repeated timeouts when offline)
        now_ts = time.time()
        if now_ts - self._cached_prom_ts > 15.0:
            prom_health = await PrometheusClient(timeout=1.2).check_health(lightweight=True)
            self._cached_prom_connected = prom_health.get("connected", False)
            self._cached_prom_ts = now_ts
        prom_connected = self._cached_prom_connected
        prom_cpu = None
        prom_mem = None
        prom_err = None
        prom_lat = None

        if prom_connected:
            if now_ts - self._cached_prom_metrics_ts > 15.0:
                self._cached_prom_metrics = await self.prom_client.get_system_metrics(skip_health_check=True)
                self._cached_prom_metrics_ts = now_ts
            sys_m = self._cached_prom_metrics
            prom_cpu = self._extract_scalar(sys_m.get("host_cpu_utilization"))
            prom_mem = self._extract_scalar(sys_m.get("host_memory_utilization"))
            prom_err = self._extract_scalar(sys_m.get("http_error_rate"))
            prom_lat = self._extract_scalar(sys_m.get("http_latency_p95"))

        now_dt = datetime.now(timezone.utc)
        cpu_val = round(prom_cpu, 2) if prom_cpu is not None else host_metrics["cpu"]
        mem_val = round(prom_mem, 2) if prom_mem is not None else host_metrics["memory"]
        err_val = round(prom_err, 2) if prom_err is not None else app_metrics["error_rate_pct"]
        lat_val = round(prom_lat * 1000.0, 2) if prom_lat is not None else app_metrics["latency_p95_ms"]

        sample = {
            "timestamp": now_dt.isoformat(),
            "time": now_dt.strftime("%H:%M:%S"),
            "cpu": cpu_val,
            "memory": mem_val,
            "disk": host_metrics["disk"],
            "net_rate_kbps": host_metrics["net_total_kbps"],
            "request_rate_rps": app_metrics["request_rate_rps"],
            "error_rate_pct": err_val,
            "latency": lat_val,
            "latency_median_ms": app_metrics["latency_median_ms"],
            "source": "Prometheus+Host" if prom_connected else "HostOS+OTel",
            "host_details": host_metrics,
            "app_details": app_metrics
        }

        with self._lock:
            self.history.append(sample)

        return sample

    def get_history(self, limit: int = 60) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self.history)[-limit:]

    @staticmethod
    def _extract_scalar(prom_result: Any) -> Optional[float]:
        if isinstance(prom_result, list) and prom_result:
            val = prom_result[0].get("value")
            if isinstance(val, list) and len(val) >= 2:
                try:
                    num = float(val[1])
                    if num == num:  # filter NaN
                        return num
                except (ValueError, TypeError):
                    return None
        return None


telemetry_collector = RealTelemetryCollector(history_maxlen=180)
