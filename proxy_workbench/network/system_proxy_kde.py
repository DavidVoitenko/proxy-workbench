"""One HTTP/HTTPS route in the signed-in Plasma user's kioslaverc, and the same one in the settings that Firefox reads.

Chrome, Chromium and the programs of KDE follow `kioslaverc`. Firefox does not: it asks the settings of GNOME on every
desktop. So both places get the route together, and one record gives both back. Without those settings there is one place.
"""
from __future__ import annotations

from contextlib import suppress
from dataclasses import replace
import os
from pathlib import Path
import re
import stat
import tempfile

from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from . import linux_next_login
from .system_proxy import ProxyError, Snapshot, _port
from .system_proxy_gnome import DesktopGNOME, desktop_operations


_GROUP = b'[Proxy Settings]\n'
_OFF = {'ProxyType': '0', 'httpProxy': '', 'httpsProxy': ''}
_LIMIT = 65536
#: Under this name the fields of Firefox lie in the record. Records of older versions do not have it.
FIREFOX = 'firefox'


class KDE:
    name = 'kde'

    @staticmethod
    def target(port):
        address = f'http://127.0.0.1:{_port(port)}'
        return {'mode': 'manual', 'ProxyType': '1', 'httpProxy': address, 'httpsProxy': address}

    @classmethod
    def validate(cls, fields):
        if type(fields) is not dict:
            raise ProxyError('unsupported_settings')
        if FIREFOX in fields:
            DesktopGNOME.validate(fields[FIREFOX])
            fields = _plasma(fields)
        if fields.get('ProxyType') == '1':
            address = fields.get('httpProxy')
            match = type(address) is str and re.fullmatch(r'http://127\.0\.0\.1:([1-9][0-9]{0,4})', address)
            if not match or fields != KDE.target(int(match[1])):
                raise ProxyError('unsupported_settings')
            return
        # The journal needs only the presence of the file, group and explicit defaults.
        if not fields or (len(fields) == 1 and fields.get('file') is True):
            return
        if (fields.get('file') is not True or fields.get('group') is not True
                or not fields.items() <= dict(_OFF, file=True, group=True).items()):
            raise ProxyError('unsupported_settings')

    @staticmethod
    def same(one, other):
        # Another app may now need the file or group we created. Only the proxy keys are ours.
        return all(one.get(k) == other.get(k) for k in _OFF) and _on(one) == _on(other)

    @staticmethod
    def remains(fields, before, port):
        return 'active' if _plasma(fields) == KDE.target(port) or fields.get(FIREFOX) == DesktopGNOME.target(port) else 'none'


class KDEAndFirefox(KDE):
    @staticmethod
    def target(port):
        return {**KDE.target(port), FIREFOX: DesktopGNOME.target(port)}


def _plasma(fields):
    return {key: value for key, value in fields.items() if key != FIREFOX}


def _on(fields):
    """Whether Firefox has a route. Its settings are only known to us as off or as one to this computer."""
    return fields.get(FIREFOX, {}).get('mode') == 'manual'


def _location():
    import pwd
    from proxy_workbench.desktop.updates import portable_profile

    uid = os.getuid()
    if not uid or uid != os.geteuid() or os.getgid() != os.getegid():
        raise ProxyError('unsupported_settings')
    user = pwd.getpwuid(uid)
    home = Path(user.pw_dir)
    directory = home / '.config'
    # AppImage redirects HOME. Its recovery child inherits the redirected paths.
    login = portable_profile.login or os.environ
    source = login.get('HOME')
    if not home.is_absolute() or source != str(home) and not (
            portable_profile.login and source == str(Path.home())):
        raise ProxyError('unsupported_settings')
    if login.get('XDG_CONFIG_HOME') not in (None, '', str(Path(source) / '.config')):
        raise ProxyError('unsupported_settings')
    info = directory.lstat()
    if not linux_next_login.own_folder(info, user):
        raise ProxyError('unsafe_storage')
    # KConfig merges administrator files. Do not mask an inherited route or a policy.
    dirs = (os.environ.get('XDG_CONFIG_DIRS') or '/etc/xdg').split(':')
    if len(dirs) > 32:
        raise ProxyError('unsupported_settings')
    for folder in dirs:
        if not os.path.isabs(folder):
            raise ProxyError('unsupported_settings')
        try:
            (Path(folder) / 'kioslaverc').lstat()
        except FileNotFoundError:
            continue
        raise ProxyError('unsupported_settings')
    return directory / 'kioslaverc', f'kde:{uid}:{directory}:{info.st_dev}:{info.st_ino}'


def _contents(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None, None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
            or info.st_mode & 0o7022 or not info.st_mode & stat.S_IWUSR or info.st_size > _LIMIT):
        raise ProxyError('unsafe_storage')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ProxyError('unsafe_storage')
        data = stream.read(_LIMIT + 1)
    if len(data) != info.st_size:
        raise ProxyError('unsafe_storage')
    return data, stat.S_IMODE(info.st_mode)


def _edit(data, replacement=None):
    """Keep unknown groups and exclusions byte for byte. Never journal their contents."""
    fields = {} if data is None else {'file': True}
    raw = data or b''
    if b'\0' in raw or b'\r' in raw or raw and not raw.endswith(b'\n'):
        raise ProxyError('unsupported_settings')
    lines = raw.splitlines(keepends=True)
    start = group = None
    seen = set()
    for i, line in enumerate(lines):
        if not line.strip() or line.startswith(b'#'):
            continue
        if line.startswith(b'['):
            if not re.fullmatch(rb'\[[^\[\]\\\r\n]+\]\n', line):
                raise ProxyError('unsupported_settings')
            group = line
            if group == _GROUP:
                if 'group' in fields:
                    raise ProxyError('unsupported_settings')
                fields['group'] = True
                start = i
            continue
        key, sep, value = line[:-1].partition(b'=')
        if not sep or key != key.strip() or not key or b'[' in key or b'\\' in key:
            raise ProxyError('unsupported_settings')
        if group != _GROUP:
            if key in (b'ProxyType', b'httpProxy', b'httpsProxy', b'socksProxy', b'ftpProxy', b'NoProxyFor'):
                raise ProxyError('unsupported_settings')
            continue
        if key in seen:
            raise ProxyError('unsupported_settings')
        seen.add(key)
        name = key.decode('ascii')
        if name in _OFF:
            fields[name] = value.decode('ascii')
            if replacement is not None:
                lines[i] = key + b'=' + replacement[name].encode() + b'\n' if name in replacement else b''
        elif not (name == 'NoProxyFor' or name in ('ftpProxy', 'socksProxy', 'Proxy Config Script') and not value
                  or name in ('AuthMode', 'ReversedException') and value in (b'0', b'false')):
            raise ProxyError('unsupported_settings')
    if fields.get('ProxyType') == '1':
        fields.pop('group')
        fields.pop('file')
        fields['mode'] = 'manual'
    KDE.validate(fields)
    if replacement is None:
        return fields
    if replacement.get('ProxyType') == '1':
        if 'group' not in fields:
            start = len(lines)
            lines.append(_GROUP)
        lines[start + 1:start + 1] = [f'{k}={replacement[k]}\n'.encode() for k in _OFF if k not in fields]
    elif 'group' not in replacement:
        following = next((line for line in lines[start + 1:] if line), b'')
        if not following or following.startswith(b'['):
            lines[start] = b''
    result = b''.join(lines)
    if len(result) > _LIMIT:
        raise ProxyError('unsupported_settings')
    return result if result or 'file' in replacement else None


class Operations(linux_next_login.Told):
    watch_required = True
    review_recovery = True

    def __init__(self, firefox=None):
        self._firefox = firefox                 # The settings of GNOME, None where there are none.

    @property
    def write_supported(self):
        try:
            _location()
            return True
        except (ProxyError, OSError, KeyError, ValueError):
            return False

    def read(self):
        path, scope = _location()
        return Snapshot(scope, _edit(_contents(path)[0]) | self._read_firefox(), False, False, False, False)

    def _read_firefox(self):
        # Somebody may give them a proxy of his own during a session. That is none of ours, like one that is off.
        with suppress(ProxyError):
            if self._firefox is not None:
                return {FIREFOX: self._firefox.read().fields}
        return {}

    def read_for_restore(self, before, port):
        """The session as a whole as soon as one of the two places has its route: a power cut can come between them."""
        found = self._read_firefox()
        ours = found.get(FIREFOX) == DesktopGNOME.target(port)
        try:
            state = self.read()
        except ProxyError:
            if not ours:
                raise
            state = Snapshot(_location()[1], {}, False, False, False, False)
        if ours or _plasma(state.fields) == KDE.target(port):
            adapter = KDE if self._firefox is None else KDEAndFirefox
            state = replace(state, fields=adapter.target(port))
        return state, False

    def compare_exchange(self, expected, replacement):
        """Firefox comes second: until then the rest of the desktop is as it was, or has its route."""
        if not self._exchange(replace(expected, fields=_plasma(expected.fields)), _plasma(replacement)):
            return False
        if FIREFOX in replacement and not self._firefox.compare_exchange(self._firefox.read(), replacement[FIREFOX]):
            raise ProxyError('write_failed')
        return True

    def restore_exchange(self, expected, replacement):
        """Each place on its own, whatever has happened to the other one. `KDE.same` looks at both afterwards."""
        with suppress(ProxyError):
            found = self._read_firefox().get(FIREFOX)
            if found and FIREFOX in replacement and found == expected.fields.get(FIREFOX):
                self._firefox.compare_exchange(self._firefox.read(), replacement[FIREFOX])
        path, scope = _location()
        fields = _edit(_contents(path)[0])
        if KDE.same(fields, _plasma(replacement)):
            return True
        return fields == _plasma(expected.fields) and self._exchange(
            Snapshot(scope, fields, False, False, False, False), _plasma(replacement))

    def _exchange(self, expected, replacement):
        KDE.validate(replacement)
        starting = replacement.get('ProxyType') == '1'
        if starting and os.environ.get('PROXY_WORKBENCH_SYSTEM_PROXY') == '0':
            return False
        path, scope = _location()
        data, mode = _contents(path)
        fields = _edit(data)
        if (expected != Snapshot(scope, fields, False, False, False, False)
                or starting == (fields.get('ProxyType') == '1')):
            return False
        changed = _edit(data, replacement)
        if not KDE.same(_edit(changed), replacement):
            raise ProxyError('settings_changed')

        def unchanged():
            return (_location() == (path, scope) and not os.path.lexists(str(path) + '.lock')
                    and _contents(path) == (data, mode))

        if changed is None:
            if not unchanged():
                return False
            path.unlink()
        else:
            # KConfig has no conditional update. Stage the complete group before the last comparison.
            with tempfile.TemporaryDirectory(dir=path.parent, prefix='.pwb-kde-') as stage:
                saved = Path(stage) / path.name
                with saved.open('xb') as stream:
                    os.fchmod(stream.fileno(), mode or 0o600)
                    stream.write(changed)
                    stream.flush()
                    _durable_file(stream.fileno())
                if not unchanged():
                    return False
                os.replace(saved, path)
        _sync_directory(path.parent)
        if _location()[1] != scope or not KDE.same(_edit(_contents(path)[0]), replacement):
            raise ProxyError('write_failed')
        return True


def operations():
    """The two places of this session, or the one of Plasma alone."""
    firefox = desktop_operations()
    try:
        firefox = firefox if firefox.write_supported and firefox.read() else None
    except ProxyError:                          # Somebody has given Firefox a proxy of his own.
        firefox = None
    return (KDE if firefox is None else KDEAndFirefox), Operations(firefox)
