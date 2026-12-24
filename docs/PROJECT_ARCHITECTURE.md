# RIO / NEXUS AI 2.0 — Project Architecture

---

## 1. Current System Architecture (Observed Baseline)

NEXUS AI currently operates as a single-host FastAPI + React/Vite AIOps platform backed by SQLite and ChromaDB, with optional external connectors for Prometheus, Grafana Loki, Docker, Kubernetes, OpenTelemetry, Blackbox Exporter, and local Ollama.

```mermaid
flowchart TD
    subgraph Current_Monitored ["Single-Host Observation"]
        HOST[Local Host OS via psutil]
        DOCKER[Local Docker Engine / CLI]
        PROM[Optional Prometheus :9090]
        LOKI[Optional Grafana Loki :3100]
        ENDPOINTS[HTTP Endpoints via BlackboxProber]
    end

    subgraph Current_Backend ["FastAPI Controller (:8000)"]
        LOOP[ContinuousMonitorLoop 5s]
        DET[DynamicBaselineEstimator + IsolationForest]
        CORR[IncidentCorrelator]
        LG[13-Agent LangGraph StateGraph]
        OTEL[OpenTelemetryMiddleware + LiveTelemetryStore]
        WS[WebSocketHub /ws/events]
    end

    subgraph Storage ["Local Storage"]
        SQL[(SQLite data/nexus_ai.db)]
        CHROMA[(ChromaDB data/chroma_db)]
    end

    subgraph UI ["React + Vite Frontend (:3000)"]
        PAGES[11 Enterprise React Pages]
    end

    HOST --> LOOP
    DOCKER --> LG
    PROM --> LOOP
    LOKI --> LG
    ENDPOINTS --> LOOP
    LOOP --> DET --> CORR --> LG
    LG --> SQL
    LG --> CHROMA
    OTEL --> LOOP
    LOOP --> WS --> PAGES
```

---

## 2. Target Distributed Architecture (RIO / NEXUS AI 2.0)

To transform NEXUS AI into a **multi-node, distributed infrastructure intelligence and self-healing platform** using **100% free, open-source software**:

```mermaid
flowchart TD
    subgraph Remote_Nodes ["Distributed Infrastructure Tier"]
        N1[RIO Node Agent - Windows Laptop]
        N2[RIO Node Agent - Linux Server]
        N3[RIO Node Agent - Windows Server]
        C1[Docker / Compose Host]
        K1[Kubernetes / kind / Minikube]
        DB1[PostgreSQL / MySQL / Redis / MongoDB]
    end

    subgraph Central_Ingestion ["Central RIO Controller (FastAPI)"]
        REG[Node Registry & Token Auth]
        HB[Heartbeat & Offline Detector]
        PROC[Process & App Telemetry Store]
        DBMON[Database Health Monitor]
        NET[Network Intelligence Engine]
        OBS[Observability Adapters: Prom / Loki / Tempo / OTel]
    end

    N1 -->|HTTPS / WSS + Node Token| REG
    N2 -->|HTTPS / WSS + Node Token| REG
    N3 -->|HTTPS / WSS + Node Token| REG
    C1 --> Central_Ingestion
    K1 --> Central_Ingestion
    DB1 --> DBMON

    subgraph Intelligence ["AI / ML & Dependency RCA Core"]
        ML[Adaptive Baselines + Change-Point + Forecast + IsolationForest]
        GRAPH[Dependency Graph Engine - NetworkX / SQL / Optional Neo4j]
        HIST[Historical Incident Similarity - ChromaDB]
        LLM[Local Ollama: Llama / Qwen / Gemma + Deterministic Fallback]
        AGENTS[11-Stage LangGraph Agent Pipeline]
    end

    Central_Ingestion --> ML --> AGENTS
    GRAPH --> AGENTS
    HIST --> AGENTS
    LLM --> AGENTS

    subgraph Healing ["Controlled Self-Healing & Chaos"]
        GATE[Risk & Approval Gate + Allowlist]
        EXEC[Local / SSH / Ansible / K8s Restricted Executor]
        VAL[Independent Post-Recovery Validator & Rollback]
        CHAOS[Isolated Chaos Lab]
    end

    AGENTS --> GATE --> EXEC --> VAL
```

---

## 3. Architectural Principles

1. **Zero Paid Dependencies**: All inference uses local Ollama or HuggingFace open-source models; all monitoring, storage, and orchestration use FOSS (`psutil`, Prometheus, Loki, Tempo, OpenTelemetry, PostgreSQL, Redis, ChromaDB, Docker, Kubernetes, Ansible, OpenSSH).
2. **Distributed First, Local Compatible**: The local host runs a standard RIO Node Agent (or direct local collector) alongside any number of remote Linux/Windows nodes authenticating via per-node API tokens.
3. **Strict Honesty & Telemetry Grounding**: Disconnected integrations, offline nodes, and unconfigured clusters report explicit `OFFLINE` / `DISCONNECTED` states—never fabricated metrics.
4. **Safety-Constrained Autonomy**: LLMs synthesize hypotheses strictly from verified telemetry/logs/traces/graph evidence and never receive arbitrary shell access.
