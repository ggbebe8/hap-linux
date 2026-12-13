#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
mkdir -p .build
export HAP_TEST_DIR
HAP_TEST_DIR=$(mktemp -d "$PWD/.build/integration.XXXXXX")
export XDG_RUNTIME_DIR=$HAP_TEST_DIR/runtime XDG_CONFIG_HOME=$HAP_TEST_DIR/config
export XDG_CACHE_HOME=$HAP_TEST_DIR/cache XDG_DATA_HOME=$HAP_TEST_DIR/data
export GSETTINGS_BACKEND=keyfile LIBGL_ALWAYS_SOFTWARE=1
mkdir -p "$XDG_RUNTIME_DIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$XDG_DATA_HOME"
chmod 700 "$XDG_RUNTIME_DIR"
./install.sh --stage "$XDG_DATA_HOME"
cat tests/shell-driver.js >> "$XDG_DATA_HOME/gnome-shell/extensions/screen-mouse-touchpad@hap.local/extension.js"
# Test helper holds the real coordination lock, but reads synthetic touch frames
# from the test driver. It never opens or grabs a physical input device.
cat > "$XDG_DATA_HOME/gnome-shell/extensions/screen-mouse-touchpad@hap.local/priority.py" <<'PYTEST'
import fcntl, os, sys
with open(os.path.join(os.environ['XDG_RUNTIME_DIR'], 'hap-screen-touchpad.lock'), 'a') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    print('ready', flush=True)
    for line in sys.stdin:
        print(line.strip(), flush=True)
PYTEST
gsettings set org.gnome.shell enabled-extensions "['screen-mouse-touchpad@hap.local']"
gsettings set org.gnome.desktop.interface toolkit-accessibility false
echo "Integration logs: $HAP_TEST_DIR"
timeout 45s dbus-run-session --config-file=tests/session.conf -- bash tests/session.sh
