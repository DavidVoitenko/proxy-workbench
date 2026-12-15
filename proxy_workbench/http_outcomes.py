"""Observations from completed HTTP attempts, independent of endpoint admission."""
from collections import Counter
from html.parser import HTMLParser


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
QUICK_FILTERS = ('', 'clean', 'speed', 'http', *ATTEMPT_FILTERS)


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


def matches(row, quick):
    """Use the compact counters or fall back to pre-counter measurements."""
    wanted = ATTEMPT_FILTERS[quick]
    values = row['outcomes'] if has_counts(row) else legacy_counts(row)
    if values:
        return any(type(values.get(name)) is int and values[name] > 0 for name in wanted)
    # A failed TCP prefilter has no HTTP attempts.
    return _saved_outcome(row) in wanted


class _VerificationForm(HTMLParser):
    """Match explicit form identifiers, never mentions in text, scripts or comments."""
    found = False

    def handle_starttag(self, tag, attrs):
        if tag != 'form':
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
