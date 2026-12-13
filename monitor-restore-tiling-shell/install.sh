#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_NAME="tilingshell-monitor-presets.service"

if ! /usr/bin/python3 -c "from gi.repository import Gio, GLib" >/dev/null 2>&1; then
    echo '[ERROR] python3-gi is required.' >&2
    exit 1
fi
if ! /usr/bin/python3 - "${SCRIPT_DIR}" <<'PY'
import sys
sys.path.insert(0, sys.argv[1])
import importlib
module = importlib.import_module('tilingshell-monitor-presets')
sys.exit(0 if module.find_schema() is not None else 1)
PY
then
    echo '[SKIP] Tiling Shell is not installed; no files or services changed.'
    exit 0
fi

mkdir -p "${HOME}/.local/bin" "${HOME}/.config/systemd/user"
install -m 755 "${SCRIPT_DIR}/tilingshell-monitor-presets.py" "${HOME}/.local/bin/tilingshell-monitor-presets.py"
install -m 644 "${SCRIPT_DIR}/${SERVICE_NAME}" "${HOME}/.config/systemd/user/${SERVICE_NAME}"
systemctl --user daemon-reload
systemctl --user enable "${SERVICE_NAME}"
systemctl --user restart "${SERVICE_NAME}"
echo "[OK] Installed and started ${SERVICE_NAME}."
