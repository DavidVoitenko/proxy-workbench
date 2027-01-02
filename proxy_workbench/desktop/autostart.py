"""User-controlled login items for macOS, Linux and Windows.

Read the running host's platform and entry path when building a command. A
source login must launch desktop.py with its original interpreter, including
the interpreter selected by a virtual environment.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass
import os
from pathlib import Path
import plistlib
import re
import shlex
import subprocess
import tempfile
import time

from .profile import DesktopError, _preferences_lock, _unlink
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.paths import PACKAGE

AUTOSTART_ID = 'com.proxy-workbench.desktop'
AUTOSTART_VALUE = 'ProxyWorkbench'
WINDOWS_RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
#: Where Task Manager and the settings of Windows keep their own switch for each entry of the Run key.
WINDOWS_APPROVED_KEY = r'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run'
AUTOSTART_DESKTOP_NAME = 'proxy-workbench.desktop'


@dataclass(frozen=True)
class AutostartStatus:
    """Whether the application starts when the user logs in, and why not."""

    platform: str
    supported: bool
    enabled: bool
    path: Path | None = None
    command: tuple = ()
    reason: str = ''
    changed_at: float | None = None
    refused: bool = False       # The entry is ours and still there, but it is switched off in Windows itself.

    def as_dict(self):
        return dict(platform=self.platform, supported=self.supported, enabled=self.enabled,
                    path=str(self.path) if self.path else None, command=list(self.command),
                    reason=self.reason, changed_at=self.changed_at)


def _home(environ=None):
    environ = os.environ if environ is None else environ
    return Path(environ.get('HOME') or Path.home())


def autostart_path(*, platform=None, environ=None):
    """Where this platform keeps a per-user login item for this application."""
    from .host import sys
    platform = sys.platform if platform is None else platform
    home = _home(environ)
    if platform == 'darwin':
        return home / 'Library' / 'LaunchAgents' / f'{AUTOSTART_ID}.plist'
    if platform == 'win32':
        return None
    config = Path((os.environ if environ is None else environ).get('XDG_CONFIG_HOME')
                  or home / '.config') / 'autostart'
    return config / AUTOSTART_DESKTOP_NAME


def _windows_programs(executable):
    """Prefer the windowed sibling in this installation, never a PATH lookup."""
    from .host import frozen, sys
    program = Path(executable or sys.executable).absolute()
    names = (('proxy-workbench-gui.exe', 'proxy-workbench-cli.exe') if frozen()
             else ('pythonw.exe', 'python.exe'))
    if program.name.lower() not in names:
        return (program,)
    return tuple(program if name == program.name.lower() else program.with_name(name)
                 for name in names if name == program.name.lower() or program.with_name(name).is_file())


def autostart_command(*, platform=None, executable=None, layout=None):
    """The command a login item runs: no browser, the menu bar is the interface."""
    from . import host as desktop
    platform = desktop.sys.platform if platform is None else platform
    if platform in ('linux', 'win32') and layout is not None:
        # Keep a venv's interpreter path (resolving symlinks loses the venv).
        # An AppImage runs from a folder that is another one after every start, so its file is what starts again.
        image = os.environ.get('APPIMAGE') if platform == 'linux' and executable is None and desktop.frozen() else None
        program = str(_windows_programs(executable)[0] if platform == 'win32'
                      else Path(executable or image or desktop.sys.executable).absolute())
        args = () if desktop.frozen() else (str(Path(desktop.LOGIN_SCRIPT).resolve()),)
        return (program, *args, '--background', '--data', str(layout.data.resolve()))
    if platform == 'darwin' and layout is not None:
        program = str(Path(executable or desktop.sys.executable).absolute())
        args = () if desktop.frozen() else ('-m', 'proxy_workbench.desktop')
        profile = ('--data', str(layout.data.resolve())) if layout.mode == 'environment' else ()
        return (program, *args, '--background', *profile)
    program = str(Path(executable or desktop.sys.executable).resolve())
    if desktop.frozen():
        return (program, '--background')
    return (program, '-m', 'proxy_workbench.desktop', '--background')  # layout: keep


def _windows_run_value(key=None):
    """Keep the type. A REG_EXPAND_SZ with identical text is not our entry."""
    import winreg
    try:
        if key is not None:
            return winreg.QueryValueEx(key, AUTOSTART_VALUE)
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            return winreg.QueryValueEx(key, AUTOSTART_VALUE)
    except FileNotFoundError:
        return None


def _windows_approved_value():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_APPROVED_KEY, 0, winreg.KEY_QUERY_VALUE) as key:
            return winreg.QueryValueEx(key, AUTOSTART_VALUE)
    except OSError:
        return None


def _is_windows_refused(item):
    import winreg
    return bool(item and item[1] == winreg.REG_BINARY and item[0] and item[0][0] & 1 == 1)


def _windows_refused():
    """Whether the person has switched our entry off in Task Manager. An odd first byte says so."""
    return _is_windows_refused(_windows_approved_value())


@contextlib.contextmanager
def _windows_approved_allow():
    """Clear a Task Manager disable flag before saving preferences, restoring it on rollback."""
    import winreg
    item = _windows_approved_value()
    if not _is_windows_refused(item):
        yield
        return
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as key:
        try:
            winreg.DeleteValue(key, AUTOSTART_VALUE)
        except FileNotFoundError:
            yield
            return
    try:
        yield
    except BaseException:
        with contextlib.suppress(OSError), winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, WINDOWS_APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, AUTOSTART_VALUE, 0, item[1], item[0])
        raise


def _windows_gone(value, kind):
    """Our own entry for a program that no longer exists: each ZIP opens in a folder of its own, and the old one went.

    A disk that is not connected now proves nothing.
    """
    text = re.fullmatch(r'(?:"([^"]+)"|(\S+)) --background(?: --data .+)?', value[0]) if value[1] == kind else None
    path = Path(text[1] or text[2]) if text else None
    return (path is not None and path.name.lower() in ('proxy-workbench-gui.exe', 'proxy-workbench-cli.exe')
            and path.is_absolute() and os.path.isdir(path.anchor) and not os.path.lexists(path))


def _windows_login_status(command, executable, value):
    import winreg
    if value is not None:
        # Previous versions wrote the console path, and older installers
        # omitted --data. Only accept exact commands from the same directory.
        for program in _windows_programs(executable):
            previous = autostart_command(platform='win32', executable=program)
            for candidate in ((str(program), *command[1:]), previous):
                if value == (subprocess.list2cmdline(candidate), winreg.REG_SZ):
                    if _windows_refused():
                        return AutostartStatus('win32', True, False, None, candidate, tr(
                            'Автозапуск выключен в Windows, в диспетчере задач или параметрах.',
                            'Start at login is off in Windows, in Task Manager or Settings.'), refused=True)
                    return AutostartStatus('win32', True, True, None, candidate,
                                           tr('запуск при входе: ключ Run в профиле пользователя',
                                              'start at login: the Run key of the current user'))
        if _windows_gone(value, winreg.REG_SZ):
            return AutostartStatus('win32', True, False, None, command, tr(
                'Автозапуск ведёт к программе, которой больше нет. Включите его заново.',
                'The login item starts a copy that is gone. Turn it on again.'))
        return AutostartStatus('win32', False, False, reason=tr(
            'Автозапуск занят другой установкой.', 'Another installation owns the login item.'))
    return AutostartStatus('win32', True, False, None, command,
                           tr('запуск при входе выключен', 'start at login is off'))


def autostart_status(layout=None, *, platform=None, environ=None, executable=None):
    """Read the login item.  Never writes, never guesses an intention.

    The preference is the user's decision; the file is the fact.  When they
    disagree the file wins and the reason says so, because a login item that
    exists is the thing a user can actually see.
    """
    from .host import sys
    platform = sys.platform if platform is None else platform
    if layout is not None and layout.portable and platform in ('linux', 'win32'):
        return AutostartStatus(platform, False, False, reason=tr(
            'Для переносимой копии автозапуск отключён.', 'Start at login is disabled for portable copies.'))
    command = autostart_command(platform=platform, executable=executable, layout=layout)
    if platform == 'win32':
        try:
            return _windows_login_status(command, executable, _windows_run_value())
        except (ImportError, OSError):
            return AutostartStatus(platform, False, False, reason=tr(
                'Не удалось прочитать автозапуск.', 'Could not read the login item.'))
    path = autostart_path(platform=platform, environ=environ)
    if platform != 'darwin' and platform.startswith('linux'):
        if layout is not None and path.is_file():
            try:
                lines = path.read_text(encoding='utf-8').splitlines()
            except (OSError, UnicodeError):
                return AutostartStatus(platform, False, False, path, reason=tr(
                    'Не удалось прочитать автозапуск.', 'Could not read the login item.'))
            previous = autostart_command(platform=platform, executable=executable)
            legacy = ' '.join(f'"{part}"' if ' ' in part else part for part in previous)
            if not any(f'Exec={line}' in lines for line in (_linux_exec(command), legacy)):
                if _linux_gone(lines):
                    return AutostartStatus(platform, True, False, path, command, tr(
                        'Автозапуск ведёт к программе, которой больше нет. Включите его заново.',
                        'The login item starts a copy that is gone. Turn it on again.'))
                return AutostartStatus(platform, False, False, path, reason=tr(
                    'Автозапуск занят другой установкой.', 'Another installation owns the login item.'))
            if 'Hidden=true' in lines or 'X-GNOME-Autostart-enabled=false' in lines:
                return AutostartStatus(platform, True, False, path, command,
                                       tr('Автозапуск выключен в системе.', 'Login item disabled by the system.'))
        return AutostartStatus(platform, True, path.is_file() if path else False, path, command,
                               tr('запуск при входе включён', 'start at login is on')
                               if path and path.is_file() else tr('запуск при входе выключен',
                                                                  'start at login is off'))
    if platform != 'darwin':
        return AutostartStatus(platform, False, False, path, command, tr(
            'запуск при входе на этой платформе не настроен',
            'start at login is not configured for this platform'))
    from .macos_login import status
    return status(path, command, data=layout.data if layout is not None else None)


def _launch_agent_plist(command, *, environment=None, working_directory=None,
                        stdout=None, stderr=None):
    payload = {
        'Label': AUTOSTART_ID,
        'ProgramArguments': list(command),
        'RunAtLoad': True,
        # A login item is not a service: if the user quits the application, it
        # stays quit until the next login.
        'KeepAlive': False,
        'ProcessType': 'Background',
    }
    if environment:
        payload['EnvironmentVariables'] = {str(k): str(v) for k, v in environment.items()}
    if working_directory:
        payload['WorkingDirectory'] = str(working_directory)
    if stdout:
        payload['StandardOutPath'] = str(stdout)
    if stderr:
        payload['StandardErrorPath'] = str(stderr)
    return plistlib.dumps(payload, sort_keys=True).decode('utf-8')


def _login_environment(layout, platform):
    """What a login item needs to find this installation from a cold start."""
    from .host import frozen
    environ = {}
    if platform == 'darwin' and not frozen():
        environ['PYTHONPATH'] = str(Path(PACKAGE).parent)
        environ['PYTHONUTF8'] = '1'
        environ['PYTHONUNBUFFERED'] = '1'
    return environ


def _linux_exec(command):
    """Quote desktop-entry arguments, including field codes, without a shell."""
    def quote(arg):
        if any(c in arg for c in '\r\n\0'):
            raise DesktopError(tr('Недопустимый путь.', 'Invalid login item path.'))
        arg = re.sub(r'(["\x60$\\])', r'\\\1', arg)
        return '"' + arg.replace('\\', '\\\\').replace('%', '%%') + '"'
    return ' '.join(map(quote, command))


def _linux_gone(lines):
    """Our own entry for a program that no longer exists: each AppImage has its version in its name, and the old one went.

    A line with escapes is not judged, because it could be read wrongly. A disk that is not connected now proves nothing.
    """
    line = next((line[5:] for line in lines if line.startswith('Exec=')), '')
    try:
        command = [part.replace('%%', '%') for part in shlex.split(line)]
    except ValueError:
        return False
    if '\\' in line or '--background' not in command:
        return False
    path = Path(command[0])
    return path.is_absolute() and path.parts[1:2] not in (('media',), ('mnt',), ('run',)) and not os.path.lexists(path)


def _write_windows_run(key, value):
    import winreg
    if value is None:
        winreg.DeleteValue(key, AUTOSTART_VALUE)
    else:
        winreg.SetValueEx(key, AUTOSTART_VALUE, 0, value[1], value[0])


@contextlib.contextmanager
def _windows_run_change(previous, target):
    """Roll back a failed save only while our value still owns the slot."""
    import winreg
    changed = tr('Автозапуск изменился.', 'The login item changed.')
    if target == previous:
        # A change of gateway choice alone requires no registry write.
        if _windows_run_value() != previous:
            raise DesktopError(changed)
        yield
        return

    open_key = winreg.CreateKeyEx if previous is None else winreg.OpenKey
    with open_key(winreg.HKEY_CURRENT_USER, WINDOWS_RUN_KEY, 0,
                  winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
        if _windows_run_value(key) != previous:
            raise DesktopError(changed)
        try:
            _write_windows_run(key, target)
            if _windows_run_value(key) != target:
                raise DesktopError(changed)
            yield
        except BaseException:
            try:
                if _windows_run_value(key) == target:
                    _write_windows_run(key, previous)
                    if _windows_run_value(key) != previous:
                        raise OSError
            except OSError as exc:
                raise DesktopError(tr('Не удалось восстановить автозапуск. Проверьте настройки.',
                                      'Could not restore the login item. Check settings.')) from exc
            raise


def _set_windows_login(layout, enabled, executable, now, tray_enabled, gateway=False):
    """Commit the Run entry and the choices made in one Apply together."""
    from .host import autostart_status, journal, read_preferences, save_preferences

    if layout.portable:
        raise DesktopError(tr('Для переносимой копии автозапуск отключён.',
                              'Start at login is disabled for portable copies.'))
    try:
        import winreg
    except ImportError as exc:
        raise DesktopError(tr('На этой платформе нельзя записать автозапуск.',
                              'This platform cannot write a start-at-login entry.')) from exc
    command = autostart_command(platform='win32', executable=executable, layout=layout)
    line = subprocess.list2cmdline(command)
    if enabled and len(line.encode('utf-16-le')) > 260 * 2:
        raise DesktopError(tr('Слишком длинный путь для автозапуска.', 'Login item path is too long.'))
    target = (line, winreg.REG_SZ) if enabled else None
    stamp = time.time() if now is None else now
    with _preferences_lock:
        previous = _windows_run_value()
        current = _windows_login_status(command, executable, previous)
        if not current.supported:
            raise DesktopError(current.reason)
        prefs = read_preferences(layout, strict=True)
        prefs['autostart'] = dict(enabled=enabled, changed_at=stamp, platform='win32', version=PRODUCT_VERSION,
                                  gateway=enabled and gateway is True, command=list(command) if enabled else [])
        if tray_enabled is not None:
            from .platform_tray import PREFERENCE_KEY
            tray = prefs.get(PREFERENCE_KEY)
            prefs[PREFERENCE_KEY] = dict(tray if isinstance(tray, dict) else {},
                                         enabled=tray_enabled is True, changed_at=stamp)

        with _windows_run_change(previous, target):
            with (_windows_approved_allow() if enabled else contextlib.nullcontext()):
                save_preferences(layout, prefs)
        if not enabled and previous is not None:
            with contextlib.suppress(OSError), winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER, WINDOWS_APPROVED_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, AUTOSTART_VALUE)
    if tray_enabled is not None:
        journal(layout, 'platform_tray.preference', enabled=tray_enabled is True)
    if enabled:
        journal(layout, 'autostart.enabled', platform='win32', command=list(command))
    else:
        journal(layout, 'autostart.disabled', platform='win32')
    return autostart_status(layout, platform='win32', executable=executable)


def enable_autostart(layout, *, platform=None, environ=None, executable=None, now=None,
                     gateway=False, tray_enabled=None):
    """Write the login item.  Only ever called from an explicit user action."""
    from .host import autostart_status, journal, sys, update_preferences

    platform = sys.platform if platform is None else platform
    if platform == 'win32':
        return _set_windows_login(layout, True, executable, now, tray_enabled, gateway)
    command = autostart_command(platform=platform, executable=executable, layout=layout)
    if platform == 'linux':
        current = autostart_status(layout, platform=platform, environ=environ, executable=executable)
        if not current.supported:
            raise DesktopError(current.reason)
    if platform.startswith('linux'):
        path = autostart_path(platform=platform, environ=environ)
        path.parent.mkdir(parents=True, exist_ok=True)
        line = _linux_exec(command)
        _write_text(path, '\n'.join([
            '[Desktop Entry]', 'Type=Application', 'Name=Proxy Workbench',
            f'Exec={line}', 'Terminal=false', 'NoDisplay=true',
            'X-GNOME-Autostart-enabled=true', '',
        ]))
    elif platform == 'darwin':
        from .macos_login import change
        return change(layout, True, environ, executable, now)
    else:
        raise DesktopError(tr('Запуск при входе на этой платформе не поддерживается.',
                              'Start at login is not supported on this platform.'))
    stamp = time.time() if now is None else now
    update_preferences(layout, autostart=dict(enabled=True, changed_at=stamp,
                                              gateway=gateway is True and platform == 'linux', version=PRODUCT_VERSION,
                                              platform=platform, command=list(command)))
    journal(layout, 'autostart.enabled', platform=platform, command=list(command))
    return autostart_status(layout, platform=platform, environ=environ, executable=executable)


def disable_autostart(layout, *, platform=None, environ=None, now=None, executable=None,
                      tray_enabled=None):
    """Remove the login item.  The user may always take this back."""
    from .host import autostart_status, journal, sys, update_preferences

    platform = sys.platform if platform is None else platform
    if platform == 'win32':
        return _set_windows_login(layout, False, executable, now, tray_enabled)
    if platform == 'darwin':
        from .macos_login import change
        return change(layout, False, environ, executable, now)
    if platform == 'linux':
        current = autostart_status(layout, platform=platform, environ=environ)
        if not current.supported:
            raise DesktopError(current.reason)
    path = autostart_path(platform=platform, environ=environ)
    if path is not None:
        with contextlib.suppress(FileNotFoundError):
            path.unlink()
    stamp = time.time() if now is None else now
    update_preferences(layout, autostart=dict(enabled=False, changed_at=stamp,
                                              platform=platform, command=[]))
    journal(layout, 'autostart.disabled', platform=platform)
    return autostart_status(layout, platform=platform, environ=environ)


def _write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name + '.', suffix='.tmp', delete=False)
    try:
        with handle:
            handle.write(text)
        os.replace(handle.name, path)
    except BaseException:
        _unlink(handle.name)
        raise
