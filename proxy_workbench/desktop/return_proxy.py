"""Give the proxy settings of Windows back at the next sign-in, when the computer has lost its power while connected.

Whoever sees the end of a session gives the settings back at once: the application itself, its watching process, and the
window that hears of the sign-out. A power cut ends all of them together. The settings then go on pointing at a port of
this computer where nobody listens, and no site opens until the application does.

So as long as such a session is in the settings, the key RunOnce of this account holds one line. Windows runs it at the
next sign-in and takes it out before that, so it never runs twice. The line only gives back what the record of the session
says. It starts nothing, changes nothing when another program has taken the settings over, and leaves them closed for a
person who wants no way past a server. Every end of the session takes the line out together with the record.
"""
from __future__ import annotations

import sys

if __name__ == '__main__':      # From the sources Windows starts this file itself. No module beside it may stand in for one of Python.
    sys.path[0] = __file__.replace('/', '\\').rsplit('\\', 3)[0]

from contextlib import suppress
from pathlib import Path
import subprocess

KEY = r'Software\Microsoft\Windows\CurrentVersion\RunOnce'
NAME = 'ProxyWorkbenchReturnProxy'
ARGUMENT = '--return-proxy'
#: Windows does not run a longer line.
LONGEST = 260


def command(data=None):
    """The line for the running copy and its data folder."""
    from . import host as desktop
    from .autostart import _windows_programs
    data = str(Path(data or desktop.resolve_layout().data).resolve())
    own = (ARGUMENT,) if desktop.frozen() else (str(Path(__file__).resolve()), ARGUMENT)
    return subprocess.list2cmdline((str(_windows_programs(None)[0]), *own, '--data', data))


def keep(registry, data=None):
    """Write the line. `registry` is the module `winreg`. Without the line everything else works as before."""
    line = command(data)
    if len(line) > LONGEST:
        return False
    with registry.CreateKeyEx(registry.HKEY_CURRENT_USER, KEY, 0, registry.KEY_SET_VALUE | registry.KEY_QUERY_VALUE) as key:
        registry.SetValueEx(key, NAME, 0, registry.REG_SZ, line)
        with suppress(OSError):     # Windows writes its registry to the disk later. A power cut before that would take the line along.
            registry.FlushKey(key)
    return True


def forget(registry):
    """Take the line out. There is one record of a session for all copies on this account, and so one line."""
    with suppress(FileNotFoundError), registry.OpenKey(registry.HKEY_CURRENT_USER, KEY, 0,
                                                       registry.KEY_SET_VALUE) as key:
        registry.DeleteValue(key, NAME)


def left_over():
    """For "Remove everything": take the line out and say what is still there."""
    if sys.platform.startswith('linux'):        # A desktop keeps a file for the next sign-in instead of a line.
        with suppress(ImportError):
            from proxy_workbench.network import linux_next_login
            linux_next_login.forget()
    if sys.platform != 'win32':
        return []
    import winreg
    try:
        forget(winreg)
    except OSError:
        return [f'HKCU\\{KEY}\\{NAME}']
    return []


def closed(data):
    """Whether the person has asked that nothing goes past a server. The sites then wait for the application, as before.

    A power cut is no word of the person. Choices that cannot be read count as such a wish, also when they lie on a disk that
    is not there: a stick, or a drive that is still locked.
    """
    from proxy_workbench.unblock.nodes.model import UnblockError
    from proxy_workbench.unblock.servers.portmap import load_private
    from proxy_workbench.unblock.service.promise import DIRECT, WISHES, may_be_open
    path = Path(data) / 'unblock' / 'service.json'
    try:
        path.lstat()
    except FileNotFoundError:       # Only the page of the found proxies was used, which has no such choice, or the data was deleted.
        return not Path(data).parent.is_dir()
    except OSError:
        return True
    try:
        saved = load_private(path, {})
    except UnblockError:
        return True
    if type(saved) is not dict:
        return True
    options = saved.get('options')
    options = options if type(options) is dict else {}
    options = {name: options[name] if type(options.get(name)) is type(usual) else usual
               for name, usual in WISHES.items()}
    return not may_be_open(options, DIRECT, not saved.get('wanted'))


def give_back(data):
    """0 when there is nothing to do or the settings are back, 1 when they stay as they are. Never opens the application."""
    from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
    from proxy_workbench.network.system_proxy_watch import _recover
    directory = runtime.default_dir()
    runtime.check_storage(directory)
    switch = sp.Switch(directory, *runtime.native())
    if not switch.journal.exists():
        return 0
    if closed(data):
        return 1
    # An application that is open already holds the lock and finishes this by itself.
    return _recover(switch, switch._load())


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == [ARGUMENT]:
        argv = argv[1:]
    if sys.platform != 'win32' or len(argv) != 2 or argv[0] != '--data':
        return 2
    try:
        return give_back(argv[1])
    except Exception:               # Nobody sees a message here. The application asks about the record when it is opened.
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
