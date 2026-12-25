# RIO / NEXUS AI — API Documentation

**Base URL**: `http://localhost:8888`  
**OpenAPI Docs**: `http://localhost:8888/docs`  
**WebSocket Stream**: `ws://localhost:8888/ws/events`

---

## 1. Core & Observability Endpoints
| Method | Path | Description | Auth |
|---|---|---|---|
| `GET` | `/health` | Service liveness check (`status`, `timestamp`, `platform`) | Public |
| `GET` | `/metrics` | Prometheus exposition metrics (`nexus_host_cpu_percent`, `nexus_active_incidents`, etc.) | Public |
| `WS` | `/ws/events` | Real-time broadcast (`telemetry_tick`, `agent_activity`, `new_incident`, `incident_updated`, `incident_resolved`) | Public |

## 2. Authentication & RBAC (`/api/auth`)
| Method | Path | Description | Body / Params |
|---|---|---|---|
| `POST` | `/api/auth/login` | Authenticate user and return signed HS256 JWT | `{ username, password }` |
| `GET` | `/api/auth/me` | Return current user identity & role | Bearer token |
| `POST` | `/api/auth/register` | Admin-only user creation | `{ username, password, role }` |

## 3. Command Center Overview (`/api/overview`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/overview/` | Real incident counts, node availability %, MTTD/MTTR, auto-resolution %, live telemetry snapshot, recent audit logs |

## 4. Infrastructure & Endpoints (`/api/infrastructure`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/infrastructure/nodes` | Registered nodes in `infrastructure_nodes` |
| `GET` | `/api/infrastructure/host/live` | Real `psutil` host identity, CPU, memory, disk, network I/O, top processes |
| `GET` | `/api/infrastructure/metrics/history` | Rolling time-series telemetry buffer (`?limit=60`) |
| `GET` | `/api/infrastructure/metrics/live` | Combined `psutil` + Prometheus PromQL live snapshot |
| `GET` | `/api/infrastructure/containers` | Real Docker containers list |
| `GET` | `/api/infrastructure/containers/{container_id}/stats` | Real container CPU/memory stats |
| `POST` | `/api/infrastructure/containers/{container_id}/restart` | Restart real Docker container (audited) |
| `GET` | `/api/infrastructure/endpoints` | List Blackbox HTTP/SSL/DNS monitored endpoints |
| `POST` | `/api/infrastructure/endpoints` | Register and probe new endpoint (`{ name, url }`) |
| `DELETE` | `/api/infrastructure/endpoints/{endpoint_id}` | Remove monitored endpoint |
| `GET` | `/api/infrastructure/kubernetes/pods` | List Kubernetes pods (`?namespace=default`) |
| `GET` | `/api/infrastructure/kubernetes/nodes` | Check Kubernetes node pressure conditions |

## 5. Incidents & Chaos (`/api/incidents`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/incidents/` | Filterable incident list (`?status=&severity=&search=&limit=50`) |
| `GET` | `/api/incidents/{incident_id}` | Deep-dive: alerts, events, logs, metrics, traces, RCA, plan, approvals, executions, agent runs |
| `POST` | `/api/incidents/trigger-investigation/{incident_id}` | Run full 13-agent LangGraph investigation and persist outputs |
| `POST` | `/api/incidents/simulate` | Controlled chaos injection + full 13-agent investigation |
| `GET` | `/api/incidents/chaos/scenarios` | Supported chaos scenario catalog |
| `POST` | `/api/incidents/chaos/stress-test` | Trigger CPU or memory stress (`?scenario=&duration_seconds=`) |

## 6. AI Agents, Topology & Remediation
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/agents/` | All 13 agent statuses, real run counts, avg durations, tool calls, and recent executions |
| `GET` | `/api/topology/` | React Flow graph nodes and edges from DB + active incident blast radius |
| `POST` | `/api/topology/dependencies` | Register directed dependency (`{ upstream_service, downstream_service, dependency_type, is_critical }`) |
| `GET` | `/api/remediation/plans` | List remediation plans (`?status=ALL\|PENDING\|VERIFIED`) |
| `POST` | `/api/remediation/approve/{plan_id}` | Approve, execute allowlisted action, verify recovery or trigger rollback |
| `POST` | `/api/remediation/reject/{plan_id}` | Reject plan and escalate incident |
| `POST` | `/api/remediation/rollback/{plan_id}` | Trigger rollback for a plan |

## 7. Knowledge, Analytics, Audit & Integrations
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/knowledge/runbooks` | List all documents in ChromaDB `it_runbooks` |
| `POST` | `/api/knowledge/runbooks` | Index a new operational runbook into ChromaDB |
| `POST` | `/api/knowledge/search` | Semantic vector search (`{ query, category, n_results }`) |
| `GET` | `/api/analytics/` | DB-computed MTTD, MTTR, success rate, frequency, severity distribution, agent performance |
| `GET` | `/api/audit/` | Filterable audit log (`?actor=&action=&limit=100`) |
| `GET` | `/api/integrations/status` | Concurrent live health probes for Prometheus, Loki, Docker, OTel, Blackbox, K8s, Ollama |
| `PUT` | `/api/integrations/{integration_id}` | Update and persist integration endpoint URL |

## 8. RIO 2.0 Implemented Endpoints

### Multi-Node RIO Agents (`/api/nodes`)
| Method | Path | Description | Auth |
|---|---|---|---|
| `POST` | `/api/nodes/register` | Register remote Windows/Linux node & issue one-time token (stored as SHA-256 hash) | User |
| `POST` | `/api/nodes/heartbeat` | Receive live heartbeat + node metadata from `rio_agent.py` | Node Bearer Token |
| `POST` | `/api/nodes/telemetry` | Ingest host metrics & top OS processes from remote `rio_agent.py` | Node Bearer Token |
| `GET` | `/api/nodes/` | List registered nodes, OS platform, status (`ONLINE`/`OFFLINE`), last heartbeat | Public |
| `GET` | `/api/nodes/{node_name}/history` | Retrieve time-series `NodeMetricsSnapshot` history | Public |
| `DELETE` | `/api/nodes/{node_id}` | Remove registered node | User |

### Application & Process Explorer (`/api/applications`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/applications/processes` | Real OS process telemetry (`pid`, `cpu_percent`, `memory_mb`, `status`, `uptime_seconds`) |
| `GET` | `/api/applications/processes/{process_name}/history` | Rolling CPU/Memory history + SQL snapshots for a process |
| `GET` | `/api/applications/services` | OS background service states (`win_service_iter` / `systemctl`) |
| `GET` | `/api/applications/watched` | List applications watched for unexpected exit/crash |
| `POST` | `/api/applications/watched` | Register a critical application on crash watchlist |
| `DELETE` | `/api/applications/watched/{watch_id}` | Remove watched application |

### Database Monitoring (`/api/databases`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/databases/` | List configured DB targets & statuses (no credentials returned) |
| `POST` | `/api/databases/` | Register read-only PostgreSQL/MySQL/Redis/MongoDB/SQLite target (`password_env_var` only) |
| `POST` | `/api/databases/{db_id}/probe` | Execute immediate read-only connectivity/latency/storage probe |
| `DELETE` | `/api/databases/{db_id}` | Remove database target |

### Network Intelligence (`/api/network`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/network/interfaces` | Real host network interfaces, IPv4s, RX/TX MB, drop counters |
| `GET` | `/api/network/probes` | Recent DNS/TCP/ICMP probes persisted in SQL |
| `POST` | `/api/network/probe` | Execute on-demand DNS resolution, TCP port check, and ICMP ping probe |
| `POST` | `/api/network/traceroute` | Execute validated traceroute/tracert diagnostic against host |

### Isolated Chaos Lab & Research Evaluation (`/api/chaos`)
| Method | Path | Description |
|---|---|---|
| `GET` | `/api/chaos/scenarios` | Catalog of isolated non-production test scenarios (`CONTROLLED_TEST_ENVIRONMENT`) |
| `GET` | `/api/chaos/experiments` | List persisted `ChaosExperiment` MTTD/MTTR/RCA records |
| `POST` | `/api/chaos/experiments/run` | Execute isolated chaos test (`cpu_overload`, `memory_pressure`, `database_unavailability`, `endpoint_outage`, `dependency_cascade`, `agent_disconnection`) |
| `GET` | `/api/chaos/benchmark` | Return 4-stage comparative AIOps benchmark matrix (`CONTROLLED_LABELED_BENCHMARK`) |
| `POST` | `/api/chaos/benchmark/run` | Re-run comparative benchmark & update `docs/RESEARCH_RESULTS.md` |

### Additional Kubernetes Endpoints (`/api/infrastructure/kubernetes`)
- `GET /api/infrastructure/kubernetes/namespaces`
- `GET /api/infrastructure/kubernetes/deployments`
- `GET /api/infrastructure/kubernetes/services`
