"""Hold a newly dialled personal Windows RAS session in the foreground."""
from __future__ import annotations

from contextlib import ExitStack
import ctypes
import hashlib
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


def _inspect(api, profiles, uuid):
    connections = api.connections()
    rows = []
    for key, profile in sorted(profiles.items()):
        if uuid is not None and key != uuid:
            continue
        matching = [conn for conn in connections if conn.uuid == key]
        state, managed = ('unknown' if matching else 'inactive'), False
        if len(matching) == 1 and _matches(api, profile, matching[0]):
            state = 'activated'
            with ExitStack() as stack:
                name = _channel(matching[0])
                managed = bool(api.lookup(stack, name) and api.lookup(stack, name + '.done'))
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


def _connect(api, stack, profile, timeout, ready):
    api.create(stack, _PREFIX + 'owner.' + api.login.hex())
    # RasDialDlg returns success, not a handle. Arm both manual-reset events
    # BEFORE taking the baseline. A disconnect during the dialog disqualifies
    # even a single apparently matching connection after it closes.
    started = api.watch(stack, _CONNECTED)
    ended = api.watch(stack, _DISCONNECTED)
    if api.profiles().get(profile.uuid) != profile:
        raise VpnError('state_changed')
    active = api.connections()
    if any(conn.uuid == profile.uuid for conn in active):
        raise VpnError('already_active')
    if active:
        raise VpnError('tunnel_conflict')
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
    name = _channel(original)
    stop, done = api.create(stack, name), api.create(stack, name + '.done')

    def check():
        if (api.profiles().get(profile.uuid) != profile or _current(api, profile) != original
                or api.wait(lost)):
            raise VpnError('win_identity')

    check()
    if api.wait(ended):
        raise VpnError('win_identity')
    ready(dict(uuid=profile.uuid, type='vpn', state='activated', managed_by_workbench=True))
    while not api.wait(stop, 250):
        if api.wait(lost):
            raise VpnError('session_ended')
    # Only the original process may call RasHangUp. Never retry by name
    # or by UUID. Losing the terminal drops control without sending a stop.
    check()
    api.hang_up(original.handle)
    deadline = time.monotonic() + 120
    while api.status(original.handle) != 'ended':
        if time.monotonic() >= deadline:
            raise VpnError('win_stop')
        time.sleep(0.1)
    api.signal(done)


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
