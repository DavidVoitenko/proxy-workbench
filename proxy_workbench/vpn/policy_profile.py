"""One reviewed application and HTTPS origin on one checked personal access."""
from __future__ import annotations

from datetime import date, datetime, timedelta
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import time

from .clients import policy_review as device_policy_review, devices as vpn_devices
from proxy_workbench.sites import integrity
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import route_policy
from . import (
    core as vpn_core, distribution as vpn_distribution, policy as vpn_policy, policy_profile_store as receipts,
    trust as vpn_trust, trust_panel as vpn_trust_panel,
)
from .exits import VpnError
from .personal import PersonalPool, _selection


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


def _inspect(data, policy, *, canonical=False):
    """Check closed syntax, static policy and exit tag. A local file cannot prove ownership."""
    try:
        if type(data) is not bytes or len(data) > _MAX_PROFILE:
            raise ValueError
        doc = json.loads(data.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        if type(doc) is not dict or (canonical and data != vpn_core._encode(doc).to_bytes()):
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


def _screen(batch, number, *, explain=False):
    # Reproduce the displayed calculation from the exact raw inputs. A saved
    # row or a client-supplied "passed" field never substitutes for the files.
    if (type(batch) is not dict or type(batch.get('review')) is not str
            or type(number) is not int or number < 1):
        raise VpnError('invalid_request')
    window = {}
    report = vpn_trust_panel.handler(None, batch, profile_window=window)
    problem = report['profile_restriction']
    if report['comparison']['expired']:
        problem = 'review_expired'
    elif number > len(report['exits']):
        problem = 'invalid_request'
    elif not problem:
        own = report['exits'][number - 1]['classes']['own']
        if own['next_check'] != 'review':
            problem = own['reasons'][0]
    if problem:
        raise VpnError(problem if explain else 'profile_denied')
    if explain:
        # Capture times in the input are integral seconds. Use the age from
        # this exact replay, never a timestamp supplied separately by the UI.
        age = report['exits'][number - 1]['latest_age_seconds']
        window['latest'] = int(window['checked_at']) - age
        window['reviewed'] = report['comparison']['checked_at_ms'] / 1000
    # Only the internal calculation knows the validated IDs in input order.
    return window, report['review']['inputs']


def _current(pool, key, target, host):
    pair = pool._available({key}).get(key)
    if not pair:
        raise VpnError('approval_expired')
    grant, item = pair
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
    return grant, item, [grant.identity.hex(), grant.connection, stamp, sites[0]['profile_id']]


def _snapshot(preview, pool, target, host, inputs):
    approved, = pool._approved
    grant, item, snapshot = _current(pool, approved.key, target, host)
    if grant != approved:
        raise VpnError('approval_expired')
    return snapshot, receipts.binding(preview, item, inputs)


def export(preview, pool, body):
    """Review once, then require a fresh, explicit confirmation of this exact file."""
    pending, preview._policy_review = preview._policy_review, None
    fields = {'action', 'selection', 'confirm', 'step', 'batch', 'number'}
    remember = body.get('remember', False)
    if 'remember' in body:
        fields.add('remember')
        if type(remember) is not bool:
            raise VpnError('invalid_request')
    save = body.get('step') == 'save'
    if save:
        fields.update(('token', 'confirm_file'))
    if body.get('step') not in ('review', 'save') or set(body) != fields:
        raise VpnError('invalid_request')
    if body['confirm'] is not True or save and body['confirm_file'] is not True:
        raise VpnError('confirmation_required')
    keys = _selection(body['selection'])
    if len(keys) != 1 or remember and keys[0][2] == 'session':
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
        if not preview.delivery.permits_delivery():
            raise VpnError('preview_expired')
        if desk.running or desk.sync.busy:
            raise VpnError('busy')

        def snapshot():
            return _snapshot(preview, pool, target, host, inputs)

        try:
            approved = pool.approve(body['selection'], confirm=True)
            stamp, scope = snapshot()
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
            if (pool.resolve() != [exit_] or snapshot() != (stamp, scope)
                    or desk.running or desk.sync.busy):
                raise VpnError('preview_expired')
            revision = preview.delivery.state()['revision']
            context = [approved, stamp, inputs, number, batch['review'], revision, remember, scope]
            key = pending[1] if save else secrets.token_bytes(32)
            proof = hmac.new(key, json.dumps(context, sort_keys=True).encode() + b'\0' + data, 'sha256').hexdigest()
            if not window['checked_at'] <= time.time() < window['expires_at']:
                raise VpnError('preview_expired')
            if not save:
                preview._policy_review = (time.monotonic() + 120, key, proof)
                return dict(token=proof, expires_in=120)
            if not hmac.compare_digest(proof, token) or time.monotonic() >= pending[0]:
                raise VpnError('preview_expired')

            def validate():
                if (snapshot() != (stamp, scope) or desk.running or desk.sync.busy or preview.closed
                        or not preview.delivery.matches_revision(revision) or not preview.delivery.permits_delivery()
                        or time.monotonic() >= pending[0] or not window['checked_at'] <= time.time() < window['expires_at']):
                    raise VpnError('preview_expired')

            # Keep bounded local receipts, never a copy of the profile or its credentials.
            if not hasattr(preview, '_policy_files'):
                preview._policy_files = {}
            files = preview._policy_files
            digest = hashlib.sha256(data).digest()
            receipts.record(preview, digest, scope, remember, validate)
            files.pop(digest, None)
            files[digest] = (_binding(stamp, scope, revision), remember)
            if len(files) > receipts.LIMIT:
                del files[next(iter(files))]
            return dict(filename='personal-destination.yaml', content=data.decode('utf-8'))
        finally:
            pool.revoke()


def _binding(stamp, scope, revision):
    # The file carries no access revision or policy. Retain only fingerprints of
    # what the owner actually confirmed. This is never accepted as authorization.
    return (stamp[0], stamp[1], scope, revision)


def _verdict(verdict, reason, **details):
    return dict(action='block', simulation=True, when_unavailable=vpn_trust.when_unavailable(),
                verdict=verdict, reason=reason, **details)


def recheck(preview, body):
    """Compare local bytes without opening a credential, approving or exporting."""
    if (set(body) != {'action', 'selection', 'batch', 'number', 'profile', 'delivery_revision'}
            or type(body['profile']) is not str
            or (body['delivery_revision'] is not None and type(body['delivery_revision']) is not str)):
        raise VpnError('invalid_request')
    keys = _selection(body['selection'])
    if len(keys) != 1:
        raise VpnError('invalid_request')
    batch, number = body['batch'], body['number']
    revision = body['delivery_revision']
    try:
        if not 0 < len(body['profile']) <= _MAX_PROFILE:
            raise VpnError('invalid_profile')
        data = vpn_trust_panel._capture_bytes(body['profile'], 'invalid_profile')
        window, inputs = _screen(batch, number, explain=True)
        app, host, proxy = _inspect(data, window['policy'], canonical=True)
        if (app != batch['app'] or host != route_policy._target(batch['target'])
                or proxy['name'] != 'exit-' + window['ids'][number - 1]):
            raise VpnError('invalid_profile')
        desk = preview.desk
        pool = PersonalPool(desk, clock=preview._now)
        with desk.lock:
            if (preview.closed or desk.running or desk.sync.busy
                    or not preview.delivery.matches_revision(revision) or not preview.delivery.permits_delivery()):
                raise VpnError('preview_expired')
            grant, item, stamp = _current(pool, keys[0], batch['target'], host)
            endpoint = personal.parse_entry(item['proxy']).endpoint
            if (proxy['server'], proxy['port']) != (endpoint.host, endpoint.port):
                raise VpnError('invalid_profile')
            deadline = min(window['expires_at'], stamp[2] + vpn_policy.MAX_CHECK_AGE)
            if item['expires']:
                end = date.fromisoformat(item['expires']) + timedelta(days=1)
                deadline = min(deadline, datetime.combine(end, datetime.min.time()).timestamp())
            digest = hashlib.sha256(data).digest()
            previous = getattr(preview, '_policy_files', {}).get(digest)
            scope = receipts.binding(preview, item, inputs)
            if previous is None:
                matched = keys[0][2] != 'session' and receipts.matches(preview, digest, scope)
                if matched and min(stamp[2], window['latest'], window['reviewed']) < preview._policy_started:
                    raise VpnError('new_evidence_required')
            else:
                saved, remembered = previous
                matched = saved == _binding(stamp, scope, revision)
                if matched and remembered:
                    matched = receipts.matches(preview, digest, scope)
            if ((grant, item, stamp) != _current(pool, keys[0], batch['target'], host)
                    or scope != receipts.binding(preview, item, inputs)
                    or preview.closed or desk.running or desk.sync.busy
                    or not preview.delivery.matches_revision(revision) or not preview.delivery.permits_delivery()):
                raise VpnError('preview_expired')
            now = time.time()
            if not window['checked_at'] <= now < deadline:
                raise VpnError('review_expired')
            if not matched:
                return _verdict('replace', 'binding_changed')
            return _verdict('keep', 'exact_match', expires_at_ms=int(deadline * 1000))
    except VpnError as error:
        if error.code == 'invalid_request':
            raise
        return _verdict('reject', error.code)
