#!/usr/bin/env bash
set -euo pipefail
[[ $# == 0 && $EUID != 0 ]] || { echo 'sudo 없이 ./uninstall.sh를 실행하세요.'; exit 2; }
uuid=screen-mouse-touchpad@hap.local
gnome-extensions disable "$uuid" 2>/dev/null || true
gjs -c '
const {Gio} = imports.gi;
const settings = new Gio.Settings({schema_id: "org.gnome.shell"});
settings.set_strv("enabled-extensions", settings.get_strv("enabled-extensions").filter(x => x !== "screen-mouse-touchpad@hap.local"));
Gio.Settings.sync();'
rm -rf -- "${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions/$uuid"
echo '삭제 완료. 기존 touchgesture의 우선권 연동 코드는 비활성 상태로 유지됩니다.'
