"""One reviewed application and HTTPS origin on one checked personal access."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import time

from . import (device_policy_review, integrity, personal, personal_history, proxytool, route_policy,
               vpn_core, vpn_devices, vpn_distribution, vpn_policy, vpn_trust, vpn_trust_panel)
from .vpn_exits import VpnError
from .vpn_personal import _selection


_MAX_PROFILE = 16 << 10
_RULE = re.compile(r'AND,\(\(NETWORK,TCP\),\(PROCESS-NAME,([a-z0-9_-]+)\),'
                   r'\(DOMAIN,([a-z0-9.-]+)\),\(DST-PORT,443\)\),(exit-[0-9a-f]{64})')
_FLAGS = {'mode': 'rule', 'find-process-mode': 'always', 'allow-lan': False, 'ipv6': False,
          'log-level': 'silent', 'geo-auto-update': False, 'tun': {'enable': False}, 'dns': {'enable': False}}


def _render(exit_, app, host):
    """No passwords, default group, controller, direct rule or second exit."""
    proxy, = vpn_core._proxies([exit_], include_credentials=False)
    return vpn_core._encode(dict(_FLAGS, proxies=[proxy], rules=[
        'NETWORK,UDP,REJECT',
        f'AND,((NETWORK,TCP),(PROCESS-NAME,{app}),(DOMAIN,{host}),(DST-PORT,443)),exit-{exit_.id}',
        'MATCH,REJECT',
    ])).to_bytes()


def _inspect(data, policy):
    """Check closed syntax, static policy and exit tag. A local file cannot prove ownership."""
    try:
        if type(data) is not bytes or len(data) > _MAX_PROFILE:
            raise ValueError
        doc = json.loads(data.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if type(doc) is not dict:
            raise ValueError
        rules, proxies = doc.pop('rules'), doc.pop('proxies')
        if (json.dumps(doc, sort_keys=True) != json.dumps(_FLAGS, sort_keys=True)
                or type(rules) is not list or len(rules) != 3 or rules[0] != 'NETWORK,UDP,REJECT'
                or rules[2] != 'MATCH,REJECT'):
            raise ValueError
        app, host, tag = _RULE.fullmatch(rules[1]).groups()
        if device_policy_review._members(proxies, clash=True) != [tag]:
            raise ValueError
        proxy, = proxies
        if ('username' in proxy or proxy.get('tls') is not True
                or not vpn_policy._public(ipaddress.IPv4Address(proxy['server']))
                or policy._context(app, tag[5:]) or route_policy._host(host) != host
                or policy.explain('https://' + host, app=app)['profile_restriction']):
            raise ValueError
        return app, host, proxy
    except (ValueError, KeyError, AttributeError, TypeError, RecursionError, personal.PersonalError):
        raise VpnError('invalid_profile') from None


def render_lab_config(policy, path, bindings, *, sha256, app, target, exit, revision,
                      check, confirm=False, confirm_credentials=False):
    """Prepare a pinned Desktop download for a trusted, isolated HTTPS application.

    Neither the file nor its hash grants access. The caller supplies independent,
    current authority and shuts down the core on expiry, revocation or any change.
    No process launch, network access, DNS answer binding or system integration.
    """
    if confirm is not True or type(confirm_credentials) is not bool:
        raise VpnError('confirmation_required')
    if type(policy) is not vpn_policy.Policy:
        raise VpnError('invalid_policy')
    if type(bindings) is not vpn_core.Bindings:
        raise VpnError('invalid_ports')
    started, created = time.monotonic(), time.time()
    if type(target) is not str or policy.explain(target, app=app)['profile_restriction']:
        raise VpnError('profile_denied')
    try:
        profile = personal_history.profile_id(target)
    except ValueError:
        raise VpnError('invalid_target') from None
    error = policy._verified(app, exit, revision, check, created, profile)
    if error:
        raise VpnError(error)
    if exit.entry.endpoint.scheme != 'https':
        raise VpnError('unsupported_exit')
    if exit.entry.username is not None and not confirm_credentials:
        raise VpnError('confirmation_required')
    try:
        with vpn_distribution._read(vpn_distribution._local(path)) as (stream, info):
            if not 0 < info.st_size <= _MAX_PROFILE:
                raise VpnError('invalid_profile')
            data = stream.read(info.st_size + 1)
    except (OSError, ValueError, TypeError):
        raise VpnError('invalid_file') from None
    if (len(data) != info.st_size or type(sha256) is not str or not re.fullmatch('[a-fA-F0-9]{64}', sha256)
            or hashlib.sha256(data).hexdigest() != sha256.lower()):
        raise VpnError('profile_mismatch')
    # The tag alone cannot prove the exported server or port. Demand the exact
    # canonical projection of independently approved inputs, even with a new hash.
    expected = _render(exit, app, route_policy._target(target))
    if data != expected:
        raise VpnError('profile_mismatch')
    _inspect(expected, policy)
    runtime = json.loads(expected)
    runtime.update({'port': bindings.mixed_port, 'bind-address': '127.0.0.1',
                    'authentication': ['workbench:' + bindings.password],
                    'proxies': vpn_core._proxies([exit], include_credentials=confirm_credentials)})
    config = vpn_policy.LabConfig(vpn_core._encode(runtime), created, started, vpn_policy._expiry(check))
    config._ensure_current()
    return config


def simulate(policy, path, app, target, transport):
    """Exercise both availability states, without treating a file as an approved exit."""
    try:
        data = integrity._read_stable(path, _MAX_PROFILE)
    except integrity.IntegrityError:
        raise VpnError('invalid_file') from None
    process, site, _ = _inspect(data, policy)
    try:
        host = route_policy._target(target)
        _, port = vpn_trust.endpoint(target)
    except ValueError:
        raise VpnError('invalid_target') from None
    matched = (app, host, port, transport) == (process, site, 443, 'tcp')
    return dict(rule_matches=matched, when_available='own' if matched else 'block',
                when_unavailable=vpn_trust.when_unavailable(), ownership_verified=False)


def _screen(batch, number):
    # Reproduce the displayed calculation from the exact raw inputs. A saved
    # row or a client-supplied "passed" field never substitutes for the files.
    if (type(batch) is not dict or type(batch.get('review')) is not str
            or type(number) is not int or number < 1):
        raise VpnError('invalid_request')
    window = {}
    report = vpn_trust_panel.handler(None, batch, profile_window=window)
    if (report['comparison']['expired'] or report['profile_restriction']
            or number > len(report['exits'])
            or report['exits'][number - 1]['classes']['own']['next_check'] != 'review'):
        raise VpnError('profile_denied')
    # Only the internal calculation knows the validated IDs in input order.
    return window, report['review']['inputs']


def _snapshot(pool, target, host):
    grant, = pool._approved
    pair = pool._available({grant.key}).get(grant.key)
    if not pair or pair[0] != grant:
        raise VpnError('approval_expired')
    item = pair[1]
    stamp = item['checked_at']
    history = item['history']
    sites = history.get('sites') or []
    denied = proxytool.load_local_denylist(pool._desk.path.parent)
    if (not item['proxy'].startswith('https://') or history.get('last_ok') != stamp
            or not sites or sites[0].get('checked_at') != stamp or sites[0].get('status') != 'passed'
            or sites[0].get('origin') != 'https://' + host
            or sites[0].get('profile_id') != personal_history.profile_id(target)
            or len(sites) > 1 and sites[1].get('checked_at') == stamp
            or not 0 <= pool._clock() - stamp < vpn_policy.MAX_CHECK_AGE
            or denied.error or denied.match('https://' + host + ':443')):
        raise VpnError('profile_check')
    return [grant.identity.hex(), grant.connection, stamp, sites[0]['profile_id']]


def export(preview, pool, body):
    """Review once, then require a fresh, explicit confirmation of this exact file."""
    pending, preview._policy_review = preview._policy_review, None
    fields = {'action', 'selection', 'confirm', 'step', 'batch', 'number'}
    save = body.get('step') == 'save'
    if save:
        fields.update(('token', 'confirm_file'))
    if body.get('step') not in ('review', 'save') or set(body) != fields:
        raise VpnError('invalid_request')
    if body['confirm'] is not True or save and body['confirm_file'] is not True:
        raise VpnError('confirmation_required')
    if len(_selection(body['selection'])) != 1:
        raise VpnError('invalid_selection')
    if save:
        token = body['token']
        if (not pending or type(token) is not str or not re.fullmatch('[a-f0-9]{64}', token)
                or not hmac.compare_digest(token, pending[2]) or time.monotonic() >= pending[0]):
            raise VpnError('preview_expired')
    batch, number = body['batch'], body['number']
    window, inputs = _screen(batch, number)
    policy, identity = window['policy'], window['ids'][number - 1]
    app, target = batch['app'], batch['target']
    host = route_policy._target(target)
    desk = preview.desk
    with desk.lock:
        if desk.running or desk.sync.busy:
            raise VpnError('busy')
        try:
            approved = pool.approve(body['selection'], confirm=True)
            stamp = _snapshot(pool, target, host)
            exit_, = vpn_devices._approved(pool.resolve())
            if (exit_.id != identity or policy._context(app, identity)
                    or exit_.entry.endpoint.scheme != 'https'):
                raise VpnError('profile_check')
            data = _render(exit_, app, host)
            endpoint = exit_.entry.endpoint
            expected = {'name': 'exit-' + identity, 'type': 'http', 'server': endpoint.host,
                        'port': endpoint.port, 'tls': True, 'skip-cert-verify': False}
            if _inspect(data, policy) != (app, host, expected):
                raise VpnError('invalid_profile')
            if (pool.resolve() != [exit_] or _snapshot(pool, target, host) != stamp
                    or desk.running or desk.sync.busy):
                raise VpnError('preview_expired')
            context = [approved, stamp, inputs, number, batch['review'], preview.delivery.state()['revision']]
            key = pending[1] if save else secrets.token_bytes(32)
            proof = hmac.new(key, json.dumps(context, sort_keys=True).encode() + b'\0' + data, 'sha256').hexdigest()
            if not window['checked_at'] <= time.time() < window['expires_at']:
                raise VpnError('preview_expired')
            if not save:
                preview._policy_review = (time.monotonic() + 120, key, proof)
                return dict(token=proof, expires_in=120)
            if not hmac.compare_digest(proof, token) or time.monotonic() >= pending[0]:
                raise VpnError('preview_expired')
            return dict(filename='personal-destination.yaml', content=data.decode('utf-8'))
        finally:
            pool.revoke()
