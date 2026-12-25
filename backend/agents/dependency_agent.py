import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.database.session import SessionLocal
from backend.database.models import ServiceDependency
from backend.rca.graph_ranker import graph_ranker

logger = logging.getLogger("nexus.agent.dependency")


class ServiceDependencyAgent:
    """Agent 8: Dependency-Aware Blast Radius & Topological Root-Cause Ranking Agent"""
    def __init__(self):
        self.agent_id = "agent-8"
        self.name = "Service Dependency Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Traversing live database service dependency graph and ranking candidates...")
        graph = {}
        with SessionLocal() as db:
            deps = db.query(ServiceDependency).all()
            for d in deps:
                graph.setdefault(d.upstream_service, []).append(d.downstream_service)

        affected = state.get("affected_resources", [])
        anomaly_findings = state.get("anomaly_findings", [])
        log_evidence = state.get("log_evidence", [])

        ranking = graph_ranker.rank_root_cause_candidates(
            affected_resources=affected,
            anomaly_findings=anomaly_findings,
            log_evidence=log_evidence
        )
        blast_radius = ranking.get("blast_radius", [])
        ranked_candidates = ranking.get("ranked_candidates", [])
        alt_hypotheses = ranking.get("alternative_hypotheses", [])

        top_candidate = ranked_candidates[0]["component"] if ranked_candidates else "none"
        state["blast_radius"] = blast_radius
        state["alternative_hypotheses"] = alt_hypotheses
        state["dependency_graph"] = {
            "edges": graph,
            "affected": affected,
            "blast_radius": blast_radius,
            "ranked_candidates": ranked_candidates,
            "alternative_hypotheses": alt_hypotheses,
            "causal_caveat": ranking.get("causal_caveat")
        }

        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "BLAST_RADIUS_AND_RCA_RANKED",
            "tool_calls": ["db.query(ServiceDependency)", "graph_ranker.rank_root_cause_candidates"],
            "summary": (
                f"Computed blast radius across {len(blast_radius)} node(s); "
                f"top dependency root-cause candidate: '{top_candidate}'."
            )
        })
        return state
