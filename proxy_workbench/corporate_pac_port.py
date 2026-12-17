"""Desktop owner controls for a short-lived personal CONNECT listener."""
from __future__ import annotations

from contextlib import suppress
import hashlib
import json
import math
import re
import secrets
import threading
import time
from types import SimpleNamespace

from . import corporate_bundle, corporate_pac, corporate_pac_policy, personal, proxytool
from . import system_proxy_gateway, vpn_distribution
from .corporate_pac_gateway import PACGrant
from .proxybroker_serve import _fresh


def _stamp(path):
    path = corporate_bundle.local_path(path)
    directory = path.parent.lstat()
    vpn_distribution._safe(directory, directory=True)
    file = path.lstat()
    vpn_distribution._safe(file)
    return (directory.st_dev, directory.st_ino, file.st_dev, file.st_ino, file.st_mtime_ns, file.st_ctime_ns)


class _DesktopGrant(PACGrant):
    """The CLI accepts an explicit local path. Desktop pins a private file instance."""
    stamp = None

    def revoke(self):
        super().revoke()
        self.stop.set()

    def _read(self):
        try:
            before = _stamp(self.path)
            if self.stamp is not None and before != self.stamp:
                raise ValueError
            raw = super()._read()
            if before != _stamp(self.path):
                raise ValueError
            self.stamp = before
            return raw
        except (ValueError, OSError):
            raise corporate_pac.CorporatePACError('pac_changed') from None


def _account(item):
    return dict(id=item['id'], revision=item['revision'], proxy=item['proxy'])


def _eligible(item):
    if not _fresh(item):
        return False
    try:
        return corporate_pac_policy.approved_proxy(item['proxy']) == item['proxy']
    except ValueError:
        return False


def _guard(desk):
    guard = getattr(getattr(desk.listener, 'gateway', None), '_grant_guard', None)
    return guard if isinstance(guard, _DesktopGrant) else None


def _finish(desk, guard):
    guard.stop.set()
    with desk.lock:
        if _guard(desk) is guard:
            try:
                desk._close_listener()
            finally:
                desk._save_file()


def _watch(desk, guard, binding):
    # The listener itself enforces PAC and vault revocation during handshakes
    # and relays. Also check freshness, live policy and budgets as in the CLI.
    try:
        while not guard.stop.wait(min(1, guard.time_remaining())) and guard.time_remaining() > 0:
            binding.probe(binding.port)
    except Exception:
        pass
    finally:
        # A lost vault can also reject the final save. The desk already
        # discards that stale unlock and retains the durable reservation.
        with suppress(personal.PersonalError):
            _finish(desk, guard)


def _current(desk, guard):
    service = desk.listener.gateway
    return (service.pool.route_policy is guard and service.endpoint.canonical == guard.proxy
            and guard.verify_sync(service.access, service.vault))


def _status(desk):
    guard = _guard(desk)
    if guard is not None and guard.active:
        try:
            if _current(desk, guard):
                return dict(active=dict(listener=guard.binding, url=desk.listener.info()['url'],
                                        remaining=math.ceil(guard.time_remaining()), count=len(guard.hosts),
                                        direct_count=len(guard.direct),
                                        pac_sha256=guard.digest,
                                        account=dict(id=guard.account, proxy=guard.proxy, revision=guard.revision)))
        except Exception:
            pass
        guard.stop.set()
        return dict(ended=True)
    if desk.listener is not None or desk.running or desk.sync.busy:
        return dict(occupied=True)
    return dict(accounts=[_account(row) for row in desk._items() if _eligible(row)])


def _prepare(desk, body):
    start = body.get('action') == 'start'
    fields = {'action', 'ids', 'expected_accesses', 'confirm_sha256', 'confirm_owned_host', 'seconds'}
    if start:
        fields.update(('review', 'confirm', 'confirm_pac'))
    # A position is relative to the reviewed, ordered list of names. Sending
    # indices keeps even 64 full-length names within the Desktop request limit.
    direct_key = 'pac_confirm_direct_positions' if start else 'pac_direct_positions'
    if direct_key in body:
        fields.add(direct_key)
    positions = body.get(direct_key, [])
    pin = body.get('confirm_sha256')
    hosts = body.get('confirm_owned_host')
    if (body.get('action') not in ('preview', 'start') or set(body) != fields
            or type(body['ids']) is not list or len(body['ids']) != 1
            or type(pin) is not str or not re.fullmatch('[a-fA-F0-9]{64}', pin)
            or type(hosts) is not list or not 1 <= len(hosts) <= 64
            or any(type(name) is not str or not 1 <= len(name) <= 253 for name in hosts)
            or len(set(hosts)) != len(hosts)
            or type(positions) is not list or len(positions) > len(hosts)
            or (direct_key in body and not positions)
            or any(type(i) is not int or not 1 <= i <= len(hosts) for i in positions)
            or positions != sorted(set(positions))
            or type(body['seconds']) is not int or not 1 <= body['seconds'] <= 900):
        raise personal.PersonalError('invalid_request')
    if desk.listener is not None or desk.running or desk.sync.busy:
        raise personal.PersonalError('busy')
    review = getattr(desk, '_pac_review', None)
    desk._pac_review = None
    item, = desk._selected(body)
    if not _eligible(item):
        raise personal.PersonalError('check_first')
    vault = desk._file
    vault.require_current(vault.unlock_id)
    # An abandoned review must not keep the entered service names in the desk.
    inputs = (_account(item), pin.lower(), hosts, positions, body['seconds'])
    identity = (vault.unlock_id, hashlib.sha256(json.dumps(inputs).encode()).digest())
    if start and (body['confirm'] is not True or body['confirm_pac'] is not True
                  or not review or body['review'] != review[0] or identity != review[1]
                  or time.monotonic() >= review[2]):
        raise personal.PersonalError('confirmation_required')
    rules = proxytool.load_local_denylist(desk.path.parent)
    if rules.error or rules.invalid or rules.match(item['proxy']):
        raise personal.PersonalError('blocked')
    args = SimpleNamespace(pac=[desk.path.parent / 'corporate-pac' / 'proxy.pac'],
                           approved_proxy=[item['proxy']], confirm_sha256=[pin.lower()],
                           confirm_owned_host=hosts, seconds=body['seconds'],
                           confirm_direct_host=[hosts[i - 1] for i in positions])
    try:
        guard = _DesktopGrant(args, item, vault, threading.Event())
    except ValueError:
        raise personal.PersonalError('invalid_corporate_pac') from None
    if any(rules.match(f'https://{host}:443') for host in guard.direct):
        raise personal.PersonalError('blocked')
    guard.bind_rules(desk.path.parent, rules)
    plan = (guard.stamp, rules.digest, guard.rows)
    if not start:
        ticket = secrets.token_hex(16)
        desk._pac_review = (ticket, identity, time.monotonic() + 120, plan)
        return dict(review=ticket, account=_account(item), rows=guard.rows, pac_sha256=guard.digest,
                    upstream_pinned=True, applied=False)
    if plan != review[3] or time.monotonic() >= review[2]:
        raise personal.PersonalError('preview_expired')
    guard.binding = secrets.token_hex(16)
    return item, guard


def action(desk, body):
    if type(body) is not dict:
        raise personal.PersonalError('invalid_request')
    guard = None
    try:
        with desk.lock:
            if desk.closed:
                raise personal.PersonalError('unavailable')
            if body == {'action': 'status'}:
                return _status(desk)
            if body.get('action') == 'stop':
                active = _guard(desk)
                if (not active or set(body) != {'action', 'listener', 'confirm'}
                        or body['confirm'] is not True or body['listener'] != active.binding):
                    raise personal.PersonalError('confirmation_required')
                _finish(desk, active)
                return dict(stopped=True)
            result = _prepare(desk, body)
            if body['action'] == 'preview':
                return result
            item, guard = result
            desk._open_listener([item], body, pac_guard=guard)
            binding = system_proxy_gateway._Selection(SimpleNamespace(personal=desk), True)

        # The heartbeat takes the desk lock on a worker. Withhold the address
        # and deny all CONNECT requests until this exact instance is ready.
        binding.probe(binding.port)
        with desk.lock:
            if _guard(desk) is not guard or not _current(desk, guard):
                raise personal.PersonalError('unavailable')
            guard.active = True
            threading.Thread(target=_watch, args=(desk, guard, binding), name='personal-pac', daemon=True).start()
            return _status(desk)
    except Exception:
        if guard is not None:
            _finish(desk, guard)
        raise
