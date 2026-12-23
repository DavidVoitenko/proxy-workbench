"""Manage only a verified in-memory WireGuard registration from this login."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext, suppress
import hashlib
import hmac
import json
import os
import re
import secrets
import stat
import time

from .. import host_vpn
from . import register as wireguard_register
from ..linux.host_vpn import Identity, NetworkManager, Profile, profile_uuid
from ..exits import VpnError
from .nm import _TTL

_TOKEN = re.compile(r's1\.([0-9]{10})\.([0-9a-f]{32})\.([0-9a-f]{64})')
_TIMEOUT = 30


def _record(manager, profile, version, nonce):
    if (not manager.valid() or not profile.valid() or profile.kind != 'wireguard'
            or type(version) is not int or not 0 < version < 2 ** 64
            or not re.fullmatch('[0-9a-f]{64}', nonce)):
        raise VpnError('invalid_receipt')
    return json.dumps(dict(schema=1, uid=os.geteuid(), uuid=profile.uuid, settings=profile.path,
                           bus=manager.bus, owner=manager.owner, version=version, nonce=nonce),
                      sort_keys=True).encode('ascii')


def record_registration(fd, manager, profile, version):
    """Populate the exclusive registration marker only after validating AddConnection2."""
    raw = _record(manager, profile, version, secrets.token_hex(32))
    if os.write(fd, raw) != len(raw):
        raise VpnError('storage_unavailable')
    os.fsync(fd)


def _registration(directory, uuid):
    if directory is None:
        raise VpnError('not_owned')
    try:
        fd = os.open('wireguard-used-' + uuid.replace('-', ''), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
                    or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 2048):
                raise ValueError
            raw = stream.read(2049)
        row = json.loads(raw.decode('ascii'))
        manager = Identity(row['bus'], row['owner'])
        profile = Profile(uuid, 'wireguard', row['settings'])
        version = row['version']
        if len(raw) != info.st_size or raw != _record(manager, profile, version, row['nonce']):
            raise ValueError
        return manager, profile, version, raw
    except FileNotFoundError:
        raise VpnError('not_owned') from None
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VpnError('invalid_receipt') from None


def _review(record, operation, state, active_path, confirm):
    now = int(time.time())
    if confirm is None:
        issued, claim = now, secrets.token_hex(16)
    else:
        match = _TOKEN.fullmatch(confirm)
        if not match:
            raise VpnError('confirmation_required')
        issued, claim = int(match[1]), match[2]
        if not 0 <= now - issued < _TTL:
            raise VpnError('preview_expired')
    scope = json.dumps(['s1', issued, claim, operation, state, active_path]).encode('ascii')
    mac = hmac.new(record, scope, hashlib.sha256).hexdigest()
    token = f's1.{issued}.{claim}.{mac}'
    if confirm is None:
        return dict(ok=True, code='preview', state=state, service_preview=token, expires_at=issued + _TTL)
    if not hmac.compare_digest(token, confirm):
        raise VpnError('preview_changed')


def _claim(directory, confirm):
    match = _TOKEN.fullmatch(confirm)
    if not match or not 0 <= time.time() - int(match[1]) < _TTL:
        raise VpnError('preview_expired')
    try:
        fd = os.open('wireguard-action-' + match[2], os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW,
                     0o600, dir_fd=directory)
    except FileExistsError:
        raise VpnError('confirmation_used') from None
    os.close(fd)


def _advance_registration(directory, session, version, record):
    """Replace the private marker under the login lock and invalidate prior reviews."""
    name = 'wireguard-used-' + session.profile.uuid.replace('-', '')
    temporary = '.new-' + secrets.token_hex(12)
    fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600, dir_fd=directory)
    try:
        with os.fdopen(fd, 'wb', buffering=0):
            record_registration(fd, session.manager, session.profile, version)
        if _registration(directory, session.profile.uuid)[3] != record or host_vpn._load(directory) != session:
            raise VpnError('state_changed')
        os.replace(temporary, name, src_dir_fd=directory, dst_dir_fd=directory)
        os.fsync(directory)
    finally:
        with suppress(FileNotFoundError):
            os.unlink(temporary, dir_fd=directory)


def _connect(manager, directory, profile, version, record):
    manager.check_registration(profile, version)
    try:
        before, _ = wireguard_register.registration_settings(manager.identity, profile)
    except Exception:
        raise VpnError('manager_unavailable') from None
    started = int(time.time())
    # A missing/ambiguous reply never authorizes adopting a session by UUID.
    session = manager.activate(profile, registered_version=version)
    if not session.valid() or session.manager != manager.identity or session.profile != profile:
        raise VpnError('outcome_unknown')
    try:
        host_vpn._save(directory, session)
        state = manager.wait(session, stopping=False, timeout=_TIMEOUT)
        # NM 1.52 increments VersionId while loading WireGuard secrets. Allow
        # only that single transition during our own confirmed activation.
        current = manager.profile_version(profile)
        if current == version + 1:
            after, timestamp = wireguard_register.registration_settings(manager.identity, profile)
            if before != after or type(timestamp) is not int or not started <= timestamp <= time.time():
                raise VpnError('state_changed')
        elif current != version:
            raise VpnError('state_changed')
        manager.check_registration(profile, current)
        active, other = manager.active()
        if state != 'activated' or active != {session: 'activated'} or other:
            raise VpnError('state_changed')
        if current != version:
            _advance_registration(directory, session, current, record)
    except (Exception, KeyboardInterrupt):
        # Compensate only for this exact returned object. If its identity or
        # cancellation cannot be verified, retain the receipt for inspection.
        try:
            manager.deactivate(session)
            if manager.wait(session, stopping=True, timeout=_TIMEOUT) != 'deactivated':
                raise VpnError('disconnect_pending')
            if host_vpn._load(directory) == session:
                host_vpn._forget(directory, session)
        except (Exception, KeyboardInterrupt):
            raise VpnError('rollback_unconfirmed') from None
        raise VpnError('activation_rolled_back') from None
    return dict(ok=True, code='connected', state=state, managed_by_workbench=True)


def _manage(operation, uuid, confirm, change_guard):
    if operation not in ('connect', 'disconnect') and not (operation == 'status' and confirm is None):
        raise VpnError('invalid_request')
    requested = False

    @contextmanager
    def guard():
        # Consume at the final adapter boundary, never gate a compensating stop.
        nonlocal requested
        if requested:
            yield
            return
        with change_guard():
            _claim(directory, confirm)
            requested = True
            yield

    manager = NetworkManager(change_guard=guard)
    with host_vpn._runtime(create=confirm is not None) as directory:
        identity, profile, version, record = _registration(directory, uuid)
        if manager.identity != identity:
            raise VpnError('manager_changed')
        if manager.profiles().get(uuid) != profile:
            raise VpnError('state_changed')
        saved = host_vpn._load(directory)
        if operation == 'status':
            manager.check_registration(profile, version)
            active, other = manager.active()
            matches = [session for session in active if session.profile.uuid == uuid]
            if len(matches) > 1 or (matches and matches[0].profile != profile):
                raise VpnError('state_changed')
            session = matches[0] if matches else None
            return dict(ok=True, code='status', state=active[session] if session else 'inactive',
                        managed_by_workbench=session is not None and session == saved,
                        conflict=bool((not session and active) or other))
        if operation == 'connect':
            if confirm is None:
                manager.prepare_activation(profile, registered_version=version)
            state, path = 'inactive', None
        else:
            if saved is None or saved.manager != identity or saved.profile != profile:
                raise VpnError('not_owned')
            manager.check_registration(profile, version)
            state, path = manager.state(saved), saved.path
            if state not in ('activating', 'activated'):
                raise VpnError('state_changed')
        preview = _review(record, operation, state, path, confirm)
        if preview is not None:
            return preview
        if operation == 'connect':
            return _connect(manager, directory, profile, version, record)
        result = host_vpn._disconnect(manager, directory, saved, uuid, _TIMEOUT, expected_state=state)
        return dict(result, ok=True, code='disconnected')


def manage(operation, uuid, confirm=None, *, change_guard=nullcontext):
    """Report only fixed codes and sanitized fields, never adapter diagnostics."""
    try:
        uuid = profile_uuid(uuid)
        return dict(_manage(operation, uuid, confirm, change_guard), operation=operation, uuid=uuid)
    except VpnError as exc:
        known = ('confirmation_used', 'preview_expired', 'preview_changed', 'rollback_unconfirmed',
                 'activation_rolled_back', 'disabled', 'lan_enabled', 'stale_review')
        code = exc.code if exc.code in known or exc.code in host_vpn._MESSAGES else 'operation_failed'
    except KeyboardInterrupt:
        code = 'interrupted'
    except Exception:
        code = 'outcome_unknown'
    return dict(ok=False, code=code)
