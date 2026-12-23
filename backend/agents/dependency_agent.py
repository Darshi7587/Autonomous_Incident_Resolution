import logging
from collections import deque
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.database.session import SessionLocal
from backend.database.models import ServiceDependency

logger = logging.getLogger("nexus.agent.dependency")


class ServiceDependencyAgent:
    """Agent 8: Service Dependency & Blast Radius Agent"""
    def __init__(self):
        self.agent_id = "agent-8"
        self.name = "Service Dependency Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Traversing live database service dependency graph...")
        graph = {}

        with SessionLocal() as db:
            deps = db.query(ServiceDependency).all()
            for dep in deps:
                graph.setdefault(dep.upstream_service, {"downstream": [], "upstream": []})
                graph.setdefault(dep.downstream_service, {"downstream": [], "upstream": []})
                if dep.downstream_service not in graph[dep.upstream_service]["downstream"]:
                    graph[dep.upstream_service]["downstream"].append(dep.downstream_service)
                if dep.upstream_service not in graph[dep.downstream_service]["upstream"]:
                    graph[dep.downstream_service]["upstream"].append(dep.upstream_service)

        affected = state.get("affected_resources", [])
        blast_radius = set(affected)
        queue = deque(affected)

        # BFS traversal across upstream callers and downstream dependencies
        while queue:
            current = queue.popleft()
            node_info = graph.get(current, {})
            for neighbor in node_info.get("upstream", []) + node_info.get("downstream", []):
                if neighbor not in blast_radius:
                    blast_radius.add(neighbor)
                    queue.append(neighbor)

        state["dependency_graph"] = graph
        state["blast_radius"] = list(blast_radius)
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "TOPOLOGY_EVALUATED",
            "tool_calls": ["db.query_dependencies", "graph.bfs_blast_radius"],
            "summary": f"Traversed {len(graph)} service nodes; computed blast radius of {len(blast_radius)} connected resources."
        })
        return state
