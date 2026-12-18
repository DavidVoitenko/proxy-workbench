"""GNOME desktop switching, read-only diagnostics and a private keyfile profile."""
from __future__ import annotations

import configparser
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

from .file_vault import _durable_file, _sync_directory
from .maintenance import exclusive_lock
from .system_proxy import ProxyError, Snapshot, _HOST, _port


_KEYS = ('mode', 'http.host', 'http.port', 'https.host', 'https.port')
_SCHEMA = 'org.gnome.system.proxy'
_KEYFILE = Path('glib-2.0/settings/keyfile')


class GNOME:
    name = 'gnome'

    @staticmethod
    def target(port):
        return {'mode': 'manual', 'http.host': '127.0.0.1', 'http.port': _port(port),
                'https.host': '127.0.0.1', 'https.port': port}

    @staticmethod
    def validate(fields):
        if type(fields) is not dict or fields.keys() - set(_KEYS) or fields.get('mode', 'none') not in ('none', 'manual'):
            raise ProxyError('unsupported_settings')
        for scheme in ('http', 'https'):
            host, port = fields.get(scheme + '.host', ''), fields.get(scheme + '.port', 0)
            if (type(host) is not str or (host and not _HOST.fullmatch(host))
                    or type(port) is not int or not 0 <= port <= 65535
                    or (fields.get('mode') == 'manual' and (not host or not port))):
                raise ProxyError('unsupported_settings')


def _command(action, key, *args, env=None):
    child, _, name = key.rpartition('.')
    schema = _SCHEMA + ('.' + child if child else '')
    executable = shutil.which('gsettings')
    if not executable:
        raise ProxyError('gsettings_unavailable')
    try:
        proc = subprocess.run([executable, action, schema, name, *args], env=env, stdin=subprocess.DEVNULL,
                              capture_output=True, timeout=3)
        if proc.returncode or proc.stderr or len(proc.stdout) > 4096:
            raise ProxyError('gsettings_failed')
        return proc.stdout.decode('utf-8').strip()
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        raise ProxyError('gsettings_failed') from None


def _snapshot(scope, get, managed=False):
    mode = get('mode')
    if mode not in (None, "'none'", "'manual'", "'auto'"):
        raise ProxyError('unsupported_settings')
    fields = {}
    for key in _KEYS:
        value = mode if key == 'mode' else get(key)
        if value is None:
            continue
        if key.endswith('.port') and re.fullmatch('[0-9]{1,5}', value):
            fields[key] = int(value)
        elif not key.endswith('.port') and re.fullmatch("'[a-zA-Z0-9.-]*'", value):
            fields[key] = value[1:-1]
        else:
            raise ProxyError('unsupported_settings')
    # Enabling manual mode must not also activate other protocols or reuse
    # credentials. Never fetch the user's authentication name or password.
    if get('use-same-proxy') not in (None, 'false') or any(
            get(k) not in (None, "''") for k in ('socks.host', 'ftp.host')):
        raise ProxyError('unsupported_settings')
    return Snapshot(scope, fields, managed, get('autoconfig-url') not in (None, "''"),
                    mode == "'auto'", get('http.use-authentication') not in (None, 'false'))


def _profile_snapshot(scope, data):
    # GSettings get returns effective defaults. Read explicit keys instead to
    # distinguish a missing key from a user value equal to its default.
    parser = configparser.RawConfigParser(delimiters=('=',), comment_prefixes=('#',))
    parser.optionxform = str
    try:
        parser.read_string(data.decode('utf-8'))
    except (configparser.Error, UnicodeError):
        raise ProxyError('unsupported_settings') from None
    if parser.defaults():
        raise ProxyError('unsupported_settings')

    def get(key):
        child, _, name = key.rpartition('.')
        section = 'system/proxy' + ('/' + child if child else '')
        return parser.get(section, name, fallback=None)

    if any(get(key) not in (None, "''") for key in ('http.authentication-user', 'http.authentication-password')):
        raise ProxyError('unsupported_settings')
    return _snapshot(scope, get)


def _bytes(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return b''
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536
            or info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise ProxyError('unsafe_storage')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ProxyError('unsafe_storage')
        data = stream.read(65537)
        if len(data) != info.st_size:
            raise ProxyError('unsafe_storage')
        return data


class Operations:
    """The desktop backend cannot conditionally commit. Only isolated profiles can switch."""

    def __init__(self):
        self._profile = None
        self._schema_dir = None

    @property
    def write_supported(self):
        return self._profile is not None

    @classmethod
    def isolated(cls, directory, *, schema_dir=None):
        """Own a dedicated child profile. All writers must use this adapter's lock."""
        if os.name != 'posix':
            raise ProxyError('unsupported_platform')
        obj = cls()
        parent = Path(directory).absolute()
        if parent.is_symlink() or '..' in parent.parts:
            raise ProxyError('unsafe_storage')
        obj._profile = parent / 'pwb-gnome-profile'
        obj._schema_dir = schema_dir
        for path in (obj._profile, obj._profile / 'glib-2.0', (obj._profile / _KEYFILE).parent):
            path.mkdir(mode=0o700, exist_ok=True)
            obj._guard(path)
        obj._scope = obj._identity()
        return obj

    @staticmethod
    def _guard(path):
        info = path.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077):
            raise ProxyError('unsafe_storage')
        return info

    def _identity(self):
        parts = [str(os.getuid())]
        for directory in (self._profile, self._profile / 'glib-2.0', (self._profile / _KEYFILE).parent):
            info = self._guard(directory)
            parts.extend((str(info.st_dev), str(info.st_ino)))
        return 'gnome-keyfile:' + ':'.join(parts)

    def _lock(self):
        if self._identity() != self._scope:
            raise ProxyError('scope_changed')
        path = self._profile / 'writer.lock'
        if path.is_symlink():
            raise ProxyError('unsafe_storage')
        return exclusive_lock(path, blocking=True)

    def environment(self):
        """Return overrides for a child reader. Never change this process's environment."""
        if not self.write_supported:
            raise ProxyError('atomic_update_unavailable')
        env = dict(XDG_CONFIG_HOME=str(self._profile), GSETTINGS_BACKEND='keyfile')
        if self._schema_dir is not None:
            env.update(GSETTINGS_SCHEMA_DIR=str(self._schema_dir), XDG_DATA_DIRS=str(self._schema_dir))
        return env

    def read(self):
        if self.write_supported:
            with self._lock():
                return _profile_snapshot(self._scope, _bytes(self._profile / _KEYFILE))
        if sys.platform != 'linux' or 'GNOME' not in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':'):
            raise ProxyError('gnome_unavailable')
        managed = any(_command('writable', key) != 'true' for key in _KEYS)
        return _snapshot(f'gnome-desktop:{os.getuid()}', lambda k: _command('get', k), managed)

    def compare_exchange(self, expected, replacement):
        if not self.write_supported:
            return False
        GNOME.validate(replacement)
        if not isinstance(expected, Snapshot) or any(flag is not False for flag in (
                expected.managed, expected.pac, expected.auto_detect, expected.authenticated)):
            return False
        GNOME.validate(expected.fields)
        with self._lock():
            path = self._profile / _KEYFILE
            before = _bytes(path)
            if _profile_snapshot(self._scope, before) != expected:
                return False
            # Native GSettings edits only the unpublished copy. Readers see a
            # single atomic rename covering the parent and both child schemas.
            with tempfile.TemporaryDirectory(dir=self._profile) as stage:
                staged = Path(stage) / _KEYFILE
                staged.parent.mkdir(parents=True, mode=0o700)
                with os.fdopen(os.open(staged, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'wb') as stream:
                    stream.write(before)
                env = dict(self.environment(), XDG_CONFIG_HOME=stage, HOME=stage, XDG_DATA_HOME=stage,
                           DBUS_SESSION_BUS_ADDRESS='disabled:')
                for key in _KEYS:
                    if key in replacement:
                        _command('set', key, repr(replacement[key]), env=env)
                    else:
                        _command('reset', key, env=env)
                snapshot = _profile_snapshot(self._scope, _bytes(staged))
                if snapshot != Snapshot(self._scope, replacement, False, False, False, False):
                    raise ProxyError('write_failed')
                with staged.open('rb') as stream:
                    _durable_file(stream.fileno())
                if self._identity() != self._scope or _bytes(path) != before:
                    return False
                os.replace(staged, path)
                _sync_directory(path.parent)
                return True


def _bindings():
    from gi.repository import Gio
    return Gio


def _desktop_scope():
    # The normal per-user dconf database. Do not follow a custom bus,
    # redirected settings store or a privileged login into another profile.
    if sys.platform != 'linux' or 'GNOME' not in os.environ.get('XDG_CURRENT_DESKTOP', '').split(':'):
        raise ProxyError('gnome_unavailable')
    uid = os.getuid()
    if (not uid or uid != os.geteuid() or os.getgid() != os.getegid()
            or os.environ.get('GSETTINGS_BACKEND', 'dconf') != 'dconf'
            or os.environ.get('DCONF_PROFILE') or os.environ.get('GSETTINGS_SCHEMA_DIR')
            or not re.fullmatch(rf'unix:path=/run/user/{uid}/bus(?:,guid=[0-9a-f]{{32}})?',
                                os.environ.get('DBUS_SESSION_BUS_ADDRESS', ''))):
        raise ProxyError('gnome_unavailable')
    home = Path.home()
    if os.environ.get('XDG_CONFIG_HOME') not in (None, '', str(home / '.config')):
        raise ProxyError('gnome_unavailable')
    return f'gnome-dconf:{uid}:{home}'


def _settings(gio, *, delay=False):
    # Check before constructing Settings. GLib can abort the process on a
    # missing schema, child or key. Use only the system proxy hierarchy.
    source = gio.SettingsSchemaSource.get_default()
    schema = source.lookup(_SCHEMA, True) if source else None
    children = ('http', 'https', 'ftp', 'socks')
    if (schema is None or schema.get_path() != '/system/proxy/'
            or not set(children).issubset(schema.list_children())
            or any(source.lookup(_SCHEMA + '.' + name, True) is None for name in children)):
        raise ProxyError('unsupported_settings')
    root = gio.Settings.new_full(schema, None, None)
    if root.props.backend.__gtype__.name != 'DConfSettingsBackend':
        raise ProxyError('unsupported_settings')
    if delay:
        # GSettings.get_child inherits delay-apply only when called AFTER
        # delay(). One apply on the parent publishes the entire group.
        root.delay()
    tree = {'': root, **{name: root.get_child(name) for name in children}}
    for name, node in tree.items():
        if (node.props.settings_schema.get_id() != (_SCHEMA + '.' + name if name else _SCHEMA)
                or node.props.path != '/system/proxy/' + (name + '/' if name else '')
                or node.props.delay_apply != delay):
            raise ProxyError('unsupported_settings')
        # A policy lock anywhere in the proxy hierarchy blocks the whole
        # operation. Query permissions only, never credential values.
        if not all(node.is_writable(key) for key in node.props.settings_schema.list_keys()):
            raise ProxyError('unsupported_settings')
    return tree


def _entry(tree, key):
    child, _, name = key.rpartition('.')
    node = tree[child]
    if not node.props.settings_schema.has_key(name) or not node.is_writable(name):
        raise ProxyError('unsupported_settings')
    return node, name


class DesktopGNOME(GNOME):
    # The keyfile-only diagnostic adapter does not manage this dconf key.
    @staticmethod
    def target(port):
        return {**GNOME.target(port), 'use-same-proxy': False}

    @staticmethod
    def validate(fields):
        if type(fields) is not dict or type(fields.get('use-same-proxy', False)) is not bool:
            raise ProxyError('unsupported_settings')
        GNOME.validate({k:v for k,v in fields.items() if k != 'use-same-proxy'})


def _desktop_snapshot(tree):
    scope = _desktop_scope()
    for key, safe in (('autoconfig-url', ''), ('http.use-authentication', False),
                      ('ftp.host', ''), ('socks.host', '')):
        node, name = _entry(tree, key)
        value = node.get_value(name).unpack()
        if type(value) is not type(safe) or value != safe:
            raise ProxyError('unsupported_settings')
    # Preserve user overrides (including explicit defaults) separately from
    # effective values. An inherited route must never be treated as ours.
    fields, effective = {}, {}
    for key in (*_KEYS, 'use-same-proxy'):
        node, name = _entry(tree, key)
        effective[key] = node.get_value(name).unpack()
        user = node.get_user_value(name)
        if user is not None:
            fields[key] = user.unpack()
            if fields[key] != effective[key]:
                raise ProxyError('unsupported_settings')
    # Stock GNOME can default to sharing the HTTP route with unrelated
    # protocols even with mode=none. Switch that inherited value off only
    # for the session. A deliberate shared-proxy override is not ours.
    if fields.get('use-same-proxy') is True:
        raise ProxyError('unsupported_settings')
    DesktopGNOME.validate(effective)
    DesktopGNOME.validate(fields)
    if effective['mode'] != 'none' and (fields != effective or fields != DesktopGNOME.target(effective['http.port'])):
        raise ProxyError('unsupported_settings')
    return Snapshot(scope, fields, False, False, False, False)


class DesktopOperations:
    """A guarded, single-batch switch for an ordinary user's GNOME session."""

    watch_required = True
    personal_only = True

    @property
    def write_supported(self):
        try:
            _desktop_scope()
            _bindings()
            return True
        except (ProxyError, ImportError, ValueError, OSError, AttributeError):
            return False

    def read(self):
        _desktop_scope()
        return _desktop_snapshot(_settings(_bindings()))

    def compare_exchange(self, expected, replacement):
        if type(expected) is not Snapshot or any(flag is not False for flag in (
                expected.managed, expected.pac, expected.auto_detect, expected.authenticated)):
            return False
        DesktopGNOME.validate(expected.fields)
        DesktopGNOME.validate(replacement)
        before, after = expected.fields, replacement
        off, route = (before, after) if after.get('mode') == 'manual' else (after, before)
        if (off.get('mode', 'none') != 'none' or off.get('use-same-proxy') is True or route.get('mode') != 'manual'
                or route != DesktopGNOME.target(route['http.port']) or self.read() != expected):
            return False

        gio = _bindings()
        tree = _settings(gio, delay=True)
        root = tree['']
        try:
            for key in (*_KEYS, 'use-same-proxy'):
                if before.get(key) == after.get(key):
                    continue
                node, name = _entry(tree, key)
                if key not in after:
                    node.reset(name)
                elif key == 'use-same-proxy':
                    if not node.set_boolean(name, after[key]):
                        raise ProxyError('write_failed')
                elif key.endswith('.port'):
                    if not node.set_int(name, after[key]):
                        raise ProxyError('write_failed')
                elif not node.set_string(name, after[key]):
                    raise ProxyError('write_failed')
            # GSettings has no compare-and-swap against GNOME Settings.
            # Verify again via an independent view just before publication.
            if not root.get_has_unapplied() or self.read() != expected:
                return False
            root.apply()
            gio.Settings.sync()
        finally:
            root.revert()
        # apply() has no success result. Any partial/conflicting read-back
        # must retain the Switch journal, never trigger a blind second write.
        if self.read() != Snapshot(expected.scope, after, False, False, False, False):
            raise ProxyError('write_failed')
        return True
