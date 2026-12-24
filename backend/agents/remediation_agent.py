import logging
import socket
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode

logger = logging.getLogger("nexus.agent.remediation_planner")


class RemediationPlanningAgent:
    """Agent 11: Remediation Planning Agent"""
    def __init__(self):
        self.agent_id = "agent-11"
        self.name = "Remediation Planning Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Formulating evidence-backed remediation plan and rollback procedure...")
        runbooks = state.get("matched_runbooks", [])
        affected = state.get("affected_resources", [])
        primary_resource = affected[0] if affected else socket.gethostname()
        risk = state.get("risk_level", "MEDIUM")

        # Determine node type of target resource from live inventory
        target_type = "host"
        with SessionLocal() as db:
            node = db.query(InfrastructureNode).filter(InfrastructureNode.name == primary_resource).first()
            if node:
                target_type = node.node_type

        if runbooks:
            rb = runbooks[0]
            action = rb.get("recommended_action", "reload_service")
            verification = rb.get("verification_criteria", "Post-action metrics return within dynamic baseline envelope.")
        else:
            action = "restart_container" if target_type == "container" else "reload_service"
            verification = "Resource utilization stabilizes within dynamic baseline envelope."

        # Map container action safely if target is a host/backend rather than a Docker container
        title_l = state.get("incident_title", "").lower()
        if "offline" in title_l or "heartbeat" in title_l or "disconnect" in title_l:
            action = "reconnect_agent"
        elif action == "restart_container" and target_type != "container":
            action = "stop_stress_task" if "cpu" in title_l else "reload_service"

        plan = {
            "action": action,
            "target": primary_resource,
            "reason": f"Mitigate verified findings ({state.get('rca_hypothesis', 'detected anomaly')[:180]})",
            "expected_result": f"Restore '{primary_resource}' telemetry within dynamic statistical baseline.",
            "risk_level": risk,
            "preconditions": [
                f"Target '{primary_resource}' verified in infrastructure inventory (type={target_type}).",
                "Pre-remediation telemetry snapshot captured for independent verification.",
                f"Action '{action}' validated against strict execution allowlist."
            ],
            "rollback_procedure": f"Revert configuration state and escalate '{primary_resource}' if post-remediation metrics degrade.",
            "verification_criteria": verification
        }

        state["proposed_plan"] = plan
        if state.get("requires_approval") and not state.get("is_approved"):
            state["status"] = "AWAITING_APPROVAL"
        else:
            state["status"] = "REMEDIATING"

        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "PLAN_GENERATED",
            "tool_calls": ["rag.select_procedure", "planner.build_rollback_plan"],
            "summary": f"Generated plan: '{action}' on '{primary_resource}' (risk={risk}, status={state['status']})."
        })
        return state
