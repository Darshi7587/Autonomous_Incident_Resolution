# RIO Universal Infrastructure Connector & Integration Guide

## 1. Plugin-Based Collector Architecture
All collectors implement `ConnectorPlugin` (`backend/integrations/connectors.py`) managed by `collector_registry`:
- **OS Host & Process Collector (`os_host`)**: Local/remote CPU, RAM, disk, network, processes, and services (`psutil`). Always active.
- **Docker Engine (`docker_runtime`)**: Container discovery, resource stats, logs, and allowlisted restarts. Reports `OFFLINE` honestly when Docker daemon is stopped.
- **Kubernetes API (`kubernetes`)**: Cluster health, namespaces, pods, deployments, services, and `CrashLoopBackOff` detection. Reports `DISCONNECTED` unless `KUBERNETES_API_URL` / in-cluster SA is configured.
- **Web & App Runtimes (`web_app_runtimes`)**: Identifies Nginx, Apache (`httpd`/`apache2`), IIS (`w3wp.exe`), Node.js, Python, and Java runtimes cleanly.
- **Databases (`databases`)**: Read-only probes for SQLite, PostgreSQL, MySQL/MariaDB, Redis, MongoDB, and Microsoft SQL Server (`mssql`). Passwords are resolved exclusively via server-side environment variables (`password_env_var`).
- **Cloud Connectors (`cloud_providers`)**: Optional AWS (`AWS_ACCESS_KEY_ID`/`AWS_PROFILE`), Azure (`AZURE_SUBSCRIPTION_ID`), and GCP (`GCP_PROJECT_ID`). Reports `UNCONFIGURED` cleanly without inventing cloud costs.
- **Security Monitor (`security_events`)**: Tracks `AUTH_LOGIN_FAILED` / `RBAC_DENIED` bursts from `AuditLog` and optional Wazuh API (`WAZUH_API_URL`).

## 2. Managing Plugins via API
- `GET /api/integrations/plugins` — Inspect all plugin statuses, errors, and last-checked timestamps.
- `POST /api/integrations/plugins/{plugin_id}/test` — Execute on-demand connectivity validation.
- `PUT /api/integrations/plugins/{plugin_id}/toggle` — Enable/disable a plugin cleanly without affecting core monitoring.
- `GET /api/integrations/security-events` — Retrieve failed login and RBAC denial security events.
- `GET /api/integrations/event-bus` — Inspect recent normalized `TelemetryEventBus` messages.
