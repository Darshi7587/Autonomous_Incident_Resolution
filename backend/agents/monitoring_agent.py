import logging
from datetime import datetime, timezone
from backend.agents.state import AgentWorkflowState
from backend.integrations.prometheus.client import PrometheusClient
from backend.integrations.opentelemetry.client import OpenTelemetryClient
from backend.monitoring.collector import telemetry_collector

logger = logging.getLogger("nexus.agent.monitoring")


class MonitoringAgent:
    """Agent 2: Monitoring Agent"""
    def __init__(self, prom_client: PrometheusClient, otel_client: OpenTelemetryClient = None):
        self.prom_client = prom_client
        self.otel_client = otel_client or OpenTelemetryClient()
        self.agent_id = "agent-2"
        self.name = "Monitoring Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        logger.info(f"[{self.name}] Collecting real-time host, Prometheus, and OpenTelemetry telemetry...")
        snapshot = await telemetry_collector.collect_snapshot()
        prom_metrics = await self.prom_client.get_system_metrics()

        affected = state.get("affected_resources", [])
        target_svc = affected[0] if affected else "nexus-ai-backend"
        traces = await self.otel_client.get_traces_for_service(target_svc, limit=15)

        combined_metrics = {
            "live_snapshot": snapshot,
            "prometheus_raw": prom_metrics
        }

        state["active_metrics"] = combined_metrics
        state["pre_remediation_metrics"] = {
            "cpu": snapshot.get("cpu"),
            "memory": snapshot.get("memory"),
            "disk": snapshot.get("disk"),
            "net_rate_kbps": snapshot.get("net_rate_kbps"),
            "request_rate_rps": snapshot.get("request_rate_rps"),
            "error_rate_pct": snapshot.get("error_rate_pct"),
            "latency_ms": snapshot.get("latency")
        }
        state["trace_evidence"] = traces
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "METRICS_COLLECTED",
            "tool_calls": ["collector.collect_snapshot", "prometheus.get_system_metrics", "otel.get_traces_for_service"],
            "summary": (
                f"Polled real telemetry (CPU={snapshot['cpu']}%, Mem={snapshot['memory']}%, "
                f"Disk={snapshot['disk']}%, P95={snapshot['latency']}ms) and {len(traces)} trace spans."
            )
        })
        return state
