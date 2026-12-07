import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as QuickSettings from 'resource:///org/gnome/shell/ui/quickSettings.js';
import Clutter from 'gi://Clutter';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const BUS_NAME = 'org.local.SurfacePen.Scrolling';
const BUS_PATH = '/org/local/SurfacePen/Scrolling';
const PEN_SERVICE = 'surface-pen-scroll.service';
const PEN_POINTER = 'Surface Pen Scroll Pointer';

export default class SurfacePenCursor extends Extension {
    enable() {
        this.control = new Gio.Cancellable();
        this.quickSettings = Main.panel.statusArea.quickSettings;
        this.indicator = new QuickSettings.SystemIndicator();
        this.toggle = new QuickSettings.QuickToggle({
            title: '펜 스크롤',
            iconName: 'input-tablet-symbolic',
            toggleMode: false,
            reactive: false,
        });
        this.toggle.connect('clicked', () => this.switchMode());
        this.indicator.quickSettingsItems.push(this.toggle);
        this.quickSettings.addExternalIndicator(this.indicator);
        this.menuSignal = this.quickSettings.menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                this.refreshMode();
        });
        this.refreshMode();

        this.tracker = global.backend.get_cursor_tracker();
        this.seat = global.stage.context?.get_default_seat?.() ??
            global.stage.context?.get_backend?.()?.get_default_seat?.() ??
            Clutter.get_default_backend?.()?.get_default_seat?.();
        this.hidden = false;
        this.bus = Gio.DBus.session;
        this.scrollSignal = this.bus.signal_subscribe(BUS_NAME, BUS_NAME, 'ScrollStarted',
            BUS_PATH, null, Gio.DBusSignalFlags.NONE, () => this.setHidden(true));
        this.motionSignal = global.stage.connect('captured-event', (_stage, event) => {
            if (this.hidden && event.type() === Clutter.EventType.MOTION) {
                const device = event.get_source_device();
                const type = device?.get_device_type();
                if ((type === Clutter.InputDeviceType.POINTER_DEVICE ||
                     type === Clutter.InputDeviceType.TOUCHPAD_DEVICE) &&
                    device.get_device_name() !== PEN_POINTER)
                    this.setHidden(false);
            }
            return Clutter.EVENT_PROPAGATE;
        });
        this.watch = Gio.bus_watch_name(Gio.BusType.SESSION, BUS_NAME,
            Gio.BusNameWatcherFlags.NONE, null, () => this.setHidden(false));
    }

    systemctl(args) {
        const command = Gio.Subprocess.new(['/usr/bin/systemctl', ...args, PEN_SERVICE],
            Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE);
        return new Promise((resolve, reject) => {
            command.communicate_utf8_async(null, this.control, (proc, result) => {
                try {
                    const [, stdout, stderr] = proc.communicate_utf8_finish(result);
                    if (!proc.get_successful())
                        throw new Error(stderr.trim() || 'systemctl failed');
                    resolve(stdout.trim());
                } catch (error) {
                    reject(error);
                }
            });
        });
    }

    async refreshMode() {
        if (this.refreshing || this.switching)
            return;
        const control = this.control;
        this.refreshing = true;
        this.toggle.reactive = false;
        try {
            const status = await this.systemctl(['show', '--property=ActiveState', '--value']);
            if (control.is_cancelled())
                return;
            const enabled = ['active', 'activating', 'reloading'].includes(status);
            this.toggle.checked = enabled;
            this.toggle.subtitle = enabled ? '스크롤 모드' : '필기 모드';
            this.toggle.reactive = true;
        } catch (error) {
            if (!control.is_cancelled()) {
                this.toggle.subtitle = '서비스 상태 확인 실패';
                console.warn(`surface-pen-scroll: ${error.message}`);
            }
        } finally {
            if (!control.is_cancelled())
                this.refreshing = false;
        }
    }

    async switchMode() {
        if (this.switching || this.refreshing)
            return;
        const control = this.control;
        this.switching = true;
        this.toggle.reactive = false;
        this.quickSettings.menu.close();
        try {
            await this.systemctl(this.toggle.checked ? ['disable', '--now'] : ['enable', '--now']);
        } catch (error) {
            if (!control.is_cancelled())
                Main.notifyError('펜 스크롤 모드를 바꾸지 못했습니다', error.message);
        } finally {
            if (!control.is_cancelled()) {
                this.switching = false;
                await this.refreshMode();
            }
        }
    }

    setHidden(hidden) {
        if (hidden === this.hidden)
            return;
        if (hidden) {
            // Keep wheel events focused on the window while the pointer is invisible.
            this.seat?.inhibit_unfocus();
            this.tracker.inhibit_cursor_visibility();
        } else {
            this.tracker.uninhibit_cursor_visibility();
            this.seat?.uninhibit_unfocus();
        }
        this.hidden = hidden;
    }

    disable() {
        this.control.cancel();
        this.quickSettings.menu.disconnect(this.menuSignal);
        this.toggle.destroy();
        this.indicator.destroy();
        this.switching = false;
        this.refreshing = false;
        Gio.bus_unwatch_name(this.watch);
        this.bus.signal_unsubscribe(this.scrollSignal);
        global.stage.disconnect(this.motionSignal);
        this.setHidden(false);
    }
}
