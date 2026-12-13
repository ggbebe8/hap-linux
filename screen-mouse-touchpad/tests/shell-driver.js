// Appended only to the isolated test installation.
const testXML = `<node><interface name="io.hap.Touchpad.Test">
<method name="Prepare"/><method name="Move"><arg type="d" direction="in"/><arg type="d" direction="in"/></method><method name="Touch"><arg type="s" direction="in"/><arg type="i" direction="in"/><arg type="d" direction="in"/><arg type="d" direction="in"/></method>
<method name="State"><arg type="s" direction="out"/></method>
<method name="Sensitivity"><arg type="d" direction="in"/><arg type="d" direction="in"/></method><method name="Off"/><method name="CloseMenu"/>
</interface></node>`;
const originalEnable = ScreenTouchpad.prototype.enable;
const originalDisable = ScreenTouchpad.prototype.disable;
ScreenTouchpad.prototype.enable = function () {
    originalEnable.call(this);
    const seat = global.stage.context.get_backend().get_default_seat();
    const touch = seat.create_virtual_device(Clutter.InputDeviceType.TOUCHSCREEN_DEVICE);
    const outputs = [];
    let directClicks = 0;
    this._testTile = new QuickSettings.QuickToggle({title: '직접 터치 확인', toggleMode: true});
    this._testTile.connect('clicked', () => directClicks++);
    this._testTileIndicator = new QuickSettings.SystemIndicator();
    this._testTileIndicator.quickSettingsItems.push(this._testTile);
    this._quickSettings.addExternalIndicator(this._testTileIndicator);
    const center = actor => {
        const [x, y] = actor.get_transformed_position();
        const [w, h] = actor.get_transformed_size();
        return [x + w / 2, y + h / 2];
    };
    const output = this._output.bind(this);
    this._output = (...args) => { outputs.push(args); output(...args); };
    this._test = Gio.DBusExportedObject.wrapJSObject(testXML, {
        Prepare: () => {
            Main.overview.hide();
            global.get_window_actors().find(a => a.meta_window.get_title() === 'Touchpad Fixture')?.meta_window.activate(global.get_current_time());
        },
        Move: (x, y) => this._pointer.notify_absolute_motion(GLib.get_monotonic_time(), x, y),
        Sensitivity: (pointer, scroll) => { this._settings.set_double('pointer-sensitivity', pointer); this._settings.set_double('scroll-sensitivity', scroll); },
        Off: () => this._off(),
        CloseMenu: () => this._quickSettings.menu.close(),
        Touch: (kind, slot, x, y) => {
            const t = GLib.get_monotonic_time();
            if (this._active) {
                const m = this._display.monitor;
                this._helper.get_stdin_pipe().write_all(new TextEncoder().encode(JSON.stringify([[kind, slot, (x-m.x)/m.width, (y-m.y)/m.height]]) + '\n'), null);
                return;
            }
            if (kind === 'begin') touch.notify_touch_down(t, slot, x, y);
            if (kind === 'update') touch.notify_touch_motion(t, slot, x, y);
            if (kind === 'end') touch.notify_touch_up(t, slot);
        },
        State: () => JSON.stringify({overview: Main.overview.visible, locked: Main.sessionMode.isLocked, active: this._active, starting: this._starting,
            button: center(this._toggleItem), panel: center(this._quickSettings),
            menuOpen: this._quickSettings.menu.isOpen, directButton: center(this._testTile), directClicks,
            checked: this._toggleItem.checked, subtitle: this._toggleItem.subtitle, pointer: global.get_pointer(), cursorVisible: global.backend.get_cursor_tracker().get_pointer_visible(),
            contacts: this._gestures.contacts.size, outputs}),
    });
    this._test.export(Gio.DBus.session, '/io/hap/Touchpad/Test');
};
ScreenTouchpad.prototype.disable = function () {
    this._test?.unexport();
    this._testTile.destroy(); this._testTileIndicator.destroy();
    originalDisable.call(this);
};
