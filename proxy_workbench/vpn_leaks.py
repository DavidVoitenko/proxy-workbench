"""Offline comparison of an owner's paired observations. Never probe or echo addresses."""
from __future__ import annotations

import ipaddress
import json
import sys


CHANNELS = ('ipv4', 'ipv6', 'dns', 'webrtc')
SECTIONS = ('expected', 'before', 'after')
EXIT_CODES = {'no_leak_observed': 0, 'leak_signal': 1, 'incomplete': 2, 'invalid_input': 3}
MAX_BYTES = 64 * 1024
MAX_ADDRESSES = 64
# Allow documentation addresses for closed, synthetic test environments.
_EXAMPLES = tuple(map(ipaddress.ip_network, (
    '192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24', '2001:db8::/32',
)))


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
        from .vpn_policy import _public
        if not _public(address):
            raise ValueError
    return address


def _sample(value, section, channel):
    """Only explicit evidence of blocking can satisfy a block policy."""
    if value is None or value == 'unknown' or value == []:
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
    return dict(verdict=verdict, reason=reason, before_count=len(direct), after_count=len(actual),
                baseline_matches=len(overlap), outside_count=len(outside) if policy != 'unknown' else None)


def _invalid(reason):
    return dict(version=1, verdict='invalid_input', reason=reason)


def evaluate(document):
    """Return only fixed codes and counts, even when the input is malformed."""
    if (type(document) is not dict or type(document.get('version')) is not int
            or document['version'] != 1 or document.keys() - {'version', *SECTIONS}):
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
        for check in checks.values():
            if check['verdict'] == 'no_leak_observed':
                check.update(verdict='incomplete', reason='mixed_address_evidence')
    elif kinds:
        address_kind = 'documentation_only' if True in kinds else 'public_only'
    else:
        address_kind = 'no_addresses'
    verdicts = {check['verdict'] for check in checks.values()}
    # A missing baseline cannot erase a known out-of-policy observation.
    verdict = next(v for v in ('leak_signal', 'incomplete', 'no_leak_observed') if v in verdicts)
    return dict(version=1, verdict=verdict, address_kind=address_kind, checks=checks)


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def evaluate_json(raw: bytes):
    """Consume one bounded UTF-8 document with no duplicate object keys."""
    if type(raw) is not bytes or len(raw) > MAX_BYTES:
        return _invalid('invalid_size')
    try:
        document = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        return _invalid('invalid_json')
    return evaluate(document)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv in (['--help'], ['-h']):
        print('python -m proxy_workbench.vpn_leaks < observations.json\n'
              'Offline only. See docs/vpn-leaks.md for the v1 JSON contract.')
        return 0
    if argv:
        report = _invalid('stdin_only')
    else:
        try:
            raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        except (OSError, ValueError, AttributeError):
            report = _invalid('read_failed')
        else:
            report = evaluate_json(raw)
    print(json.dumps(report, sort_keys=True))
    return EXIT_CODES[report['verdict']]


if __name__ == '__main__':
    raise SystemExit(main())
