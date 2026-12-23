"""Approve one exact split or default-route TUN file, without altering the host or starting a VPN."""
from __future__ import annotations

import hmac
import json
import secrets
import time

from proxy_workbench.base import browser_origin
from proxy_workbench.proxies.checks import engine as proxytool
from .. import core as vpn_core, distribution as vpn_distribution
from ..exits import VpnError
from ..personal import _selection, observed_ipv6


def _measurement(pool, grant, *, ipv6_tcp=False):
    current = pool._available({grant.key}).get(grant.key)
    if not current or current[0] != grant:
        raise VpnError('preview_expired')
    if ipv6_tcp:
        profile = observed_ipv6(current[1], now=pool._clock())
        if not profile:
            raise VpnError('preview_expired')
        return current[1]['checked_at'], profile
    return current[1]['checked_at']


def _validate(upstream_ip, targets, desk, exits):
    if desk.running or desk.sync.busy:
        raise VpnError('busy')
    try:
        # The loopback resolver used in the disposable guest is never accepted here.
        addresses = (upstream_ip, *targets)
        blocked = proxytool.load_local_denylist(desk.path.parent)
        if blocked.error or any(blocked.match(f'https://{browser_origin.public_ipv4(ip)}:443') for ip in addresses):
            raise ValueError
        server = browser_origin.public_ipv4(exits[0].entry.endpoint.host)
        if server == upstream_ip:
            raise ValueError
    except (ValueError, UnicodeError):
        raise VpnError('invalid_tun_dns') from None


def export(preview, pool, body):
    """Only save returns file contents. A review expires on use, relock or network change."""
    pending, preview._split_review = preview._split_review, None
    default = body.get('action') == 'default-tun-export'
    fields = {'action', 'selection', 'confirm', 'step', 'upstream_ip'}
    target = body.get('target', 'linux')
    if target not in ('linux', 'macos', 'windows'):
        raise VpnError('invalid_request')
    if 'target' in body:
        fields.add('target')
    ipv6_tcp = 'ipv6_tcp' in body
    if ipv6_tcp:
        if not default or body['ipv6_tcp'] is not True:
            raise VpnError('invalid_request')
        fields.add('ipv6_tcp')
    if not default:
        fields.update(('dns_ip', 'targets'))
    step = body.get('step')
    if step == 'save':
        fields.update(('token', 'confirm_default_route' if default else 'confirm_routes', 'confirm_credentials'))
        if ipv6_tcp:
            fields.add('confirm_ipv6')
    if (step not in ('review', 'save') or set(body) != fields
            or (not default and type(body['targets']) is not list)
            or len(_selection(body['selection'])) != 1):
        raise VpnError('invalid_request')
    if body['confirm'] is not True:
        raise VpnError('confirmation_required')
    if step == 'save':
        token = body['token']
        if (pending is None or type(token) is not str or len(token) != 64 or not token.isascii()
                or not hmac.compare_digest(token, pending[2]) or time.monotonic() >= pending[0]):
            raise VpnError('preview_expired')
        if body['confirm_default_route' if default else 'confirm_routes'] is not True:
            raise VpnError('confirmation_required')
        if ipv6_tcp and body['confirm_ipv6'] is not True:
            raise VpnError('confirmation_required')
    upstream = body['upstream_ip']
    targets = () if default else tuple(body['targets'])
    if default:
        options = dict(default_resolver=upstream)
        if ipv6_tcp:
            options['ipv6_tcp'] = True
        filename = 'personal-default-tun.yaml'
    else:
        profile = vpn_core.TunDns(upstream, body['dns_ip'], targets)
        options = dict(tun_dns=profile, split_file=True)
        filename = 'personal-split-tun.yaml'
    if target != 'linux':
        options['target'] = target
        filename = target + '-' + filename
    desk = preview.desk
    location = desk.path.parent
    try:
        with desk.lock:
            pool.approve(body['selection'], confirm=True)
            exits = tuple(pool.resolve())
            _validate(upstream, targets, desk, exits)
            grant, = pool._approved
            stamp = _measurement(pool, grant, ipv6_tcp=ipv6_tcp)
            checked = (exits[0].confirmed(ipv6=True),) if ipv6_tcp else exits
            document = (vpn_core.default_route_document(checked, upstream, target=target, ipv6_tcp=ipv6_tcp) if default
                        else vpn_core.split_document(exits, profile, target=target))
            content = document.to_bytes()
        path, pin, version = vpn_distribution.resolve_pinned(location)
        auth = exits[0].entry.username is not None
        context = [body['action'], target, grant.key, grant.connection, grant.identity.hex(), stamp, pin, version,
                   preview.delivery.state()['revision']]
        key = secrets.token_bytes(32) if step == 'review' else pending[1]
        proof = hmac.new(key, json.dumps(context).encode() + b'\0' + content, 'sha256').hexdigest()
        if step == 'review':
            check = vpn_core.Mihomo(path, pin, expected_version=version)
            if check.check(checked, **options) is not vpn_core.CheckStatus.OK:
                raise VpnError('invalid_profile')
        elif not hmac.compare_digest(proof, token) or time.monotonic() >= pending[0]:
            raise VpnError('preview_expired')
        elif body['confirm_credentials'] is not auth:
            raise VpnError('confirmation_required')
        with desk.lock:
            if tuple(pool.resolve()) != exits or _measurement(pool, grant, ipv6_tcp=ipv6_tcp) != stamp:
                raise VpnError('preview_expired')
            _validate(upstream, targets, desk, exits)
            if step == 'review':
                preview._split_review = (time.monotonic() + 120, key, proof)
                return dict(token=proof, credentials=auth, expires_in=120)
            if time.monotonic() >= pending[0]:
                raise VpnError('preview_expired')
            return dict(filename=filename, content=content.decode('utf-8'))
    finally:
        pool.revoke()
