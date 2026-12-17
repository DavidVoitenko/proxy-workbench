"""Approve an exact personal split TUN file, without altering the host or starting a VPN."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time

from . import browser_origin, proxytool, vpn_core, vpn_distribution
from .vpn_exits import VpnError
from .vpn_personal import _selection


def _measurement(pool, grant):
    current = pool._available({grant.key}).get(grant.key)
    if not current or current[0] != grant:
        raise VpnError('preview_expired')
    return current[1]['checked_at']


def _validate(profile, desk, exits):
    if desk.running or desk.sync.busy:
        raise VpnError('busy')
    try:
        # The loopback resolver used in the disposable guest is never accepted here.
        addresses = (profile.upstream_ip, *profile.targets)
        blocked = proxytool.load_local_denylist(desk.path.parent)
        if blocked.error or any(blocked.match(f'https://{browser_origin.public_ipv4(ip)}:443') for ip in addresses):
            raise ValueError
        server = browser_origin.public_ipv4(exits[0].entry.endpoint.host)
        if server == profile.upstream_ip:
            raise ValueError
    except (ValueError, UnicodeError):
        raise VpnError('invalid_tun_dns') from None


def export(preview, pool, body):
    """Only save returns file contents. A review expires on use, relock or network change."""
    pending, preview._split_review = preview._split_review, None
    fields = {'action', 'selection', 'confirm', 'step', 'dns_ip', 'upstream_ip', 'targets'}
    step = body.get('step')
    if step == 'save':
        fields.update(('token', 'confirm_routes', 'confirm_credentials'))
    if (step not in ('review', 'save') or set(body) != fields or type(body['targets']) is not list
            or len(_selection(body['selection'])) != 1):
        raise VpnError('invalid_request')
    if body['confirm'] is not True:
        raise VpnError('confirmation_required')
    if step == 'save':
        token = body['token']
        if (pending is None or type(token) is not str or len(token) != 64 or not token.isascii()
                or not hmac.compare_digest(token, pending[2]) or time.monotonic() >= pending[0]):
            raise VpnError('preview_expired')
        if body['confirm_routes'] is not True:
            raise VpnError('confirmation_required')
    profile = vpn_core.TunDns(body['upstream_ip'], body['dns_ip'], tuple(body['targets']))
    desk = preview.desk
    location = desk.path.parent
    try:
        with desk.lock:
            pool.approve(body['selection'], confirm=True)
            exits = tuple(pool.resolve())
            _validate(profile, desk, exits)
            grant, = pool._approved
            stamp = _measurement(pool, grant)
            content = vpn_core.split_document(exits, profile).to_bytes()
        path, pin, version = vpn_distribution.resolve_pinned(location)
        auth = exits[0].entry.username is not None
        context = [grant.key, grant.connection, grant.identity.hex(), stamp, pin, version,
                   preview.delivery.state()['revision']]
        key = secrets.token_bytes(32) if step == 'review' else pending[1]
        proof = hmac.new(key, json.dumps(context).encode() + b'\0' + content, 'sha256').hexdigest()
        if step == 'review':
            check = vpn_core.Mihomo(path, pin, expected_version=version)
            if check.check(exits, tun_dns=profile, split_file=True) is not vpn_core.CheckStatus.OK:
                raise VpnError('invalid_profile')
        elif not hmac.compare_digest(proof, token) or time.monotonic() >= pending[0]:
            raise VpnError('preview_expired')
        elif body['confirm_credentials'] is not auth:
            raise VpnError('confirmation_required')
        with desk.lock:
            if tuple(pool.resolve()) != exits or _measurement(pool, grant) != stamp:
                raise VpnError('preview_expired')
            _validate(profile, desk, exits)
            if step == 'review':
                preview._split_review = (time.monotonic() + 120, key, proof)
                return dict(token=proof, credentials=auth, expires_in=120)
            if time.monotonic() >= pending[0]:
                raise VpnError('preview_expired')
            return dict(filename='personal-split-tun.yaml', content=content.decode('utf-8'))
    finally:
        pool.revoke()
