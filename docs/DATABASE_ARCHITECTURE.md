# RIO / NEXUS AI 2.0 — Database Architecture

---

## 1. Storage Strategy & Justification

Each storage engine serves a distinct, non-redundant responsibility using 100% free software:

| Store | Role | Why Justified | Failure Handling |
|---|---|---|---|
| **SQLite** (`./data/nexus_ai.db`) | Lightweight local dev/testing relational store | Zero-config single-file persistence for student/laptop demos | Automatic schema creation via SQLAlchemy `init_db()` |
| **PostgreSQL** (Production primary) | Structured relational entities, multi-node concurrency, ACID transactions | Handles concurrent node heartbeats, incident state machine, audit logs | Health check + fallback guidance; same SQLAlchemy models |
| **ChromaDB** (`./data/chroma_db`) | Semantic vector index (`it_runbooks`) for runbooks & historical incidents | Dense similarity retrieval with local `all-MiniLM-L6-v2` embeddings | Deterministic n-gram hashing fallback if weights unavailable |
| **Prometheus** (`:9090`) | High-frequency time-series metric TSDB | Purpose-built for PromQL range aggregations; prevents SQL bloat | Local `psutil` ring buffer (180 samples) keeps UI live if offline |
| **Redis** *(Planned Phase 2/5)* | Transient node heartbeat cache, rate-limit counters, task coordination | Sub-ms TTL keys for node liveness without heavy SQL writes | In-memory Python dict/deque fallback if Redis is not running |
| **Neo4j Community** *(Optional Phase 9)* | Deep multi-hop infrastructure dependency graph | Native Cypher path traversal for large enterprise topologies | Built-in SQL `service_dependencies` + NetworkX graph engine |

---

## 2. Relational Schema (`backend/database/models.py`)

### Core Tables (Existing)
- **`users`**: `id (PK)`, `username (UNIQUE, INDEX)`, `hashed_password`, `role`, `is_active`, `created_at`
- **`infrastructure_nodes`**: `id (PK)`, `name (UNIQUE, INDEX)`, `node_type`, `status`, `ip_address`, `metadata_json`, `last_seen` *(Planned RIO 2.0 columns: `node_token_hash`, `os_platform`, `agent_version`, `last_heartbeat`, `is_remote`)*
- **`service_dependencies`**: `id (PK)`, `upstream_service (INDEX)`, `downstream_service (INDEX)`, `dependency_type`, `is_critical`
- **`alerts`**: `id (PK)`, `fingerprint (INDEX)`, `incident_id (FK -> incidents.id)`, `title`, `severity`, `metric_name`, `current_value`, `baseline_value`, `anomaly_score`, `source`, `status`, `timestamp`
- **`incidents`**: `id (PK)`, `title`, `description`, `severity`, `priority`, `status`, `source`, `affected_resources (JSON)`, `detection_time (INDEX)`, `first_alert_time`, `resolved_time`, `assigned_agent`, `rca_summary`, `confidence_score`
- **`incident_events`**: `id (PK)`, `incident_id (FK -> incidents.id CASCADE)`, `event_type`, `message`, `agent_name`, `payload_json`, `created_at`
- **`agent_executions`**: `id (PK)`, `agent_id (INDEX)`, `agent_name`, `incident_id (FK -> incidents.id CASCADE, INDEX)`, `status`, `current_task`, `input_summary`, `output_summary`, `tool_calls_json`, `duration_ms`, `error_message`, `started_at (INDEX)`, `completed_at`
- **`rca_reports`**: `id (PK)`, `incident_id (FK -> incidents.id CASCADE)`, `root_cause_hypothesis`, `supporting_evidence_json`, `affected_services_json`, `confidence_score`, `impact_assessment`, `llm_model_used`, `created_at`
- **`remediation_plans`**: `id (PK)`, `incident_id (FK -> incidents.id CASCADE)`, `action_name`, `target_resource`, `parameters_json`, `risk_level`, `preconditions`, `rollback_procedure`, `verification_criteria`, `reason`, `expected_result`, `status`, `created_at`
- **`approval_requests`**: `id (PK)`, `plan_id (FK -> remediation_plans.id CASCADE)`, `incident_id`, `status`, `requested_by`, `approved_by`, `risk_level`, `comments`, `created_at`, `updated_at`
- **`execution_records`**: `id (PK)`, `plan_id (FK -> remediation_plans.id CASCADE)`, `incident_id`, `action`, `target`, `exit_code`, `stdout`, `stderr`, `duration_ms`, `status`, `pre_metrics_json`, `post_metrics_json`, `created_at`
- **`audit_logs`**: `id (PK)`, `timestamp (INDEX)`, `actor`, `action`, `target_type`, `target_id`, `details_json`, `ip_address`
- **`integration_configs`**: `id (PK)`, `name (UNIQUE)`, `integration_type`, `endpoint_url`, `is_active`, `last_health_check`, `health_status`
- **`monitored_endpoints`**: `id (PK)`, `name (UNIQUE)`, `url`, `target_type`, `last_status_code`, `last_latency_ms`, `ssl_days_remaining`, `dns_resolved`, `is_healthy`, `error_message`, `last_checked`
- **`trace_spans`**: `id (PK)`, `trace_id (INDEX)`, `span_id`, `service_name (INDEX)`, `operation`, `status_code`, `duration_ms`, `timestamp (INDEX)`
- **`deployment_events`**: `id (PK)`, `service_name (INDEX)`, `version_tag`, `change_type`, `details`, `timestamp (INDEX)`

### Planned Schema Extensions (RIO 2.0)
- **`node_metrics_snapshots`**: Compact 1-minute downsampled node telemetry (`node_id`, `cpu_pct`, `mem_pct`, `disk_pct`, `net_kbps`, `timestamp`) with 7-day retention pruning.
- **`process_metrics`**: Tracked application/process resource history (`node_id`, `pid`, `process_name`, `cpu_pct`, `mem_mb`, `status`, `uptime_sec`, `timestamp`).
- **`database_targets`**: Monitored DB connections (`name`, `db_type`, `host`, `port`, `db_name`, `status`, `latency_ms`, `active_connections`, `storage_mb`, `last_checked`) — credentials stored in env/secret refs, never returned in API responses.
- **`network_probes`**: Node-to-node ping/latency/packet-loss/DNS measurements (`source_node`, `target_node`, `latency_ms`, `packet_loss_pct`, `dns_ok`, `timestamp`).
- **`chaos_experiments`**: Recorded failure-injection experiments (`scenario`, `target`, `started_at`, `detected_at`, `resolved_at`, `mttd_s`, `mttr_s`, `rca_correct`, `recovery_verified`).

---

## 3. Retention & Backup Policy
- **Time-series metrics & process samples**: Retain granular samples in RAM ring buffers (`180` points) and downsampled SQLite/PostgreSQL snapshots for `7 days`.
- **Incidents, RCA, Executions & Audit Logs**: Permanent retention for historical RAG learning and compliance.
- **Backups**: Scheduled `pg_dump` (PostgreSQL) or `.backup` online copy (SQLite) + `data/chroma_db` archive via `scripts/backup_db.py` (Phase 2).
