"""Owner-only Desktop controls for saved Linux NetworkManager profiles."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import ipaddress
import os
import secrets
import sys
import threading
import time

from . import host_vpn
from .host_vpn_linux import Identity, NetworkManager, Profile, Session, profile_uuid
from .vpn_exits import VpnError


_TTL = 60


def _now():
    # Include suspended time when expiring a Desktop confirmation.
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _local(app):
    """The owner handler has already checked the GUI peer, origin and token."""
    if sys.platform != 'linux' or os.environ.get('PROXY_WORKBENCH_HOST_VPN') != '1':
        raise VpnError('disabled')
    port = getattr(app, '_gui_port', None)
    if type(port) is not int or not 1 <= port <= 65535:
        raise VpnError('disabled')
    runner = getattr(app, 'gateway', None)
    if runner is not None:
        try:
            local = ipaddress.ip_address(runner.listen_host).is_loopback
        except (AttributeError, ValueError, TypeError):
            local = False
        if not local or getattr(runner, 'lan', None) is not False:
            raise VpnError('lan_enabled')
    return runner


@dataclass(frozen=True, repr=False)
class _Review:
    confirmation: str
    expires: float
    gateway: object
    operation: str
    manager: Identity
    profile: Profile
    state: str
    saved: Session | None
    version: int | None

    def current(self, app):
        if _local(app) is not self.gateway or _now() >= self.expires:
            raise VpnError('stale_review')


def _preview(app, gateway, operation, uuid):
    manager = NetworkManager()
    with host_vpn._runtime(create=False) as directory:
        saved = host_vpn._load(directory)
        if operation == 'connect':
            profile = manager.profiles().get(uuid)
            if profile is None:
                raise VpnError('profile_unavailable')
            manager.prepare_activation(profile)
            version = manager.profile_version(profile)
            state = 'inactive'
        else:
            if saved is None or saved.profile.uuid != uuid:
                raise VpnError('not_owned')
            profile = saved.profile
            state = manager.state(saved)
            if state not in ('activating', 'activated'):
                raise VpnError('state_changed')
            version = None
    with app.mutex:
        if _local(app) is not gateway:
            raise VpnError('stale_review')
        review = _Review(secrets.token_urlsafe(32), _now() + _TTL, gateway, operation,
                         manager.identity, profile, state, saved, version)
        app._host_vpn_review = review
    return dict(ok=True, operation=operation, uuid=uuid, type=profile.kind, state=state,
                confirmation=review.confirmation, expires_in=_TTL)


def _apply(app, review):
    @contextmanager
    def guard():
        # Serialize just the D-Bus request with LAN changes, never the state wait.
        # A failed receipt write may require a compensating stop of this activation.
        nonlocal requested
        with app.mutex:
            if not requested:
                review.current(app)
                requested = True
            else:
                _local(app)
            yield

    requested = False
    with app.mutex:
        review.current(app)
    manager = NetworkManager(change_guard=guard)
    if manager.identity != review.manager:
        raise VpnError('manager_changed')
    uuid = review.profile.uuid
    with host_vpn._runtime(create=True) as directory:
        saved = host_vpn._load(directory)
        if saved != review.saved:
            raise VpnError('stale_review')
        if review.operation == 'connect':
            result = host_vpn._connect(manager, directory, uuid, 30, reviewed=(review.profile, review.version))
        else:
            result = host_vpn._disconnect(manager, directory, saved, uuid, 30, expected_state=review.state)
    return dict(ok=True, operation=review.operation, **result)


def _request(app, payload):
    if type(payload) is not dict:
        raise VpnError('invalid_request')
    with app.mutex:
        try:
            gateway = _local(app)
        except VpnError:
            app._host_vpn_review = None
            raise
        if not hasattr(app, '_host_vpn_lock'):
            app._host_vpn_lock = threading.Lock()
        lock = app._host_vpn_lock
        if not lock.acquire(blocking=False):
            raise VpnError('busy')
        review = getattr(app, '_host_vpn_review', None)
        app._host_vpn_review = None
    try:
        action = payload.get('action')
        if action == 'list' and set(payload) == {'action'}:
            result = host_vpn._inspect(NetworkManager(), None)
            with app.mutex:
                if _local(app) is not gateway:
                    raise VpnError('state_changed')
            return dict(ok=True, **result)
        operation = payload.get('operation')
        if operation not in ('connect', 'disconnect'):
            raise VpnError('invalid_request')
        uuid = profile_uuid(payload.get('uuid'))
        fields = {'action', 'operation', 'uuid'}
        if action == 'preview' and set(payload) == fields:
            return _preview(app, gateway, operation, uuid)
        if action != 'apply' or set(payload) != fields | {'confirm', 'confirmation'}:
            raise VpnError('invalid_request')
        token = payload['confirmation']
        if (payload['confirm'] is not True or type(token) is not str or not token.isascii()
                or review is None or review.operation != operation or review.profile.uuid != uuid
                or not secrets.compare_digest(review.confirmation, token)):
            raise VpnError('stale_review')
        return _apply(app, review)
    finally:
        lock.release()


def handler(app, payload) -> dict:
    try:
        return _request(app, payload)
    except VpnError as exc:
        if exc.code in host_vpn._MESSAGES or exc.code in ('invalid_request', 'disabled', 'lan_enabled', 'stale_review'):
            return dict(ok=False, code=exc.code)
    except Exception:
        # Never pass plugin diagnostics, local paths or server exceptions into the UI.
        pass
    return dict(ok=False, code='unavailable')
