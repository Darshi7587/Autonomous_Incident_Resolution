import time
import asyncio
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.integrations.chaos")


class ChaosSimulator:
    """
    Controlled Chaos & Anomaly Stress Generator for testing real
    statistical anomaly detection, Isolation Forest, and autonomous remediation/recovery.
    Active stress loops can be cleanly terminated by Agent 12 (Autonomous Execution Agent).
    """
    def __init__(self):
        self.active_scenarios: Dict[str, Dict[str, Any]] = {}
        self._cancel_flags: Dict[str, bool] = {}
        self._memory_buffers: Dict[str, bytearray] = {}

    async def inject_cpu_stress(self, duration_seconds: int = 15, intensity: float = 0.85) -> Dict[str, Any]:
        """Generate real measurable CPU load without crashing the host."""
        scenario_id = f"cpu-stress-{int(time.time())}"
        self._cancel_flags[scenario_id] = False
        self.active_scenarios[scenario_id] = {
            "type": "CPU_SATURATION",
            "status": "RUNNING",
            "started_at": time.time()
        }
        logger.warning(f"[CHAOS] Started real CPU stress scenario {scenario_id} for {duration_seconds}s")

        t_end = time.time() + duration_seconds
        try:
            while time.time() < t_end and not self._cancel_flags.get(scenario_id, False):
                _ = [x ** 2 for x in range(int(8000 * intensity))]
                await asyncio.sleep(0.002)
        finally:
            status = "STOPPED_BY_REMEDIATION" if self._cancel_flags.get(scenario_id) else "COMPLETED"
            self.active_scenarios[scenario_id]["status"] = status
            logger.info(f"[CHAOS] CPU stress scenario {scenario_id} ended with status={status}")

        return {
            "scenario_id": scenario_id,
            "type": "CPU_SATURATION",
            "duration_seconds": duration_seconds,
            "status": self.active_scenarios[scenario_id]["status"]
        }

    async def inject_memory_leak(self, target_mb: int = 64, duration_seconds: int = 15) -> Dict[str, Any]:
        """Allocate a real memory buffer for duration_seconds unless remediated early."""
        scenario_id = f"mem-leak-{int(time.time())}"
        self._cancel_flags[scenario_id] = False
        self.active_scenarios[scenario_id] = {
            "type": "MEMORY_LEAK_BURST",
            "status": "RUNNING",
            "allocated_mb": target_mb,
            "started_at": time.time()
        }
        logger.warning(f"[CHAOS] Allocated {target_mb}MB memory pressure buffer ({scenario_id})")

        self._memory_buffers[scenario_id] = bytearray(target_mb * 1024 * 1024)
        t_end = time.time() + duration_seconds
        try:
            while time.time() < t_end and not self._cancel_flags.get(scenario_id, False):
                await asyncio.sleep(0.25)
        finally:
            self._memory_buffers.pop(scenario_id, None)
            status = "RELEASED_BY_REMEDIATION" if self._cancel_flags.get(scenario_id) else "COMPLETED_AND_RELEASED"
            self.active_scenarios[scenario_id]["status"] = status
            logger.info(f"[CHAOS] Memory buffer {scenario_id} released ({status})")

        return {
            "scenario_id": scenario_id,
            "type": "MEMORY_LEAK_BURST",
            "allocated_mb": target_mb,
            "status": status
        }

    def stop_all_active_stress(self) -> Dict[str, Any]:
        """Terminate all active chaos stress tasks and release held buffers."""
        stopped = []
        for sid, info in list(self.active_scenarios.items()):
            if info.get("status") == "RUNNING":
                self._cancel_flags[sid] = True
                stopped.append(sid)
        released_mem = list(self._memory_buffers.keys())
        self._memory_buffers.clear()
        return {
            "stopped_scenarios": stopped,
            "released_buffers": released_mem,
            "count": len(stopped) + len(released_mem)
        }

    def get_supported_scenarios(self) -> Dict[str, str]:
        return {
            "cpu_saturation": "Generate real CPU compute load to trigger dynamic baseline & Isolation Forest anomaly",
            "memory_leak": "Allocate real memory buffer to trigger working-set memory anomaly",
            "database_timeout": "Simulate query execution latency and connection pool contention",
            "endpoint_error_burst": "Simulate HTTP 500 response spikes on monitored API telemetry",
            "cascading_failure": "Trigger multi-service dependency correlation across connected nodes"
        }


chaos_simulator = ChaosSimulator()
