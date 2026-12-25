# RIO Security & Governance Model

1. **Authentication & RBAC**: Signed HS256 JWT tokens (`admin` and `operator` roles), bcrypt password hashing (`passlib`), strict `401` enforcement when `STRICT_AUTH=True` or `ENVIRONMENT=production`, and failed login audit tracking (`AUTH_LOGIN_FAILED`).
2. **Per-Node Agent Security**: One-time `rio_node_*` tokens hashed with SHA-256 server-side; remote nodes remain `"AGENT NOT CONNECTED"` until verified handshake.
3. **No Arbitrary Shell Execution**: Agent 12 (`AutonomousExecutionAgent`) accepts only strictly allowlisted actions (`ALLOWED_ACTIONS`) with regex validation on SSH/Ansible targets and zero `shell=True`.
4. **Credential Safety**: Database passwords and optional cloud keys are resolved exclusively via server-side environment variable names—never stored in DB columns or sent to React frontend.
5. **Privacy Guarantee**: OS process telemetry captures PID, PPID, executable path, owner, CPU, and RAM only; zero keystrokes, passwords, personal files, or browser URLs/history are collected.
6. **Rate Limiting & Audit Trail**: `RateLimitMiddleware` (`300 req/min` default) + full `AuditLog` persistence for logins, failures, node registrations, approvals, rejections, and rollbacks.
