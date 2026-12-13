import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('priority', ROOT / 'touch-screen-custom/src/touchgesture/priority.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

class PriorityTest(unittest.TestCase):
    def test_short_session_generation_is_not_missed(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as runtime, patch.dict(os.environ, XDG_RUNTIME_DIR=runtime):
            probe = module.MousePriority()
            try:
                self.assertFalse(probe.active())
                timestamp = probe.generation + 1000000
                os.utime(probe.file.name, ns=(timestamp, timestamp))
                self.assertTrue(probe.active())
                self.assertFalse(probe.active())
            finally:
                probe.close()

    def test_helper_lifetime_and_crash(self):
        with tempfile.TemporaryDirectory() as runtime:
            previous = os.environ.get('XDG_RUNTIME_DIR')
            os.environ['XDG_RUNTIME_DIR'] = runtime
            probe = module.MousePriority()
            try:
                self.assertFalse(probe.active())
                for crash in (False, True):
                    proc = subprocess.Popen([sys.executable, '-c', '''import runpy, sys
from types import SimpleNamespace
m = runpy.run_path(sys.argv[1])
m['main'].__globals__['choose'] = lambda: SimpleNamespace(close=lambda: None)
def hold(dev):
 print('ready', flush=True)
 sys.stdin.read()
m['main'].__globals__['run'] = hold
m['main']()
''', str(ROOT / 'screen-mouse-touchpad/extension/priority.py')], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
                    try:
                        self.assertEqual(proc.stdout.readline().strip(), 'ready')
                        self.assertTrue(probe.active())
                        if crash: proc.kill()
                        else: proc.stdin.close()
                        proc.wait(timeout=3)
                        self.assertFalse(probe.active())
                    finally:
                        if proc.poll() is None: proc.kill(); proc.wait()
                        proc.stdin.close(); proc.stdout.close()
            finally:
                probe.close()
                if previous is None: del os.environ['XDG_RUNTIME_DIR']
                else: os.environ['XDG_RUNTIME_DIR'] = previous

if __name__ == '__main__': unittest.main()
