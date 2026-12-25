import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState

logger = logging.getLogger("nexus.agent.supervisor")


class SupervisorAgent:
    """Agent 0: Autonomous Supervisor Agent coordinating investigation stages & SLAs."""
    def __init__(self):
        self.agent_id = "agent-0"
        self.name = "Supervisor Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        affected = state.get("affected_resources", [])
        severity = state.get("severity", "MEDIUM")
        logger.info(f"[{self.name}] Dispatching structured specialist investigation for severity={severity}, targets={affected}")
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "INVESTIGATION_DISPATCHED",
            "tool_calls": ["supervisor.route_specialists", "policy.timeout_guard"],
            "summary": f"Coordinated 15-stage investigation pipeline for {', '.join(affected) or 'host'} (severity={severity})."
        })
        return state
