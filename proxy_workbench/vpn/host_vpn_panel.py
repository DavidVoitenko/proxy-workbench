"""Owner-only Desktop controls for saved system VPN services."""
from __future__ import annotations

from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
import ipaddress
import os
import secrets
import sys
import threading
import time

from . import host_vpn
from .linux.host_vpn import Identity, NetworkManager, Profile, Session, profile_uuid
from .exits import VpnError


_TTL = 60


def _now():
    # Include suspended time when expiring a Desktop confirmation.
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def _local(app):
    """The owner handler has already checked the GUI peer, origin and token."""
    if (sys.platform not in ('linux', 'darwin', 'win32') or os.environ.get('PROXY_WORKBENCH_HOST_VPN') != '1'
            or getattr(app, '_host_vpn_closed', False)):
        raise VpnError('disabled')
    if getattr(app, '_host_vpn_sleeping', False):
        raise VpnError('mac_sleep' if sys.platform == 'darwin' else 'stale_review')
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
    generation: int

    @property
    def uuid(self):
        return self.profile.uuid

    def current(self, app):
        if (_local(app) is not self.gateway or _now() >= self.expires
                or self.generation != getattr(app, '_host_vpn_generation', 0)):
            raise VpnError('stale_review')


def _preview(app, gateway, operation, uuid, generation):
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
        if _local(app) is not gateway or generation != getattr(app, '_host_vpn_generation', 0):
            raise VpnError('stale_review')
        review = _Review(secrets.token_urlsafe(32), _now() + _TTL, gateway, operation,
                         manager.identity, profile, state, saved, version, generation)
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
            panel = getattr(app, '_vpn_observe_panel', None)
            watch = panel.pending_watch() if panel else None
            with watch.observe_activation(review, manager, directory) if watch else nullcontext():
                result = host_vpn._connect(manager, directory, uuid, 30, reviewed=(review.profile, review.version))
        else:
            result = host_vpn._disconnect(manager, directory, saved, uuid, 30, expected_state=review.state)
    return dict(ok=True, operation=review.operation, **result)


@dataclass(frozen=True, repr=False)
class _DesktopReview:
    confirmation: str
    operation: str
    uuid: str
    gateway: object
    generation: int
    holder: object
    revision: object
    issued: float
    wall: float

    def current(self, app):
        elapsed = time.monotonic() - self.issued
        if (_local(app) is not self.gateway or self.generation != getattr(app, '_host_vpn_generation', 0)
                or not 0 <= elapsed < _TTL or abs(time.time() - self.wall - elapsed) > 2):
            raise VpnError('stale_review')


def _desktop_backend():
    if sys.platform == 'win32':
        from .windows import host_vpn as host_vpn_windows
        return host_vpn_windows
    from .macos import host_vpn as host_vpn_macos
    return host_vpn_macos


def _desktop_read(app, gateway, operation='list', uuid=None):
    with app.mutex:
        holder = getattr(app, '_host_vpn_holder', None)
        generation = getattr(app, '_host_vpn_generation', 0)
    snapshot = _desktop_backend().desktop_snapshot(holder, operation, uuid)
    with app.mutex:
        if _local(app) is not gateway or generation != getattr(app, '_host_vpn_generation', 0):
            raise VpnError('stale_review')
        if operation == 'list':
            resumed = bool(sys.platform == 'darwin' and generation
                           and any(row['managed_by_workbench'] for row in snapshot['profiles'])
                           and holder and holder.generation < generation)
            return dict(ok=True, resumed=resumed, **snapshot)
        if operation == 'connect' and holder and not holder.ended.is_set():
            raise VpnError('busy')
        review = _DesktopReview(secrets.token_urlsafe(32), operation, uuid, gateway, generation,
                                holder, snapshot, time.monotonic(), time.time())
        app._host_vpn_review = review
    state = 'inactive' if operation == 'connect' else 'activated'
    return dict(ok=True, operation=operation, uuid=uuid, type='vpn', state=state,
                confirmation=review.confirmation, expires_in=_TTL)


def _desktop_apply(app, review):
    backend = _desktop_backend()

    @contextmanager
    def guard():
        with app.mutex:
            review.current(app)
            if app._host_vpn_holder is not holder or holder.cancel.is_set():
                raise VpnError('stale_review')
            yield

    with app.mutex:
        review.current(app)
        if getattr(app, '_host_vpn_holder', None) is not review.holder:
            raise VpnError('stale_review')
        if review.operation == 'connect':
            holder = backend.DesktopSession(review.uuid, review.revision, review.generation)
            app._host_vpn_holder = holder
            holder.start(guard)
        else:
            holder = review.holder
    if review.operation == 'connect':
        holder.wait_ready()
        state = 'activated'
    else:
        if backend.desktop_snapshot(holder, 'disconnect', review.uuid) != review.revision:
            raise VpnError('stale_review')
        holder.disconnect(guard)
        state = 'deactivated'
        with app.mutex:
            if getattr(app, '_host_vpn_holder', None) is holder:
                app._host_vpn_holder = None
    return dict(ok=True, operation=review.operation, uuid=review.uuid, type='vpn', state=state,
                managed_by_workbench=state == 'activated')


def power(app, event):
    """Invalidate reviews across power transitions without initiating a connection."""
    if (sys.platform not in ('darwin', 'linux', 'win32') or event not in ('sleep', 'wake')
            or getattr(app, 'mutex', None) is None):
        return
    with app.mutex:
        app._host_vpn_sleeping = event == 'sleep'
        app._host_vpn_generation = getattr(app, '_host_vpn_generation', 0) + 1
        app._host_vpn_review = None
        app._wireguard_review = None
        if sys.platform == 'linux':
            return
        holder = getattr(app, '_host_vpn_holder', None)
        if holder and not holder.ready.is_set():
            holder.cancel.set()


def close(app):
    """Called outside the app mutex. No client lookup or stop by UUID on exit."""
    with app.mutex:
        app._host_vpn_closed = True
        app._wireguard_review = None
        app._host_vpn_review = None
        holder = getattr(app, '_host_vpn_holder', None)
        if holder is not None:
            holder.cancel.set()
    if holder is not None:
        holder.ended.wait(3)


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
        generation = getattr(app, '_host_vpn_generation', 0)
        review = getattr(app, '_host_vpn_review', None)
        app._host_vpn_review = None
    try:
        action = payload.get('action')
        if action == 'list' and set(payload) == {'action'}:
            if sys.platform in ('darwin', 'win32'):
                return _desktop_read(app, gateway)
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
            if sys.platform in ('darwin', 'win32'):
                return _desktop_read(app, gateway, operation, uuid)
            return _preview(app, gateway, operation, uuid, generation)
        if action != 'apply' or set(payload) != fields | {'confirm', 'confirmation'}:
            raise VpnError('invalid_request')
        token = payload['confirmation']
        if (payload['confirm'] is not True or type(token) is not str or not token.isascii()
                or review is None or review.operation != operation or review.uuid != uuid
                or not secrets.compare_digest(review.confirmation, token)):
            raise VpnError('stale_review')
        if sys.platform in ('darwin', 'win32'):
            return _desktop_apply(app, review)
        return _apply(app, review)
    finally:
        lock.release()


def handler(app, payload) -> dict:
    try:
        return dict(platform=sys.platform, **_request(app, payload))
    except VpnError as exc:
        if exc.code in host_vpn._MESSAGES or exc.code in ('invalid_request', 'disabled', 'lan_enabled', 'stale_review', 'mac_sleep'):
            return dict(ok=False, code=exc.code)
    except Exception:
        # Never pass plugin diagnostics, local paths or server exceptions into the UI.
        pass
    return dict(ok=False, code='unavailable')
