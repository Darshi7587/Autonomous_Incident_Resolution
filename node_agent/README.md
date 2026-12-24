# RIO Node Agent (Multi-Platform Distributed Collector)

Lightweight, 100% open-source telemetry agent for **Windows 10/11/Server** and **Linux (Ubuntu/Debian)**.

## Installation on a Remote Machine
```bash
pip install -r node_agent/requirements.txt
```

## Register & Start Streaming
```bash
python node_agent/rio_agent.py --controller http://<CONTROLLER_IP>:8000 --register --username admin --password <PASSWORD> --interval 10
```
Once registered, the unique `rio_node_...` token is stored in `node_agent/.rio_node.json`, and subsequent launches only require:
```bash
python node_agent/rio_agent.py --controller http://<CONTROLLER_IP>:8000
```
