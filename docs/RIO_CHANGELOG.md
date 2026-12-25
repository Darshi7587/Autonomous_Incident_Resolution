# RIO Changelog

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
