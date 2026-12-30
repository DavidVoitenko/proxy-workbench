"""Linux NetworkManager adapter. Never read profile settings or secret fields."""
from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
import json
import os
import re
import stat
import subprocess
import sys
import time

from proxy_workbench.base.errors import VpnError


_NM = 'org.freedesktop.NetworkManager'
_ROOT = '/org/freedesktop/NetworkManager'
_BUS = 'org.freedesktop.DBus'
_BUS_PATH = '/org/freedesktop/DBus'
_ACTIVE = _NM + '.Connection.Active'
_SETTINGS = _NM + '.Settings.Connection'
_TYPES = ('vpn', 'wireguard')
_TUNNELS = (*_TYPES, 'tun', 'ip-tunnel')
_STATES = ('unknown', 'activating', 'activated', 'deactivating', 'deactivated')
_UUID = re.compile(r'[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}')
_PROFILE = re.compile(_ROOT + r'/Settings/[0-9]+')
_SESSION = re.compile(_ROOT + r'/ActiveConnection/[0-9]+')
_BUS_ID = re.compile(r'[0-9a-f]{32}')
_OWNER = re.compile(r':[0-9]+\.[0-9]+')
_ENV = {'LC_ALL': 'C', 'LANG': 'C', 'PATH': '/usr/bin:/bin', 'SYSTEMD_COLORS': '0'}


def profile_uuid(value):
    if type(value) is not str or not value.isascii() or not _UUID.fullmatch(value.lower()):
        raise VpnError('invalid_uuid')
    return value.lower()


def _tool(name):
    for directory in ('/usr/bin', '/bin'):
        path = directory + '/' + name
        try:
            info = os.stat(path)
        except OSError:
            continue
        if (stat.S_ISREG(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o6022
                and os.access(path, os.X_OK)):
            return path
    raise VpnError(name + '_unavailable')


def _run(name, *arguments, changing=False, timeout=5):
    """Fixed binaries, system bus, no shell, user configuration, stdin or raw diagnostics."""
    uncertain = 'outcome_unknown' if changing else 'manager_unavailable'
    try:
        process = subprocess.run([_tool(name), *arguments], stdin=subprocess.DEVNULL,
                                 capture_output=True, timeout=timeout, env=_ENV, close_fds=True)
    except (OSError, subprocess.SubprocessError):
        raise VpnError(uncertain) from None
    if process.returncode:
        # The localized error may contain a name, plugin details or an address.
        reason = process.stderr[:4096].lower()
        if any(part in reason for part in (b'access denied', b'not authorized', b'permission denied',
                                           b'authorization required', b'not permitted')):
            raise VpnError('permission_denied')
        if any(part in reason for part in (b'no secrets', b'secrets were required', b'no agents')):
            raise VpnError('credentials_required')
        if any(part in reason for part in (b'unknown option', b'unrecognized option', b'invalid field',
                                           b'unknown property', b'no such property')):
            raise VpnError('unsupported_tools')
        if b'no suitable device' in reason or b'no active connection' in reason:
            raise VpnError('base_connection_missing')
        if b'unknown object' in reason or b'unknown connection' in reason:
            raise VpnError('state_changed')
        if b'vpn service' in reason or b'plugin' in reason:
            raise VpnError('plugin_unavailable')
        if changing and process.returncode > 0 and any(
                word in reason for word in (b'failed to activate', b'activation failed', b'connection is not active')):
            raise VpnError('operation_failed')
        raise VpnError(uncertain)
    if len(process.stdout) > 1024 * 1024:
        raise VpnError(uncertain)
    try:
        return process.stdout.decode('utf-8')
    except UnicodeError:
        raise VpnError(uncertain) from None


def _bus(operation, destination, path, interface, member, *args, signature, changing=False, timeout=5):
    raw = _run('busctl', '--system', '--no-pager', '--json=short', '--auto-start=no',
               '--allow-interactive-authorization=no', f'--timeout={timeout}s',
               operation, destination, path, interface, member, *args,
               timeout=timeout + 1, changing=changing)
    if signature is None:
        return None  # Deactivation is confirmed separately against the live object list.
    try:
        reply = json.loads(raw)
        if type(reply) is not dict or reply.get('type') != signature:
            raise ValueError
        data = reply['data']
        # A reply body can wrap one typed value in an argument list.
        if type(data) is list and (signature != 'ao' or len(data) == 1 and type(data[0]) is list):
            data, = data
        expected = {'s': str, 'o': str, 'u': int, 't': int, 'ao': list}[signature]
        if type(data) is not expected:
            raise ValueError
        return data
    except (KeyError, TypeError, ValueError, RecursionError):
        raise VpnError('outcome_unknown' if changing else 'unsupported_tools') from None


@dataclass(frozen=True, repr=False)
class Identity:
    bus: str
    owner: str

    def valid(self):
        return bool(type(self.bus) is str and _BUS_ID.fullmatch(self.bus)
                    and type(self.owner) is str and _OWNER.fullmatch(self.owner))


@dataclass(frozen=True, repr=False)
class Profile:
    uuid: str
    kind: str
    path: str

    def valid(self):
        return bool(type(self.uuid) is str and _UUID.fullmatch(self.uuid)
                    and self.kind in _TYPES and type(self.path) is str and _PROFILE.fullmatch(self.path))


@dataclass(frozen=True, repr=False)
class Session:
    manager: Identity
    profile: Profile
    path: str

    def valid(self):
        return bool(self.manager.valid() and self.profile.valid()
                    and type(self.path) is str and _SESSION.fullmatch(self.path))


def _identity():
    bus = _bus('call', _BUS, _BUS_PATH, _BUS, 'GetId', signature='s')
    owner = _bus('call', _BUS, _BUS_PATH, _BUS, 'GetNameOwner', 's', _NM, signature='s')
    value = Identity(bus, owner)
    if not value.valid():
        raise VpnError('manager_unavailable')
    return value


class NetworkManager:
    """Only NetworkManager creates or removes an activation. There is no profile editing."""

    def __init__(self, *, change_guard=nullcontext):
        if sys.platform != 'linux':
            raise VpnError('unsupported_platform')
        if os.getuid() != os.geteuid() or os.geteuid() == 0 or os.getgid() != os.getegid():
            raise VpnError('ordinary_user_required')
        self.identity = _identity()
        self._change_guard = change_guard

    def _same_manager(self):
        if _identity() != self.identity:
            raise VpnError('manager_changed')

    def _get(self, path, interface, member, signature):
        return _bus('get-property', self.identity.owner, path, interface, member, signature=signature)

    def profiles(self):
        rows = _run('nmcli', '--colors', 'no', '--terse', '--escape', 'yes',
                    '--fields', 'UUID,TYPE,DBUS-PATH', 'connection', 'show')
        result = {}
        for line in rows.splitlines():
            values = line.split(':')
            if len(values) != 3:
                raise VpnError('unsupported_tools')
            uuid, kind, path = values
            if kind not in _TYPES:
                continue
            profile = Profile(uuid.lower(), kind, path)
            if not profile.valid() or profile.uuid in result:
                raise VpnError('ambiguous_profile')
            result[profile.uuid] = profile
        self._same_manager()
        return result

    def _paths(self):
        paths = self._get(_ROOT, _NM, 'ActiveConnections', 'ao')
        if any(type(path) is not str or not _SESSION.fullmatch(path) for path in paths):
            raise VpnError('state_changed')
        return set(paths)

    def _state(self, path):
        state = self._get(path, _ACTIVE, 'State', 'u')
        if not 0 <= state < len(_STATES):
            raise VpnError('state_changed')
        return _STATES[state]

    def _active(self, path, kind):
        profile = Profile(self._get(path, _ACTIVE, 'Uuid', 's').lower(), kind,
                          self._get(path, _ACTIVE, 'Connection', 'o'))
        session = Session(self.identity, profile, path)
        if not session.valid():
            raise VpnError('state_changed')
        return session

    def active(self, *, paths=None):
        """Return VPN objects and a count of other NM-managed tunnel conflicts."""
        if paths is None:
            paths = self._paths()
        sessions, other = {}, 0
        for path in paths:
            kind = self._get(path, _ACTIVE, 'Type', 's')
            if kind not in _TUNNELS:
                continue
            state = self._state(path)
            if state == 'deactivated':
                continue
            if kind in _TYPES:
                sessions[self._active(path, kind)] = state
            else:
                other += 1
        if self._paths() != paths:
            raise VpnError('state_changed')
        self._same_manager()
        return sessions, other

    def state(self, session):
        """A missing activation is terminal. A changed identity is never a substitute."""
        if not session.valid():
            raise VpnError('state_changed')
        if session.manager != self.identity:
            raise VpnError('manager_changed')
        self._same_manager()
        if session.path not in self._paths():
            return 'deactivated'
        kind = self._get(session.path, _ACTIVE, 'Type', 's')
        if kind != session.profile.kind or self._active(session.path, kind) != session:
            raise VpnError('state_changed')
        return self._state(session.path)

    def profile_version(self, profile):
        """Bind a Desktop review to the settings revision without reading the settings."""
        version = self._get(profile.path, _SETTINGS, 'VersionId', 't')
        if not 0 < version < 2 ** 64:
            raise VpnError('unsupported_tools')
        return version

    def _profile_flags(self, profile):
        if not profile.valid():
            raise VpnError('profile_unavailable')
        path = _bus('call', self.identity.owner, _ROOT + '/Settings', _NM + '.Settings',
                    'GetConnectionByUuid', 's', profile.uuid, signature='o')
        if path != profile.path:
            raise VpnError('state_changed')
        return self._get(path, _SETTINGS, 'Flags', 'u')

    def check_saved(self, profile):
        if self._profile_flags(profile) != 0:
            raise VpnError('temporary_profile')

    def check_registration(self, profile, version):
        # UNSAVED alone. Generated, volatile and external profiles are excluded.
        if (profile.kind != 'wireguard' or self._profile_flags(profile) != 1
                or self.profile_version(profile) != version):
            raise VpnError('state_changed')
        self._same_manager()

    def prepare_activation(self, profile, *, registered_version=None):
        if registered_version is not None:
            self.check_registration(profile, registered_version)
            # Do not let NM reuse an interface already present under our generated name.
            name = 'pwbwg-' + profile.uuid.replace('-', '')[:9]
            for device in self._get(_ROOT, _NM, 'Devices', 'ao'):
                if self._get(device, _NM + '.Device', 'Interface', 's') == name:
                    raise VpnError('tunnel_conflict')
        else:
            self.check_saved(profile)
        previous = self._paths()
        active, other = self.active(paths=previous)
        if any(item.profile.uuid == profile.uuid for item in active):
            raise VpnError('already_active')
        if active or other:
            raise VpnError('tunnel_conflict')
        return previous

    def activate(self, profile, *, version=None, registered_version=None):
        previous = self.prepare_activation(profile, registered_version=registered_version)
        if registered_version is not None:
            self.check_registration(profile, registered_version)
        if version is not None and self.profile_version(profile) != version:
            raise VpnError('state_changed')
        # Target the daemon's unique bus name, never a later daemon that
        # happens to use the same object path. "/" lets NM choose its base.
        with self._change_guard():
            created = _bus('call', self.identity.owner, _ROOT, _NM, 'ActivateConnection',
                           'ooo', profile.path, '/', '/', signature='o', changing=True, timeout=15)
        session = Session(self.identity, profile, created)
        if not session.valid() or created in previous:
            raise VpnError('outcome_unknown')
        return session

    def deactivate(self, session, *, expected_state=None):
        state = self.state(session)
        if expected_state is not None and state != expected_state:
            raise VpnError('state_changed')
        if state == 'deactivated':
            return False
        if state == 'deactivating':
            return True
        if state not in ('activating', 'activated'):
            raise VpnError('state_changed')
        self._same_manager()
        with self._change_guard():
            _bus('call', self.identity.owner, _ROOT, _NM, 'DeactivateConnection',
                 'o', session.path, signature=None, changing=True, timeout=15)
        return True

    def wait(self, session, *, stopping, timeout):
        until = time.monotonic() + timeout
        while True:
            try:
                state = self.state(session)
            except VpnError as exc:
                if exc.code != 'state_changed':
                    raise
                # The object can vanish between the list and the property read.
                if session.path in self._paths():
                    raise
                state = 'deactivated'
            if state == 'deactivated':
                if stopping:
                    return state
                raise VpnError('activation_failed')
            if not stopping and state == 'activated':
                return state
            if time.monotonic() >= until:
                raise VpnError('disconnect_pending' if stopping else 'connect_pending')
            time.sleep(0.35)
