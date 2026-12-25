import asyncio
import json
import logging
import shutil
from typing import Dict, Any, List, Optional
from datetime import datetime, timezone

logger = logging.getLogger("nexus.integrations.docker")


class DockerClient:
    """
    Asynchronous Docker Engine API client.
    Uses the official Docker SDK for Python when available, and falls back to
    strictly parameterized Docker CLI subprocess commands if the Python SDK is absent.
    """
    def __init__(self, base_url: Optional[str] = None):
        import time as _t
        self._time = _t
        self.base_url = base_url
        self._client = None
        self._cli_path = shutil.which("docker")
        self._last_ping_ok: Optional[bool] = None
        self._last_ping_ts: float = 0.0
        self._ping_lock: Optional[asyncio.Lock] = None
        self._containers_cache: Optional[List[Dict[str, Any]]] = None
        self._containers_cache_ts: float = 0.0
        self._init_client()

    def _init_client(self):
        try:
            import docker
            if self.base_url:
                self._client = docker.DockerClient(base_url=self.base_url, timeout=2)
            else:
                self._client = docker.from_env(timeout=2)
        except Exception as e:
            logger.debug(f"Docker Python SDK unavailable ({e}); CLI fallback available: {bool(self._cli_path)}")
            self._client = None

    async def _run_cli(self, *args: str, timeout: int = 3) -> Dict[str, Any]:
        """Run a parameterized docker CLI command without shell expansion and kill on timeout."""
        if not self._cli_path:
            return {"ok": False, "stdout": "", "stderr": "docker CLI not found"}
        import subprocess
        def _sync_exec():
            return subprocess.run(
                [self._cli_path, *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False
            )
        try:
            proc = await asyncio.to_thread(_sync_exec)
            return {
                "ok": proc.returncode == 0,
                "code": proc.returncode,
                "stdout": (proc.stdout or "").strip(),
                "stderr": (proc.stderr or "").strip()
            }
        except subprocess.TimeoutExpired:
            logger.debug(f"Docker CLI timed out after {timeout}s for args={args}")
            return {"ok": False, "code": -1, "stdout": "", "stderr": f"docker CLI timed out after {timeout}s"}
        except Exception as e:
            return {"ok": False, "code": -1, "stdout": "", "stderr": str(e)}

    async def ping(self) -> bool:
        """Check if Docker Daemon is running and responsive (single-flight + 20s cache)."""
        now = self._time.time()
        if self._last_ping_ok is not None and (now - self._last_ping_ts) < 20.0:
            return self._last_ping_ok
        if self._ping_lock is None:
            self._ping_lock = asyncio.Lock()
        async with self._ping_lock:
            now = self._time.time()
            if self._last_ping_ok is not None and (now - self._last_ping_ts) < 20.0:
                return self._last_ping_ok
            ok = False
            if self._client is not None:
                try:
                    ok = bool(await asyncio.wait_for(asyncio.to_thread(self._client.ping), timeout=2.0))
                except Exception:
                    ok = False
            if not ok:
                res = await self._run_cli("info", "--format", "{{.ServerVersion}}", timeout=2)
                ok = bool(res["ok"] and res["stdout"])
            self._last_ping_ok = ok
            self._last_ping_ts = self._time.time()
            return ok

    async def list_containers(self, all_containers: bool = True) -> List[Dict[str, Any]]:
        """Discover connected containers and their live status (8s cache avoids CLI stampede)."""
        now = self._time.time()
        if self._containers_cache is not None and (now - self._containers_cache_ts) < 8.0:
            return self._containers_cache
        if not await self.ping():
            self._containers_cache = []
            self._containers_cache_ts = now
            return []
        if self._client is not None:
            loop = asyncio.get_running_loop()
            try:
                containers = await loop.run_in_executor(
                    None, lambda: self._client.containers.list(all=all_containers)
                )
                discovered = []
                for c in containers:
                    discovered.append({
                        "id": c.id[:12],
                        "name": c.name,
                        "image": c.image.tags[0] if c.image.tags else c.image.short_id,
                        "status": c.status,
                        "state": c.attrs.get("State", {}).get("Status", "unknown"),
                        "created": c.attrs.get("Created"),
                        "restart_count": c.attrs.get("RestartCount", 0),
                        "ports": c.attrs.get("NetworkSettings", {}).get("Ports", {}),
                        "health": c.attrs.get("State", {}).get("Health", {}).get("Status", "none")
                    })
                self._containers_cache = discovered
                self._containers_cache_ts = self._time.time()
                return discovered
            except Exception as e:
                logger.debug(f"Docker SDK list_containers failed: {e}")

        # CLI fallback
        args = ["ps", "--format", "{{json .}}"]
        if all_containers:
            args.insert(1, "-a")
        res = await self._run_cli(*args, timeout=3)
        if not res["ok"] or not res["stdout"]:
            self._containers_cache = []
            self._containers_cache_ts = self._time.time()
            return []

        discovered = []
        for line in res["stdout"].splitlines():
            try:
                item = json.loads(line)
                discovered.append({
                    "id": item.get("ID", "")[:12],
                    "name": item.get("Names", ""),
                    "image": item.get("Image", ""),
                    "status": item.get("Status", "").lower(),
                    "state": item.get("State", "unknown"),
                    "created": item.get("CreatedAt"),
                    "restart_count": 0,
                    "ports": {item.get("Ports", ""): []} if item.get("Ports") else {},
                    "health": "none"
                })
            except Exception:
                continue
        self._containers_cache = discovered
        self._containers_cache_ts = self._time.time()
        return discovered

    async def get_container_stats(self, container_name_or_id: str) -> Dict[str, Any]:
        """Fetch real instantaneous CPU and memory metrics for a container."""
        if self._client is not None:
            loop = asyncio.get_running_loop()
            try:
                container = await loop.run_in_executor(
                    None, lambda: self._client.containers.get(container_name_or_id)
                )
                raw_stats = await loop.run_in_executor(
                    None, lambda: container.stats(stream=False)
                )
                cpu_delta = raw_stats.get("cpu_stats", {}).get("cpu_usage", {}).get("total_usage", 0) - \
                            raw_stats.get("precpu_stats", {}).get("cpu_usage", {}).get("total_usage", 0)
                system_delta = raw_stats.get("cpu_stats", {}).get("system_cpu_usage", 0) - \
                               raw_stats.get("precpu_stats", {}).get("system_cpu_usage", 0)
                online_cpus = raw_stats.get("cpu_stats", {}).get("online_cpus", 1) or 1
                cpu_percent = 0.0
                if system_delta > 0 and cpu_delta > 0:
                    cpu_percent = (cpu_delta / system_delta) * online_cpus * 100.0

                mem_usage = raw_stats.get("memory_stats", {}).get("usage", 0)
                mem_limit = raw_stats.get("memory_stats", {}).get("limit", 1) or 1
                mem_percent = (mem_usage / mem_limit) * 100.0

                return {
                    "container_id": container.id[:12],
                    "container_name": container.name,
                    "status": container.status,
                    "cpu_percent": round(cpu_percent, 2),
                    "memory_usage_mb": round(mem_usage / (1024 * 1024), 2),
                    "memory_limit_mb": round(mem_limit / (1024 * 1024), 2),
                    "memory_percent": round(mem_percent, 2),
                }
            except Exception as e:
                logger.debug(f"Docker SDK stats failed for {container_name_or_id}: {e}")

        res = await self._run_cli("stats", "--no-stream", "--format", "{{json .}}", container_name_or_id, timeout=8)
        if not res["ok"] or not res["stdout"]:
            return {"error": res["stderr"] or "Docker daemon offline or container not found", "container": container_name_or_id}
        try:
            item = json.loads(res["stdout"].splitlines()[0])
            cpu_str = str(item.get("CPUPerc", "0%")).replace("%", "").strip()
            mem_str = str(item.get("MemPerc", "0%")).replace("%", "").strip()
            return {
                "container_id": item.get("ID", container_name_or_id)[:12],
                "container_name": item.get("Name", container_name_or_id),
                "status": "running",
                "cpu_percent": float(cpu_str or 0.0),
                "memory_percent": float(mem_str or 0.0),
                "memory_usage_raw": item.get("MemUsage", "")
            }
        except Exception as e:
            return {"error": str(e), "container": container_name_or_id}

    async def get_container_logs(self, container_name_or_id: str, tail: int = 100) -> str:
        """Fetch real stderr/stdout logs from a container."""
        if self._client is not None:
            loop = asyncio.get_running_loop()
            try:
                container = await loop.run_in_executor(
                    None, lambda: self._client.containers.get(container_name_or_id)
                )
                logs = await loop.run_in_executor(
                    None, lambda: container.logs(tail=tail).decode("utf-8", errors="replace")
                )
                return logs
            except Exception as e:
                logger.debug(f"Docker SDK logs failed: {e}")

        res = await self._run_cli("logs", "--tail", str(tail), container_name_or_id, timeout=8)
        if res["ok"]:
            return res["stdout"] or res["stderr"]
        return f"Docker logs unavailable: {res['stderr']}"

    async def restart_container(self, container_name_or_id: str, timeout: int = 10) -> Dict[str, Any]:
        """Safely restart a real container as part of remediation."""
        if self._client is not None:
            loop = asyncio.get_running_loop()
            try:
                container = await loop.run_in_executor(
                    None, lambda: self._client.containers.get(container_name_or_id)
                )
                await loop.run_in_executor(
                    None, lambda: container.restart(timeout=timeout)
                )
                return {
                    "success": True,
                    "container": container_name_or_id,
                    "status": container.status,
                    "action": "restart",
                    "timestamp": datetime.now(timezone.utc).isoformat()
                }
            except Exception as e:
                logger.debug(f"Docker SDK restart failed: {e}")

        res = await self._run_cli("restart", "-t", str(timeout), container_name_or_id, timeout=timeout + 10)
        return {
            "success": res["ok"],
            "container": container_name_or_id,
            "action": "restart",
            "error": None if res["ok"] else (res["stderr"] or "Failed to restart container"),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
