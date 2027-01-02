"""One opt-in desktop session per user. No system access on page load."""
from __future__ import annotations

import os
from pathlib import Path
import secrets
import sys
import threading
import time
import weakref

from . import system_proxy as sp


def select(app, *, allow_public=False):
    # Recovery needs only the journal and adapter. Importing the gateway
    # also initializes the scanner's TLS context and system trust store.
    from . import system_proxy_gateway
    return system_proxy_gateway.select(app, allow_public=allow_public)


def default_dir():
    return Path.home() / '.proxy-workbench' / 'system-proxy'


def native():
    if sys.platform == 'darwin':
        from .system_proxy_macos import Operations
        return sp.MacOS, Operations(default_dir())
    if sys.platform == 'win32':
        from .system_proxy_windows import Operations
        return sp.Windows, Operations()
    if sys.platform.startswith('linux'):
        names = os.environ.get('XDG_CURRENT_DESKTOP', '').split(':')
        if 'KDE' in names and 'GNOME' not in names:
            from .system_proxy_kde import operations
            return operations()
        from .system_proxy_gnome import DesktopGNOME, desktop_operations
        return DesktopGNOME, desktop_operations()
    return None, None


def all_browsers():
    """Whether every usual browser follows the proxy settings of this Linux desktop.

    Firefox follows them everywhere. Chrome, Chromium, Edge and their relatives do it only on a desktop that they know by
    its name, and not on XFCE, LXQt or a bare window manager. `packaging/linux_packages/check_desktops.py` asks real ones.
    """
    names = os.environ.get('XDG_CURRENT_DESKTOP', '').split(':')
    return (not {'GNOME', 'KDE', 'X-Cinnamon', 'Pantheon', 'Unity', 'COSMIC'}.isdisjoint(names)
            or os.environ.get('DESKTOP_SESSION') == 'mate')


def configured(app):
    default = '1' if sys.platform in ('darwin', 'win32') else '0'
    if sys.platform == 'linux' and all_browsers():
        default = '1'
    enabled = os.environ.get('PROXY_WORKBENCH_SYSTEM_PROXY', default) == '1'
    directory = default_dir()
    if not enabled and not (directory / 'system-proxy-recovery.json').exists():
        return None
    return Manager(app, directory, *native(), enabled=enabled)


def check_storage(directory):
    for path in (directory.parent, directory):
        if path.is_symlink() or getattr(path, 'is_junction', lambda: False)():
            raise sp.ProxyError('unsafe_storage')
        if os.name == 'posix' and path.exists():
            info = path.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o022:
                raise sp.ProxyError('unsafe_storage')


def _code(exc):
    if isinstance(exc, sp.RecoveryReadError):
        return exc.reason
    if isinstance(exc, sp.ProxyError) and str(exc) in (
            'gateway_unavailable', 'gateway_changed', 'settings_changed', 'scope_changed',
            'unsupported_settings', 'read_failed', 'write_failed', 'restore_unverified',
            'invalid_recovery_journal', 'journal_write_failed', 'unsafe_storage',
            'journal_cleanup_failed', 'route_already_present', 'recovery_pending', 'watch_failed',
            'stale_review', 'pac_in_use', 'recovery_available'):
        return str(exc)
    return 'switch_failed'


#: Journals that a manager of this process is working with. The gateway page and the open-internet
#: service have a manager each and share one journal: a record in use is not a record left by a crash.
_working = {}
_managers_lock = threading.Lock()
_managers = weakref.WeakSet()


def leave():
    """The session of the person ends: give the settings back now and take none again. Blocks for some seconds at most."""
    with _managers_lock:
        managers = set(_managers)
    managers.update(_working.values())
    for manager in managers:
        manager.close()


class Manager:
    #: Who works with the settings of the computer, for the interface of the other manager.
    owner = 'gateway'

    def __init__(self, app, directory, adapter, operations, *, enabled=True):
        self.app = app
        self.switch = sp.Switch(directory, adapter, operations)
        self.supported = operations is not None and getattr(operations, 'write_supported', True)
        self.personal_only = getattr(operations, 'personal_only', False) is True
        self._watch = None
        if getattr(operations, 'watch_required', False) is True:
            from .system_proxy_watch import watch
            self._watch = watch
            if os.name == 'posix' and os.geteuid() == 0:
                self.supported = False
        self.enabled = enabled and self.supported
        self._lock = threading.RLock()
        self._state, self._code = 'off', ''
        self._closed = False
        self._thread = self._review = self._choice = None
        self._stop = threading.Event()
        self._generation = 0
        with _managers_lock:
            _managers.add(self)

    def status(self):
        with self._lock:
            state, code = self._state, self._code
            available = self.enabled and not self._closed
            holder = _working.get(self.switch.journal)
            if self._thread is not None or holder is self:
                holder = None
            elif holder is not None or self.switch.journal.exists() and self._elsewhere():
                return dict(state='off', port=None, personal_only=self.personal_only, personal=False,
                            code='session_busy', available=False, holder=holder.owner if holder else 'other')
            elif self.switch.journal.exists():
                state, available = 'recovery', self.supported
            return dict(state=state, port=self._choice.port if self._choice else None,
                        personal_only=self.personal_only, personal=bool(self._choice and self._choice.personal),
                        code=code, available=available)

    def _elsewhere(self):
        """Whether another process is working with the journal, so that it is not a leftover of a crash."""
        if self.owner != 'gateway' or not self.switch.lock.exists():
            return False                    # The open-internet service waits for the other process by itself.
        try:
            with self.switch._guard():
                return False
        except RuntimeError:
            return True
        except OSError:
            return False

    def _ready(self, recovery=False):
        if self._closed or self._thread or not self.supported or (not self.enabled and not recovery):
            raise sp.ProxyError('unavailable')
        if self.switch.journal.exists() != recovery:
            raise sp.ProxyError('recovery_pending' if not recovery else 'stale_review')

    def _prepare(self, public):
        if self.personal_only and public:
            raise sp.ProxyError('gateway_unavailable')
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

    def _inspect(self, *, release=False):
        with self._lock:
            self._ready(recovery=True)
            if (not release and self.switch.adapter not in (sp.MacOS, sp.Windows)
                    and getattr(self.switch.operations, 'review_recovery', False) is not True):
                raise sp.ProxyError('unavailable')
            self._review = None
            self._generation += 1
            generation = self._generation
        # Native reads may wait for publication. Do not block stop, close or
        # status, and discard the result if a newer request overtakes us.
        try:
            check_storage(self.switch.directory)
            plan = self.switch.inspect_release() if release else self.switch.inspect_recovery()
            code = ''
        except RuntimeError:
            code = 'session_busy'
        except sp.ProxyError as exc:
            code = _code(exc)
        with self._lock:
            self._ready(recovery=True)
            if generation != self._generation:
                raise sp.ProxyError('stale_review')
            # A release is offered because of a conflict, which stays visible until it is settled.
            self._code = code or (plan.reason if release else '')
            if code:
                return dict(plan='blocked', code=code)
            token = secrets.token_urlsafe(24)
            self._review = (token, time.monotonic() + 30, plan)
            if release:
                return dict(plan='release', remains=plan.remains, code=plan.reason, port=plan.port, review=token)
            return dict(plan=plan.action, port=plan.port, review=token)

    def _consume(self, token, *, plan=None):
        """Return the reviewed plan of this type, or the reviewed listener without one."""
        review, self._review = self._review, None
        plans = (sp.RecoveryPlan, sp.ReleasePlan)
        if (review is None or not token.isascii() or not secrets.compare_digest(review[0], token)
                or time.monotonic() >= review[1]
                or not (isinstance(review[2], plan) if plan else not isinstance(review[2], plans))):
            raise sp.ProxyError('stale_review')
        return review[2]

    def release(self, *, confirmed=False, keep=False, port=None):
        """Give up a session that cannot be restored and leave the system settings as they are. Blocks.

        Nobody has to agree when nothing of the session is left in the settings. A request of
        the owner (`confirmed`) also covers a leftover that is not in use. An address that is
        still in use, or settings that cannot be read, take an explicit `keep`. With `port`
        only a session of that port is given up. Returns what is left.
        """
        accepted = ('none', 'saved', 'active', 'unknown')[:4 if confirmed and keep else 2 if confirmed else 1]
        with self._lock:
            self._ready(recovery=True)
            self._review = None
            self._generation += 1
        check_storage(self.switch.directory)
        try:
            plan = self.switch.inspect_release()
            if port is not None and plan.port not in (None, port):
                raise sp.ProxyError('recovery_pending')
            if plan.remains not in accepted:
                raise sp.ProxyError(plan.reason if confirmed else 'recovery_pending')
            self.switch.release(confirmed=confirmed, reviewed=plan)
        except RuntimeError:
            raise sp.ProxyError('session_busy') from None
        with self._lock:
            if self._thread is None:
                self._state, self._code = 'off', ''
        return plan.remains

    def _launch(self, choice, *, reviewed=None):
        self._review = None
        self._generation += 1
        self._stop = threading.Event()
        self._state, self._code = ('starting' if choice else 'stopping'), ''
        self._choice = choice
        if choice and sys.platform == 'win32':
            from .session_end_windows import SESSION
            SESSION.watch()
        self._thread = threading.Thread(target=self._work, args=(choice, reviewed), name='system-proxy', daemon=True)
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

    def _work(self, choice, reviewed):
        code, journal = '', self.switch.journal
        holder = _working.setdefault(journal, self)
        try:
            check_storage(self.switch.directory)
            if isinstance(reviewed, sp.ReleasePlan):
                self.switch.release(confirmed=True, reviewed=reviewed)
            elif choice is None:
                self.switch.recover(confirmed=True, reviewed=reviewed)
            elif not self._stop.is_set():
                self.switch.run(choice.port, probe=choice.probe, confirmed=True,
                                stop=self._stop, allow_public=not choice.personal, on_active=self._active,
                                watch=self._watch)
        except Exception as exc:
            code = _code(exc)
            if code == 'write_failed' and getattr(self.switch.operations, 'denied', False) is True:
                # The user closed the system password window or cannot open one.
                code = 'authorization_denied'
        finally:
            with self._lock:
                self._thread = self._choice = None
                self._state, self._code = ('error' if code else 'off'), code
                if holder is self:
                    del _working[journal]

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
        if payload == {'action': 'inspect'}:
            return self._inspect()
        if payload == {'action': 'inspect_release'}:
            return self._inspect(release=True)
        public = payload.get('allow_public')
        if action == 'prepare' and set(payload) == {'action', 'allow_public'} and type(public) is bool:
            return self._prepare(public)
        if payload.get('confirm') is not True:
            raise ValueError
        with self._lock:
            if action == 'recover' and set(payload) == {'action', 'confirm'}:
                self._ready(recovery=True)
                return self._launch(None)
            if (action in ('recover', 'release') and set(payload) == {'action', 'confirm', 'review'}
                    and type(payload['review']) is str):
                self._ready(recovery=True)
                plan = sp.RecoveryPlan if action == 'recover' else sp.ReleasePlan
                return self._launch(None, reviewed=self._consume(payload['review'], plan=plan))
            if (action != 'start' or set(payload) != {'action', 'confirm', 'review', 'allow_public'}
                    or type(public) is not bool or type(payload['review']) is not str):
                raise ValueError
            self._ready()
            choice = self._consume(payload['review'])
            if choice.personal == public:
                raise sp.ProxyError('stale_review')
            return self._launch(choice)
