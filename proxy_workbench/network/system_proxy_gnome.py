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

from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from proxy_workbench.base.maintenance import exclusive_lock
from .system_proxy import ProxyError, Snapshot, _HOST, _port


_KEYS = ('mode', 'http.host', 'http.port', 'https.host', 'https.port')
_SCHEMA = 'org.gnome.system.proxy'
_KEYFILE = Path('glib-2.0/settings/keyfile')
# Desktops whose browsers read org.gnome.system.proxy from the per-user dconf database.
GNOME_DESKTOPS = frozenset({'gnome', 'x-cinnamon', 'cinnamon', 'mate', 'pantheon', 'unity', 'budgie'})


def desktop_supported(environ=None):
    env = os.environ if environ is None else environ
    tokens = {part.strip().casefold() for part in env.get('XDG_CURRENT_DESKTOP', '').split(':') if part.strip()}
    return bool(tokens & GNOME_DESKTOPS)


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
        if sys.platform != 'linux' or not desktop_supported():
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


def _desktop_scope(*, allow_recovery=False):
    # The normal per-user dconf database. Do not follow a custom bus,
    # redirected settings store or a privileged login into another profile.
    if sys.platform != 'linux' or (not allow_recovery and not desktop_supported()):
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


def _desktop_snapshot(tree, *, allow_recovery=False):
    scope = _desktop_scope(allow_recovery=allow_recovery)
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
    """A guarded, single-batch switch for an ordinary user's GNOME-family session."""

    watch_required = True
    personal_only = True

    def __init__(self, *, allow_recovery=False):
        self._allow_recovery = allow_recovery

    @property
    def write_supported(self):
        try:
            _desktop_scope(allow_recovery=self._allow_recovery)
            _bindings()
            return True
        except (ProxyError, ImportError, ValueError, OSError, AttributeError):
            return False

    def read(self):
        _desktop_scope(allow_recovery=self._allow_recovery)
        return _desktop_snapshot(_settings(_bindings()), allow_recovery=self._allow_recovery)

    def _may_write(self, expected, replacement):
        """Only between a proxy that is off and exactly our route, and only while nothing else has changed."""
        if type(expected) is not Snapshot or any(flag is not False for flag in (
                expected.managed, expected.pac, expected.auto_detect, expected.authenticated)):
            return False
        DesktopGNOME.validate(expected.fields)
        DesktopGNOME.validate(replacement)
        before, after = expected.fields, replacement
        off, route = (before, after) if after.get('mode') == 'manual' else (after, before)
        return not (off.get('mode', 'none') != 'none' or off.get('use-same-proxy') is True or route.get('mode') != 'manual'
                    or route != DesktopGNOME.target(route['http.port']) or self.read() != expected)

    def compare_exchange(self, expected, replacement):
        if not self._may_write(expected, replacement):
            return False
        from . import system_proxy_runtime as runtime
        before, after = expected.fields, replacement
        activating = after.get('mode') == 'manual'
        armed = False
        committed = False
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
            if activating:
                armed = runtime.arm_linux_recovery() is not None
            committed = None
            root.apply()
            committed = True
            gio.Settings.sync()
        finally:
            root.revert()
            if activating and armed and committed is False:
                runtime.disarm_linux_recovery()
        # apply() has no success result. Any partial/conflicting read-back
        # must retain the Switch journal, never trigger a blind second write.
        if self.read() != Snapshot(expected.scope, after, False, False, False, False):
            raise ProxyError('write_failed')
        if not activating:
            runtime.disarm_linux_recovery()
        return True


#: The values of a GNOME that nobody has touched. `gsettings` does not tell a default from the same value set by hand.
_STOCK = {'mode': 'none', 'http.host': '', 'http.port': 8080, 'https.host': '', 'https.port': 0, 'use-same-proxy': True}


class CommandOperations(DesktopOperations):
    """The same switch through `gsettings` and `gdbus` of the system, for a copy without PyGObject.

    The AppImage of a release has no such bindings, and its own HOME leads to an empty settings database. The commands
    run with the environment of the login instead.
    """

    _seen = None

    @staticmethod
    def _environment():
        import pwd
        from proxy_workbench.desktop.updates import portable_profile
        from proxy_workbench.desktop.updates.self_install import clean_environment
        home = pwd.getpwuid(os.getuid()).pw_dir
        # The HOME of an AppImage is the one of its profile, also in the process that restores after a crash.
        ours = os.environ.get('XDG_CONFIG_HOME')
        given = portable_profile.login['XDG_CONFIG_HOME'] if 'XDG_CONFIG_HOME' in portable_profile.login else ours
        if given not in (None, '', home + '/.config', str(Path.home() / '.config')):
            raise ProxyError('gnome_unavailable')
        env = clean_environment()
        for name in ('XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME', 'TMPDIR', 'GIO_MODULE_DIR',
                     'GI_TYPELIB_PATH'):
            env.pop(name, None)
        env.update(HOME=home, LC_ALL='C.UTF-8')
        return env, f'gnome-dconf:{os.getuid()}:{home}'

    @property
    def write_supported(self):
        try:
            _desktop_scope(allow_recovery=self._allow_recovery)
            env, _ = self._environment()
            # Without its schemas or its database `gsettings` complains, and `_command` takes no answer with a complaint.
            _command('get', 'mode', env=env)
            return bool(shutil.which('gdbus'))
        except (ProxyError, ImportError, KeyError, ValueError, OSError, AttributeError):
            return False

    def read(self):
        """A session asks once a second. The commands run again only when the database has been written since."""
        _desktop_scope(allow_recovery=self._allow_recovery)
        env, scope = self._environment()
        try:
            info = os.stat(env['HOME'] + '/.config/dconf/user')
            mark = info.st_ino, info.st_mtime_ns, info.st_size
        except OSError:
            mark = None
        if self._seen is None or mark is None or self._seen[0] != mark:
            self._seen = mark, self._ask(env)
        return Snapshot(scope, dict(self._seen[1]), False, False, False, False)

    @staticmethod
    def _ask(env):
        def get(key):
            value = _command('get', key, env=env)
            return re.sub('^u?int32 ', '', value)
        if any(get(key) != "''" for key in ('autoconfig-url', 'ftp.host', 'socks.host')):
            raise ProxyError('unsupported_settings')
        if get('http.use-authentication') != 'false':
            raise ProxyError('unsupported_settings')
        found = {}
        for key, stock in _STOCK.items():
            if _command('writable', key, env=env) != 'true':
                raise ProxyError('unsupported_settings')
            text = get(key)
            if type(stock) is bool and text in ('true', 'false'):
                value = text == 'true'
            elif type(stock) is int and re.fullmatch('[0-9]{1,5}', text):
                value = int(text)
            elif type(stock) is str and re.fullmatch("'[a-zA-Z0-9.-]*'", text):
                value = text[1:-1]
            else:
                raise ProxyError('unsupported_settings')
            found[key] = value
        # While a proxy is on, every value counts. Otherwise a stock value is one that nobody has set.
        fields = found if found['mode'] != 'none' else {key: value for key, value in found.items() if value != _STOCK[key]}
        DesktopGNOME.validate(fields)
        if fields.get('mode', 'none') != 'none' and fields != DesktopGNOME.target(fields['http.port']):
            raise ProxyError('unsupported_settings')
        return fields

    def compare_exchange(self, expected, replacement):
        self._seen = None                   # Two writes within one tick of the clock look like one.
        if not self._may_write(expected, replacement):
            return False
        from . import system_proxy_runtime as runtime
        before, after = expected.fields, replacement
        activating = after.get('mode') == 'manual'
        if not shutil.which('gdbus') or getattr(sys, 'byteorder', 'little') != 'little':
            raise ProxyError('gsettings_unavailable')
        env, _ = self._environment()
        armed = runtime.arm_linux_recovery() is not None if activating else False
        committed = None
        try:
            _publish({'/system/proxy/' + key.replace('.', '/'): after.get(key) for key in _STOCK
                      if before.get(key) != after.get(key)}, env)
            committed = True
        finally:
            if activating and armed and committed is not True:
                # _publish may have committed before raising only if the reply was lost;
                # leave the recovery entry armed unless we know it failed safely.
                pass
        self._seen = None
        if self.read() != Snapshot(expected.scope, after, False, False, False, False):
            raise ProxyError('write_failed')
        if not activating:
            runtime.disarm_linux_recovery()
        return True


def _packed(children, last_ends):
    """A container of GVariant: the children, each at a multiple of eight, and the places where they end."""
    body, ends = b'', []
    for child in children:
        body += bytes(-len(body) % 8) + child
        ends.append(len(body))
    ends = ends if last_ends else ends[:-1]
    size = next(size for size in (1, 2, 4) if len(body) + size * len(ends) < 256 ** size)
    return body + b''.join(end.to_bytes(size, 'little') for end in ends)


def _changeset(changes):
    """`a{smv}` as the service of dconf reads it: a path with its new value, or with nothing to forget the old one."""
    def value(item):
        if item is None:
            return b''
        kind, raw = (('b', bytes([item])) if type(item) is bool else ('i', item.to_bytes(4, 'little')) if type(item) is int
                     else ('s', item.encode() + b'\0'))
        return raw + b'\0' + kind.encode() + b'\0'        # A variant, and the mark that there is one.
    return _packed([_packed([path.encode() + b'\0', value(item)], False) for path, item in sorted(changes.items())], True)


def _publish(changes, env):
    """All keys in one step of the service that owns the database. Command by command they would be seen half done."""
    executable = shutil.which('gdbus')
    if not executable or sys.byteorder != 'little':
        raise ProxyError('gsettings_unavailable')
    data = '[' + ', '.join(f'byte {item}' for item in _changeset(changes)) + ']'
    try:
        done = subprocess.run([executable, 'call', '--session', '--timeout', '10', '--dest', 'ca.desrt.dconf',
                               '--object-path', '/ca/desrt/dconf/Writer/user', '--method', 'ca.desrt.dconf.Writer.Change',
                               data], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired):
        raise ProxyError('write_failed') from None
    if done.returncode:
        raise ProxyError('write_failed')


def desktop_operations(*, allow_recovery=False):
    """With the bindings where there are any, else with the commands that every GNOME-family desktop has."""
    try:
        _bindings()
    except (ImportError, ValueError, AttributeError):
        return CommandOperations(allow_recovery=allow_recovery)
    return DesktopOperations(allow_recovery=allow_recovery)
