# RIO Distributed Node Agent Guide

## 1. Security & Registration Lifecycle
1. When an operator registers a node in **Live Infrastructure** (`POST /api/nodes/register`), the controller issues a one-time `rio_node_<secret>` token (stored strictly as a SHA-256 hash) and sets initial status to **`AGENT NOT CONNECTED`** with `last_heartbeat = null`.
2. Registering an IP address alone never gives access or marks a node healthy. The machine transitions to **`ONLINE`** only after the running `rio_agent.py` completes an authenticated `POST /api/nodes/telemetry` or `POST /api/nodes/heartbeat` handshake with `X-Node-Token`.
3. If the agent stops or disconnects beyond `NODE_HEARTBEAT_TIMEOUT_SECONDS` (default `30s`), the background monitor marks the node **`OFFLINE`**, broadcasts a WebSocket `node_status` event, and raises an incident.
4. While disconnected, `rio_agent.py` buffers up to `200` snapshots in `.rio_offline_buffer.jsonl` and replays them chronologically with idempotent `event_id` keys upon reconnection.

## 2. LAN & Cross-Network Connectivity
- **Same LAN (No Public IP Required)**: Bind the control machine Uvicorn server to `0.0.0.0:8000`, allow TCP port `8000` in the controller firewall, and point remote agents to `--controller http://<CONTROL_MACHINE_LAN_IP>:8000`.
- **Cross-Network / WAN**: Place the controller behind an HTTPS reverse proxy (Nginx/Caddy with Let's Encrypt) and point agents to `--controller https://rio.yourdomain.com`.

## 3. Multi-Machine Demonstration Procedure
1. **Start RIO on the Control Machine** (`python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000` and `npm --prefix frontend run dev`).
2. **Verify Local Self-Diagnostics**: Run `python node_agent/rio_agent.py --diagnose` to inspect `machine_id`, OS detection, process count, and controller reachability.
3. **Register & Start on Second Authorized Machine (Windows/Linux)**:
   - On Windows: `powershell -ExecutionPolicy Bypass -File node_agent/install_agent.ps1 -Controller http://<LAN_IP>:8000 -Token <NODE_TOKEN>` (or run `python node_agent/rio_agent.py --controller http://<LAN_IP>:8000 --token <NODE_TOKEN>`).
   - On Linux: `bash node_agent/install_agent.sh http://<LAN_IP>:8000 <NODE_TOKEN>`.
4. **Verify Independent Telemetry**: Open **Live Infrastructure** and confirm both machines appear independently with distinct hostnames, `machine_id`, OS platform, and `ONLINE` status.
5. **Process Visibility Across Hosts**: Launch an app (e.g., Notepad or Edge) on the second machine and inspect `/applications` — its processes appear under the second machine's hostname.
6. **Simulate Disconnect**: Stop `rio_agent.py` on the second machine and wait >30s; confirm its status changes to **`OFFLINE`**.
7. **Reconnect & Flush**: Restart `rio_agent.py`; confirm status returns to **`ONLINE`** and buffered samples flush cleanly without duplicates (`DUPLICATE_IGNORED` on replays).
