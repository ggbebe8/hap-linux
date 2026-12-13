import json
import os
from pathlib import Path
import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gtk

marker = Path(os.environ['HAP_TEST_DIR']) / 'events.json'
events = []
app = Gtk.Application(application_id='io.hap.Touchpad.Fixture')
def activate(app):
    window = Gtk.ApplicationWindow(application=app, title='Touchpad Fixture')
    area = Gtk.Box()
    area.append(Gtk.Label(label='Touchpad integration test', hexpand=True, vexpand=True))
    window.set_child(area)
    def record(kind):
        events.append(kind)
        marker.write_text(json.dumps(events))
    click = Gtk.GestureClick()
    click.set_button(0)
    click.connect('pressed', lambda *_: record('button-press'))
    click.connect('released', lambda *_: record('button-release'))
    area.add_controller(click)
    touch = Gtk.GestureClick(touch_only=True)
    touch.connect('pressed', lambda *_: record('touch-begin'))
    area.add_controller(touch)
    scroll = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL)
    scroll.connect('scroll', lambda *_: record('scroll') or False)
    area.add_controller(scroll)
    window.maximize(); window.present()
app.connect('activate', activate)
app.run(None)
