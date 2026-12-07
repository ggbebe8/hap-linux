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


def display_layout():
    uid = active_session_uid()
    if not uid:
        return 0, (0.0, 0.0, 1.0, 1.0)
    path = f"/run/user/{uid}/surface-pen-scroll-transform"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            info = os.fstat(fd)
            if info.st_uid == uid and stat.S_ISREG(info.st_mode):
                parts = os.read(fd, 128).decode("ascii", errors="ignore").split()
                if parts and len(parts[0]) == 1 and parts[0] in "01234567":
                    transform = int(parts[0])
                    if len(parts) == 5:
                        ux, uy, uw, uh = (float(v) for v in parts[1:])
                        if 0.0 <= ux <= 1.0 and 0.0 <= uy <= 1.0 and 0.0 < uw <= 1.0 and 0.0 < uh <= 1.0:
                            return transform, (ux, uy, uw, uh)
                    return transform, (0.0, 0.0, 1.0, 1.0)
        finally:
            os.close(fd)
    except (OSError, ValueError):
        pass
    return 0, (0.0, 0.0, 1.0, 1.0)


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
    def __init__(self, output, x_axis, y_axis, x_scale, y_scale, notify_cursor):
        self.notify_cursor = notify_cursor
        self.cursor_hidden = False
        self.output = output
        self.x_axis = x_axis
        self.y_axis = y_axis
        self.stage_rect = (0.0, 0.0, 1.0, 1.0)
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
        ux, uy, uw, uh = self.stage_rect
        if uw < 1.0 or uh < 1.0 or ux > 0.0 or uy > 0.0:
            x_range = self.x_axis.max - self.x_axis.min
            y_range = self.y_axis.max - self.y_axis.min
            nx = (x - self.x_axis.min) / x_range
            ny = (y - self.y_axis.min) / y_range
            x = round(self.x_axis.min + (ux + nx * uw) * x_range)
            y = round(self.y_axis.min + (uy + ny * uh) * y_range)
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
            last_hover = None
            last_layout_at = 0.0
            transform, gesture_rect = display_layout()
            gesture = Gesture(output, x_axis, y_axis, x_scale, y_scale, notify_cursor)
            gesture.stage_rect = gesture_rect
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
                            now_mono = time.monotonic()
                            if (touching and gesture.start is None) or (tip and not touching and now_mono - last_layout_at >= 1.0):
                                transform, gesture.stage_rect = display_layout()
                                last_layout_at = now_mono
                                if transform % 2:
                                    x_range = x_axis.max - x_axis.min
                                    y_range = y_axis.max - y_axis.min
                                    gesture.x_scale = y_scale * x_range / y_range
                                    gesture.y_scale = x_scale * y_range / x_range
                                else:
                                    gesture.x_scale, gesture.y_scale = x_scale, y_scale
                            screen_x, screen_y = oriented_position(x, y, transform, x_axis, y_axis)
                            gesture.frame(screen_x, screen_y, touching, event.timestamp())
                            if tip and not touching and gesture.start is None and gesture.fling_deadline is None:
                                if (screen_x, screen_y) != last_hover:
                                    gesture.point(screen_x, screen_y)
                                    last_hover = (screen_x, screen_y)
                            else:
                                last_hover = None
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
