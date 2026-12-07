#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_PATH="/usr/local/bin/surface-keyboard-touchpad-reset"
SLEEP_HOOK_PATH="/usr/lib/systemd/system-sleep/surface-keyboard-touchpad-reset"
SUDOERS_PATH="/etc/sudoers.d/surface-keyboard-touchpad-reset"

if [[ "${EUID}" -ne 0 ]]; then
    exec sudo "$0" "$@"
fi

install -m 0755 "$SCRIPT_DIR/reset-touchpad.sh" "$BIN_PATH"

cat <<'EOF' > "$SLEEP_HOOK_PATH"
#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
    post)
        /usr/local/bin/surface-keyboard-touchpad-reset --if-attached
        ;;
esac
EOF
chmod 0755 "$SLEEP_HOOK_PATH"

TMP_SUDOERS="$(mktemp)"
trap 'rm -f "$TMP_SUDOERS"' EXIT
cat <<EOF > "$TMP_SUDOERS"
%sudo ALL=(root) NOPASSWD: $BIN_PATH
EOF
chmod 0440 "$TMP_SUDOERS"
if command -v visudo >/dev/null 2>&1; then
    visudo -cf "$TMP_SUDOERS" >/dev/null
fi
install -m 0440 "$TMP_SUDOERS" "$SUDOERS_PATH"

echo "Installed:"
echo "  - $BIN_PATH"
echo "  - $SLEEP_HOOK_PATH"
echo "  - $SUDOERS_PATH"
