# RIO Changelog

## Phase 1 (Universal Application & Process Intelligence)
- Enriched `ApplicationProcessMonitor` (`backend/monitoring/process_monitor.py`) with cached static per-PID metadata (`ppid`, `start_time`, `exe_path`, `username`), pagination/filtering (`offset`, `status`, `min_memory_mb`), grouped app baselines (`/api/applications/grouped`), parent-child hierarchy (`/api/applications/tree`), and single-PID inspection (`/api/applications/processes/detail/{pid}`).
- Upgraded `frontend/src/pages/ApplicationExplorer.jsx` with paginated tables, Grouped Apps & Baselines view, Process Tree view, Process Detail inspection modal, and privacy-conscious browser runtime visibility banner.

## Phase 0 (Audit & Defect Remediation)
- Audited full codebase (`backend/`, `frontend/`, `node_agent/`, `chaos_lab/`, `evaluation/`, `docs/`, `tests/`).
- Fixed distributed node registration prematurely marking unauthenticated remote nodes as `ONLINE` (`backend/api/routers/nodes.py` now initializes `"AGENT NOT CONNECTED"` with `last_heartbeat=None` until authenticated handshake).
- Fixed sidebar integration status staying stuck on `"Checking"` on initial timeout/failure (`frontend/src/context/AppContext.jsx`).
- Enhanced TLS verification error reporting in `BlackboxProber.probe_http` (`tls_verified` + clear diagnostic message).
- Published `docs/RIO_ARCHITECTURE.md` and `docs/RIO_IMPLEMENTATION_STATUS.md`.
