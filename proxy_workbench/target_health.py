"""Aggregate saved service attempts without exposing targets or error text."""
from __future__ import annotations

from . import diagnostics, probes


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
    mode = probes.resolve_mode(config.get('mode') or probes.SERVICES, base=config.get('base_mode'))
    return mode.checks_transfer


def _transport_only(item):
    return (item.get('kind') in _TRANSPORT_ONLY or item.get('mode') in _TRANSPORT_ONLY
            or item.get('evidence') in ('tcp_open', 'handshake_ok', 'collected'))


def _http_reason(status):
    if status == 429:
        return 'rate_limit'
    if status == 407:
        return 'proxy_auth'
    return {3: 'http_3xx', 4: 'http_4xx', 5: 'http_5xx'}.get(status // 100)


def _http_code(error):
    if (type(error) is str and len(error) == 8 and error.startswith('HTTP_')
            and error[5:].isascii() and error[5:].isdigit()):
        return int(error[5:])
    return None


def _reason(sample):
    status = sample.get('status')
    proxy_status = sample.get('proxy_status')
    recorded = _http_code(sample.get('error'))
    coded = _http_code(sample.get('error_code'))
    if proxy_status is not None:
        # CONNECT rejection is a response from the proxy, not the service.
        if (type(proxy_status) is not int or not 400 <= proxy_status <= 599
                or any(v is not None and (type(v) is not int or v != proxy_status)
                       for v in (status, recorded, coded))):
            return 'other'
        return 'proxy_auth' if proxy_status == 407 else 'connect'
    # A configured target can accept a non-2xx response. A subsequent body
    # check can still fail, independently of that accepted status.
    error = sample.get('error_code') or sample.get('error')
    if error in ('CONTENT_MISMATCH', 'HASH_MISMATCH'):
        return 'assertion'
    if error == 'BODY_TOO_LARGE':
        return 'response_limit'
    if len({v for v in (status, recorded, coded) if type(v) is int}) > 1:
        return 'other'
    # The historical AUTH_FAILED classifier grouped HTTP 401 and 407.
    if status is None and recorded == 401 and error == 'AUTH_FAILED':
        return 'http_4xx'
    # A timeout while consuming an accepted response supersedes its status.
    stage, code = diagnostics.classification(error) if isinstance(error, str) else ('', '')
    if code in ('TIMEOUT', 'TCP_TIMEOUT', 'DNS_TIMEOUT'):
        return 'timeout'
    if type(status) is int:
        reason = _http_reason(status)
        if reason:
            return reason
    # HTTP_401 is a target response, not evidence of proxy authentication.
    explicit = coded if sample.get('error_code') else recorded
    if explicit is not None:
        return _http_reason(explicit) or 'other'
    if code == 'AUTH_FAILED':
        return 'proxy_auth'
    if code in ('HTTP_3XX', 'HTTP_4XX', 'HTTP_5XX'):
        return code.lower()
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


def _control_result(control, url, row, control_at, now):
    """Use only the original, matching HTTP probe and contemporaneous device checks."""
    if control is None:
        return 'missing'
    from .proxytool import TARGET_OUTAGE_WINDOW_S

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
    if len(probes) <= len(device_checks) or any(
            p.get('kind') != required.kind or p.get('target') != required.target
            for p, required in zip(probes, device_checks)):
        return 'incomplete'
    matches = [p for p in probes if p.get('kind') == 'http' and p.get('target') == url]
    if len(matches) != 1:
        return 'incomplete'
    if not all(p['ok'] for p in probes[:len(device_checks)]):
        return 'device_network' if control.get('state') == 'device_network' else 'invalid'
    probe = matches[0]
    status = probe.get('status')
    if type(status) is not int or probe.get('proxy_status') is not None:
        return 'incomplete'
    if control.get('state') == 'ok' and probe['ok'] and 200 <= status < 400:
        return 'reachable'
    if control.get('state') == 'target_outage' and not probe['ok']:
        if status == 429 and probe.get('code') in (None, 'RATE_LIMITED', 'HTTP_429'):
            return 'rate_limit'
        if status == 503 and probe.get('code') in (None, 'TARGET_OUTAGE', 'HTTP_503'):
            return 'http_503'
    return 'inconclusive'


def _series_reason(sample):
    """Do not infer a 429/503 rejection from a generic bucket or a partial body."""
    if sample['ok']:
        return 'passed'
    reason = _reason(sample)
    if reason not in ('rate_limit', 'http_5xx'):
        return reason
    status = sample.get('status')
    if status is None:
        status = _http_code(sample.get('error')) or _http_code(sample.get('error_code'))
    if type(status) is not int or status not in (429, 503):
        return 'other' if reason == 'rate_limit' else reason
    code = 'RATE_LIMITED' if status == 429 else 'HTTP_5XX'
    stages = (None, 'target', 'rate_limit') if status == 429 else (None, 'target')
    if (sample.get('error_stage') not in stages
            or sample.get('outcome') not in (None, reason)
            or any(sample.get(key) not in (None, '', f'HTTP_{status}', code)
                   for key in ('error', 'error_code'))):
        return 'other'
    return 'rate_limit' if status == 429 else 'http_503'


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
    planned = config.get('attempts')
    if type(planned) is not int or not 1 <= planned <= 100:
        planned = None
    counts = {}
    uncertain = row.get('last_observation_state', 'measured') != 'measured'
    for index, sample in enumerate(valid_attempts(row, config)):
        if sample is None:
            raw = row['samples'][index]
            if not isinstance(raw, dict) or type(raw.get('target')) is not int or raw['target'] == target:
                uncertain = True
            continue
        if sample['target'] != target:
            continue
        if not planned or 'attempt' not in sample or sample['attempt'] > planned:
            uncertain = True
            continue
        reason = _series_reason(sample)
        counts[reason] = counts.get(reason, 0) + 1
    observed = sum(counts.values())
    complete = not uncertain and observed == planned
    direct = _control_result(control, targets[target]['url'], row, control_at, now)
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
        if finding in ('rate_limit', 'http_503') and observed >= 2 and direct == finding:
            attribution = 'target'
    return dict(target=target, planned=planned, observed=observed, counts=counts, complete=complete,
                finding=finding, control=direct, attribution=attribution)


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
        from .thresholds import Thresholds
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
