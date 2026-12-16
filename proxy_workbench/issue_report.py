"""Small local issue drafts. Untrusted diagnostic text never enters the response."""
from __future__ import annotations

import re
import sqlite3
import sys

from . import diagnostics, source_catalog
from .branding import PRODUCT_NAME, PRODUCT_VERSION


_SCOPES = ('published', 'local', 'none', 'ambiguous', 'broken')
_STATES = ('complete', 'partial', 'stale', 'empty', 'error', 'stopped', 'interrupted')
_REASONS = ('complete', 'stopped', 'want_reached', 'want_short_endpoint', 'want_short_ip',
            'want_short_exit', 'want_unreachable_endpoint', 'want_unreachable_ip', 'want_unreachable_exit',
            'recheck_passing', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE', 'RATE_LIMITED',
            'DEADLINE_EXCEEDED', 'E_LIMIT_BUDGET', 'E_LIMIT_BODY', 'E_DATA_WRITE', 'E_STATE_NO_OBSERVATION')


def _count(value):
    return type(value) is int and 0 <= value <= 1_000_000_000


def _diagnostic_lines(app):
    # Reuse the same bounded sample as How it works. Avoid state() (raw log),
    # bundle examples, identifying environment details and active probes.
    _, coverage, _, funnel, _, losses = app._diagnostic_report(sample=0)
    lines = []
    scope = coverage.get('diagnostic_scope')
    if scope in _SCOPES:
        lines.append(f'Diagnostic scope: {scope}')
    for name in ('sampled', 'rows_total', 'skipped_invalid'):
        if _count(coverage.get(name)):
            lines.append(f'{name}: {coverage[name]}')
    if coverage.get('truncated') is True:
        lines.append('Sample truncated')
    if funnel.set_state in _STATES:
        lines.append(f'State: {funnel.set_state}')
    reason = funnel.stop_reason
    if reason in _REASONS or diagnostics.is_known_code(reason):
        lines.append(f'Stop: {reason}')
    for name in ('checked', 'passed', 'pending', 'exported'):
        if _count(funnel.totals.get(name)):
            lines.append(f'{name}: {funnel.totals[name]}')
    for loss in losses[:5]:
        code, count = loss.get('code'), loss.get('count')
        if diagnostics.is_known_code(code) and _count(count) and count:
            lines.append(f'{diagnostics.code_stage(code)} / {code}: {count}')
    return lines


def preview(app):
    """Build a bounded read-only summary, including when a local database is damaged."""
    system = {'darwin': 'macOS', 'win32': 'Windows', 'linux': 'Linux'}.get(sys.platform, 'Other')
    runtime = '.'.join(map(str, sys.version_info[:3]))
    lines = [f'{PRODUCT_NAME} {PRODUCT_VERSION}', f'OS: {system}', f'Python: {runtime}']
    try:
        diagnostic = _diagnostic_lines(app)
    except (sqlite3.Error, OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError, OverflowError):
        diagnostic = []
    lines.extend(diagnostic or ['Diagnostics unavailable'])
    return {'summary': '\n'.join(lines)}


def _proposal_key(url):
    """Local comparison only. The regular preview checks DNS and redirects."""
    from . import proxytool

    if (not isinstance(url, str) or not 1 <= len(url) <= 4096 or url != url.strip()
            or '?' in url or '#' in url or '@' in url):
        raise ValueError
    parsed, host, port = proxytool._parse_source_url(url)
    if proxytool._is_blocked_source_hostname(host):
        raise ValueError
    address = proxytool._source_ip_literal(host)
    if address is not None:
        if proxytool._is_blocked_source_ip(address) or (address.version == 4 and str(address) != host):
            raise ValueError
        host = str(address)
    elif '.' not in host or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label)
                                    for label in host.split('.')):
        raise ValueError
    return parsed.scheme, host, port, parsed.path or '/'


def _duplicate_id(catalog, key):
    for source in catalog['sources']:
        identifier = source.get('id')
        if not isinstance(identifier, str) or not source_catalog.ID_RE.fullmatch(identifier):
            continue
        # A normalized record includes both primary and fallback endpoints.
        urls = [endpoint.get('url') for endpoint in source.get('endpoints', [])]
        urls.extend(source_catalog._canonical_legacy(spec)[1] for spec in source.get('legacy_specs', []))
        for url in urls:
            try:
                if key == _proposal_key(url):
                    return identifier
            except ValueError:
                continue
    return None


def source_proposal(app, payload):
    """Only an explicit preview may contact the submitted public list."""
    if (type(payload) is not dict or set(payload) != {'url', 'kind', 'action'}
            or payload['action'] not in ('lookup', 'preview')
            or payload['kind'] not in source_catalog.USER_SOURCE_FORMATS):
        raise ValueError
    url, kind = payload['url'], payload['kind']
    key = _proposal_key(url)
    duplicate = _duplicate_id(app.source_document(), key)
    if duplicate or payload['action'] == 'lookup':
        return {'duplicate_id': duplicate, 'preview': None}

    from .proposal_sample import Review

    request = {'url': url, 'kind': kind, 'allow_private': False}
    samples = getattr(app, 'proposal_samples', None)
    result = app.preview_source(request, proposal=True) if samples else app.preview_source(request)
    if result.get('error') in ('SOURCE_PRIVATE_DESTINATION', 'SOURCE_URL_INVALID'):
        raise ValueError
    # Never include a path, URL, sample, diagnostic, local ID, error string
    # or reject reason. Even the reported format may be arbitrary input.
    outcome = result.get('outcome')
    if outcome not in ('available', 'empty', 'partial', 'limit_exceeded', 'timeout', 'rate_limited',
                       'invalid_json', 'html_placeholder', 'unavailable'):
        outcome = 'unavailable'
    preview = {'kind': kind, 'outcome': outcome, 'truncated': result.get('truncated') is True,
               'proxies_checked': 0}
    for field in ('recognized', 'accepted', 'rejected', 'duplicate', 'unique'):
        if _count(result.get(field)):
            preview[field] = result[field]
    reply = {'duplicate_id': None, 'preview': preview}
    # Keep local selection controls outside the public draft projection.
    review = result.get('review')
    if samples and isinstance(review, Review):
        reply['review'] = {key: review[key] for key in ('ticket', 'collections', 'profiles', 'sampled')}
    return reply
