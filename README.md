# NEXUS AI: Autonomous IT Operations & Incident Resolution Platform

[![Platform](https://img.shields.io/badge/Platform-NEXUS%20AI%20AIOps-blue.svg)](https://github.com/Darshi7587/Autonomous_Incident_Resolution)
[![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-3776AB.svg?logo=python)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com)
[![LangGraph](https://img.shields.io/badge/LangGraph-13--Agent%20Cognitive%20Core-FF6F00.svg)](https://langchain-ai.github.io/langgraph/)
[![React](https://img.shields.io/badge/React-18%20(Vite%20%2B%20Tailwind)-61DAFB.svg?logo=react)](https://react.dev)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-Semantic%20RAG-brightgreen.svg)](https://trychroma.com)
[![Prometheus](https://img.shields.io/badge/Prometheus-PromQL%20Observability-E6522C.svg?logo=prometheus)](https://prometheus.io)
[![Loki](https://img.shields.io/badge/Grafana%20Loki-LogQL%20Streams-F46800.svg?logo=grafana)](https://grafana.com/oss/loki/)

> **NEXUS AI** is an enterprise-grade Autonomous IT Operations (AIOps) and Incident Management Platform. It transforms IT infrastructure management from reactive human firefighting into continuous, closed-loop autonomous observation, multi-modal anomaly discovery, multi-agent investigation, evidence-grounded root cause analysis (RCA), risk-evaluated remediation, and independent recovery verification.

---

## 1. Key Architectural Capabilities

- **Zero Rule-Based Heuristics**: Dynamic statistical baselining (Interquartile Range $IQR = Q_3 - Q_1$, Median Absolute Deviation $MAD$, Exponential Moving Averages) and Scikit-Learn Isolation Forest multivariate anomaly detection.
- **Real Multi-Modal Telemetry Ingestion**:
  - **Prometheus PromQL Engine**: Continuous scraping of host metrics (`node_exporter`), container metrics (`cAdvisor`), and application metrics (`http_requests_total`, `http_request_duration_seconds_bucket`).
  - **Grafana Loki LogQL Streams**: Regex pattern matching for stack traces, exception bursts, and error correlations.
  - **Docker Engine API**: Live container discovery, resource streams, restart tracking, and lifecycle controls.
  - **OpenTelemetry & Blackbox Exporter**: Distributed trace spans and synthetic HTTP/TCP probes.
- **13-Agent LangGraph Cognitive Architecture**: Coordinated state machine with typed state schemas, tool allowlists, and human-in-the-loop approval gates.
- **RAG Knowledge Base (ChromaDB)**: Dense semantic vector search over `it_runbooks` and self-improving historical incident resolutions.
- **Enterprise React Cockpit**: Modern dark theme (Vite + Tailwind CSS + Lucide React + React Flow + Recharts), live bidirectional WebSocket feeds (`ws://localhost:8000/ws/events`), and 11 operational pages.
- **Strict Safety Governance**: Fine-grained risk scoring (LOW, MEDIUM, HIGH, CRITICAL), parameterized tool allowlists, execution timeouts, and automated rollbacks upon failed verification.

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Infrastructure_Tier ["Monitored Infrastructure Tier"]
        H[Linux/Windows Hosts]
        D[Docker Engine / cAdvisor]
        A[Microservices / OpenTelemetry]
    end

    subgraph Observability_Tier ["Observability Stack"]
        PROM[Prometheus Server :9090]
        LOKI[Grafana Loki :3100]
    end

    H --> PROM
    D --> PROM
    A --> PROM
    D --> LOKI
    A --> LOKI

    subgraph Detection_Engine ["Statistical & ML Detection Tier"]
        STAT[Dynamic Baselining & Rolling Z-Score]
        IFOREST[Isolation Forest Multivariate Classifier]
        CORR[Temporal & Topological Correlator]
    end

    PROM --> STAT
    PROM --> IFOREST
    STAT --> CORR
    IFOREST --> CORR

    subgraph Multi_Agent_Core ["13-Agent LangGraph Cognitive Core"]
        A1[Agent 1: Discovery]
        A2[Agent 2: Monitoring]
        A3[Agent 3: Anomaly Detection]
        A4[Agent 4: Log Intelligence]
        A5[Agent 5: Correlation]
        A6[Agent 6: Root Cause Analysis]
        A7[Agent 7: Knowledge & RAG]
        A8[Agent 8: Service Dependency]
        A9[Agent 9: Deployment Analysis]
        A10[Agent 10: Security & Risk]
        A11[Agent 11: Remediation Planning]
        A12[Agent 12: Autonomous Execution]
        A13[Agent 13: Validation & Recovery]
    end

    CORR --> Multi_Agent_Core
    LOKI --> A4

    subgraph Storage_Tier ["Storage & Vector Memory"]
        SQL[(SQLite / PostgreSQL DB)]
        CHROMA[(ChromaDB: it_runbooks)]
    end

    Multi_Agent_Core <--> SQL
    A7 <--> CHROMA

    subgraph Presentation_Tier ["Enterprise React UI (Vite + Tailwind)"]
        UI[11 Operational Enterprise Pages]
    end

    Multi_Agent_Core --> UI
```

---

## 3. The 13 Specialized AI Agents

| Agent # | Agent Name | Core Responsibility | Integrated Tools / Data Source |
|---|---|---|---|
| **Agent 1** | **Discovery Agent** | Discovers hosts, containers, and active services; registers infrastructure inventory. | Docker API, Network Scanner |
| **Agent 2** | **Monitoring Agent** | Executes continuous PromQL polling and tracks real-time metric streams. | Prometheus API, Blackbox Exporter |
| **Agent 3** | **Anomaly Detection Agent** | Evaluates streaming telemetry against dynamic baselines and Isolation Forest models. | Dynamic Baseline Model, Scikit-Learn |
| **Agent 4** | **Log Intelligence Agent** | Queries Loki for error streams, identifies stack traces, and detects log pattern bursts. | Loki LogQL Engine |
| **Agent 5** | **Incident Correlation Agent** | Deduplicates alerts, clusters multi-service symptoms, and synthesizes unified incidents. | Graph Traversal, Temporal Clustering |
| **Agent 6** | **Root Cause Analysis Agent** | Formulates strictly factual, evidence-backed RCA reports without LLM hallucinations. | Multi-modal Evidence Synthesizer |
| **Agent 7** | **Knowledge & RAG Agent** | Performs dense semantic search over `it_runbooks` and historical incident resolutions in ChromaDB. | ChromaDB, Sentence Transformers |
| **Agent 8** | **Service Dependency Agent** | Dynamically constructs and navigates the directed service dependency graph and blast radius. | Service Topology Engine |
| **Agent 9** | **Deployment Analysis Agent** | Audits recent container deployments, restarts, configuration diffs, and image mutations. | Docker Events API, Git Inspector |
| **Agent 10** | **Security & Risk Assessment Agent** | Evaluates blast radius, data loss risk, and enforces human approval requirements. | Policy Validator, Safety Matrix |
| **Agent 11** | **Remediation Planning Agent** | Formulates step-by-step resolution plans with preconditions, rollbacks, and verification checks. | RAG Knowledge Base, Action Planner |
| **Agent 12** | **Autonomous Execution Agent** | Executes approved remediation actions via sandboxed, authorized infrastructure connectors. | Docker Execution Connector (Allowlisted) |
| **Agent 13** | **Validation & Recovery Agent** | Collects post-remediation metrics and logs; verifies baseline recovery and triggers rollback if failed. | Prometheus API, Health Prober, Rollback |

---

## 4. Incident Lifecycle State Machine

```
NEW ➔ INVESTIGATING ➔ RCA_COMPLETED ➔ AWAITING_APPROVAL ➔ REMEDIATING ➔ VERIFYING ➔ RESOLVED
                                              │                                      │
                                              ▼                                      ▼
                                          ESCALATED                             ROLLED_BACK
```

---

## 5. Enterprise React Frontend (15 Pages)

1. **Command Center**: Executive KPI tiles, cluster CPU/Memory sparklines, P95 latency charts, active incident ticker, and chaos injection simulator.
2. **Live Infrastructure**: Connected local + remote multi-node RIO agent registration (`node_agent/rio_agent.py`), heartbeat status, Blackbox HTTP/SSL probes, Docker containers, and Kubernetes pod status.
3. **Application Explorer**: Live OS process CPU/Memory attribution (`psutil`), per-process historical charts, OS service monitor, and critical application crash watchlists.
4. **Database Explorer**: Read-only PostgreSQL, MySQL/MariaDB, Redis, MongoDB, and SQLite connectivity, latency, active connection, and storage probes.
5. **Network Explorer**: Host network interfaces, DNS resolution, TCP socket checks, ICMP latency/packet loss, and traceroute diagnostics.
6. **Incident Management**: Multi-facet filterable incident table with search, severity badges, and one-click drilldown.
7. **Incident Intelligence**: Deep-dive console: incident overview, timeline, concrete supporting evidence cards, verified logs, dependency-ranked RCA hypothesis, and remediation preview.
8. **AI Agent Control Center**: Interactive React Flow canvas depicting all 13 agents with pulsing states, tasks, and execution duration stats.
9. **Service Dependency Map**: Drag-and-drop interactive topological graph (`NetworkX` ranking backend + React Flow UI) with incident heatmaps and affected node highlights.
10. **Autonomous Remediation**: Structured plan review, risk level breakdown, Approve / Reject / Compensating Rollback controls, and live execution terminal.
11. **Knowledge Intelligence**: ChromaDB `it_runbooks` browser and semantic vector similarity search tester.
12. **AIOps Analytics**: Real DB-computed MTTD, MTTR, incident frequency charts, resolution success rates, plus clearly labeled Controlled Labeled Benchmark matrix.
13. **Chaos & Research Lab**: Isolated non-production failure injection (`CONTROLLED_TEST_ENVIRONMENT`) and 4-stage AIOps comparative evaluation (`docs/RESEARCH_RESULTS.md`).
14. **Audit Trail**: Searchable chronological log of all agent tool calls, approval decisions, and infrastructure commands.
15. **Integrations Console**: Connection test bench for Prometheus, Loki, Docker, OpenTelemetry, Kubernetes, and Ollama.

---

## 6. Getting Started

### Prerequisites

- Python 3.10+ (tested on Python 3.11, 3.12, 3.13)
- Node.js 18+ and npm
- Optional 100% FOSS Integrations: Docker Engine, PostgreSQL, Redis, Ollama (local LLM), Prometheus, Grafana Loki

### 1. Backend Setup

```bash
# Clone the repository
git clone https://github.com/Darshi7587/Autonomous_Incident_Resolution.git
cd Autonomous_Incident_Resolution

# Install backend dependencies
pip install -r requirements.txt

# Launch FastAPI Server
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```
- API Docs: `http://localhost:8000/docs`
- Health Endpoint: `http://localhost:8000/health`
- WebSocket Stream: `ws://localhost:8000/ws/events`

### 2. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```
- Dashboard: `http://localhost:3000`

### 3. Remote Multi-Node Agent (Optional Remote Hosts)

```bash
# Register node via UI or POST /api/nodes/register to obtain <NODE_TOKEN>
pip install -r node_agent/requirements.txt
python node_agent/rio_agent.py --controller http://<CONTROLLER_IP>:8000 --node-name <HOST_NAME> --token <NODE_TOKEN>
```

### 4. Full Observability Stack (Prometheus, Loki, Node Exporter, cAdvisor)

```bash
docker-compose -f infrastructure/docker-compose.monitoring.yml up -d
```

---

## 7. Running Automated Tests & Research Benchmark

```bash
python tests/run_tests.py
python tests/test_phase2_core.py
python tests/test_phase3_4_nodes_apps.py
python tests/test_phase5_6_7_db_k8s_net.py
python tests/test_phase8_9_ml_rca.py
python tests/test_phase10_remediation_rollback.py
python tests/test_phase11_chaos_benchmark.py
python evaluation/run_benchmark.py
```

See [docs/RESEARCH_RESULTS.md](docs/RESEARCH_RESULTS.md) for measured empirical outputs comparing Static Thresholds, Statistical/ML Detection (IQR/MAD + CUSUM + Isolation Forest), Dependency-Aware RCA, and the Full RIO Workflow.

---

## 8. License

Licensed under the Apache 2.0 License.
