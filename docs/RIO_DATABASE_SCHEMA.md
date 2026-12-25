# RIO Database Schema & Migration Reference

Detailed table definitions and retention rules are maintained in [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md).

## Storage Roles (Zero Paid Services)
- **SQLite (WAL Mode, `busy_timeout=15000ms`) / PostgreSQL (`DATABASE_URL`)**: Transactional store for users, nodes, `node_metrics_snapshots`, `process_samples`, `watched_applications`, `database_targets`, `network_probes`, incidents, alerts, RCA reports, plans, approvals, executions, agent executions, audit logs, and chaos experiments.
- **ChromaDB (`./data/chroma_db`, collection `it_runbooks`)**: Local SentenceTransformer (`all-MiniLM-L6-v2`) dense vector memory for runbooks and historical incident resolutions.
- **Rolling Memory & Event Ring Buffers**: `RealTelemetryCollector.history`, `ApplicationProcessMonitor.process_history`, and `TelemetryEventBus._history` hold fast real-time sliding windows without hammering disk.
- **Backups**: Online non-blocking snapshot utility via `python scripts/backup_db.py` (`sqlite3.Connection.backup` / `pg_dump` + ChromaDB ZIP archive).
