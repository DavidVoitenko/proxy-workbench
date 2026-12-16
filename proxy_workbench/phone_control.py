"""Short-lived, one-grant permissions on an already approved HTTPS listener.

The desktop handler and recipient exchange both use the subscription owner's
lock. Only the authenticated desktop can create a permission or select an ID.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import hmac
import math
import re
import secrets

from . import device_usage, vpn_grants, vpn_subscription
from .vpn_exits import VpnError


_TTL = 300
_PROOF = re.compile('[A-Za-z0-9_-]{43}')
_PERMISSION = re.compile('[a-f0-9]{32}')
ROUTES = frozenset(('/phone/open', '/phone/status', '/phone/revoke'))


def _require(condition):
    if not condition:
        raise VpnError('denied')


def _digest(stage, value):
    _require(type(value) is str and _PROOF.fullmatch(value))
    return hashlib.sha256(b'workbench-phone-v1\0' + stage + b'\0' + value.encode('ascii')).digest()


def _traffic(owner, key):
    """Expose only this access's measured budget. Missing evidence is not zero usage."""
    try:
        meter = device_usage.DeviceUsageStore(owner._data, clock=owner._clock, read_only=True)
        row = meter.check_access(key)
        if (row['limit_source'] != 'measured' or row['grant_state'] != 'active'
                or row['period'] not in ('month', 'total')
                or any(reason != 'budget_exhausted' for reason in row['reasons'])):
            return None
        used, limit, remaining = row['accounted_bytes'], row['limit_bytes'], row['remaining_bytes']
        if (any(type(n) is not int or not 0 <= n <= device_usage.MAX_BYTES for n in (used, limit, remaining))
                or not limit or remaining != max(0, limit - used)):
            return None
        return dict(accounted=used, limit=limit, remaining=remaining, period=row['period'])
    except (OSError, ValueError, TypeError, LookupError, OverflowError):
        return None


@dataclass(slots=True, repr=False)
class _Permission:
    identifier: str
    verifier: bytes
    expires: float
    can_revoke: bool
    opened: bool = False


class Controls:
    def __init__(self, share):
        self.share = share
        self._salt = secrets.token_bytes(32)
        self._peers = {}
        self._rights = {}
        self._failures = deque(maxlen=vpn_subscription.FAIL_LIMIT)
        self._last = None

    def __reduce__(self):
        raise TypeError('Phone permissions cannot be serialized')

    def _peer(self, key, address):
        return hmac.digest(self._salt, (key + '\0' + address).encode('ascii'), 'sha256')

    def claimed(self, key, address):
        # A peer tag alone never permits access. The owner must separately
        # grant a new random capability after this invitation is activated.
        self._peers[key] = self._peer(key, address)

    def forget(self, key):
        self._peers.pop(key, None)
        self._rights.pop(key, None)

    def clear(self):
        self._peers.clear()
        self._rights.clear()
        self._failures.clear()

    def sweep(self):
        owner = self.share.owner
        wall, mono = owner._clock(), owner._monotonic()
        if (not all(type(n) in (float, int) and math.isfinite(n) for n in (wall, mono))
                or self._last is not None and mono < self._last[1]):
            self._rights.clear()
            raise VpnError('denied')
        if self._last is not None:
            wall = max(wall, self._last[0] + (mono - self._last[1]))
        self._last = wall, mono
        for key, right in list(self._rights.items()):
            if wall >= right.expires or not self.share.accepts(key):
                self._rights.pop(key, None)
        return wall

    def _active(self, key):
        owner = self.share.owner
        _require(key in self._peers and self.share.accepts(key)
                 and not owner._closed and owner._permits_delivery()
                 and self.share._server is not None and owner._store is not None
                 and any(item.grant_id == key for item in owner._served.values()))
        self.share.settings.context()
        return owner._store._active_grant(key)['expires_at']

    def devices(self):
        now = self.sweep()
        devices = []
        for item in self.share.owner.status()['served']:
            grant = item['grant']
            key = grant['id']
            if key not in self._peers or not self.share.accepts(key):
                continue
            row = dict(id=key, expires_at=grant['expires_at'], permission=None)
            right = self._rights.get(key)
            if right:
                row['permission'] = dict(id=right.identifier, opened=right.opened, can_revoke=right.can_revoke,
                                         seconds=math.ceil(right.expires - now))
            devices.append(row)
        return devices

    def allow(self, key, can_revoke):
        _require(type(can_revoke) is bool)
        expiry = self._active(key)
        now = self.sweep()
        _require(now < expiry and key not in self._rights)
        ticket = secrets.token_urlsafe(32)
        right = _Permission(secrets.token_hex(16), _digest(b'ticket', ticket),
                            min(expiry, now + _TTL), can_revoke)
        self._rights[key] = right
        return dict(link=self.share.settings.origin + '/phone#' + ticket, permission=right.identifier,
                    seconds=math.ceil(right.expires - now))

    def cancel(self, key, identifier):
        right = self._rights.get(key)
        _require(type(identifier) is str and _PERMISSION.fullmatch(identifier)
                 and right is not None and hmac.compare_digest(right.identifier, identifier))
        del self._rights[key]

    def exchange(self, server, address, path, body):
        """One-time ticket then a rotating proof, always scoped by the server."""
        share, owner = self.share, self.share.owner
        with owner._lock:
            _require(share._server is server and server is not None and not share._stopping.is_set()
                     and share.settings.allows(address) and path in ROUTES and type(body) is dict)
            now = self.sweep()
            while self._failures and now - self._failures[0] >= vpn_subscription.FAIL_WINDOW:
                self._failures.popleft()
            _require(len(self._failures) < vpn_subscription.FAIL_LIMIT)
            try:
                opening = path == '/phone/open'
                revoking = path == '/phone/revoke'
                field = 'ticket' if opening else 'proof'
                _require(set(body) == ({field, 'confirm'} if revoking else {field}))
                supplied = _digest(b'ticket' if opening else b'proof', body[field])
                match = next(((k, r) for k, r in self._rights.items()
                              if r.opened != opening and hmac.compare_digest(supplied, r.verifier)), None)
                _require(match is not None)
                key, right = match
                _require(hmac.compare_digest(self._peers[key], self._peer(key, address)))
                if revoking:
                    _require(right.can_revoke and body['confirm'] is True)
            except VpnError:
                self._failures.append(now)
                raise

            expiry = self._active(key)
            traffic = None if revoking else _traffic(owner, key)
            # Database work can outlast the permission or a network transition.
            if not revoking:
                expiry = self._active(key)
            now = self.sweep()
            _require(self._rights.get(key) is right and now < expiry and owner._permits_delivery())
            if revoking:
                self.forget(key)
                owner.revoke(key)
                share.revoke(key)
                owner.stop_idle_listener()
                return {'revoked': True}
            proof = secrets.token_urlsafe(32)
            right.verifier = _digest(b'proof', proof)
            right.opened = True
            return dict(proof=proof, seconds=math.ceil(right.expires - now), expires_at=int(expiry),
                        can_revoke=right.can_revoke, traffic=traffic)


def handler(app, payload):
    """Authenticated owner GUI only. Never register this on the sharing listener."""
    if type(payload) is not dict or type(payload.get('action')) is not str:
        raise VpnError('invalid_request')
    action = payload['action']
    keys = {'status': {'action'}, 'allow': {'action', 'id', 'confirm', 'revision', 'can_revoke'},
            'cancel': {'action', 'id', 'confirm', 'permission'}}
    if set(payload) != keys.get(action):
        raise VpnError('invalid_request')
    preview = getattr(app, 'vpn_preview', None)
    if preview is None or not preview.lock.acquire(blocking=False):
        raise VpnError('unavailable')
    try:
        share = preview.share
        with share.owner._lock:
            _require(not preview.closed and not share._stopping.is_set())
            if action == 'status':
                return dict(devices=share.phone.devices(), revision=preview.delivery.state()['revision'])
            if payload['confirm'] is not True:
                raise VpnError('confirmation_required')
            key = vpn_grants._grant_id(payload['id'])
            if action == 'cancel':
                share.phone.cancel(key, payload['permission'])
                return {'cancelled': True}
            _require(preview.delivery.matches_revision(payload['revision']))
            reply = share.phone.allow(key, payload['can_revoke'])
            if not preview.delivery.matches_revision(payload['revision']):
                share.phone.cancel(key, reply['permission'])
                raise VpnError('preview_expired')
            return reply
    except VpnError:
        raise
    except Exception:
        raise VpnError('unavailable') from None
    finally:
        preview.lock.release()
