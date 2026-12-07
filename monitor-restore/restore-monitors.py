#!/usr/bin/env python3
"""Restore GNOME Wayland multi-monitor layout across reboots and suspend/hibernate."""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import time
from typing import Any

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger("restore-monitors")

DISPLAY_BUS_NAME = "org.gnome.Mutter.DisplayConfig"
DISPLAY_OBJ_PATH = "/org/gnome/Mutter/DisplayConfig"
DISPLAY_IFACE = "org.gnome.Mutter.DisplayConfig"

# Target monitor identities (vendor, product, serial)
# Matching by hardware identity avoids dynamic DP-x connector renumbering issues.
TARGET_PRIMARY = ("OUT", "DVI", "0x00001a0a")
TARGET_VERTICAL = ("GSM", "LG FHD", "108NTXRBZ450")
TARGET_INTERNAL = ("BOE", "0x088b", "0x00000000")

# Desired modes and transforms
MODE_PRIMARY = "1920x1200@59.950"
MODE_VERTICAL = "1920x1080@74.973"
MODE_INTERNAL = "1920x1280@60.000"
SCALE_INTERNAL = 1.6666666269302368
TRANSFORM_RIGHT = 3  # gdctl: "270", monitors.xml: "right"


def get_display_state(bus: Gio.DBusConnection) -> tuple[Any, list[Any], list[Any]]:
    """Query current Mutter DisplayConfig state."""
    res = bus.call_sync(
        DISPLAY_BUS_NAME,
        DISPLAY_OBJ_PATH,
        DISPLAY_IFACE,
        "GetCurrentState",
        None,
        None,
        Gio.DBusCallFlags.NONE,
        5000,
        None,
    )
    serial, monitors, logical_monitors, _props = res.unpack()
    return serial, monitors, logical_monitors


def find_monitors(monitors: list[Any]) -> dict[str, dict[str, Any]]:
    """Map target roles to their current connector and current mode."""
    found: dict[str, dict[str, Any]] = {}
    targets = {
        "primary": TARGET_PRIMARY,
        "vertical": TARGET_VERTICAL,
        "internal": TARGET_INTERNAL,
    }
    for spec, modes, _mprops in monitors:
        connector, vendor, product, serial = spec
        identity = (vendor, product, serial)
        for role, target_id in targets.items():
            if identity == target_id:
                current_mode = None
                available_modes = set()
                for mode_info in modes:
                    mode_id = mode_info[0]
                    mode_props = mode_info[6]
                    available_modes.add(mode_id)
                    if mode_props.get("is-current"):
                        current_mode = mode_id
                found[role] = {
                    "connector": connector,
                    "current_mode": current_mode,
                    "available_modes": available_modes,
                }
    return found


def is_already_configured(
    found: dict[str, dict[str, Any]],
    logical_monitors: list[Any],
    has_internal: bool,
) -> bool:
    """Check whether current logical layout and modes already match desired config."""
    by_connector: dict[str, tuple[int, int, float, int, bool]] = {}
    for x, y, scale, transform, is_primary, mons, _props in logical_monitors:
        for conn, _v, _p, _s in mons:
            by_connector[conn] = (x, y, scale, transform, is_primary)

    p_info = found["primary"]
    v_info = found["vertical"]
    p_conn = p_info["connector"]
    v_conn = v_info["connector"]

    if p_conn not in by_connector or v_conn not in by_connector:
        return False

    p_state = by_connector[p_conn]
    v_state = by_connector[v_conn]

    # Check modes & primary & vertical rotation
    if p_info["current_mode"] != MODE_PRIMARY or not p_state[4]:
        return False
    if v_info["current_mode"] != MODE_VERTICAL or v_state[3] != TRANSFORM_RIGHT:
        return False

    if has_internal:
        i_info = found["internal"]
        i_conn = i_info["connector"]
        if i_conn not in by_connector:
            return False
        i_state = by_connector[i_conn]
        if i_info["current_mode"] != MODE_INTERNAL:
            return False
        # Check positions match 3-monitor layout
        return (
            p_state[0] == 1152
            and p_state[1] == 228
            and v_state[0] == 3072
            and v_state[1] == 0
            and i_state[0] == 0
            and i_state[1] == 1059
            and abs(i_state[2] - SCALE_INTERNAL) < 0.01
        )
    else:
        return (
            p_state[0] == 0
            and p_state[1] == 226
            and v_state[0] == 1920
            and v_state[1] == 0
        )


def apply_layout(found: dict[str, dict[str, Any]], has_internal: bool) -> bool:
    """Apply desired layout using gdctl."""
    p_conn = found["primary"]["connector"]
    v_conn = found["vertical"]["connector"]

    cmd = ["gdctl", "set", "-P", "--layout-mode", "logical"]

    if has_internal:
        i_conn = found["internal"]["connector"]
        cmd += [
            "--logical-monitor",
            "--x", "1152",
            "--y", "228",
            "--scale", "1",
            "--primary",
            "--monitor", p_conn,
            "--mode", MODE_PRIMARY,
            "--logical-monitor",
            "--x", "3072",
            "--y", "0",
            "--scale", "1",
            "--transform", "270",
            "--monitor", v_conn,
            "--mode", MODE_VERTICAL,
            "--logical-monitor",
            "--x", "0",
            "--y", "1059",
            "--scale", str(SCALE_INTERNAL),
            "--monitor", i_conn,
            "--mode", MODE_INTERNAL,
        ]
    else:
        cmd += [
            "--logical-monitor",
            "--x", "0",
            "--y", "226",
            "--scale", "1",
            "--primary",
            "--monitor", p_conn,
            "--mode", MODE_PRIMARY,
            "--logical-monitor",
            "--x", "1920",
            "--y", "0",
            "--scale", "1",
            "--transform", "270",
            "--monitor", v_conn,
            "--mode", MODE_VERTICAL,
        ]

    log.info("Applying monitor configuration: %s", " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        log.warning("gdctl failed (rc=%d): %s", proc.returncode, proc.stderr.strip())
        return False
    log.info("Monitor configuration applied successfully.")
    return True


def try_restore(max_wait_sec: float = 15.0) -> None:
    """Wait up to max_wait_sec for both external monitors; restore if needed."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    except Exception as exc:
        log.error("Failed to connect to session D-Bus: %s", exc)
        return

    deadline = time.monotonic() + max_wait_sec
    while True:
        try:
            _serial, monitors, logical_monitors = get_display_state(bus)
            found = find_monitors(monitors)
        except Exception as exc:
            log.warning("Failed to query DisplayConfig: %s", exc)
            found = {}
            logical_monitors = []

        if "primary" in found and "vertical" in found:
            # Include internal display only when it is active in logical_monitors
            # (respects clamshell / intentionally disabled internal display).
            has_internal = "internal" in found and (
                not logical_monitors
                or any(
                    found["internal"]["connector"] == c
                    for _, _, _, _, _, mons, _ in logical_monitors
                    for c, _, _, _ in mons
                )
            )

            if is_already_configured(found, logical_monitors, has_internal):
                log.info("Monitors already match target layout; nothing to do.")
                return

            if apply_layout(found, has_internal):
                return

        if time.monotonic() >= deadline:
            log.info(
                "Target external monitors not both present within %.1fs; skipping.",
                max_wait_sec,
            )
            return

        time.sleep(1.5)


def run_daemon() -> None:
    """Listen for sleep/hibernate resume and run initial check on startup."""
    sys_bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    pending_source: int | None = None

    def trigger_restore(delay_sec: float) -> None:
        nonlocal pending_source
        if pending_source is not None:
            GLib.source_remove(pending_source)
            pending_source = None

        def _cb() -> bool:
            nonlocal pending_source
            pending_source = None
            try_restore(max_wait_sec=15.0)
            return False

        pending_source = GLib.timeout_add_seconds(int(delay_sec), _cb)

    def on_prepare_for_sleep(
        _connection: Gio.DBusConnection,
        _sender_name: str,
        _object_path: str,
        _interface_name: str,
        _signal_name: str,
        parameters: GLib.Variant,
    ) -> None:
        (going_to_sleep,) = parameters.unpack()
        if not going_to_sleep:
            log.info("System resumed from sleep/hibernate; scheduling monitor check.")
            trigger_restore(2)

    sys_bus.signal_subscribe(
        "org.freedesktop.login1",
        "org.freedesktop.login1.Manager",
        "PrepareForSleep",
        "/org/freedesktop/login1",
        None,
        Gio.DBusSignalFlags.NONE,
        on_prepare_for_sleep,
    )

    # Run once on login / boot
    log.info("Daemon started; scheduling initial monitor check.")
    trigger_restore(2)

    loop = GLib.MainLoop()
    loop.run()


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore multi-monitor layout.")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single check/restore and exit.",
    )
    args = parser.parse_args()

    if args.once:
        try_restore(max_wait_sec=5.0)
    else:
        run_daemon()
    return 0


if __name__ == "__main__":
    sys.exit(main())
