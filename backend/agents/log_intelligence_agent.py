import logging
import re
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.integrations.loki.client import LokiClient
from backend.integrations.docker.client import DockerClient
from backend.monitoring.log_buffer import real_log_buffer

logger = logging.getLogger("nexus.agent.logs")
ERROR_PATTERN = re.compile(r"(error|exception|fail|panic|fatal|timeout|refused|chaos|warning|critical)", re.IGNORECASE)


class LogIntelligenceAgent:
    """Agent 4: Log Intelligence Agent"""
    def __init__(self, loki_client: LokiClient, docker_client: DockerClient = None):
        self.loki_client = loki_client
        self.docker_client = docker_client or DockerClient()
        self.agent_id = "agent-4"
        self.name = "Log Intelligence Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Querying Loki, Docker logs, and runtime log buffer...")
        affected = state.get("affected_resources", [])
        primary_resource = affected[0] if affected else None

        parsed_evidence = []

        # 1. Query Grafana Loki
        loki_logs = await self.loki_client.search_errors(container=primary_resource, window_seconds=1800)
        for entry in loki_logs[:10]:
            parsed_evidence.append({
                "source": "Loki",
                "timestamp_ns": entry.get("timestamp_ns"),
                "line": entry.get("line"),
                "container": entry.get("labels", {}).get("container", primary_resource or "cluster")
            })

        # 2. Inspect Docker container logs if resource is a container
        if primary_resource:
            raw_docker_logs = await self.docker_client.get_container_logs(primary_resource, tail=40)
            if raw_docker_logs and not raw_docker_logs.startswith("Docker logs unavailable"):
                for line in raw_docker_logs.splitlines():
                    if ERROR_PATTERN.search(line):
                        parsed_evidence.append({
                            "source": "DockerLogs",
                            "timestamp_ns": int(datetime.now(timezone.utc).timestamp() * 1e9),
                            "line": line[:250],
                            "container": primary_resource
                        })

        # 3. Inspect real captured application ring buffer logs
        runtime_logs = real_log_buffer.query_logs(levels=("WARNING", "ERROR", "CRITICAL"), limit=10)
        for r_log in runtime_logs:
            parsed_evidence.append({
                "source": "RuntimeLogBuffer",
                "timestamp_ns": r_log.get("timestamp_ns"),
                "line": r_log.get("line"),
                "container": r_log.get("logger", "nexus")
            })

        state["log_evidence"] = parsed_evidence[:20]
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "LOGS_SEARCHED",
            "tool_calls": ["loki.search_errors", "docker.get_container_logs", "log_buffer.query_logs"],
            "summary": f"Retrieved {len(state['log_evidence'])} real warning/error log entries across Loki, Docker, and runtime logs."
        })
        return state
