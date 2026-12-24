"""
RIO Node Agent — Lightweight Cross-Platform Distributed Infrastructure Collector.
Supports Windows 10/11/Server and Linux (Ubuntu/Debian).
Collects strictly infrastructure/process telemetry (no keystrokes, browser history, or user data).
"""
import argparse
import json
import logging
import os
import platform
import shutil
import socket
import subprocess
import time
from typing import Dict, Any, List

import httpx
import psutil

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] rio-agent: %(message)s"
)
logger = logging.getLogger("rio.node_agent")

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".rio_node.json")


class RioNodeAgent:
    def __init__(self, controller_url: str, node_token: str = None, interval_seconds: int = 10):
        self.controller_url = controller_url.rstrip("/")
        self.node_token = node_token
        self.interval_seconds = interval_seconds
        self.hostname = socket.gethostname()
        self.os_platform = f"{platform.system()} {platform.release()}"
        try:
            self.ip_address = socket.gethostbyname(self.hostname)
        except Exception:
            self.ip_address = "127.0.0.1"

        self._prev_net = psutil.net_io_counters()
        self._prev_net_ts = time.time()
        psutil.cpu_percent(interval=None)

    def load_saved_token(self) -> bool:
        if os.path.exists(CONFIG_FILE):
            try:
                with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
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
                "hostname": self.hostname,
                "controller_url": self.controller_url,
                "node_token": token
            }, f, indent=2)
        try:
            os.chmod(CONFIG_FILE, 0o600)
        except Exception:
            pass

    def register(self, username: str, password: str) -> str:
        """Authenticate as admin/operator and register this node with the central RIO Controller."""
        with httpx.Client(timeout=10.0) as client:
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
                    "os_platform": self.os_platform,
                    "ip_address": self.ip_address,
                    "node_type": "remote_node",
                    "agent_version": "2.0.0"
                }
            )
            reg_resp.raise_for_status()
            data = reg_resp.json()
            self.node_token = data["node_token"]
            self.save_token(data["node_id"], self.node_token)
            logger.info(f"Node '{self.hostname}' registered cleanly (id={data['node_id']}).")
            return self.node_token

    def collect_payload(self) -> Dict[str, Any]:
        """Collect real OS CPU, Memory, Disk, Network, Processes, and Services."""
        cpu_pct = round(psutil.cpu_percent(interval=None), 2)
        mem = psutil.virtual_memory()
        disk_path = "C:\\" if platform.system() == "Windows" else "/"
        disk = psutil.disk_usage(disk_path)

        now = time.time()
        net = psutil.net_io_counters()
        dt = max(0.1, now - self._prev_net_ts)
        net_kbps = round((((net.bytes_recv - self._prev_net.bytes_recv) + (net.bytes_sent - self._prev_net.bytes_sent)) / 1024.0) / dt, 2)
        self._prev_net = net
        self._prev_net_ts = now

        cpu_count = max(1, psutil.cpu_count(logical=True) or 1)
        procs: List[Dict[str, Any]] = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_info", "memory_percent", "status", "create_time", "num_threads"]):
            try:
                info = proc.info
                if not info.get("name") or info.get("pid") == 0:
                    continue
                mem_mb = round((info["memory_info"].rss / (1024 * 1024)), 2) if info.get("memory_info") else 0.0
                procs.append({
                    "node_name": self.hostname,
                    "pid": info["pid"],
                    "process_name": info["name"],
                    "cpu_percent": round(min(100.0, float(info.get("cpu_percent") or 0.0) / cpu_count), 2),
                    "memory_mb": mem_mb,
                    "memory_percent": round(float(info.get("memory_percent") or 0.0), 2),
                    "status": info.get("status", "running"),
                    "uptime_seconds": round(max(0.0, now - (info.get("create_time") or now)), 1),
                    "num_threads": int(info.get("num_threads") or 1)
                })
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue

        procs.sort(key=lambda x: (x["memory_mb"], x["cpu_percent"]), reverse=True)

        services = []
        if platform.system() == "Linux" and shutil.which("systemctl"):
            try:
                res = subprocess.run(
                    ["systemctl", "list-units", "--type=service", "--all", "--no-pager", "--no-legend", "--plain"],
                    capture_output=True, text=True, timeout=4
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

        return {
            "cpu_pct": cpu_pct,
            "memory_pct": round(mem.percent, 2),
            "disk_pct": round(disk.percent, 2),
            "net_kbps": max(0.0, net_kbps),
            "process_count": len(psutil.pids()),
            "cpu_cores": cpu_count,
            "memory_total_gb": round(mem.total / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "processes": procs[:25],
            "services": services
        }

    def push_once(self) -> bool:
        if not self.node_token:
            raise RuntimeError("Node token is missing. Run with --register or --token first.")
        payload = self.collect_payload()
        with httpx.Client(timeout=10.0) as client:
            resp = client.post(
                f"{self.controller_url}/api/nodes/telemetry",
                headers={"X-Node-Token": self.node_token},
                json=payload
            )
            resp.raise_for_status()
            logger.info(
                f"Pushed telemetry ({self.hostname}): CPU={payload['cpu_pct']}%, "
                f"Mem={payload['memory_pct']}%, Disk={payload['disk_pct']}% -> {resp.json()}"
            )
            return True

    def run_forever(self):
        backoff = self.interval_seconds
        logger.info(f"Starting RIO Node Agent on '{self.hostname}' -> {self.controller_url} (interval={self.interval_seconds}s)")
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
    parser = argparse.ArgumentParser(description="RIO / NEXUS AI Cross-Platform Node Agent")
    parser.add_argument("--controller", default="http://127.0.0.1:8000", help="Central RIO Controller URL")
    parser.add_argument("--token", default=None, help="Pre-issued X-Node-Token")
    parser.add_argument("--register", action="store_true", help="Register node with controller before starting")
    parser.add_argument("--username", default="admin", help="Controller admin/operator username for registration")
    parser.add_argument("--password", default="nexus_admin_2026", help="Controller password for registration")
    parser.add_argument("--interval", type=int, default=10, help="Collection interval in seconds")
    parser.add_argument("--once", action="store_true", help="Collect and push one sample then exit")
    args = parser.parse_args()

    agent = RioNodeAgent(
        controller_url=args.controller,
        node_token=args.token,
        interval_seconds=args.interval
    )

    if args.register or (not agent.node_token and not agent.load_saved_token()):
        agent.register(args.username, args.password)

    if args.once:
        agent.push_once()
    else:
        agent.run_forever()


if __name__ == "__main__":
    main()
