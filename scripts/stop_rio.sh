#!/usr/bin/env bash
set -euo pipefail
echo "Stopping RIO processes on ports 8888 and 3000..."
for port in 8888 3000; do
  if command -v lsof >/dev/null 2>&1; then
    pids=$(lsof -tiTCP:${port} -sTCP:LISTEN || true)
    if [ -n "$pids" ]; then
      echo "Killing PID(s) on port ${port}: $pids"
      kill -TERM $pids || true
    fi
  fi
done
echo "Done."
