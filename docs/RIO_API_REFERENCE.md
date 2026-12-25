# RIO API Reference

All REST endpoints are prefixed with `/api` unless noted, with OpenAPI schema served at `/docs`. See [API_DOCUMENTATION.md](API_DOCUMENTATION.md) for parameter tables.

## Key Domain Groups
- **Core & Health**: `GET /health`, `GET /metrics`, `WS /ws/events`
- **Auth & RBAC**: `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/register`
- **Multi-Node Distributed Agents**: `POST /api/nodes/register`, `POST /api/nodes/heartbeat`, `POST /api/nodes/telemetry`, `PUT /api/nodes/{id}/config`, `GET /api/nodes/`, `GET /api/nodes/{name}/history`, `DELETE /api/nodes/{id}`
- **Application & Process Intelligence**: `GET /api/applications/processes`, `GET /api/applications/grouped`, `GET /api/applications/tree`, `GET /api/applications/processes/detail/{pid}`, `GET /api/applications/processes/{name}/history`, `GET /api/applications/services`, `GET/POST/DELETE /api/applications/watched`
- **Databases & Network**: `GET/POST/DELETE /api/databases/`, `POST /api/databases/{id}/probe`, `GET /api/network/interfaces`, `GET /api/network/probes`, `POST /api/network/probe`, `POST /api/network/traceroute`
- **Predictive Analytics & Business Intelligence**: `GET /api/analytics/`, `GET /api/analytics/rio-map`, `GET /api/analytics/business-intelligence`
- **Topology & Digital Twin**: `GET /api/topology/`, `POST /api/topology/dependencies`, `GET /api/topology/simulate-failure/{node_name}`, `POST /api/topology/discover-dynamic`
- **Agents, Incidents, Remediation & Knowledge**: `/api/agents/`, `/api/incidents/*`, `/api/remediation/*`, `/api/knowledge/*`, `/api/audit/`
- **Universal Connectors & Chaos Lab**: `/api/integrations/status`, `/api/integrations/plugins`, `/api/integrations/plugins/{id}/test`, `/api/integrations/plugins/{id}/toggle`, `/api/integrations/security-events`, `/api/integrations/event-bus`, `/api/chaos/*`
