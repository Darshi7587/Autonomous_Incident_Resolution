#!/usr/bin/env bash
set -euo pipefail
systemctl --user disable --now rio-node-agent.service 2>/dev/null || true
rm -f "$HOME/.config/systemd/user/rio-node-agent.service"
systemctl --user daemon-reload 2>/dev/null || true
AGENT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
rm -f "$AGENT_DIR/.rio_node.json" "$AGENT_DIR/.rio_offline_buffer.jsonl"
echo "Uninstalled RIO Node Agent Linux service and local files."
