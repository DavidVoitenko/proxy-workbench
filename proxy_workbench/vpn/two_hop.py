"""One reviewed route through two personal TLS proxies to a checked HTTPS service."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from proxy_workbench.base import browser_origin
from proxy_workbench.proxies.checks import engine as proxytool
from . import core as vpn_core, sensitive as vpn_sensitive
from .clients import devices as vpn_devices
from .exits import VpnError
from .personal import _selection


def _check_service(pool, host):
    """Match both latest approvals to the same origin. Do not query DNS."""
    try:
        if (vpn_sensitive._name(host) != host or vpn_sensitive.matches(host)
                or proxytool._is_blocked_source_hostname(host)):
            raise ValueError
        blocked = proxytool.load_local_denylist(pool._desk.path.parent)
        if blocked.error or blocked.match(f'https://{host}:443'):
            raise ValueError
    except (ValueError, UnicodeError):
        raise VpnError('two_hop_service') from None
    available = pool._available({item.key for item in pool._approved})
    stamps = []
    for grant in pool._approved:
        pair = available.get(grant.key)
        if not pair or pair[0] != grant:
            raise VpnError('approval_expired')
        item = pair[1]
        sites = item['history'].get('sites') or []
        if (not sites or sites[0].get('checked_at') != item['checked_at']
                or sites[0].get('status') != 'passed' or sites[0].get('origin') != 'https://' + host
                or len(sites) > 1 and sites[1].get('checked_at') == item['checked_at']):
            raise VpnError('two_hop_service')
        stamps.append([grant.identity.hex(), grant.connection, item['checked_at'], sites[0]['profile_id']])
    return stamps


def _render(exits, host):
    first, last = vpn_devices._selection(exits)
    for item in (first, last):
        if item.entry.endpoint.scheme != 'https':
            raise VpnError('invalid_selection')
        try:
            browser_origin.public_ipv4(item.entry.endpoint.host)
        except ValueError:
            raise VpnError('invalid_selection') from None
    if first.entry.endpoint.host == last.entry.endpoint.host:
        raise VpnError('invalid_selection')
    # _proxies sorts by tag. Render individually to preserve the reviewed order.
    entry, = vpn_core._proxies([first])
    exit_, = vpn_core._proxies([last])
    exit_['dialer-proxy'] = entry['name']
    return vpn_core._encode({
        'mode': 'rule', 'allow-lan': False, 'ipv6': False, 'log-level': 'silent',
        'tun': {'enable': False}, 'dns': {'enable': False}, 'geo-auto-update': False,
        'proxies': [entry, exit_],
        'rules': ['NETWORK,UDP,REJECT', 'IP-CIDR6,::/0,REJECT,no-resolve',
                  f"AND,((NETWORK,TCP),(DOMAIN,{host}),(DST-PORT,443)),{exit_['name']}",
                  'MATCH,REJECT'],
    }).to_bytes()


def export(preview, pool, body):
    """Review is single-use, session-bound, and carries no profile or vault data."""
    pending, preview._pair_review = preview._pair_review, None
    fields = {'action', 'step', 'confirm', 'selection', 'host'}
    step = body.get('step')
    if step == 'save':
        fields.update(('token', 'confirm_service', 'confirm_credentials'))
    if step not in ('review', 'save') or set(body) != fields:
        raise VpnError('invalid_request')
    if body['confirm'] is not True:
        raise VpnError('confirmation_required')
    if len(_selection(body['selection'])) != 2:
        raise VpnError('invalid_selection')
    if step == 'save':
        token = body['token']
        if (pending is None or type(token) is not str or not token.isascii() or len(token) != 64
                or not hmac.compare_digest(token, pending[2]) or time.monotonic() >= pending[0]):
            raise VpnError('preview_expired')
        if body['confirm_service'] is not True:
            raise VpnError('confirmation_required')
    desk = preview.desk
    host = body['host']
    with desk.lock:
        if desk.running or desk.sync.busy:
            raise VpnError('busy')
        try:
            approved = pool.approve(body['selection'], confirm=True)
            stamps = _check_service(pool, host)
            exits = tuple(pool.resolve())
            data = _render(exits, host)
            has_auth = any(item.entry.username is not None for item in exits)
            if (tuple(pool.resolve()) != exits or _check_service(pool, host) != stamps
                    or desk.running or desk.sync.busy):
                raise VpnError('preview_expired')
            context = [approved, stamps, host, preview.delivery.state()['revision']]
            key = secrets.token_bytes(32) if step == 'review' else pending[1]
            proof = hmac.new(key, json.dumps(context, sort_keys=True).encode() + b'\0' + data, 'sha256').hexdigest()
            if step == 'review':
                preview._pair_review = (time.monotonic() + 120, key, proof)
                return dict(token=proof, credentials=has_auth, expires_in=120)
            if not hmac.compare_digest(proof, token) or time.monotonic() >= pending[0]:
                raise VpnError('preview_expired')
            if body['confirm_credentials'] is not has_auth:
                raise VpnError('confirmation_required')
            return dict(filename='private-route.yaml', content=data.decode('utf-8'))
        finally:
            pool.revoke()
