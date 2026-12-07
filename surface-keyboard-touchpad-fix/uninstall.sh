#!/usr/bin/env bash
set -euo pipefail

BIN_PATH="/usr/local/bin/surface-keyboard-touchpad-reset"
SLEEP_HOOK_PATH="/usr/lib/systemd/system-sleep/surface-keyboard-touchpad-reset"
SUDOERS_PATH="/etc/sudoers.d/surface-keyboard-touchpad-reset"

if [[ "${EUID}" -ne 0 ]]; then
    exec sudo "$0" "$@"
fi

rm -f "$SLEEP_HOOK_PATH" "$SUDOERS_PATH" "$BIN_PATH"

echo "Uninstalled surface-keyboard-touchpad-fix."
