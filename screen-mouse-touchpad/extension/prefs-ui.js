import Adw from 'gi://Adw';
import Gio from 'gi://Gio';
import Gtk from 'gi://Gtk';

export function buildPreferences(window, settings) {
    const page = new Adw.PreferencesPage({title: '화면 터치패드', icon_name: 'input-touchpad-symbolic'});
    const group = new Adw.PreferencesGroup({title: '감도',
        description: '값을 높이면 같은 손가락 이동으로 더 멀리 움직입니다. 변경 즉시 적용되며 자동으로 저장됩니다.'});
    const pointer = Adw.SpinRow.new_with_range(0.2, 5.0, 0.1);
    pointer.title = '커서 이동 감도';
    pointer.subtitle = '기본값 1.3배';
    pointer.digits = 1;
    settings.bind('pointer-sensitivity', pointer, 'value', Gio.SettingsBindFlags.DEFAULT);
    group.add(pointer);
    const scroll = Adw.SpinRow.new_with_range(0.2, 5.0, 0.1);
    scroll.title = '두 손가락 스크롤 감도';
    scroll.subtitle = '기본값 1.0배';
    scroll.digits = 1;
    settings.bind('scroll-sensitivity', scroll, 'value', Gio.SettingsBindFlags.DEFAULT);
    group.add(scroll);
    const reset = new Gtk.Button({label: '기본값 복원', valign: Gtk.Align.CENTER});
    reset.connect('clicked', () => {
        settings.reset('pointer-sensitivity');
        settings.reset('scroll-sensitivity');
    });
    const row = new Adw.ActionRow({title: '감도 초기화', activatable_widget: reset});
    row.add_suffix(reset);
    group.add(row);
    page.add(group);
    window.add(page);
    return {pointer, scroll, reset};
}
