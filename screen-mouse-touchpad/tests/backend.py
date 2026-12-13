"""Opt-in kernel input test: only emit after helper exclusively grabs test device."""
import json
import os
from pathlib import Path
import select
import subprocess
import tempfile
import time
from evdev import UInput, AbsInfo, ecodes as e

root = Path(__file__).resolve().parents[1]
axes = [(e.ABS_MT_SLOT, AbsInfo(0, 0, 1, 0, 0, 0)),
        (e.ABS_MT_TRACKING_ID, AbsInfo(-1, 0, 65535, 0, 0, 0)),
        (e.ABS_MT_POSITION_X, AbsInfo(0, 0, 1000, 0, 0, 0)),
        (e.ABS_MT_POSITION_Y, AbsInfo(0, 0, 1000, 0, 0, 0))]
with tempfile.TemporaryDirectory() as runtime, UInput(
        {e.EV_ABS: axes, e.EV_KEY: [e.BTN_TOUCH]}, name='Hap Touchpad isolated backend test',
        input_props=[e.INPUT_PROP_DIRECT]) as device:
    env = dict(os.environ, XDG_RUNTIME_DIR=runtime, HAP_TOUCHPAD_DEVICE=device.device.path)
    proc = subprocess.Popen(['/usr/bin/python3', str(root/'extension/priority.py')],
                            env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    def line():
        assert select.select([proc.stdout], [], [], 3)[0], 'backend timed out'
        return proc.stdout.readline().strip()
    def frame(events):
        for code, value in events: device.write(e.EV_ABS, code, value)
        device.syn()
    try:
        assert line() == 'ready', 'helper must grab before test emits any touch'
        # ioctl can see zero tracking IDs on newly created uinput devices.
        frame([(e.ABS_MT_SLOT, 0), (e.ABS_MT_TRACKING_ID, -1),
               (e.ABS_MT_SLOT, 1), (e.ABS_MT_TRACKING_ID, -1)])
        time.sleep(.05)
        frame([(e.ABS_MT_SLOT, 0), (e.ABS_MT_TRACKING_ID, 42),
               (e.ABS_MT_POSITION_X, 200), (e.ABS_MT_POSITION_Y, 300)])
        assert json.loads(line()) == [['begin', 0, .2, .3]]
        frame([(e.ABS_MT_POSITION_X, 400), (e.ABS_MT_POSITION_Y, 500)])
        assert json.loads(line()) == [['update', 0, .4, .5]]
        frame([(e.ABS_MT_SLOT, 1), (e.ABS_MT_TRACKING_ID, 43),
               (e.ABS_MT_POSITION_X, 700), (e.ABS_MT_POSITION_Y, 800)])
        assert json.loads(line()) == [['begin', 1, .7, .8]]
        frame([(e.ABS_MT_TRACKING_ID, -1), (e.ABS_MT_SLOT, 0), (e.ABS_MT_TRACKING_ID, -1)])
        assert json.loads(line()) == [['end', 0, .4, .5], ['end', 1, .7, .8]]
        proc.stdin.close(); assert proc.wait(timeout=3) == 0
        print('PASS: actual evdev grab, slot parsing, normalized movement, two contacts and EOF release')
    finally:
        if proc.poll() is None: proc.kill(); proc.wait()
        proc.stdin.close(); proc.stdout.close()
