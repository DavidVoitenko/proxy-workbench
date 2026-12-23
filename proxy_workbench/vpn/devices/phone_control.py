"""Short-lived, one-grant permissions on an already approved HTTPS listener.

The desktop handler and recipient exchange both use the subscription owner's
lock. Only the authenticated desktop can create a permission or select an ID.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
import hashlib
import hmac
import math
import re
import secrets

from ..sharing import usage as device_usage, grants as vpn_grants, server as vpn_subscription
from . import phone_control_port
from ..exits import VpnError
from ..personal import observed_country


_TTL = 300
_PROOF = re.compile('[A-Za-z0-9_-]{43}')
_PERMISSION = re.compile('[a-f0-9]{32}')
_POWER_ACTIONS = frozenset(('/phone/start', '/phone/stop'))
_PORT_ACTIONS = frozenset(('/phone/pause', '/phone/resume')) | _POWER_ACTIONS
ROUTES = frozenset(('/phone/open', '/phone/status', '/phone/revoke', '/phone/country')) | _PORT_ACTIONS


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
    can_power: bool = False
    opened: bool = False
    binding: str | None = None
    country_binding: str | None = None


def _bound_listener(desk, key):
    """Caller holds the desk lock. Never resolve a port supplied by a phone."""
    from proxy_workbench.proxies.own.gateway import PersonalListener
    from proxy_workbench.gateway.listener_usage import ListenerUsage

    listener = getattr(desk, 'listener', None)
    usage = getattr(desk, '_listener_usage', None)
    if (not isinstance(listener, PersonalListener) or not isinstance(usage, ListenerUsage)
            or desk.closed or listener._closed or listener.phone_binding is None
            or listener.listen_host != '127.0.0.1' or listener.lan or listener.token
            or not listener.thread.is_alive() or phone_control_port.state(listener) is None
            or listener.gateway.shutting_down or listener.gateway.traffic_budget is None
            or not usage.controls_port(key, listener.gateway._grant_guard)):
        return None
    return listener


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
        self._rights.pop(key, None)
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
            stale_port = False
            if right.binding is not None:
                # This fast rejection never grants access. The actual operation
                # reacquires the desk lock and checks the full meter binding.
                runner = getattr(owner._desk, 'listener', None)
                stale_port = (getattr(runner, 'phone_binding', None) != right.binding
                              or runner._closed or runner.revoked)
            if stale_port or wall >= right.expires or not self.share.accepts(key):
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

    def _port(self, key):
        desk = getattr(self.share.owner, '_desk', None)
        if not getattr(desk, 'listener', None) or not desk.lock.acquire(blocking=False):
            return None
        try:
            listener = _bound_listener(desk, key)
            if listener is not None:
                state = phone_control_port.state(listener)
                if state is None:
                    return None
                budget = listener.gateway.traffic_budget
                session = budget.snapshot() if listener._device_only else budget.session_snapshot()
                if session is None:
                    return None
                return dict(binding=listener.phone_binding, paused=state == 'paused', state=state,
                            remaining=session['remaining_bytes'], exhausted=budget.exhausted)
        finally:
            desk.lock.release()
        return None

    def _set_port(self, key, binding, action, *, right=None):
        owner = self.share.owner
        desk = owner._desk
        _require(type(binding) is str and _PERMISSION.fullmatch(binding))
        _require(action in _PORT_ACTIONS)
        power = action in _POWER_ACTIONS
        if action in ('/phone/start', '/phone/resume'):
            usage = _traffic(owner, key)
            _require(usage is not None and usage['remaining'] > 0)
        expiry = self._active(key)
        now = self.sweep()
        if right is not None:
            _require(self._rights.get(key) is right and right.binding == binding
                     and right.can_power == power)
            expiry = min(expiry, right.expires)
        started = self._last[1]
        _require(now < expiry and desk.lock.acquire(blocking=False))
        try:
            listener = _bound_listener(desk, key)
            _require(listener is not None and hmac.compare_digest(listener.phone_binding, binding))

            def authorized():
                # This runs on the listener loop while the request holds the
                # owner and desk locks. Never re-enter those locks here.
                if self.share._stopping.is_set() or not owner._permits_delivery():
                    return False
                elapsed = owner._monotonic() - started
                return (0 <= elapsed < expiry - now and owner._clock() < expiry
                        and desk.listener is listener and listener.phone_binding == binding
                        and not listener.revoked)

            if power:
                _require(phone_control_port.set_power(listener, action == '/phone/start', authorized))
            else:
                _require(phone_control_port.state(listener) in ('running', 'paused'))
                _require(listener.set_phone_pause(action == '/phone/pause', authorized))
        finally:
            desk.lock.release()

    def _country(self, key, *, right=None, change=None):
        """Under the owner lock. Only the server translates codes to grant positions."""
        owner = self.share.owner
        served = next((item for item in owner._served.values() if item.grant_id == key), None)
        _require(served is not None and key in owner._https_only and served.country_plan is None
                 and served.kind in vpn_subscription.REFRESH_KINDS)
        current = served.refresh
        base = current.original or current
        desk = owner._desk
        _require(len(base.positions) > 1 and desk.lock.acquire(blocking=False))
        try:
            _require(not desk.running and not desk.sync.busy)
            keys = tuple(served.identities)

            def countries(members):
                now = owner._clock()
                return {n: observed_country(members[keys[n - 1]][1], now=now) for n in base.positions}

            grant, members = owner._checked_group(served)
            codes = countries(members)
            choices = sorted(set(codes.values()) - {None})
            _require(len(choices) > 1 or current.country is not None)

            def binding(refresh):
                # Bind confirmation to the precise exit-to-country mapping,
                # even if a swap left the displayed country list unchanged.
                scope = (key, grant['expires_at'], refresh.revision, tuple(codes.items()))
                return hmac.digest(self._salt, repr(scope).encode('ascii'), 'sha256').hex()

            if right is not None:
                _require(hmac.compare_digest(right.country_binding, binding(current)))
            if change is not None:
                code = change['country']
                _require(code is None or type(code) is str and code in choices)
                _require(code != current.country)
                if code is None:
                    proposed = replace(base, revision=current.revision + 1)
                else:
                    positions = tuple(n for n, country in codes.items() if country == code)
                    proposed = vpn_subscription.Refresh(positions, min(base.limit, len(positions)),
                                                        base.hours, current.revision + 1, code, base)
                proposed.select(owner._pool, owner._store._public(grant, owner._clock())['selection'])
                # Ranking can take time. Recheck the grant and permission before
                # committing, while the desk still protects the observations.
                active, latest = owner._checked_group(served)
                _require(countries(latest) == codes)
                now = self.sweep()
                _require(active['expires_at'] == grant['expires_at'] and now < active['expires_at']
                         and owner._permits_delivery() and self._rights.get(key) is right
                         and served.refresh is current)
                served.refresh = current = proposed
                served.sealed = None
                right.country_binding = binding(current)
            return {'selected': current.country, 'available': choices, 'binding': binding(current)}
        finally:
            desk.lock.release()

    def devices(self):
        now = self.sweep()
        devices = []
        for item in self.share.owner.status()['served']:
            grant = item['grant']
            key = grant['id']
            if key not in self._peers or not self.share.accepts(key):
                continue
            row = dict(id=key, expires_at=grant['expires_at'], permission=None, port_control=self._port(key))
            try:
                row['country_control'] = self._country(key)
            except VpnError:
                row['country_control'] = None
            right = self._rights.get(key)
            if right:
                row['permission'] = dict(id=right.identifier, opened=right.opened, can_revoke=right.can_revoke,
                                         can_pause=right.binding is not None and not right.can_power,
                                         can_power=right.can_power, can_country=right.country_binding is not None,
                                         seconds=math.ceil(right.expires - now))
            devices.append(row)
        return devices

    def allow(self, key, can_revoke, *, binding=None, country_binding=None, can_power=False):
        _require(type(can_revoke) is bool and type(can_power) is bool and (not can_power or binding is not None))
        if country_binding is not None:
            _require(not can_revoke and binding is None and type(country_binding) is str
                     and re.fullmatch('[a-f0-9]{64}', country_binding)
                     and hmac.compare_digest(country_binding, self._country(key)['binding']))
        if binding is not None:
            port = self._port(key)
            _require(not can_revoke and port is not None and type(binding) is str
                     and _PERMISSION.fullmatch(binding) and hmac.compare_digest(binding, port['binding'])
                     and port['state'] in (('running', 'stopped') if can_power else ('running', 'paused')))
        expiry = self._active(key)
        now = self.sweep()
        _require(now < expiry and key not in self._rights)
        ticket = secrets.token_urlsafe(32)
        right = _Permission(secrets.token_hex(16), _digest(b'ticket', ticket),
                            min(expiry, now + _TTL), can_revoke, binding=binding,
                            country_binding=country_binding, can_power=can_power)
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
                controlling = path in _PORT_ACTIONS
                field = 'ticket' if opening else 'proof'
                choosing = path == '/phone/country'
                fields = {field, 'confirm'} if revoking or controlling or choosing else {field}
                if choosing:
                    fields.add('country')
                _require(set(body) == fields)
                supplied = _digest(b'ticket' if opening else b'proof', body[field])
                match = next(((k, r) for k, r in self._rights.items()
                              if r.opened != opening and hmac.compare_digest(supplied, r.verifier)), None)
                _require(match is not None)
                key, right = match
                _require(hmac.compare_digest(self._peers[key], self._peer(key, address)))
                if revoking:
                    _require(right.can_revoke and body['confirm'] is True)
                if choosing:
                    _require(right.country_binding is not None and body['confirm'] is True)
                if controlling:
                    _require(right.binding is not None and right.can_power == (path in _POWER_ACTIONS)
                             and body['confirm'] is True)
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
            port_paused = power = None
            if right.binding is not None:
                if controlling:
                    # A lost acknowledgement must not replay a state change.
                    right.verifier = b''
                    self._set_port(key, right.binding, path, right=right)
                port = self._port(key)
                _require(port is not None and port['binding'] == right.binding)
                if right.can_power:
                    _require(port['state'] in ('running', 'stopped'))
                    power = {field: port[field] for field in ('state', 'remaining', 'exhausted')}
                else:
                    _require(port['state'] in ('running', 'paused'))
                    port_paused = port['paused']
                now = self.sweep()
                _require(self._rights.get(key) is right and now < expiry and owner._permits_delivery())
            country = None
            if right.country_binding is not None:
                if choosing:
                    right.verifier = b''
                control = self._country(key, right=right, change=body if choosing else None)
                country = {'selected': control['selected'], 'available': control['available']}
                now = self.sweep()
                _require(self._rights.get(key) is right and now < expiry and owner._permits_delivery())
            proof = secrets.token_urlsafe(32)
            right.verifier = _digest(b'proof', proof)
            right.opened = True
            return dict(proof=proof, seconds=math.ceil(right.expires - now), expires_at=int(expiry),
                        can_revoke=right.can_revoke, traffic=traffic, port_paused=port_paused, power=power, country=country)


def handler(app, payload):
    """Authenticated owner GUI only. Never register this on the sharing listener."""
    if type(payload) is not dict or type(payload.get('action')) is not str:
        raise VpnError('invalid_request')
    action = payload['action']
    keys = {'status': {'action'}, 'allow': {'action', 'id', 'confirm', 'revision', 'can_revoke'},
            'allow-country': {'action', 'id', 'confirm', 'revision', 'binding'},
            'allow-port': {'action', 'id', 'confirm', 'revision', 'binding'},
            'allow-power': {'action', 'id', 'confirm', 'revision', 'binding'},
            'start-port': {'action', 'id', 'confirm', 'revision', 'binding'},
            'resume-port': {'action', 'id', 'confirm', 'revision', 'binding'},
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
            if action == 'start-port':
                share.phone._set_port(key, payload['binding'], '/phone/start')
                return {'started': True}
            if action == 'resume-port':
                share.phone._set_port(key, payload['binding'], '/phone/resume')
                return {'resumed': True}
            if action == 'allow-country':
                _require(type(payload['binding']) is str)
                reply = share.phone.allow(key, False, country_binding=payload['binding'])
            elif action in ('allow-port', 'allow-power'):
                _require(type(payload['binding']) is str)
                reply = share.phone.allow(key, False, binding=payload['binding'], can_power=action == 'allow-power')
            else:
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
