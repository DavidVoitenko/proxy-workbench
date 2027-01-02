"""Offline comparison of an owner's paired observations. Never probe or echo addresses."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import lru_cache
from importlib.resources import files
import ipaddress
import json
from pathlib import Path
import re
import sys
import time
from zoneinfo import TZPATH, ZoneInfo


_ZONE_FIELDS = ('expected', 'observed', 'captured_at', 'offset_minutes')
_ZONE_EXITS = {'match': 0, 'mismatch': 1, 'incomplete': 2, 'invalid_input': 3}
CHANNELS = ('ipv4', 'ipv6', 'dns', 'webrtc')
SECTIONS = ('expected', 'before', 'after')
EXIT_CODES = {'no_leak_observed': 0, 'leak_signal': 1, 'incomplete': 2, 'invalid_input': 3}
MAX_BYTES = 64 * 1024
MAX_ADDRESSES = 64
MAX_WINDOW_SECONDS = 900
_TIME_LIMIT = 253_402_300_800  # First Unix second beyond year 9999.
_IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}')
_COMMON = {'version', 'device_id', 'run_id', 'revision'}
_SNAPSHOT = _COMMON | {'phase', 'captured_at', 'channels'}
_POLICY = _COMMON | {'valid_from', 'valid_until', 'expected'}
# Allow documentation addresses for closed, synthetic test environments.
_EXAMPLES = tuple(map(ipaddress.ip_network, (
    '192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24', '2001:db8::/32',
)))


@lru_cache(maxsize=1)
def _zone_root():
    """Prefer bundled tzdata, then fall back to the system IANA zoneinfo directory."""
    try:
        root = files('tzdata.zoneinfo')
        if root.joinpath('tzdata.zi').is_file():
            return root
    except (ImportError, OSError):
        pass
    for entry in TZPATH:
        root = Path(entry)
        if (root / 'tzdata.zi').is_file():
            return root
    raise OSError('tzdata.zi unavailable')


@lru_cache(maxsize=1)
def _zone_names():
    """Use the bundled IANA zones and links, never a path supplied by the caller."""
    names = {}
    with _zone_root().joinpath('tzdata.zi').open('r', encoding='utf-8') as stream:
        for line in stream:
            fields = line.split()
            if len(fields) >= 2 and fields[0] == 'Z':
                names[fields[1]] = fields[1]
            elif len(fields) == 3 and fields[0] == 'L':
                names[fields[2]] = fields[1]
    if not names:
        raise ValueError
    return names


def _zone_result(verdict, reason, zone_matches=None, offset_matches=None):
    return dict(verdict=verdict, reason=reason, zone_matches=zone_matches, offset_matches=offset_matches)


def evaluate_timezone(payload):
    """Compare a consented tab reading offline. Never infer a network leak from local time."""
    if type(payload) is not dict or payload.keys() - {'consent', *_ZONE_FIELDS}:
        return _zone_result('invalid_input', 'invalid_timezone_input')
    if payload.get('consent') is not True:
        return _zone_result('incomplete', 'consent_required')
    for key in _ZONE_FIELDS:
        if payload.get(key) in (None, ''):
            return _zone_result('incomplete', 'missing_' + key)
    stamp, minutes = payload['captured_at'], payload['offset_minutes']
    if type(stamp) is not int or not 0 < stamp < _TIME_LIMIT:
        return _zone_result('invalid_input', 'invalid_captured_at')
    if type(minutes) is not int or not -840 <= minutes <= 840:
        return _zone_result('invalid_input', 'invalid_offset_minutes')
    try:
        names = _zone_names()
        for key in ('expected', 'observed'):
            name = payload[key]
            if type(name) is not str or len(name) > 128 or name not in names:
                return _zone_result('invalid_input', 'invalid_' + key)
        expected = names[payload['expected']]
        zone_matches = expected == names[payload['observed']]
        path = _zone_root().joinpath(*expected.split('/'))
        with path.open('rb') as stream:
            zone = ZoneInfo.from_file(stream)
    except (ImportError, OSError, ValueError):
        return _zone_result('incomplete', 'timezone_data_unavailable')
    try:
        instant = datetime.fromtimestamp(stamp, timezone.utc).astimezone(zone)
    except (ValueError, OverflowError, OSError):
        return _zone_result('invalid_input', 'invalid_captured_at')
    offset_matches = instant.utcoffset() == timedelta(minutes=minutes)
    if zone_matches and offset_matches:
        return _zone_result('match', 'timezone_match', True, True)
    reason = 'zone_mismatch' if offset_matches else 'offset_mismatch' if zone_matches else 'zone_and_offset_mismatch'
    return _zone_result('mismatch', reason, zone_matches, offset_matches)


def _example(address):
    return any(address in net for net in _EXAMPLES)


def _address(literal, channel):
    if type(literal) is not str or len(literal) > 45 or '%' in literal:
        raise ValueError
    address = ipaddress.ip_address(literal)
    if address.version == 6:
        address = address.ipv4_mapped or address
    if channel in ('ipv4', 'ipv6') and channel != f'ipv{address.version}':
        raise ValueError
    if not _example(address):
        # Use the same exclusions as VPN admission, including special-purpose
        # ranges that some Python versions classify as globally routable.
        from .policy.policy import _public
        if not _public(address):
            raise ValueError
    return address


def _unknown(value):
    return value is None or value == 'unknown' or value == []


def _sample(value, section, channel):
    """Only explicit evidence of blocking can satisfy a block policy."""
    if _unknown(value):
        return 'unknown', set()
    if value == 'unavailable' and channel == 'ipv6' and section != 'expected':
        return 'unavailable', set()
    if value == 'blocked' and channel in ('ipv6', 'webrtc') and section != 'before':
        return 'blocked', set()
    if type(value) is not list or len(value) > MAX_ADDRESSES:
        raise ValueError
    return 'addresses', {_address(item, channel) for item in value}


def _check(channel, expected, before, after):
    policy, allowed = expected[channel]
    baseline, direct = before[channel]
    observed, actual = after[channel]
    # The browser and echo test may expose the same direct address through
    # different channels. A trusted resolver may also be used on both paths.
    original = direct | before['ipv4'][1] | before['ipv6'][1] | before['webrtc'][1]
    overlap = original & actual
    outside = actual - allowed if policy != 'unknown' else set()
    if (channel == 'webrtc' and expected['ipv6'][0] == 'blocked'
            and any(ip.version == 6 for ip in actual)):
        verdict, reason = 'leak_signal', 'blocked_ipv6_observed'
    elif outside:
        verdict = 'leak_signal'
        reason = 'blocked_path_observed' if policy == 'blocked' else 'outside_allowlist'
    elif policy == 'unknown':
        verdict, reason = 'incomplete', 'missing_policy'
    elif baseline == 'unavailable' or observed == 'unavailable':
        verdict, reason = 'incomplete', 'ipv6_unavailable'
    elif baseline == 'unknown':
        verdict, reason = 'incomplete', 'missing_baseline'
    elif observed == 'unknown':
        verdict, reason = 'incomplete', 'missing_observation'
    elif observed == 'blocked' and policy != 'blocked':
        verdict, reason = 'incomplete', 'expected_path_unverified'
    elif overlap:
        verdict, reason = 'incomplete', 'indistinguishable_from_baseline'
    else:
        verdict = 'no_leak_observed'
        reason = 'block_observed' if policy == 'blocked' else 'within_allowlist'
    return dict(verdict=verdict, reason=reason, before_state=baseline, after_state=observed,
                before_count=len(direct), after_count=len(actual),
                baseline_matches=len(overlap), outside_count=len(outside) if policy != 'unknown' else None)


def _invalid(reason):
    return dict(version=1, verdict='invalid_input', reason=reason)


def evaluate(document):
    """Return only fixed codes and counts, even when the input is malformed."""
    return _evaluate(document, stale=False)


def _evaluate(document, *, stale):
    if (type(document) is not dict or type(document.get('version')) is not int
            or document['version'] != 1 or document.keys() - {'version', 'timezone', *SECTIONS}):
        return _invalid('invalid_document')
    data = {}
    for section in SECTIONS:
        fields = document.get(section, {})
        if type(fields) is not dict or fields.keys() - set(CHANNELS):
            return _invalid(f'invalid_{section}')
        data[section] = {}
        for channel in CHANNELS:
            try:
                data[section][channel] = _sample(fields.get(channel), section, channel)
            except ValueError:
                return _invalid(f'invalid_{section}_{channel}')
    expected = data['expected']
    if expected['ipv6'][0] == 'blocked' and any(ip.version == 6 for ip in expected['webrtc'][1]):
        return _invalid('conflicting_ipv6_policy')
    checks = {channel: _check(channel, **data) for channel in CHANNELS}
    # Derive the address mix from the normalized literals, including the
    # allowlists. A documentation baseline cannot validate a live observation.
    kinds = {_example(ip) for section in data.values() for _, ips in section.values() for ip in ips}
    if len(kinds) > 1:
        address_kind = 'mixed'
    elif kinds:
        address_kind = 'documentation_only' if True in kinds else 'public_only'
    else:
        address_kind = 'no_addresses'
    if stale or address_kind == 'mixed':
        for check in checks.values():
            if check['verdict'] == 'no_leak_observed':
                check.update(verdict='incomplete', reason='stale_pair' if stale else 'mixed_address_evidence')
    verdicts = {check['verdict'] for check in checks.values()}
    # A missing baseline cannot erase a known out-of-policy observation.
    verdict = next(v for v in ('leak_signal', 'incomplete', 'no_leak_observed') if v in verdicts)
    report = dict(version=1, verdict=verdict, address_kind=address_kind, checks=checks)
    if 'timezone' in document:
        report['timezone'] = evaluate_timezone(document['timezone'])
    return report


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _decode(raw):
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        raise ValueError('invalid_size')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError('invalid_json') from None


def evaluate_json(raw: bytes):
    """Consume one bounded UTF-8 document with no duplicate object keys."""
    try:
        document = _decode(raw)
    except ValueError as exc:
        return _invalid(str(exc))
    return evaluate(document)


def _pair_shape(doc, fields):
    return (type(doc) is dict and doc.keys() == fields
            and type(doc['version']) is int and doc['version'] == 1
            and type(doc['revision']) is int and doc['revision'] >= 1
            and all(type(doc[k]) is str and _IDENTIFIER.fullmatch(doc[k]) for k in ('device_id', 'run_id')))


def observation_policy(raw):
    """Validate an independent v1 policy before collecting any live evidence."""
    doc = _decode(raw)
    if not _pair_shape(doc, _POLICY):
        raise ValueError('invalid_policy')
    start, end = doc['valid_from'], doc['valid_until']
    if (type(start) is not int or type(end) is not int
            or not 0 < start < end < _TIME_LIMIT or end - start > MAX_WINDOW_SECONDS):
        raise ValueError('invalid_policy_window')
    review = evaluate({'version': 1, 'expected': doc['expected']})
    if (review['verdict'] == 'invalid_input' or review['address_kind'] != 'public_only'
            or not any(_sample(doc['expected'].get(k), 'expected', k)[0] != 'unknown'
                       for k in ('ipv4', 'ipv6', 'dns'))):
        raise ValueError('invalid_observer_policy')
    return doc


def evaluate_pair(before_bytes, after_bytes, policy_bytes, *, webrtc_before=None, webrtc_after=None, now=None):
    """Compare original snapshots, optionally filling missing WebRTC evidence from separate v1 files."""
    try:
        before, after, policy = map(_decode, (before_bytes, after_bytes, policy_bytes))
        browser = {phase: _decode(raw) for phase, raw in (('before', webrtc_before), ('after', webrtc_after))
                   if raw is not None}
    except ValueError as exc:
        return _invalid(str(exc))
    observer = {'before': before, 'after': after}
    snapshots = [*observer.items(), *browser.items()]
    if not _pair_shape(policy, _POLICY) or any(not _pair_shape(doc, _SNAPSHOT) for _, doc in snapshots):
        return _invalid('invalid_pair_document')
    if any(doc['phase'] != phase for phase, doc in snapshots):
        return _invalid('invalid_phase')
    if any(doc[key] != policy[key] for _, doc in snapshots for key in _COMMON):
        return _invalid('pair_mismatch')

    # Each source can be internally ordered while their two phases overlap.
    start, end = policy['valid_from'], policy['valid_until']
    first = [doc['captured_at'] for phase, doc in snapshots if phase == 'before']
    last = [doc['captured_at'] for phase, doc in snapshots if phase == 'after']
    now = time.time() if now is None else now
    if (type(now) not in (int, float) or not 0 < now < _TIME_LIMIT
            or any(type(stamp) is not int for stamp in (start, *first, *last, end))
            or not 0 < start <= min(first) or max(first) >= min(last)
            or not max(last) < end < _TIME_LIMIT or max(last) > now
            or end - start > MAX_WINDOW_SECONDS):
        return _invalid('invalid_pair_time')

    for phase, snapshot in browser.items():
        fields = snapshot['channels']
        target = observer[phase]['channels']
        if type(fields) is not dict or fields.keys() != {'webrtc'} or type(target) is not dict:
            return _invalid('invalid_webrtc_snapshot')
        if not _unknown(target.get('webrtc')):
            return _invalid('conflicting_webrtc_evidence')
        target['webrtc'] = fields['webrtc']
    return _evaluate(dict(version=1, expected=policy['expected'],
                          before=before['channels'], after=after['channels']), stale=now >= end)


def _from_files(argv):
    from .conflicts import ExportError, read_export

    required = {'--before', '--after', '--policy'}
    flags = required | {'--webrtc-before', '--webrtc-after'}
    paths = dict(zip(argv[::2], argv[1::2]))
    if len(argv) != 2 * len(paths) or not required <= paths.keys() <= flags:
        return _invalid('invalid_arguments' if any(arg in flags for arg in argv) else 'stdin_only')
    if any(not path or path.startswith('-') or path.replace('\\', '/').startswith('//')
           for path in paths.values()):
        return _invalid('unsafe_path')
    try:
        raw = {flag: read_export(path) for flag, path in paths.items()}
    except ExportError as exc:
        return _invalid(exc.reason)
    except (OSError, ValueError):
        return _invalid('read_failed')
    return evaluate_pair(raw['--before'], raw['--after'], raw['--policy'],
                         webrtc_before=raw.get('--webrtc-before'), webrtc_after=raw.get('--webrtc-after'))


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv in (['--help'], ['-h']):
        print('python -m proxy_workbench.vpn_leaks < observations.json\n'
              'python -m proxy_workbench.vpn_leaks --before PATH --after PATH --policy PATH '
              '[--webrtc-before PATH] [--webrtc-after PATH]\n'
              'python -m proxy_workbench.vpn_leaks --timezone < tab.json\n'
              'Offline only. See docs/vpn/vpn-leaks.md for the v1 JSON contract.')
        return 0
    timezone_only = argv == ['--timezone']
    if argv and not timezone_only:
        report = _from_files(argv)
    else:
        try:
            raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        except (OSError, ValueError, AttributeError):
            report = _invalid('read_failed')
        else:
            if timezone_only:
                try:
                    report = evaluate_timezone(_decode(raw))
                except ValueError as exc:
                    report = _zone_result('invalid_input', str(exc))
            else:
                report = evaluate_json(raw)
    print(json.dumps(report, sort_keys=True))
    return (_ZONE_EXITS if timezone_only else EXIT_CODES)[report['verdict']]


if __name__ == '__main__':
    raise SystemExit(main())
