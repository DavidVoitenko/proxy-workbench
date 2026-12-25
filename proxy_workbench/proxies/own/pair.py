"""One explicitly selected pair of saved assets for a private service check."""
from __future__ import annotations

import asyncio
from urllib.parse import urlsplit

import httpx

from proxy_workbench.sites import browser_check, reference_store


KINDS = ('text', 'js')


def _keys(target, pair):
    fields = {'text', 'js', 'confirm_owner'}
    if type(pair) is not dict or pair.keys() not in (fields, fields | {'references'}):
        raise ValueError('invalid_pair')
    origin, path = reference_store._split(target)
    if path not in ('', '/'):
        reference_store._path_key(path)
    browser_check.validate_ownership(urlsplit(target).hostname, pair['confirm_owner'])
    keys = {}
    for kind, suffix in zip(KINDS, ('.txt', '.js')):
        owner, path = reference_store._split(pair[kind])
        if owner != origin or not path.lower().endswith(suffix):
            raise ValueError('invalid_pair')
        keys[kind] = reference_store._path_key(path)
    return origin, keys


def snapshot(data, body, connections=None):
    """Read both fingerprints atomically. Never accept unsaved values from a request."""
    pair = body['reference_pair']
    if type(pair) is dict and 'default_token' in pair:
        from . import pair_default as personal_pair_default
        approved = personal_pair_default.resolve(data, body.get('target'), pair, connections)
        return dict(body, reference_pair=approved)
    origin, keys = _keys(body.get('target'), pair)
    if 'references' in pair and connections is not None:
        # Loading an approved profile must reproduce its scheduled snapshot,
        # even after a new pack replaces the defaults. Use the local copy.
        from . import profiles as personal_profiles
        for profile in personal_profiles.entries(connections):
            pinned = profile['spec'].get('reference_pair')
            if pinned == pair:
                return dict(body, reference_pair=pinned)
    try:
        _, saved = reference_store._load(reference_store._location(data, origin))
    except OSError:
        raise ValueError('unavailable') from None
    if not all(key in saved for key in keys.values()):
        raise ValueError('missing_reference')
    refs = {kind: saved[key] for kind, key in keys.items()}
    if 'references' in pair and pair['references'] != refs:
        raise ValueError('reference_changed')
    return dict(body, reference_pair=dict(pair, references=refs))


def identity(target, pair):
    """Both paths and both fingerprints participate in cooldown, history and resume."""
    _, keys = _keys(target, pair)
    refs = pair.get('references')
    if (type(refs) is not dict or refs.keys() != keys.keys()
            or not all(reference_store._valid_reference(ref) for ref in refs.values())):
        raise ValueError('invalid_pair')
    return [[key, refs[kind]['sha256'], refs[kind]['bytes']] for kind, key in keys.items()]


def verdict(text, js):
    if 'changed' in (text, js):
        return 'changed'
    return 'matched' if text == js == 'matched' else 'unverified'


def comparison(result):
    state = getattr(result, 'reference_status', None)
    return state if result[0] == 'passed' and state in ('matched', 'changed') else 'unverified'


async def measure(store, access, endpoint, config, limiter, rules, *, check_certificates=False):
    """Keep the original service result and fit optional reads in its remaining allowance."""
    from . import check as personal_check
    from ..checks import engine
    target = config['targets'][0]
    pair = target['reference_pair']
    if '_manual_ca' in config or '_personal_ca_id' in target or config.get('exit_lookup'):
        raise ValueError('invalid_target')
    # One access holds one provider slot. Do not start concurrent requests or
    # retry a file that the main GET already measured, including default ports.
    primary = target.copy()
    del primary['reference_pair']
    shared = next((kind for kind in KINDS if urlsplit(pair[kind]).path == urlsplit(target['url']).path), None)
    if shared:
        primary['reference'] = pair['references'][shared]
    parts = dict.fromkeys(KINDS, 'unverified')
    loop = asyncio.get_running_loop()
    deadline = loop.time() + config['timeout']
    try:
        async with asyncio.timeout_at(deadline):
            main = await personal_check._single(store, access, endpoint, dict(config, targets=[primary]),
                                                limiter, rules, share_address=True, check_certificates=False)
    except TimeoutError:
        return 'timeout', None, None, 'unknown', 0, None
    if main[0] != 'passed':
        if getattr(main, 'reference_status', None):
            # A keyword mismatch can coexist with a complete file comparison.
            if shared and main[3] == 'content_mismatch' and main.reference_status in ('changed', 'matched'):
                parts[shared] = main.reference_status
            main.reference_status = verdict(**parts)
            main.reference_parts = parts
        return main
    if shared:
        parts[shared] = comparison(main)
    total = main[4]
    pause = None
    for kind in KINDS:
        if kind == shared:
            continue
        remaining = config['max_bytes'] - total
        if remaining <= 0 or loop.time() >= deadline:
            break
        rule = dict(primary, url=pair[kind], reference=pair['references'][kind], contains=None)
        settings = dict(config, targets=[rule], max_bytes=remaining)
        try:
            async with asyncio.timeout_at(deadline):
                result = await personal_check._single(store, access, endpoint, settings, limiter, rules,
                                                      address=main.proxy_address, check_certificates=False)
        except (OSError, httpx.TransportError):
            break
        total += result[4]
        parts[kind] = comparison(result)
        if result[0] in ('target_unavailable', 'network_down'):
            pause = result[0]
            break
        if result[0] in ('auth_failed', 'auth_required', 'vault_locked', 'dns_error', 'blocked'):
            break
    measured = personal_check._Measurement((*main[:4], total, main[5]))
    measured.lesson = main.lesson
    measured.https_connect = main.https_connect
    measured.reference_status = verdict(**parts)
    measured.reference_parts = parts
    measured.reference_pause = pause
    if check_certificates:
        try:
            cert_forged = await personal_check._check_cert_forgery(
                store, access, endpoint, config, limiter, main.proxy_address, latency_ms=main[1])
        except engine.MeasurementDeferred:
            return personal_check._deferred(limiter)
        except OSError as exc:
            if (local := engine.local_os_error(exc)) is not None:
                return personal_check._network_down(limiter, local)
            raise
        measured.cert_forged = bool(cert_forged)
    else:
        measured.cert_forged = False
    return measured
