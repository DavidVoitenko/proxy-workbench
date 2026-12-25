"""Validate check profiles and derive target rules, failure limits and probe plans."""
from __future__ import annotations

import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit

from . import anonymity
from proxy_workbench.base.branding import DEFAULT_REQUEST_PROFILE, profile_digest, validate_profile
from .reputation import Denylist, make_policy


SAFE_TARGET_HEADERS = {'accept', 'accept-encoding', 'accept-language', 'cache-control', 'pragma', 'user-agent', 'x-client-version', 'x-request-id'}


def snapshot_network(cfg):
    """The measurement network a snapshot belongs to.

    ``gui.App.snapshot_scope`` reads the same value from
    ``request_profile_digest``, so the engine pins exactly that: a row is
    comparable with a snapshot only when both name the same network.  The status
    also carries an explicit ``network_id`` for readers that prefer it.
    """
    return str((cfg or {}).get('request_profile_digest') or 'default')


def policy_min_success(value):
    """``--min-success 0`` means "no reliability threshold", not "nothing passes".

    The admission policy is defined on ``(0, 1]``, so a zero threshold is carried
    as the smallest positive fraction.  The value the user asked for is still
    what the status reports; only the comparison uses the clamp.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 2 / 3
    return number if number > 0 else 1e-9


def target_config(args, denylist=None):
    from .engine import probe_plan, validate_targets

    if getattr(args, 'check_bundle', None) is not None:
        from ..results import check_bundle
        config = check_bundle.load_bundle(args.check_bundle, options=args).config
    elif getattr(args, 'service', None):
        from . import ai_services
        config = {'targets': ai_services.targets(args.service)}
    elif args.config:
        config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    else:
        config = {'targets': [{'url': args.url or 'https://example.com/'}]}
    if not isinstance(config, dict):
        raise ValueError('config: ожидается объект')
    targets = config.get('targets')
    if not isinstance(targets, list) or not targets:
        raise ValueError('config: нужен непустой список targets')
    judge = {'judge_url': args.judge_url} if getattr(args, 'judge_url', None) else config.get('anonymity')
    speedtest = ({'url': args.speedtest_url, 'max_bytes': args.speedtest_bytes} if getattr(args, 'speedtest_url', None)
                 else config.get('speedtest'))
    if getattr(args, 'speedtest_timeout', None) is not None:
        if not isinstance(speedtest, dict) or not speedtest.get('url'):
            raise ValueError('--speedtest-timeout requires a speed test URL')
        speedtest = dict(speedtest, timeout_s=args.speedtest_timeout)
    validated = validate_targets(targets, args,
                                 request_profile=getattr(args, 'request_profile', None) or config.get('request_profile'),
                                 reputation=config.get('reputation'),
                                 denylist=denylist, anonymity_config=judge, speedtest_config=speedtest)
    for key in ('adaptive_timeout', 'confirm_passed'):
        if key in config and type(config[key]) is not bool:
            raise ValueError(f'{key} must be a boolean')
        if config.get(key) or getattr(args, key, False):
            validated[key] = True
    if 'check_certificates' in config and type(config['check_certificates']) is not bool:
        raise ValueError('check_certificates must be a boolean')
    cli_cert = getattr(args, 'check_certificates', None)
    if cli_cert is False or (cli_cert is None and config.get('check_certificates') is False):
        validated['check_certificates'] = False
    elif cli_cert is True or config.get('check_certificates') is True:
        validated['check_certificates'] = True
    if validated.get('confirm_passed') and not probe_plan(validated)[0].checks_transfer:
        raise ValueError('confirm_passed requires HTTP transfer checks')
    if (getattr(args, 'command', None) in ('test', 'scan', 'run') and getattr(args, 'data', None)
            and getattr(args, 'check_bundle', None) is None):
        from proxy_workbench.sites import reference_store
        reference_store.bind_defaults(args.data, validated)
    return validated


SPEEDTEST_BYTES = 5_000_000
MAX_SPEEDTEST_BYTES = 200_000_000


def validate_speedtest(config):
    """A normalized download test, omitting the optional timeout for old profiles."""
    from .engine import MAX_SPEEDTEST_BYTES, SPEEDTEST_BYTES

    if not config or not config.get('url'):
        return None
    url = config['url']
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('speedtest.url: ожидается http(s) URL')
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('speedtest.url: нужен http(s) URL без userinfo')
    size = config.get('max_bytes', SPEEDTEST_BYTES)
    if type(size) is not int or not 10_000 <= size <= MAX_SPEEDTEST_BYTES:
        raise ValueError('speedtest.max_bytes: от 10000 до 200000000')
    result = {'url': url, 'max_bytes': size}
    if config.get('timeout_s') is not None:
        from . import probes
        result['timeout_s'] = probes.validate_speed_timeout(config['timeout_s'])
    return result


_RESPONSE_CHECKS = frozenset({'content_type', 'not_contains', 'min_body_bytes', 'max_body_bytes', 'json_assertions'})


def _response_profile(target, max_bytes):
    """Validate opt-in response rules, including profiles reloaded directly from storage."""
    if _RESPONSE_CHECKS.isdisjoint(target):
        return None
    from . import probes
    rules = {key: target[key] for key in _RESPONSE_CHECKS if key in target}
    for key, value in rules.items():
        if value is None or (isinstance(value, (str, list, tuple)) and not value):
            raise ValueError(f'Цель: {key}: пустое условие проверки.')
    # The checker has always accepted empty GET/HEAD responses by default.
    rules.setdefault('min_body_bytes', 0)
    rules.setdefault('max_body_bytes', max_bytes)
    profile = probes.validate_target(dict(
        name='target', url=target['url'], method=target['method'], statuses=target['statuses'],
        contains=target.get('contains'), sha256=target.get('sha256'), **rules))
    if profile.min_body_bytes > max_bytes:
        raise ValueError('Цель: min_body_bytes не может превышать общий лимит max_bytes.')
    return profile


def validate_targets(targets, args, request_profile=None, reputation=None, denylist=None, anonymity_config=None,
                     speedtest_config=None):
    from .engine import SAFE_TARGET_HEADERS, _response_profile, validate_speedtest

    request_profile = request_profile or getattr(args, 'request_profile', None) or DEFAULT_REQUEST_PROFILE
    validate_profile(request_profile)
    version = 2
    for t in targets:
        if not isinstance(t, dict) or not isinstance(t.get('url'), str):
            raise ValueError('target: нужен объект с URL')
        p = urlsplit(t['url'])
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            raise ValueError('target URL: нужен http(s) URL без userinfo')
        try:
            port = p.port
        except ValueError:
            raise ValueError('target URL: некорректный порт') from None
        if port is not None and not 1 <= port <= 65535:
            raise ValueError('target URL: некорректный порт')
        if not isinstance(t.get('method', 'GET'), str):
            raise ValueError('method: ожидается строка')
        t.setdefault('method', 'GET')
        t['method'] = t['method'].upper()
        if t['method'] not in ('GET', 'HEAD'):
            raise ValueError('Поддерживаются GET и HEAD')
        t.setdefault('statuses', list(range(200, 300)))
        if not isinstance(t['statuses'], list) or not t['statuses'] or any(type(s) is not int or not 100 <= s <= 599 for s in t['statuses']):
            raise ValueError('statuses: ожидается список HTTP-кодов')
        t.setdefault('headers', {})
        if not isinstance(t['headers'], dict) or any(not isinstance(k, str) or not isinstance(v, str) or '\n' in k+v or '\r' in k+v for k, v in t['headers'].items()):
            raise ValueError('headers: ожидается объект со строковыми значениями')
        if any(name.lower() not in SAFE_TARGET_HEADERS for name in t['headers']):
            raise ValueError('headers: разрешены только безопасные HTTP-заголовки без credentials')
        t.setdefault('contains', None)
        t.setdefault('sha256', None)
        if t['contains'] is not None and not isinstance(t['contains'], str):
            raise ValueError('contains: ожидается строка')
        if t['sha256'] is not None and (not isinstance(t['sha256'], str) or not re.fullmatch('[a-fA-F0-9]{64}', t['sha256'])):
            raise ValueError('sha256: ожидается хеш из 64 hex символов')
        profile = _response_profile(t, args.max_bytes)
        if profile is not None:
            # v2 stored these keys without checking them. Never resume its successes.
            version = 3
            for key in _RESPONSE_CHECKS.intersection(t):
                value = getattr(profile, key)
                t[key] = list(value) if key == 'json_assertions' else value
    args_dnsbl = getattr(args, 'dnsbl', None)
    args_zones = getattr(args, 'dnsbl_zones', None)
    args_timeout = getattr(args, 'reputation_timeout', None)
    args_strict = getattr(args, 'strict_clean', None)
    args_local = getattr(args, 'local_denylist', None)
    policy = make_policy(reputation, denylist or Denylist.empty(),
                         local_override=args_local,
                         dnsbl_override=args_dnsbl,
                         zones_override=args_zones if args_zones else None,
                         timeout_override=args_timeout,
                         strict_override=args_strict)
    config = dict(version=version, targets=targets, attempts=args.attempts,
                  timeout=args.timeout, max_bytes=args.max_bytes,
                  request_profile=request_profile,
                  request_profile_digest=profile_digest(request_profile),
                  reputation=policy)
    # Optional keys are added only when they change measurements, so older
    # profiles keep their identity.
    connect_timeout = getattr(args, 'connect_timeout', None)
    if connect_timeout is not None and connect_timeout < args.timeout:
        config['connect_timeout'] = connect_timeout
    if getattr(args, 'fail_fast', False):
        config['fail_fast'] = {'min_success': args.min_success}
    speedtest = validate_speedtest(speedtest_config)
    if speedtest:
        config['speedtest'] = speedtest
    judge = anonymity.validate_judge(anonymity_config)
    if judge:
        config['anonymity'] = judge
    return config


def _failure_limit(attempts, minimum):
    needed = max(1, math.ceil(minimum * attempts - 1e-9))
    return attempts - needed


def allowed_failures(config):
    """Failures per target a proxy may have and still pass, or None without fail-fast."""
    from .engine import _failure_limit

    fail_fast = config.get('fail_fast')
    if not fail_fast:
        return None
    return _failure_limit(config['attempts'], fail_fast['min_success'])


def probe_plan(config):
    """The check mode and its limits, from the modes module.

    One place decides what "recheck" or "monitor" means and how long a single
    probe may take; the engine asks it instead of re-deriving the numbers, so a
    mode behaves the same from the CLI, the GUI and the API.
    """
    from . import probes
    mode = probes.resolve_mode(str(config.get('mode') or 'services'))
    connect = float(config.get('connect_timeout') or 4.0)
    read = float(config.get('timeout') or 8.0)
    attempts = max(1, int(config.get('attempts') or 1))
    targets = max(1, len(config.get('targets') or ()))
    # This estimate can be larger than the probe engine's ceiling even
    # for valid defaults (20 targets x 3 attempts). Bound only the derived
    # value. User timeouts, attempt limits and the run deadline still apply.
    bounds = probes.LIMITS['whole_probe_timeout_s']
    estimate = (connect + connect + read) * attempts * targets
    options = probes.validate_options({
        'attempts': attempts,
        'connect_timeout_s': connect,
        # A handshake cannot outlive the connect it grows out of, so it is the
        # same bound -- stated once, measured once.
        'handshake_timeout_s': connect,
        'read_timeout_s': read,
        'whole_probe_timeout_s': min(bounds.maximum, max(bounds.minimum, estimate)),
        'max_body_bytes': int(config.get('max_bytes') or 262144),
    })
    return mode, options


def capability_manifest():
    """What is really measured, and what is declared unsupported.

    A websocket, a long connection, a media segment, UDP or HTTP/3 is not
    measured here, so it is reported as unsupported rather than as a passing
    probe that only ever did a GET.
    """
    from . import probes
    return probes.probes_manifest()
