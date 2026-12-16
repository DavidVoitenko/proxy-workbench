"""Owner-controlled TUN in a diskless guest. No changes to the host's network."""

from __future__ import annotations

import os
from pathlib import Path
import platform
import re
import selectors
import subprocess
import sys
import threading
import time

from . import vpn_lab_inputs


def configured():
    directory = os.environ.get('PROXY_WORKBENCH_VPN_LAB_DIR', '')
    digest = os.environ.get('PROXY_WORKBENCH_VPN_LAB_SHA256', '')
    if (
        sys.platform == 'darwin'
        and platform.machine() == 'arm64'
        and os.geteuid() != 0
        and directory.startswith('/')
        and re.fullmatch('[a-f0-9]{64}', digest)
    ):
        return Manager(Path(directory), digest)
    return None


class Busy(Exception):
    """The operation is not applicable to the currently verified guest state."""


class _Failed(Exception):
    """All error codes are constants. Never surface console text or filesystem paths."""


def _launch(directory):
    return subprocess.Popen(
        [
            directory / 'IsolatedLinux',
            '--kernel',
            directory / 'Image',
            '--initramfs',
            directory / 'tests.cpio.gz',
            '--timeout',
            '180',
            '--interactive',
        ],
        cwd='/',
        env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'},
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        bufsize=0,
        start_new_session=True,
    )


class _Channel:
    """One outstanding fixed command at a time on the guest serial port."""

    def __init__(self, process, nonce):
        self.process = process
        self.prefix = b'PWBCTRL/1 ' + nonce.encode('ascii') + b' '
        self.pending = bytearray()
        self.received = 0

    def _read(self):
        chunk = os.read(self.process.stdout.fileno(), 16384)
        if not chunk:
            return False
        self.received += len(chunk)
        if self.received > 2 * 1024 * 1024:
            raise _Failed('console_limit')
        self.pending.extend(chunk)
        return True

    def _response(self, expected):
        while b'\n' in self.pending:
            line, _, self.pending = self.pending.partition(b'\n')
            if len(line) > 16384:
                raise _Failed('console_limit')
            if not line.startswith(b'PWBCTRL/'):
                continue
            if expected is None or line.removesuffix(b'\r') != self.prefix + expected:
                raise _Failed('guest_unconfirmed')
            return True
        if len(self.pending) > 16384:
            raise _Failed('console_limit')
        return False

    def exchange(self, command, expected, seconds=12):
        deadline = time.monotonic() + seconds
        if command is not None:
            self._response(None)
            frame = command + b'\n'
            if self.process.stdin.write(frame) != len(frame):
                raise _Failed('control_lost')
            self.process.stdin.flush()
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while not self._response(expected):
                left = deadline - time.monotonic()
                if left <= 0 or not selector.select(left):
                    raise _Failed('guest_timeout')
                if not self._read():
                    raise _Failed('control_lost')

    def finish(self):
        self.exchange(b'STOP', b'STOPPED')
        # A receipt is provisional until the guest actually powers off.
        deadline = time.monotonic() + 10
        with selectors.DefaultSelector() as selector:
            selector.register(self.process.stdout, selectors.EVENT_READ)
            while True:
                self._response(None)
                left = deadline - time.monotonic()
                if left <= 0 or not selector.select(left):
                    raise _Failed('shutdown_unconfirmed')
                if not self._read():
                    break
        if (
            self.pending.startswith(b'PWBCTRL/')
            or self.process.wait(timeout=max(0, deadline - time.monotonic())) != 0
        ):
            raise _Failed('shutdown_unconfirmed')


class Manager:
    """Serialize VM operations off the desktop request threads."""

    def __init__(self, directory, digest):
        self.directory, self.digest = directory, digest
        self._changed = threading.Condition()
        self._closed = False
        self._thread = self._process = None
        self._state, self._profile, self._code = 'off', None, None
        self._last_verified = 0
        self._restored = False

    def _verified(self):
        return (
            self._state == 'active'
            and self._process is not None
            and self._process.poll() is None
            and 0 <= time.monotonic() - self._last_verified < 7
        )

    def status(self):
        with self._changed:
            verified = self._verified()
            return dict(
                state=self._state,
                profile=self._profile if verified else None,
                code=self._code,
                verified=verified,
                restored=self._restored,
            )

    def action(self, request):
        if type(request) is not dict:
            raise ValueError
        if request == {'action': 'status'}:
            return self.status()
        if request == {'action': 'stop'}:
            return self.stop()
        if (
            set(request) != {'action', 'confirm'}
            or request['confirm'] is not True
            or request['action'] not in ('start', 'apply')
        ):
            raise ValueError
        with self._changed:
            if self._closed:
                raise Busy
            if request['action'] == 'start':
                if self._thread is not None:
                    raise Busy
                self._state, self._code, self._restored = 'starting', None, False
                self._thread = threading.Thread(target=self._work, name='pwb-vpn-guest', daemon=True)
                try:
                    self._thread.start()
                except RuntimeError:
                    self._thread = None
                    self._state, self._code = 'error', 'launch_failed'
            else:
                if not self._verified() or self._profile != 'A':
                    raise Busy
                self._state = 'applying'
                self._changed.notify_all()
            return self.status()

    def stop(self):
        with self._changed:
            if self._thread is not None:
                self._state = 'stopping'
                self._changed.notify_all()
            return self.status()

    def close(self):
        with self._changed:
            self._closed = True
            self.stop()
            thread = self._thread
        if thread:
            thread.join(12)
            if thread.is_alive():
                with self._changed:
                    proc = self._process
                if proc is not None and proc.poll() is None:
                    proc.terminate()
                thread.join(6)

    def _control(self, channel):
        # Leave time for an orderly shutdown before the launcher's hard limit.
        until = time.monotonic() + 155
        channel.exchange(None, b'READY', 40)
        current = None
        while True:
            with self._changed:
                if self._state == 'active':
                    self._changed.wait_for(lambda: self._state != 'active', timeout=2.5)
                if self._state == 'stopping' or time.monotonic() >= until:
                    self._state = 'stopping'
                    break
                if current is None:
                    command, wanted = b'START', 'A'
                elif self._state == 'applying':
                    command, wanted = b'APPLY', 'B'
                else:
                    command, wanted = b'STATUS', current
            channel.exchange(command, b'ACTIVE_' + wanted.encode())
            if command != b'STATUS':
                # A lost acknowledgement must not cause another START/APPLY.
                channel.exchange(b'STATUS', b'ACTIVE_' + wanted.encode(), 5)
            current = wanted
            with self._changed:
                self._last_verified = time.monotonic()
                if self._state != 'stopping' and not (command == b'STATUS' and self._state == 'applying'):
                    self._state, self._profile = 'active', current
                    self._changed.notify_all()
        channel.finish()

    def _work(self):
        process = None
        restored, code = False, None
        try:
            nonce = vpn_lab_inputs.verify(self.directory, self.digest)
            with self._changed:
                if self._state == 'stopping':
                    return
            process = _launch(self.directory)
            with self._changed:
                self._process = process
            self._control(_Channel(process, nonce))
            restored = True
        except _Failed as exc:
            code = str(exc)
        except (ValueError, OSError, subprocess.SubprocessError):
            code = 'inputs_unavailable' if process is None else 'control_lost'
        except Exception:
            code = 'guest_unconfirmed'
        finally:
            with self._changed:
                self._state = 'stopping'
                self._last_verified = 0
                self._changed.notify_all()
            if process is not None:
                try:
                    process.stdin.close()
                except OSError:
                    pass
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                process.stdout.close()
            with self._changed:
                self._process = self._thread = self._profile = None
                self._restored, self._code = restored, code
                self._state = 'error' if code else 'off'
                self._changed.notify_all()
