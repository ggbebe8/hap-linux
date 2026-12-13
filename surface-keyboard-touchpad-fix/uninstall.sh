#!/usr/bin/env bash
set -euo pipefail

BIN_PATH="/usr/local/bin/surface-keyboard-touchpad-reset"
SLEEP_HOOK_PATH="/usr/lib/systemd/system-sleep/surface-keyboard-touchpad-reset"
SERVICE_NAME="surface-keyboard-touchpad-reset.service"
SERVICE_PATH="/etc/systemd/system/$SERVICE_NAME"
SUDOERS_PATH="/etc/sudoers.d/surface-keyboard-touchpad-reset"

if [[ "${EUID}" -ne 0 ]]; then
    exec sudo "$0" "$@"
fi

if [[ -f "$SERVICE_PATH" ]]; then
    systemctl disable "$SERVICE_NAME" >/dev/null 2>&1 || true
    rm -f "$SERVICE_PATH"
    systemctl daemon-reload
fi

rm -f "$SLEEP_HOOK_PATH" "$SUDOERS_PATH" "$BIN_PATH"

echo "Uninstalled surface-keyboard-touchpad-fix."
