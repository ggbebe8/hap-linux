import os
from pathlib import Path

from gi.repository import Gio, GLib

legacy_uuid = "surface-pen-scroll@local"
uuid = "surface-pen-scroll-pointer@local"
settings = Gio.Settings.new("org.gnome.shell")
enabled = settings.get_strv("enabled-extensions")
disabled = settings.get_strv("disabled-extensions")
updated = [value for value in enabled if value != legacy_uuid]
if uuid not in updated and uuid not in disabled and legacy_uuid not in disabled:
    updated.append(uuid)
if updated != enabled:
    settings.set_strv("enabled-extensions", updated)
    Gio.Settings.sync()


DISPLAY_BUS = "org.gnome.Mutter.DisplayConfig"
DISPLAY_PATH = "/org/gnome/Mutter/DisplayConfig"
rotation_file = Path(os.environ["XDG_RUNTIME_DIR"]) / "surface-pen-scroll-transform"
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def monitor_logical_size(monitor_map, logical_item, layout_mode):
    lx, ly, scale, transform, _, attached = logical_item[:6]
    pw, ph = 0, 0
    for spec in attached:
        mode = monitor_map.get(tuple(spec))
        if mode is not None:
            pw, ph = mode
            break
    if pw <= 0 or ph <= 0:
        return None
    if transform % 2 == 1:
        pw, ph = ph, pw
    if layout_mode == 1 and scale > 0:
        return lx, ly, pw / scale, ph / scale, transform
    return lx, ly, float(pw), float(ph), transform


def publish_transform(*_args):
    try:
        state = bus.call_sync(DISPLAY_BUS, DISPLAY_PATH, DISPLAY_BUS,
                              "GetCurrentState", None, None,
                              Gio.DBusCallFlags.NONE, 1500, None)
    except GLib.Error:
        return
    _, monitors, logical, props = state.unpack()
    layout_mode = props.get("layout-mode", 1)
    monitor_map = {}
    built_in = set()
    for spec, modes, mprops in monitors:
        key = tuple(spec)
        if mprops.get("is-builtin"):
            built_in.add(key)
        for mode in modes:
            if mode[6].get("is-current"):
                monitor_map[key] = (mode[1], mode[2])
                break

    rects = []
    builtin_rect = None
    for item in logical:
        rect = monitor_logical_size(monitor_map, item, layout_mode)
        if rect is None:
            continue
        rects.append(rect)
        if any(tuple(spec) in built_in for spec in item[5]):
            builtin_rect = rect

    if builtin_rect is None and len(rects) == 1:
        builtin_rect = rects[0]

    if builtin_rect is not None and rects:
        bx, by, bw, bh, transform = builtin_rect
        min_x = min(r[0] for r in rects)
        min_y = min(r[1] for r in rects)
        max_x = max(r[0] + r[2] for r in rects)
        max_y = max(r[1] + r[3] for r in rects)
        total_w = max(1.0, max_x - min_x)
        total_h = max(1.0, max_y - min_y)
        ux = (bx - min_x) / total_w
        uy = (by - min_y) / total_h
        uw = bw / total_w
        uh = bh / total_h
        payload = f"{transform} {ux:.8f} {uy:.8f} {uw:.8f} {uh:.8f}\n"
    else:
        payload = "0 0.00000000 0.00000000 1.00000000 1.00000000\n"

    temp = rotation_file.with_suffix(".tmp")
    temp.write_text(payload, encoding="ascii")
    temp.replace(rotation_file)


bus.signal_subscribe(DISPLAY_BUS, DISPLAY_BUS, "MonitorsChanged", DISPLAY_PATH,
                     None, Gio.DBusSignalFlags.NONE, publish_transform)
Gio.bus_watch_name(Gio.BusType.SESSION, DISPLAY_BUS, Gio.BusNameWatcherFlags.NONE,
                   publish_transform, None)
GLib.MainLoop().run()
