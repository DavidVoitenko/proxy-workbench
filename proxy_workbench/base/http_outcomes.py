"""Observations from completed HTTP attempts, independent of endpoint admission."""
from collections import Counter
from html.parser import HTMLParser


# HTTPcore translates the eight standard nonzero SOCKS5 REP values to
# these exact local exceptions. Its unknown / malformed replies carry no REP.
_SOCKS5_REFUSALS = {
    'Proxy Server could not connect: General SOCKS server failure.': 1,
    'Proxy Server could not connect: Connection not allowed by ruleset.': 2,
    'Proxy Server could not connect: Network unreachable.': 3,
    'Proxy Server could not connect: Host unreachable.': 4,
    'Proxy Server could not connect: Connection refused.': 5,
    'Proxy Server could not connect: TTL expired.': 6,
    'Proxy Server could not connect: Command not supported.': 7,
    'Proxy Server could not connect: Address type not supported.': 8,
}


def record_socks5_refusal(result, message):
    """Called only for a SOCKS5 ProxyError. Do not change admission or error classification."""
    rep = _SOCKS5_REFUSALS.get(message)
    if (rep is not None and result.get('ok') is False and result.get('status') is None
            and result.get('proxy_status') is None and result.get('error_stage') == 'handshake'):
        result['socks5_rep'] = rep


def _refusal_fields(sample):
    status, rep = sample.get('proxy_status'), sample.get('socks5_rep')
    if type(status) is int and 400 <= status <= 599 and rep is None:
        return {'proxy_status': status}
    if type(rep) is int and 1 <= rep <= 8 and status is None:
        return {'socks5_rep': rep}
    return {}


def tunnel_fields(samples):
    """Project only a single rejected tunnel per target onto the direct CLI report."""
    seen, result = set(), {}
    for sample in samples:
        index = sample.get('target')
        if type(index) is not int or index < 0:
            continue
        if index in seen:
            result.pop(index, None)
            continue
        seen.add(index)
        if sample.get('ok') is not False or sample.get('status') is not None:
            continue
        if fields := _refusal_fields(sample):
            result[index] = fields
    return result


def direct_attempt_details(samples):
    """Project retries in measurement order without copying any free-form values."""
    from proxy_workbench.reports import check_explanation as ce

    known = ce._known_codes()
    result = []
    for sample in samples:
        target = ce._count(sample.get('target'))
        attempt = ce._count(sample.get('attempt'))
        if target is None or not attempt or type(sample.get('ok')) is not bool:
            continue
        detail = dict(target=target, attempt=attempt, ok=sample['ok'], ms=ce._ms(sample.get('ms')))
        for key in ('error', 'error_code'):
            if code := ce._safe_code(sample.get(key), known):
                detail[key] = code
        if sample.get('error_stage') in ('dns', 'tcp', 'handshake', 'auth', 'target', 'tls',
                                          'assertion', 'assert', 'rate_limit', 'device_network', 'budget'):
            detail['error_stage'] = sample['error_stage']
        if sample.get('outcome') in ('passed', 'transport_error', 'proxy_auth', 'proxy_rejected', 'assertion',
                                     'hash_mismatch', 'response_limit', 'forbidden', 'rate_limit',
                                     'verification_required', 'http_5xx', 'http_error', 'other'):
            detail['outcome'] = sample['outcome']
        if status := ce._status(sample.get('status')):
            detail['status'] = status
        if not detail['ok'] and sample.get('status') is None:
            detail.update(_refusal_fields(sample))
        result.append(detail)
    return result


# Only an actual rejected target response qualifies. A proxy_status
# recorded while negotiating a tunnel is not a response from the target.
TRANSIENT_TARGET_STATUSES = (502, 503, 504)


def temporary_refusal(sample):
    status = sample.get('status')
    if (type(status) is int and status in TRANSIENT_TARGET_STATUSES
            and sample.get('ok') is False and sample.get('error') == f'HTTP_{status}'
            and sample.get('proxy_status') is None and sample.get('error_stage') in (None, 'target')
            and sample.get('outcome') in (None, 'http_5xx')
            and sample.get('budget_limited', False) is False):
        return status
    return None


def service_stop(saved, *, now=None, started=0):
    """Keep only safe stop metadata, even if a checkpoint lost a field."""
    status = saved.get('target_status')
    reason = saved.get('stop_reason')
    if reason not in ('RATE_LIMITED', 'TARGET_UNAVAILABLE'):
        if status == 429:
            reason = 'RATE_LIMITED'
        elif status in TRANSIENT_TARGET_STATUSES or saved.get('next_attempt_at') is not None:
            reason = 'TARGET_UNAVAILABLE'
        else:
            return {}
    until = saved.get('next_attempt_at')
    if type(until) not in (int, float) or not started < until <= 253402300799:
        until = None
    elif now is not None and until <= now:
        return {}
    result = dict(stop_reason=reason, next_attempt_at=until)
    if type(status) is int and (status == 429 or status in TRANSIENT_TARGET_STATUSES):
        result['target_status'] = status
    index = saved.get('target_index')
    if type(index) is int and index >= 0:
        result['target_index'] = index
    return result


# A row can have both successes and failures, or several kinds of failure.
# These filters are about individual attempts. Admission and freshness remain
# independent, including for services with an explicitly accepted 4xx status.
ATTEMPT_FILTERS = {
    'blocked': ('forbidden', 'verification_required', 'rate_limit'),
    'rate_limit': ('rate_limit',),
    'proxy_auth': ('proxy_auth',),
    'transport_error': ('transport_error',),
    'http_5xx': ('http_5xx',),
    'hash_mismatch': ('hash_mismatch',),
}
REFERENCE_FILTERS = ('reference_matched', 'reference_changed', 'reference_unverified')
QUICK_FILTERS = ('', 'clean', 'speed', 'http', *ATTEMPT_FILTERS, *REFERENCE_FILTERS)


def _conflicting_statuses(sample):
    """A legacy attempt may carry several independent copies of its HTTP code."""
    codes = {sample[key] for key in ('status', 'proxy_status') if type(sample.get(key)) is int}
    for key in ('error', 'error_code', 'code'):
        marker = sample.get(key)
        if marker == 'RATE_LIMITED':
            codes.add(429)
        elif isinstance(marker, str) and len(marker) == 8 and marker.startswith('HTTP_'):
            if marker[5:].isascii() and marker[5:].isdigit():
                codes.add(int(marker[5:]))
    return len(codes) > 1


def _saved_outcome(sample):
    """Recover a missing outcome from stored evidence, never from free text."""
    from . import diagnostics
    if not isinstance(sample, dict):
        return None
    if sample.get('ok') is True:
        return 'passed'
    outcome = sample.get('outcome')
    if isinstance(outcome, str) and outcome:
        return outcome
    error = sample.get('error_code') or sample.get('error') or sample.get('code')
    status = sample.get('status')
    if error == 'HASH_MISMATCH' or sample.get('reference') == 'mismatch':
        return 'hash_mismatch'
    if _conflicting_statuses(sample):
        return 'other'
    if sample.get('proxy_status') is not None:
        return 'proxy_auth' if sample['proxy_status'] == 407 else 'proxy_rejected'
    if error in (None, '', 'HTTP_4XX', 'HTTP_5XX') and sample.get('ok') is False and type(status) is int:
        error = f'HTTP_{status}'
    if not error and sample.get('ok') is False and sample.get('error_stage') in ('tcp', 'dns', 'tls', 'handshake'):
        return 'transport_error'
    if not isinstance(error, str):
        return None
    if error == 'RATE_LIMITED':
        return 'rate_limit'
    if error in ('AUTH_FAILED', 'E_SECRET_UPSTREAM_AUTH_FAILED', 'E_SECRET_UPSTREAM_AUTH_REQUIRED'):
        # Some historical classifiers also mapped target HTTP 401 to AUTH_FAILED.
        return 'proxy_auth' if status in (None, 407) and sample.get('error') != 'HTTP_401' else None
    if error in ('E_PROBE_CONNECT', 'ReadError', 'WriteError', 'CloseError'):
        return 'transport_error'
    stage, code = diagnostics.EXCEPTION_CODES.get(error, (diagnostics.CODE_STAGES.get(error), error))
    stage = sample.get('error_stage') or sample.get('stage') or stage
    return classify(dict(ok=False, error=error, error_stage=stage, error_code=code))


def has_counts(row):
    values = row.get('outcomes')
    return isinstance(values, dict) and any(type(v) is int and v > 0 for v in values.values())


def legacy_counts(row):
    """Keep only derived counters while ranking large legacy measurements."""
    for key in ('samples', 'probe_targets'):
        attempts = row.get(key)
        if isinstance(attempts, list) and attempts:
            return Counter(_saved_outcome(item) or 'other' for item in attempts)
    return {}


def _reference_totals(row):
    """Validate compact counts together. A length difference is an unverified digest."""
    from proxy_workbench.sites.integrity import LENGTH_DIRECTIONS, REFERENCE_STATES

    checks = row.get('reference_checks', {})
    lengths = row.get('reference_length_checks', row.get('length_checks', {}))
    for data, allowed in ((checks, REFERENCE_STATES), (lengths, LENGTH_DIRECTIONS)):
        if (not isinstance(data, dict) or data.keys() - set(allowed)
                or any(type(n) is not int or not 0 <= n < 2**53 for n in data.values())):
            return None
    if ('length_checks' in row and 'reference_length_checks' in row
            or sum(lengths.values()) > checks.get('unverified', 0)):
        return None
    count = sum(checks.values())
    requests = row.get('requests', count)
    if type(requests) is not int or not count <= requests < 2**53:
        return None
    return Counter(checks), Counter(lengths)


def _has_reference(sample):
    """Ordinary attempts need neither the walkthrough nor any counters."""
    return isinstance(sample, dict) and (
        'reference' in sample or 'reference_length' in sample or 'exact_length' in sample
        or sample.get('outcome') == 'hash_mismatch' or sample.get('error') == 'HASH_MISMATCH'
        or sample.get('error_code') == 'HASH_MISMATCH' or sample.get('code') == 'HASH_MISMATCH')


def _reference_attempts(samples):
    """Use the same per-attempt decision as the saved check walkthrough."""
    from proxy_workbench.reports.check_explanation import _integrity

    checks, lengths, exact = Counter(), Counter(), Counter()
    seen = set()
    for sample in samples:
        if not _has_reference(sample):
            continue
        if type(sample.get('ok')) is not bool:
            return None
        result = _integrity(sample)
        if result is None:
            continue
        if 'target' in sample and 'attempt' in sample:
            slot = sample['target'], sample['attempt']
            if (type(slot[0]) is not int or slot[0] < 0 or type(slot[1]) is not int
                    or slot[1] < 1 or slot in seen):
                return None
            seen.add(slot)
        if 'exact_length' in sample:
            exact[result] += 1
        elif result in ('longer', 'shorter'):
            lengths[result] += 1
            checks['unverified'] += 1
        elif result == 'hash_mismatch':
            checks['mismatch'] += 1
        else:
            checks[result] += 1
    return checks, lengths, exact


def reference_state(row):
    """Classify explicit saved comparisons, independent of HTTP admission."""
    if not isinstance(row, dict):
        return ''
    saved = 'reference_checks' in row or 'reference_length_checks' in row or 'length_checks' in row
    samples = row.get('samples')
    has_attempts = isinstance(samples, list) and any(map(_has_reference, samples))
    if not saved and not has_attempts:
        return ''
    exact = {}
    if saved:
        totals = _reference_totals(row)
        if totals is None:
            return 'unverified'
        checks, lengths = totals
    if has_attempts:
        attempts = _reference_attempts(samples)
        if attempts is None:
            return 'unverified'
        observed, differences, exact = attempts
        if saved:
            # A compact result can retain only part of its attempts. Require
            # every retained observation to fit the saved totals, never add it twice.
            if (not observed <= checks or not differences <= lengths
                    or observed['unverified'] - differences.total() > checks['unverified'] - lengths.total()):
                return 'unverified'
        else:
            checks, lengths = observed, differences
    if checks['mismatch'] or lengths.total() or exact.get('longer') or exact.get('shorter'):
        return 'changed'
    # Equal length alone cannot establish equal content.
    if checks['unverified'] or exact:
        return 'unverified'
    return 'matched' if checks['matched'] else ''


def matches(row, quick):
    """Use the compact counters or fall back to pre-counter measurements."""
    if quick in REFERENCE_FILTERS:
        return reference_state(row) == quick.removeprefix('reference_')
    wanted = ATTEMPT_FILTERS[quick]
    values = row['outcomes'] if has_counts(row) else legacy_counts(row)
    if values:
        return any(type(values.get(name)) is int and values[name] > 0 for name in wanted)
    # A failed TCP prefilter has no HTTP attempts.
    return _saved_outcome(row) in wanted


class _VerificationForm(HTMLParser):
    """Match explicit form identifiers, never mentions in text, scripts or comments."""
    found = False
    template_depth = 0
    text_element = None

    def handle_endtag(self, tag):
        if self.text_element == tag:
            self.text_element = None
        elif not self.text_element and tag == 'template' and self.template_depth:
            self.template_depth -= 1

    def handle_starttag(self, tag, attrs):
        # Older Python HTMLParser versions also emit tags inside text controls.
        if self.text_element:
            return
        if tag in ('textarea', 'title'):
            self.text_element = tag
        if tag == 'template':
            self.template_depth += 1
        if tag != 'form' or self.template_depth:
            return
        for key, value in attrs:
            if key not in ('id', 'name', 'class', 'action') or not value:
                continue
            value = value.lower().replace('_', '-')
            if key == 'action':
                value = value.partition('?')[0].rstrip('/').rsplit('/', 1)[-1]
            if any(name in ('captcha', 'captcha-form', 'verification', 'verification-form',
                            'human-verification', 'verify-human') for name in value.split()):
                self.found = True


def verification_form(body, content_type):
    """Conservative default for status-only GETs. Never execute or submit anything."""
    media = content_type.partition(';')[0].strip().lower()
    if media not in ('', 'text/html', 'application/xhtml+xml'):
        return False
    prefix = body[:16384].lower()
    if b'<form' not in prefix or (not media and not prefix.lstrip().startswith(b'<')):
        return False
    parser = _VerificationForm()
    try:
        parser.feed(prefix.decode('ascii', 'replace'))
    except (AssertionError, ValueError):
        # A malformed declaration is insufficient evidence of a verification form.
        return False
    return parser.found


def classify(sample):
    """Describe the observation without guessing who generated an HTTP response."""
    if sample['ok']:
        return 'passed'
    error = sample.get('error')
    if error == 'HTTP_403':
        return 'forbidden'
    if error == 'HTTP_429':
        return 'rate_limit'
    if error == 'HTTP_407' or sample.get('proxy_status') == 407:
        return 'proxy_auth'
    if error == 'HASH_MISMATCH':
        return 'hash_mismatch'
    if error == 'BODY_TOO_LARGE':
        return 'response_limit'
    if sample.get('error_stage') == 'assertion' or error == 'CONTENT_MISMATCH':
        return 'assertion'
    if isinstance(error, str) and error.startswith('HTTP_'):
        return 'http_5xx' if error.startswith('HTTP_5') else 'http_error'
    if sample.get('error_stage') in ('tcp', 'dns', 'tls', 'handshake') or sample.get('error_code') == 'TIMEOUT':
        return 'transport_error'
    return 'other'


def counts(samples):
    """A reply proves reachability of a responder, even if the body check failed."""
    outcomes = {}
    responses = 0
    references = {}
    for sample in samples:
        outcome = sample.get('outcome') or classify(sample)
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
        responses += sample.get('status') is not None or sample.get('proxy_status') is not None
        if 'reference' in sample:
            reference = sample['reference']
            references[reference] = references.get(reference, 0) + 1
    result = dict(outcomes=outcomes, http_responses=responses)
    if references:
        result['reference_checks'] = references
    return result
