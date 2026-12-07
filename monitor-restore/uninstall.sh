#!/usr/bin/env bash
set -euo pipefail

BIN_FILE="${HOME}/.local/bin/restore-monitors.py"
SERVICE_NAME="restore-monitors.service"
SERVICE_FILE="${HOME}/.config/systemd/user/${SERVICE_NAME}"

if systemctl --user is-enabled "${SERVICE_NAME}" >/dev/null 2>&1 || systemctl --user is-active "${SERVICE_NAME}" >/dev/null 2>&1; then
    systemctl --user disable --now "${SERVICE_NAME}" || true
fi

rm -f "${SERVICE_FILE}" "${BIN_FILE}"
systemctl --user daemon-reload

echo "[OK] Uninstalled ${SERVICE_NAME} and removed installed files."
