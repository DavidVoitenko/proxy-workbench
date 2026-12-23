"""Write one standalone HTML snapshot of the active pool, without addresses or secrets.

The report reads ``exports/current.json`` and the generation it points to with
the same verification as pool alerts and home metrics: pointer and status must
agree, every manifest file must match its size and SHA-256, and the parsed
``ranked.json`` bytes are bound to their checksum. It opens no database, runs
no checks and makes no network connection.

Only counts leave the reader: availability, protocol, country code, latency
bucket and anonymity level. Addresses, ports, credentials, exit IPs, providers,
tags, sources, generation names and paths never reach the page. The page has no
scripts, links or external resources and is written once to a new file.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import html
import json
import os
import re
import stat
import sys
import time

from proxy_workbench.proxies.checks import anonymity
from proxy_workbench.base import admission as core, project_sign
from proxy_workbench.proxies.export import events, service as exportsvc
from . import research_report as research
from proxy_workbench.base.branding import PRODUCT_VERSION


SCHEMA = 'pool-report/1'
PROTOCOLS = ('http', 'https', 'socks4', 'socks5')
STATES = ('complete', 'partial', 'empty')
COUNTS = ('scope_candidates', 'checked', 'passed', 'exported')
TOP_COUNTRIES = 12
_COUNTRY = re.compile('[A-Za-z]{2}')
_UNKNOWN, _OTHER = 'unknown', 'other'


class ReportError(research.ReportError):
    """Fixed messages only. Paths, rows and generation names stay local."""


def _read(data):
    """Return the verified status and rows of the active publication."""
    root = data / 'exports'
    try:
        pointer = events._pointer(root)
        if pointer is None:
            raise ReportError('No active publication was found in the data directory.')
        folder, status = events._status(root, pointer)
        events._verify_files(folder, status)
        path = folder / 'ranked.json'
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError
        raw = path.read_bytes()
        # The rows parsed below are exactly the bytes whose checksum matched.
        if hashlib.sha256(raw).hexdigest() != status['manifest']['ranked.json'].get('sha256'):
            raise ValueError
        rows = exportsvc._summary_records(raw)
        if rows is None:
            rows = json.loads(raw.decode('utf-8'))
    except research.ReportError:
        raise
    except FileNotFoundError:
        raise ReportError('The active publication is missing files. Publish again or restore a backup.') from None
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, UnicodeError, OverflowError):
        raise ReportError('The active publication failed verification.') from None
    if (not isinstance(rows, list) or len(rows) != status['exported']
            or any(not isinstance(row, dict) for row in rows)):
        raise ReportError('The active publication failed verification.')
    return status, rows


def _protocol(row):
    value = row.get('protocol')
    if not isinstance(value, str) or not value:
        proxy = row.get('proxy')
        value = proxy.partition('://')[0] if isinstance(proxy, str) and '://' in proxy else ''
    return research.PROTOCOLS.get(value.lower(), _OTHER) if value else _UNKNOWN


def _country(row):
    value = row.get('country')
    return value.upper() if isinstance(value, str) and _COUNTRY.fullmatch(value) else _UNKNOWN


def _anonymity(row):
    value = row.get('anonymity')
    if isinstance(value, dict):
        value = value.get('level')
    return value if value in anonymity.LEVELS else _UNKNOWN


def _latency(row):
    lower, upper = research._bounds(research._latency(row, True))
    if lower is None:
        return 'not measured'
    if not lower:
        return f'under {upper:,} ms'
    return f'{lower:,} ms or more' if upper is None else f'{lower:,}-{upper:,} ms'


def _latency_order():
    return [_latency({'latency_ms': edge - 1}) for edge in research.LATENCY_EDGES] + [
        _latency({'latency_ms': research.LATENCY_EDGES[-1]}), _latency({})]


def summarize(status, rows, now):
    """Counts only. Every label is a fixed word, a protocol, a country code or a bucket."""
    expires_at = core._number(status.get('expires_at'))
    published_at = core._number(status.get('published_at'))
    whole_expired = expires_at is not None and expires_at <= now
    fresh = expired = undated = 0
    for row in rows:
        checked, until = core._number(row.get('checked_at')), core._number(row.get('valid_until'))
        if checked is None or until is None or checked >= until:
            undated += 1
        elif checked <= now < until and not whole_expired:
            fresh += 1
        else:
            # Includes a future measurement time and rows of an expired set.
            expired += 1
    countries = Counter(_country(row) for row in rows)
    known = sorted(((n, code) for code, n in countries.items() if code != _UNKNOWN), key=lambda x: (-x[0], x[1]))
    shown = dict((code, n) for n, code in known[:TOP_COUNTRIES])
    rest = sum(n for n, _ in known[TOP_COUNTRIES:])
    if rest:
        shown[_OTHER] = rest
    if countries[_UNKNOWN]:
        shown[_UNKNOWN] = countries[_UNKNOWN]
    protocols = Counter(_protocol(row) for row in rows)
    latency = Counter(_latency(row) for row in rows)
    levels = Counter(_anonymity(row) for row in rows)
    counts = {name: status.get(name) for name in COUNTS}
    return {
        'schema': SCHEMA,
        'generated_at': int(now),
        'published_at': None if published_at is None else int(published_at),
        'expires_at': None if expires_at is None else int(expires_at),
        'state': status.get('state') if status.get('state') in STATES else _UNKNOWN,
        'counts': {k: v if type(v) is int and v >= 0 else None for k, v in counts.items()},
        'rows': len(rows),
        'availability': {'available': fresh, 'expired': expired, 'no lifetime': undated},
        'protocols': {k: protocols[k] for k in (*PROTOCOLS, _OTHER, _UNKNOWN) if protocols[k]},
        'countries': shown,
        'latency': {k: latency[k] for k in _latency_order() if latency[k]},
        'anonymity': {k: levels[k] for k in (*reversed(anonymity.LEVELS), _UNKNOWN) if levels[k]},
    }


def _when(stamp):
    if stamp is None:
        return 'unknown'
    try:
        return datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    except (OverflowError, OSError, ValueError):
        return 'unknown'


def _age(seconds):
    if seconds < 0:
        return 'in the future'
    for unit, size in (('day', 86400), ('hour', 3600), ('minute', 60)):
        if seconds >= size:
            n = int(seconds // size)
            return f'{n:,} {unit}{"s" if n != 1 else ""} ago'
    return 'less than a minute ago'


def _chart(key, title, values, total):
    """A horizontal bar chart in inline SVG. Bars are shares of ``total``."""
    if not values:
        return f'<h2>{html.escape(title)}</h2><p>No rows.</p>'
    peak = max(values.values())
    height = 26 * len(values) + 8
    bars = []
    for index, (label, n) in enumerate(values.items()):
        y = 4 + 26 * index
        width = 0 if not peak else round(300 * n / peak, 1)
        share = research._percent(n, total) if total else '-'
        bars.append(f'<text x="168" y="{y + 15}" text-anchor="end">{html.escape(label)}</text>'
                    f'<rect x="176" y="{y + 2}" width="{width}" height="18" rx="2"></rect>'
                    f'<text x="{176 + width + 6}" y="{y + 15}">{n:,} · {share}</text>')
    rows = ''.join(f'<tr><th scope="row">{html.escape(label)}</th><td>{n:,}</td>'
                   f'<td>{research._percent(n, total) if total else "-"}</td></tr>' for label, n in values.items())
    return (f'<h2 id="{key}">{html.escape(title)}</h2>'
            f'<svg role="img" aria-labelledby="{key}" viewBox="0 0 640 {height}" width="640" height="{height}">'
            f'{"".join(bars)}</svg>'
            f'<details><summary>Table</summary><table><thead><tr><th scope="col">{html.escape(title)}</th>'
            f'<th scope="col">Rows</th><th scope="col">Share</th></tr></thead><tbody>{rows}</tbody></table>'
            f'</details>')


def render(summary):
    """Static HTML. Every substitution is a number, a date or a fixed label, and all are escaped."""
    total = summary['rows']
    counts = summary['counts']
    available = summary['availability']['available']
    published = summary['published_at']
    age = 'unknown' if published is None else _age(summary['generated_at'] - published)
    headline = (f'{available:,} of {total:,} published addresses are within their check lifetime.'
                if total else 'The active publication contains no addresses.')
    facts = [('Publication state', summary['state']), ('Published', f'{_when(published)} ({age})'),
             ('Publication expires', _when(summary['expires_at']) if summary['expires_at'] else 'not set'),
             ('Report generated', _when(summary['generated_at']))]
    facts += [(label, '-' if counts[name] is None else f'{counts[name]:,}') for name, label in (
        ('scope_candidates', 'Candidates in scope'), ('checked', 'Checked'),
        ('passed', 'Passed'), ('exported', 'Exported'))]
    facts_html = ''.join(f'<tr><th scope="row">{html.escape(k)}</th><td>{html.escape(v)}</td></tr>'
                         for k, v in facts)
    charts = ''.join(_chart(key, title, summary[field], total) for key, title, field in (
        ('availability', 'Availability now', 'availability'), ('protocols', 'Protocol', 'protocols'),
        ('countries', 'Country', 'countries'), ('latency', 'Latency at check time', 'latency'),
        ('anonymity', 'Anonymity level', 'anonymity')))
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>Pool snapshot</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;color:#142c3d;margin:3rem auto;max-width:46rem;padding:0 1rem}}
h1{{line-height:1.15}} strong{{font-size:1.2rem}} table{{border-collapse:collapse;margin:.5rem 0 1rem}}
th,td{{padding:.35rem .6rem;text-align:left;border-bottom:1px solid #c0d0da;font-variant-numeric:tabular-nums}}
td{{text-align:right}} svg{{max-width:100%;height:auto;font-size:13px;fill:#142c3d}} rect{{fill:#2f7d8c}}
@media print{{body{{margin:0;font-size:10pt}} details{{display:block}}}}
</style>
<main><p>Proxy Workbench {html.escape(PRODUCT_VERSION)} · {SCHEMA}</p>
<h1>Pool snapshot</h1><p><strong>{headline}</strong></p>
<table><tbody>{facts_html}</tbody></table>
{charts}
<h2>About these figures</h2>
<p>The figures describe the active verified publication at the time this file was generated.
A row is available when it was measured no later than that moment and its lifetime had not ended,
and the publication itself had not expired. Latency, country and anonymity come from the
last saved check of each row. Nothing was checked again for this report. Shares are of all
published rows and are rounded to 0.1%. Countries beyond the {TOP_COUNTRIES} largest are grouped as other.</p>
<p>The page contains only counts, dates and fixed labels. It omits addresses, ports, credentials,
exit IPs, providers, tags and sources. Review it before sharing.</p>{project_sign.footer('en', link=False)}</main></html>
"""


def write(data, output, now=None):
    """Build the page, then create ``output`` exclusively. An existing file is never replaced."""
    try:
        source, target = research._local(data), research._local(output)
    except research.ReportError as exc:
        raise ReportError(str(exc)) from None
    if not source.is_dir():
        raise ReportError('Select an existing Workbench data directory.')
    if target.suffix.lower() not in ('.html', '.htm'):
        raise ReportError('Name the report file with an .html extension.')
    if os.path.lexists(target) or not target.parent.is_dir():
        raise ReportError('Choose a new file inside an existing local directory.')
    if target.resolve().is_relative_to(source.resolve()):
        raise ReportError('Save the report outside the data directory.')
    status, rows = _read(source)
    summary = summarize(status, rows, time.time() if now is None else now)
    page = render(summary).encode('utf-8')
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    fd = os.open(target, flags, 0o600)
    original = os.fstat(fd)
    try:
        try:
            stream = os.fdopen(fd, 'wb')
        except BaseException:
            os.close(fd)
            raise
        with stream:
            stream.write(page)
    except BaseException:
        try:
            if os.path.samestat(original, target.lstat()):
                target.unlink()
        except OSError:
            pass
        raise
    return summary


def _parser():
    parser = research._Parser(prog='python -m proxy_workbench.pool_report', description=__doc__.split('\n')[0],
                              allow_abbrev=False)
    parser.add_argument('--data', required=True, help='Workbench data directory, one level above exports/')
    parser.add_argument('--output', required=True, help='new local .html file outside the data directory')
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    project_sign.use(args.data)
    try:
        summary = write(args.data, args.output)
    except research.ReportError as exc:
        # Includes the shared path checks of the research report.
        print(exc, file=sys.stderr)
        return 2
    except (OSError, UnicodeError, OverflowError):
        print('Could not read the publication or create the report. Check the files and permissions.',
              file=sys.stderr)
        return 2
    print(f'Pool report written: {summary["availability"]["available"]:,} of {summary["rows"]:,} rows available.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
