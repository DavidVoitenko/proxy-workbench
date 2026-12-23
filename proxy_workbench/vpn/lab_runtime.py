"""Owner-controlled TUN in a diskless guest. No changes to the host's network."""

from __future__ import annotations

import os
from pathlib import Path
import platform
import re
import secrets
import selectors
import subprocess
import sys
import threading
import time

from proxy_workbench.base import local_network
from . import lab_inputs as vpn_lab_inputs


_FRESH_SECONDS = 7
_HEARTBEAT_SECONDS = 2.5
_RECOVERY_SECONDS = 60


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
        self._recovery = None
        self._set_auto(None)

    def _set_auto(self, state):
        self._auto = state
        if state not in ('armed', 'restarting'):
            self._auto_revision = secrets.token_hex(16) if state == 'available' else None
            self._auto_context = None
            self._auto_until = None

    def _context(self):
        # The standalone GUI may have no native Desktop observer. Compare local
        # route choices and clock drift too, never publishing addresses or pins.
        return (self.directory, self.digest, local_network.route_addresses(),
                time.time() - time.monotonic())

    def _check_auto(self):
        if self._auto_context is None:
            return
        current = self._context()
        if (current[:3] != self._auto_context[:3]
                or abs(current[3] - self._auto_context[3]) >= 1):
            self.stop()

    def _fresh_ms(self):
        age = time.monotonic() - self._last_verified
        return (
            int((_FRESH_SECONDS - age) * 1000)
            if self._state == 'active'
            and self._process is not None
            and self._process.poll() is None
            and 0 <= age < _FRESH_SECONDS
            else 0
        )

    def _offer(self):
        if self._recovery is not None and time.monotonic() >= self._recovery[2]:
            self._recovery = None
        if self._recovery is not None and self._thread is None:
            revision, profile, _ = self._recovery
            return dict(revision=revision, profile=profile)
        return None

    def status(self):
        with self._changed:
            fresh_ms = self._fresh_ms()
            automatic = None
            if self._auto and (self._auto != 'available' or fresh_ms):
                automatic = dict(state=self._auto, revision=self._auto_revision)
            return dict(
                state=self._state,
                automatic=automatic,
                profile=self._profile if fresh_ms else None,
                code=self._code,
                verified=bool(fresh_ms),
                fresh_ms=fresh_ms,
                recovery=self._offer(),
                restored=self._restored,
            )

    def action(self, request):
        if type(request) is not dict:
            raise ValueError
        if request == {'action': 'status'}:
            return self.status()
        if request == {'action': 'stop'}:
            return self.stop()
        action = request.get('action')
        if action != 'disarm' and request.get('confirm') is not True:
            raise ValueError
        if action in ('recover', 'arm', 'disarm'):
            fields = {'action', 'revision'} if action == 'disarm' else {'action', 'confirm', 'revision'}
            if (set(request) != fields
                    or type(request['revision']) is not str
                    or not re.fullmatch('[a-f0-9]{32}', request['revision'])):
                raise ValueError
        elif action not in ('start', 'apply') or set(request) != {'action', 'confirm'}:
            raise ValueError
        with self._changed:
            if self._closed:
                raise Busy
            if action in ('arm', 'disarm'):
                if request['revision'] != self._auto_revision:
                    raise Busy
                if action == 'arm':
                    if self._auto != 'available' or not self._fresh_ms():
                        raise Busy
                    self._auto_context = self._context()
                    self._set_auto('armed')
                elif self._auto == 'restarting':
                    return self.stop()
                elif self._auto == 'armed':
                    self._set_auto('available')
                else:
                    raise Busy
            elif action in ('start', 'recover'):
                if self._thread is not None:
                    raise Busy
                target = None
                if action == 'recover':
                    offer = self._offer()
                    if not offer or offer['revision'] != request['revision']:
                        raise Busy
                    target = offer['profile']
                self._recovery = None
                self._set_auto(None)
                self._state, self._code, self._restored = 'starting', None, False
                self._thread = threading.Thread(
                    target=self._work, args=(target,), name='pwb-vpn-guest', daemon=True
                )
                try:
                    self._thread.start()
                except RuntimeError:
                    self._thread = None
                    self._state, self._code = 'error', 'launch_failed'
            else:
                if not self._fresh_ms() or self._profile != 'A':
                    raise Busy
                self._state = 'applying'
                self._changed.notify_all()
            return self.status()

    def stop(self):
        with self._changed:
            self._recovery = None
            if self._auto in ('available', 'armed', 'restarting'):
                self._set_auto('cancelled' if self._auto == 'restarting' else None)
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

    def _control(self, channel, target):
        # Leave time for an orderly shutdown before the launcher's hard limit.
        until = time.monotonic() + 155
        channel.exchange(None, b'READY', 40)
        current = None
        while True:
            with self._changed:
                if self._state == 'active':
                    self._changed.wait_for(lambda: self._state != 'active', timeout=_HEARTBEAT_SECONDS)
                self._check_auto()
                if self._state == 'stopping' or time.monotonic() >= until:
                    self._state = 'stopping'
                    break
                if current is None:
                    command, wanted = b'START', 'A'
                elif self._state == 'applying' or (target == 'B' and current == 'A'):
                    command, wanted = b'APPLY', 'B'
                else:
                    command, wanted = b'STATUS', current
            expected = b'ACTIVE_' + wanted.encode()
            if command == b'STATUS':
                # Do not let a hung guest renew an expired heartbeat.
                remaining = self._last_verified + _FRESH_SECONDS - time.monotonic()
                if remaining <= 0:
                    raise _Failed('guest_timeout')
                channel.exchange(command, expected, remaining)
                if time.monotonic() >= self._last_verified + _FRESH_SECONDS:
                    raise _Failed('guest_timeout')
            else:
                channel.exchange(command, expected)
                # A lost acknowledgement must not cause another START/APPLY.
                channel.exchange(b'STATUS', expected, 5)
            current = wanted
            if target == 'B' and current == 'A':
                # The guest boots in A. Check for stop before changing to B,
                # and never advertise the intermediate A as the recovered session.
                continue
            with self._changed:
                self._check_auto()
                self._last_verified = time.monotonic()
                if self._state != 'stopping' and not (command == b'STATUS' and self._state == 'applying'):
                    if self._auto == 'restarting':
                        self._set_auto('used')
                    elif target is None and self._profile != current and self._auto != 'armed':
                        self._set_auto('available')
                    self._state, self._profile = 'active', current
                    self._changed.notify_all()
        channel.finish()

    def _work(self, target):
        # Keep the same worker through teardown and at most one replacement.
        restart = self._run_guest(target)
        if restart:
            self._run_guest(restart)

    def _run_guest(self, target):
        process = None
        restart = None
        restored, code = False, None
        try:
            directory, digest = self.directory, self.digest
            nonce = vpn_lab_inputs.verify(directory, digest)
            with self._changed:
                self._check_auto()
                if self._state == 'stopping':
                    return
                if self._auto == 'restarting' and time.monotonic() >= self._auto_until:
                    raise _Failed('session_lost')
                # Serialize the last cancellation check with creation of the child.
                self._process = process = _launch(directory)
            self._control(_Channel(process, nonce), target)
            restored = True
        except _Failed as exc:
            code = str(exc)
        except (ValueError, OSError, subprocess.SubprocessError):
            code = 'inputs_unavailable' if process is None else 'control_lost'
        except Exception:
            code = 'guest_unconfirmed'
        finally:
            with self._changed:
                if self._state == 'active' and code in ('control_lost', 'guest_timeout'):
                    code = 'session_lost'
                    # Publish only after reaping the previous process. Stop or
                    # sleep during teardown must revoke the pending offer too.
                    if target is None and self._auto == 'armed':
                        restart = self._profile
                        self._auto_until = time.monotonic() + _RECOVERY_SECONDS
                        self._set_auto('restarting')
                    elif target is None:
                        self._recovery = (
                            secrets.token_hex(16), self._profile, time.monotonic() + _RECOVERY_SECONDS
                        )
                if self._auto in ('available', 'armed'):
                    self._set_auto(None)
                elif self._auto == 'restarting' and not restart:
                    self._set_auto('failed')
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
                self._process = self._profile = None
                self._restored, self._code = restored, code
                if restart and self._auto == 'restarting':
                    self._state, self._code = 'starting', None
                else:
                    restart = None
                    self._thread = None
                    self._state = 'error' if code else 'off'
                self._changed.notify_all()
        return restart
