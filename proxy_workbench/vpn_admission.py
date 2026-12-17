"""Read-only screening of saved canary captures. No Exit or ExitCheck is issued."""
from __future__ import annotations

import base64
import hashlib
import ipaddress
import json
import re
import time

from . import integrity, probes, route_policy, vpn_trust
from .vpn_exits import Trust, VpnError


_DAY = 86400
_FRESH = 900
_DIGEST = re.compile('[0-9a-f]{64}')
_PARTS = ('body', 'certificate', 'spki', 'headers')
_LISTS = ('hosting', 'xbl', 'sbl', 'firehol1')


def _require(condition):
    if not condition:
        raise VpnError('invalid_measurements')


def _fields(row, *keys):
    _require(type(row) is dict and row.keys() == set(keys))


def _digest(value):
    _require(type(value) is str and _DIGEST.fullmatch(value))
    return value


def _document(path, limit, *fields):
    try:
        raw = integrity._read_stable(path, limit)
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (ValueError, RecursionError):
        raise VpnError('invalid_measurements') from None
    _fields(doc, 'schema', 'network_id', *fields)
    _require(type(doc['schema']) is int and doc['schema'] == 1)
    _digest(doc['network_id'])
    return doc


def _ips(values, *, limit=32, minimum=1):
    _require(type(values) is list and minimum <= len(values) <= limit)
    result = set()
    for value in values:
        _require(type(value) is str and len(value) <= 45 and '%' not in value)
        try:
            ip = ipaddress.ip_address(value)
        except ValueError:
            raise VpnError('invalid_measurements') from None
        _require(str(ip) == value and value not in result)
        result.add(value)
    return result


def _capture(row, *, reference=False):
    """Hash actual captured bytes, including any parts obtained before a failure."""
    _fields(row, *_PARTS, 'dns')
    result = {}
    for key in _PARTS:
        value = row[key]
        if value is None and not reference:
            result[key] = None
            continue
        _require(type(value) is str)
        try:
            data = base64.b64decode(value, validate=True)
        except ValueError:
            raise VpnError('invalid_measurements') from None
        _require(data or not reference)
        result[key] = hashlib.sha256(data).digest()
    result['dns'] = _ips(row['dns']) if reference or row['dns'] is not None else None
    return result


def _reference(path, now):
    doc = _document(path, 4 << 20, 'page', 'file', 'own_ips', 'screening')
    expected = {key: _capture(doc[key], reference=True) for key in ('page', 'file')}
    _require(expected['page']['body'] != expected['file']['body'])
    screen = doc['screening']
    _fields(screen, 'at', 'checked', *_LISTS)
    _require(type(screen['at']) is int and 0 < screen['at'] <= now)
    for key in ('checked', *_LISTS):
        screen[key] = _ips(screen[key], limit=4096, minimum=0)
    _require(all(screen[key] <= screen['checked'] for key in _LISTS))
    return doc['network_id'], expected, _ips(doc['own_ips']), screen


def _compare(attempt, expected, captures, changes):
    complete = True
    for key, reference in expected.items():
        index = attempt[key]
        if index is None:
            complete = False
            continue
        _require(type(index) is int and 0 <= index < len(captures))
        for part, actual in captures[index].items():
            if actual is None:
                complete = False
            elif actual != reference[part]:
                changes.add(f'{key}_{part}_changed')
                complete = False
    return complete


def _screen(echo, own_ips, screening, now):
    reasons = []
    outcome = probes.classify_echo(echo, own_ips)
    if outcome.level != 'elite' or not outcome.confirmed:
        reasons.append('elite_required')
    address = outcome.exit_ip
    if (address not in screening['checked'] or now - screening['at'] >= _DAY
            or not ipaddress.ip_address(address).is_global or ipaddress.ip_address(address).is_multicast):
        reasons.append('fresh_screening_required')
    else:
        if address not in screening['hosting']:
            reasons.append('hosting_required')
        reasons.extend(key + '_listed' for key in _LISTS[1:] if address in screening[key])
    return reasons


def _history(attempts, captures, expected, own_ips, screening, now):
    _require(type(attempts) is list and len(attempts) <= 4096)
    checks, probes_seen, changes = {}, set(), set()
    for item in attempts:
        _fields(item, 'probe_id', 'at', 'page', 'file', 'echo')
        probe = _digest(item['probe_id'])
        at = item['at']
        # A replay or a conflicting observation is never a second independent check.
        _require(type(at) is int and 0 < at <= now and at not in checks and probe not in probes_seen)
        probes_seen.add(probe)
        _require(type(item['echo']) is str and len(item['echo']) <= 4096 and item['echo'].isascii())
        checks[at] = (_compare(item, expected, captures, changes), item['echo'])

    recent = [passed for at, (passed, _) in checks.items() if now - at <= _DAY]
    matched = sum(recent)
    common, public = sorted(changes), []
    if not checks:
        common.append('measurements_required')
    else:
        last = max(checks)
        passed, echo = checks[last]
        if now - last >= _FRESH:
            common.append('stale_canary')
        if not passed:
            common.append('latest_canary_failed')
        if last - min(checks) < _DAY:
            public.append('observation_24h_required')
        public.extend(_screen(echo, own_ips, screening, now))
    if matched < 2:
        common.append('independent_matches_required')
    if len(recent) < 20:
        public.append('checks_20_required')
    if not recent or matched * 10 < len(recent) * 9:
        public.append('success_90_required')
    stats = dict(checks=len(checks), checks_24h=len(recent), matches_24h=matched,
                 latest_age_seconds=int(now - max(checks)) if checks else None, excluded=bool(changes))
    return stats, common, public


def report(policy, target, *, app, transport, reference, measurements):
    """Compare every class for every input position, without assigning a class."""
    now = time.time()
    explanation = policy.explain(target, transport=transport)
    try:
        network, expected, own_ips, screening = _reference(reference, now)
    except VpnError:
        raise VpnError('invalid_reference') from None
    data = _document(measurements, 32 << 20, 'captures', 'exits')
    if network != data['network_id']:
        raise VpnError('network_mismatch')
    _require(type(data['captures']) is list and len(data['captures']) <= 4096)
    captures = [_capture(row) for row in data['captures']]
    _require(type(data['exits']) is list and 1 <= len(data['exits']) <= 1000)
    results, seen = [], set()
    for number, row in enumerate(data['exits'], 1):
        _fields(row, 'exit_id', 'attempts')
        identity = _digest(row['exit_id'])
        _require(identity not in seen)
        seen.add(identity)
        stats, common, public = _history(row['attempts'], captures, expected, own_ips, screening, now)
        context = policy._context(app, identity)
        if context:
            common.append(context)
        classes = {}
        for trust in Trust:
            route = explanation['classes'][trust.value]
            reasons = common + ([] if trust is Trust.OWN else public)
            reasons.extend(vpn_trust.review_denials(route['reasons']))
            classes[trust.value] = dict(action='block', next_check='blocked' if reasons else 'review',
                                        reasons=reasons, route_reasons=route['reasons'])
        results.append(dict(number=number, **stats, classes=classes))
    return dict(schema=1, simulation=True, action='block', sensitive=explanation['sensitive'],
                rule=explanation['rule'], exits=results)
