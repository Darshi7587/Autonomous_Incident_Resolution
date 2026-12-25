import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey, JSON
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def generate_uuid() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    username = Column(String(64), unique=True, nullable=False, index=True)
    hashed_password = Column(String(256), nullable=False)
    role = Column(String(32), default="operator")  # admin, operator, auditor
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class InfrastructureNode(Base):
    __tablename__ = "infrastructure_nodes"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(128), unique=True, nullable=False, index=True)
    node_type = Column(String(64), nullable=False)  # host, container, service, database, remote_node
    status = Column(String(32), default="ONLINE")  # ONLINE, DEGRADED, OFFLINE, STANDBY
    ip_address = Column(String(64), nullable=True)
    os_platform = Column(String(128), nullable=True)
    agent_version = Column(String(32), nullable=True)
    is_remote = Column(Boolean, default=False)
    node_token_hash = Column(String(128), nullable=True)
    last_heartbeat = Column(DateTime, nullable=True)
    host_group = Column(String(64), default="default")
    labels_json = Column(JSON, default=dict)
    metadata_json = Column(JSON, default=dict)
    last_seen = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ServiceDependency(Base):
    __tablename__ = "service_dependencies"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    upstream_service = Column(String(128), nullable=False, index=True)
    downstream_service = Column(String(128), nullable=False, index=True)
    dependency_type = Column(String(64), default="HTTP_API")  # HTTP_API, GRPC, DATABASE, QUEUE, VECTOR_STORE
    is_critical = Column(Boolean, default=True)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    fingerprint = Column(String(128), nullable=False, index=True)
    incident_id = Column(String(36), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(256), nullable=False)
    severity = Column(String(32), default="WARNING")  # INFO, WARNING, CRITICAL
    metric_name = Column(String(128), nullable=False)
    current_value = Column(Float, nullable=False)
    baseline_value = Column(Float, nullable=True)
    anomaly_score = Column(Float, nullable=True)
    source = Column(String(64), default="prometheus")
    status = Column(String(32), default="ACTIVE")  # ACTIVE, CORRELATED, RESOLVED
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    incident = relationship("Incident", back_populates="alerts")


class Incident(Base):
    __tablename__ = "incidents"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    severity = Column(String(32), default="MEDIUM")  # LOW, MEDIUM, HIGH, CRITICAL
    priority = Column(String(32), default="P2")      # P1, P2, P3, P4
    status = Column(String(32), default="NEW")       # NEW, INVESTIGATING, RCA_COMPLETED, AWAITING_APPROVAL, REMEDIATING, VERIFYING, RESOLVED, ESCALATED, ROLLED_BACK
    source = Column(String(64), default="AI_ANOMALY_DETECTION")
    affected_resources = Column(JSON, default=list)
    detection_time = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    first_alert_time = Column(DateTime, nullable=True)
    resolved_time = Column(DateTime, nullable=True)
    assigned_agent = Column(String(64), default="Incident Correlation Agent")
    rca_summary = Column(Text, nullable=True)
    confidence_score = Column(Float, default=0.0)

    alerts = relationship("Alert", back_populates="incident")
    events = relationship("IncidentEvent", back_populates="incident", cascade="all, delete-orphan")
    rca_reports = relationship("RCAReport", back_populates="incident", cascade="all, delete-orphan")
    remediation_plans = relationship("RemediationPlan", back_populates="incident", cascade="all, delete-orphan")
    agent_executions = relationship("AgentExecution", back_populates="incident", cascade="all, delete-orphan")


class IncidentEvent(Base):
    __tablename__ = "incident_events"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    event_type = Column(String(64), nullable=False)
    message = Column(Text, nullable=False)
    agent_name = Column(String(64), nullable=True)
    payload_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    incident = relationship("Incident", back_populates="events")


class AgentExecution(Base):
    __tablename__ = "agent_executions"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    agent_id = Column(String(32), nullable=False, index=True)
    agent_name = Column(String(128), nullable=False)
    incident_id = Column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=True, index=True)
    status = Column(String(32), default="COMPLETED")  # RUNNING, COMPLETED, FAILED
    current_task = Column(String(256), nullable=True)
    input_summary = Column(Text, nullable=True)
    output_summary = Column(Text, nullable=True)
    tool_calls_json = Column(JSON, default=list)
    duration_ms = Column(Float, default=0.0)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    completed_at = Column(DateTime, nullable=True)

    incident = relationship("Incident", back_populates="agent_executions")


class RCAReport(Base):
    __tablename__ = "rca_reports"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    root_cause_hypothesis = Column(Text, nullable=False)
    supporting_evidence_json = Column(JSON, default=list)
    affected_services_json = Column(JSON, default=list)
    confidence_score = Column(Float, default=0.0)
    impact_assessment = Column(Text, nullable=True)
    llm_model_used = Column(String(64), nullable=True)
    structured_rca_json = Column(JSON, default=dict)
    alternative_hypotheses_json = Column(JSON, default=list)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    incident = relationship("Incident", back_populates="rca_reports")


class RemediationPlan(Base):
    __tablename__ = "remediation_plans"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    incident_id = Column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    action_name = Column(String(128), nullable=False)
    target_resource = Column(String(128), nullable=False)
    parameters_json = Column(JSON, default=dict)
    risk_level = Column(String(32), default="MEDIUM")  # LOW, MEDIUM, HIGH, CRITICAL
    preconditions = Column(JSON, default=list)
    rollback_procedure = Column(Text, nullable=True)
    verification_criteria = Column(Text, nullable=True)
    reason = Column(Text, nullable=True)
    expected_result = Column(Text, nullable=True)
    status = Column(String(32), default="PENDING")  # PENDING, APPROVED, REJECTED, EXECUTED, VERIFIED, FAILED, ROLLED_BACK
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    incident = relationship("Incident", back_populates="remediation_plans")
    approval_requests = relationship("ApprovalRequest", back_populates="plan", cascade="all, delete-orphan")
    execution_records = relationship("ExecutionRecord", back_populates="plan", cascade="all, delete-orphan")


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    plan_id = Column(String(36), ForeignKey("remediation_plans.id", ondelete="CASCADE"), nullable=False)
    incident_id = Column(String(36), nullable=False)
    status = Column(String(32), default="PENDING")  # PENDING, APPROVED, REJECTED
    requested_by = Column(String(64), default="Security & Risk Assessment Agent")
    approved_by = Column(String(64), nullable=True)
    risk_level = Column(String(32), default="MEDIUM")
    comments = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    plan = relationship("RemediationPlan", back_populates="approval_requests")


class ExecutionRecord(Base):
    __tablename__ = "execution_records"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    plan_id = Column(String(36), ForeignKey("remediation_plans.id", ondelete="CASCADE"), nullable=False)
    incident_id = Column(String(36), nullable=False)
    action = Column(String(128), nullable=False)
    target = Column(String(128), nullable=False)
    exit_code = Column(Integer, default=0)
    stdout = Column(Text, nullable=True)
    stderr = Column(Text, nullable=True)
    duration_ms = Column(Float, default=0.0)
    status = Column(String(32), default="SUCCESS")  # SUCCESS, FAILED, ROLLED_BACK
    pre_metrics_json = Column(JSON, default=dict)
    post_metrics_json = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    plan = relationship("RemediationPlan", back_populates="execution_records")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    actor = Column(String(64), nullable=False)
    action = Column(String(128), nullable=False)
    target_type = Column(String(64), nullable=False)
    target_id = Column(String(128), nullable=True)
    details_json = Column(JSON, default=dict)
    ip_address = Column(String(64), default="127.0.0.1")


class IntegrationConfig(Base):
    __tablename__ = "integration_configs"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(64), unique=True, nullable=False)
    integration_type = Column(String(64), nullable=False)
    endpoint_url = Column(String(256), nullable=False)
    is_active = Column(Boolean, default=True)
    last_health_check = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    health_status = Column(String(32), default="UNKNOWN")


class MonitoredEndpoint(Base):
    __tablename__ = "monitored_endpoints"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(128), unique=True, nullable=False)
    url = Column(String(512), nullable=False)
    target_type = Column(String(32), default="HTTP")  # HTTP, TCP
    last_status_code = Column(Integer, nullable=True)
    last_latency_ms = Column(Float, nullable=True)
    ssl_days_remaining = Column(Integer, nullable=True)
    dns_resolved = Column(Boolean, default=True)
    is_healthy = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)
    last_checked = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class TraceSpan(Base):
    __tablename__ = "trace_spans"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    trace_id = Column(String(64), nullable=False, index=True)
    span_id = Column(String(32), nullable=False)
    service_name = Column(String(128), nullable=False, index=True)
    operation = Column(String(256), nullable=False)
    status_code = Column(Integer, default=200)
    duration_ms = Column(Float, default=0.0)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class DeploymentEvent(Base):
    __tablename__ = "deployment_events"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    service_name = Column(String(128), nullable=False, index=True)
    version_tag = Column(String(128), nullable=False)
    change_type = Column(String(64), default="IMAGE_UPDATE")  # IMAGE_UPDATE, CONFIG_CHANGE, CONTAINER_RESTART
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class NodeMetricsSnapshot(Base):
    __tablename__ = "node_metrics_snapshots"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    node_name = Column(String(128), nullable=False, index=True)
    cpu_pct = Column(Float, default=0.0)
    memory_pct = Column(Float, default=0.0)
    disk_pct = Column(Float, default=0.0)
    net_kbps = Column(Float, default=0.0)
    process_count = Column(Integer, default=0)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class ProcessSample(Base):
    __tablename__ = "process_samples"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    node_name = Column(String(128), nullable=False, index=True)
    pid = Column(Integer, nullable=False)
    process_name = Column(String(128), nullable=False, index=True)
    cpu_pct = Column(Float, default=0.0)
    memory_mb = Column(Float, default=0.0)
    memory_pct = Column(Float, default=0.0)
    status = Column(String(32), default="running")
    uptime_seconds = Column(Float, default=0.0)
    num_threads = Column(Integer, default=1)
    timestamp = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class WatchedApplication(Base):
    __tablename__ = "watched_applications"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    process_name = Column(String(128), unique=True, nullable=False)
    node_name = Column(String(128), nullable=True)
    last_known_status = Column(String(32), default="UNKNOWN")  # RUNNING, STOPPED, CRASHED
    last_seen = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class DatabaseTarget(Base):
    __tablename__ = "database_targets"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(128), unique=True, nullable=False)
    db_type = Column(String(32), nullable=False)  # sqlite, postgresql, redis, mysql, mariadb, mongodb
    host = Column(String(128), default="127.0.0.1")
    port = Column(Integer, nullable=True)
    db_name = Column(String(128), nullable=True)
    username = Column(String(128), nullable=True)
    password_env_var = Column(String(128), nullable=True)  # Name of env var holding DB password
    file_path = Column(String(512), nullable=True)
    status = Column(String(32), default="UNKNOWN")
    latency_ms = Column(Float, nullable=True)
    active_connections = Column(Integer, nullable=True)
    max_connections = Column(Integer, nullable=True)
    pool_utilization_pct = Column(Float, nullable=True)
    storage_mb = Column(Float, nullable=True)
    details_json = Column(JSON, default=dict)
    last_checked = Column(DateTime, nullable=True)


class NetworkProbe(Base):
    __tablename__ = "network_probes"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    target_host = Column(String(256), unique=True, nullable=False)
    port = Column(Integer, default=80)
    reachable = Column(Boolean, default=True)
    avg_latency_ms = Column(Float, nullable=True)
    packet_loss_pct = Column(Float, default=0.0)
    dns_resolved = Column(Boolean, default=True)
    tcp_connected = Column(Boolean, default=True)
    last_error = Column(Text, nullable=True)
    last_checked = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ChaosExperiment(Base):
    __tablename__ = "chaos_experiments"
    id = Column(String(36), primary_key=True, default=generate_uuid)
    scenario = Column(String(64), nullable=False)
    target = Column(String(128), nullable=False)
    incident_id = Column(String(36), nullable=True)
    status = Column(String(32), default="RUNNING")
    mttd_seconds = Column(Float, nullable=True)
    mttr_seconds = Column(Float, nullable=True)
    rca_summary = Column(Text, nullable=True)
    recovery_verified = Column(Boolean, default=False)
    started_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    completed_at = Column(DateTime, nullable=True)

