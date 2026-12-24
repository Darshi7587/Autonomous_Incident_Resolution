# RIO / NEXUS AI — API Documentation

**Base URL**: `http://localhost:8000`  
**OpenAPI Docs**: `http://localhost:8000/docs`  
**WebSocket Stream**: `ws://localhost:8000/ws/events`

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

---

## Planned RIO 2.0 API Extensions
- `POST /api/nodes/register`, `POST /api/nodes/heartbeat`, `POST /api/nodes/telemetry`, `GET /api/nodes/{id}/processes` (Phase 3–4)
- `GET /api/databases/`, `POST /api/databases/`, `GET /api/databases/{id}/metrics` (Phase 5)
- `GET /api/network/matrix`, `POST /api/network/probe` (Phase 7)
- `POST /api/chaos/experiments/run`, `GET /api/chaos/experiments` (Phase 11)
