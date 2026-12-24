# RIO / NEXUS AI 2.0 — Testing & Research Evaluation Strategy

---

## 1. Existing Automated Test Suite (`tests/`)
| Test File | Scope | Status |
|---|---|---|
| `tests/run_tests.py` | DB schema init, ChromaDB RAG search, DynamicBaselineEstimator, MultivariateAnomalyDetector | Passing |
| `tests/test_auth_rbac.py` | Password salting/hashing, JWT creation & decoding | Passing |
| `tests/test_kubernetes_client.py` | Honest disconnected state check when no cluster configured | Passing |
| `tests/test_chaos_simulator.py` | Chaos scenario catalog verification | Passing |
| `tests/test_telemetry.py` | OpenTelemetry W3C trace header propagation | Passing |
| `tests/test_e2e_pipeline.py` | Full 13-agent LangGraph investigation & DB persistence | Passing |
| `tests/test_api_integration.py` | HTTP `200 OK` checks across all 15 GET endpoints + JWT `/auth/login` | Passing |

---

## 2. Multi-Layer Testing Strategy for RIO 2.0

### A. Unit & Component Tests
- **Security & Auth**: Test unauthenticated rejection (`401`), role-restricted endpoints (`403` for `viewer`/`operator` on admin routes), expired JWT rejection, and rate-limiter `429` enforcement.
- **Node Agent & Protocol**: Test node registration token issuance, heartbeat timeout transition (`ONLINE` → `OFFLINE`), and reconnection recovery.
- **Anomaly Detection**: Test contamination-free baseline updates, CUSUM/change-point shifts, and drift detection.

### B. Real Integration Tests
- **Docker Compose Integration Environment**: Spin up `prometheus`, `loki`, `node-exporter`, `cadvisor`, `blackbox-exporter`, `postgres`, and `redis` locally in Docker and verify live scraping, PromQL queries, LogQL error extraction, and container restart recovery.
- **Database Monitoring**: Probe live local PostgreSQL, Redis, and SQLite instances for connection counts, latency, and unavailable-DB incident generation.
- **Application Monitoring**: Launch a test FastAPI/Python target process, inject CPU/memory load, verify process-level telemetry history and crash detection.

### C. Chaos Engineering & Research Benchmarks (Phase 11)
Evaluate the research hypothesis:
> *"Dependency-Aware, Risk-Constrained Autonomous Incident Detection and Self-Healing in Distributed Infrastructure."*

Run repeatable controlled experiments across **4 configurations**:
1. **Baseline 1**: Static fixed threshold alerting (`CPU > 80%`, `Mem > 85%`).
2. **Baseline 2**: Statistical & ML anomaly detection (`DynamicBaselineEstimator` + `IsolationForest` + change-point) without dependency awareness.
3. **Baseline 3**: ML anomaly detection + Dependency-Aware RCA (`ServiceDependency` topological ranking + ChromaDB RAG).
4. **Full RIO 2.0**: Dependency-Aware RCA + Risk-Constrained Self-Healing + Independent Post-Verification & Rollback.

**Measured Metrics (No Fabricated Numbers)**:
- **Detection**: Precision, Recall, F1-Score, False-Positive Rate (FPR), Mean Time to Detect (MTTD in seconds).
- **Diagnosis**: Top-1 and Top-3 Root Cause Accuracy across multi-hop cascading failures (e.g., DB outage causing API 500s).
- **Healing**: Mean Time to Recover (MTTR in seconds), Autonomous Recovery Success Rate (%), Unnecessary Action Rate (prevented by Risk Gate), Rollback Rate (%).
