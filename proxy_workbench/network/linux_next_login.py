"""Give the proxy settings of a Linux desktop back at the next login, when the computer has lost its power while connected.

Whoever sees the end of a session gives the settings back at once: the application itself and its watching process. A power
cut ends both together. The settings then go on pointing at a port of this computer where nobody listens, and no site opens
until the application does.

So as long as the record of such a session exists, this account has one more entry in `~/.config/autostart`. It starts no
window and no connection. It only gives back what the record says, changes nothing when another program has taken the
settings over, and leaves them closed for a person who wants no way past a server. The record and the entry go together.
"""
from __future__ import annotations

import sys

if __name__ == '__main__':      # The entry starts this file itself, so it imports by full names. No module beside it may stand in for one of Python.
    sys.path.insert(0, __file__.rsplit('/', 3)[0])

import os
from pathlib import Path
import stat
import tempfile

from proxy_workbench.base.file_vault import _durable_file, _sync_directory


NAME = 'proxy-workbench-restore-proxy.desktop'
#: By this line we know our own entry. One of somebody else with the same name stays as it is.
MARK = 'X-Proxy-Workbench-Recovery=true'
ARGUMENT = '--restore-system-proxy'


class Told:
    """For the settings of a desktop: what the switch tells them about the record of a session."""

    data = None                     # the folder of the application whose session this is, None for the usual one
    closes = False                  # whether this session was asked to let nothing past a server

    def record_kept(self):
        if not self.closes:
            keep(self.data)

    def record_gone(self):
        forget()


def own_folder(info, user):
    """Whether nobody else can write there. Many systems give each person a group of one, and folders are open to it."""
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o002:
        return False
    if not info.st_mode & 0o020:
        return True
    import grp
    try:
        group = grp.getgrgid(info.st_gid)
    except KeyError:
        return False
    return group.gr_name == user.pw_name and set(group.gr_mem) <= {user.pw_name}


def _entry(*, create=False):
    """The file of this account. None where it does not belong to this account alone."""
    import pwd
    from proxy_workbench.desktop.updates import portable_profile
    user = pwd.getpwuid(os.getuid())
    home = Path(user.pw_dir)
    # An AppImage has a home of its own. The entry belongs into the one of the login.
    given = portable_profile.login.get('XDG_CONFIG_HOME', os.environ.get('XDG_CONFIG_HOME'))
    if not os.getuid() or given not in (None, '', str(home / '.config'), str(Path.home() / '.config')):
        return None
    folder = home / '.config' / 'autostart'
    for part in (folder.parent, folder):
        if create:
            part.mkdir(mode=0o700, exist_ok=True)
        if not own_folder(part.lstat(), user):
            return None
    return folder / NAME


def _ours(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        return stat.S_ISREG(os.fstat(stream.fileno()).st_mode) and MARK.encode() in stream.read(8192).splitlines()


def command(data=None):
    """This very copy once more, in the part that only gives the settings back."""
    import pwd
    from proxy_workbench.desktop import host as desktop
    rest = ARGUMENT, '--data', str(Path(data or desktop.resolve_layout().data).resolve())
    if desktop.frozen():
        if image := os.environ.get('APPIMAGE'):
            return 'env', 'APPIMAGE_EXTRACT_AND_RUN=1', image, *rest        # It opens without FUSE too.
        run = Path(os.environ.get('APPDIR') or '/') / 'AppRun'
        return (str(run) if run.is_file() else sys.executable), *rest
    # A portable copy from the sources has moved its home, and the record lies there.
    moved = Path.home() != Path(pwd.getpwuid(os.getuid()).pw_dir)
    own = [f'{name}={os.environ[name]}' for name in ('HOME', 'XDG_CONFIG_HOME') if moved and os.environ.get(name)]
    return 'env', *own, sys.executable, '-P', str(Path(__file__).resolve()), *rest


def keep(data=None):
    """Write the entry. Without it everything else works as before."""
    from proxy_workbench.desktop.autostart import _linux_exec
    path = _entry(create=True)
    if path is None or os.path.lexists(path) and not _ours(path):
        return False
    lines = ['[Desktop Entry]', 'Type=Application', 'Name=Proxy Workbench', f'Exec={_linux_exec(command(data))}',
             'Terminal=false', 'NoDisplay=true', 'X-GNOME-Autostart-enabled=true', MARK, '']
    handle, name = tempfile.mkstemp(dir=path.parent, prefix='.pwb-')
    try:
        with os.fdopen(handle, 'wb') as stream:
            stream.write('\n'.join(lines).encode())
            stream.flush()
            _durable_file(stream.fileno())
        os.replace(name, path)
    except BaseException:
        os.unlink(name)
        raise
    _sync_directory(path.parent)
    return True


def forget():
    """Delete the entry, if it is there and ours."""
    try:
        path = _entry()
        if path is not None and _ours(path):
            path.unlink()
            _sync_directory(path.parent)
    except OSError:
        pass


def _closed(data):
    """Whether the person has asked that nothing goes past a server. The sites then wait for the application, as before.

    A power cut is no word of the person. Choices that cannot be read count as such a wish.
    """
    from proxy_workbench.unblock.nodes.model import UnblockError
    from proxy_workbench.unblock.servers.portmap import load_private
    from proxy_workbench.unblock.service.promise import DIRECT, WISHES, may_be_open
    path = Path(data) / 'unblock' / 'service.json'
    if not path.exists():
        return False                # Only the page of the found proxies was used. It has no such choice.
    try:
        saved = load_private(path, {})
    except UnblockError:
        return True
    saved = saved if type(saved) is dict else {}
    options = saved.get('options') if type(saved.get('options')) is dict else {}
    options = {name: options[name] if type(options.get(name)) is type(usual) else usual for name, usual in WISHES.items()}
    return not may_be_open(options, DIRECT, not saved.get('wanted'))


def _switch(directory):
    """The switch whose record this is. The person may have begun another desktop than before."""
    from proxy_workbench.network import system_proxy as sp
    from proxy_workbench.network.system_proxy_gnome import DesktopGNOME, desktop_operations
    from proxy_workbench.network.system_proxy_kde import KDE, operations
    for desktop, adapter in (('KDE', KDE), ('GNOME', DesktopGNOME)):
        switch = sp.Switch(directory, adapter, None)
        try:
            switch._load()
        except sp.ProxyError:
            continue
        os.environ['XDG_CURRENT_DESKTOP'] = desktop         # This process does nothing else.
        return sp.Switch(directory, *(operations() if adapter is KDE else (DesktopGNOME, desktop_operations())))
    raise sp.ProxyError('invalid_recovery_journal')


def give_back(data=None):
    """0 when there is nothing to do or the settings are back, 1 when they stay as they are. Never opens the application."""
    from proxy_workbench.network import system_proxy as sp
    from proxy_workbench.network.system_proxy_runtime import check_storage, default_dir
    from proxy_workbench.network.system_proxy_watch import _recover
    directory = default_dir()
    check_storage(directory)
    if not (directory / 'system-proxy-recovery.json').exists():
        forget()
        return 0
    if data is not None and _closed(data):
        forget()
        return 1
    try:
        bus = Path(f'/run/user/{os.getuid()}/bus')
        if bus.is_socket():
            os.environ.setdefault('DBUS_SESSION_BUS_ADDRESS', f'unix:path={bus}')
        switch = _switch(directory)
        # An application that is open already holds the lock and finishes this by itself.
        return _recover(switch, switch._load())
    except sp.ProxyError as exc:
        # The answer would be the same at every later login, and the application asks about the record when it is opened.
        if str(exc) in ('settings_changed', 'scope_changed', 'unsupported_settings', 'pac_in_use', 'invalid_recovery_journal'):
            forget()
        return 1


def main(argv=None):
    """`--data` names the folder with the wishes of the person. The removal of a package gives the settings back without it."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == [ARGUMENT]:
        argv = argv[1:]
    if not sys.platform.startswith('linux') or not os.geteuid() or argv and (len(argv) != 2 or argv[0] != '--data'):
        return 2
    try:
        return give_back(*argv[1:])
    except Exception:               # Nobody sees a message here.
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
