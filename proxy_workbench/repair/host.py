"""Run only fixed system utilities. No shell, network probes or inherited search path."""
from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import threading
import time

from proxy_workbench.network.dns import system
from proxy_workbench.unblock.nodes.model import UnblockError

LIMIT = 256 * 1024


def run(argv, timeout):
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', LC_ALL='C', SYSTEMD_COLORS='0')
    options = {}
    if os.name == 'nt':
        root = system.system32()
        env = dict(SystemRoot=str(Path(root).parent), PATH=root, TEMP=tempfile.gettempdir(),
                   PSModulePath=root + r'\WindowsPowerShell\v1.0\Modules')
        options['creationflags'] = subprocess.CREATE_NO_WINDOW
    else:
        options['start_new_session'] = True
        for key in ('HOME', 'DISPLAY', 'WAYLAND_DISPLAY', 'XDG_RUNTIME_DIR', 'DBUS_SESSION_BUS_ADDRESS'):
            if key in os.environ:
                env[key] = os.environ[key]
    timed_out = threading.Event()
    done = threading.Event()
    lock = threading.Lock()
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env=env, close_fds=True, **options) as process:
        def stop():
            with lock:
                if done.is_set():
                    return
                timed_out.set()
                if os.name == 'posix':
                    with suppress(OSError):
                        os.killpg(process.pid, signal.SIGKILL)
                with suppress(OSError):
                    process.kill()

        timer = threading.Timer(timeout, stop)
        timer.start()
        try:
            raw = process.stdout.read(LIMIT + 1)
            if timed_out.is_set():
                raise UnblockError('system_timeout')
            if len(raw) > LIMIT:
                raise UnblockError('read_failed')
            code = process.wait()
            if timed_out.is_set():
                raise UnblockError('system_timeout')
            return system.Done(code, raw.decode('utf-8', 'replace'), '')
        finally:
            with lock:
                done.set()
            timer.cancel()
            timer.join()
            if process.poll() is None:
                if os.name == 'posix':
                    with suppress(OSError):
                        os.killpg(process.pid, signal.SIGKILL)
                with suppress(OSError):
                    process.kill()


class Host:
    def __init__(self, platform=None, runner=run, home=None, environ=None, stopped=lambda: False, port=8899):
        if type(port) is not int or not 1 <= port <= 65535:
            raise UnblockError('invalid_request')
        self.port = port
        self.platform = platform or sys.platform
        self.runner = runner
        self.home = home or Path.home()
        self.environ = os.environ if environ is None else environ
        self.stopped = stopped
        self.deadline = time.monotonic() + 42
        self.directory = self.home / '.proxy-workbench' / 'repair'

    def execute(self, argv, timeout=5):
        if self.stopped():
            raise UnblockError('cancelled')
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise UnblockError('system_timeout')
        try:
            reply = self.runner(argv, timeout=min(timeout, left, 16))
        except (OSError, subprocess.SubprocessError):
            raise UnblockError('system_tool_missing') from None
        if type(reply.out) is not str or len(reply.out) > LIMIT or type(reply.code) is not int:
            raise UnblockError('read_failed')
        return reply

    def read(self, *argv):
        done = self.execute(list(argv))
        if done.code:
            raise UnblockError('read_failed')
        return done.out.strip()

    def linux(self, tool, *args):
        path = system.tool(tool) if self.runner is run else '/usr/bin/' + tool
        if not path:
            raise UnblockError('system_tool_missing')
        return self.read(path, *args)
