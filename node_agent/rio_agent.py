"""
RIO Node Agent v2.1.0 — Lightweight Cross-Platform Distributed Infrastructure Collector.
Supports Windows (10/11/Server), Linux (Ubuntu/Debian/RHEL), and macOS.
Collects strictly infrastructure/process telemetry (zero keystrokes, browsing history, or user files).
Includes persistent machine ID, bounded offline telemetry buffering, duplicate event IDs,
remote configuration updates, and built-in self-diagnostics (--diagnose).
"""
import argparse
import hashlib
import json
import logging
import os
import platform
import shutil
import socket
import subprocess
import time
import uuid
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional

import httpx
import psutil

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] rio-agent: %(message)s"
)
logger = logging.getLogger("rio.node_agent")

AGENT_VERSION = "2.1.0"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(BASE_DIR, ".rio_node.json")
BUFFER_FILE = os.path.join(BASE_DIR, ".rio_offline_buffer.jsonl")
MAX_OFFLINE_BUFFER = 200


def _get_or_create_machine_id() -> str:
    """Derive a deterministic hardware/OS machine ID without reading private files."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if saved.get("machine_id"):
                    return saved["machine_id"]
        except Exception:
            pass
    for linux_path in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        if os.path.exists(linux_path):
            try:
                with open(linux_path, "r", encoding="utf-8") as f:
                    mid = f.read().strip()
                    if mid:
                        return f"linux-{mid[:24]}"
            except Exception:
                pass
    raw = f"{platform.system()}:{socket.gethostname()}:{uuid.getnode()}"
    return f"rio-{hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]}"


class RioNodeAgent:
    def __init__(
        self,
        controller_url: str,
        node_token: Optional[str] = None,
        interval_seconds: int = 10,
        verify_tls: bool = True
    ):
        self.controller_url = controller_url.rstrip("/")
        self.node_token = node_token
        self.interval_seconds = max(3, interval_seconds)
        self.verify_tls = verify_tls
        self.hostname = socket.gethostname()
        self.machine_id = _get_or_create_machine_id()
        self.os_platform = f"{platform.system()} {platform.release()} ({platform.version()[:40]})"
        self.started_at = time.time()
        try:
            self.ip_address = socket.gethostbyname(self.hostname)
        except Exception:
            self.ip_address = "127.0.0.1"

        self._prev_net = psutil.net_io_counters()
        self._prev_disk = psutil.disk_io_counters()
        self._prev_ts = time.time()
        self._meta_cache: Dict[tuple, Dict[str, Any]] = {}
        self._installed_apps_cache: Optional[List[str]] = None
        psutil.cpu_percent(interval=None)

    def load_saved_token(self) -> bool:
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if data.get("machine_id"):
                        self.machine_id = data["machine_id"]
                    if data.get("controller_url") == self.controller_url and data.get("node_token"):
                        self.node_token = data["node_token"]
                        return True
            except Exception as e:
                logger.warning(f"Failed loading saved node config: {e}")
        return False

    def save_token(self, node_id: str, token: str):
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "node_id": node_id,
                "machine_id": self.machine_id,
                "hostname": self.hostname,
                "controller_url": self.controller_url,
                "node_token": token,
                "agent_version": AGENT_VERSION
            }, f, indent=2)
        try:
            os.chmod(CONFIG_FILE, 0o600)
        except Exception:
            pass

    def register(self, username: str, password: str) -> str:
        """Authenticate as admin/operator and register this node with the central RIO Controller."""
        with httpx.Client(timeout=10.0, verify=self.verify_tls) as client:
            login_resp = client.post(
                f"{self.controller_url}/api/auth/login",
                json={"username": username, "password": password}
            )
            login_resp.raise_for_status()
            jwt_token = login_resp.json()["access_token"]

            reg_resp = client.post(
                f"{self.controller_url}/api/nodes/register",
                headers={"Authorization": f"Bearer {jwt_token}"},
                json={
                    "hostname": self.hostname,
                    "machine_id": self.machine_id,
                    "os_platform": self.os_platform,
                    "ip_address": self.ip_address,
                    "node_type": "remote_node",
                    "agent_version": AGENT_VERSION
                }
            )
            reg_resp.raise_for_status()
            data = reg_resp.json()
            self.node_token = data["node_token"]
            self.save_token(data["node_id"], self.node_token)
            logger.info(f"Node '{self.hostname}' (machine_id={self.machine_id}) registered cleanly (id={data['node_id']}).")
            return self.node_token

    def _collect_docker_summary(self) -> List[Dict[str, Any]]:
        docker_bin = shutil.which("docker")
        if not docker_bin:
            return []
        try:
            res = subprocess.run(
                [docker_bin, "ps", "-a", "--format", "{{json .}}"],
                capture_output=True, text=True, timeout=2, shell=False
            )
            if res.returncode != 0 or not res.stdout:
                return []
            out = []
            for line in res.stdout.splitlines()[:25]:
                item = json.loads(line)
                out.append({
                    "id": item.get("ID", "")[:12],
                    "name": item.get("Names", ""),
                    "image": item.get("Image", ""),
                    "status": item.get("Status", ""),
                    "state": item.get("State", "unknown")
                })
            return out
        except Exception:
            return []

    def _collect_installed_apps_summary(self) -> List[str]:
        if self._installed_apps_cache is not None:
            return self._installed_apps_cache
        apps: List[str] = []
        os_sys = platform.system()
        try:
            if os_sys == "Linux" and shutil.which("dpkg-query"):
                res = subprocess.run(
                    ["dpkg-query", "-W", "-f=${Package} ${Version}\n"],
                    capture_output=True, text=True, timeout=3, shell=False
                )
                if res.returncode == 0:
                    apps = [line.strip() for line in res.stdout.splitlines()[:60] if line.strip()]
            elif os_sys == "Windows":
                import winreg
                reg_path = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
                for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    try:
                        with winreg.OpenKey(hive, reg_path) as root_key:
                            count = min(60, winreg.QueryInfoKey(root_key)[0])
                            for i in range(count):
                                try:
                                    sub_name = winreg.EnumKey(root_key, i)
                                    with winreg.OpenKey(root_key, sub_name) as sk:
                                        disp, _ = winreg.QueryValueEx(sk, "DisplayName")
                                        if disp and str(disp) not in apps:
                                            apps.append(str(disp))
                                except OSError:
                                    continue
                    except OSError:
                        continue
        except Exception:
            pass
        self._installed_apps_cache = apps[:60]
        return self._installed_apps_cache

    def _collect_interfaces(self) -> List[Dict[str, Any]]:
        stats = psutil.net_if_stats()
        addrs = psutil.net_if_addrs()
        ifaces = []
        for nic, st in list(stats.items())[:12]:
            ipv4 = next((a.address for a in addrs.get(nic, []) if a.family == socket.AF_INET), None)
            ifaces.append({"interface": nic, "is_up": st.isup, "ipv4": ipv4, "speed_mbps": st.speed})
        return ifaces

    def collect_payload(self) -> Dict[str, Any]:
        """Collect real OS CPU, Memory, Disk + I/O, Network, Processes, Services, Docker & Agent Health."""
        cpu_pct = round(psutil.cpu_percent(interval=None), 2)
        mem = psutil.virtual_memory()
        disk_path = "C:\\" if platform.system() == "Windows" else "/"
        disk = psutil.disk_usage(disk_path)

        now = time.time()
        dt = max(0.1, now - self._prev_ts)
        net = psutil.net_io_counters()
        net_kbps = round((((net.bytes_recv - self._prev_net.bytes_recv) + (net.bytes_sent - self._prev_net.bytes_sent)) / 1024.0) / dt, 2)
        self._prev_net = net

        d_io = psutil.disk_io_counters()
        disk_r_kbps = 0.0
        disk_w_kbps = 0.0
        if d_io and self._prev_disk:
            disk_r_kbps = round(max(0.0, (d_io.read_bytes - self._prev_disk.read_bytes) / 1024.0) / dt, 2)
            disk_w_kbps = round(max(0.0, (d_io.write_bytes - self._prev_disk.write_bytes) / 1024.0) / dt, 2)
        self._prev_disk = d_io
        self._prev_ts = now

        cpu_count = max(1, psutil.cpu_count(logical=True) or 1)
        phys_cores = psutil.cpu_count(logical=False) or cpu_count
        total_mem_mb = max(1.0, mem.total / (1024 * 1024))

        procs: List[Dict[str, Any]] = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "status"]):
            try:
                info = proc.info
                pname = info.get("name")
                pid = info.get("pid")
                if not pname or pid is None:
                    continue
                mem_mb = round((info["memory_info"].rss / (1024 * 1024)), 2) if info.get("memory_info") else 0.0
                ct_key = (pid, pname)
                meta = self._meta_cache.get(ct_key)
                if meta is None:
                    ctime = now
                    ppid = None
                    exe_path = None
                    username = None
                    try:
                        ctime = proc.create_time()
                    except Exception:
                        pass
                    try:
                        ppid = proc.ppid()
                    except Exception:
                        pass
                    try:
                        exe_path = proc.exe()
                    except Exception:
                        pass
                    try:
                        username = proc.username()
                    except Exception:
                        pass
                    meta = {
                        "ctime": ctime,
                        "start_time": datetime.fromtimestamp(ctime, tz=timezone.utc).isoformat(),
                        "ppid": ppid,
                        "exe_path": exe_path,
                        "username": username
                    }
                    self._meta_cache[ct_key] = meta

                procs.append({
                    "node_name": self.hostname,
                    "hostname": self.hostname,
                    "pid": pid,
                    "ppid": meta["ppid"],
                    "process_name": pname,
                    "cpu_percent": round(min(100.0, float(info.get("cpu_percent") or 0.0) / cpu_count), 2),
                    "memory_mb": mem_mb,
                    "memory_percent": round((mem_mb / total_mem_mb) * 100.0, 2),
                    "status": info.get("status", "running"),
                    "start_time": meta["start_time"],
                    "uptime_seconds": round(max(0.0, now - meta["ctime"]), 1),
                    "exe_path": meta["exe_path"],
                    "username": meta["username"],
                    "num_threads": 1
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        procs.sort(key=lambda x: (x["cpu_percent"], x["memory_mb"]), reverse=True)

        services = []
        if platform.system() == "Linux" and shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "list-units", "--type=service", "--all", "--no-pager", "--no-legend", "--plain"],
                    capture_output=True, text=True, timeout=4, shell=False
                )
                if res.returncode == 0:
                    for line in res.stdout.splitlines()[:25]:
                        parts = line.split(None, 4)
                        if len(parts) >= 4:
                            services.append({
                                "node_name": self.hostname,
                                "name": parts[0],
                                "display_name": parts[4] if len(parts) > 4 else parts[0],
                                "status": parts[3],
                                "start_type": parts[1]
                            })
            except Exception:
                pass
        elif platform.system() == "Windows":
            try:
                for svc in list(psutil.win_service_iter())[:25]:
                    s_info = svc.as_dict()
                    services.append({
                        "node_name": self.hostname,
                        "name": s_info.get("name"),
                        "display_name": s_info.get("display_name"),
                        "status": s_info.get("status", "unknown"),
                        "start_type": s_info.get("start_type", "unknown")
                    })
            except Exception:
                pass

        self_proc = psutil.Process()
        self_mem_mb = round(self_proc.memory_info().rss / (1024 * 1024), 2)

        return {
            "event_id": uuid.uuid4().hex,
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "machine_id": self.machine_id,
            "cpu_pct": cpu_pct,
            "memory_pct": round(mem.percent, 2),
            "disk_pct": round(disk.percent, 2),
            "disk_read_kbps": disk_r_kbps,
            "disk_write_kbps": disk_w_kbps,
            "net_kbps": max(0.0, net_kbps),
            "process_count": len(psutil.pids()),
            "cpu_cores": cpu_count,
            "physical_cores": phys_cores,
            "memory_total_gb": round(mem.total / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "network_interfaces": self._collect_interfaces(),
            "docker_containers": self._collect_docker_summary(),
            "installed_apps": self._collect_installed_apps_summary(),
            "processes": procs[:60],
            "services": services,
            "agent_health": {
                "version": AGENT_VERSION,
                "agent_memory_mb": self_mem_mb,
                "agent_uptime_seconds": round(now - self.started_at, 1),
                "buffered_offline_count": self._count_buffered()
            }
        }

    def _count_buffered(self) -> int:
        if not os.path.exists(BUFFER_FILE):
            return 0
        try:
            with open(BUFFER_FILE, "r", encoding="utf-8") as f:
                return sum(1 for _ in f)
        except Exception:
            return 0

    def _buffer_offline(self, payload: Dict[str, Any]):
        existing: List[str] = []
        if os.path.exists(BUFFER_FILE):
            try:
                with open(BUFFER_FILE, "r", encoding="utf-8") as f:
                    existing = [line for line in f if line.strip()]
            except Exception:
                existing = []
        existing.append(json.dumps(payload) + "\n")
        trimmed = existing[-MAX_OFFLINE_BUFFER:]
        with open(BUFFER_FILE, "w", encoding="utf-8") as f:
            f.writelines(trimmed)
        logger.warning(f"Controller unreachable; buffered telemetry offline ({len(trimmed)} queued).")

    def _flush_offline_buffer(self, client: httpx.Client):
        if not os.path.exists(BUFFER_FILE):
            return
        try:
            with open(BUFFER_FILE, "r", encoding="utf-8") as f:
                lines = [line.strip() for line in f if line.strip()]
        except Exception:
            return
        if not lines:
            return
        remaining: List[str] = []
        flushed = 0
        for idx, line in enumerate(lines):
            try:
                payload = json.loads(line)
                resp = client.post(
                    f"{self.controller_url}/api/nodes/telemetry",
                    headers={"X-Node-Token": self.node_token},
                    json=payload
                )
                resp.raise_for_status()
                flushed += 1
            except Exception:
                remaining = lines[idx:]
                break
        if remaining:
            with open(BUFFER_FILE, "w", encoding="utf-8") as f:
                for rem in remaining:
                    f.write(rem + "\n")
        else:
            try:
                os.remove(BUFFER_FILE)
            except Exception:
                pass
        if flushed:
            logger.info(f"Flushed {flushed} offline buffered telemetry event(s) to controller.")

    def _apply_remote_config(self, resp_data: Dict[str, Any]):
        cfg = resp_data.get("config") if isinstance(resp_data, dict) else None
        if cfg and cfg.get("collection_interval_seconds"):
            new_iv = max(3, int(cfg["collection_interval_seconds"]))
            if new_iv != self.interval_seconds:
                logger.info(f"Updated collection interval from remote config: {self.interval_seconds}s -> {new_iv}s")
                self.interval_seconds = new_iv

    def push_once(self) -> bool:
        if not self.node_token:
            raise RuntimeError("Node token is missing. Run with --register or --token first.")
        payload = self.collect_payload()
        try:
            with httpx.Client(timeout=10.0, verify=self.verify_tls) as client:
                self._flush_offline_buffer(client)
                resp = client.post(
                    f"{self.controller_url}/api/nodes/telemetry",
                    headers={"X-Node-Token": self.node_token},
                    json=payload
                )
                resp.raise_for_status()
                data = resp.json()
                self._apply_remote_config(data)
                logger.info(
                    f"Pushed telemetry ({self.hostname}): CPU={payload['cpu_pct']}%, "
                    f"Mem={payload['memory_pct']}%, Disk={payload['disk_pct']}% -> {data.get('status')}"
                )
                return True
        except Exception as exc:
            self._buffer_offline(payload)
            raise exc

    def diagnose(self) -> Dict[str, Any]:
        """Run self-diagnostics across local collectors, offline buffer, and controller connectivity."""
        sample = self.collect_payload()
        ctrl_ok = False
        ctrl_err = None
        try:
            with httpx.Client(timeout=4.0, verify=self.verify_tls) as client:
                r = client.get(f"{self.controller_url}/health")
                ctrl_ok = r.status_code == 200
        except Exception as e:
            ctrl_err = str(e)
        return {
            "agent_version": AGENT_VERSION,
            "hostname": self.hostname,
            "machine_id": self.machine_id,
            "os_platform": self.os_platform,
            "token_configured": bool(self.node_token),
            "controller_url": self.controller_url,
            "controller_reachable": ctrl_ok,
            "controller_error": ctrl_err,
            "sampled_processes": len(sample["processes"]),
            "sampled_services": len(sample["services"]),
            "offline_buffer_entries": self._count_buffered()
        }

    def run_forever(self):
        backoff = self.interval_seconds
        logger.info(f"Starting RIO Node Agent v{AGENT_VERSION} on '{self.hostname}' ({self.machine_id}) -> {self.controller_url}")
        while True:
            try:
                self.push_once()
                backoff = self.interval_seconds
            except Exception as e:
                logger.warning(f"Telemetry push failed ({e}); retrying in {backoff}s...")
                time.sleep(backoff)
                backoff = min(60, backoff * 2)
                continue
            time.sleep(self.interval_seconds)


def main():
    parser = argparse.ArgumentParser(description="RIO Cross-Platform Distributed Node Agent")
    parser.add_argument("--controller", default="http://127.0.0.1:8000", help="Central RIO Controller URL")
    parser.add_argument("--token", default=None, help="Pre-issued X-Node-Token")
    parser.add_argument("--register", action="store_true", help="Register node with controller before starting")
    parser.add_argument("--username", default="admin", help="Controller admin/operator username for registration")
    parser.add_argument("--password", default="nexus_admin_2026", help="Controller password for registration")
    parser.add_argument("--interval", type=int, default=10, help="Collection interval in seconds")
    parser.add_argument("--once", action="store_true", help="Collect and push one sample then exit")
    parser.add_argument("--diagnose", action="store_true", help="Print agent self-diagnostics JSON and exit")
    parser.add_argument("--insecure", action="store_true", help="Disable TLS cert verify (only for self-signed dev labs)")
    args = parser.parse_args()

    agent = RioNodeAgent(
        controller_url=args.controller,
        node_token=args.token,
        interval_seconds=args.interval,
        verify_tls=not args.insecure
    )

    if args.diagnose:
        agent.load_saved_token()
        print(json.dumps(agent.diagnose(), indent=2))
        return

    if args.register or (not agent.node_token and not agent.load_saved_token()):
        agent.register(args.username, args.password)

    if args.once:
        agent.push_once()
    else:
        agent.run_forever()


if __name__ == "__main__":
    main()
