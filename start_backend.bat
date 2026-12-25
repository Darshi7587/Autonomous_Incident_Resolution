@echo off
echo ===================================================
echo [RIO / NEXUS AI] Launching Autonomous Operations Backend (Port 8888)...
echo ===================================================
python scripts\check_ports.py --port 8888
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8888 --reload
