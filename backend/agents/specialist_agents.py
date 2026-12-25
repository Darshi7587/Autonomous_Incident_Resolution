import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List
from backend.agents.state import AgentWorkflowState
from backend.database.session import SessionLocal
from backend.database.models import DatabaseTarget, NetworkProbe, MonitoredEndpoint, AuditLog

logger = logging.getLogger("nexus.agent.specialists")


class DatabaseInvestigationAgent:
    """Specialist Agent: Investigates read-only database health, latency, and connection pool saturation."""
    def __init__(self):
        self.agent_id = "agent-15"
        self.name = "Database Investigation Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        issues: List[Dict[str, Any]] = []
        checked = 0
        try:
            with SessionLocal() as db:
                targets = db.query(DatabaseTarget).all()
                checked = len(targets)
                for t in targets:
                    if t.status in ("DOWN", "UNREACHABLE", "DEGRADED") or (t.pool_utilization_pct or 0) >= 85 or (t.latency_ms or 0) >= 250:
                        issues.append({
                            "database": t.name,
                            "db_type": t.db_type,
                            "status": t.status,
                            "latency_ms": t.latency_ms,
                            "pool_utilization_pct": t.pool_utilization_pct,
                            "summary": f"{t.name} ({t.db_type}) status={t.status}, latency={t.latency_ms}ms, pool={t.pool_utilization_pct}%"
                        })
        except Exception as exc:
            logger.warning(f"Database investigation read warning: {exc}")

        findings = dict(state.get("specialist_findings") or {})
        findings["database"] = {"targets_checked": checked, "issues": issues}
        state["specialist_findings"] = findings
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "DB_TELEMETRY_INSPECTED",
            "tool_calls": ["database_targets.inspect"],
            "summary": f"Inspected {checked} database target(s); found {len(issues)} anomalous DB signal(s)."
        })
        return state


class NetworkInvestigationAgent:
    """Specialist Agent: Investigates network packet loss, DNS resolution, and HTTP/TLS probe failures."""
    def __init__(self):
        self.agent_id = "agent-16"
        self.name = "Network Investigation Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        issues: List[Dict[str, Any]] = []
        checked = 0
        try:
            with SessionLocal() as db:
                probes = db.query(NetworkProbe).all()
                endpoints = db.query(MonitoredEndpoint).all()
                checked = len(probes) + len(endpoints)
                for p in probes:
                    if not p.reachable or not p.dns_resolved or (p.packet_loss_pct or 0) > 0 or (p.avg_latency_ms or 0) > 200:
                        issues.append({
                            "target": f"{p.target_host}:{p.port}",
                            "kind": "NETWORK_PROBE",
                            "reachable": p.reachable,
                            "dns_resolved": p.dns_resolved,
                            "packet_loss_pct": p.packet_loss_pct,
                            "latency_ms": p.avg_latency_ms,
                            "error": p.last_error
                        })
                for ep in endpoints:
                    if not ep.is_healthy:
                        issues.append({
                            "target": ep.url,
                            "kind": "ENDPOINT_HTTP_TLS",
                            "status_code": ep.last_status_code,
                            "error": ep.error_message
                        })
        except Exception as exc:
            logger.warning(f"Network investigation read warning: {exc}")

        findings = dict(state.get("specialist_findings") or {})
        findings["network"] = {"targets_checked": checked, "issues": issues}
        state["specialist_findings"] = findings
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "NETWORK_PROBES_INSPECTED",
            "tool_calls": ["network_probes.inspect", "endpoints.inspect"],
            "summary": f"Inspected {checked} network/endpoint probe(s); {len(issues)} issue(s) correlated."
        })
        return state


class SecurityInvestigationAgent:
    """Specialist Agent: Inspects recent authentication failures, access violations, and security alerts."""
    def __init__(self):
        self.agent_id = "agent-17"
        self.name = "Security Investigation Agent"

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        failed_auth = 0
        recent_events: List[Dict[str, Any]] = []
        try:
            cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
            with SessionLocal() as db:
                rows = db.query(AuditLog).filter(
                    AuditLog.timestamp >= cutoff,
                    AuditLog.action.in_(["AUTH_LOGIN_FAILED", "UNAUTHORIZED_ACCESS", "RBAC_DENIED"])
                ).order_by(AuditLog.timestamp.desc()).limit(10).all()
                failed_auth = len(rows)
                recent_events = [
                    {"actor": r.actor, "action": r.action, "ip": r.ip_address, "timestamp": r.timestamp.isoformat() if r.timestamp else None}
                    for r in rows
                ]
        except Exception as exc:
            logger.warning(f"Security investigation read warning: {exc}")

        findings = dict(state.get("specialist_findings") or {})
        findings["security"] = {"failed_auth_15m": failed_auth, "events": recent_events}
        state["specialist_findings"] = findings
        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "SECURITY_AUDIT_INSPECTED",
            "tool_calls": ["audit_logs.scan_auth"],
            "summary": f"Scanned 15m security audit window: {failed_auth} authentication/authorization anomalies."
        })
        return state


class LearningAgent:
    """Specialist Agent: Persists validated outcome lessons into ChromaDB RAG for future incidents."""
    def __init__(self, chroma_store):
        self.agent_id = "agent-18"
        self.name = "Learning and Knowledge Agent"
        self.chroma_store = chroma_store

    async def execute(self, state: AgentWorkflowState) -> AgentWorkflowState:
        status = state.get("status", "")
        plan = state.get("proposed_plan") or {}
        action_name = plan.get("action", "observation")
        indexed = False
        if status == "RESOLVED" and self.chroma_store is not None:
            try:
                self.chroma_store.index_historical_incident(
                    incident_id=state.get("incident_id", "unknown"),
                    title=state.get("incident_title", "Resolved Incident"),
                    rca_hypothesis=state.get("rca_hypothesis", ""),
                    resolution_action=action_name
                )
                indexed = True
            except Exception as exc:
                logger.warning(f"Learning Agent Chroma index warning: {exc}")

        state["agent_logs"].append({
            "agent_id": self.agent_id,
            "agent": self.name,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "action": "KNOWLEDGE_UPDATED" if indexed else "OUTCOME_RECORDED",
            "tool_calls": ["chromadb.index_historical_incident"] if indexed else ["state.record"],
            "summary": (
                f"Indexed verified resolution ('{action_name}') into ChromaDB it_runbooks."
                if indexed else f"Recorded investigation state ({status}); awaiting resolution before indexing."
            )
        })
        return state
