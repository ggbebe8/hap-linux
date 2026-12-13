#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
staging=0
if [[ ${1:-} == --stage ]]; then
    [[ $# == 2 && $2 == /* ]] || { echo 'Usage: ./install.sh --stage /absolute/path'; exit 2; }
    data_dir=$2
    staging=1
else
    [[ $# == 0 && $EUID != 0 ]] || { echo 'sudo 없이 ./install.sh를 실행하세요.'; exit 2; }
    data_dir=${XDG_DATA_HOME:-$HOME/.local/share}
    if ! /usr/bin/python3 -c 'import evdev' 2>/dev/null; then
        sudo apt-get install -y python3-evdev
    fi
    [[ $(gnome-shell --version) == 'GNOME Shell 50.'* || $(gnome-shell --version) == 'GNOME Shell 50' ]] || {
        echo 'GNOME Shell 50이 필요합니다.'; exit 1;
    }
fi
ext=$data_dir/gnome-shell/extensions/screen-mouse-touchpad@hap.local
mkdir -p "$ext/schemas"
cp extension/*.js extension/*.py extension/metadata.json extension/stylesheet.css "$ext/"
cp uninstall.sh "$ext/"
cp extension/schemas/*.xml "$ext/schemas/"
glib-compile-schemas --strict "$ext/schemas"
if ((staging)); then echo "Staged: $ext"; exit 0; fi
# Update the installed gesture daemon with the shared priority-lock protocol.
venv=${TOUCHGESTURE_PREFIX:-$HOME/.local}/share/touchgesture/venv
if [[ -x $venv/bin/python ]]; then
    "$venv/bin/python" -m pip install --disable-pip-version-check --no-deps --no-build-isolation ../touch-screen-custom
    "$venv/bin/python" ../touch-screen-custom/scripts/add-lock-gesture.py "${XDG_CONFIG_HOME:-$HOME/.config}/touchgesture/config.yaml"
fi
if systemctl --user is-active --quiet touchgesture.service; then
    systemctl --user restart touchgesture.service
fi
gjs -c '
const {Gio} = imports.gi;
const settings = new Gio.Settings({schema_id: "org.gnome.shell"});
const enabled = settings.get_strv("enabled-extensions").filter(x => x !== "screen-touchpad@hap.local");
settings.set_strv("enabled-extensions", [...new Set([...enabled, "screen-mouse-touchpad@hap.local"])]);
Gio.Settings.sync();'
gnome-extensions disable screen-touchpad@hap.local 2>/dev/null || true
gnome-extensions enable screen-mouse-touchpad@hap.local 2>/dev/null || true
echo '설치 완료. 로그아웃 후 로그인하면 우측 상단 빠른 설정 메뉴에 화면 터치패드 타일이 표시됩니다.'
echo 'touch-screen-custom을 수동 실행 중이라면 종료하고 다시 실행하세요.'
