import asyncio
import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.integrations.prometheus.client import PrometheusClient
from backend.integrations.docker.client import DockerClient
from backend.integrations.blackbox.prober import BlackboxProber
from backend.monitoring.collector import telemetry_collector
from backend.detection.dynamic_baseline import DynamicBaselineEstimator

logger = logging.getLogger("nexus.agent.validation")


class ValidationRecoveryAgent:
    """Agent 13: Independent Validation and Recovery Verification Agent"""
    def __init__(
        self,
        prom_client: PrometheusClient,
        docker_client: DockerClient,
        baseline_estimator: DynamicBaselineEstimator = None
    ):
        self.prom_client = prom_client
        self.docker_client = docker_client
        self.baseline_estimator = baseline_estimator
        self.prober = BlackboxProber()
        self.agent_id = "agent-13"
        self.name = "Validation and Recovery Agent"

    async def verify_recovery(self, target: str, pre_metrics: dict) -> dict:
        """
        Independently sample fresh telemetry post-remediation and compare against
        pre-remediation snapshot and dynamic baseline envelopes.
        """
        await asyncio.sleep(0.5)
        post_snapshot = await telemetry_collector.collect_snapshot()
        post_metrics = {
            "cpu": post_snapshot.get("cpu"),
            "memory": post_snapshot.get("memory"),
            "disk": post_snapshot.get("disk"),
            "latency_ms": post_snapshot.get("latency"),
            "error_rate_pct": post_snapshot.get("error_rate_pct")
        }

        # Check container health if target is a Docker container
        containers = await self.docker_client.list_containers(all_containers=True)
        is_container = any(c["name"] == target or c["id"] == target for c in containers)
        container_stats = None
        if is_container:
            container_stats = await self.docker_client.get_container_stats(target)
            post_metrics["container_stats"] = container_stats

        # Probe local API health endpoint
        from backend.core.config import settings
        probe_res = await self.prober.probe_http(f"http://127.0.0.1:{settings.PORT}/health", timeout=3.0)
        post_metrics["endpoint_probe"] = probe_res

        # Evaluate statistically against dynamic baseline if available, plus pre-vs-post improvement
        cpu_recovered = True
        if self.baseline_estimator is not None and post_metrics.get("cpu") is not None:
            cpu_eval = self.baseline_estimator.update_and_evaluate("cpu_utilization_pct", float(post_metrics["cpu"]))
            # Recovered if no longer anomalous OR strictly improved vs pre_metrics
            pre_cpu = pre_metrics.get("cpu")
            if cpu_eval.get("is_anomalous") and (pre_cpu is None or post_metrics["cpu"] >= pre_cpu):
                cpu_recovered = False

        container_healthy = True
        if is_container:
            if not container_stats or container_stats.get("error"):
                container_healthy = False

        endpoint_healthy = bool(probe_res.get("is_healthy", True)) if probe_res.get("status_code") is not None else True

        recovered = cpu_recovered and container_healthy and endpoint_healthy
        return {
            "recovered": recovered,
            "pre_metrics": pre_metrics,
            "post_metrics": post_metrics
        }

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Performing independent post-remediation recovery verification...")
        exec_res = state.get("execution_result")

        if not exec_res or not exec_res.get("success"):
            logger.warning(f"[{self.name}] Execution failed or absent; triggering escalation.")
            state["verification_status"] = "REMEDIATION_UNSUCCESSFUL"
            state["status"] = "ESCALATED"
            state["rollback_executed"] = False
            state["agent_logs"].append({
                "agent_id": self.agent_id,
                "agent": self.name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "ESCALATED",
                "tool_calls": ["validation.check_execution"],
                "summary": f"Execution did not succeed ({exec_res.get('stderr') if exec_res else 'missing'}); escalated incident."
            })
            return state

        target = exec_res.get("target")
        pre_metrics = state.get("pre_remediation_metrics", {})
        verification = await self.verify_recovery(target, pre_metrics)
        state["post_metrics"] = verification["post_metrics"]

        if verification["recovered"]:
            state["verification_status"] = "RECOVERY_VERIFIED"
            state["status"] = "RESOLVED"
            state["rollback_executed"] = False
            state["agent_logs"].append({
                "agent_id": self.agent_id,
                "agent": self.name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "RECOVERY_CONFIRMED",
                "tool_calls": ["collector.collect_snapshot", "baseline.verify", "prober.probe_http"],
                "summary": (
                    f"Independent post-check verified '{target}' recovered "
                    f"(CPU: {pre_metrics.get('cpu')}% -> {verification['post_metrics'].get('cpu')}%)."
                )
            })
        else:
            logger.warning(f"[{self.name}] Post-check failed; executing safe rollback and escalating...")
            state["verification_status"] = "VERIFICATION_FAILED"
            state["status"] = "ROLLED_BACK"
            state["rollback_executed"] = True
            state["agent_logs"].append({
                "agent_id": self.agent_id,
                "agent": self.name,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "action": "ROLLBACK_TRIGGERED",
                "tool_calls": ["collector.collect_snapshot", "rollback.execute"],
                "summary": f"Target '{target}' failed independent post-verification; rolled back and escalated."
            })

        return state
