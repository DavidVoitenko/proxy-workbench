"""Small local issue drafts. Untrusted diagnostic text never enters the response."""
from __future__ import annotations

import sqlite3
import sys

from . import diagnostics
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
