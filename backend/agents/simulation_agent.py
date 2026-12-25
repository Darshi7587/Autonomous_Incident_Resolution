import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.rca.graph_ranker import graph_ranker

logger = logging.getLogger("nexus.agent.simulation")


class SimulationAgent:
    """Agent 14: Pre-Remediation What-If Impact Simulator."""
    def __init__(self):
        self.agent_id = "agent-14"
        self.name = "Simulation Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        plan = state.get("proposed_plan") or {}
        action = plan.get("action", "reload_service")
        target = plan.get("target", "host")
        prop = graph_ranker.simulate_failure_propagation(target)

        cascading = prop.get("cascading_upstream", [])
        reversible = action in ("clear_disk_cache", "stop_stress_task", "reconnect_agent", "restart_container", "reload_service")
        safe_to_automate = bool(reversible and prop.get("impact_pct", 0.0) <= 60.0 and state.get("risk_level") == "LOW")

        sim_report = {
            "simulated_action": action,
            "target": target,
            "impacted_upstream_services": cascading,
            "impact_pct_of_topology": prop.get("impact_pct", 0.0),
            "reversible": reversible,
            "predicted_side_effect": (
                f"Action '{action}' on '{target}' temporarily touches {len(cascading)} upstream caller(s)."
                if cascading else f"Localized execution on '{target}' with zero cascading upstream fanout."
            ),
            "safe_for_auto_execution": safe_to_automate
        }
        state["simulation_report"] = sim_report
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "WHAT_IF_SIMULATED",
            "tool_calls": ["graph_ranker.simulate_failure_propagation"],
            "summary": f"Simulated '{action}' on '{target}': topology impact={sim_report['impact_pct_of_topology']}%, reversible={reversible}."
        })
        return state
