# RIO Architecture — Universal Autonomous Infrastructure Intelligence Platform

## 1. Platform Core Lifecycle

```
OBSERVE → UNDERSTAND → DETECT → PREDICT → INVESTIGATE → SIMULATE → PLAN → APPROVE → RESOLVE → VERIFY → LEARN
```

## 2. Layered System Architecture

| Layer | Responsibility | Key Modules |
|---|---|---|
| **Edge / Distributed Agent Tier** | Cross-platform Windows/Linux/macOS collectors with machine ID, offline disk buffer, authenticated heartbeat & remote commands | `node_agent/rio_agent.py` |
| **Universal Collector Tier** | Plugin-based OS (`psutil`), Docker, Kubernetes, Databases (PostgreSQL/MySQL/Redis/Mongo/MSSQL), Network, Web/App runtimes, Cloud/Security (optional) | `backend/monitoring/`, `backend/integrations/` |
| **Telemetry & Event Bus** | Rolling OTel span tracking, runtime log ring buffer, continuous monitor loop (`monitor_loop.py`), WebSocket event hub | `backend/core/telemetry.py`, `backend/api/websocket_hub.py` |
| **Predictive Intelligence (RIO-MAP)** | Dynamic IQR/MAD + EWMA + CUSUM change-point + Isolation Forest + LOF + trend/exhaustion forecasting + multivariate correlation | `backend/detection/` |
| **Causal & Dependency Tier** | Directed service/host/process/DB dependency graph, blast-radius traversal, temporal+topological root-cause ranking | `backend/rca/graph_ranker.py` |
| **Multi-Agent Cognitive Core** | LangGraph workflow with structured state, specialist agents, ChromaDB `it_runbooks` RAG, local Ollama + deterministic fallback | `backend/agents/`, `backend/workflows/orchestrator.py` |
| **Autonomous Self-Healing & Chaos** | Allowlisted action registry, risk/policy gate, human approval, pre-remediation simulation, recovery verification, compensating rollback, isolated Chaos Lab | `backend/agents/execution_agent.py`, `chaos_lab/` |
| **Enterprise Cockpit (React JSX)** | 15+ operational & research pages (`Vite`, `Tailwind`, `Recharts`, `React Flow`, `Axios`, `WebSockets`) | `frontend/src/` |

## 3. Resource Profiles
- **LITE**: Local OS monitoring, Application Explorer, SQLite WAL, ChromaDB RAG, deterministic incident pipeline.
- **STANDARD**: Adds multi-node `rio_agent.py` fleet, RIO-MAP predictive engine, DB/Network/Docker collectors, local Ollama LLM.
- **FULL**: Adds Prometheus, Loki, Kubernetes, Chaos Lab benchmarks, Digital Twin propagation, Business/SLO intelligence.
