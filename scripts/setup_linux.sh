#!/usr/bin/env bash
set -euo pipefail
echo "=== RIO Linux Environment Setup ==="
python3 -m pip install -r requirements.txt
if [ -f "frontend/package.json" ]; then
  npm --prefix frontend install
fi
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi
python3 scripts/validate_config.py
echo "Setup complete. Launch backend: python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000"
echo "Launch frontend: npm --prefix frontend run dev"
