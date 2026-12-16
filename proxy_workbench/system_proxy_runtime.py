"""One opt-in desktop session per user. No system access on page load."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import sys
import threading
import time

from . import system_proxy as sp
from .system_proxy_gateway import select


def default_dir():
    return Path.home() / '.proxy-workbench' / 'system-proxy'


def native():
    if sys.platform == 'darwin':
        from .system_proxy_macos import Operations
        return sp.MacOS, Operations()
    if sys.platform == 'win32':
        from .system_proxy_windows import Operations
        return sp.Windows, Operations()
    if sys.platform.startswith('linux'):
        from .system_proxy_gnome import GNOME, Operations
        return GNOME, Operations()
    return None, None


def configured(app):
    enabled = os.environ.get('PROXY_WORKBENCH_SYSTEM_PROXY') == '1'
    directory = default_dir()
    if not enabled and not (directory / 'system-proxy-recovery.json').exists():
        return None
    return Manager(app, directory, *native(), enabled=enabled)


def _code(exc):
    if isinstance(exc, sp.ProxyError) and str(exc) in (
            'gateway_unavailable', 'gateway_changed', 'settings_changed', 'scope_changed',
            'unsupported_settings', 'read_failed', 'write_failed', 'restore_unverified',
            'invalid_recovery_journal', 'journal_write_failed', 'unsafe_storage',
            'journal_cleanup_failed', 'route_already_present', 'recovery_pending'):
        return str(exc)
    return 'switch_failed'


class Manager:
    def __init__(self, app, directory, adapter, operations, *, enabled=True):
        self.app = app
        self.switch = sp.Switch(directory, adapter, operations)
        self.supported = operations is not None and getattr(operations, 'write_supported', True)
        self.enabled = enabled and self.supported
        self._lock = threading.RLock()
        self._state, self._code = 'off', ''
        self._closed = False
        self._thread = self._review = self._choice = None
        self._stop = threading.Event()
        self._generation = 0

    def _storage(self):
        directory = self.switch.directory
        for path in (directory.parent, directory):
            if path.is_symlink():
                raise sp.ProxyError('unsafe_storage')
            if os.name == 'posix' and path.exists():
                info = path.stat()
                if info.st_uid != os.getuid() or info.st_mode & 0o022:
                    raise sp.ProxyError('unsafe_storage')

    def status(self):
        with self._lock:
            state = self._state
            if self._thread is None and self.switch.journal.exists():
                state = 'recovery'
            return dict(state=state, port=self._choice.port if self._choice else None,
                        personal=bool(self._choice and self._choice.personal), code=self._code,
                        available=self.supported if state == 'recovery' else self.enabled and not self._closed)

    def _ready(self, recovery=False):
        if self._closed or self._thread or not self.supported or (not self.enabled and not recovery):
            raise sp.ProxyError('unavailable')
        if self.switch.journal.exists() != recovery:
            raise sp.ProxyError('recovery_pending' if not recovery else 'stale_review')

    def _prepare(self, public):
        with self._lock:
            self._ready()
            self._review = None
            self._generation += 1
            generation = self._generation
        # The listener may need the app mutex. Never wait for it under _lock.
        choice = select(self.app, allow_public=public)
        with self._lock:
            self._ready()
            if generation != self._generation or choice.personal == public:
                raise sp.ProxyError('stale_review')
            token = secrets.token_urlsafe(24)
            self._review = (token, time.monotonic() + 30, choice)
            return self.status() | dict(port=choice.port, personal=choice.personal, review=token)

    def _launch(self, choice):
        self._review = None
        self._generation += 1
        self._stop = threading.Event()
        self._state, self._code = ('starting' if choice else 'stopping'), ''
        self._choice = choice
        self._thread = threading.Thread(target=self._work, args=(choice,), name='system-proxy', daemon=True)
        try:
            self._thread.start()
        except RuntimeError:
            self._thread = self._choice = None
            self._state, self._code = 'error', 'switch_failed'
        return self.status()

    def _active(self):
        with self._lock:
            if not self._stop.is_set():
                self._state = 'active'

    def _work(self, choice):
        code = ''
        try:
            self._storage()
            if choice is None:
                self.switch.recover(confirmed=True)
            elif not self._stop.is_set():
                self.switch.run(choice.port, probe=choice.probe, confirmed=True,
                                stop=self._stop, allow_public=not choice.personal, on_active=self._active)
        except Exception as exc:
            code = _code(exc)
        finally:
            with self._lock:
                self._thread = self._choice = None
                self._state, self._code = ('error' if code else 'off'), code

    def stop(self):
        with self._lock:
            self._review = None
            self._generation += 1
            if self._thread is not None:
                self._state = 'stopping'
                self._stop.set()
            return self.status()

    def close(self):
        with self._lock:
            self._closed = True
            self.stop()
            thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout=4)

    def action(self, payload):
        if type(payload) is not dict:
            raise ValueError
        action = payload.get('action')
        if payload == {'action': 'status'}:
            return self.status()
        if payload == {'action': 'stop'}:
            return self.stop()
        public = payload.get('allow_public')
        if action == 'prepare' and set(payload) == {'action', 'allow_public'} and type(public) is bool:
            return self._prepare(public)
        if payload.get('confirm') is not True:
            raise ValueError
        with self._lock:
            if action == 'recover' and set(payload) == {'action', 'confirm'}:
                self._ready(recovery=True)
                return self._launch(None)
            if (action != 'start' or set(payload) != {'action', 'confirm', 'review', 'allow_public'}
                    or type(public) is not bool or type(payload['review']) is not str):
                raise ValueError
            self._ready()
            review, self._review = self._review, None
            if (review is None or not payload['review'].isascii()
                    or not secrets.compare_digest(review[0], payload['review'])
                    or time.monotonic() >= review[1] or review[2].personal == public):
                raise sp.ProxyError('stale_review')
            return self._launch(review[2])
