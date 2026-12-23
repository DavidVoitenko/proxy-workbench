"""Private Windows Desktop transport. Only the worker may own an SSH job."""

from __future__ import annotations

import ctypes as c
import json
import os
import subprocess
import threading
import time
from contextlib import redirect_stdout
from ctypes import wintypes as w

from proxy_workbench.base.storage import backup_guard
from proxy_workbench.base import paths
from . import port as ssh_port, port_panel as ssh_port_panel, port_windows as ssh_port_windows
from proxy_workbench.network.system_proxy_watch import _pipe


def _available(fd):
    # select() on Windows supports sockets only. Inspect the pipe without
    # blocking so the Desktop monitor can still check its owner and deadline.
    import msvcrt

    count = w.DWORD()
    handle = w.HANDLE(msvcrt.get_osfhandle(fd))
    if not c.windll.kernel32.PeekNamedPipe(handle, None, 0, None, c.byref(count), None):
        raise EOFError
    return count.value


def worker(argv):
    if argv:
        return 2
    try:
        # A windowed executable may have no Python standard streams. Recover
        # and verify the inherited pipes even when sys.stdin/out are None.
        owner, output = _pipe(0), _pipe(1)
        with os.fdopen(owner, "rb", buffering=0, closefd=False) as pipe:
            line = pipe.readline(4096)
        if not line.endswith(b"\n"):
            return 2
        name, stamps, ticket, password = json.loads(line)
        if type(ticket) is not str or type(password) is not str or _available(owner):
            return 2
        with ssh_port_windows.session() as windows:
            args, plan = ssh_port_panel._read(name, ticket, windows=windows)
            if [list(stamp) for _, stamp in plan["stamps"]] != stamps or _available(
                owner
            ):
                return 2
            checks = plan["checks"] = threading.Event()
            lost = threading.Event()

            def watch():
                try:
                    while os.read(owner, 1) == b"?":
                        checks.set()
                finally:
                    lost.set()
                    # A blocked runtime must also release the kill-on-close job.
                    time.sleep(12)
                    os._exit(2)

            threading.Thread(target=watch, daemon=True).start()
            with (
                os.fdopen(
                    output, "w", encoding="ascii", newline="\n", closefd=False
                ) as stream,
                redirect_stdout(stream),
            ):
                ssh_port._start(
                    args, plan, password=password, alive=lambda: not lost.is_set()
                )
            return 0
    except Exception:  # noqa: BLE001 - keep private worker errors off the pipe
        return 2


class WindowsChild(ssh_port_panel._Child):
    def __init__(self):
        self.current = self.monitor = None
        self.failed = False
        env = {
            k: os.environ[k]
            for k in ("SystemRoot", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA")
            if k in os.environ
        }
        if paths.FROZEN:
            env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        self.process = subprocess.Popen(
            paths.worker_command(self.worker_flag),
            cwd=paths.PACKAGE.parent,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            bufsize=0,
            creationflags=0x08000000,
        )  # CREATE_NO_WINDOW
        # stdin stays open for owner liveness and the fixed HTTPS check byte.
        self.owner = self.process.stdin

    def _send(self, review, password):
        name, stamps, _ = review.selection
        packet = (
            json.dumps([name, stamps, review.token, password]).encode("ascii") + b"\n"
        )
        if len(packet) >= 4096 or self.owner.write(packet) != len(packet):
            raise BrokenPipeError

    def _rows(self):
        fd = self.process.stdout.fileno()
        pending = b""
        while True:
            size = _available(fd)
            if not size:
                time.sleep(0.1)
                yield None
                continue
            block = os.read(fd, min(size, 2048))
            if not block:
                raise EOFError
            *lines, pending = (pending + block).split(b"\n")
            if len(pending) > 2048:
                raise ValueError
            for line in lines:
                if len(line) > 2048:
                    raise ValueError
                row = json.loads(line, object_pairs_hook=backup_guard.unique_members)
                if type(row) is not dict:
                    raise ValueError
                yield row
