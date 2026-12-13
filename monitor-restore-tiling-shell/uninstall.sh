#!/usr/bin/env bash
set -euo pipefail
SERVICE_NAME="tilingshell-monitor-presets.service"
systemctl --user disable --now "${SERVICE_NAME}" 2>/dev/null || true
rm -f "${HOME}/.config/systemd/user/${SERVICE_NAME}" "${HOME}/.local/bin/tilingshell-monitor-presets.py"
systemctl --user daemon-reload
echo '[OK] Removed service and script. Saved presets have been retained.'
