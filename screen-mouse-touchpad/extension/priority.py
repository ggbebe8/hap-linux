#!/usr/bin/python3
"""Exclusive touchscreen reader. EOF on control pipe releases grab and priority."""
import array
import fcntl
import json
import os
import select
import sys
from evdev import InputDevice, list_devices, ecodes as e


def choose():
    candidates = []
    requested = os.environ.get('HAP_TOUCHPAD_DEVICE')
    for path in ([requested] if requested else list_devices()):
        dev = InputDevice(path)
        axes = dev.capabilities(absinfo=False).get(e.EV_ABS, [])
        if e.INPUT_PROP_DIRECT in dev.input_props() and all(code in axes for code in
                (e.ABS_MT_SLOT, e.ABS_MT_TRACKING_ID, e.ABS_MT_POSITION_X, e.ABS_MT_POSITION_Y)):
            candidates.append(dev)
        else:
            dev.close()
    if len(candidates) != 1:
        for dev in candidates: dev.close()
        raise RuntimeError(f'접근 가능한 멀티터치 화면 {len(candidates)}개. 장치 권한 또는 HAP_TOUCHPAD_DEVICE를 확인하세요.')
    return candidates[0]


def run(dev):
    axes = [dev.absinfo(code) for code in (e.ABS_MT_POSITION_X, e.ABS_MT_POSITION_Y)]
    slot_info = dev.absinfo(e.ABS_MT_SLOT)
    count = slot_info.max + 1
    if slot_info.min != 0 or not 1 <= count <= 256:
        raise RuntimeError('지원하지 않는 터치 슬롯 범위')
    slot = slot_info.value
    dev.grab()
    def values(code):
        buf = array.array('i', [code] + [0] * count)
        request = (2 << 30) | (len(buf)*buf.itemsize << 16) | (ord('E') << 8) | 0x0a
        fcntl.ioctl(dev.fd, request, buf, True)
        return buf[1:]
    ids, xs, ys = [values(code) for code in
        (e.ABS_MT_TRACKING_ID, e.ABS_MT_POSITION_X, e.ABS_MT_POSITION_Y)]
    contacts = {i: identity for i, identity in enumerate(ids) if identity >= 0}
    positions = {i: [(xs[i]-axes[0].min)/(axes[0].max-axes[0].min),
                     (ys[i]-axes[1].min)/(axes[1].max-axes[1].min)] for i in range(count)}
    blocked = bool(contacts)
    previous = {}
    print('ready', flush=True)
    while True:
        readable, _, _ = select.select([dev.fd, sys.stdin.fileno()], [], [])
        if sys.stdin.fileno() in readable:
            if not os.read(sys.stdin.fileno(), 4096): return
        if dev.fd not in readable: continue
        for event in dev.read():
            if event.type == e.EV_SYN and event.code == e.SYN_DROPPED:
                raise RuntimeError('터치 이벤트 유실: 안전을 위해 마우스 모드를 종료합니다.')
            if event.type == e.EV_ABS:
                if event.code == e.ABS_MT_SLOT: slot = event.value
                elif event.code == e.ABS_MT_TRACKING_ID:
                    if event.value < 0: contacts.pop(slot, None)
                    else: contacts[slot] = event.value
                elif event.code in (e.ABS_MT_POSITION_X, e.ABS_MT_POSITION_Y):
                    point = positions.setdefault(slot, [None, None])
                    i = int(event.code == e.ABS_MT_POSITION_Y)
                    axis = axes[i]
                    point[i] = (event.value - axis.min) / (axis.max - axis.min)
            if event.type != e.EV_SYN or event.code != e.SYN_REPORT: continue
            current = {s: (identity, *positions[s]) for s, identity in contacts.items()
                       if s in positions and None not in positions[s]}
            if blocked:
                if not contacts: blocked = False
                previous = {}
                continue
            changes = []
            for s, p in previous.items():
                if s not in current or p[0] != current[s][0]:
                    changes.append(['end', s, p[1], p[2]])
            for s, p in current.items():
                if s not in previous or p[0] != previous[s][0]: kind = 'begin'
                elif p != previous[s]: kind = 'update'
                else: continue
                changes.append([kind, s, p[1], p[2]])
            if changes: print(json.dumps(changes), flush=True)
            previous = current


def main():
    path = os.path.join(os.environ['XDG_RUNTIME_DIR'], 'hap-screen-touchpad.lock')
    with open(path, 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.utime(path, None)
        # Test installation replaces run/choose, never touches a real device.
        dev = choose()
        try: run(dev)
        finally: dev.close()

if __name__ == '__main__':
    try: main()
    except Exception as exc:
        print(json.dumps({'error': str(exc)}), flush=True)
        sys.exit(1)
