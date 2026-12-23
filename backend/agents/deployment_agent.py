import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.integrations.docker.client import DockerClient
from backend.database.session import SessionLocal
from backend.database.models import DeploymentEvent

logger = logging.getLogger("nexus.agent.deployment")


class DeploymentAnalysisAgent:
    """Agent 9: Deployment & Change Analysis Agent"""
    def __init__(self, docker_client: DockerClient):
        self.docker_client = docker_client
        self.agent_id = "agent-9"
        self.name = "Deployment Analysis Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Auditing deployment events and container restarts...")
        recent_changes = []
        affected = state.get("affected_resources", [])

        # 1. Inspect Docker container restarts/updates
        containers = await self.docker_client.list_containers(all_containers=True)
        for c in containers:
            if any(aff in c["name"] for aff in affected) or c.get("restart_count", 0) > 0:
                recent_changes.append({
                    "source": "Docker",
                    "container": c["name"],
                    "image": c["image"],
                    "state": c["state"],
                    "restart_count": c["restart_count"],
                    "created": c["created"]
                })

        # 2. Query recorded DeploymentEvent rows
        with SessionLocal() as db:
            events = db.query(DeploymentEvent).order_by(DeploymentEvent.timestamp.desc()).limit(10).all()
            for ev in events:
                recent_changes.append({
                    "source": "DeploymentRegistry",
                    "service": ev.service_name,
                    "version": ev.version_tag,
                    "change_type": ev.change_type,
                    "details": ev.details,
                    "timestamp": ev.timestamp.isoformat() if ev.timestamp else None
                })

        state["recent_deployments"] = recent_changes
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "DEPLOYMENTS_INSPECTED",
            "tool_calls": ["docker.list_containers", "db.query_deployment_events"],
            "summary": f"Inspected recent deployments and detected {len(recent_changes)} container or deployment events."
        })
        return state
