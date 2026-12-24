import asyncio
import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.knowledge.chroma_store import ChromaKnowledgeStore

logger = logging.getLogger("nexus.agent.rag")


class KnowledgeRAGAgent:
    """Agent 7: Knowledge & RAG Agent"""
    def __init__(self, chroma_store: ChromaKnowledgeStore):
        self.chroma_store = chroma_store
        self.agent_id = "agent-7"
        self.name = "Knowledge & RAG Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Executing semantic vector retrieval against ChromaDB it_runbooks...")
        title = state.get("incident_title", "infrastructure anomaly")
        affected = state.get("affected_resources", [])
        anomalies = state.get("anomaly_findings", [])
        metric_hints = " ".join(str(a.get("metric", "")) for a in anomalies)
        log_hints = " ".join(str(l.get("line", ""))[:80] for l in state.get("log_evidence", [])[:2])

        query_text = f"Incident: {title}. Resources: {', '.join(affected)}. Metrics: {metric_hints}. Logs: {log_hints}"
        runbooks = await asyncio.to_thread(self.chroma_store.query_runbooks, query_text=query_text, n_results=3)

        state["matched_runbooks"] = runbooks
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "RUNBOOKS_RETRIEVED",
            "tool_calls": ["chroma.query_runbooks", "embeddings.encode"],
            "summary": f"Retrieved {len(runbooks)} operational runbooks (top match: {runbooks[0]['title'] if runbooks else 'None'})."
        })
        return state
