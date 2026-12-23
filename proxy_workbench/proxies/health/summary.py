"""Aggregate saved service attempts without exposing targets or error text."""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from urllib.parse import urlsplit

from proxy_workbench.base import diagnostics
from ..checks import probes
from . import transfer as target_health_transfer


_TRANSPORT_ONLY = (probes.TCP, probes.HANDSHAKE, probes.COLLECT_ONLY, 'tcp_open', 'handshake_ok')
_ISSUE_REASONS = ('rate_limit', 'proxy_auth', 'http_5xx', 'http_4xx', 'http_3xx', 'timeout',
                  'dns', 'tls', 'connect', 'assertion', 'response_limit', 'other')


class InvalidIssueQuery(ValueError):
    """A bad filter or service index, distinct from an unavailable saved profile."""


def issue_query(payload):
    fields = {'query', 'scope_digest', 'mode', 'target', 'kind', 'reason', 'offset', 'limit'}
    if not isinstance(payload, dict) or payload.keys() != fields:
        raise InvalidIssueQuery
    target, kind, reason = payload['target'], payload['kind'], payload['reason']
    offset, limit = payload['offset'], payload['limit']
    if (type(target) is not int or target < 0
            or kind not in ('issues', 'failed', 'mixed', 'missing', 'skipped')
            or (reason != '' and (reason not in _ISSUE_REASONS or kind in ('missing', 'skipped')))
            or type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 50):
        raise InvalidIssueQuery
    return dict(target=target, kind=kind, reason=reason, offset=offset, limit=limit)


def checks_transfer(config):
    """Older stored HTTP profiles have no explicit mode."""
    if config.get('kind') in _TRANSPORT_ONLY:
        return False
    mode = probes.resolve_mode(config.get('mode') or probes.SERVICES,
                               base=config.get('base_mode') or config.get('base'))
    return mode.checks_transfer


def _is_non_transfer_mode(name, base=None):
    if type(name) is not str or not name.strip():
        return False
    try:
        return not probes.resolve_mode(name, base=base).checks_transfer
    except (ValueError, TypeError):
        return False


def _transport_only(item):
    if (item.get('kind') in _TRANSPORT_ONLY or item.get('mode') in _TRANSPORT_ONLY
            or item.get('evidence') in ('tcp_open', 'handshake_ok', 'collected')):
        return True
    base = item.get('base_mode') or item.get('base')
    return _is_non_transfer_mode(item.get('mode'), base=base) or _is_non_transfer_mode(item.get('kind'))


def _http_reason(status):
    if status == 429:
        return 'rate_limit'
    if status == 407:
        return 'proxy_auth'
    return {3: 'http_3xx', 4: 'http_4xx', 5: 'http_5xx'}.get(status // 100)


def _http_code(error):
    if (type(error) is str and len(error) == 8 and error.startswith('HTTP_')
            and error[5:].isascii() and error[5:].isdigit()):
        code = int(error[5:])
        return code if 100 <= code <= 599 else None
    return None


_PROBE_ALIASES = {
    'CONNECT_TIMEOUT': ('tcp', 'TCP_TIMEOUT'),
    'HANDSHAKE_TIMEOUT': ('handshake', 'HANDSHAKE_TIMEOUT'),
    'HANDSHAKE_PROTOCOL': ('handshake', 'HANDSHAKE_ERROR'),
    'READ_TIMEOUT': ('target', 'TIMEOUT'),
    'WHOLE_PROBE_TIMEOUT': ('target', 'TIMEOUT'),
    'E_PROBE_CONNECT': ('tcp', 'UNREACHABLE'),
    'ReadError': ('tcp', 'TCP_RESET'),
    'WriteError': ('tcp', 'TCP_RESET'),
    'CloseError': ('tcp', 'TCP_RESET'),
}
_TIMEOUT_CODES = frozenset({'TIMEOUT', 'TCP_TIMEOUT', 'DNS_TIMEOUT', 'HANDSHAKE_TIMEOUT'})
_PRE_HTTP_TIMEOUTS = frozenset({'TCP_TIMEOUT', 'DNS_TIMEOUT', 'HANDSHAKE_TIMEOUT'})
_PRE_HTTP_STAGES = frozenset({'dns', 'tcp', 'handshake', 'tls'})
_ASSERTION_CODES = frozenset({'CONTENT_MISMATCH', 'HASH_MISMATCH', 'BODY_TOO_SMALL',
                              'CONTENT_TYPE', 'JSON_ASSERT'})
_HTTP_FAMILY_MARKERS = frozenset({'HTTP_3XX', 'HTTP_4XX', 'HTTP_5XX'})


def _classify_marker(marker):
    if type(marker) is not str or not marker:
        return '', ''
    if marker in _PROBE_ALIASES:
        return _PROBE_ALIASES[marker]
    return diagnostics.classification(marker)


def _proxy_status_reason(proxy_status, status, explicit_codes, families, has_auth_failed,
                         recorded_stage, outcome, markers):
    if (type(proxy_status) is not int or not 400 <= proxy_status <= 599
            or status is not None
            or any(v != proxy_status for v in explicit_codes)
            or any(f != f'HTTP_{proxy_status // 100}XX' for f in families)
            or (has_auth_failed and proxy_status != 407)):
        return 'other'
    allowed_stages = {None, '', 'handshake', 'tcp'}
    if proxy_status == 407:
        allowed_stages.add('auth')
    if proxy_status == 429:
        allowed_stages.add('rate_limit')
    allowed_outcomes = {None, '', 'proxy_rejected', 'transport_error', 'other'}
    if proxy_status == 407:
        allowed_outcomes.add('proxy_auth')
    if recorded_stage not in allowed_stages or outcome not in allowed_outcomes:
        return 'other'
    for marker in markers:
        m_stage, m_code = _classify_marker(marker)
        if m_stage in ('dns', 'tls', 'assertion') or m_code in _TIMEOUT_CODES or m_code == 'BODY_TOO_LARGE':
            return 'other'
    return 'proxy_auth' if proxy_status == 407 else 'connect'


def _http_status_reason(http_codes, families, recorded_stage, outcome, stage, code):
    if code == 'TIMEOUT':
        return 'timeout'
    if code in _PRE_HTTP_TIMEOUTS or stage in _PRE_HTTP_STAGES or code == 'CONTENT_TRUNCATED':
        return 'other'
    single_status = next(iter(http_codes)) if http_codes else None
    allowed_stages = {None, '', 'target'}
    if single_status == 429 or (not http_codes and families == {'HTTP_4XX'}):
        allowed_stages.add('rate_limit')
    if single_status in (401, 407) or (not http_codes and families == {'HTTP_4XX'}):
        allowed_stages.add('auth')
    if recorded_stage not in allowed_stages:
        return 'other'
    bad_outcomes = ('proxy_rejected', 'transport_error', 'passed', 'assertion',
                    'hash_mismatch', 'verification_required', 'response_limit')
    if outcome in bad_outcomes:
        return 'other'
    if outcome == 'proxy_auth' and single_status != 407 and (http_codes or families != {'HTTP_4XX'}):
        return 'other'
    if outcome == 'rate_limit' and single_status != 429 and (http_codes or families != {'HTTP_4XX'}):
        return 'other'
    if outcome == 'forbidden' and single_status != 403 and (http_codes or families != {'HTTP_4XX'}):
        return 'other'
    if outcome == 'http_5xx' and not ((single_status is not None and single_status // 100 == 5)
                                      or families == {'HTTP_5XX'}):
        return 'other'
    if single_status is not None:
        return _http_reason(single_status) or 'other'
    return next(iter(families)).lower()


def _reason(sample):
    status = sample.get('status')
    proxy_status = sample.get('proxy_status')
    raw_error = sample.get('error')
    raw_error_code = sample.get('error_code')
    raw_code = sample.get('code')
    markers = (raw_error, raw_error_code, raw_code)
    # A legacy row can contain arbitrary JSON. A malformed field must not
    # crash a summary, disappear as a falsey value or confirm an outage.
    if any(v is not None and type(v) is not str for v in
           (*markers, sample.get('stage'), sample.get('error_stage'), sample.get('outcome'))):
        return 'other'
    explicit_codes = {v for v in (_http_code(m) for m in markers) if v is not None}
    if 'RATE_LIMITED' in markers:
        explicit_codes.add(429)
    families = {m for m in markers if m in _HTTP_FAMILY_MARKERS}
    has_auth_failed = 'AUTH_FAILED' in markers
    stages = {sample.get(k) for k in ('error_stage', 'stage') if sample.get(k)}
    if len(stages) > 1:
        return 'other'
    recorded_stage = next(iter(stages), None)
    outcome = sample.get('outcome')

    if proxy_status is not None:
        # CONNECT rejection is a response from the proxy, not the service.
        return _proxy_status_reason(proxy_status, status, explicit_codes, families,
                                    has_auth_failed, recorded_stage, outcome, markers)

    if status is not None and (type(status) is not int or not 100 <= status <= 599):
        return 'other'
    http_codes = set(explicit_codes)
    if status is not None:
        http_codes.add(status)
    if len(http_codes) > 1 or len(families) > 1:
        return 'other'
    if families and http_codes and f'HTTP_{next(iter(http_codes)) // 100}XX' not in families:
        return 'other'
    if has_auth_failed and ((http_codes and not http_codes <= {401, 407})
                            or (families and families != {'HTTP_4XX'})):
        return 'other'

    # A configured target can accept a non-2xx response. A subsequent body
    # check can still fail, independently of that accepted status.
    error = raw_error_code or raw_error or raw_code
    stage, code = _classify_marker(error)
    if code in _ASSERTION_CODES:
        return 'assertion'
    if code == 'BODY_TOO_LARGE':
        return 'response_limit'

    if http_codes or families:
        # A timeout while consuming an accepted response supersedes its status.
        return _http_status_reason(http_codes, families, recorded_stage, outcome, stage, code)

    if code in _TIMEOUT_CODES:
        return 'timeout'
    if code == 'AUTH_FAILED':
        return 'proxy_auth'
    if stage == 'tcp' and recorded_stage == 'dns':
        stage = 'dns'
    elif code in ('', 'UNKNOWN_FAILURE') and recorded_stage in ('dns', 'tls', 'tcp', 'handshake', 'assertion'):
        stage = recorded_stage
    return {'rate_limit': 'rate_limit', 'dns': 'dns', 'tls': 'tls', 'tcp': 'connect',
            'handshake': 'connect', 'assertion': 'assertion'}.get(stage, 'other')


def _attempts(samples, size):
    """Legacy unnumbered attempts stand alone. A repeated pair has no winner."""
    numbered = {}
    for sample in samples:
        if not isinstance(sample, dict):
            continue
        target = sample.get('target')
        if type(target) is not int or not 0 <= target < size:
            continue
        if 'attempt' not in sample:
            if type(sample.get('ok')) is bool and not _transport_only(sample):
                yield sample
            continue
        attempt = sample['attempt']
        if type(attempt) is int and attempt > 0:
            key = target, attempt
            numbered[key] = None if key in numbered else sample
    for sample in numbered.values():
        if sample is not None and type(sample.get('ok')) is bool and not _transport_only(sample):
            yield sample


def valid_attempts(row, config):
    """Return attempts in stored order, with invalid or duplicate slots left empty."""
    samples = row.get('samples')
    if not isinstance(samples, list):
        return []
    targets = config.get('targets')
    if not isinstance(targets, list) or not targets or _transport_only(row):
        return [None] * len(samples)
    try:
        if not checks_transfer(config):
            return [None] * len(samples)
    except (ValueError, TypeError):
        return [None] * len(samples)
    # _attempts yields the original dicts; use identity so differently numbered
    # attempts with equal outcomes remain distinct and keep their input order.
    valid = {id(sample) for sample in _attempts(samples, len(targets))}
    return [sample if id(sample) in valid else None for sample in samples]


def attempt_outcomes(row, config):
    """A successful HTTP status alone does not establish a successful check."""
    return [('passed' if sample['ok'] else _reason(sample)) if sample is not None else None
            for sample in valid_attempts(row, config)]


_REFUSALS = {429: 'rate_limit', 502: 'http_502', 503: 'http_503', 504: 'http_504'}


def _consistent_refusal(item, status, *, direct=False):
    """All available fields must describe the same rejected HTTP response."""
    stages = (None, 'target', 'rate_limit') if status == 429 else (None, 'target')
    code = 'RATE_LIMITED' if status == 429 else ('TARGET_OUTAGE' if direct else 'HTTP_5XX')
    return (item.get('proxy_status') is None and item.get('budget_limited', False) is False
            and item.get('outcome') in (None, _http_reason(status))
            and all(item.get(key) in stages for key in ('error_stage', 'stage'))
            and all(item.get(key) in (None, '', f'HTTP_{status}', code)
                    for key in ('error', 'error_code', 'code')))


def _control_result(control, url, row, control_at, now):
    """Use only the original, matching HTTP probe and contemporaneous device checks."""
    if control is None:
        return 'missing'
    from ..checks.engine import TARGET_OUTAGE_WINDOW_S

    checked, until = row.get('checked_at'), row.get('valid_until')
    if any(type(t) not in (int, float) or not 0 < t < 2**53 for t in (now, checked, control_at)):
        return 'invalid'
    if (not 0 <= now - control_at <= TARGET_OUTAGE_WINDOW_S
            or not 0 <= now - checked <= TARGET_OUTAGE_WINDOW_S
            or until is not None and (type(until) not in (int, float) or not now < until < 2**53)):
        return 'stale'
    if isinstance(control, diagnostics.ControlVerdict):
        control = vars(control)
    if type(control) is not dict:
        return 'invalid'
    probes = control.get('probes')
    if (type(probes) not in (tuple, list) or type(control.get('checked')) is not int
            or type(control.get('limit')) is not int or not len(probes) == control['checked'] <= control['limit']
            or any(type(p) is not dict or type(p.get('ok')) is not bool for p in probes)):
        return 'invalid'
    device_checks = diagnostics.CONTROL_CHECKS
    if len(probes) < len(device_checks) or any(
            p.get('kind') != required.kind or p.get('target') != required.target
            for p, required in zip(probes, device_checks)):
        return 'incomplete'
    # A device failure applies even when the budget ended before the HTTP check.
    if not all(p['ok'] for p in probes[:len(device_checks)]):
        return 'device_network' if control.get('state') == 'device_network' else 'invalid'
    matches = [p for p in probes if p.get('kind') == 'http' and p.get('target') == url]
    if len(matches) != 1:
        return 'incomplete'
    if (any(p.get('budget_limited', False) is not False or p.get('socks5_rep') is not None for p in probes)
            or any(p.get(key) is not None for p in probes[:len(device_checks)]
                   for key in ('code', 'error', 'error_code', 'proxy_status', 'status'))
            or any(p.get('kind') != 'http' for p in probes[len(device_checks):])):
        return 'invalid'
    probe = matches[0]
    status = probe.get('status')
    if (type(status) is not int or not target_health_transfer.target_response(probe)
            or probe.get('tls_verified', True) is not True):
        return 'incomplete'
    if control.get('state') == 'ok' and probe['ok'] and 200 <= status < 400:
        return 'reachable'
    if (control.get('state') == 'target_outage' and not probe['ok'] and status in _REFUSALS
            and _consistent_refusal(probe, status, direct=True)):
        # ControlVerdict.code describes the first failed URL, which can differ
        # from the one under review in a multi-service control.
        expected_code = 'RATE_LIMITED' if status == 429 else 'TARGET_OUTAGE'
        first_bad = next(p for p in probes if not p['ok'])
        if first_bad is probe and control.get('code') not in (
                None, f'HTTP_{status}', expected_code):
            return 'inconclusive'
        if first_bad is not probe and control.get('code') in ('DEVICE_NETWORK_DOWN', 'DEVICE_DNS_FAILURE'):
            return 'inconclusive'
        return _REFUSALS[status]
    return 'inconclusive'


def _series_reason(sample, accepted):
    """A generic bucket or a failed check of an accepted body cannot prove a refusal."""
    if sample['ok']:
        return 'passed'
    reason = _reason(sample)
    if reason not in ('rate_limit', 'http_5xx'):
        return reason
    status = sample.get('status')
    if status is None:
        status = (_http_code(sample.get('error')) or _http_code(sample.get('error_code'))
                  or _http_code(sample.get('code')))
    if type(status) is not int or status not in _REFUSALS:
        return 'other' if reason == 'rate_limit' else reason
    if status in accepted or not _consistent_refusal(sample, status):
        return 'other'
    return _REFUSALS[status]


def _summary_agrees(row, target, url, observed, finding):
    """An optional engine summary can contradict the samples, never replace them."""
    recorded = row.get('probe_targets')
    if recorded is None:
        return True
    if type(recorded) is not list or target >= len(recorded) or type(recorded[target]) is not dict:
        return False
    item = recorded[target]
    status = next(key for key, value in _REFUSALS.items() if value == finding)
    successes = item.get('successes', 0)
    attempts = item.get('attempts', observed)
    reliability = item.get('reliability')
    outcomes = item.get('outcomes')
    return (item.get('url') == url and item.get('ok', False) is False
            and item.get('skipped', False) is False
            and type(successes) is int and successes == 0
            and type(attempts) is int and attempts == observed
            and (reliability is None or (type(reliability) in (int, float) and reliability == 0))
            and (outcomes is None or (type(outcomes) is dict and outcomes == {_http_reason(status): observed}))
            and item.get('status') in (None, status) and _consistent_refusal(item, status))


def assess_series(row, config, target, *, now, control=None, control_at=None):
    """Explain one target's saved series. Never perform a direct control or retry.

    A control is an existing diagnostics.ControlVerdict or its to_dict() result.
    All times are Unix seconds. Only numbered slots within this profile count.
    """
    if not isinstance(row, dict) or not isinstance(config, dict):
        raise InvalidIssueQuery
    targets = config.get('targets')
    if (type(target) is not int or type(targets) is not list or not 0 <= target < len(targets)
            or type(targets[target]) is not dict or type(targets[target].get('url')) is not str
            or not targets[target]['url'].strip()):
        raise InvalidIssueQuery
    direct = _control_result(control, targets[target]['url'], row, control_at, now)
    return _series(row, config, target, direct)


def _series(row, config, target, direct, *, engine=False):
    planned = config.get('attempts')
    if type(planned) is not int or not 1 <= planned <= 100:
        planned = None
    counts = {}
    profile = config['targets'][target]
    accepted = profile.get('statuses', ())
    if 'statuses' in profile:
        if (type(accepted) not in (list, tuple) or not accepted
                or any(type(s) is not int or not 100 <= s <= 599 for s in accepted)):
            raise InvalidIssueQuery
        accepted = frozenset(accepted)
    uncertain = row.get('last_observation_state', 'measured') != 'measured'
    for index, sample in enumerate(valid_attempts(row, config)):
        if sample is None:
            raw = row['samples'][index]
            if not isinstance(raw, dict) or type(raw.get('target')) is not int or raw['target'] == target:
                uncertain = True
            continue
        if sample['target'] != target:
            continue
        # A saved diagnostic bundle can retain the attempts without the
        # original plan. Count them, but never infer completeness from them.
        if 'attempt' not in sample or (planned is not None and sample['attempt'] > planned):
            uncertain = True
            continue
        reason = _series_reason(sample, accepted)
        counts[reason] = counts.get(reason, 0) + 1
    observed = sum(counts.values())
    complete = not uncertain and observed == planned
    attribution = 'unknown'
    if not complete:
        finding = 'incomplete'
    elif counts.keys() <= {'connect', 'timeout', 'dns', 'tls', 'proxy_auth'}:
        finding = 'connection'
        attribution = 'connection'
    elif len(counts) != 1:
        finding = 'mixed'
    else:
        finding = next(iter(counts))
        if (finding in _REFUSALS.values() and observed >= 2 and direct == finding
                and row.get('aborted', False) is False
                and type(row.get('requests', 0)) is int
                and row.get('requests', len(row['samples'])) == len(row['samples'])
                and all(target_health_transfer.target_response(s) and s.get('tls_verified', True) is True
                        for s in row['samples'] if s.get('target') == target)
                and _summary_agrees(row, target, profile['url'], observed, finding)):
            summary = row['probe_targets'][target] if row.get('probe_targets') else {}
            if target_health_transfer.target_response(summary) and summary.get('tls_verified', True) is True:
                attribution = 'target'
    report = dict(target=target, planned=planned, observed=observed, counts=counts, complete=complete,
                  finding=finding, control=direct, attribution=attribution)
    report['transfer'] = target_health_transfer.review(row, config, report, engine=engine)
    return report


def outage_evidence(row, config):
    """Classify one saved measurement, without extending a batch stop to its queue.

    A service response is a retry candidate, not confirmation of a global
    outage. Require one consistent failed target and a matching saved plan.
    """
    if row.get('last_observation_state') != 'measured':
        return 'other'
    if row.get('check_passed') is True:
        return 'passed'
    samples = valid_attempts(row, config)
    if not samples:
        return 'transport' if row.get('error') == 'UNREACHABLE' else 'other'
    if None in samples:
        return 'other'
    failed = [sample for sample in samples if not sample['ok']]
    reasons = {_reason(sample) for sample in failed}
    if 'rate_limit' in reasons:
        return 'rate_limit'
    if failed and reasons <= {'connect', 'proxy_auth', 'dns', 'tls', 'timeout'}:
        return 'transport'
    if (reasons != {'http_5xx'} or row.get('check_passed') is not False
            or row.get('is_working') is True or row.get('requests') != len(samples)):
        return 'other'
    targets = config['targets']
    saved = row.get('probe_targets')
    if (not isinstance(saved, list) or len(saved) != len(targets)
            or any(not isinstance(item, dict) or item.get('url') != rule.get('url')
                   for item, rule in zip(saved, targets))):
        return 'other'
    index = failed[0]['target']
    status = failed[0].get('status')
    if (type(status) is not int or status not in (502, 503, 504)
            or status in targets[index]['statuses']
            or any(item['target'] != index or item.get('status') != status
                   or item.get('socks5_rep') is not None or not _consistent_refusal(item, status)
                   for item in failed)
            or any(item['ok'] and item['target'] == index for item in samples)
            or any(type(item.get('attempt')) is not int or item['attempt'] > config['attempts']
                   for item in samples)
            or not _summary_agrees(row, index, targets[index]['url'], len(failed), _REFUSALS[status])):
        return 'other'
    return _REFUSALS[status]


def issue(row, size, target, kind, reason):
    """Project only one service's counts, using the same attempts as the aggregate."""
    attempts = successes = 0
    reasons = {}
    samples = row.get('samples')
    if isinstance(samples, list) and not _transport_only(row):
        for sample in _attempts(samples, size):
            if sample['target'] != target:
                continue
            attempts += 1
            if sample['ok']:
                successes += 1
            else:
                code = _reason(sample)
                reasons[code] = reasons.get(code, 0) + 1
    if not attempts:
        actual = 'skipped' if row.get('aborted') is True else 'missing'
    elif reasons:
        actual = 'mixed' if successes else 'failed'
    else:
        return None
    if actual != kind and not (kind == 'issues' and reasons):
        return None
    if reason and reason not in reasons:
        return None
    revision = row.get('access_revision')
    return dict(proxy=row['proxy'], kind=actual, attempts=attempts, successes=successes, reasons=reasons,
                access_revision=revision if type(revision) is int else None)


def summarize(matches, size, mode, *, attempts=None, minimum=None):
    """Classify each row once and combine two target bitsets per unique address.

    A supplied minimum (including zero) requests the threshold breakdown.
    Profiles without a known attempt budget return null for this field.
    """
    thresholds = None
    if minimum is not None and type(attempts) is int and 1 <= attempts <= 100 and 1 <= size <= 20:
        from ..results.thresholds import Thresholds
        thresholds = Thresholds(size, attempts, minimum)
    targets = [dict(target=i, passed_rows=0, failed_rows=0, mixed_rows=0,
                    missing_rows=0, skipped_rows=0, attempts=0, successes=0,
                    comparable=0, isolated=0, signal=False, reasons={}) for i in range(size)]
    addresses = {}
    rows = aborted_rows = invalid = 0
    for row, _, _ in matches:
        rows += 1
        aborted = row.get('aborted') is True
        aborted_rows += aborted
        samples = row.get('samples')
        passed = failed = 0
        row_invalid = 0
        if thresholds is not None:
            passes, failures = [0] * size, [0] * size
            unnumbered = excess = 0
        if isinstance(samples, list):
            row_invalid = len(samples)
            if samples and not _transport_only(row):
                for sample in _attempts(samples, size):
                    row_invalid -= 1
                    index = sample['target']
                    # The original diagnostics include legacy and out-of-range
                    # attempts. Only numbered slots in the saved plan count here.
                    if thresholds is not None:
                        attempt = sample.get('attempt')
                        if attempt is None:
                            unnumbered += 1
                        elif attempt > attempts:
                            excess += 1
                        elif sample['ok']:
                            passes[index] += 1
                        else:
                            failures[index] += 1
                    item = targets[index]
                    item['attempts'] += 1
                    if sample['ok']:
                        item['successes'] += 1
                        passed |= 1 << index
                    else:
                        failed |= 1 << index
                        reason = _reason(sample)
                        reasons = item['reasons']
                        reasons[reason] = reasons.get(reason, 0) + 1
        elif samples is not None:
            row_invalid = 1
        invalid += row_invalid
        if thresholds is not None:
            thresholds.observe(passes, failures, invalid=row_invalid + excess, unnumbered=unnumbered)

        measured = passed | failed
        for index, item in enumerate(targets):
            bit = 1 << index
            if passed & bit:
                item['mixed_rows' if failed & bit else 'passed_rows'] += 1
            elif failed & bit:
                item['failed_rows'] += 1
            else:
                item['skipped_rows' if aborted else 'missing_rows'] += 1

        # A sole successful target cannot serve as its own comparison. A
        # success from a different measurement cannot serve as a peer either.
        peers = 0
        if passed:
            peers = measured if passed & (passed - 1) else measured & ~passed
        proxy = row['proxy']
        addresses[proxy] = addresses.get(proxy, 0) | passed | (peers << size)

    for flags in addresses.values():
        comparable = flags >> size
        while comparable:
            bit = comparable & -comparable
            item = targets[bit.bit_length() - 1]
            item['comparable'] += 1
            if not flags & bit:
                item['isolated'] += 1
            comparable ^= bit
    for item in targets:
        item['signal'] = item['comparable'] >= 5 and 5 * item['isolated'] >= 4 * item['comparable']
    result = dict(mode=mode, rows=rows, addresses=len(addresses), aborted_rows=aborted_rows,
                  invalid_samples=invalid, targets=targets)
    if minimum is not None:
        result['thresholds'] = thresholds.result() if thresholds is not None else None
    return result


# Offline evidence files -------------------------------------------------------

def _timestamp(value):
    return type(value) in (float, int) and 0 < value < 2**53


def _check_targets(targets):
    if type(targets) is not list or not 1 <= len(targets) <= 20:
        raise ValueError
    for target in targets:
        url = target.get('url') if type(target) is dict else None
        if type(url) is not str or len(url) > 4096 or not url.isprintable() or url != url.strip():
            raise ValueError
        parts = urlsplit(url)
        if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
                or parts.port == 0 or '\\' in url):
            raise ValueError


def _check_control(control):
    if (type(control) is not dict or control.keys() - {'state', 'checked', 'limit', 'code', 'reason', 'probes'}
            or control.get('state') not in ('skipped', 'unknown', 'device_network', 'target_outage', 'ok')
            or type(control.get('probes')) is not list or type(control.get('checked')) is not int
            or type(control.get('limit')) is not int or len(control['probes']) > 22
            or not len(control['probes']) == control['checked'] <= control['limit']):
        raise ValueError
    for probe in control['probes']:
        status = probe.get('status') if type(probe) is dict else None
        if (type(probe) is not dict or probe.get('kind') not in ('resolve', 'connect', 'http')
                or type(probe.get('target')) is not str or type(probe.get('ok')) is not bool
                or status is not None and (type(status) is not int or not 100 <= status <= 599)
                or probe.get('code') is not None and type(probe['code']) is not str):
            raise ValueError


def _review_row(row, config, now, control, control_at, *, engine=False, control_target=None):
    if (type(row) is not dict or type(row.get('samples')) is not list or len(row['samples']) > 2020
            or not _timestamp(row.get('checked_at'))
            or row.get('valid_until') is not None and not _timestamp(row['valid_until'])):
        raise ValueError
    recorded = row.get('probe_targets')
    if recorded is not None:
        _check_targets(recorded)
    if config and recorded and [t['url'] for t in recorded] != [t['url'] for t in config['targets']]:
        raise ValueError
    targets = config['targets'] if config else recorded
    size = len(targets) if targets else 20
    actual = [0] * size
    for sample in row['samples']:
        if (type(sample) is not dict or type(sample.get('ok')) is not bool
                or type(sample.get('target')) is not int or not 0 <= sample['target'] < size
                or 'attempt' in sample and (type(sample['attempt']) is not int or not 1 <= sample['attempt'] <= 101)):
            raise ValueError
        actual[sample['target']] += 1
        for key in ('status', 'proxy_status'):
            value = sample.get(key)
            if value is not None and (type(value) is not int or not 100 <= value <= 599):
                raise ValueError
        for key in ('error', 'error_code', 'error_stage', 'code', 'stage', 'outcome', 'mode', 'kind', 'evidence'):
            if sample.get(key) is not None and type(sample[key]) is not str:
                raise ValueError
    if recorded and any('attempts' in item and (type(item['attempts']) is not int or item['attempts'] != count)
                        for item, count in zip(recorded, actual)):
        raise ValueError
    if config is None:
        # Bundles record work done, not the planned budget. Older rows may
        # only have service numbers. Never invent URLs or reuse a control.
        if not targets:
            size = max((s['target'] for s in row['samples']), default=-1) + 1
        unbound = dict(targets=targets or [{} for _ in range(size)], mode=row.get('mode'))
        return [_series(row, unbound, index, 'missing') for index in range(size)]
    return [_series(row, config, index, _control_result(control, profile['url'], row, control_at, now)
                    if control_target in (None, index) else 'missing',
                    engine=engine) for index, profile in enumerate(targets)]


def _check_profile(config):
    if (type(config) is not dict or type(config.get('attempts')) is not int
            or not 1 <= config['attempts'] <= 100 or not checks_transfer(config)):
        raise ValueError
    _check_targets(config.get('targets'))


def _check_pair(entry, config):
    if type(entry) is not dict or set(entry) not in ({'row'}, {'row', 'control', 'control_at'}):
        raise ValueError
    if 'control' in entry:
        if not _timestamp(entry['control_at']) or any('***' in t['url'] for t in config['targets']):
            raise ValueError
        _check_control(entry['control'])
    return entry['row'], entry.get('control'), entry.get('control_at')


def service_evidence(document, *, now):
    """Review an offline diagnostics bundle, paired result or historical series."""
    if type(document) is not dict or not _timestamp(now):
        raise ValueError
    if type(document.get('version')) is int and document['version'] == 2:
        return _review_history(document, now)
    config = control = control_at = None
    if 'schema_version' in document:
        sample = document.get('rows')
        fields = {'schema_version', 'product', 'created_at', 'environment', 'policy', 'status', 'job',
                  'sources', 'funnel', 'control', 'zero_result', 'rows'}
        if (document.keys() - fields or type(document['schema_version']) is not int
                or document['schema_version'] != diagnostics.BUNDLE_SCHEMA_VERSION
                or document.get('product') != 'Proxy Workbench' or not _timestamp(document.get('created_at'))
                or type(sample) is not dict or set(sample) != {'items', 'sampled', 'total'}
                or type(sample['items']) is not list or type(sample['sampled']) is not int
                or type(sample['total']) is not int or not 1 <= len(sample['items']) <= diagnostics.DEFAULT_BUNDLE_SAMPLE
                or not len(sample['items']) == sample['sampled'] <= sample['total'] < 2**53):
            raise ValueError
        # The bundle creation time is not the time of its optional control.
        if 'control' in document:
            _check_control(document['control'])
        rows, total = sample['items'], sample['total']
    else:
        if type(document.get('version')) is not int or document['version'] != 1:
            raise ValueError
        config = document.get('config')
        _check_profile(config)
        entry = {k: v for k, v in document.items() if k not in ('version', 'config')}
        row, control, control_at = _check_pair(entry, config)
        rows, total = [row], 1
    measurements = [_review_row(row, config, now, control, control_at) for row in rows]
    return dict(version=1, total=total, sampled=len(rows), measurements=measurements)


# Historical conclusions never modify the saved verdicts or the live outage guard.
def _clean_success(item, accepted):
    return (type(item.get('status')) is int and item['status'] in accepted
            and item.get('outcome') in (None, 'passed')
            and item.get('stage') in (None, 'target') and item.get('error_stage') is None
            and item.get('budget_limited', False) is False
            and all(item.get(k) is None for k in
                    ('proxy_status', 'socks5_rep', 'code', 'error', 'error_code')))


def _confirmed_success(row, profile, target, observed):
    """A transfer flag alone cannot establish recovery after a confirmed refusal."""
    accepted = set(profile.get('statuses', range(200, 300)))
    if not all(_clean_success(s, accepted) for s in row['samples'] if s['target'] == target):
        return False
    if row.get('probe_targets') is None:
        return True
    item = row['probe_targets'][target]
    successes = item.get('successes', observed)
    reliability = item.get('reliability', 1)
    return (item.get('ok') is True and item.get('skipped', False) is False
            and type(successes) is int and successes == observed
            and type(reliability) in (int, float) and reliability == 1
            and item.get('outcomes', {'passed': observed}) == {'passed': observed}
            and _clean_success(item, accepted))


def _history_signal(entry, profile, report):
    finding, direct = report['finding'], report['control']
    if not report['complete']:
        return 'incomplete'
    if finding == 'mixed':
        return 'unstable'
    if direct == 'device_network':
        return 'device_network' if finding == 'connection' else 'conflict'
    if direct in ('missing', 'incomplete', 'invalid', 'stale', 'inconclusive'):
        return 'control_' + direct
    target = report['target']
    if direct == 'reachable':
        control = entry['control']
        probe = next(p for p in control['probes'] if p['kind'] == 'http' and p['target'] == profile['url'])
        if (control.get('code') is not None or not all(p['ok'] for p in control['probes'])
                or not _clean_success(probe, profile.get('statuses', range(200, 300)))):
            return 'conflict'
        if finding == 'connection':
            return 'connection'
        if finding == 'passed' and _confirmed_success(entry['row'], profile, target, report['observed']):
            return 'passed'
    if report['attribution'] == 'target':
        if any(s.get('socks5_rep') is not None for s in entry['row']['samples'] if s['target'] == target):
            return 'conflict'
        return finding
    if finding in _REFUSALS.values() and report['observed'] < 2:
        return 'insufficient_attempts'
    return 'conflict'


def _history_windows(intervals, seconds):
    """Anchor a window at its first observation. Never split a paired control."""
    windows = []
    boundary = 0
    for start, end, index in sorted(intervals):
        if not windows or start > boundary:
            boundary = start + seconds
            windows.append([])
        # Overlapping control/measurement pairs cannot prove separate events.
        boundary = max(boundary, end)
        windows[-1].append(index)
    return windows


_GATEWAYS = {'http_502', 'http_503', 'http_504'}


def _window_findings(windows, signals, *, times=None, observed=False):
    """Collapse all the observations in a window before inferring any event."""
    known_values = _GATEWAYS | {'passed', 'connection', 'device_network', 'unstable', 'rate_limit'}
    if observed:
        known_values.add('repeated_interruption')
    timeline = []
    for indices in windows:
        values = {signals[i] for i in indices}
        known = values & known_values
        if len(known) > 1 or 'unstable' in known:
            finding = 'unstable'
        elif values != known:
            finding = 'unknown'
        else:
            finding = next(iter(known))
        window = dict(rows=[i + 1 for i in indices], finding=finding, reasons=sorted(values - known))
        if times is not None:
            window.update(start_offset_s=min(times[i] for i in indices), end_offset_s=max(times[i] for i in indices))
        timeline.append(window)
    return timeline


def _events(timeline, failures, *, timed, cause=None):
    """Record events and durations independently for each set of failure signals."""
    incidents = recoveries = 0
    episodes = []
    for window in timeline:
        finding = window['finding']
        event = None
        if finding in failures:
            if incidents == recoveries:
                incidents += 1
                event = 'incident' if incidents == 1 else 'recurrence'
            else:
                event = 'repeated'
        elif finding == 'passed' and incidents > recoveries:
            recoveries += 1
            event = 'recovery'
        if cause is None:
            window['event'] = event
        elif event:
            window['events'][cause] = event
        if timed:
            start, end = window['start_offset_s'], window['end_offset_s']
            if finding in failures:
                if event != 'repeated':
                    episodes.append(dict(first_failure_s=start, time_to_recovery_s=None))
                episodes[-1]['failure_span_s'] = end - episodes[-1]['first_failure_s']
            elif event == 'recovery':
                episodes[-1]['time_to_recovery_s'] = start - episodes[-1]['first_failure_s']
    result = dict(incidents=incidents, recoveries=recoveries)
    if timed:
        result.update(episodes=episodes, recurrences=max(0, incidents - 1))
    return result


def _timeline(windows, signals, *, times=None, observed=False):
    failures = _GATEWAYS | {'connection', 'device_network', 'repeated_interruption'} if observed else _GATEWAYS
    timeline = _window_findings(windows, signals, times=times, observed=observed)
    return dict(windows=timeline, **_events(timeline, failures, timed=times is not None))


def _target_history(target, profile, history, measurements, windows):
    signals = [_history_signal(entry, profile, reports[target])
               for entry, reports in zip(history, measurements)]
    return dict(target=target, **_timeline(windows, signals))


def _comparison_host(url):
    # Reuse the local policy parser to reject ambiguous numeric forms and
    # compare canonical host identities without resolving any names.
    from proxy_workbench.base.route_policy import _host

    try:
        return _host(urlsplit(url).hostname) if url else None
    except ValueError:
        return None


def _path_failure(item):
    """The broad connection bucket also includes auth and post-response errors."""
    if (any(item.get(k) is not None for k in ('status', 'proxy_status', 'socks5_rep'))
            or item.get('budget_limited', False) is not False
            or item.get('outcome') not in (None, 'transport_error', 'other')
            or any(item.get(k) is not None and (type(item[k]) is not str or item[k] not in _PRE_HTTP_STAGES)
                   for k in ('error_stage', 'stage'))):
        return False
    return all(_classify_marker(item[k])[0] in _PRE_HTTP_STAGES
               for k in ('error', 'error_code', 'code') if item.get(k))


def _device_failure(control):
    """A device verdict cannot override a successful or rejected HTTP reply."""
    device = control['probes'][:len(diagnostics.CONTROL_CHECKS)]
    codes = {'resolve': 'DEVICE_DNS_FAILURE', 'connect': 'DEVICE_NETWORK_DOWN'}
    for probe in device:
        expected = None if probe['ok'] else codes[probe['kind']]
        if (probe.get('code') not in (None, expected)
                or any(probe.get(k) is not None for k in ('error', 'error_code'))):
            return False
    first = next(p for p in device if not p['ok'])
    return (control.get('code') in (None, codes[first['kind']])
            and all(p.get('status') is None and p.get('proxy_status') is None
                    for p in control['probes'])
            and all(p['kind'] == 'http' and not p['ok'] and _path_failure(p)
                    for p in control['probes'][len(device):]))


def _comparison_row(entry, profiles, reports):
    """Require one coherent pattern for the whole measurement, including peers."""
    row = entry['row']
    if not all(r['complete'] for r in reports):
        return 'incomplete', None
    if row.get('aborted', False) is not False:
        return 'aborted', None
    for report in reports:
        if report['control'] in ('missing', 'invalid', 'stale'):
            return 'control_' + report['control'], None

    control = entry['control']
    if any(p.get('budget_limited', False) is not False or p.get('socks5_rep') is not None
           for p in control['probes']):
        return 'control_conflict', None
    probes = control['probes'][len(diagnostics.CONTROL_CHECKS):]
    urls = {profile['url']: i for i, profile in enumerate(profiles)}
    if (len(urls) != len(profiles) or len({p['target'] for p in probes}) != len(probes)
            or any(p['kind'] != 'http' or p['target'] not in urls for p in probes)):
        return 'control_conflict', None

    if all(r['finding'] == 'connection' for r in reports):
        if not all(_path_failure(s) for s in row['samples']):
            return 'ambiguous_connection', None
        for item, report in zip(row.get('probe_targets') or (), reports):
            if (not _path_failure(item) or item.get('ok', False) is not False
                    or item.get('skipped', False) is not False or item.get('successes', 0) != 0
                    or item.get('reliability', 0) != 0 or item.get('http_responses', 0) != 0
                    or 'outcomes' in item and item['outcomes'] != {'transport_error': report['observed']}):
                return 'summary_conflict', None
        if all(r['control'] == 'device_network' for r in reports):
            return ('device_network' if _device_failure(control) else 'control_conflict'), None
        outcome = 'connection'
        failed = None
    else:
        failed = None
        outcome = 'passed'
        for i, (profile, report) in enumerate(zip(profiles, reports)):
            if (report['finding'] == 'passed'
                    and _confirmed_success(row, profile, i, report['observed'])):
                continue
            signal = _history_signal(entry, profile, report)
            if signal not in ('http_502', 'http_503', 'http_504') or failed is not None:
                return 'mixed_or_unconfirmed', None
            outcome, failed = signal, i

    # A default saved control has only one HTTP probe. Require a common
    # direct comparator across rows, and honour any additional probes.
    if not probes:
        return 'control_incomplete', None
    direct = set()
    for probe in probes:
        i = urls[probe['target']]
        if i == failed:
            continue
        if (not probe['ok'] or reports[i]['control'] not in ('reachable', 'inconclusive')
                or not _clean_success(probe, profiles[i].get('statuses', range(200, 300)))
                or not 200 <= probe['status'] < 400):
            return 'control_conflict', None
        direct.add(i)
    if failed is None:
        if control['state'] != 'ok' or control.get('code') is not None:
            return 'control_conflict', None
        return outcome, frozenset(direct)
    return outcome, failed


def _compare_patterns(observations, addresses, result, reasons):
    patterns = {kind for kind, _ in observations.values()}
    gateways = {'http_502', 'http_503', 'http_504'}
    reasons.update(patterns - gateways - {'connection', 'passed', 'device_network'})
    if reasons:
        return
    if patterns == {'device_network'}:
        result['finding'] = 'device_network'
        reasons.add('device_check_and_all_paths_failed')
    elif patterns <= gateways and len(set(observations.values())) == 1:
        status, target = next(iter(observations.values()))
        result.update(finding='target', target=target)
        reasons.update((status, 'direct_refusal_and_peers_passed'))
    elif patterns <= {'connection', 'passed'}:
        common_controls = frozenset.intersection(*(direct for _, direct in observations.values()))
        if not common_controls:
            reasons.add('no_common_control')
            return
        failed = [i for i, (kind, _) in observations.items() if kind == 'connection']
        failed_hosts = {addresses[i] for i in failed}
        passed_hosts = {addresses[i] for i, (kind, _) in observations.items() if kind == 'passed'}
        if not failed:
            result['finding'] = 'passed'
            reasons.add('all_paths_passed')
        elif len(failed_hosts) == 1 and failed_hosts.isdisjoint(passed_hosts):
            result.update(finding='single_address', failed_rows=[i + 1 for i in failed])
            reasons.add('direct_and_other_addresses_passed')
        else:
            reasons.add('multiple_or_inconsistent_paths')
    else:
        reasons.add('inconsistent_observations')


def _compare_history(config, history, measurements, intervals, windows):
    from ..checks.engine import TARGET_OUTAGE_HOSTS, TARGET_OUTAGE_WINDOW_S, normalize_custom

    profiles = config['targets']
    hosts = {_comparison_host(p['url']) for p in profiles}
    addresses = [_comparison_host(normalize_custom(entry['row'].get('proxy'))) for entry in history]
    origin = min(start for start, _, _ in intervals)
    comparisons = []
    for indices in windows:
        start = min(intervals[i][0] for i in indices)
        end = max(intervals[i][1] for i in indices)
        endpoints = {addresses[i] for i in indices}
        reasons = set()
        result = dict(rows=[i + 1 for i in indices], start_offset_s=start - origin, end_offset_s=end - origin,
                      endpoint_hosts=len(endpoints - {None}), target_hosts=len(hosts - {None}),
                      finding='unknown')
        if None in hosts or None in endpoints:
            reasons.add('unidentified_host')
        if result['target_hosts'] < 2:
            reasons.add('insufficient_target_hosts')
        if result['endpoint_hosts'] < TARGET_OUTAGE_HOSTS:
            reasons.add('insufficient_endpoint_hosts')
        if config['attempts'] < 2:
            reasons.add('insufficient_attempts')
        if end - start > TARGET_OUTAGE_WINDOW_S:
            reasons.add('extended_window')
        if len({history[i].get('control_at') for i in indices} - {None}) < 2:
            reasons.add('insufficient_control_times')

        observations = {i: _comparison_row(history[i], profiles, measurements[i]) for i in indices}
        _compare_patterns(observations, addresses, result, reasons)
        result['reasons'] = sorted(reasons)
        comparisons.append(result)
    return comparisons


def _review_history(document, now):
    from . import connectivity as target_health_connectivity, diagnosis as target_health_diagnosis
    from ..checks.engine import TARGET_OUTAGE_WINDOW_S, row_fresh

    if set(document) != {'version', 'config', 'history'}:
        raise ValueError
    config, history = document['config'], document['history']
    _check_profile(config)
    if type(history) is not list or not 1 <= len(history) <= diagnostics.DEFAULT_BUNDLE_SAMPLE:
        raise ValueError
    measurements, intervals = [], []
    for index, entry in enumerate(history):
        row, control, control_at = _check_pair(entry, config)
        checked = row.get('checked_at') if type(row) is dict else None
        if not _timestamp(checked) or checked > now or control_at is not None and control_at > now:
            raise ValueError
        # Review each pair as of its later observation, never as current evidence.
        at = control_at if control_at is not None else checked
        measurements.append(_review_row(row, config, max(at, checked), control, control_at))
        if abs(at - checked) > TARGET_OUTAGE_WINDOW_S:
            at = checked  # A stale control cannot bridge unrelated measurements.
        intervals.append((min(at, checked), max(at, checked), index))
    windows = _history_windows(intervals, TARGET_OUTAGE_WINDOW_S)
    targets = [_target_history(i, profile, history, measurements, windows)
               for i, profile in enumerate(config['targets'])]
    comparisons = _compare_history(config, history, measurements, intervals, windows)
    connectivity = target_health_connectivity.from_history(config, history, comparisons, TARGET_OUTAGE_WINDOW_S)
    diagnosis = target_health_diagnosis.from_history(config, history, comparisons, connectivity)
    # Keep historical findings intact. Age the complete last window, including
    # its real control times (the grouping intervals omit stale controls).
    diagnosis['latest_window_fresh'] = all(
        'control_at' in entry and now - min(entry['row']['checked_at'], entry['control_at']) <= TARGET_OUTAGE_WINDOW_S
        and row_fresh(entry['row'], now) for entry in (history[i] for i in windows[-1]))
    return dict(version=2, total=len(history), sampled=len(history), measurements=measurements,
                window_seconds=TARGET_OUTAGE_WINDOW_S, targets=targets,
                comparisons=comparisons, connectivity=connectivity, diagnosis=diagnosis)


def _number(text):
    number = float(text)
    if not math.isfinite(number):
        raise ValueError
    return number


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise ValueError
        setattr(namespace, self.dest, True if self.nargs == 0 else values)


def _parser():
    parser = _Parser(prog='proxy-workbench service-evidence', allow_abbrev=False,
                     description='Review saved attempts offline or explicitly authorize one direct HTTPS check.')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--file', action=_Once, metavar='PATH',
                        help='one local JSON file (version 2 includes connectivity history)')
    parser.add_argument('--dns-history', action=_Once, metavar='PATH',
                        help='join saved DNS replies to --batch for your HTTPS service (requires --dns-approved)')
    parser.add_argument('--dns-approved', action=_Once, metavar='PATH',
                        help='separate owner approvals for --dns-history or a DNS --file')
    source.add_argument('--data', action=_Once, metavar='DIR', help='read local job history')
    parser.add_argument('--job-id', action=_Once,
                        help='one recent finished public job (default: latest), or a private job with --digest or --private-control')
    parser.add_argument('--item', action=_Once, type=int, help='one queue position, starting at 1')
    parser.add_argument('--digest', action=_Once, nargs=0,
                        help='explain a saved HTTPS queue offline, including private checks, searches and stored-only '
                             'runs by explicit --job-id')
    parser.add_argument('--batch', action=_Once, nargs=0,
                        help='review saved --data jobs, DNS, TCP, TLS, certificates, HTTP, interrupted reads, '
                             'recovery and IPv4/IPv6 paths')
    parser.add_argument('--recovery', action=_Once, nargs=0, help='trace one --item across saved jobs')
    parser.add_argument('--peers', action=_Once, nargs=0,
                        help='compare --recovery with other addresses and review connectivity using stored controls')
    parser.add_argument('--controls', action=_Once, metavar='PATH', help='saved controls by job for --recovery')
    parser.add_argument('--control', action=_Once, metavar='PATH', help='saved control for one explicit job and item')
    parser.add_argument('--control-at', action=_Once, type=_number, help='original control time in Unix seconds')
    direct = parser.add_mutually_exclusive_group()
    direct.add_argument('--direct-body', action=_Once, metavar='URL',
                        help='confirm the exact first HTTPS URL for a bounded body check on a failed --job-id and --item')
    direct.add_argument('--direct-service', action=_Once, metavar='URL',
                        help='confirm the exact saved HTTPS URL for one status check on a failed item or an approved recovery')
    parser.add_argument('--service', action=_Once, type=int, metavar='N',
                        help='profile service number, starting at 1, for --direct-service or --private-control')
    parser.add_argument('--private-control', action=_Once, metavar='COLLECTION',
                        help='review one private queue and service offline, or read its saved direct comparison')
    parser.add_argument('--confirm-comparison', action=_Once, metavar='SHA256',
                        help='approve the reviewed private comparison with --direct-service, --confirm-owner and --confirm-direct')
    parser.add_argument('--confirm-recovery', action=_Once, nargs=0,
                        help='allow one --direct-service check after a shared HTTP failure and path recovery in this profile')
    parser.add_argument('--confirm-owner', action=_Once, nargs=0,
                        help='confirm you own this service and authorize the check')
    parser.add_argument('--confirm-direct', action=_Once, nargs=0,
                        help='allow direct DNS, TCP and HTTPS outside the proxy, exposing your direct IP')
    return parser


def _decode(raw):
    from proxy_workbench.base.route_policy import unique_fields
    return json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique_fields,
                      parse_constant=_number, parse_float=_number)


def _local_path(path):
    if not path.strip() or '://' in path or path.replace('\\', '/').startswith('//'):
        raise ValueError
    return path


def _saved_observation(record, scope, config, pair, now):
    from proxy_workbench.base.storage import db
    from . import history as target_health_history

    endpoint, at, canonical, _, _, raw, direct_at, payload, finished = record
    if raw and _timestamp(at) and at <= now:
        try:
            row = _decode(raw)
            if (isinstance(row, dict) and row.get('last_observation_state') == 'measured'
                    and row.get('proxy') == canonical and isinstance(canonical, str)
                    and db.endpoint_id(canonical) == endpoint and row.get('endpoint_id') == endpoint
                    and row.get('checked_at') == at and row.get('probe_targets')
                    and all(type(row.get(k)) is type(v) and row[k] == v for k, v in scope.items())):
                evidence = pair or target_health_history.saved_control(
                    scope, config, row, direct_at, payload, now, finished)
                at_control = evidence.get('control_at')
                reports = _review_row(row, config, max(at, at_control or at),
                                      evidence.get('control'), at_control, engine=True,
                                      control_target=evidence.get('target'))
                return row, reports, evidence
        except (ValueError, TypeError, RecursionError, OverflowError):
            pass  # An unreadable observation cannot displace the next position.
    return None, [], pair


def _local_signals(entry, profile, report, *, minimum=2):
    """Keep local test outcomes distinct from corroborated service incidents."""
    row = entry['row']
    index = report['target']
    summary = row['probe_targets'][index]
    samples = [s for s in row['samples'] if s['target'] == index]
    count = len(samples)
    if (not report['complete'] or count < minimum or row.get('aborted', False) is not False
            or type(row.get('requests')) is not int or row['requests'] != len(row['samples'])
            or row.get('valid_until') is not None and row['valid_until'] <= row['checked_at']):
        return 'incomplete', 'incomplete'
    finding = report['finding']
    paired = _history_signal(entry, profile, report)
    if finding == 'mixed':
        return 'unstable', 'unstable'
    method = profile.get('method', 'GET')
    if (any(s.get('tls_verified', True) is not True for s in (row, profile, summary, *samples))
            or any(s.get('method', method) != method for s in samples)
            or summary.get('attempts') != count or summary.get('skipped', False) is not False
            or len(row['probe_targets']) == 1 and finding != 'passed'
            and (row.get('check_passed') is True or row.get('is_working') is True)):
        return 'conflict', 'conflict'
    if finding == 'connection':
        if (not all(_path_failure(s) for s in (*samples, summary))
                or summary.get('ok') is not False or summary.get('successes') != 0
                or summary.get('http_responses', 0) != 0 or summary.get('reliability', 0) != 0
                or summary.get('outcomes', {'transport_error': count}) != {'transport_error': count}):
            return 'ambiguous_connection', 'ambiguous_connection'
        if paired == 'device_network':
            if not _device_failure(entry['control']):
                return 'conflict', 'conflict'
            finding = paired
        return finding, paired
    if (not all(target_health_transfer.target_response(s) for s in (*samples, summary))
            or summary.get('http_responses', count) != count):
        return 'conflict', 'conflict'
    if report['transfer']['finding'] == 'repeated_interruption':
        return 'repeated_interruption', paired
    if finding == 'passed':
        if (not _confirmed_success(row, profile, index, count)
                or any(not 200 <= s['status'] < 400 for s in (*samples, summary))
                or summary['status'] != samples[-1]['status']
                or any(type(s.get('bytes')) is not int or s['bytes'] < 0 for s in samples)
                or summary.get('bytes') != sum(s['bytes'] for s in samples)
                or len(row['probe_targets']) == 1 and (row.get('check_passed') is not True
                                                       or row.get('is_working') is False
                                                       or row.get('successes') != count
                                                       or row.get('outcomes') != {'passed': count}
                                                       or row.get('code') is not None)):
            return 'conflict', 'conflict'
        # A supplied but unusable or contradictory control cannot establish a fix.
        return (finding if paired in ('passed', 'control_missing') else paired), paired
    if finding in _REFUSALS.values():
        if (not _summary_agrees(row, index, profile['url'], count, finding)
                or any(_REFUSALS.get(s.get('status')) != finding for s in samples)):
            return 'conflict', 'conflict'
        return finding, paired
    return 'unsupported', paired


def _check_resumed_reads(target, signals, history, measurements, windows):
    """A shorter successful response cannot show progress beyond a known interruption."""
    pending = 0
    for indices in windows:
        values = {signals[i] for i in indices}
        if 'repeated_interruption' in values:
            pending = max(pending, *(measurements[i][target]['transfer']['received_bytes']
                                     for i in indices if signals[i] == 'repeated_interruption'))
        elif pending and values == {'passed'}:
            if all(s['status'] == 200 and s['bytes'] > pending for i in indices
                   for s in history[i]['row']['samples'] if s['target'] == target):
                pending = 0
            else:
                for i in indices:
                    signals[i] = 'read_progress_unconfirmed'


def _recovery(records, scope, config, controls, now, *, include_later=False, peer_conn=None):
    from ..checks.engine import TARGET_OUTAGE_WINDOW_S

    key = scope['job_id']
    selected, = (record for record_key, record in records if record_key == key)
    anchor, anchor_reports, anchor_pair = _saved_observation(selected, scope, config, controls.get(key, {}), now)
    if not anchor or not isinstance(anchor.get('network_id'), str) or not anchor['network_id'].strip():
        raise ValueError
    history, measurements, intervals, times = [], [], [], []
    peer_rows = []
    for key, record in records:
        at = record[1]
        if not _timestamp(at) or at > (now if include_later else anchor['checked_at']):
            continue
        pair = controls.pop(key, {})
        if key == scope['job_id']:
            row, reports, pair = anchor, anchor_reports, anchor_pair
        elif record[3:5] == selected[3:5]:
            expected = dict(scope, job_id=key, network_id=anchor['network_id'])
            row, reports, pair = _saved_observation(record, expected, config, pair, now)
        else:
            row, reports = None, []
        if not row and pair:
            raise ValueError
        if peer_conn is not None:
            peer_rows.append((key, row, at, pair.get('control_at')))
        history.append(dict(row=row, **pair))
        measurements.append(reports)
        times.append(at)
        direct = pair.get('control_at', at)
        if abs(at - direct) > TARGET_OUTAGE_WINDOW_S:
            direct = at
        intervals.append((min(at, direct), max(at, direct), len(times) - 1))
    if controls:
        raise ValueError
    windows = _history_windows(intervals, TARGET_OUTAGE_WINDOW_S)
    origin = min(times)
    offsets = [at - origin for at in times]
    targets = []
    for i, profile in enumerate(config['targets']):
        signals = [_local_signals(entry, profile, reports[i]) if reports else ('unavailable', 'unavailable')
                   for entry, reports in zip(history, measurements)]
        observed = [local for local, _ in signals]
        service = [paired for _, paired in signals]
        # A direct status cannot prove success if that same read failed or hit its limit.
        if i == 0:
            for index, entry in enumerate(history):
                if (service[index] in ('passed', 'connection') and 'direct_body' in entry
                        and entry['direct_body']['state'] != 'complete'):
                    service[index] = 'conflict'
        _check_resumed_reads(i, observed, history, measurements, windows)
        paired = _timeline(windows, service, times=offsets)
        for window in paired['windows']:
            finding = window['finding']
            window['cause'] = ('target' if finding in _REFUSALS.values() else
                               'path' if finding == 'connection' else
                               'device_network' if finding == 'device_network' else 'unknown')
        targets.append(dict(target=i, observed=_timeline(windows, observed, times=offsets, observed=True),
                            service=paired))
    result = dict(version=2, total=len(records), sampled=len(times),
                  unavailable=len(records) - len(times) + measurements.count([]),
                  window_seconds=TARGET_OUTAGE_WINDOW_S, measurements=measurements, targets=targets)
    if peer_conn is not None:
        from . import batch as target_health_batch
        result['peers'] = target_health_batch.recovery(peer_conn, scope, config, now, peer_rows, origin)
    return result


def _saved_job(args, controls, now, *, dns=None):
    from . import history as target_health_history

    if args.digest:
        from . import digest as target_health_digest
        return target_health_digest.read(_local_path(args.data), args.job_id, now)
    with target_health_history.snapshot(_local_path(args.data), args.job_id) as (conn, scope, profile, keys):
        config = _decode(profile)
        if args.batch:
            from . import batch as target_health_batch
            return target_health_batch.review(conn, scope, config, now, keys=keys, dns=dns)
        _check_profile(config)
        if controls and any('***' in p['url'] for p in config['targets']):
            raise ValueError
        total, records = target_health_history.selection(conn, scope, keys, args.item, recovery=args.recovery)
        if args.recovery:
            return _recovery(records, scope, config, controls, now, peer_conn=conn if args.peers else None)
    measurements = [_saved_observation(record, scope, config, controls.get(key, {}), now)[1]
                    for key, record in records]
    return dict(version=1, total=total, sampled=len(measurements), measurements=measurements,
                first_item=args.item or 1, unavailable=measurements.count([]))


def _controls(raw, args, now):
    if raw is None:
        return {}
    values = _decode(raw)
    if args.control is not None:
        values = {args.job_id: dict(control=values, control_at=args.control_at)}
    if type(values) is not dict or not 1 <= len(values) <= 20:
        raise ValueError
    for pair in values.values():
        if (type(pair) is not dict or set(pair) != {'control', 'control_at'}
                or not _timestamp(pair['control_at']) or pair['control_at'] > now):
            raise ValueError
        _check_control(pair['control'])
    return values


def main(argv=None):
    from proxy_workbench.vpn.conflicts import read_export

    error = 'invalid_arguments'
    try:
        args = _parser().parse_args(argv)
        if (args.file is not None and any(v is not None for v in (args.job_id, args.item, args.control))
                or args.dns_history is not None and (not args.batch or args.dns_approved is None)
                or args.dns_approved is not None and args.file is None and args.dns_history is None
                or args.digest and (args.data is None or args.item is not None or args.batch)
                or args.batch and (args.data is None or args.item is not None)
                or args.recovery and args.item is None
                or args.peers and (not args.recovery or args.control is not None or args.controls is not None)
                or args.controls is not None and (not args.recovery or args.control is not None)
                or args.item is not None and not 1 <= args.item < 2**53
                or (args.control is None) != (args.control_at is None)
                or args.control is not None and not (args.item and args.job_id and _timestamp(args.control_at))):
            raise ValueError
        if args.private_control is not None or args.confirm_comparison is not None:
            from . import local_failures
            from ..own.search import service_control as private_service_control
            try:
                report = private_service_control.run(args)
            except local_failures.LocalFailureError as exc:
                error = exc.code
                raise
            print(json.dumps(report, sort_keys=True))
            return 0
        if (args.direct_body is not None or args.direct_service is not None or args.service is not None
                or args.confirm_owner or args.confirm_direct or args.confirm_recovery):
            from . import local_failures, direct as target_health_direct
            if (not (args.data and args.job_id and args.item and (args.direct_body or args.direct_service)
                     and args.confirm_owner and args.confirm_direct)
                    or (args.direct_service is None) != (args.service is None)
                    or args.confirm_recovery and args.direct_service is None
                    or args.service is not None and not 1 <= args.service <= 20
                    or args.recovery or args.batch or args.digest or args.control is not None):
                raise ValueError
            try:
                report = target_health_direct.measure(_local_path(args.data), args.job_id, args.item,
                                                      args.direct_body or args.direct_service, service=args.service,
                                                      confirm_recovery=bool(args.confirm_recovery))
            except local_failures.LocalFailureError as exc:
                error = exc.code
                raise
            print(json.dumps(report, sort_keys=True))
            return 0
        error = 'file_error'
        if args.file is not None:
            raw = read_export(_local_path(args.file))
            if args.dns_approved is not None:
                from . import dns as target_health_dns
                approved = read_export(_local_path(args.dns_approved))
                error = 'invalid_evidence'
                report = target_health_dns.review(_decode(raw), _decode(approved), now=time.time())
            else:
                error = 'invalid_evidence'
                report = service_evidence(_decode(raw), now=time.time())
        else:
            dns = None
            if args.dns_history is not None:
                from .combined import BatchEvidence
                history = read_export(_local_path(args.dns_history))
                approved = read_export(_local_path(args.dns_approved))
                error = 'invalid_evidence'
                now = time.time()
                dns = BatchEvidence(_decode(history), _decode(approved), now)
                controls = {}
            else:
                path = args.controls if args.controls is not None else args.control
                raw = read_export(_local_path(path)) if path is not None else None
                error = 'invalid_evidence'
                now = time.time()
                controls = _controls(raw, args, now)
            error = 'history_unavailable'
            report = _saved_job(args, controls, now, dns=dns)
    except (ValueError, TypeError, RecursionError, OverflowError, OSError):
        print(json.dumps(dict(error=error)), file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2) if args.digest else json.dumps(report, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
