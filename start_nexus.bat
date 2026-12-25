@echo off
echo ===================================================================
echo [RIO / NEXUS AI] Autonomous IT Operations & Incident Resolution Platform
echo ===================================================================
python scripts\check_ports.py --port 8888 --port 3000
echo Starting Backend API Server (Port 8888)...
start "NEXUS AI - Backend" cmd /k "python -m uvicorn backend.main:app --host 0.0.0.0 --port 8888 --reload"

echo Starting React Enterprise Frontend (Port 3000)...
start "NEXUS AI - Frontend" cmd /k "cd frontend && npm run dev"

echo.
echo NEXUS AI is initializing:
echo - Frontend Dashboard: http://localhost:3000
echo - Backend API Docs:   http://localhost:8888/docs
echo - WebSocket Stream:   ws://localhost:8888/ws/events
echo ===================================================================
