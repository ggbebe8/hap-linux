import json
import time
import os
from pathlib import Path
from gi.repository import Gio, GLib

bus = Gio.bus_get_sync(Gio.BusType.SESSION)
def call(name, signature='()', values=()):
    return bus.call_sync('org.gnome.Shell', '/io/hap/Touchpad/Test', 'io.hap.Touchpad.Test', name,
        GLib.Variant(signature, values), None, Gio.DBusCallFlags.NONE, 5000, None).unpack()
def state(): return json.loads(call('State')[0])
def touch(kind, slot, x, y):
    call('Touch', '(sidd)', (kind, slot, x, y)); time.sleep(.08)
def tap(x, y): touch('begin', 0, x, y); touch('end', 0, x, y)
for _ in range(60):
    try: state(); break
    except GLib.Error: time.sleep(.2)
time.sleep(3); call('Prepare'); time.sleep(2)
call('Move', '(dd)', (500, 400)); time.sleep(.2)
assert not state()['menuOpen']
tap(*state()['panel']); time.sleep(.4)
assert state()['menuOpen'], state()
x, y = state()['button']
tap(x, y)
for _ in range(30):
    if state()['active']: break
    time.sleep(.1)
assert state()['active'], state()
assert state()['checked'] and state()['subtitle'] == '켜짐', state()
print('PASS: direct touch opens Quick Settings and enables its native toggle', flush=True)
call('CloseMenu'); time.sleep(.3)
before = state()['pointer']
touch('begin', 0, 200, 300); touch('update', 0, 300, 320); touch('end', 0, 300, 320)
assert state()['pointer'][:2] != before[:2], state()
assert any(a[0] == 'motion' for a in state()['outputs']), state()
time.sleep(.4)
tap(250, 300)
assert ['click', 1] in state()['outputs'], state()
time.sleep(.4)
touch('begin', 0, 200, 300); touch('begin', 1, 300, 300)
touch('update', 0, 200, 350); touch('update', 1, 300, 350)
touch('end', 1, 300, 350); touch('end', 0, 200, 350)
assert any(a[0] == 'scroll' for a in state()['outputs']), state()
events = json.loads((Path(os.environ['HAP_TEST_DIR']) / 'events.json').read_text())
assert 'button-press' in events and 'button-release' in events, events
assert 'scroll' in events, events
assert not any(e.startswith('touch-') for e in events), events
assert state()['cursorVisible'], state()
print('PASS: app receives mouse clicks and scroll, no raw touch; cursor remains visible', flush=True)
call('Sensitivity', '(dd)', (2.6, 2.0)); time.sleep(.2)
count = len(state()['outputs'])
time.sleep(.4)
touch('begin', 0, 200, 300); touch('update', 0, 210, 300); touch('end', 0, 210, 300)
assert ['motion', 26, 0] in state()['outputs'][count:], state()
call('Sensitivity', '(dd)', (1.3, 1.0))
print('PASS: changed sensitivity immediately updates active mouse movement', flush=True)
before = state()['pointer'][:2]
tap(*state()['panel']); time.sleep(.4)
assert state()['menuOpen'] and state()['active'], state()
assert state()['pointer'][:2] == before, state()
tap(*state()['directButton']); time.sleep(.2)
assert state()['directClicks'] == 1 and state()['active'], state()
assert state()['pointer'][:2] == before, state()
print('PASS: panel and another Quick Settings control accept direct touch in mouse mode without moving pointer', flush=True)
# Outside touch dismisses the menu, and never leaks to the app.
tap(100, 650); time.sleep(.3)
assert not state()['menuOpen'] and state()['active'], state()
events = json.loads((Path(os.environ['HAP_TEST_DIR']) / 'events.json').read_text())
assert not any(e.startswith('touch-') for e in events), events
tap(*state()['panel']); time.sleep(.3)
tap(*state()['button']); time.sleep(.3)
assert not state()['active'] and not state()['checked'], state()
print('PASS: outside dismissal consumes touch; direct Quick Settings toggle disables mouse mode', flush=True)
