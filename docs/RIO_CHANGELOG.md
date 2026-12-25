# RIO Changelog

## Phase 0 (Audit & Defect Remediation)
- Audited full codebase (`backend/`, `frontend/`, `node_agent/`, `chaos_lab/`, `evaluation/`, `docs/`, `tests/`).
- Fixed distributed node registration prematurely marking unauthenticated remote nodes as `ONLINE` (`backend/api/routers/nodes.py` now initializes `"AGENT NOT CONNECTED"` with `last_heartbeat=None` until authenticated handshake).
- Fixed sidebar integration status staying stuck on `"Checking"` on initial timeout/failure (`frontend/src/context/AppContext.jsx`).
- Enhanced TLS verification error reporting in `BlackboxProber.probe_http` (`tls_verified` + clear diagnostic message).
- Published `docs/RIO_ARCHITECTURE.md` and `docs/RIO_IMPLEMENTATION_STATUS.md`.
