"""Cooperate with Hap Screen Mouse Touchpad without stopping the gesture service."""
import fcntl
import os
import select


class MousePriority:
    def __init__(self):
        runtime = os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}')
        self.file = open(os.path.join(runtime, 'hap-screen-touchpad.lock'), 'a')
        self.generation = os.fstat(self.file.fileno()).st_mtime_ns

    def active(self):
        generation = os.fstat(self.file.fileno()).st_mtime_ns
        changed = generation != self.generation
        self.generation = generation
        try:
            fcntl.flock(self.file, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(self.file, fcntl.LOCK_UN)
        return changed

    def events(self, device):
        # EVIOCGRAB silences other readers entirely. Check the priority lock even
        # when there are no events, so a stroke cannot bridge a mouse session.
        while True:
            if select.select([device.fd], [], [], .1)[0]:
                yield from device.read()
            else:
                yield None

    def close(self):
        self.file.close()
