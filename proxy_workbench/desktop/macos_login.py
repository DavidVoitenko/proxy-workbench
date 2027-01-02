"""One user-owned LaunchAgent. Never load a downloaded plist or modify another installation."""
from __future__ import annotations

import errno
import os
import plistlib
import stat
import sys
import tempfile
import time
from pathlib import Path
from xml.parsers.expat import ExpatError

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.i18n import tr

from . import autostart as login
from .profile import DesktopError


def _quarantined(fd):
    # macOS 27 no longer loads a quarantined LaunchAgent. Ask for the size only.
    if sys.platform != 'darwin':
        return False
    import ctypes as c
    query = c.CDLL(None, use_errno=True).fgetxattr
    query.argtypes = [c.c_int, c.c_char_p, c.c_void_p, c.c_size_t, c.c_uint32, c.c_int]
    query.restype = c.c_ssize_t
    if query(fd, b'com.apple.quarantine', None, 0, 0, 0) >= 0:
        return True
    if c.get_errno() != errno.ENOATTR:
        raise OSError
    return False


def _read(path):
    if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
        raise ValueError
    try:
        flags = os.O_NOFOLLOW | os.O_NONBLOCK if os.name == 'posix' else os.O_BINARY
        fd = os.open(path, os.O_RDONLY | flags)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as handle:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not 0 < info.st_size <= 65536
                or os.name == 'posix' and (info.st_uid != os.getuid() or info.st_mode & 0o022)):
            raise ValueError
        raw = handle.read(65537)
        if len(raw) != info.st_size:
            raise ValueError
        return plistlib.loads(raw), _quarantined(fd)


def _gone(found):
    """Our own login item for a program that no longer exists: somebody moved the application or deleted that copy.

    Nobody else can take such an item out, and it starts nothing. A disk that is not connected now proves nothing.
    """
    program = found.get('ProgramArguments')
    if (found.get('Label') != login.AUTOSTART_ID or 'Program' in found
            or found.get('RunAtLoad') is not True or found.get('KeepAlive') is not False
            or type(program) is not list or '--background' not in program
            or not all(type(part) is str for part in program)):
        return False
    path = Path(program[0])
    return (path.is_absolute() and tuple(part.lower() for part in path.parts[1:2]) != ('volumes',)
            and not os.path.lexists(path))


def status(path, command, *, data=None):
    def result(supported, enabled, reason):
        return login.AutostartStatus('darwin', supported, enabled, path, command, reason)

    try:
        item = _read(path)
        if item is None:
            return result(True, False, tr('Запуск при входе выключен.', 'Start at login is off.'))
        found, blocked = item
        # Older releases omitted --data and resolved symlinks in a virtual environment.
        old = list(command[:command.index('--background') + 1])
        mine = [list(command), old, [str(Path(old[0]).resolve()), *old[1:]]]
        if data is not None:                    # The page names the folder in any case, the menu only when it is not the usual one.
            mine += [[*item, '--data', str(Path(data).resolve())] for item in mine[1:]]
        if type(found) is dict and found.get('ProgramArguments') not in mine and _gone(found):
            return result(True, False, tr('Автозапуск ведёт к программе, которой больше нет. Включите его заново.',
                                          'The login item starts a copy that is gone. Turn it on again.'))
        if (type(found) is not dict or found.get('Label') != login.AUTOSTART_ID
                or found.get('ProgramArguments') not in mine or 'Program' in found
                or found.get('RunAtLoad') is not True or found.get('KeepAlive') is not False):
            raise ValueError
    except (OSError, ValueError, TypeError, OverflowError, RecursionError, ExpatError, plistlib.InvalidFileException):
        return result(False, False, tr('Проверьте файл автозапуска. Возможно, он принадлежит другой установке.',
                                       'Check the login item. It may belong to another installation.'))
    if blocked or found.get('Disabled'):
        return result(True, False, tr('macOS заблокировала автозапуск. Включите его заново.',
                                      'macOS blocked the login item. Turn it on again.'))
    return result(True, True, tr('Запуск при входе включён.', 'Start at login is on.'))


def change(layout, enabled, environ, executable, now):
    from . import host
    path = login.autostart_path(platform='darwin', environ=environ)
    command = login.autostart_command(platform='darwin', executable=executable, layout=layout)
    bundle = host.macos_bundle(command[0])
    on_disk_image = (bundle is not None and bundle.parent.parent == Path('/Volumes')
                     and bundle.parent.name.startswith('Proxy Workbench'))
    if enabled and ('AppTranslocation' in Path(command[0]).parts or on_disk_image):
        raise DesktopError(tr('Перенесите программу в «Программы» и откройте её оттуда.',
                              'Move the app to Applications and open it there.'))
    with login._preferences_lock:
        current = status(path, command, data=layout.data)
        if not current.supported:
            raise DesktopError(current.reason)
        prefs = host.read_preferences(layout, strict=True)
        prefs['autostart'] = {'enabled': enabled, 'changed_at': time.time() if now is None else now,
                              'platform': 'darwin', 'gateway': False, 'version': PRODUCT_VERSION,
                              'command': list(command) if enabled else []}
        if enabled:
            layout.logs.mkdir(parents=True, exist_ok=True)
            path.parent.mkdir(parents=True, exist_ok=True)
        if enabled or path.exists():
            with tempfile.TemporaryDirectory(dir=path.parent, prefix='.pw-login-') as folder:
                backup = Path(folder) / 'previous'
                if path.exists():
                    path.rename(backup)
                try:
                    if enabled:
                        log = layout.logs / 'autostart.log'
                        content = login._launch_agent_plist(
                            command, environment=login._login_environment(layout, 'darwin'),
                            working_directory=bundle if host.frozen() else Path(login.PACKAGE).parent, stdout=log, stderr=log)
                        login._write_text(path, content)
                        check = status(path, command, data=layout.data)
                        if not check.enabled:
                            raise DesktopError(check.reason)
                    host.save_preferences(layout, prefs)
                except BaseException:
                    if backup.exists():
                        backup.replace(path)
                    elif enabled:
                        path.unlink(missing_ok=True)
                    raise
        else:
            host.save_preferences(layout, prefs)
    host.journal(layout, 'autostart.enabled' if enabled else 'autostart.disabled', platform='darwin')
    return status(path, command, data=layout.data)
