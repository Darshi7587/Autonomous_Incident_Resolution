# RIO / NEXUS AI 2.0 — 13-Phase Implementation Roadmap

This roadmap governs the incremental transformation of NEXUS AI into a multi-node, dependency-aware, research-grade autonomous infrastructure intelligence platform using exclusively free, open-source technologies.

---

## Phase 1: Existing Project Audit & Architecture Specification (Current Phase)
- Inspect complete codebase, DB state, hardware resources, and live logs.
- Produce `PROJECT_ARCHITECTURE.md`, `EXISTING_FEATURE_AUDIT.md`, `IMPLEMENTATION_ROADMAP.md`, `DATABASE_ARCHITECTURE.md`, `API_DOCUMENTATION.md`, and `TESTING_STRATEGY.md`.

## Phase 2: Core Architecture, Security Hardening & Bug Fixes
- Fix `ContinuousMonitorLoop` open-incident deduplication and baseline contamination guard.
- Enforce strict JWT authentication (opt-in dev mode flag only, never silent admin bypass in production).
- Persist OpenTelemetry `TraceSpan`s to DB and add connection pooling, timeouts, and structured error reporting.
- Add `psycopg2-binary` & `redis` optional support and DB backup utility (`scripts/backup_db.py`).

## Phase 3: Multi-Node Distributed Infrastructure & RIO Node Agent
- Build standalone cross-platform `node_agent/rio_agent.py` (Linux & Windows compatible via `psutil` + `httpx`/WebSockets).
- Implement node registration, per-node API token auth, periodic signed heartbeats, offline connection-loss detection, and remote metric/process ingestion.
- Add `backend/api/routers/nodes.py` for multi-node management.

## Phase 4: Real-Time Application & Process Monitoring
- Extend host & node agent collectors to track per-process CPU %, memory %, status, uptime, thread/handle counts, and crash/exit detection (strictly non-surveillance: no keystrokes, browser history, or documents).
- Add `ProcessSample` time-series retention and `/api/applications/*` endpoints for inspecting specific process histories (e.g., Chrome, VS Code, Python, Postgres).

## Phase 5: Database & API Observability
- Implement read-only database monitors (`backend/integrations/databases/`) for SQLite, PostgreSQL (`psycopg2`), Redis (`redis`), MySQL/MariaDB (`pymysql`), and MongoDB (`pymongo`) when configured.
- Track availability, query latency, active connections, pool utilization, DB size, and replication status without storing or logging credentials in plaintext.
- Trigger incidents on failing `MonitoredEndpoint` Blackbox probes and support multi-hop OpenTelemetry trace correlation.

## Phase 6: Container & Kubernetes Intelligence
- Install/verify `docker` SDK and enhance `DockerClient` with container uptime, resource limits, healthcheck status, and OOM detection.
- Expand `KubernetesClient` with deployments, namespaces, services, `CrashLoopBackOff`, pending pods, and readiness/liveness failure detection (verified against local `kind`/`Minikube` or Docker Desktop K8s when available).

## Phase 7: Centralized Observability & Network Intelligence
- Build `backend/integrations/network/network_monitor.py` using free OS/network tools (`ping`, `traceroute`/`tracert`, DNS lookup, TCP socket connect latency, `psutil.net_if_stats()`, optional `iperf3`) and node-to-node reachability matrices.
- Unify Prometheus, Grafana, Loki, Tempo, and OTel Collector adapters with honest connection states.

## Phase 8: Advanced AI Anomaly Detection & Evaluation Pipeline
- Add change-point detection (CUSUM / EWMA shift), rolling linear trend forecasting, and model persistence/versioning (`joblib` under `./data/models/`).
- Implement contamination-free baseline updates and a reproducible benchmark suite (`evaluation/anomaly_benchmark.py`) computing Precision, Recall, F1-score, and False-Positive Rate on labelled test traces.

## Phase 9: Dependency-Aware Root Cause Analysis & Historical Intelligence
- Upgrade `ServiceDependencyAgent` and `RootCauseAnalysisAgent` with weighted topological root-cause ranking (scoring upstream originators above downstream cascade symptoms).
- Optional Neo4j Community integration (`NEO4J_URI`) alongside built-in SQL/NetworkX graph engine.
- Enhance ChromaDB historical incident matching with context similarity gating and prior recovery outcome scoring.

## Phase 10: Safe Autonomous Self-Healing & Real Rollback
- Extend allowlisted executors (`restart_container`, `stop_stress_task`, `clear_disk_cache`, `reload_service`, authorized SSH/Ansible playbook runner, safe test-process restart, agent reconnect).
- Implement genuine compensating rollback procedures (e.g., config restore, scale-back, service revert) and post-remediation validation across metrics, logs, and probes.

## Phase 11: Controlled Chaos Engineering & Research Experiments
- Build isolated Docker Compose / local fault-injection runner (`chaos_lab/`) covering CPU overload, memory pressure, disk pressure, DB connection exhaustion, DB downtime, app crash, container stop, API timeout, latency/packet loss, DNS failure, and agent disconnect.
- Run controlled experiments comparing: (1) Static thresholds, (2) Statistical/ML anomaly detection, (3) Dependency-aware RCA, (4) Full RIO autonomous recovery; record MTTD, MTTR, F1, RCA Top-1 accuracy, and rollback rate.

## Phase 12: Unified Real-Time Enterprise Dashboard
- Add **Application Explorer**, **Database Explorer**, **Network Explorer**, and **Chaos Lab** pages to the React frontend.
- Add explicit **Live / Historical / Test-Env / Unavailable** data freshness badges on every panel.

## Phase 13: End-to-End Integration, Load, Reliability & Security Testing
- Run full backend, frontend, multi-node agent, chaos recovery, rate-limit, auth, and load (`Locust`) test suites and publish final research report.
