"""Owner Desktop controls for personal in-memory WireGuard profiles on Linux."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import secrets
import sys
import threading

from .. import host_vpn, host_vpn_panel
from . import register as wireguard_register, service as wireguard_service
from ..linux.host_vpn import profile_uuid
from ..exits import VpnError


@dataclass(frozen=True, repr=False)
class _Review:
    gateway: object
    operation: str
    uuid: str
    path: str | None
    token: str
    confirmation: str
    expires: float
    generation: int

    def check(self, app):
        if (host_vpn_panel._local(app) is not self.gateway or host_vpn_panel._now() >= self.expires
                or self.generation != getattr(app, '_host_vpn_generation', 0)):
            raise VpnError('stale_review')


def _request(app, payload, gateway, review, generation):
    action = payload.get('action')
    if action == 'status' and set(payload) == {'action', 'uuid'}:
        result = wireguard_service.manage('status', profile_uuid(payload['uuid']))
        with app.mutex:
            if host_vpn_panel._local(app) is not gateway:
                raise VpnError('state_changed')
        return result

    operation = payload.get('operation')
    if operation not in ('register', 'connect', 'disconnect'):
        raise VpnError('invalid_request')
    registration = operation == 'register'
    if action == 'preview':
        if set(payload) != {'action', 'operation', 'path' if registration else 'uuid'}:
            raise VpnError('invalid_request')
        path = payload.get('path')
        if registration:
            if (type(path) is not str or not path.startswith('/') or not path.endswith('.conf')
                    or not path.isprintable() or len(path) > 4096):
                raise VpnError('invalid_request')
            result = wireguard_register.register(path)
        else:
            result = wireguard_service.manage(operation, profile_uuid(payload['uuid']))
        if not result['ok']:
            return dict(ok=False, code=result['code'])
        # The CLI token stays on the server. Desktop gets a short-lived random
        # handle bound to this owner process and to exactly one operation.
        ttl = host_vpn_panel._TTL
        with app.mutex:
            if (host_vpn_panel._local(app) is not gateway
                    or generation != getattr(app, '_host_vpn_generation', 0)):
                raise VpnError('stale_review')
            review = _Review(gateway, operation, result['uuid'], path,
                             result['register_preview' if registration else 'service_preview'],
                             secrets.token_urlsafe(32), host_vpn_panel._now() + ttl, generation)
            app._wireguard_review = review
        details = (dict(summary=result['summary'], warnings=result['warnings'])
                   if registration else dict(state=result['state']))
        return dict(ok=True, operation=operation, uuid=review.uuid, confirmation=review.confirmation,
                    expires_in=ttl, **details)

    if action != 'apply' or set(payload) != {'action', 'operation', 'uuid', 'confirm', 'confirmation'}:
        raise VpnError('invalid_request')
    token = payload['confirmation']
    if (payload['confirm'] is not True or type(token) is not str or not token.isascii()
            or review is None or review.operation != operation or review.uuid != payload['uuid']
            or not secrets.compare_digest(review.confirmation, token)):
        raise VpnError('stale_review')

    @contextmanager
    def guard():
        # Serialize only the actual D-Bus change with LAN and shutdown.
        with app.mutex:
            review.check(app)
            yield

    with app.mutex:
        review.check(app)
    if registration:
        result = wireguard_register.register(review.path, review.token, change_guard=guard)
        if not result['ok']:
            return dict(ok=False, code=result['code'], uuid=review.uuid)
        return dict(ok=True, operation=operation, uuid=review.uuid, code=result['code'],
                    service_available=result['service_available'])
    return wireguard_service.manage(operation, review.uuid, review.token, change_guard=guard)


def handler(app, payload) -> dict:
    try:
        if sys.platform != 'linux':
            raise VpnError('disabled')
        if type(payload) is not dict:
            raise VpnError('invalid_request')
        with app.mutex:
            try:
                gateway = host_vpn_panel._local(app)
            except VpnError:
                app._wireguard_review = None
                raise
            if not hasattr(app, '_host_vpn_lock'):
                app._host_vpn_lock = threading.Lock()
            lock = app._host_vpn_lock
            if not lock.acquire(blocking=False):
                raise VpnError('busy')
            generation = getattr(app, '_host_vpn_generation', 0)
            review = getattr(app, '_wireguard_review', None)
            app._wireguard_review = None
        try:
            return _request(app, payload, gateway, review, generation)
        finally:
            lock.release()
    except VpnError as exc:
        if exc.code in host_vpn._MESSAGES or exc.code in ('invalid_request', 'disabled', 'lan_enabled', 'stale_review'):
            return dict(ok=False, code=exc.code)
    except Exception:
        pass  # Never include file data or D-Bus diagnostics in the response.
    return dict(ok=False, code='outcome_unknown')
