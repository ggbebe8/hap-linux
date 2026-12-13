#!/usr/bin/python3
"""Remember Tiling Shell selections by hardware identity; event driven, no polling.

Only writes selected-layouts and our state file. Never configures displays or power.
Mutter logical monitor order is the Meta monitor index used by Tiling Shell.
"""
import json
import logging
import os
from pathlib import Path
import time

import gi
gi.require_version('Gio', '2.0')
from gi.repository import Gio, GLib

STATE = Path(os.environ.get('XDG_STATE_HOME', str(Path.home() / '.local/state'))) / 'tilingshell-monitor-presets/presets.json'
SCHEMAS = Path.home() / '.local/share/gnome-shell/extensions/tilingshell@ferrarodomenico.com/schemas'
UUID = 'tilingshell@ferrarodomenico.com'
NAME = 'org.gnome.Mutter.DisplayConfig'
OBJ = '/org/gnome/Mutter/DisplayConfig'
logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')


def identities(logical):
    # Cloned outputs share one logical monitor and one Tiling Shell selection.
    return [json.dumps(sorted([list(spec[1:]) if any(spec[1:]) else list(spec) for spec in monitor[5]])) for monitor in logical]


def restored_rows(rows, keys, saved, valid):
    result = [list(row) for row in rows]
    for workspace, row in enumerate(result):
        if len(row) != len(keys):
            return None  # Extension has not caught up with the display state yet.
        for index, key in enumerate(keys):
            choices = saved.get(key, [])
            if choices:
                choice = choices[min(workspace, len(choices) - 1)]
                if choice in valid:
                    row[index] = choice
    return result


class Keeper:
    def __init__(self):
        schema = find_schema()
        self.settings = Gio.Settings.new_full(schema, None, None)
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.saved = json.loads(STATE.read_text()) if STATE.exists() else {}
        self.keys = []
        self.pending = None
        self.sleeping = False
        self.guard = 0
        self.writing = False
        self.bus.signal_subscribe(NAME, NAME, 'MonitorsChanged', OBJ, None, 0, self.display_changed)
        self.bus.signal_subscribe('org.gnome.Shell.Extensions', 'org.gnome.Shell.Extensions', 'ExtensionStateChanged', '/org/gnome/Shell/Extensions', UUID, 0, self.display_changed)
        self.system = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.system.signal_subscribe('org.freedesktop.login1', 'org.freedesktop.login1.Manager', 'PrepareForSleep', '/org/freedesktop/login1', None, 0, self.sleep_changed)
        self.settings.connect('changed::selected-layouts', self.selection_changed)
        self.settings.connect('changed::layouts-json', self.display_changed)
        self.display_changed()

    def topology(self):
        result = self.bus.call_sync(NAME, OBJ, NAME, 'GetCurrentState', None, None, 0, 3000, None).unpack()
        return identities(result[2])

    def extension_active(self):
        try:
            info = self.bus.call_sync('org.gnome.Shell.Extensions', '/org/gnome/Shell/Extensions',
                'org.gnome.Shell.Extensions', 'GetExtensionInfo', GLib.Variant('(s)', (UUID,)),
                None, 0, 3000, None).unpack()[0]
            return info.get('state') == 1
        except GLib.Error:
            return False

    def save(self, rows, keys):
        if not rows or any(len(row) != len(keys) for row in rows):
            return
        updated = dict(self.saved)
        for index, key in enumerate(keys):
            updated[key] = [row[index] for row in rows]
        if updated != self.saved:
            STATE.parent.mkdir(parents=True, exist_ok=True)
            temp = STATE.with_suffix('.tmp')
            temp.write_text(json.dumps(updated, indent=2) + '\n')
            temp.chmod(0o600)
            temp.replace(STATE)
            self.saved = updated
            logging.info('Saved selections for %d active monitors', len(keys))

    def schedule(self, callback, delay=3):
        if self.pending is not None:
            GLib.source_remove(self.pending)
        def run():
            self.pending = None
            if not self.sleeping:
                try:
                    callback()
                except Exception:
                    logging.exception('Preset operation failed; saved selections retained')
            return False
        self.pending = GLib.timeout_add_seconds(delay, run)

    def display_changed(self, *args):
        self.guard = time.monotonic() + 12
        self.schedule(self.restore)

    def sleep_changed(self, *args):
        self.sleeping = args[-1].unpack()[0]
        if self.sleeping:
            if self.pending is not None:
                GLib.source_remove(self.pending)
                self.pending = None
        else:
            self.display_changed()

    def selection_changed(self, *args):
        if not self.writing and not self.sleeping:
            self.schedule(self.learn_or_restore, 1)

    def learn_or_restore(self):
        if not self.extension_active():
            return
        keys = self.topology()
        if keys != self.keys or time.monotonic() < self.guard:
            self.restore()
        else:
            self.save(self.settings.get_value('selected-layouts').unpack(), keys)

    def restore(self):
        if not self.extension_active():
            return
        keys = self.topology()
        if not keys:
            return
        rows = self.settings.get_value('selected-layouts').unpack()
        valid = {layout['id'] for layout in json.loads(self.settings.get_string('layouts-json'))}
        restored = restored_rows(rows, keys, self.saved, valid)
        if restored is None or not restored:
            if time.monotonic() < self.guard:
                self.schedule(self.restore)
            return
        if restored != rows:
            self.writing = True
            try:
                self.settings.set_value('selected-layouts', GLib.Variant('aas', restored))
                Gio.Settings.sync()
            finally:
                self.writing = False
            logging.info('Restored presets for %d active monitors', len(keys))
        self.keys = keys
        # Seed newly encountered hardware without deleting disconnected monitors.
        if any(key not in self.saved for key in keys):
            self.save(restored, keys)


def find_schema():
    schema_id = 'org.gnome.shell.extensions.tilingshell'
    default = Gio.SettingsSchemaSource.get_default()
    directories = [SCHEMAS]
    directories += [Path(root) / 'gnome-shell/extensions' / UUID / 'schemas'
                    for root in GLib.get_system_data_dirs()]
    for directory in directories:
        if (directory / 'gschemas.compiled').is_file():
            source = Gio.SettingsSchemaSource.new_from_directory(str(directory), default, False)
            schema = source.lookup(schema_id, False)
            if schema:
                return schema
    return default.lookup(schema_id, True) if default else None


if __name__ == '__main__':
    if find_schema() is None:
        logging.info('Tiling Shell schema not found; exiting without changes')
    else:
        keeper = Keeper()
        logging.info('Listening for preset, monitor and resume events (no polling)')
        GLib.MainLoop().run()
