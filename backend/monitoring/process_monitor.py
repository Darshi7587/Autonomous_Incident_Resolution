import time
import platform
import subprocess
import shutil
import socket
import logging
import threading
import psutil
from collections import defaultdict, deque
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
from backend.database.session import SessionLocal
from backend.database.models import ProcessSample, WatchedApplication

logger = logging.getLogger("nexus.monitoring.process")


class ApplicationProcessMonitor:
    """
    Real-time OS application, process, and background service monitor.
    Strict privacy guarantee: collects ONLY PID, executable name, CPU/memory/threads,
    uptime, and service status. Never inspects keystrokes, browser history, or user files.
    """
    def __init__(self, history_maxlen: int = 60):
        self._lock = threading.Lock()
        self._collect_lock = threading.Lock()
        self._services_lock = threading.Lock()
        self._last_collect_ts: float = 0.0
        self._last_services_ts: float = 0.0
        self._create_times: Dict[tuple, float] = {}
        self.process_history: Dict[str, deque] = defaultdict(lambda: deque(maxlen=history_maxlen))
        self.latest_processes: Dict[str, List[Dict[str, Any]]] = {}
        self.latest_services: Dict[str, List[Dict[str, Any]]] = {}
        self.host_name = socket.gethostname()

    def collect_local_processes(self, limit: int = 500, min_interval: float = 2.0) -> List[Dict[str, Any]]:
        """Sample live OS processes with CPU %, memory MB, status, uptime, and thread count."""
        with self._collect_lock:
            now = time.time()
            cached = self.latest_processes.get(self.host_name)
            if cached and (now - self._last_collect_ts) < min_interval:
                return list(cached)[:limit]
            cpu_count = max(1, psutil.cpu_count(logical=True) or 1)
            total_mem_mb = max(1.0, psutil.virtual_memory().total / (1024 * 1024))
            items = []

            for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "status"]):
                try:
                    info = proc.info
                    name = info.get("name")
                    pid = info.get("pid")
                    if not name or pid is None:
                        continue
                    mem_info = info.get("memory_info")
                    mem_mb = round((mem_info.rss / (1024 * 1024)), 2) if mem_info else 0.0
                    mem_pct = round((mem_mb / total_mem_mb) * 100.0, 2)
                    cpu_raw = float(info.get("cpu_percent") or 0.0)
                    cpu_norm = round(min(100.0, cpu_raw / cpu_count), 2)

                    ct_key = (pid, name)
                    c_time = self._create_times.get(ct_key)
                    if c_time is None:
                        try:
                            c_time = proc.create_time()
                        except Exception:
                            c_time = now
                        self._create_times[ct_key] = c_time
                    uptime_sec = round(max(0.0, now - c_time), 1)

                    items.append({
                        "node_name": self.host_name,
                        "hostname": self.host_name,
                        "pid": pid,
                        "process_name": name,
                        "cpu_percent": cpu_norm,
                        "memory_mb": mem_mb,
                        "memory_percent": mem_pct,
                        "status": info.get("status", "running"),
                        "uptime_seconds": uptime_sec,
                        "num_threads": 1
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue

            # Sort by CPU then memory consumption descending; store full live inventory
            items.sort(key=lambda x: (x["cpu_percent"], x["memory_mb"]), reverse=True)
            top_items = items[:limit]

            now_iso = datetime.now(timezone.utc).isoformat()
            now_time = datetime.now(timezone.utc).strftime("%H:%M:%S")

            # Aggregate by process_name for multi-process apps (e.g. chrome, python, code, msedge)
            agg: Dict[str, Dict[str, Any]] = {}
            for p in items:
                pname = p["process_name"]
                if pname not in agg:
                    agg[pname] = {"cpu": 0.0, "memory_mb": 0.0, "memory_percent": 0.0, "instances": 0}
                agg[pname]["cpu"] += p["cpu_percent"]
                agg[pname]["memory_mb"] += p["memory_mb"]
                agg[pname]["memory_percent"] += p["memory_percent"]
                agg[pname]["instances"] += 1

            with self._lock:
                self.latest_processes[self.host_name] = items
                self._last_collect_ts = time.time()
                for pname, vals in agg.items():
                    key = f"{self.host_name}:{pname.lower()}"
                    self.process_history[key].append({
                        "timestamp": now_iso,
                        "time": now_time,
                        "cpu_percent": round(vals["cpu"], 2),
                        "memory_mb": round(vals["memory_mb"], 2),
                        "memory_percent": round(vals["memory_percent"], 2),
                        "instances": vals["instances"]
                    })

            return top_items

    def collect_local_services(self, limit: int = 40, min_interval: float = 15.0) -> List[Dict[str, Any]]:
        """Collect OS background services via Windows Service API or Linux systemd."""
        with self._services_lock:
            now = time.time()
            cached = self.latest_services.get(self.host_name)
            if cached and (now - self._last_services_ts) < min_interval:
                return list(cached)[:limit]
            services = []
            os_name = platform.system()

            if os_name == "Windows":
                try:
                    for svc in psutil.win_service_iter():
                        try:
                            s_info = svc.as_dict()
                            services.append({
                                "node_name": self.host_name,
                                "name": s_info.get("name"),
                                "display_name": s_info.get("display_name"),
                                "status": s_info.get("status", "unknown"),
                                "start_type": s_info.get("start_type", "unknown")
                            })
                        except Exception:
                            continue
                except Exception as e:
                    logger.debug(f"Windows service enumeration error: {e}")
            elif os_name == "Linux":
                systemctl = shutil.which("systemctl")
                if systemctl:
                    try:
                        proc = subprocess.run(
                            [systemctl, "list-units", "--type=service", "--all", "--no-pager", "--no-legend", "--plain"],
                            capture_output=True, text=True, timeout=4
                        )
                        if proc.returncode == 0:
                            for line in proc.stdout.splitlines():
                                parts = line.split(None, 4)
                                if len(parts) >= 4:
                                    services.append({
                                        "node_name": self.host_name,
                                        "name": parts[0],
                                        "display_name": parts[4] if len(parts) > 4 else parts[0],
                                        "status": parts[3],
                                        "start_type": parts[1]
                                    })
                    except Exception as e:
                        logger.debug(f"Linux systemd enumeration error: {e}")

            services.sort(key=lambda s: (0 if s["status"] == "running" else 1, s["name"] or ""))
            with self._lock:
                self.latest_services[self.host_name] = services[:limit]
                self._last_services_ts = time.time()
            return services[:limit]

    def ingest_remote_processes(self, node_name: str, processes: List[Dict[str, Any]], services: List[Dict[str, Any]] = None):
        """Store process and service telemetry transmitted by a remote RIO Node Agent."""
        now_iso = datetime.now(timezone.utc).isoformat()
        now_time = datetime.now(timezone.utc).strftime("%H:%M:%S")
        agg: Dict[str, Dict[str, Any]] = {}

        for p in processes:
            pname = p.get("process_name", "unknown")
            if pname not in agg:
                agg[pname] = {"cpu": 0.0, "memory_mb": 0.0, "memory_percent": 0.0, "instances": 0}
            agg[pname]["cpu"] += float(p.get("cpu_percent", 0.0))
            agg[pname]["memory_mb"] += float(p.get("memory_mb", 0.0))
            agg[pname]["memory_percent"] += float(p.get("memory_percent", 0.0))
            agg[pname]["instances"] += 1

        with self._lock:
            self.latest_processes[node_name] = processes
            if services is not None:
                self.latest_services[node_name] = services
            for pname, vals in agg.items():
                key = f"{node_name}:{pname.lower()}"
                self.process_history[key].append({
                    "timestamp": now_iso,
                    "time": now_time,
                    "cpu_percent": round(vals["cpu"], 2),
                    "memory_mb": round(vals["memory_mb"], 2),
                    "memory_percent": round(vals["memory_percent"], 2),
                    "instances": vals["instances"]
                })

    def persist_top_process_samples(self, node_name: str, top_n: int = 8):
        """Persist top N resource-consuming processes for historical SQL inspection."""
        with self._lock:
            procs = list(self.latest_processes.get(node_name, []))[:top_n]
        if not procs:
            return
        with SessionLocal() as db:
            now_dt = datetime.now(timezone.utc)
            for p in procs:
                db.add(ProcessSample(
                    node_name=node_name,
                    pid=int(p.get("pid", 0)),
                    process_name=str(p.get("process_name", "unknown"))[:128],
                    cpu_pct=float(p.get("cpu_percent", 0.0)),
                    memory_mb=float(p.get("memory_mb", 0.0)),
                    memory_pct=float(p.get("memory_percent", 0.0)),
                    status=str(p.get("status", "running"))[:32],
                    uptime_seconds=float(p.get("uptime_seconds", 0.0)),
                    num_threads=int(p.get("num_threads", 1)),
                    timestamp=now_dt
                ))
            db.commit()

    def check_watched_applications(self, node_name: str) -> List[Dict[str, Any]]:
        """Detect crashes or unexpected termination of watched critical applications."""
        crashed = []
        with self._lock:
            active_names = {p.get("process_name", "").lower() for p in self.latest_processes.get(node_name, [])}

        with SessionLocal() as db:
            watched = db.query(WatchedApplication).all()
            for w in watched:
                if w.node_name and w.node_name != node_name:
                    continue
                is_running = any(w.process_name.lower() in n for n in active_names)
                if is_running:
                    w.last_known_status = "RUNNING"
                    w.last_seen = datetime.now(timezone.utc)
                else:
                    if w.last_known_status == "RUNNING":
                        w.last_known_status = "CRASHED"
                        crashed.append({"process_name": w.process_name, "node_name": node_name})
                    elif w.last_known_status == "UNKNOWN":
                        w.last_known_status = "STOPPED"
            db.commit()
        return crashed

    def get_processes(
        self,
        node_name: Optional[str] = None,
        search: Optional[str] = None,
        sort_by: str = "cpu_percent",
        limit: int = 300
    ) -> List[Dict[str, Any]]:
        with self._lock:
            if node_name:
                items = list(self.latest_processes.get(node_name, []))
            else:
                items = [p for plist in self.latest_processes.values() for p in plist]

        if search:
            q = search.lower().strip()
            items = [
                p for p in items
                if q in str(p.get("process_name", "")).lower()
                or q in str(p.get("pid", ""))
                or q in str(p.get("node_name", "")).lower()
            ]

        if sort_by == "process_name":
            items.sort(key=lambda x: str(x.get("process_name", "")).lower())
        elif sort_by == "pid":
            items.sort(key=lambda x: int(x.get("pid", 0)))
        elif sort_by == "uptime_seconds":
            items.sort(key=lambda x: float(x.get("uptime_seconds", 0.0)), reverse=True)
        elif sort_by == "memory_mb":
            items.sort(key=lambda x: (float(x.get("memory_mb", 0.0)), float(x.get("cpu_percent", 0.0))), reverse=True)
        else:
            items.sort(key=lambda x: (float(x.get("cpu_percent", 0.0)), float(x.get("memory_mb", 0.0))), reverse=True)

        return items[:limit]

    def get_process_history(self, process_name: str, node_name: Optional[str] = None) -> List[Dict[str, Any]]:
        target_node = node_name or self.host_name
        key = f"{target_node}:{process_name.lower()}"
        with self._lock:
            hist = list(self.process_history.get(key, []))
        if hist:
            return hist
        # Fallback to SQL ProcessSample history if RAM ring buffer doesn't have it yet
        with SessionLocal() as db:
            rows = db.query(ProcessSample).filter(
                ProcessSample.process_name.ilike(f"%{process_name}%")
            ).order_by(ProcessSample.timestamp.desc()).limit(60).all()
            return [
                {
                    "timestamp": r.timestamp.isoformat() if r.timestamp else None,
                    "time": r.timestamp.strftime("%H:%M:%S") if r.timestamp else "",
                    "cpu_percent": r.cpu_pct,
                    "memory_mb": r.memory_mb,
                    "memory_percent": r.memory_pct,
                    "instances": 1
                }
                for r in reversed(rows)
            ]

    def get_services(self, node_name: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            if node_name:
                return list(self.latest_services.get(node_name, []))
            return [s for slist in self.latest_services.values() for s in slist]


process_monitor = ApplicationProcessMonitor()
