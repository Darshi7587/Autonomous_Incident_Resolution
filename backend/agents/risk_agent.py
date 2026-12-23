import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.core.config import settings
from backend.database.session import SessionLocal
from backend.database.models import InfrastructureNode, ServiceDependency

logger = logging.getLogger("nexus.agent.risk")


class SecurityRiskAgent:
    """Agent 10: Security and Risk Assessment Agent"""
    def __init__(self):
        self.agent_id = "agent-10"
        self.name = "Security and Risk Assessment Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Evaluating operational risk from topology criticality, node types, and severity...")
        blast_radius = state.get("blast_radius", [])
        severity = state.get("severity", "MEDIUM")
        runbooks = state.get("matched_runbooks", [])
        runbook_risk = runbooks[0].get("risk_level", "MEDIUM") if runbooks else "MEDIUM"

        has_critical_db_or_gateway = False
        has_critical_edge = False

        with SessionLocal() as db:
            if blast_radius:
                nodes = db.query(InfrastructureNode).filter(InfrastructureNode.name.in_(blast_radius)).all()
                for n in nodes:
                    if n.node_type in ("database", "gateway"):
                        has_critical_db_or_gateway = True
                deps = db.query(ServiceDependency).filter(
                    ServiceDependency.downstream_service.in_(blast_radius),
                    ServiceDependency.is_critical == True
                ).all()
                if deps:
                    has_critical_edge = True

        if has_critical_db_or_gateway or severity == "CRITICAL" or runbook_risk == "CRITICAL":
            calculated_risk = "HIGH"
        elif len(blast_radius) > 3 or has_critical_edge or runbook_risk == "HIGH":
            calculated_risk = "HIGH"
        elif runbook_risk == "MEDIUM" or severity == "HIGH":
            calculated_risk = "MEDIUM"
        else:
            calculated_risk = "LOW"

        requires_approval = True
        if calculated_risk == "LOW" and settings.AUTO_APPROVE_LOW_RISK:
            requires_approval = False

        state["risk_level"] = calculated_risk
        state["requires_approval"] = requires_approval
        state["is_approved"] = not requires_approval

        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "RISK_ASSESSED",
            "tool_calls": ["db.query_node_criticality", "policy.evaluate_approval_gate"],
            "summary": f"Computed risk='{calculated_risk}' (blast_radius={len(blast_radius)}). Approval required: {requires_approval}."
        })
        return state
