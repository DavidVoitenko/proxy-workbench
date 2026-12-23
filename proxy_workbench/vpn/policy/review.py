"""Portable, non-authorizing batch decisions. Replay only from independently supplied inputs."""
from __future__ import annotations

import hashlib
import json

from proxy_workbench.proxies.sources import domain_blocklist
from proxy_workbench.sites import integrity
from proxy_workbench.base import route_policy
from .. import admission as vpn_admission
from . import policy as vpn_policy
from ..exits import Trust, VpnError


_MAX_REVIEW = 64 << 10


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('ascii')


def _fingerprint(role, data):
    # Separate each field's purpose. Do not copy the owner's trusted pin into the download.
    digest = hashlib.sha256(b'pwb-exit-review-v1\0' + role.encode('ascii') + b'\0')
    digest.update(data)
    return digest.hexdigest()


def _record(report, at, inputs):
    classes = {}
    for trust in Trust:
        rows = [row['number'] for row in report['exits'] if row['classes'][trust.value]['next_check'] == 'review']
        classes[trust.value] = dict(action='block', review=rows, blocked=len(report['exits']) - len(rows))
    return dict(schema=1, kind='exit-review', simulation=True, action='block', checked_at_ms=at,
                inputs=inputs, classes=classes, exits=len(report['exits']),
                excluded=[row['number'] for row in report['exits'] if row['excluded']],
                simulation_sha256=hashlib.sha256(_canonical([at, report])).hexdigest())


def _reproduce(raw, inputs, now, calculate):
    try:
        if len(raw) > _MAX_REVIEW:
            raise ValueError
        saved = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
        at = saved['checked_at_ms']
        if type(at) is not int or not 0 < at <= now or type(saved['inputs']) is not dict:
            raise ValueError
        canonical = _canonical(saved)
    except (ValueError, KeyError, TypeError, RecursionError):
        raise VpnError('invalid_review') from None
    for role, expected in inputs.items():
        if saved['inputs'].get(role) != expected:
            raise VpnError('review_' + role + '_changed')
    try:
        earlier = calculate(at)
    except VpnError:
        raise VpnError('invalid_review') from None
    # Compare canonical encodings, including JSON types. Never return imported rows or use
    # them as evidence, even when the file is a perfect match.
    if canonical != _canonical(_record(earlier, at, inputs)):
        raise VpnError('invalid_review')
    return earlier, at


def _evidence(row):
    # Compare thresholds, not continuously changing ages or countdowns.
    result = {key: row[key] for key in ('checks_24h', 'matches_24h')}
    if row['latest_age_seconds'] is not None:
        result['canary_fresh'] = row['latest_age_seconds'] < vpn_admission._FRESH
    if row['quarantine']:
        for key in ('next_step', 'recheck_matches_24h', 'fresh_current_match'):
            result[key] = row['quarantine'][key]
    return result


def _compare(earlier, current, at, now):
    # Both reports are reproduced from the same verified inputs. Only the clock differs.
    changes = []
    for old, row in zip(earlier['exits'], current['exits'], strict=True):
        before, after = _evidence(old), _evidence(row)
        evidence = {key: dict(before=value, after=after[key])
                    for key, value in before.items() if value != after[key]}
        classes = {}
        for name, previous in old['classes'].items():
            latest = row['classes'][name]
            if previous != latest:
                classes[name] = dict(
                    before=previous['next_check'], after=latest['next_check'],
                    added_reasons=[r for r in latest['reasons'] if r not in previous['reasons']],
                    removed_reasons=[r for r in previous['reasons'] if r not in latest['reasons']])
        if evidence or classes:
            changes.append(dict(number=row['number'], evidence=evidence, classes=classes))

    age = (now - at) // 1000
    reasons = []
    if age >= vpn_admission._FRESH:
        reasons.append('review_age')
    if earlier['screening_fresh'] != current['screening_fresh']:
        reasons.append('screening_expired')
    if changes:
        reasons.append('exit_changed')
    return dict(age_seconds=age, checked_at_ms=at, expired=bool(reasons), expiry_reasons=reasons,
                changed_exits=[row['number'] for row in changes], changes=changes)


def evaluate(*, policy, blocklist, target, app, transport, reference, reference_sha256,
             measurements, history, review, profile_window=None):
    """All file arguments are original bytes, for both Desktop and CLI."""
    if not reference_sha256:
        raise VpnError('review_pin_required')
    if not vpn_policy._APP.fullmatch(app):
        raise VpnError('invalid_arguments')
    try:
        route_policy._target(target)
    except ValueError:
        raise VpnError('invalid_target') from None
    rules = vpn_policy.Policy(policy.decode('utf-8'),
                              blocklist=None if blocklist is None else blocklist.decode('utf-8'))
    inputs = dict(scope=_fingerprint('scope', _canonical([app, target, transport])),
                  policy=_fingerprint('policy', policy),
                  blocklist=None if blocklist is None else _fingerprint('blocklist', blocklist),
                  reference=_fingerprint('reference', reference),
                  measurements=_fingerprint('measurements', measurements),
                  history=sorted(_fingerprint('history', raw) for raw in history),
                  rules=rules.id)

    def calculate(at, window=None):
        return vpn_admission._report_at(at / 1000, rules, target, app=app, transport=transport,
                                        reference=reference, reference_sha256=reference_sha256,
                                        measurements=measurements, history=history, profile_window=window)

    now = int(vpn_admission.time.time() * 1000)
    current = calculate(now, profile_window)
    record = _record(current, now, inputs)
    if review is not None:
        earlier, at = _reproduce(review, inputs, now, calculate)
        current['comparison'] = _compare(earlier, current, at, now)
        if profile_window is not None:
            profile_window['expires_at'] = min(profile_window['expires_at'], at / 1000 + vpn_admission._FRESH)
    current['review'] = record
    return vpn_admission.with_destination(current, rules, target, app, transport)


def run_cli(args):
    """Read each file once. Hash and evaluate the same bounded snapshot."""
    path = args.save_review or args.check_review
    if len(path) != 1 or len(args.history or ()) > 8:
        raise VpnError('invalid_arguments')
    if not args.reference_sha256:
        raise VpnError('review_pin_required')

    def read(source, limit):
        if str(source) == '-':
            raise VpnError('invalid_file')
        try:
            return integrity._read_stable(source, limit)
        except integrity.IntegrityError:
            raise VpnError('invalid_file') from None

    measurements = read(args.measurements[0], 32 << 20)
    remaining = (32 << 20) - len(measurements)
    history = []
    for source in args.history or ():
        history.append(read(source, remaining))
        remaining -= len(history[-1])
    report = evaluate(
        policy=read(args.file, route_policy.MAX_BYTES), target=args.target, app=args.app[0],
        transport=(args.transport or ['tcp'])[0],
        blocklist=read(args.blocklist[0], domain_blocklist.MAX_DOCUMENT_BYTES) if args.blocklist else None,
        reference=read(args.reference[0], 4 << 20), reference_sha256=args.reference_sha256[0],
        measurements=measurements, history=history,
        review=read(path[0], _MAX_REVIEW) if args.check_review else None)
    if args.save_review:
        if str(path[0]) == '-':
            raise VpnError('invalid_file')
        try:
            integrity._write_new(path[0], _canonical(report['review']) + b'\n')
        except integrity.IntegrityError:
            raise VpnError('review_write_failed') from None
    return report
