# RIO Changelog

## Observability, Safe Port Migration & Multi-Agent V2 Upgrade
- Resolved port `8000` collision with host `bulk_certificate_api` by standardizing RIO backend on configurable port `8888` across `backend/core/config.py`, `frontend/vite.config.js`, `docker-compose.yml`, `Dockerfile`, `infrastructure/prometheus/prometheus.yml`, `.env.example`, and startup/agent scripts.
- Added Docker-vs-host DNS resolution (`resolve_integration_url`), startup probe retries, live Prometheus `/api/v1/targets` health diagnostics (`/api/integrations/prometheus/targets`), and end-to-end Grafana Loki push+query verification (`POST /api/integrations/loki/verify-ingestion` & `GET /api/integrations/loki/logs`).
- Added canonical operator integration health states (`Connected`, `Disconnected`, `Degraded`, `Authentication failed`, `Configuration missing`, `Checking`, `Not configured`) and rich Configuration Center guides in `IntegrationsConfig.jsx`.
- Added multi-host `host_group`, `labels_json`, `POST /api/nodes/bulk-register`, and `PUT /api/nodes/{id}/labels` (`nodes.py`, `LiveInfrastructure.jsx`).
- Added specialist agents `DatabaseInvestigationAgent` (`agent-15`), `NetworkInvestigationAgent` (`agent-16`), `SecurityInvestigationAgent` (`agent-17`), and `LearningAgent` (`agent-18`), plus 10-question structured RCA & alternative causes (`rca_agent.py`, `IncidentIntelligence.jsx`).
- Added Knowledge RAG outcome feedback (`POST /api/knowledge/feedback`), expanded `chaos_lab/runner.py` to 13 isolated failure scenarios with start/stop controls, and added Compose profiles (`lite`, `standard`, `full`) plus `scripts/check_ports.py` and `scripts/stop_rio.*`.

## Phases 9–12 (Digital Twin UI, Business BI, Deployment Scripts & Full Docs)
- Added `GET /api/analytics/business-intelligence` (SLI, 99.5% SLO, Error Budget %, Executive Health Score, idle host efficiency, honest unconfigured cloud notice).
- Upgraded `ServiceDependencyMap.jsx` (Digital Twin What-If propagation simulator + Sync Dynamic Edges), `AnalyticsDashboard.jsx` (RIO-MAP & Reliability BI panels), and `IntegrationsConfig.jsx` (Universal Connector Plugins control grid).
- Added `scripts/setup_windows.ps1`, `scripts/setup_linux.sh`, `scripts/validate_config.py`, `.env.example` profiles (`LITE`/`STANDARD`/`FULL`), and completed all 14 `RIO_*.md` docs in `docs/`.

## Phases 6–8 (Causal RCA, Supervisor & Pre-Remediation What-If Simulation)
- Upgraded `DependencyGraphRanker` (`backend/rca/graph_ranker.py`) with `alternative_hypotheses`, explicit `causal_caveat`, and `simulate_failure_propagation()` Digital Twin blast-radius simulation.
- Added `SupervisorAgent` (`agent-0`) and `SimulationAgent` (`agent-14`) to the LangGraph workflow (`backend/workflows/orchestrator.py`) and `/api/agents/`.
- Added `/api/topology/simulate-failure/{node_name}` and `/api/topology/discover-dynamic`.

## Phase 5 (RIO-MAP Predictive Intelligence Engine)
- Implemented 5-layer `RIOMAPEngine` (`backend/detection/rio_map.py`) combining IQR/MAD, EWMA, CUSUM, `IsolationForest`, `LocalOutlierFactor(novelty=True)`, linear temporal exhaustion prediction, and composite risk calibration.
- Exposed `GET /api/analytics/rio-map`, authored `docs/RIO_PREDICTIVE_MODEL_DESIGN.md`, and verified via `tests/test_phase5_riomap.py`.

## Phases 3–4 (Universal Plugin Connectors & Telemetry Event Bus)
- Built modular `CollectorPlugin` registry (`backend/integrations/connectors.py`) covering OS Host, Docker, Kubernetes, Web/App Runtimes, Databases (added MSSQL), Optional Cloud (AWS/Azure/GCP), and Security Events (`AUTH_LOGIN_FAILED` / RBAC / optional Wazuh).
- Built async `TelemetryEventBus` (`backend/core/event_bus.py`) and wired plugin test/toggle/security/event-bus endpoints into `/api/integrations/*`.
- Created `docs/RIO_INTEGRATION_GUIDE.md` and `tests/test_phase3_connectors.py`.

## Phase 2 (Distributed RIO Node Agent & Protocol)
- Upgraded `node_agent/rio_agent.py` to v2.1.0 with deterministic `machine_id`, disk I/O KB/s, physical/logical core split, network interfaces, Docker & app summaries, agent self-health, bounded offline JSONL buffer (`.rio_offline_buffer.jsonl`), duplicate `event_id` prevention, remote config updates, and `--diagnose`.
- Added Windows/Linux install & uninstall scripts (`install_agent.ps1`, `uninstall_agent.ps1`, `install_agent.sh`, `uninstall_agent.sh`) and `docs/RIO_AGENT_GUIDE.md`.

## Phase 1 (Universal Application & Process Intelligence)
- Enriched `ApplicationProcessMonitor` (`backend/monitoring/process_monitor.py`) with cached static per-PID metadata (`ppid`, `start_time`, `exe_path`, `username`), pagination/filtering (`offset`, `status`, `min_memory_mb`), grouped app baselines (`/api/applications/grouped`), parent-child hierarchy (`/api/applications/tree`), and single-PID inspection (`/api/applications/processes/detail/{pid}`).
- Upgraded `frontend/src/pages/ApplicationExplorer.jsx` with paginated tables, Grouped Apps & Baselines view, Process Tree view, Process Detail inspection modal, and privacy-conscious browser runtime visibility banner.

## Phase 0 (Audit & Defect Remediation)
- Audited full codebase (`backend/`, `frontend/`, `node_agent/`, `chaos_lab/`, `evaluation/`, `docs/`, `tests/`).
- Fixed distributed node registration prematurely marking unauthenticated remote nodes as `ONLINE` (`backend/api/routers/nodes.py` now initializes `"AGENT NOT CONNECTED"` with `last_heartbeat=None` until authenticated handshake).
- Fixed sidebar integration status staying stuck on `"Checking"` on initial timeout/failure (`frontend/src/context/AppContext.jsx`).
- Enhanced TLS verification error reporting in `BlackboxProber.probe_http` (`tls_verified` + clear diagnostic message).
- Published `docs/RIO_ARCHITECTURE.md` and `docs/RIO_IMPLEMENTATION_STATUS.md`.
