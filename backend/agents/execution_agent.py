import os
import gc
import time
import shutil
import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.integrations.docker.client import DockerClient
from backend.integrations.chaos.simulator import chaos_simulator

logger = logging.getLogger("nexus.agent.execution")

# Strict Tool Allowlist for Security Governance (no arbitrary shell execution)
ALLOWED_ACTIONS = {
    "restart_container",
    "reload_service",
    "clear_disk_cache",
    "stop_stress_task",
    "scale_container"
}


class AutonomousExecutionAgent:
    """Agent 12: Autonomous Execution Agent"""
    def __init__(self, docker_client: DockerClient):
        self.docker_client = docker_client
        self.agent_id = "agent-12"
        self.name = "Autonomous Execution Agent"

    async def execute_action(self, action: str, target: str) -> dict:
        """Execute a strictly allowlisted remediation action against real infrastructure."""
        if action not in ALLOWED_ACTIONS:
            return {
                "action": action,
                "target": target,
                "success": False,
                "exit_code": 126,
                "stdout": "",
                "stderr": f"Security Violation: Action '{action}' is not in ALLOWED_ACTIONS.",
                "duration_ms": 0.0
            }

        start_time = time.time()

        if action == "restart_container":
            res = await self.docker_client.restart_container(target)
            duration_ms = round((time.time() - start_time) * 1000, 2)
            return {
                "action": action,
                "target": target,
                "success": bool(res.get("success", False)),
                "exit_code": 0 if res.get("success") else 1,
                "stdout": f"Docker container '{target}' restarted cleanly." if res.get("success") else "",
                "stderr": res.get("error") or "",
                "duration_ms": duration_ms
            }

        if action == "stop_stress_task":
            stop_res = chaos_simulator.stop_all_active_stress()
            collected = gc.collect()
            duration_ms = round((time.time() - start_time) * 1000, 2)
            return {
                "action": action,
                "target": target,
                "success": True,
                "exit_code": 0,
                "stdout": (
                    f"Terminated {stop_res['count']} active stress loop(s)/buffer(s) "
                    f"(scenarios={stop_res['stopped_scenarios']}, freed_buffers={stop_res['released_buffers']}); "
                    f"GC reclaimed {collected} objects."
                ),
                "stderr": "",
                "duration_ms": duration_ms
            }

        if action == "clear_disk_cache":
            cache_dir = os.path.abspath("./data/cache")
            os.makedirs(cache_dir, exist_ok=True)
            removed_files = 0
            freed_bytes = 0
            for root, dirs, files in os.walk(cache_dir):
                for fname in files:
                    fpath = os.path.join(root, fname)
                    try:
                        freed_bytes += os.path.getsize(fpath)
                        os.remove(fpath)
                        removed_files += 1
                    except Exception:
                        pass
            duration_ms = round((time.time() - start_time) * 1000, 2)
            return {
                "action": action,
                "target": target,
                "success": True,
                "exit_code": 0,
                "stdout": f"Purged {removed_files} cache file(s) from '{cache_dir}', freeing {freed_bytes} bytes.",
                "stderr": "",
                "duration_ms": duration_ms
            }

        if action == "reload_service":
            # Stop any runaway internal stress loops, run full GC, and restart container if target is a Docker container
            stop_res = chaos_simulator.stop_all_active_stress()
            reclaimed = gc.collect()
            containers = await self.docker_client.list_containers(all_containers=True)
            matching = [c for c in containers if c["name"] == target or c["id"] == target]
            docker_msg = ""
            if matching:
                r = await self.docker_client.restart_container(target)
                if not r.get("success"):
                    duration_ms = round((time.time() - start_time) * 1000, 2)
                    return {
                        "action": action,
                        "target": target,
                        "success": False,
                        "exit_code": 1,
                        "stdout": "",
                        "stderr": r.get("error") or "Container restart failed during reload_service.",
                        "duration_ms": duration_ms
                    }
                docker_msg = f" Restarted container '{target}'."

            duration_ms = round((time.time() - start_time) * 1000, 2)
            return {
                "action": action,
                "target": target,
                "success": True,
                "exit_code": 0,
                "stdout": (
                    f"Reloaded service runtime for '{target}'. "
                    f"Stopped {stop_res['count']} stress tasks; GC reclaimed {reclaimed} objects.{docker_msg}"
                ),
                "stderr": "",
                "duration_ms": duration_ms
            }

        # scale_container (guarded inspection)
        duration_ms = round((time.time() - start_time) * 1000, 2)
        return {
            "action": action,
            "target": target,
            "success": False,
            "exit_code": 1,
            "stdout": "",
            "stderr": "Container scaling requires an active Swarm/Kubernetes orchestrator.",
            "duration_ms": duration_ms
        }

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Evaluating execution gate and dispatching allowlisted action...")
        plan = state.get("proposed_plan")

        if not plan:
            state["errors"].append("Execution aborted: No remediation plan found.")
            return state

        if state.get("requires_approval") and not state.get("is_approved"):
            logger.warning(f"[{self.name}] Execution halted: Action requires human operator approval.")
            state["agent_logs"].append({
                "agent_id": self.agent_id,
                "agent": self.name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "HALTED_AWAITING_APPROVAL",
                "tool_calls": ["approval_gate.verify"],
                "summary": "Plan requires manual operator approval before execution."
            })
            return state

        action = plan.get("action")
        target = plan.get("target")
        result = await self.execute_action(action, target)

        state["execution_result"] = result
        state["status"] = "VERIFYING" if result.get("success") else "FAILED"
        if not result.get("success") and result.get("stderr"):
            state["errors"].append(result["stderr"])

        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "ACTION_EXECUTED",
            "tool_calls": [f"allowlist.{action}"],
            "summary": f"Executed '{action}' on '{target}' in {result.get('duration_ms')}ms (success={result.get('success')})."
        })
        return state
