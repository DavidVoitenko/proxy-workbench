"""A new version that lies beside the old one instead of in its place.

On Linux every AppImage has its version in the file name, and a ZIP for Windows opens in a folder of its own. Whoever
downloads the new one and opens it still has the old one near the clock and in the start at login. Without this the page
of the old version came back, and after the old file was deleted nothing started at login any more.

Nothing here is a new choice: the person has opened the newer copy and has asked for the start at login himself.
"""
from __future__ import annotations

from contextlib import suppress
import os
from pathlib import Path
import subprocess

from .. import autostart, control, host as desktop
from proxy_workbench.base.branding import PRODUCT_VERSION

REASON = 'newer'                # The old versions install a waiting update after their menu, but not after this word.


def take_over(host, *, version=PRODUCT_VERSION, patience=control.QUIT_WAIT_S):
    """An older copy is running and the person has opened this one: it ends as by its menu, and this one goes on.

    Returns whether this process is the application now. A connection that was on comes back by itself, as after an update.
    """
    running = None if host.background else host.running_instance()
    if running is None or not running.version or desktop.compare_versions(version, running.version) <= 0:
        return False
    answer = desktop.control_request(running.control, running.token, dict(action='quit', reason=REASON))
    if not control.will_quit(answer) or not control.wait_for_release(host.layout, timeout=patience, read=desktop.read_instance):
        return False
    if not host.claim():
        return False
    desktop.journal(host.layout, 'instance.older_copy_ended', pid=running.pid, version=running.version)
    return True


def _layout(data):
    """The layout of the start. `commands.main` has set the variables for its child processes since then."""
    own = (desktop.DATA_ENV, desktop.CACHE_ENV, desktop.LOGS_ENV)
    usual = desktop.resolve_layout(environ={key: value for key, value in os.environ.items() if key not in own})
    return usual if usual.data == Path(data) else desktop.resolve_layout()


def _entry(platform, command):
    """The present login item, when it is exactly what this folder has written, as a pair of functions: out and back."""
    if platform == 'win32':
        value = autostart._windows_run_value()
        if value is None or value[0] != subprocess.list2cmdline(command) or autostart._windows_refused():
            return None
        import winreg

        def write(new):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, autostart.WINDOWS_RUN_KEY, 0,
                                winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
                autostart._write_windows_run(key, new)
        return lambda: write(None), lambda: write(value)
    path = autostart.autostart_path(platform=platform)
    if platform == 'darwin':
        from .. import macos_login
        item = macos_login._read(path)
        if item is None or item[0].get('ProgramArguments') != command or item[1] or item[0].get('Disabled'):
            return None
    else:
        lines = path.read_text(encoding='utf-8').splitlines() if path.is_file() and not path.is_symlink() else []
        if (f'Exec={autostart._linux_exec(command)}' not in lines or 'Hidden=true' in lines
                or 'X-GNOME-Autostart-enabled=false' in lines):
            return None
    raw = path.read_bytes()

    def back():
        with suppress(FileNotFoundError):
            path.unlink()
        autostart._write_text(path, raw.decode('utf-8'))
    return path.unlink, back


def _gone(program):
    """A disk that is not connected now proves nothing."""
    path = Path(program)
    away = tuple(part.lower() for part in path.parts[1:2]) in (('volumes',), ('media',), ('mnt',), ('run',))
    return path.is_absolute() and not away and (not path.drive or os.path.isdir(path.drive + os.sep)) and not os.path.lexists(path)


def _installed(program):
    """A copy of the setup for Windows. A ZIP that somebody only tries beside it does not take its place."""
    return Path(program).with_name('unins000.exe').is_file()


def follow_login(data, *, platform=None, version=PRODUCT_VERSION):
    """Lead the start at login to this copy, when it still starts an older one or one that is gone. Returns whether it did."""
    platform = desktop.sys.platform if platform is None else platform
    layout = _layout(data)
    chosen = desktop.read_preferences(layout)['autostart']
    saved = chosen.get('command')
    if (not desktop.frozen() or layout.portable or platform not in ('linux', 'win32', 'darwin')
            or chosen.get('enabled') is not True or chosen.get('platform') != platform
            or type(saved) is not list or not saved or not all(type(part) is str for part in saved)):
        return False
    mine = autostart.autostart_command(platform=platform, layout=layout)
    if os.path.normcase(saved[0]) == os.path.normcase(mine[0]):
        return False
    gone = _gone(saved[0])
    if not gone and (desktop.compare_versions(version, str(chosen.get('version') or '0')) <= 0
                     or _installed(saved[0]) and not _installed(mine[0])):
        return False
    entry = _entry(platform, saved)
    if entry is None:
        return False                    # Somebody else's by now, or switched off in the system itself.
    take_out, put_back = entry
    take_out()
    try:
        done = desktop.enable_autostart(layout, platform=platform, gateway=chosen.get('gateway') is True).enabled
    except BaseException:
        put_back()
        raise
    if not done:
        put_back()
        desktop.update_preferences(layout, autostart=chosen)
        return False
    desktop.journal(layout, 'autostart.followed', platform=platform, gone=gone)
    return True
