"""One opt-in desktop session per user. No system access on page load."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tempfile
import threading
import time
import weakref

from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from proxy_workbench.base.maintenance import exclusive_lock
from . import system_proxy as sp


NO_SYSTEM_PROXY_DESKTOPS = frozenset({'xfce', 'lxqt'})
LINUX_RECOVERY_DESKTOP = 'proxy-workbench-restore-proxy.desktop'
LINUX_RECOVERY_MARKER = 'X-Proxy-Workbench-Recovery=true'


def linux_desktop(environ=None):
    """Classify XDG_CURRENT_DESKTOP into 'gnome', 'kde', 'xfce', 'lxqt' or ''."""
    from .system_proxy_gnome import GNOME_DESKTOPS
    env = os.environ if environ is None else environ
    tokens = {part.strip().casefold() for part in env.get('XDG_CURRENT_DESKTOP', '').split(':') if part.strip()}
    if tokens & GNOME_DESKTOPS:
        return 'gnome'
    if 'kde' in tokens:
        return 'kde'
    if 'xfce' in tokens:
        return 'xfce'
    if 'lxqt' in tokens:
        return 'lxqt'
    return ''


def desktop_proxy_info(environ=None):
    """Describe whether this desktop has a common proxy setting for browsers."""
    if not sys.platform.startswith('linux'):
        return dict(supported=True, desktop='', reason='')
    desktop = linux_desktop(environ)
    if desktop in ('gnome', 'kde'):
        return dict(supported=True, desktop=desktop, reason='')
    if desktop in NO_SYSTEM_PROXY_DESKTOPS:
        return dict(supported=False, desktop=desktop, reason='desktop_no_system_proxy')
    return dict(supported=False, desktop=desktop, reason='system_proxy_unsupported')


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
        if linux_desktop() == 'kde':
            from .system_proxy_kde import KDE, Operations
            return KDE, Operations()
        from .system_proxy_gnome import DesktopGNOME, desktop_operations
        return DesktopGNOME, desktop_operations()
    return None, None


def configured(app):
    default = '1' if sys.platform in ('darwin', 'win32') else '0'
    if sys.platform.startswith('linux') and linux_desktop() in ('gnome', 'kde'):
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
            if not self.supported and state == 'off' and not code and sys.platform.startswith('linux'):
                if linux_desktop() in NO_SYSTEM_PROXY_DESKTOPS:
                    code = 'desktop_no_system_proxy'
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
        if sys.platform.startswith('linux'):
            disarm_linux_recovery()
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
                if sys.platform.startswith('linux') and not self.switch.journal.exists():
                    disarm_linux_recovery()
            elif not self._stop.is_set():
                self.switch.run(choice.port, probe=choice.probe, confirmed=True,
                                stop=self._stop, allow_public=not choice.personal, on_active=self._active,
                                watch=self._watch)
                if sys.platform.startswith('linux') and not self.switch.journal.exists():
                    disarm_linux_recovery()
        except Exception as exc:
            code = _code(exc)
            if (sys.platform.startswith('linux') and not isinstance(exc, RuntimeError)
                    and not self.switch.journal.exists()):
                disarm_linux_recovery()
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


_TERMINAL_RECOVERY_ERRORS = frozenset({
    'settings_changed', 'scope_changed', 'unsupported_settings',
    'pac_in_use', 'invalid_recovery_journal',
})


def _linux_login_home():
    if not sys.platform.startswith('linux'):
        return None
    try:
        uid = os.getuid()
        geteuid = getattr(os, 'geteuid', lambda: uid)
        if not uid or uid != geteuid():
            return None
        getgid = getattr(os, 'getgid', None)
        getegid = getattr(os, 'getegid', None)
        if getgid is not None and getegid is not None and getgid() != getegid():
            return None
        import pwd
        from proxy_workbench.desktop.updates import portable_profile
        home = Path(pwd.getpwuid(uid).pw_dir)
        if not home.is_absolute():
            return None
        login = portable_profile.login or os.environ
        config_home = login.get('XDG_CONFIG_HOME')
        if config_home not in (None, '', str(home / '.config')):
            return None
        info = home.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid:
            return None
        return home
    except (ImportError, KeyError, OSError, AttributeError, ValueError):
        return None


def linux_recovery_entry_path(*, create=False):
    """Return the per-user one-time autostart .desktop path, or None if unsafe/unavailable."""
    home = _linux_login_home()
    if home is None:
        return None
    uid = os.getuid()
    config = home / '.config'
    autostart = config / 'autostart'
    for folder in (config, autostart):
        if folder.is_symlink():
            return None
        if not folder.exists():
            if not create:
                return None
            try:
                folder.mkdir(mode=0o700)
            except FileExistsError:
                pass
            except OSError:
                return None
        try:
            info = folder.lstat()
        except OSError:
            return None
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != uid or info.st_mode & 0o022:
            return None
    return autostart / LINUX_RECOVERY_DESKTOP


def _desktop_quote(arg):
    if any(ch in arg for ch in '\r\n\0'):
        raise ValueError('invalid recovery command character')
    escaped = re.sub(r'(["`\$\\])', r'\\\1', arg)
    return '"' + escaped.replace('\\', '\\\\').replace('%', '%%') + '"'


_REAL_EXECUTABLE = sys.executable


def _linux_recovery_command():
    executable = getattr(sys, 'executable', _REAL_EXECUTABLE)
    if getattr(sys, 'frozen', False):
        image = os.environ.get('APPIMAGE')
        if image:
            image_path = Path(image)
            if image_path.is_absolute() and not image_path.is_symlink() and image_path.is_file():
                return ('env', 'APPIMAGE_EXTRACT_AND_RUN=1', str(image_path), '--restore-system-proxy')
        appdir_raw = os.environ.get('APPDIR')
        if appdir_raw:
            appdir = Path(appdir_raw)
            if ((appdir / 'usr/share/proxy-workbench/installed-package').is_file()
                    and Path('/usr/bin/proxy-workbench').is_file()):
                return ('/usr/bin/proxy-workbench', '--restore-system-proxy')
            if (appdir / 'AppRun').is_file():
                return (str(appdir / 'AppRun'), '--restore-system-proxy')
        return (executable, '--restore-system-proxy')
    return (executable, '-m', 'proxy_workbench.network.system_proxy_runtime', '--restore-after-power-loss')


def _is_recovery_entry(path):
    try:
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_uid != os.getuid() or info.st_size > 4096):
            return False
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            if not os.path.samestat(info, os.fstat(stream.fileno())):
                return False
            raw = stream.read(4097)
        return len(raw) <= 4096 and LINUX_RECOVERY_MARKER.encode('ascii') in raw.splitlines()
    except OSError:
        return False


def _linux_recovery_workdir():
    if getattr(sys, 'frozen', False):
        return None
    root = Path(__file__).resolve().parents[2]
    if 'site-packages' in root.parts or 'dist-packages' in root.parts:
        return None
    if not (root / 'proxy_workbench' / '__init__.py').is_file():
        return None
    text = str(root)
    if any(ch in text for ch in '\r\n\0'):
        return None
    return text.replace('\\', '\\\\')


def arm_linux_recovery():
    """Install a one-time per-user autostart entry that restores our proxy after a power cut."""
    if not sys.platform.startswith('linux'):
        return None
    path = linux_recovery_entry_path(create=True)
    if path is None:
        return None
    if os.path.lexists(path) and not _is_recovery_entry(path):
        return None
    try:
        command = ' '.join(_desktop_quote(part) for part in _linux_recovery_command())
    except ValueError:
        return None
    lines = [
        '[Desktop Entry]',
        'Type=Application',
        'Name=Proxy Workbench proxy recovery',
        f'Exec={command}',
    ]
    workdir = _linux_recovery_workdir()
    if workdir is not None:
        lines.append(f'Path={workdir}')
    lines.extend((
        'Terminal=false',
        'NoDisplay=true',
        'X-GNOME-Autostart-enabled=true',
        LINUX_RECOVERY_MARKER,
        '',
    ))
    content = '\n'.join(lines).encode('utf-8')
    temp_path = None
    try:
        fd, raw_name = tempfile.mkstemp(dir=path.parent, prefix='.pwb-restore-', suffix='.tmp')
        temp_path = Path(raw_name)
        with os.fdopen(fd, 'wb') as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(content)
            stream.flush()
            _durable_file(stream.fileno())
        os.replace(temp_path, path)
        temp_path = None
        _sync_directory(path.parent)
        return path
    except OSError:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except OSError:
                pass
        return None


def disarm_linux_recovery():
    """Remove our one-time recovery autostart entry if it exists and carries our marker."""
    if not sys.platform.startswith('linux'):
        return False
    path = linux_recovery_entry_path(create=False)
    if path is None or not os.path.lexists(path):
        return False
    if not _is_recovery_entry(path):
        return False
    try:
        path.unlink()
        _sync_directory(path.parent)
        return True
    except OSError:
        return False


def _journal_platform(directory):
    journal = directory / 'system-proxy-recovery.json'
    info = journal.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 8192
            or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise sp.ProxyError('invalid_recovery_journal')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    with os.fdopen(os.open(journal, flags), 'rb') as stream:
        raw = stream.read(8193)
    body = json.loads(raw.partition(b'\n')[2])
    platform = body.get('platform') if type(body) is dict else None
    if platform not in ('gnome', 'kde'):
        raise sp.ProxyError('invalid_recovery_journal')
    return platform


def _recovery_backend(platform):
    if platform == 'kde':
        from .system_proxy_kde import KDE, Operations
        return KDE, Operations()
    from .system_proxy_gnome import DesktopGNOME, desktop_operations
    return DesktopGNOME, desktop_operations(allow_recovery=True)


def restore_after_power_loss(directory=None):
    """One-time recovery: restore our proxy settings if still ours, then remove the autostart entry."""
    if not sys.platform.startswith('linux'):
        return 0
    try:
        uid = os.getuid()
        if not uid or os.geteuid() != uid or os.geteuid() == 0:
            return 1
    except AttributeError:
        return 1
    directory = Path(directory) if directory is not None else default_dir()
    try:
        check_storage(directory)
        lock_path = directory / 'system-proxy.lock'
        if lock_path.is_symlink():
            return 0
        if not directory.exists():
            disarm_linux_recovery()
            return 0
        with exclusive_lock(lock_path):
            disarm = False
            restore_bus = False
            previous_bus = os.environ.get('DBUS_SESSION_BUS_ADDRESS')
            try:
                journal = directory / 'system-proxy-recovery.json'
                if not journal.exists():
                    disarm = True
                    return 0
                platform = _journal_platform(directory)
                if platform == 'gnome' and not previous_bus:
                    bus_path = Path(f'/run/user/{uid}/bus')
                    try:
                        bus_info = bus_path.lstat()
                    except OSError:
                        bus_info = None
                    if (bus_info is not None and stat.S_ISSOCK(bus_info.st_mode)
                            and bus_info.st_uid == uid):
                        os.environ['DBUS_SESSION_BUS_ADDRESS'] = f'unix:path={bus_path}'
                        restore_bus = True
                adapter, operations = _recovery_backend(platform)
                switch = sp.Switch(directory, adapter, operations)
                record = switch._load()
                switch._restore(record, after_crash=True)
                disarm = not journal.exists()
                return 0
            except sp.ProxyError as exc:
                # Only remove the one-time entry when the journal is invalid or another
                # program owns the proxy; keep it on transient errors (e.g. D-Bus not ready).
                if str(exc) in _TERMINAL_RECOVERY_ERRORS:
                    disarm = True
                return 0
            except (ValueError, KeyError):
                disarm = True
                return 0
            except (OSError, RuntimeError):
                return 0
            finally:
                if restore_bus:
                    if previous_bus is None:
                        os.environ.pop('DBUS_SESSION_BUS_ADDRESS', None)
                    else:
                        os.environ['DBUS_SESSION_BUS_ADDRESS'] = previous_bus
                if disarm:
                    disarm_linux_recovery()
    except RuntimeError:
        # Another Proxy Workbench process holds the lock; leave both proxy and autostart entry alone.
        return 0
    except (sp.ProxyError, OSError):
        return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args == ['--restore-after-power-loss']:
        return restore_after_power_loss()
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
