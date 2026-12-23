import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState

logger = logging.getLogger("nexus.agent.correlation")


class CorrelationAgent:
    """Agent 5: Incident Correlation Agent"""
    def __init__(self):
        self.agent_id = "agent-5"
        self.name = "Incident Correlation Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Correlating multi-modal metric, log, and trace signals...")
        anomalies = state.get("anomaly_findings", [])
        logs = state.get("log_evidence", [])
        traces = state.get("trace_evidence", [])

        correlated = []
        for anom in anomalies:
            correlated.append({
                "source": "METRIC_ANOMALY",
                "detail": f"{anom.get('metric', 'multivariate')}: value={anom.get('value', anom.get('anomaly_score'))} (z={anom.get('z_score', 'N/A')})",
                "severity": anom.get("severity", "WARNING")
            })

        for log_item in logs[:4]:
            correlated.append({
                "source": log_item.get("source", "LOG_EXCEPTION"),
                "detail": log_item.get("line", "")[:140],
                "severity": "HIGH"
            })

        error_traces = [t for t in traces if int(t.get("status_code", 200)) >= 500 or float(t.get("duration_ms", 0)) > 500]
        for tr in error_traces[:3]:
            correlated.append({
                "source": "OTEL_TRACE_SPAN",
                "detail": f"{tr.get('operation')} status={tr.get('status_code')} duration={tr.get('duration_ms')}ms",
                "severity": "HIGH"
            })

        state["correlated_alerts"] = correlated
        if anomalies and not state.get("incident_title"):
            first_anom = anomalies[0]
            metric_tag = first_anom.get("metric", "Resource")
            state["incident_title"] = f"Correlated Anomaly: {metric_tag} on {', '.join(state.get('affected_resources', ['Host']))}"

        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "ALERTS_CORRELATED",
            "tool_calls": ["correlator.group_signals", "otel.filter_anomalous_spans"],
            "summary": f"Correlated {len(correlated)} multi-modal signals ({len(anomalies)} metrics, {len(logs)} logs, {len(error_traces)} traces)."
        })
        return state
