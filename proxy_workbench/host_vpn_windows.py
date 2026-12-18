"""Hold a newly dialled personal Windows RAS session in the foreground."""
from __future__ import annotations

from contextlib import ExitStack, nullcontext
import ctypes
import hashlib
import threading
import time

from .host_vpn_windows_api import Windows
from .vpn_exits import VpnError


_CONNECTED = 1  # RASCN_Connection
_DISCONNECTED = 2  # RASCN_Disconnection
_OWNER = 0x04 | 0x08  # RASCF_OwnerKnown | RASCF_OwnerMatch
_ALL_USERS = 0x01  # RASCF_AllUsers
_PREFIX = 'Local\\ProxyWorkbench.HostVpn.'


def _matches(api, profile, connection):
    return (connection.uuid == profile.uuid and connection.login == api.login
            and connection.name == profile.name and connection.book.casefold() == profile.book.casefold()
            and connection.state == 'activated' and any(connection.correlation)
            and (connection.flags & (_OWNER | _ALL_USERS)) == _OWNER)


def _channel(connection):
    # No names or addresses in the local kernel object namespace. A replacement
    # (even on the same numeric handle) cannot address the previous holder.
    identity = (connection.login + connection.correlation + connection.uuid.encode('ascii')
                + connection.handle.to_bytes(8, 'little'))
    return _PREFIX + hashlib.sha256(identity).hexdigest()


def _cli_owner(api, profile, connection):
    with ExitStack() as stack:
        name = _channel(connection)
        return bool(api.lookup(stack, name) and api.lookup(stack, name + '.done'))


def _inspect(api, profiles, uuid, owner=_cli_owner):
    connections = api.connections()
    rows = []
    for key, profile in sorted(profiles.items()):
        if uuid is not None and key != uuid:
            continue
        matching = [conn for conn in connections if conn.uuid == key]
        state, managed = ('unknown' if matching else 'inactive'), False
        if len(matching) == 1 and _matches(api, profile, matching[0]):
            state = 'activated'
            managed = owner(api, profile, matching[0])
        rows.append(dict(uuid=key, type='vpn', state=state, managed_by_workbench=managed))
    return dict(profiles=rows, active_profiles=len(connections), other_tunnels=None, ownership='ok')


def _current(api, profile):
    matching = [conn for conn in api.connections() if conn.uuid == profile.uuid]
    if len(matching) != 1 or not _matches(api, profile, matching[0]):
        raise VpnError('win_identity')
    return matching[0]


def _disconnect(api, stack, profile, timeout):
    connection = _current(api, profile)
    name = _channel(connection)
    stop, done = api.lookup(stack, name), api.lookup(stack, name + '.done')
    if not stop or not done:
        raise VpnError('not_owned')
    api.signal(stop)
    if not api.wait(done, timeout * 1000):
        raise VpnError('win_stop')
    return dict(uuid=profile.uuid, type='vpn', state='deactivated', managed_by_workbench=False)


def _require_idle(api, profile):
    active = api.connections()
    if any(conn.uuid == profile.uuid for conn in active):
        raise VpnError('already_active')
    if active:
        raise VpnError('tunnel_conflict')


def _dial(api, stack, profile, timeout, guard=None):
    api.create(stack, _PREFIX + 'owner.' + api.login.hex())
    # RasDialDlg returns success, not a handle. Arm both manual-reset events
    # BEFORE taking the baseline. A disconnect during the dialog disqualifies
    # even a single apparently matching connection after it closes.
    started = api.watch(stack, _CONNECTED)
    ended = api.watch(stack, _DISCONNECTED)
    if api.profiles().get(profile.uuid) != profile:
        raise VpnError('state_changed')
    _require_idle(api, profile)
    # Do not keep the Desktop mutex across a modal Windows dialog.
    with guard() if guard else nullcontext():
        if api.wait(started) or api.wait(ended):
            raise VpnError('state_changed')
    api.dial(profile)
    if not api.wait(started, timeout * 1000) or api.wait(ended):
        raise VpnError('win_identity')
    connections = api.connections()
    if len(connections) != 1 or not _matches(api, profile, connections[0]):
        raise VpnError('win_identity')
    original = connections[0]
    lost = api.watch(stack, _DISCONNECTED, original.handle)
    return original, lost, ended


def _check(api, profile, original, lost, ended=None):
    if (api.profiles().get(profile.uuid) != profile or _current(api, profile) != original
            or api.wait(lost) or (ended is not None and api.wait(ended))):
        raise VpnError('win_identity')


def _connect(api, stack, profile, timeout, ready):
    original, lost, ended = _dial(api, stack, profile, timeout)
    name = _channel(original)
    stop, done = api.create(stack, name), api.create(stack, name + '.done')
    _check(api, profile, original, lost, ended)
    ready(dict(uuid=profile.uuid, type='vpn', state='activated', managed_by_workbench=True))
    while not api.wait(stop, 250):
        if api.wait(lost):
            raise VpnError('session_ended')
    # Only the original process may call RasHangUp. Never retry by name
    # or by UUID. Losing the terminal drops control without sending a stop.
    _check(api, profile, original, lost)
    api.hang_up(original.handle)
    _wait_stopped(api, original, 120)
    api.signal(done)


def _wait_stopped(api, original, timeout):
    deadline = time.monotonic() + timeout
    while api.status(original.handle) != 'ended':
        if time.monotonic() >= deadline:
            raise VpnError('win_stop')
        time.sleep(0.1)


def desktop_snapshot(holder, operation='list', uuid=None):
    """Only this Desktop can own the session. Never open CLI stop events."""
    api = Windows()
    profiles = api.profiles()

    def owned(api, profile, connection):
        return holder is not None and holder.matches(api, profile, connection)

    if operation == 'list':
        return _inspect(api, profiles, None, owned)
    profile = profiles.get(uuid)
    if profile is None:
        raise VpnError('win_profile')
    if operation == 'connect':
        _require_idle(api, profile)
        return api.login, profile, None
    connection = _current(api, profile)
    if not owned(api, profile, connection):
        raise VpnError('not_owned')
    return api.login, profile, connection


class DesktopSession:
    """Hold the login lock and loss notification until exit or explicit stop."""

    def __init__(self, uuid, revision, generation):
        self.login, self.profile, connection = revision
        if self.profile.uuid != uuid or connection is not None:
            raise VpnError('stale_review')
        self.ready = threading.Event()
        self.cancel = threading.Event()
        self.ended = threading.Event()
        self.lock = threading.Lock()
        self.original = self.lost = self.error = None

    def start(self, guard):
        thread = threading.Thread(target=self._run, args=(guard,), name='ras-vpn-holder', daemon=True)
        try:
            thread.start()
        except RuntimeError:
            self.ended.set()
            raise VpnError('win_unavailable') from None

    def _run(self, guard):
        try:
            with ExitStack() as stack:
                api = Windows()
                if api.login != self.login:
                    raise VpnError('stale_review')
                original, lost, ended = _dial(api, stack, self.profile, 30, guard)
                _check(api, self.profile, original, lost, ended)
                with self.lock:
                    self.original, self.lost = original, lost
                    self.ready.set()
                try:
                    while not self.cancel.wait(0.25):
                        if api.wait(lost):
                            break
                finally:
                    # No status or stop request may use a closed event handle.
                    with self.lock:
                        self.original = None
        except VpnError as exc:
            self.error = exc.code
        except Exception:
            self.error = 'win_unavailable'
        finally:
            self.ended.set()
            self.ready.set()

    def wait_ready(self):
        if not self.ready.wait(80):
            self.cancel.set()
            raise VpnError('outcome_unknown')
        if self.cancel.is_set() or self.ended.is_set() or self.original is None:
            raise VpnError(self.error or 'win_identity')

    def matches(self, api, profile, connection):
        with self.lock:
            return (self.original == connection and profile == self.profile and api.login == self.login
                    and not self.cancel.is_set() and not api.wait(self.lost))

    def disconnect(self, guard):
        api = Windows()
        with self.lock:
            original = self.original
            if original is None or api.login != self.login:
                raise VpnError('not_owned')
            with guard():
                _check(api, self.profile, original, self.lost)
                api.hang_up(original.handle)
                self.cancel.set()
        _wait_stopped(api, original, 30)
        self.ended.wait(2)


def execute(operation, uuid, timeout, ready, *, confirmed=False):
    if operation in ('connect', 'disconnect') and confirmed is not True:
        raise VpnError('confirmation_required')
    try:
        api = Windows()
        profiles = api.profiles()
        if uuid is not None and uuid not in profiles:
            raise VpnError('win_profile')
        if operation in ('list', 'status'):
            return _inspect(api, profiles, uuid)
        with ExitStack() as stack:
            if operation == 'connect' and uuid in profiles:
                return _connect(api, stack, profiles[uuid], timeout, ready)
            if operation == 'disconnect' and uuid in profiles:
                return _disconnect(api, stack, profiles[uuid], timeout)
            raise VpnError('win_profile')
    except VpnError:
        raise
    except (OSError, ValueError, AttributeError, ctypes.ArgumentError, OverflowError):
        raise VpnError('win_unavailable') from None
