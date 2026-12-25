# RIO Troubleshooting Guide

- **Frontend shows `404` on `/api/*` or `403` on `/ws/events` (Windows IPv6 collision)**:
  - Fixed in `frontend/vite.config.js` to proxy directly to `http://127.0.0.1:8000` / `ws://127.0.0.1:8000`, bypassing `[::1]:8000`.
- **Docker / Prometheus / Loki show `OFFLINE` / `UNREACHABLE`**:
  - Start Docker Desktop and run `docker-compose -f infrastructure/docker-compose.monitoring.yml up -d`. Absence is reported honestly without fake green statuses.
- **GitHub HTTPS Endpoint Probe Shows Certificate Verification Failed**:
  - On Windows environments with local CA/proxy roots absent from Python `certifi`, `BlackboxProber` accurately reports `TLS Certificate Verification Failed` (`tls_verified: false`). Set `SSL_CERT_FILE` if using a corporate root bundle.
- **Remote Node Shows `AGENT NOT CONNECTED` or `OFFLINE`**:
  - Verify `rio_agent.py` is running on the remote host (`python node_agent/rio_agent.py --diagnose`) and controller TCP port `8000` is reachable over LAN/HTTPS.
- **Ollama Times Out on CPU-only Laptops**:
  - System automatically falls back to deterministic evidence synthesis without failing investigations.
