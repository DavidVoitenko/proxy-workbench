"""Read-only screening of saved canary captures. No Exit or ExitCheck is issued."""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import math
import re
import time

from proxy_workbench.sites import integrity
from proxy_workbench.proxies.checks import probes
from proxy_workbench.base import route_policy
from . import trust as vpn_trust
from .exits import Trust, VpnError


_DAY = 86400
_FRESH = 900
_MIN_MATCHES = 2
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


def _document(path, limit, *fields, reference_sha256=None):
    try:
        # Desktop supplies the original UTF-8 bytes, never paths or parsed objects.
        if type(path) is bytes:
            _require(len(path) <= limit)
            raw = path
        else:
            raw = integrity._read_stable(path, limit)
    except ValueError:
        raise VpnError('invalid_measurements') from None
    if reference_sha256 is not None and hashlib.sha256(raw).hexdigest() != reference_sha256:
        raise VpnError('reference_digest_mismatch')
    try:
        doc = json.loads(raw.decode('utf-8'), object_pairs_hook=route_policy.unique_fields)
    except (ValueError, RecursionError):
        raise VpnError('invalid_measurements') from None
    _fields(doc, 'schema', 'network_id', *fields)
    _require(type(doc['schema']) is int and doc['schema'] == 1)
    _digest(doc['network_id'])
    return doc, len(raw)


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


def _reference(path, now, reference_sha256):
    doc, _ = _document(path, 4 << 20, 'page', 'file', 'own_ips', 'screening', reference_sha256=reference_sha256)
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


@dataclass(repr=False)
class _Observations:
    checks: dict[int, tuple[bool, str]] = field(default_factory=dict)
    probes_seen: set[str] = field(default_factory=set)
    changes: set[str] = field(default_factory=set)
    mismatch_count: int = 0
    last_mismatch: int = 0
    last_changes: set[str] = field(default_factory=set)
    current_latest: int | None = None
    history_checks: int = 0
    history_excluded: bool = False

    def add(self, attempts, captures, expected, now, *, historical):
        _require(type(attempts) is list and len(self.checks) + len(attempts) <= 4096)
        for item in attempts:
            _fields(item, 'probe_id', 'at', 'page', 'file', 'echo')
            probe = _digest(item['probe_id'])
            at = item['at']
            # A replay across files is never a second independent check.
            _require(type(at) is int and 0 < at <= now and at not in self.checks and probe not in self.probes_seen)
            if historical and self.current_latest is not None and at > self.current_latest:
                raise VpnError('history_newer_than_current')
            self.probes_seen.add(probe)
            _require(type(item['echo']) is str and len(item['echo']) <= 4096 and item['echo'].isascii())
            # A repeated difference still restarts the wait, even when the reason is unchanged.
            changes = set()
            self.checks[at] = (_compare(item, expected, captures, changes), item['echo'])
            if changes:
                self.changes.update(changes)
                self.mismatch_count += 1
                self.history_excluded |= historical
                if at > self.last_mismatch:
                    self.last_mismatch, self.last_changes = at, changes
        if historical:
            self.history_checks += len(attempts)
        else:
            self.current_latest = max(self.checks, default=None)

    def quarantine(self, now):
        """The deadline starts rechecks. No elapsed interval clears an observed mismatch."""
        if not self.last_mismatch:
            return None
        until = self.last_mismatch + _DAY
        matches = sum(passed for at, (passed, _) in self.checks.items() if at >= until and now - at <= _DAY)
        last = self.current_latest
        fresh = last is not None and last >= until and now - last < _FRESH and self.checks[last][0]
        if now < until:
            step = 'wait'
        elif matches < _MIN_MATCHES or not fresh:
            step = 'repeat_page_and_file'
        else:
            step = 'investigate_mismatch'
        return dict(until=until, remaining_seconds=max(0, math.ceil(until - now)), next_step=step,
                    mismatched_attempts=self.mismatch_count, last_reasons=sorted(self.last_changes),
                    recheck_matches_24h=matches, required_matches=_MIN_MATCHES, fresh_current_match=fresh,
                    max_age_seconds_exclusive=_FRESH, investigation_required=True)


def _collect(measurements, history, network, expected, now):
    if len(history) > 8:
        raise VpnError('invalid_arguments')
    observations = {}
    remaining = 32 << 20
    capture_count = 0
    for index, path in enumerate((measurements, *history)):
        data, size = _document(path, remaining, 'captures', 'exits')
        remaining -= size
        if network != data['network_id']:
            raise VpnError('network_mismatch')
        _require(type(data['captures']) is list and capture_count + len(data['captures']) <= 4096)
        capture_count += len(data['captures'])
        # Each file has its own capture table. Never interpret an older index against the current table.
        captures = [_capture(row) for row in data['captures']]
        _require(type(data['exits']) is list and 1 <= len(data['exits']) <= 1000)
        seen = set()
        for row in data['exits']:
            _fields(row, 'exit_id', 'attempts')
            identity = _digest(row['exit_id'])
            _require(identity not in seen)
            seen.add(identity)
            if index == 0:
                observations[identity] = _Observations()
            elif identity not in observations:
                raise VpnError('history_exit_missing')
            observations[identity].add(row['attempts'], captures, expected, now, historical=index > 0)
    return observations


def _history(observations, own_ips, screening, now):
    checks, changes = observations.checks, observations.changes
    recent = [passed for at, (passed, _) in checks.items() if now - at <= _DAY]
    matched = sum(recent)
    common, public = sorted(changes), []
    last = observations.current_latest
    if last is None:
        common.append('measurements_required')
    else:
        passed, echo = checks[last]
        if now - last >= _FRESH:
            common.append('stale_canary')
        if not passed:
            common.append('latest_canary_failed')
        if last - min(checks) < _DAY:
            public.append('observation_24h_required')
        public.extend(_screen(echo, own_ips, screening, now))
    if matched < _MIN_MATCHES:
        common.append('independent_matches_required')
    if len(recent) < 20:
        public.append('checks_20_required')
    if not recent or matched * 10 < len(recent) * 9:
        public.append('success_90_required')
    stats = dict(checks=len(checks), checks_24h=len(recent), matches_24h=matched,
                 history_checks=observations.history_checks, history_excluded=observations.history_excluded,
                 latest_age_seconds=int(now - last) if last is not None else None, excluded=bool(changes),
                 quarantine=observations.quarantine(now))
    return stats, common, public


def report(policy, target, *, app, transport, reference, measurements, history=(), reference_sha256=None):
    """Compare every class for every input position, without assigning a class."""
    result = _report_at(time.time(), policy, target, app=app, transport=transport, reference=reference,
                        measurements=measurements, history=history, reference_sha256=reference_sha256)
    return with_destination(result, policy, target, app, transport)


def with_destination(result, policy, target, app, transport):
    """Keep the original schema-1 simulation checksum reproducible on replay."""
    plan = policy.explain(target, app=app, transport=transport)
    result['when_unavailable'] = plan['when_unavailable']
    result['profile_restriction'] = plan['profile_restriction']
    result['traffic_candidates'] = {name: row['traffic_candidate'] for name, row in plan['classes'].items()}
    return result


def _report_at(now, policy, target, *, app, transport, reference, measurements, history, reference_sha256,
               profile_window=None):
    """Also used to reproduce a saved simulation. Never supplies connection evidence."""
    explanation = policy.explain(target, transport=transport)
    if reference_sha256 is not None and (type(reference_sha256) is not str or not _DIGEST.fullmatch(reference_sha256)):
        raise VpnError('invalid_arguments')
    try:
        network, expected, own_ips, screening = _reference(reference, now, reference_sha256)
    except VpnError as exc:
        if exc.code == 'reference_digest_mismatch':
            raise
        raise VpnError('invalid_reference') from None
    batches = _collect(measurements, history, network, expected, now)
    if profile_window is not None:
        # A vault prompt can cross a threshold after replay. Keep the first
        # possible change across the entire batch out of the public report.
        until = now + _FRESH
        if screening['at'] + _DAY > now:
            until = min(until, screening['at'] + _DAY)
        for observations in batches.values():
            last = observations.current_latest
            if last is not None and last + _FRESH > now:
                until = min(until, last + _FRESH)
            for at in observations.checks:
                if at + _DAY >= now:
                    until = min(until, at + _DAY)
        profile_window.update(policy=policy, ids=tuple(batches), checked_at=now, expires_at=until)
    results = []
    for number, (identity, observations) in enumerate(batches.items(), 1):
        stats, common, public = _history(observations, own_ips, screening, now)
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
                reference_pinned=reference_sha256 is not None,
                screening_age_seconds=int(now - screening['at']), screening_fresh=now - screening['at'] < _DAY,
                rule=explanation['rule'], exits=results)
