import time
import logging
from datetime import datetime, timezone
from typing import Dict, Any, Callable, Awaitable
from langgraph.graph import StateGraph, END

from backend.agents.state import AgentWorkflowState
from backend.agents.discovery_agent import DiscoveryAgent
from backend.agents.monitoring_agent import MonitoringAgent
from backend.agents.anomaly_agent import AnomalyDetectionAgent
from backend.agents.log_intelligence_agent import LogIntelligenceAgent
from backend.agents.correlation_agent import CorrelationAgent
from backend.agents.rca_agent import RootCauseAnalysisAgent
from backend.agents.rag_agent import KnowledgeRAGAgent
from backend.agents.dependency_agent import ServiceDependencyAgent
from backend.agents.deployment_agent import DeploymentAnalysisAgent
from backend.agents.risk_agent import SecurityRiskAgent
from backend.agents.remediation_agent import RemediationPlanningAgent
from backend.agents.execution_agent import AutonomousExecutionAgent
from backend.agents.validation_agent import ValidationRecoveryAgent
from backend.agents.supervisor_agent import SupervisorAgent
from backend.agents.simulation_agent import SimulationAgent
from backend.agents.specialist_agents import (
    DatabaseInvestigationAgent,
    NetworkInvestigationAgent,
    SecurityInvestigationAgent,
    LearningAgent,
)

from backend.integrations.prometheus.client import PrometheusClient
from backend.integrations.loki.client import LokiClient
from backend.integrations.docker.client import DockerClient
from backend.integrations.opentelemetry.client import OpenTelemetryClient
from backend.detection.dynamic_baseline import DynamicBaselineEstimator
from backend.detection.isolation_forest import MultivariateAnomalyDetector
from backend.knowledge.chroma_store import ChromaKnowledgeStore, get_chroma_store
from backend.core.config import settings
from backend.core.audit import AuditLogger
from backend.database.session import SessionLocal
from backend.database.models import (
    Incident, IncidentEvent, RCAReport, RemediationPlan,
    ApprovalRequest, ExecutionRecord, AgentExecution
)
from backend.api.websocket_hub import ws_hub

logger = logging.getLogger("nexus.workflow.orchestrator")


class NexusAIOpsOrchestrator:
    """
    LangGraph Multi-Agent Cognitive Orchestrator for Autonomous IT Operations.
    Executes all 13 specialized agents, persists real AgentExecution records,
    writes evidence-backed RCA & Remediation Plans, and broadcasts live WebSocket events.
    """
    def __init__(
        self,
        prom_client: PrometheusClient,
        loki_client: LokiClient,
        docker_client: DockerClient,
        chroma_store: ChromaKnowledgeStore,
        baseline_estimator: DynamicBaselineEstimator,
        iforest_detector: MultivariateAnomalyDetector
    ):
        self.prom_client = prom_client
        self.loki_client = loki_client
        self.docker_client = docker_client
        self.otel_client = OpenTelemetryClient()
        self.chroma_store = chroma_store
        self.baseline_estimator = baseline_estimator
        self.iforest_detector = iforest_detector

        # Specialized Agents
        self.agent_supervisor = SupervisorAgent()
        self.agent_discovery = DiscoveryAgent(docker_client)
        self.agent_monitoring = MonitoringAgent(prom_client, self.otel_client)
        self.agent_anomaly = AnomalyDetectionAgent(baseline_estimator, iforest_detector)
        self.agent_logs = LogIntelligenceAgent(loki_client, docker_client)
        self.agent_dependency = ServiceDependencyAgent()
        self.agent_deployment = DeploymentAnalysisAgent(docker_client)
        self.agent_correlation = CorrelationAgent()
        self.agent_rag = KnowledgeRAGAgent(chroma_store)
        self.agent_rca = RootCauseAnalysisAgent()
        self.agent_risk = SecurityRiskAgent()
        self.agent_remediation = RemediationPlanningAgent()
        self.agent_simulation = SimulationAgent()
        self.agent_execution = AutonomousExecutionAgent(docker_client)
        self.agent_validation = ValidationRecoveryAgent(prom_client, docker_client, baseline_estimator)
        self.agent_db = DatabaseInvestigationAgent()
        self.agent_network = NetworkInvestigationAgent()
        self.agent_security = SecurityInvestigationAgent()
        self.agent_learning = LearningAgent(chroma_store)

        self.workflow = self._build_graph()

    def _wrap_agent(self, agent_obj) -> Callable[[AgentWorkflowState], Awaitable[AgentWorkflowState]]:
        """Wrap an agent node with real AgentExecution DB persistence and WebSocket status updates."""
        async def _runner(state: AgentWorkflowState) -> AgentWorkflowState:
            agent_id = getattr(agent_obj, "agent_id", "agent")
            agent_name = getattr(agent_obj, "name", "Unknown Agent")
            incident_id = state.get("incident_id")
            started_at = datetime.now(timezone.utc)
            t0 = time.time()

            await ws_hub.broadcast("agent_activity", {
                "agent_id": agent_id,
                "agent_name": agent_name,
                "status": "RUNNING",
                "incident_id": incident_id,
                "timestamp": started_at.isoformat()
            })

            error_msg = None
            try:
                new_state = await agent_obj.execute(state)
            except Exception as exc:
                error_msg = str(exc)
                logger.error(f"[{agent_name}] Execution error: {exc}")
                state.setdefault("errors", []).append(f"{agent_name}: {exc}")
                new_state = state

            duration_ms = round((time.time() - t0) * 1000, 2)
            completed_at = datetime.now(timezone.utc)

            # Extract latest agent log produced by this step
            latest_log = (new_state.get("agent_logs") or [{}])[-1]
            output_summary = latest_log.get("summary", "Completed step") if latest_log.get("agent") == agent_name else "Completed"
            tool_calls = latest_log.get("tool_calls", []) if latest_log.get("agent") == agent_name else []

            try:
                with SessionLocal() as db:
                    rec = AgentExecution(
                        agent_id=agent_id,
                        agent_name=agent_name,
                        incident_id=incident_id,
                        status="FAILED" if error_msg else "COMPLETED",
                        current_task=latest_log.get("action", "EXECUTED"),
                        input_summary=f"Incident={new_state.get('incident_title', incident_id)} | Resources={new_state.get('affected_resources', [])}",
                        output_summary=output_summary,
                        tool_calls_json=tool_calls,
                        duration_ms=duration_ms,
                        error_message=error_msg,
                        started_at=started_at,
                        completed_at=completed_at
                    )
                    db.add(rec)
                    db.commit()
            except Exception as db_exc:
                logger.error(f"Failed to persist AgentExecution for {agent_name}: {db_exc}")

            await ws_hub.broadcast("agent_activity", {
                "agent_id": agent_id,
                "agent_name": agent_name,
                "status": "FAILED" if error_msg else "ONLINE",
                "duration_ms": duration_ms,
                "summary": output_summary,
                "incident_id": incident_id,
                "timestamp": completed_at.isoformat()
            })
            return new_state

        return _runner

    def _build_graph(self):
        graph = StateGraph(AgentWorkflowState)

        graph.add_node("agent_supervisor", self._wrap_agent(self.agent_supervisor))
        graph.add_node("agent_discovery", self._wrap_agent(self.agent_discovery))
        graph.add_node("agent_monitoring", self._wrap_agent(self.agent_monitoring))
        graph.add_node("agent_anomaly", self._wrap_agent(self.agent_anomaly))
        graph.add_node("agent_logs", self._wrap_agent(self.agent_logs))
        graph.add_node("agent_dependency", self._wrap_agent(self.agent_dependency))
        graph.add_node("agent_deployment", self._wrap_agent(self.agent_deployment))
        graph.add_node("agent_correlation", self._wrap_agent(self.agent_correlation))
        graph.add_node("agent_rag", self._wrap_agent(self.agent_rag))
        graph.add_node("agent_db", self._wrap_agent(self.agent_db))
        graph.add_node("agent_network", self._wrap_agent(self.agent_network))
        graph.add_node("agent_security", self._wrap_agent(self.agent_security))
        graph.add_node("agent_rca", self._wrap_agent(self.agent_rca))
        graph.add_node("agent_risk", self._wrap_agent(self.agent_risk))
        graph.add_node("agent_remediation", self._wrap_agent(self.agent_remediation))
        graph.add_node("agent_simulation", self._wrap_agent(self.agent_simulation))
        graph.add_node("agent_execution", self._wrap_agent(self.agent_execution))
        graph.add_node("agent_validation", self._wrap_agent(self.agent_validation))
        graph.add_node("agent_learning", self._wrap_agent(self.agent_learning))

        graph.set_entry_point("agent_supervisor")
        graph.add_edge("agent_supervisor", "agent_discovery")
        graph.add_edge("agent_discovery", "agent_monitoring")
        graph.add_edge("agent_monitoring", "agent_anomaly")
        graph.add_edge("agent_anomaly", "agent_logs")
        graph.add_edge("agent_logs", "agent_dependency")
        graph.add_edge("agent_dependency", "agent_deployment")
        graph.add_edge("agent_deployment", "agent_correlation")
        graph.add_edge("agent_correlation", "agent_rag")
        graph.add_edge("agent_rag", "agent_db")
        graph.add_edge("agent_db", "agent_network")
        graph.add_edge("agent_network", "agent_security")
        graph.add_edge("agent_security", "agent_rca")
        graph.add_edge("agent_rca", "agent_risk")
        graph.add_edge("agent_risk", "agent_remediation")
        graph.add_edge("agent_remediation", "agent_simulation")

        def check_approval_gate(state: AgentWorkflowState):
            if state.get("requires_approval") and not state.get("is_approved"):
                return "await_approval"
            return "proceed_to_execution"

        graph.add_conditional_edges(
            "agent_simulation",
            check_approval_gate,
            {
                "await_approval": END,
                "proceed_to_execution": "agent_execution"
            }
        )

        graph.add_edge("agent_execution", "agent_validation")
        graph.add_edge("agent_validation", "agent_learning")
        graph.add_edge("agent_learning", END)

        return graph.compile()

    async def run_investigation_and_persist(self, incident_id: str, seed_anomalies: list = None) -> AgentWorkflowState:
        """
        Load an incident from DB, run all LangGraph agents, and persist RCA,
        RemediationPlan, ApprovalRequest, ExecutionRecord, and AuditLog.
        """
        with SessionLocal() as db:
            inc = db.query(Incident).filter(Incident.id == incident_id).first()
            if not inc:
                raise ValueError(f"Incident {incident_id} not found")
            inc.status = "INVESTIGATING"
            inc.assigned_agent = "Multi-Agent Orchestrator"
            db.add(IncidentEvent(
                incident_id=inc.id,
                event_type="INVESTIGATION_STARTED",
                message="Dispatched 13-agent LangGraph cognitive pipeline.",
                agent_name="Multi-Agent Orchestrator"
            ))
            db.commit()

            initial_state: AgentWorkflowState = {
                "incident_id": inc.id,
                "incident_title": inc.title,
                "severity": inc.severity,
                "priority": inc.priority,
                "status": "INVESTIGATING",
                "affected_resources": list(inc.affected_resources or []),
                "detection_time": inc.detection_time.isoformat() if inc.detection_time else datetime.now(timezone.utc).isoformat(),
                "discovered_nodes": [],
                "active_metrics": {},
                "pre_remediation_metrics": {},
                "anomaly_findings": seed_anomalies or [],
                "log_evidence": [],
                "trace_evidence": [],
                "dependency_graph": {},
                "blast_radius": [],
                "recent_deployments": [],
                "specialist_findings": {},
                "correlated_alerts": [],
                "rca_hypothesis": "",
                "structured_rca": None,
                "supporting_evidence": [],
                "rca_confidence": 0.0,
                "impact_assessment": "",
                "llm_model_used": None,
                "matched_runbooks": [],
                "proposed_plan": None,
                "simulation_report": None,
                "alternative_hypotheses": [],
                "risk_level": "MEDIUM",
                "requires_approval": True,
                "is_approved": False,
                "execution_result": None,
                "verification_status": "PENDING",
                "post_metrics": {},
                "rollback_executed": False,
                "agent_logs": [],
                "errors": []
            }

        await ws_hub.broadcast("incident_updated", {"incident_id": incident_id, "status": "INVESTIGATING"})
        final_state = await self.workflow.ainvoke(initial_state)

        # Persist investigation artifacts to database
        with SessionLocal() as db:
            inc = db.query(Incident).filter(Incident.id == incident_id).first()
            if inc:
                inc.status = final_state.get("status", "RCA_COMPLETED")
                inc.rca_summary = final_state.get("rca_hypothesis")
                inc.confidence_score = final_state.get("rca_confidence", 0.0)
                if final_state.get("blast_radius"):
                    inc.affected_resources = list(dict.fromkeys(list(inc.affected_resources or []) + final_state["blast_radius"][:4]))
                if inc.status == "RESOLVED":
                    inc.resolved_time = datetime.now(timezone.utc)
                    inc.assigned_agent = "Validation and Recovery Agent"
                elif inc.status == "AWAITING_APPROVAL":
                    inc.assigned_agent = "Security & Risk Assessment Agent"

                # Save RCAReport
                rca_rec = RCAReport(
                    incident_id=inc.id,
                    root_cause_hypothesis=final_state.get("rca_hypothesis", "Pending analysis"),
                    supporting_evidence_json=final_state.get("supporting_evidence", []),
                    affected_services_json=final_state.get("blast_radius", []),
                    confidence_score=final_state.get("rca_confidence", 0.0),
                    impact_assessment=final_state.get("impact_assessment", ""),
                    llm_model_used=final_state.get("llm_model_used"),
                    structured_rca_json=final_state.get("structured_rca") or {},
                    alternative_hypotheses_json=final_state.get("alternative_hypotheses") or []
                )
                db.add(rca_rec)

                db.add(IncidentEvent(
                    incident_id=inc.id,
                    event_type="RCA_COMPLETED",
                    message=final_state.get("rca_hypothesis", "RCA formulated."),
                    agent_name="Root Cause Analysis Agent",
                    payload_json={"confidence": final_state.get("rca_confidence", 0.0)}
                ))

                # Save RemediationPlan & ApprovalRequest
                plan_data = final_state.get("proposed_plan")
                if plan_data:
                    plan_status = "PENDING"
                    if final_state.get("status") == "RESOLVED":
                        plan_status = "VERIFIED"
                    elif final_state.get("status") == "ROLLED_BACK":
                        plan_status = "ROLLED_BACK"
                    elif final_state.get("status") == "FAILED":
                        plan_status = "FAILED"

                    plan_rec = RemediationPlan(
                        incident_id=inc.id,
                        action_name=plan_data.get("action", "reload_service"),
                        target_resource=plan_data.get("target", "host"),
                        risk_level=plan_data.get("risk_level", "MEDIUM"),
                        preconditions=plan_data.get("preconditions", []),
                        rollback_procedure=plan_data.get("rollback_procedure"),
                        verification_criteria=plan_data.get("verification_criteria"),
                        reason=plan_data.get("reason"),
                        expected_result=plan_data.get("expected_result"),
                        status=plan_status
                    )
                    db.add(plan_rec)
                    db.flush()

                    db.add(ApprovalRequest(
                        plan_id=plan_rec.id,
                        incident_id=inc.id,
                        status="APPROVED" if final_state.get("is_approved") else "PENDING",
                        approved_by="Auto-Policy (Low Risk)" if final_state.get("is_approved") else None,
                        risk_level=plan_data.get("risk_level", "MEDIUM"),
                        comments="Auto-approved under LOW risk policy" if final_state.get("is_approved") else "Awaiting operator authorization"
                    ))

                    exec_res = final_state.get("execution_result")
                    if exec_res:
                        db.add(ExecutionRecord(
                            plan_id=plan_rec.id,
                            incident_id=inc.id,
                            action=exec_res.get("action", plan_data.get("action")),
                            target=exec_res.get("target", plan_data.get("target")),
                            exit_code=exec_res.get("exit_code", 0),
                            stdout=exec_res.get("stdout", ""),
                            stderr=exec_res.get("stderr", ""),
                            duration_ms=exec_res.get("duration_ms", 0.0),
                            status="ROLLED_BACK" if final_state.get("rollback_executed") else ("SUCCESS" if exec_res.get("success") else "FAILED"),
                            pre_metrics_json=final_state.get("pre_remediation_metrics", {}),
                            post_metrics_json=final_state.get("post_metrics", {})
                        ))

                    if final_state.get("status") == "RESOLVED":
                        db.add(IncidentEvent(
                            incident_id=inc.id,
                            event_type="RECOVERY_VERIFIED",
                            message="Autonomous remediation executed and independently verified.",
                            agent_name="Validation and Recovery Agent"
                        ))
                        self.chroma_store.index_historical_incident(
                            incident_id=inc.id,
                            title=inc.title,
                            rca_hypothesis=final_state.get("rca_hypothesis", ""),
                            resolution_action=plan_data.get("action", "reload_service")
                        )

                db.commit()

                AuditLogger.log_event(
                    session=db,
                    actor="Multi-Agent Orchestrator",
                    action=f"INVESTIGATION_{inc.status}",
                    target_type="INCIDENT",
                    target_id=inc.id,
                    details={
                        "confidence": final_state.get("rca_confidence"),
                        "risk": final_state.get("risk_level"),
                        "agents_executed": len(final_state.get("agent_logs", []))
                    }
                )

        await ws_hub.broadcast("incident_updated", {
            "incident_id": incident_id,
            "status": final_state.get("status"),
            "title": final_state.get("incident_title")
        })
        return final_state


_shared_orchestrator = None


def get_orchestrator() -> NexusAIOpsOrchestrator:
    global _shared_orchestrator
    if _shared_orchestrator is None:
        _shared_orchestrator = NexusAIOpsOrchestrator(
            prom_client=PrometheusClient(),
            loki_client=LokiClient(),
            docker_client=DockerClient(),
            chroma_store=get_chroma_store(),
            baseline_estimator=DynamicBaselineEstimator(
                window_size=settings.DYNAMIC_BASELINE_WINDOW,
                k_factor=settings.ANOMALY_SENSITIVITY
            ),
            iforest_detector=MultivariateAnomalyDetector(
                contamination=settings.ISOLATION_FOREST_CONTAMINATION
            )
        )
    return _shared_orchestrator
