#!/usr/bin/env bash
set -euo pipefail

CONTROLLER="${1:-http://127.0.0.1:8000}"
TOKEN="${2:-}"
AGENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

python3 -m pip install -r "$AGENT_DIR/requirements.txt"

UNIT_DIR="$HOME/.config/systemd/user"
mkdir -p "$UNIT_DIR"

EXEC_ARGS="$AGENT_DIR/rio_agent.py --controller $CONTROLLER"
if [ -n "$TOKEN" ]; then
  EXEC_ARGS="$EXEC_ARGS --token $TOKEN"
else
  EXEC_ARGS="$EXEC_ARGS --register"
fi

cat > "$UNIT_DIR/rio-node-agent.service" <<EOF
[Unit]
Description=RIO Distributed Node Agent
After=network-online.target

[Service]
ExecStart=$(command -v python3) $EXEC_ARGS
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload || true
systemctl --user enable --now rio-node-agent.service || true
echo "Installed Linux user service 'rio-node-agent.service'."
