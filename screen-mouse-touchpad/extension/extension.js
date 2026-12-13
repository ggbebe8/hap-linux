import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as QuickSettings from 'resource:///org/gnome/shell/ui/quickSettings.js';
import {Gestures} from './gestures.js';

export default class ScreenTouchpad extends Extension {
    enable() {
        this._settings = this.getSettings();
        this._active = false; this._starting = false; this._generation = 0;
        this._directSlots = new Set();
        this._ignoredSlots = new Set();
        this._pointer = global.stage.context.get_backend().get_default_seat()
            .create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
        this._gestures = new Gestures((...args) => this._output(...args));
        this._syncSensitivity();
        this._touchDevice = global.stage.context.get_backend().get_default_seat()
            .create_virtual_device(Clutter.InputDeviceType.TOUCHSCREEN_DEVICE);
        this._quickSettings = Main.panel.statusArea.quickSettings;
        this._indicator = new QuickSettings.SystemIndicator();
        this._toggleItem = new QuickSettings.QuickMenuToggle({title: '화면 터치패드',
            subtitle: '꺼짐', iconName: 'input-touchpad-symbolic', toggleMode: false});
        this._toggleItem.connect('clicked', () => this._toggle());
        this._toggleItem.menu.setHeader('input-touchpad-symbolic', '화면 터치패드');
        this._toggleItem.menu.addAction('감도 설정…', () => {
            this._quickSettings.menu.close();
            this.openPreferences();
        });
        this._indicator.quickSettingsItems.push(this._toggleItem);
        this._quickSettings.addExternalIndicator(this._indicator);
        this._signals = [
            [this._settings, this._settings.connect('changed', () => this._syncSensitivity())],
            [Main.layoutManager, Main.layoutManager.connect('monitors-changed', () => {
                this._off();
            })],
            [Main.sessionMode, Main.sessionMode.connect('updated', () => {
                this._off(); this._toggleItem.visible = !Main.sessionMode.isLocked && !Main.sessionMode.isGreeter;
            })],
            [Main.overview, Main.overview.connect('showing', () => this._off())],
            [this._quickSettings.menu, this._quickSettings.menu.connect('open-state-changed', (_menu, open) => {
                if (open) this._resetMouseTouches();
            })],
        ];
    }
    _syncSensitivity() {
        this._gestures.pointerSensitivity = this._settings.get_double('pointer-sensitivity');
        this._gestures.scrollSensitivity = this._settings.get_double('scroll-sensitivity');
    }
    _syncToggle() {
        if (!this._toggleItem) return;
        this._toggleItem.checked = this._active;
        this._toggleItem.subtitle = this._starting ? '준비 중…' : this._active ? '켜짐' : '꺼짐';
    }
    _resetMouseTouches() {
        for (const slot of this._gestures.contacts.keys()) this._ignoredSlots.add(slot);
        this._gestures.reset();
    }
    _output(kind, a, b) {
        const now = GLib.get_monotonic_time();
        if (kind === 'motion') this._pointer.notify_relative_motion(now, a, b);
        if (kind === 'button') this._pointer.notify_button(now, a,
            b ? Clutter.ButtonState.PRESSED : Clutter.ButtonState.RELEASED);
        if (kind === 'click') {
            this._output('button', a, true); this._output('button', a, false);
        }
        if (kind === 'scroll' && a)
            this._pointer.notify_scroll_continuous(now, 0, a, Clutter.ScrollSource.FINGER,
                Clutter.ScrollFinishFlags.NONE);
    }
    _readDisplay(callback) {
        Gio.DBus.session.call('org.gnome.Mutter.DisplayConfig', '/org/gnome/Mutter/DisplayConfig',
            'org.gnome.Mutter.DisplayConfig', 'GetCurrentState', null, null,
            Gio.DBusCallFlags.NONE, 3000, null, (bus, result) => {
                try {
                    const [, monitors, logical] = bus.call_finish(result).deepUnpack();
                    const builtins = new Set(monitors.filter(m => m[2]['is-builtin']?.deepUnpack())
                        .map(m => m[0][0]));
                    const choices = logical.filter(m => m[5].some(spec => builtins.has(spec[0])));
                    const selected = choices.length === 1 ? choices[0] : logical.length === 1 ? logical[0] : null;
                    if (!selected) throw new Error('내장 화면을 식별하지 못했습니다.');
                    const monitor = Main.layoutManager.monitors.find(m => m.x === selected[0] && m.y === selected[1]);
                    if (!monitor) throw new Error('터치 화면 배치를 확인하지 못했습니다.');
                    callback(null, {monitor, transform: selected[3]});
                } catch (error) { callback(error); }
            });
    }
    _toggle() {
        if (this._active || this._starting) { this._off(); return; }
        if (Main.sessionMode.isLocked || Main.overview.visible) return;
        this._starting = true;
        this._syncToggle();
        const generation = ++this._generation;
        this._readDisplay((error, display) => {
            if (generation !== this._generation) return;
            if (error) { this._off(); Main.notify('Hap Screen Mouse Touchpad', error.message); return; }
            this._display = display;
        try {
            const proc = Gio.Subprocess.new(['/usr/bin/python3', `${this.path}/priority.py`],
                Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE);
            this._helper = proc;
            const stream = new Gio.DataInputStream({base_stream: proc.get_stdout_pipe()});
            const read = () => stream.read_line_async(GLib.PRIORITY_DEFAULT, null, (source, result) => {
                if (generation !== this._generation) return;
                try {
                    const [line] = source.read_line_finish_utf8(result);
                    if (line === null) { this._off(); return; }
                    if (line === 'ready') {
                        this._starting = false; this._active = true;
                        this._syncToggle();
                    } else {
                        const message = JSON.parse(line);
                        if (message.error) throw new Error(message.error);
                        for (const [kind, slot, x, y] of message) this._rawTouch(kind, slot, x, y);
                    }
                    if (generation === this._generation) read();
                } catch (error) {
                    this._off(); Main.notify('Hap Screen Mouse Touchpad', error.message);
                }
            });
            read();
            proc.wait_async(null, (p, result) => {
                try { p.wait_finish(result); } catch (_) { /* already closed */ }
                if (generation === this._generation) this._off();
            });
        } catch (error) { this._off(); Main.notify('Hap Screen Mouse Touchpad', error.message); }
        });
    }
    _off() {
        ++this._generation;
        for (const slot of this._directSlots)
            this._touchDevice.notify_touch_up(GLib.get_monotonic_time(), slot);
        this._directSlots.clear(); this._ignoredSlots.clear();
        this._gestures.reset(); this._active = false; this._starting = false;
        this._helper?.get_stdin_pipe().close(null); this._helper = null;
        this._syncToggle();
    }
    _rawTouch(kind, slot, x, y) {
        const matrices = [[1,0,0,0,1,0], [0,-1,1,1,0,0], [-1,0,1,0,-1,1], [0,1,0,-1,0,1],
            [-1,0,1,0,1,0], [0,1,0,1,0,0], [1,0,0,0,-1,1], [0,-1,1,-1,0,1]];
        const [a,b,c,d,e,f] = matrices[this._display.transform];
        const m = this._display.monitor;
        const sx = m.x + (a*x+b*y+c)*m.width, sy = m.y + (d*x+e*y+f)*m.height;
        if (kind === 'begin') {
            // The physical screen stays grabbed. Replay only system-UI contacts
            // as real touch input so apps never receive duplicate raw touches.
            const [px, py] = Main.panel.get_transformed_position();
            const [pw, ph] = Main.panel.get_transformed_size();
            const onPanel = sx >= px && sx < px+pw && sy >= py && sy < py+ph;
            if (onPanel || this._quickSettings.menu.isOpen) {
                this._resetMouseTouches();
                this._directSlots.add(slot);
                this._touchDevice.notify_touch_down(GLib.get_monotonic_time(), slot, sx, sy);
                return;
            }
        }
        if (this._directSlots.has(slot)) {
            if (kind === 'end' || kind === 'cancel') {
                this._directSlots.delete(slot);
                this._touchDevice.notify_touch_up(GLib.get_monotonic_time(), slot);
            } else if (kind === 'update') {
                this._touchDevice.notify_touch_motion(GLib.get_monotonic_time(), slot, sx, sy);
            }
            return;
        }
        if (this._ignoredSlots.has(slot)) {
            if (kind === 'end' || kind === 'cancel') this._ignoredSlots.delete(slot);
            return;
        }
        this._gestures.feed(kind, slot, sx, sy, GLib.get_monotonic_time() / 1000);
    }
    disable() {
        this._off();
        for (const [object, signal] of this._signals ?? []) object.disconnect(signal);
        this._signals = [
            [this._settings, this._settings.connect('changed', () => this._syncSensitivity())],];
        this._toggleItem.destroy(); this._toggleItem = null;
        this._indicator.destroy(); this._indicator = null;
        this._quickSettings = null;
        this._touchDevice = null;
        this._pointer = null;
        this._settings = null;
    }
}
