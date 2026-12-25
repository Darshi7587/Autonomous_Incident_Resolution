from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from backend.database.session import get_db
from backend.database.models import AgentExecution

router = APIRouter(prefix="/agents", tags=["AI Agent Control Center"])

AGENTS_CATALOG = [
    {
        "id": "agent-0",
        "name": "Supervisor Agent",
        "responsibility": "Coordinates structured specialist routing, execution SLAs, and escalation thresholds.",
        "default_task": "Orchestrating specialist agent fleet",
        "default_tools": ["supervisor.route_specialists", "policy.timeout_guard"]
    },
    {
        "id": "agent-1",
        "name": "Infrastructure Discovery Agent",
        "responsibility": "Discovers hosts, Docker containers, and active services; syncs live inventory.",
        "default_task": "Monitoring host & container inventory",
        "default_tools": ["psutil.host_identity", "docker.list_containers"]
    },
    {
        "id": "agent-2",
        "name": "Monitoring Agent",
        "responsibility": "Polls PromQL metrics, host telemetry, and OpenTelemetry spans.",
        "default_task": "Collecting real-time PromQL & host streams",
        "default_tools": ["collector.collect_snapshot", "prometheus.get_system_metrics"]
    },
    {
        "id": "agent-3",
        "name": "Anomaly Detection Agent",
        "responsibility": "Evaluates streaming telemetry against dynamic IQR/MAD baselines and Isolation Forest.",
        "default_task": "Evaluating statistical & ML anomaly scores",
        "default_tools": ["baseline.update_and_evaluate", "isolation_forest.score_vector"]
    },
    {
        "id": "agent-4",
        "name": "Log Intelligence Agent",
        "responsibility": "Queries Loki, Docker logs, and runtime logs for exception patterns.",
        "default_task": "Parsing error logs and exception bursts",
        "default_tools": ["loki.search_errors", "docker.get_container_logs"]
    },
    {
        "id": "agent-5",
        "name": "Incident Correlation Agent",
        "responsibility": "Groups related metric, log, and trace alerts across dependency chains.",
        "default_task": "Correlating multi-modal alerts",
        "default_tools": ["correlator.group_signals", "otel.filter_anomalous_spans"]
    },
    {
        "id": "agent-6",
        "name": "Root Cause Analysis Agent",
        "responsibility": "Synthesizes verified telemetry, logs, and traces into evidence-backed RCA reports.",
        "default_task": "Synthesizing strictly grounded RCA",
        "default_tools": ["evidence.synthesize", "llm.synthesize_rca"]
    },
    {
        "id": "agent-7",
        "name": "Knowledge & RAG Agent",
        "responsibility": "Queries ChromaDB it_runbooks and historical incidents via dense vector similarity.",
        "default_task": "Semantic retrieval over it_runbooks",
        "default_tools": ["chroma.query_runbooks", "embeddings.encode"]
    },
    {
        "id": "agent-8",
        "name": "Service Dependency Agent",
        "responsibility": "Traverses directed service dependency graphs to calculate cascading blast radius.",
        "default_task": "Graph traversal & blast radius analysis",
        "default_tools": ["db.query_dependencies", "graph.bfs_blast_radius"]
    },
    {
        "id": "agent-9",
        "name": "Deployment Analysis Agent",
        "responsibility": "Audits container restarts, image updates, and deployment registry events.",
        "default_task": "Inspecting recent deployments & restarts",
        "default_tools": ["docker.list_containers", "db.query_deployment_events"]
    },
    {
        "id": "agent-10",
        "name": "Security and Risk Assessment Agent",
        "responsibility": "Scores operational blast radius risk and enforces human approval gates.",
        "default_task": "Evaluating operational risk matrix",
        "default_tools": ["db.query_node_criticality", "policy.evaluate_approval_gate"]
    },
    {
        "id": "agent-11",
        "name": "Remediation Planning Agent",
        "responsibility": "Generates structured remediation plans with preconditions, rollbacks, and verification.",
        "default_task": "Formulating recovery & rollback plan",
        "default_tools": ["rag.select_procedure", "planner.build_rollback_plan"]
    },
    {
        "id": "agent-12",
        "name": "Autonomous Execution Agent",
        "responsibility": "Executes approved actions through strictly allowlisted infrastructure connectors.",
        "default_task": "Enforcing tool allowlist & execution",
        "default_tools": ["allowlist.restart_container", "allowlist.stop_stress_task"]
    },
    {
        "id": "agent-13",
        "name": "Validation and Recovery Agent",
        "responsibility": "Compares pre/post metrics statistically and triggers automatic rollback on failure.",
        "default_task": "Verifying post-remediation recovery",
        "default_tools": ["collector.collect_snapshot", "baseline.verify"]
    },
    {
        "id": "agent-14",
        "name": "Simulation Agent",
        "responsibility": "Simulates pre-remediation blast radius and reversibility before action execution.",
        "default_task": "Running what-if propagation check",
        "default_tools": ["graph_ranker.simulate_failure_propagation"]
    },
    {
        "id": "agent-15",
        "name": "Database Investigation Agent",
        "responsibility": "Inspects live read-only DB targets, query latency, and pool saturation.",
        "default_task": "Auditing connected database health",
        "default_tools": ["database_targets.inspect"]
    },
    {
        "id": "agent-16",
        "name": "Network Investigation Agent",
        "responsibility": "Checks DNS resolution, ICMP/TCP reachability, and HTTP/TLS probe failures.",
        "default_task": "Auditing network probes & endpoints",
        "default_tools": ["network_probes.inspect", "endpoints.inspect"]
    },
    {
        "id": "agent-17",
        "name": "Security Investigation Agent",
        "responsibility": "Scans audit logs for auth brute-force attempts and RBAC policy denials.",
        "default_task": "Scanning 15m security audit window",
        "default_tools": ["audit_logs.scan_auth"]
    },
    {
        "id": "agent-18",
        "name": "Learning and Knowledge Agent",
        "responsibility": "Indexes verified resolutions and outcome metrics back into ChromaDB RAG.",
        "default_task": "Updating operational knowledge base",
        "default_tools": ["chromadb.index_historical_incident"]
    }
]


@router.get("/")
def list_agents(db: Session = Depends(get_db)):
    """Retrieve all 13 agents enriched with real AgentExecution stats from the database."""
    roster = []
    for meta in AGENTS_CATALOG:
        aid = meta["id"]
        total_runs = db.query(func.count(AgentExecution.id)).filter(AgentExecution.agent_id == aid).scalar() or 0
        avg_dur = db.query(func.avg(AgentExecution.duration_ms)).filter(AgentExecution.agent_id == aid).scalar()
        err_cnt = db.query(func.count(AgentExecution.id)).filter(
            AgentExecution.agent_id == aid, AgentExecution.status == "FAILED"
        ).scalar() or 0

        latest = db.query(AgentExecution).filter(
            AgentExecution.agent_id == aid
        ).order_by(AgentExecution.started_at.desc()).first()

        roster.append({
            "id": aid,
            "name": meta["name"],
            "responsibility": meta["responsibility"],
            "status": latest.status if latest and latest.status == "RUNNING" else ("ERROR" if latest and latest.status == "FAILED" else "ONLINE"),
            "current_task": latest.current_task if latest else meta["default_task"],
            "tool_calls": latest.tool_calls_json if (latest and latest.tool_calls_json) else meta["default_tools"],
            "total_runs": total_runs,
            "avg_duration_ms": round(float(avg_dur), 2) if avg_dur is not None else 0.0,
            "errors_count": err_cnt,
            "last_input": latest.input_summary if latest else None,
            "last_output": latest.output_summary if latest else None,
            "last_error": latest.error_message if latest else None,
            "last_activity": latest.completed_at.isoformat() if (latest and latest.completed_at) else None
        })

    recent_executions = db.query(AgentExecution).order_by(AgentExecution.started_at.desc()).limit(20).all()
    return {
        "agents": roster,
        "recent_executions": [
            {
                "id": ex.id,
                "agent_id": ex.agent_id,
                "agent_name": ex.agent_name,
                "incident_id": ex.incident_id,
                "status": ex.status,
                "current_task": ex.current_task,
                "output_summary": ex.output_summary,
                "duration_ms": ex.duration_ms,
                "started_at": ex.started_at.isoformat() if ex.started_at else None
            }
            for ex in recent_executions
        ]
    }
