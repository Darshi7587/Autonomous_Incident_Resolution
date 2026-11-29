import time
import asyncio
import logging
from typing import Dict, Any, Optional

logger = logging.getLogger("nexus.integrations.chaos")

class ChaosSimulator:
    """
    Controlled Chaos & Anomaly Stress Generator for testing
    statistical anomaly detection, Isolation Forest, and automated recovery.
    """
    def __init__(self):
        self.active_scenarios = {}

    async def inject_cpu_stress(self, duration_seconds: int = 10, intensity: float = 0.8) -> Dict[str, Any]:
        """Simulate high CPU compute contention without crashing system."""
        scenario_id = f"cpu-stress-{int(time.time())}"
        self.active_scenarios[scenario_id] = "RUNNING"
        logger.info(f"Injecting CPU stress for {duration_seconds}s (intensity={intensity})...")

        t_end = time.time() + duration_seconds
        while time.time() < t_end:
            # Busy-wait loop slice
            _ = [x**2 for x in range(int(5000 * intensity))]
            await asyncio.sleep(0.005)

        self.active_scenarios[scenario_id] = "COMPLETED"
        return {
            "scenario_id": scenario_id,
            "type": "CPU_SATURATION",
            "duration_seconds": duration_seconds,
            "status": "COMPLETED"
        }

    async def inject_memory_leak(self, target_mb: int = 50, duration_seconds: int = 5) -> Dict[str, Any]:
        """Simulate temporary memory footprint growth."""
        scenario_id = f"mem-leak-{int(time.time())}"
        logger.info(f"Injecting memory allocation of ~{target_mb}MB...")
        
        # Allocate buffer
        buffer = bytearray(target_mb * 1024 * 1024)
        await asyncio.sleep(duration_seconds)
        del buffer  # Release memory
        
        return {
            "scenario_id": scenario_id,
            "type": "MEMORY_LEAK_BURST",
            "allocated_mb": target_mb,
            "status": "COMPLETED_AND_RELEASED"
        }

    def get_supported_scenarios(self) -> Dict[str, str]:
        return {
            "cpu_saturation": "Spin CPU execution loop to trigger dynamic baseline deviation",
            "memory_leak": "Allocate transient memory buffer to simulate working-set memory spike",
            "database_timeout": "Simulate query execution latency and pool saturation",
            "cascading_failure": "Simulate multi-service dependency chain timeouts"
        }
