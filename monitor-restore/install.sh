#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${HOME}/.local/bin"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"
SERVICE_NAME="restore-monitors.service"

# Check required dependencies
if ! command -v gdctl >/dev/null 2>&1; then
    echo "[ERROR] 'gdctl' command not found. (Ubuntu 24.10+ / GNOME 47+ required)" >&2
    exit 1
fi

if ! python3 -c "import gi; gi.require_version('Gio', '2.0'); from gi.repository import Gio, GLib" >/dev/null 2>&1; then
    echo "[ERROR] Python PyGObject (python3-gi) is required." >&2
    exit 1
fi

mkdir -p "${BIN_DIR}" "${SYSTEMD_USER_DIR}"

install -m 755 "${SCRIPT_DIR}/restore-monitors.py" "${BIN_DIR}/restore-monitors.py"
install -m 644 "${SCRIPT_DIR}/${SERVICE_NAME}" "${SYSTEMD_USER_DIR}/${SERVICE_NAME}"

systemctl --user daemon-reload
systemctl --user enable "${SERVICE_NAME}"
systemctl --user restart "${SERVICE_NAME}"

echo "[OK] Installed and started ${SERVICE_NAME}."
systemctl --user status "${SERVICE_NAME}" --no-pager || true
