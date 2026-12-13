import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Gtk from 'gi://Gtk';
import {buildPreferences} from '../extension/prefs-ui.js';
Gtk.init(); Adw.init();
const settings = new Gio.Settings({schema_id: 'org.gnome.shell.extensions.screen-mouse-touchpad'});
settings.reset('pointer-sensitivity'); settings.reset('scroll-sensitivity');
const window = new Adw.PreferencesWindow();
const {pointer, scroll, reset} = buildPreferences(window, settings);
function assert(ok, text) { if (!ok) throw new Error(text); }
function flush() { while (GLib.MainContext.default().pending()) GLib.MainContext.default().iteration(false); }
window.present(); flush();
assert(pointer.value === 1.3 && scroll.value === 1, 'initial defaults');
pointer.value = 2.5; scroll.value = 0.7; flush();
assert(settings.get_double('pointer-sensitivity') === 2.5, 'pointer edit saved');
assert(settings.get_double('scroll-sensitivity') === 0.7, 'scroll edit saved');
const reread = new Gio.Settings({schema_id: settings.schema_id});
assert(reread.get_double('pointer-sensitivity') === 2.5, 'saved setting survives new instance');
settings.set_double('pointer-sensitivity', 3.1); flush();
assert(pointer.value === 3.1, 'external setting update shown');
reset.emit('clicked'); flush();
assert(pointer.value === 1.3 && scroll.value === 1, 'reset defaults');
window.destroy();
print('PASS: preferences window, editable sensitivities, settings storage, live binding and reset');
