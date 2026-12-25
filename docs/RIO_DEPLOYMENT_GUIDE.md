# RIO Deployment & Portability Guide

## 1. Resource Profiles (`RIO_PROFILE` in `.env`)
- **`LITE`**: Local Windows/Linux host monitoring, Application Explorer, SQLite WAL, ChromaDB RAG, zero external containers required.
- **`STANDARD`** *(default)*: Multi-node `rio_agent.py`, `RIO-MAP` predictive engine, DB/Network collectors, optional local Ollama LLM (`llama3.2`).
- **`FULL`**: Full Docker Compose observability stack (`infrastructure/docker-compose.monitoring.yml`: Prometheus, Loki, Node Exporter, cAdvisor), Chaos Lab, Digital Twin, and BI analytics.

## 2. Three Supported Deployment Modes
1. **Developer Mode**:
   - Windows: `powershell -ExecutionPolicy Bypass -File scripts/setup_windows.ps1`
   - Linux: `bash scripts/setup_linux.sh`
   - Validate config: `python scripts/validate_config.py`
2. **Docker Compose Mode**:
   - Core app: `docker-compose up -d --build`
   - Monitoring stack: `docker-compose -f infrastructure/docker-compose.monitoring.yml up -d`
3. **Distributed Multi-Node LAN/TLS Mode**:
   - See [RIO_AGENT_GUIDE.md](RIO_AGENT_GUIDE.md).

## 3. Backups
Run `python scripts/backup_db.py` (retains latest 7 SQLite/PG backups and Chroma archives under `./data/backups/`).
