#!/usr/bin/env bash
set -euo pipefail
export AT_SPI_BUS_ADDRESS=$DBUS_SESSION_BUS_ADDRESS
export WAYLAND_DISPLAY=hap-touchpad-test GDK_BACKEND=wayland GTK_A11Y=none
gnome-shell --headless --wayland --no-x11 --wayland-display=hap-touchpad-test --virtual-monitor 1280x720 > "$HAP_TEST_DIR/shell.log" 2>&1 &
shell_pid=$!
trap 'kill "$shell_pid" 2>/dev/null || true; wait "$shell_pid" 2>/dev/null || true' EXIT
for _ in {1..60}; do
    [[ -S $XDG_RUNTIME_DIR/hap-touchpad-test ]] && break
    kill -0 "$shell_pid" || exit 1
    sleep .1
done
/usr/bin/python3 tests/fixture.py > "$HAP_TEST_DIR/fixture.log" 2>&1 &
fixture_pid=$!
trap 'kill "$fixture_pid" "$shell_pid" 2>/dev/null || true; wait "$shell_pid" 2>/dev/null || true' EXIT
export GSETTINGS_SCHEMA_DIR=$XDG_DATA_HOME/gnome-shell/extensions/screen-mouse-touchpad@hap.local/schemas
gjs -m tests/preferences.js
/usr/bin/python3 tests/integration.py
if rg 'JS ERROR|JS WARNING.*screen-mouse-touchpad' "$HAP_TEST_DIR/shell.log"; then exit 1; fi
