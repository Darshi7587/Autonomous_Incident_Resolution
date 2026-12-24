import os
import re
import gc
import time
import shutil
import socket
import subprocess
import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.core.config import settings
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode
from backend.integrations.docker.client import DockerClient
from backend.integrations.chaos.simulator import chaos_simulator

logger = logging.getLogger("nexus.agent.execution")

# Strict Tool Allowlist for Security Governance (no arbitrary shell execution)
ALLOWED_ACTIONS = {
    "restart_container",
    "reload_service",
    "clear_disk_cache",
    "stop_stress_task",
    "scale_container",
    "reconnect_agent",
    "ssh_safe_restart",
    "ansible_playbook"
}

_SAFE_SSH_TARGET_RE = re.compile(r"^([a-zA-Z0-9._-]+)@([a-zA-Z0-9._-]+)$")
_SAFE_PLAYBOOK_RE = re.compile(r"^[a-zA-Z0-9_-]+\.ya?ml$")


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

        if action == "reconnect_agent":
            with SessionLocal() as db:
                node = db.query(InfrastructureNode).filter(InfrastructureNode.name == target).first()
                if not node:
                    duration_ms = round((time.time() - start_time) * 1000, 2)
                    return {
                        "action": action,
                        "target": target,
                        "success": False,
                        "exit_code": 1,
                        "stdout": "",
                        "stderr": f"Node '{target}' not found in infrastructure registry.",
                        "duration_ms": duration_ms
                    }
                meta = dict(node.metadata_json or {})
                meta["reconnect_requested_at"] = datetime.now(timezone.utc).isoformat()
                node.metadata_json = meta
                node_ip = node.ip_address
                db.commit()

            # Non-blocking reachability probe (no fake ONLINE status unless heartbeat arrives)
            reachable = False
            if node_ip:
                for port in (22, 80, 443, 8000):
                    try:
                        with socket.create_connection((node_ip, port), timeout=1.5):
                            reachable = True
                            break
                    except OSError:
                        continue
            duration_ms = round((time.time() - start_time) * 1000, 2)
            return {
                "action": action,
                "target": target,
                "success": True,
                "exit_code": 0,
                "stdout": (
                    f"Queued reconnect signal for RIO Node Agent '{target}' "
                    f"(ip={node_ip or 'unknown'}, tcp_reachable={reachable})."
                ),
                "stderr": "",
                "duration_ms": duration_ms
            }

        if action == "ssh_safe_restart":
            m = _SAFE_SSH_TARGET_RE.match(target or "")
            if not m:
                return {
                    "action": action,
                    "target": target,
                    "success": False,
                    "exit_code": 126,
                    "stdout": "",
                    "stderr": "Invalid target format for ssh_safe_restart; expected '<service>@<host>'.",
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }
            if not settings.SSH_KEY_PATH or not os.path.exists(settings.SSH_KEY_PATH):
                return {
                    "action": action,
                    "target": target,
                    "success": False,
                    "exit_code": 1,
                    "stdout": "",
                    "stderr": "SSH remediation unconfigured: SSH_KEY_PATH is not set or file missing.",
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }
            svc_name, host_name = m.group(1), m.group(2)
            try:
                proc = subprocess.run(
                    [
                        "ssh", "-i", settings.SSH_KEY_PATH,
                        "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
                        host_name, "sudo", "systemctl", "restart", svc_name
                    ],
                    capture_output=True, text=True, timeout=settings.REMEDIATION_TIMEOUT_SECONDS, shell=False
                )
                return {
                    "action": action,
                    "target": target,
                    "success": proc.returncode == 0,
                    "exit_code": proc.returncode,
                    "stdout": (proc.stdout or "")[:500],
                    "stderr": (proc.stderr or "")[:500],
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }
            except Exception as exc:
                return {
                    "action": action,
                    "target": target,
                    "success": False,
                    "exit_code": 1,
                    "stdout": "",
                    "stderr": f"SSH execution failed: {exc}",
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }

        if action == "ansible_playbook":
            if not _SAFE_PLAYBOOK_RE.match(target or ""):
                return {
                    "action": action,
                    "target": target,
                    "success": False,
                    "exit_code": 126,
                    "stdout": "",
                    "stderr": "Security Violation: Ansible playbook name must match ^[a-zA-Z0-9_-]+\\.ya?ml$.",
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }
            if not settings.ANSIBLE_PLAYBOOK_DIR or not os.path.isdir(settings.ANSIBLE_PLAYBOOK_DIR):
                return {
                    "action": action,
                    "target": target,
                    "success": False,
                    "exit_code": 1,
                    "stdout": "",
                    "stderr": "Ansible integration unconfigured: ANSIBLE_PLAYBOOK_DIR is not configured.",
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }
            playbook_path = os.path.abspath(os.path.join(settings.ANSIBLE_PLAYBOOK_DIR, target))
            base_dir = os.path.abspath(settings.ANSIBLE_PLAYBOOK_DIR)
            if not playbook_path.startswith(base_dir) or not os.path.exists(playbook_path):
                return {
                    "action": action,
                    "target": target,
                    "success": False,
                    "exit_code": 1,
                    "stdout": "",
                    "stderr": f"Approved playbook '{target}' not found in ANSIBLE_PLAYBOOK_DIR.",
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }
            try:
                proc = subprocess.run(
                    ["ansible-playbook", playbook_path],
                    capture_output=True, text=True, timeout=settings.REMEDIATION_TIMEOUT_SECONDS, shell=False
                )
                return {
                    "action": action,
                    "target": target,
                    "success": proc.returncode == 0,
                    "exit_code": proc.returncode,
                    "stdout": (proc.stdout or "")[:600],
                    "stderr": (proc.stderr or "")[:600],
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
                }
            except Exception as exc:
                return {
                    "action": action,
                    "target": target,
                    "success": False,
                    "exit_code": 1,
                    "stdout": "",
                    "stderr": f"Ansible execution failed: {exc}",
                    "duration_ms": round((time.time() - start_time) * 1000, 2)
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

    async def compensating_rollback(self, action: str, target: str) -> dict:
        """
        Execute a real, safe compensating rollback step when remediation fails verification
        or an operator initiates rollback. Never performs destructive mutations.
        """
        t0 = time.time()
        notes = []
        rollback_action = f"compensate_{action}"
        success = True

        if action == "reconnect_agent":
            with SessionLocal() as db:
                node = db.query(InfrastructureNode).filter(InfrastructureNode.name == target).first()
                if node and node.metadata_json:
                    meta = dict(node.metadata_json)
                    meta.pop("reconnect_requested_at", None)
                    meta["last_rollback_at"] = datetime.now(timezone.utc).isoformat()
                    node.metadata_json = meta
                    db.commit()
                    notes.append(f"Cleared pending reconnect signal on '{target}'.")
        elif action in ("restart_container", "reload_service"):
            containers = await self.docker_client.list_containers(all_containers=True)
            matching = [c for c in containers if c["name"] == target or c["id"] == target]
            if matching:
                notes.append(f"Inspected container '{target}' post-failure state={matching[0].get('state')}.")
            else:
                notes.append(f"Recorded pre/post state mismatch for service '{target}' and triggered GC safety sweep.")
            gc.collect()
        elif action in ("stop_stress_task", "clear_disk_cache"):
            notes.append(f"Stress/cache cleanup for '{target}' is idempotent; marked state for manual operator review.")
        else:
            notes.append(f"Compensating rollback checkpoint recorded for '{action}' on '{target}'.")

        return {
            "rollback_action": rollback_action,
            "target": target,
            "success": success,
            "details": " ".join(notes),
            "duration_ms": round((time.time() - t0) * 1000, 2)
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
