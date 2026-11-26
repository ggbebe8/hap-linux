# Surface Go 2 펜 스크롤 재현 가이드

Ubuntu 26.04 LTS의 GNOME Wayland 세션에서 Surface Pen으로 웹과 터미널 본문을 밀어 스크롤하는 개인용 도구다. 이 문서는 이전 대화 없이 `surface-pen-scroll.deb` 패키지 1.3.0을 다시 만들 수 있도록 작성했다. 부록의 원본 파일 10개를 모두 포함한다.

## 다음 AI에게 전달할 지시문

> 이 문서의 부록을 경로와 파일 모드 그대로 복원하고 `surface-pen-scroll.deb`를 빌드해 줘. 기능은 아래 동작 표를 기준으로 검증해 줘. 사용자는 파일을 어디에 저장했든 파일 관리자에서 열어 앱 센터의 설치 버튼만 누르면 돼야 해. 부팅 자동 시작과 GNOME 확장 설정까지 패키지에 포함해 줘. 개발 환경에서 확인한 항목과 Surface Go 2 실기에서 확인할 항목을 알려 줘.

## 대상 환경과 동작

- Surface Go 2 내장 화면 하나에서 가로와 양쪽 세로 방향을 지원한다. 외부 모니터를 함께 연결한 경우 화면별 좌표 매핑은 실기 검증 범위에서 제외한다. GNOME Shell 확장 메타데이터는 49~51을 대상으로 하며, 패키지는 GNOME Shell 49 이상을 요구한다.
- `sudo libinput list-devices`에서 `ELAN9038:00 04F3:2A1C Stylus`는 tablet, `ELAN9038:00 04F3:2A1C`는 touch로 확인됐다. 펜 이벤트 번호는 당시 `event10`이었으며 서비스는 매 실행 때 장치 이름으로 검색한다. 손가락 장치와 키보드, 터치패드는 잡지 않는다.

| 펜촉 동작 | 결과 |
|---|---|
| 톡 찍고 떼기 | 처음 닿은 위치에서 좌클릭 |
| 0.4초 전에 세로로 먼저 밀기 | 본문을 잡아 끌듯 세로 스크롤. 위로 밀면 다음 내용이 보임 |
| 빠르게 세로로 밀고 바로 떼기 | 같은 방향으로 관성 스크롤. 속도가 줄면서 멈추고, 펜촉을 다시 대면 즉시 중단 |
| 0.4초 전에 가로로 먼저 밀기 | 처음 닿은 위치부터 텍스트 선택. 이후 위아래로도 이어서 선택 가능 |
| 0.4초 이상 0.9초 미만 제자리에서 누른 뒤 끌기 | 처음 움직이는 방향과 관계없이 텍스트 선택 |
| 제자리에서 0.9초 누르기 | 펜을 떼기 전에 우클릭 한 번. 같은 접촉에서 추가 클릭이나 스크롤 없음 |

처음 닿은 지점에서 이동 거리 2 mm까지는 떨림을 허용한다. 코드상 2 mm 이상이 되는 프레임에서 방향을 판정하며 가로와 세로 이동량이 같으면 선택한다. 선택이나 스크롤이 시작되면 펜을 뗄 때까지 그 동작으로 유지된다. 스크롤 중 커서는 숨겨지고 펜을 떼거나 다시 스크롤해도 그 상태를 유지한다. 이후 펜 탭, 텍스트 선택 시작, 길게 눌러 우클릭하거나 실제 마우스 또는 터치패드를 움직일 때 다시 표시된다.

## 구현과 설치 흐름

- Python 3과 `python3-evdev`를 사용한다. 물리 펜 장치를 독점해서 읽고 `uinput`으로 절대 좌표, 마우스 버튼, 고해상도 및 일반 휠 이벤트를 보낸다. 펜이 가만히 있어도 우클릭 시간이 되면 실행되도록 입력 대기에 타임아웃을 사용한다. `SYN_DROPPED`가 발생하면 프로세스를 종료하고 서비스가 재시작한다.
- 관성 스크롤은 마지막 90 ms에서 펜 이동 속도를 추정한다. 85 mm/s 이상일 때 시작하고, 마지막 이동 후 65 ms가 넘었거나 천천히 움직였으면 펜을 뗄 때 멈춘다. 약 60 Hz로 감속에 따라 휠 이벤트를 생성한다. 마우스 휠을 사용하는 앱마다 체감 부드러움이 다를 수 있다.
- GNOME 로그인 시 자동 실행되는 사용자 프로세스가 Mutter DisplayConfig의 현재 화면 상태를 읽고, 화면 구성 변경 신호를 받아 내장 화면 변환값을 갱신한다. 펜 서비스는 각 접촉 시작 시 이 값을 읽어 절대 좌표를 변환한다. 90°·270°에서는 축별 물리 단위도 교환해 방향 판정과 관성 속도를 화면 기준으로 계산한다.
- root 서비스는 `seat0`의 활성 사용자 UID를 `loginctl`로 확인한다. 커서 제어용 자식 프로세스는 해당 사용자 권한으로 실행하고 세션 D-Bus에서 `org.local.SurfacePen.Scrolling` 이름을 획득하거나 해제한다. GNOME Shell 확장 `surface-pen-scroll-pointer@local`은 이름 소유 상태와 스크롤 시작 신호에 맞춰 커서를 제어한다. 실제 마우스나 터치패드 움직임으로 커서가 돌아온 뒤에도 다음 펜 스크롤 시작 신호가 다시 커서를 숨긴다. 확장은 펜의 가상 포인터 `Surface Pen Scroll Pointer`를 구분한다. 확장 종료 또는 버스 이름 해제 시 숨김을 풀고, 숨기는 동안에는 휠을 받을 창의 포커스를 유지한다.
- 설치 입력물은 `surface-pen-scroll.deb` 한 개다. 파일 관리자에서 열고 앱 센터에서 **설치**를 누른 뒤 관리자 인증을 한다. 패키지 관리자가 의존성을 처리하고 systemd 시스템 서비스 `surface-pen-scroll.service`를 설치해 부팅 자동 시작을 등록한다. 다음 GNOME 로그인 때 XDG 자동 시작 항목이 커서 확장을 활성화한다. 확장이 이미 활성화됐거나 사용자가 명시적으로 비활성화한 경우 그 설정을 존중한다. 이전 확장 UUID는 활성화 목록에서 빼고 새 UUID로 교체한다. GNOME 사용자 확장 전체 스위치가 꺼져 있으면 커서 숨김에 해당 스위치가 필요하다.
- 오른쪽 위 GNOME 빠른 설정의 **펜 스크롤** 토글에서 필기와 스크롤을 바꾼다. 끄면 systemd 서비스를 정지해 기본 펜 입력과 필압을 앱에 넘기고, 켜면 서비스를 시작한다. 버튼은 서비스를 조회해 현재 상태를 표시한다. Ubuntu의 기본 관리자 인증 정책을 사용하며 시스템이 인증을 요청할 수 있다. 부팅 자동 시작은 유지된다. 업데이트 후 GNOME 확장 교체를 위해 로그아웃하고 다시 로그인한다.
- 이전 Python 설치 프로그램이 만든 동일 이름의 서비스는 `postinst`가 기존 실행 경로와 UID 환경 설정을 대조해 식별하고, 비활성화한 뒤 `.before-deb`로 백업한다. 제거 시 패키지의 서비스를 중지하고 등록을 정리한다.

## 빌드와 검증

1. 아래 각 제목을 `package-root/` 기준의 상대 경로로 사용해 코드 블록을 파일에 저장한다. 파일은 UTF-8과 LF로 기록하고 마지막 줄바꿈을 보존한다.
2. `package-root`를 포함한 디렉터리 모드를 `0755`로 둔다. 일반 파일은 `0644`, `DEBIAN/postinst`, `DEBIAN/prerm`, `DEBIAN/postrm`은 `0755`로 설정한다.
3. Debian 계열 빌드 환경에서 아래 명령으로 패키지를 만든다. `dpkg-deb --raw-extract`로 다시 풀면 부록 파일들과 비교할 수 있다. 아카이브 타임스탬프에 따라 전체 패키지 해시는 달라질 수 있다.

```bash
dpkg-deb --root-owner-group --build package-root surface-pen-scroll.deb
dpkg-deb --info surface-pen-scroll.deb
dpkg-deb --contents surface-pen-scroll.deb
```

4. 빌드 환경에서 Python과 JavaScript 구문, 설치 스크립트 구문, 데스크톱 항목 및 systemd 유닛을 검사한다. 모의 입력으로 0.4초·0.9초 경계, 선택과 스크롤 간 전환 방지, 움직임 없는 우클릭, 연속 스크롤 중 커서 숨김과 다음 클릭이나 실제 포인터 움직임 시 복원하고 펜을 다시 스크롤하면 숨기는지 확인한다.
5. Surface Go 2 실기에서 앱 센터 설치, 재부팅·재로그인, Firefox나 Ptyxis 본문에서의 제스처와 손가락 터치, 가로 및 양쪽 세로 방향의 모서리 클릭과 세로 드래그, 패키지 재설치 및 제거를 확인한다. 빠른 설정에서 필기 모드로 바꾼 뒤 필압을 확인하고 스크롤 모드로 돌아와 다시 스크롤한다. 문제가 있으면 서비스와 확장 상태를 각각 확인한다.

```bash
systemctl status surface-pen-scroll.service
journalctl -u surface-pen-scroll.service -b --no-pager
gnome-extensions info surface-pen-scroll-pointer@local
```

원본 패키지는 구문, systemd 자동 시작 등록, 모의 펜 입력을 검증했다. 새 우분투에서 앱 센터 설치부터 재부팅까지의 전체 흐름은 실제 서피스에서 별도로 확인해야 한다.

## 부록. 패키지 1.3.0 소스

### `DEBIAN/control`

```text
Package: surface-pen-scroll
Version: 1.3.0
Architecture: all
Maintainer: Surface Pen Scroll
Section: utils
Priority: optional
Depends: python3, python3-evdev, python3-gi, kmod, systemd, gnome-shell (>= 49)
Description: Surface Go 2 pen gestures for Ubuntu GNOME
 Scroll, select text and right-click with the Surface Pen. Starts
 automatically and hides the cursor during and after pen scrolling.
```

### `DEBIAN/postinst`

```sh
#!/bin/sh
set -e

if [ "$1" = configure ]; then
    legacy=/etc/systemd/system/surface-pen-scroll.service
    if [ -f "$legacy" ] && grep -Fxq 'ExecStart=/usr/bin/python3 -I /usr/local/lib/surface-pen-scroll/surface_pen_scroll.py' "$legacy" &&
       grep -Eq '^Environment=PEN_SESSION_UID=[0-9]+$' "$legacy"; then
        systemctl disable surface-pen-scroll.service
        mv "$legacy" "$legacy.before-deb"
    fi
    deb-systemd-helper enable surface-pen-scroll.service >/dev/null
    if [ -d /run/systemd/system ]; then
        systemctl daemon-reload
        deb-systemd-invoke restart surface-pen-scroll.service
    fi
fi
```

### `DEBIAN/postrm`

```sh
#!/bin/sh
set -e
case "$1" in
    remove|purge)
        deb-systemd-helper purge surface-pen-scroll.service >/dev/null
        if [ -d /run/systemd/system ]; then
            systemctl daemon-reload
        fi
        ;;
esac
```

### `DEBIAN/prerm`

```sh
#!/bin/sh
set -e
if [ "$1" = remove ] && [ -d /run/systemd/system ]; then
    deb-systemd-invoke stop surface-pen-scroll.service
fi
```

### `etc/xdg/autostart/surface-pen-scroll-cursor.desktop`

```ini
[Desktop Entry]
Type=Application
Name=Surface Pen Scroll Cursor
Exec=/usr/bin/python3 -I /usr/lib/surface-pen-scroll/enable-cursor.py
OnlyShowIn=GNOME;
NoDisplay=true
```

### `usr/lib/surface-pen-scroll/enable-cursor.py`

```python
import os
from pathlib import Path

from gi.repository import Gio, GLib

legacy_uuid = "surface-pen-scroll@local"
uuid = "surface-pen-scroll-pointer@local"
settings = Gio.Settings.new("org.gnome.shell")
enabled = settings.get_strv("enabled-extensions")
disabled = settings.get_strv("disabled-extensions")
updated = [value for value in enabled if value != legacy_uuid]
if uuid not in updated and uuid not in disabled and legacy_uuid not in disabled:
    updated.append(uuid)
if updated != enabled:
    settings.set_strv("enabled-extensions", updated)
    Gio.Settings.sync()


DISPLAY_BUS = "org.gnome.Mutter.DisplayConfig"
DISPLAY_PATH = "/org/gnome/Mutter/DisplayConfig"
rotation_file = Path(os.environ["XDG_RUNTIME_DIR"]) / "surface-pen-scroll-transform"
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)


def publish_transform(*_args):
    try:
        state = bus.call_sync(DISPLAY_BUS, DISPLAY_PATH, DISPLAY_BUS,
                              "GetCurrentState", None, None,
                              Gio.DBusCallFlags.NONE, 1500, None)
    except GLib.Error:
        return
    _, monitors, logical, _ = state.unpack()
    built_in = {spec[0] for spec, _, props in monitors if props.get("is-builtin")}
    monitor = next((item for item in logical
                    if any(spec[0] in built_in for spec in item[5])), None)
    if monitor is None and len(logical) == 1:
        monitor = logical[0]
    transform = monitor[3] if monitor is not None else 0
    temp = rotation_file.with_suffix(".tmp")
    temp.write_text(f"{transform}\n", encoding="ascii")
    temp.replace(rotation_file)


bus.signal_subscribe(DISPLAY_BUS, DISPLAY_BUS, "MonitorsChanged", DISPLAY_PATH,
                     None, Gio.DBusSignalFlags.NONE, publish_transform)
Gio.bus_watch_name(Gio.BusType.SESSION, DISPLAY_BUS, Gio.BusNameWatcherFlags.NONE,
                   publish_transform, None)
GLib.MainLoop().run()
```

### `usr/lib/surface-pen-scroll/surface_pen_scroll.py`

```python
#!/usr/bin/python3
"""Surface Go 2 펜 스크롤. GNOME Wayland 내장 화면용."""
import math
import os
import pwd
import select
import stat
import subprocess
import sys
import time
from collections import deque
from contextlib import closing, contextmanager
from pathlib import Path

from evdev import InputDevice, UInput, ecodes as E

PEN_NAME = "ELAN9038:00 04F3:2A1C Stylus"
DRAG_MM = 2.0
HOLD_SECONDS = 0.40  # 이 시간 동안 제자리에 눌렀다가 끌면 어느 방향이든 선택
RIGHT_CLICK_SECONDS = 0.90  # 펜촉을 이 시간 동안 제자리에 대면 우클릭
WHEEL_STEP_MM = 5.0

FLING_SAMPLE_SECONDS = 0.09
FLING_MAX_PAUSE_SECONDS = 0.065
FLING_MIN_SPEED = 85.0  # mm/s
FLING_MAX_SPEED = 850.0
FLING_STOP_SPEED = 12.0
FLING_DECAY_SECONDS = 0.17
FLING_INTERVAL = 1 / 60


CURSOR_NAME = "org.local.SurfacePen.Scrolling"
CURSOR_PATH = "/org/local/SurfacePen/Scrolling"
CURSOR_INTERFACE = CURSOR_NAME


def active_session_uid():
    try:
        result = subprocess.run(
            ["/usr/bin/loginctl", "show-seat", "seat0", "--property=ActiveSession", "--value"],
            capture_output=True, text=True, check=True, timeout=1)
        session = result.stdout.strip()
        if not session:
            return 0
        result = subprocess.run(
            ["/usr/bin/loginctl", "show-session", session, "--property=User", "--property=Class"],
            capture_output=True, text=True, check=True, timeout=1)
        props = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
        if props.get("Class") in {"user", "user-early"}:
            return int(props["User"])
    except (OSError, subprocess.SubprocessError, ValueError, KeyError):
        pass
    return 0


def display_transform():
    uid = active_session_uid()
    if not uid:
        return 0
    path = f"/run/user/{uid}/surface-pen-scroll-transform"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if info.st_uid == uid and stat.S_ISREG(info.st_mode):
                value = os.read(fd, 8).strip()
                if len(value) == 1 and value in b"01234567":
                    return int(value)
        finally:
            os.close(fd)
    except OSError:
        pass
    return 0


def oriented_position(x, y, transform, x_axis, y_axis):
    if not transform:
        return x, y
    x_range = x_axis.max - x_axis.min
    y_range = y_axis.max - y_axis.min
    u = (x - x_axis.min) / x_range
    v = (y - y_axis.min) / y_range
    quarter_turns = transform % 4
    if quarter_turns == 1:
        u, v = 1 - v, u
    elif quarter_turns == 2:
        u, v = 1 - u, 1 - v
    elif quarter_turns == 3:
        u, v = v, 1 - u
    if transform >= 4:
        u = 1 - u
    return round(x_axis.min + u * x_range), round(y_axis.min + v * y_range)


def bridge():
    # Owning the session-bus name hides the cursor. EOF or process death releases it.
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    for line in sys.stdin.buffer:
        if line == b"hide\n":
            method, args = "RequestName", GLib.Variant("(su)", (CURSOR_NAME, 4))
        elif line == b"show\n":
            method, args = "ReleaseName", GLib.Variant("(s)", (CURSOR_NAME,))
        else:
            continue
        bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                      "org.freedesktop.DBus", method, args, None,
                      Gio.DBusCallFlags.NONE, 1000, None)
        if method == "RequestName":
            bus.emit_signal(None, CURSOR_PATH, CURSOR_INTERFACE, "ScrollStarted", None)


@contextmanager
def cursor_channel():
    child = None
    uid = 0

    def notify(hidden):
        nonlocal child, uid
        if child is not None and child.poll() is not None:
            child.stdin.close()
            child = None
        if child is None and hidden:
            uid = active_session_uid()
            runtime = f"/run/user/{uid}"
            if uid and Path(runtime, "bus").exists():
                user = pwd.getpwuid(uid)
                child = subprocess.Popen(
                    ["/usr/bin/python3", "-I", str(Path(__file__).resolve()), "--cursor-bridge"],
                    stdin=subprocess.PIPE, bufsize=0, start_new_session=True,
                    env={"HOME": user.pw_dir, "XDG_RUNTIME_DIR": runtime,
                         "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus"},
                    user=uid, group=user.pw_gid, extra_groups=[])
        if child is not None and child.poll() is None:
            try:
                child.stdin.write(b"hide\n" if hidden else b"show\n")
                return True
            except BrokenPipeError:
                pass
        return False

    try:
        yield notify
    finally:
        if child is not None:
            child.stdin.close()
            try:
                child.wait(timeout=2)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def pen_path():
    matches = []
    for entry in Path("/sys/class/input").glob("event*/device/name"):
        try:
            if entry.read_text().strip() == PEN_NAME:
                matches.append(Path("/dev/input") / entry.parents[1].name)
        except FileNotFoundError:
            continue
    if len(matches) != 1:
        raise RuntimeError(f"'{PEN_NAME}' 장치가 {len(matches)}개입니다. libinput list-devices로 확인하세요.")
    return str(matches[0])


class Gesture:
    def __init__(self, output, x_scale, y_scale, notify_cursor):
        self.notify_cursor = notify_cursor
        self.cursor_hidden = False
        self.output = output
        self.x_scale = x_scale
        self.y_scale = y_scale
        self.start = None
        self.mode = "pending"
        self.started_at = 0.0
        self.right_click_deadline = None
        self.last_y = 0
        self.remainder = 0.0
        self.legacy_remainder = 0
        self.scroll_samples = deque()
        self.fling_deadline = None
        self.fling_last_tick = 0.0
        self.fling_speed = 0.0

    def point(self, x, y):
        self.output.write(E.EV_ABS, E.ABS_X, x)
        self.output.write(E.EV_ABS, E.ABS_Y, y)
        self.output.syn()

    def set_cursor_hidden(self, hidden):
        if hidden or self.cursor_hidden:
            if self.notify_cursor(hidden) is not False:
                self.cursor_hidden = hidden

    def button(self, code, pressed):
        if pressed:
            self.set_cursor_hidden(False)
        self.output.write(E.EV_KEY, code, int(pressed))
        self.output.syn()

    def right_click(self):
        self.right_click_deadline = None
        self.mode = "context"
        self.point(*self.start)
        try:
            self.button(E.BTN_RIGHT, True)
        finally:
            self.button(E.BTN_RIGHT, False)

    def release(self):
        self.right_click_deadline = None
        if self.mode == "select":
            self.button(E.BTN_LEFT, False)
        self.start = None
        self.mode = "pending"

    def frame(self, x, y, down, timestamp):
        if self.start is None:
            if down:
                self.fling_deadline = None
                self.scroll_samples.clear()
                self.scroll_samples.append((timestamp, y))
                self.start = (x, y)
                self.started_at = timestamp
                self.right_click_deadline = time.monotonic() + RIGHT_CLICK_SECONDS
                self.last_y = y
                self.remainder = 0.0
                self.point(x, y)
            return
        # Compare input timestamps as well when buffered frames arrive together.
        if self.mode == "pending" and timestamp >= self.started_at + RIGHT_CLICK_SECONDS:
            self.right_click()
        if not down:
            if self.mode == "pending":
                self.button(E.BTN_LEFT, True)
                self.button(E.BTN_LEFT, False)
            elif self.mode == "scroll":
                self.start_fling(timestamp)
            self.release()
            return

        if self.mode == "context":
            return
        if self.mode == "pending":
            dx = abs(x - self.start[0]) / self.x_scale
            dy = abs(y - self.start[1]) / self.y_scale
            if math.hypot(dx, dy) < DRAG_MM:
                return
            self.right_click_deadline = None
            if timestamp - self.started_at >= HOLD_SECONDS or dx >= dy:
                self.mode = "select"
                # Press on the original character before moving to the current one.
                self.point(*self.start)
                self.button(E.BTN_LEFT, True)
            else:
                self.mode = "scroll"
                self.set_cursor_hidden(True)

        if self.mode == "select":
            self.point(x, y)
            return
        if y != self.last_y:
            self.scroll_samples.append((timestamp, y))
            cutoff = timestamp - FLING_SAMPLE_SECONDS
            while len(self.scroll_samples) > 1 and self.scroll_samples[0][0] < cutoff:
                self.scroll_samples.popleft()
            self.scroll_mm((y - self.last_y) / self.y_scale)
            self.last_y = y

    def start_fling(self, timestamp):
        if len(self.scroll_samples) < 2:
            return
        last_time, last_y = self.scroll_samples[-1]
        if timestamp - last_time > FLING_MAX_PAUSE_SECONDS:
            return
        first_time, first_y = self.scroll_samples[0]
        elapsed = timestamp - first_time
        if elapsed < 0.012:
            return
        speed = (last_y - first_y) / (self.y_scale * elapsed)
        if abs(speed) < FLING_MIN_SPEED:
            return
        self.fling_speed = max(-FLING_MAX_SPEED, min(speed, FLING_MAX_SPEED))
        self.fling_last_tick = time.monotonic()
        self.fling_deadline = self.fling_last_tick + FLING_INTERVAL

    def fling_tick(self, now):
        # Integrate the decaying speed so timer delays do not add extra distance.
        remaining = FLING_DECAY_SECONDS * math.log(abs(self.fling_speed) / FLING_STOP_SPEED)
        elapsed = min(now - self.fling_last_tick, remaining)
        decay = math.exp(-elapsed / FLING_DECAY_SECONDS)
        self.scroll_mm(self.fling_speed * FLING_DECAY_SECONDS * (1 - decay))
        self.fling_speed *= decay
        self.fling_last_tick = now
        self.fling_deadline = None if elapsed >= remaining else now + FLING_INTERVAL

    def scroll_mm(self, distance):
        # Linux wheel units: 120 per detent, positive = scroll toward the top.
        self.remainder += distance * 120 / WHEEL_STEP_MM
        units = math.trunc(self.remainder)
        if units:
            self.remainder -= units
            self.output.write(E.EV_REL, E.REL_WHEEL_HI_RES, units)
            self.legacy_remainder += units
            ticks = math.trunc(self.legacy_remainder / 120)
            if ticks:
                self.legacy_remainder -= ticks * 120
                self.output.write(E.EV_REL, E.REL_WHEEL, ticks)
            self.output.syn()


def pen_events(pen, gesture):
    # A stationary pen may send no events until it lifts.
    while True:
        deadline = gesture.right_click_deadline
        if deadline is None:
            deadline = gesture.fling_deadline
        timeout = None if deadline is None else max(0.0, deadline - time.monotonic())
        readable, _, _ = select.select([pen], [], [], timeout)
        if readable:
            yield from pen.read()
        now = time.monotonic()
        if gesture.right_click_deadline is not None and now >= gesture.right_click_deadline:
            # Readable frames resolve themselves by input timestamp.
            if not readable:
                gesture.right_click()
        elif gesture.fling_deadline is not None and now >= gesture.fling_deadline:
            gesture.fling_tick(now)



def run(pen):
    keys = pen.capabilities().get(E.EV_KEY, [])
    axes = [pen.absinfo(code) for code in (E.ABS_X, E.ABS_Y)]
    if E.BTN_TOUCH not in keys or E.BTN_TOOL_PEN not in keys or any(
        axis is None or axis.max <= axis.min for axis in axes
    ):
        raise RuntimeError("이 장치의 펜촉 또는 좌표를 확인할 수 없습니다.")
    x_axis, y_axis = axes
    # Fallback for drivers that omit the counts-per-mm resolution.
    x_scale = x_axis.resolution or (x_axis.max - x_axis.min) / 222
    y_scale = y_axis.resolution or (y_axis.max - y_axis.min) / 148
    caps = {
        E.EV_KEY: [E.BTN_LEFT, E.BTN_RIGHT, E.BTN_MIDDLE],
        E.EV_ABS: [(E.ABS_X, x_axis), (E.ABS_Y, y_axis)],
        E.EV_REL: [E.REL_WHEEL, E.REL_WHEEL_HI_RES],
    }
    with UInput(caps, name="Surface Pen Scroll Pointer") as output:
        time.sleep(0.8)
        if pen.active_keys():
            raise RuntimeError("펜을 화면에서 멀리 뗀 뒤 다시 실행하세요.")
        with pen.grab_context(), cursor_channel() as notify_cursor:
            x = pen.absinfo(E.ABS_X).value
            y = pen.absinfo(E.ABS_Y).value
            down = False
            tip = False
            transform = 0
            gesture = Gesture(output, x_scale, y_scale, notify_cursor)
            print(f"실행 중 ({pen.path}) · 세로 스크롤 / 가로 선택 / {RIGHT_CLICK_SECONDS:g}초 제자리 누름 우클릭. 종료하려면 이 터미널에서 Ctrl+C.", flush=True)
            try:
                for event in pen_events(pen, gesture):
                    if event.type == E.EV_ABS:
                        if event.code == E.ABS_X:
                            x = event.value
                        elif event.code == E.ABS_Y:
                            y = event.value
                    elif event.type == E.EV_KEY:
                        if event.code == E.BTN_TOUCH:
                            down = bool(event.value)
                        elif event.code == E.BTN_TOOL_PEN:
                            tip = bool(event.value)
                    elif event.type == E.EV_SYN:
                        if event.code == E.SYN_DROPPED:
                            raise RuntimeError("펜 이벤트 일부가 유실되어 종료합니다. 다시 실행하세요.")
                        if event.code == E.SYN_REPORT:
                            touching = down and tip
                            if touching and gesture.start is None:
                                transform = display_transform()
                                if transform % 2:
                                    x_range = x_axis.max - x_axis.min
                                    y_range = y_axis.max - y_axis.min
                                    gesture.x_scale = y_scale * x_range / y_range
                                    gesture.y_scale = x_scale * y_range / x_range
                                else:
                                    gesture.x_scale, gesture.y_scale = x_scale, y_scale
                            screen_x, screen_y = oriented_position(x, y, transform, x_axis, y_axis)
                            gesture.frame(screen_x, screen_y, touching, event.timestamp())
            finally:
                gesture.release()


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--cursor-bridge"]:
            bridge()
        elif len(sys.argv) == 1:
            with closing(InputDevice(pen_path())) as device:
                run(device)
        else:
            sys.exit("사용법: surface_pen_scroll.py")
    except KeyboardInterrupt:
        print("\n펜 스크롤을 종료했습니다.")
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"실행 중단: {exc}", file=sys.stderr)
        sys.exit(1)
```

### `usr/lib/systemd/system/surface-pen-scroll.service`

```ini
[Unit]
Description=Surface Go 2 pen scrolling and gestures
After=systemd-logind.service
StartLimitIntervalSec=0

[Service]
ExecStartPre=/usr/sbin/modprobe uinput
ExecStart=/usr/bin/python3 -I /usr/lib/surface-pen-scroll/surface_pen_scroll.py
Restart=on-failure
RestartSec=4
NoNewPrivileges=yes

[Install]
WantedBy=multi-user.target
```

### `usr/share/gnome-shell/extensions/surface-pen-scroll-pointer@local/extension.js`

```javascript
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
            Gio.BusNameWatcherFlags.NONE, () => this.setHidden(true), () => this.setHidden(false));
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
            await this.systemctl([this.toggle.checked ? 'stop' : 'start']);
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
```

### `usr/share/gnome-shell/extensions/surface-pen-scroll-pointer@local/metadata.json`

```json
{
  "uuid": "surface-pen-scroll-pointer@local",
  "name": "Surface Pen Scroll Cursor",
  "description": "Hide the pointer during Surface Pen scrolling.",
  "shell-version": [
    "49",
    "50",
    "51"
  ]
}
```
