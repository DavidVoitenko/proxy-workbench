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


def _reason(sample):
    # A configured target can accept a non-2xx response. A subsequent body
    # check can still fail, independently of that accepted status.
    error = sample.get('error_code') or sample.get('error')
    if error in ('CONTENT_MISMATCH', 'HASH_MISMATCH'):
        return 'assertion'
    if error == 'BODY_TOO_LARGE':
        return 'response_limit'
    status = sample.get('status')
    if type(status) is int:
        reason = _http_reason(status)
        if reason:
            return reason
    if not isinstance(error, str):
        return 'other'
    # HTTP_401 is a target response, not evidence of proxy authentication.
    if len(error) == 8 and error.startswith('HTTP_') and error[5:].isascii() and error[5:].isdigit():
        return _http_reason(int(error[5:])) or 'other'
    stage, code = diagnostics.classification(error)
    if code in ('TIMEOUT', 'TCP_TIMEOUT', 'DNS_TIMEOUT'):
        return 'timeout'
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
