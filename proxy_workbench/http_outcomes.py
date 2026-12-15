"""Observations from completed HTTP attempts, independent of endpoint admission."""
from html.parser import HTMLParser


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
