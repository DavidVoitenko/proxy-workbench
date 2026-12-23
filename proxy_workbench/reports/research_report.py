"""Report saved measurements or reproduce a fixed offline HTTP reference run."""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager, nullcontext
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from fractions import Fraction
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import sys
import tempfile

from proxy_workbench.base.paths import snapshot_time_ns
from proxy_workbench.base.storage import db
from proxy_workbench.network import overlap as network_overlap
from proxy_workbench.proxies.results import quality
from proxy_workbench.proxies.sources import desk as sourcedesk
from proxy_workbench.base.branding import PRODUCT_VERSION


MIN_HOSTS = 10
SCHEMA = 'research-report/1'
PROTOCOLS = {'http': 'http', 'https': 'https', 'socks4': 'socks4', 'socks5': 'socks5', 'socks5h': 'socks5'}
HEADER = ('month_utc', 'protocol', 'checks', 'passed', 'failed')
MEASUREMENTS = 'measurements.csv'
MEASUREMENT_HEADER = ('sequence', 'month_utc', 'protocol', 'result', 'latency_ms', 'requests')
HISTORY = 'history.csv'
BUSY = 'Use a closed database or a standalone Workbench backup without journals.'
DATASET = 'dataset.sqlite'
DATASET_SCHEMA = 'research-dataset/1'
# Upper bounds in milliseconds for latency of passed checks. The last
# measured bucket is open. Passed checks without a valid latency share a
# separate bucket, so released buckets always sum to the passed count.
LATENCY_EDGES = (100, 250, 500, 1000, 2000, 5000)
UNMEASURED = len(LATENCY_EDGES) + 1
# Month-over-month latency compares the share of measured passed checks below
# this existing bucket edge, so it never needs a value inside a bucket.
FAST_MS = 1000


class ReportError(ValueError):
    """Fixed messages only. Raw database rows and file names stay local."""


class ReportMismatch(ReportError):
    """A safe, readable export differs from the recomputed output."""


MISMATCH = 'The report differs. Check the original snapshot, cutoff, flags and software versions.'
UNSAFE = 'Use an unchanged report directory containing only regular, unlinked files.'
VERIFY_BLOCK = 64 * 1024


def _identity(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, snapshot_time_ns(info)


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) &
                                              stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _local(value):
    raw = os.fspath(value)
    if not raw.strip() or not raw.isprintable() or '://' in raw or raw.startswith(('//', '\\\\')):
        raise ReportError('Use local paths.')
    path = Path(raw).absolute()
    for part in (*reversed(path.parents), path):
        try:
            if _is_link(part.lstat()):
                raise ReportError('Symbolic links are not supported.')
        except FileNotFoundError:
            break
    return path


def _stamp(path):
    if path.is_symlink() or not path.is_file():
        raise ReportError('Select a regular Workbench database file.')
    # An immutable SQLite reader cannot see outstanding WAL transactions.
    if any(os.path.lexists(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal')):
        raise ReportError(BUSY)
    return _identity(path.stat())


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError
    return row


def _invalid_constant(_):
    raise ValueError


def _outcome(row, at, error):
    # A target outage, cancelled run or exhausted budget supplies no verdict.
    for value in (error, row.get('error_code'), row.get('error')):
        if value is not None and (not isinstance(value, str) or value.strip() in sourcedesk._non_conclusive_codes()
                                  or value.strip() in ('RATE_LIMITED', 'LOCAL_NETWORK_UNAVAILABLE')):
            return None
    if 'check_passed' in row:
        passed = row['check_passed']
        if type(passed) is not bool:
            return None
    else:
        # Legacy observations carry the same last-success marker as the
        # historical Quality view. Never infer a pass from today's settings.
        history = row.get('history')
        if not isinstance(history, dict) or 'last_ok' not in history:
            return None
        last = history['last_ok']
        if last is not None and (type(last) not in (int, float) or not 0 < last <= at):
            return None
        passed = last == at
    if passed and (error or row.get('error_code') or row.get('error')):
        return None
    return passed


def _latency(row, passed):
    """Fixed bucket index for a passed check, never the raw value."""
    if not passed:
        return None
    value = row.get('latency_ms')
    if not quality._measured(value):
        return UNMEASURED
    return next((i for i, edge in enumerate(LATENCY_EDGES) if value < edge), len(LATENCY_EDGES))


def _bounds(bucket):
    if bucket == UNMEASURED:
        return None, None
    lower = LATENCY_EDGES[bucket - 1] if bucket else 0
    return lower, LATENCY_EDGES[bucket] if bucket < len(LATENCY_EDGES) else None


def _validated_record(record):
    endpoint, canonical, profile, revision, at, error, raw = record
    try:
        row = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique, parse_constant=_invalid_constant)
    except (ValueError, RecursionError):
        return None
    if (not isinstance(row, dict) or not profile.strip() or row.get('collection_id') != db.PUBLIC_COLLECTION_ID
            or row.get('access_id') != db.PUBLIC_ACCESS_ID or type(row.get('access_revision')) is not int
            or row['access_revision'] != 1 or row.get('profile_id') != profile
            or type(row.get('profile_revision')) is not int or row['profile_revision'] != revision
            or type(row.get('checked_at')) not in (float, int) or row['checked_at'] != at
            or row.get('endpoint_id', endpoint) != endpoint or row.get('proxy') != canonical
            or db.endpoint_id(canonical) != endpoint):
        return None
    # Require a literal and a known scheme. Collapse mapped IPv6 before
    # deciding whether the host is public and before counting distinct hosts.
    protocol = PROTOCOLS.get(canonical.partition('://')[0])
    ip = network_overlap._address(canonical)
    if (not protocol or ip is None or not ip.is_global or ip.is_multicast or ip.is_reserved
            or ip.is_loopback or ip.is_link_local or (ip.version == 6 and ip.is_site_local)):
        return None
    return row, protocol, ip, at, error


def _measurement_values(row, sequence, month, protocol, passed):
    # Never pass free text, identifiers or numeric strings to either CSV.
    delay, requests = row.get('latency_ms'), row.get('requests')
    return (sequence, month, protocol, 'passed' if passed else 'failed',
            round(delay) if quality._measured(delay) and delay <= 86_400_000 else None,
            requests if type(requests) is int and 0 <= requests <= 1_000_000 else None)


def _measure(record, *, writer=None, sequence=None):
    verified = _validated_record(record)
    if verified is None:
        return None
    row, protocol, ip, at, error = verified
    passed = _outcome(row, at, error)
    if passed is None:
        return None
    month = datetime.fromtimestamp(int(at), timezone.utc).strftime('%Y-%m')
    if writer is not None:
        writer.writerow(_measurement_values(row, sequence, month, protocol, passed))
    return (month, protocol), ip, passed, _latency(row, passed)


@dataclass
class _Cell:
    count: int = 0
    hosts: set = field(default_factory=set)

    def add(self, host):
        self.count += 1
        if len(self.hosts) < MIN_HOSTS:
            self.hosts.add(host)

    def safe(self):
        return self.count == 0 or len(self.hosts) >= MIN_HOSTS


# No raw attempts, endpoint lists or per-host history are materialized. The
# access column belongs to the stored credential, not the verdict's consumer.
_QUERY = """
    SELECT o.endpoint_id, e.canonical, o.profile_id, o.profile_revision,
           o.started_at, o.error_code, CAST(o.verdict AS BLOB)
      FROM observations o
      JOIN endpoints e ON e.id=o.endpoint_id
      JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
                       AND a.access_revision=o.access_revision
     WHERE a.mode='none' AND a.secret_ref IS NULL
       AND typeof(o.access_revision)='integer' AND o.access_revision>0
       AND typeof(o.started_at) IN ('integer','real') AND o.started_at>0
       AND typeof(o.finished_at) IN ('integer','real')
       AND o.finished_at>=o.started_at AND o.finished_at<?
       AND typeof(o.endpoint_id)='text' AND length(CAST(o.endpoint_id AS BLOB))=16
       AND typeof(e.canonical)='text' AND length(CAST(e.canonical AS BLOB)) BETWEEN 1 AND 512
       AND typeof(o.profile_id)='text' AND length(CAST(o.profile_id AS BLOB)) BETWEEN 1 AND 256
       AND typeof(o.profile_revision)='integer' AND o.profile_revision>0
       AND (o.error_code IS NULL OR (typeof(o.error_code)='text' AND length(CAST(o.error_code AS BLOB))<=128))
       AND typeof(o.verdict)='text' AND length(CAST(o.verdict AS BLOB)) BETWEEN 1 AND ?
"""


@contextmanager
def _snapshot(path, *, all_rows=False):
    uri = path.as_uri() + '?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri, uri=True, timeout=0)) as conn:
        # History must retain even a row larger than the public reader's
        # limit. Its SELECT projects bounded fields and withholds the payload.
        if not all_rows:
            conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * quality.VERDICT_LIMIT)
        conn.execute('PRAGMA query_only=ON')
        conn.execute('PRAGMA trusted_schema=OFF')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise ReportError('Expected a database from the current Workbench schema.')
        if conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND "
                        "name IN ('observations','accesses','endpoints')").fetchone()[0] != 3:
            raise ReportError('The database lacks the saved check tables.')
        yield conn


def _read(path, cutoff):
    return _scan(path, cutoff)[0]


def _scan(path, cutoff, measurements=None):
    """Stream qualifying checks once. Memory grows with groups, not rows."""
    initial = _stamp(path)
    groups = {}
    latency = {}
    writer = None
    sequence = 0
    query = _QUERY
    if measurements is not None:
        writer = csv.writer(measurements, lineterminator='\n')
        writer.writerow(MEASUREMENT_HEADER)
        # Storage order is reproducible for this snapshot. No source row
        # number or gap left by a rejected record appears in the CSV.
        query += ' ORDER BY o.rowid'
    with _snapshot(path) as conn:
        for record in conn.execute(query, (cutoff, quality.VERDICT_LIMIT)):
            sample = _measure(record, writer=writer, sequence=sequence + 1)
            if sample is None:
                continue
            sequence += 1
            key, host, passed, bucket = sample
            if key not in groups:
                groups[key] = (_Cell(), _Cell())
            groups[key][passed].add(host)
            if bucket is not None:
                if (key, bucket) not in latency:
                    latency[key, bucket] = _Cell()
                latency[key, bucket].add(host)
    if _stamp(path) != initial:
        raise ReportError(BUSY)
    if measurements is not None:
        measurements.seek(0)
        if sum(1 for _ in measurements) != sequence + 1:
            raise ReportError('The measurement count is inconsistent. Nothing was written.')
        measurements.seek(0)
    # Omit the entire pair when either outcome is rare. No grand total or
    # missing count can be subtracted to reconstruct a suppressed outcome.
    rows = [(month, protocol, yes.count + no.count, yes.count, no.count)
            for (month, protocol), (no, yes) in sorted(groups.items()) if yes.safe() and no.safe()]
    # A histogram is all or nothing. It belongs to a released row and every
    # nonempty bucket spans the same minimum of distinct IPs, so no bucket can
    # be recovered by subtracting the others from the released passed count.
    histograms = []
    for month, protocol, _, passed, _ in rows:
        cells = sorted((bucket, cell) for (key, bucket), cell in latency.items() if key == (month, protocol))
        if all(cell.safe() for _, cell in cells):
            histograms.extend((month, protocol, *_bounds(bucket), cell.count) for bucket, cell in cells)
    return rows, histograms


def _csv(rows):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(HEADER)
    writer.writerows(rows)
    return stream.getvalue()


def _next(month):
    year, number = int(month[:4]), int(month[5:])
    return f'{year + number // 12:04d}-{number % 12 + 1:02d}'


def _gap(first, last):
    """Calendar months strictly between two released months."""
    months, month = [], _next(first)
    while month < last:
        months.append(month)
        month = _next(month)
    return months


def _tenths(value):
    """Format an exact rational rounded half to even at 0.1, never via binary floats."""
    tenths = round(value * 10)
    sign = '-' if tenths < 0 else ''
    return f'{sign}{abs(tenths) // 10:,}.{abs(tenths) % 10}'


def _percent(part, whole):
    return _tenths(Fraction(100 * part, whole)) + '%'


def _points(old, new):
    """Change in percentage points from unrounded rates, see _changes."""
    delta = Fraction(100 * new[0], new[1]) - Fraction(100 * old[0], old[1])
    if not delta:
        return '0.0 pp'
    if not round(delta * 10):
        # A tiny real change is not shown as zero or with extra decimals.
        return ('+' if delta > 0 else '-') + '<0.1 pp'
    return ('+' if delta > 0 else '') + _tenths(delta) + ' pp'


def _speed(cells):
    """Measured passed count, count below FAST_MS and the HTML label of the lower-median bucket."""
    measured = sorted((lower, upper, n) for lower, upper, n in cells if lower is not None)
    total = sum(n for _, _, n in measured)
    if not total:
        return None
    fast = sum(n for _, upper, n in measured if upper is not None and upper <= FAST_MS)
    seen = 0
    for lower, upper, n in measured:
        seen += n
        if 2 * seen >= total:
            median = f'&lt;{upper:,} ms' if not lower else (f'{lower:,}+ ms' if upper is None
                                                          else f'{lower:,}-{upper:,} ms')
            return total, fast, median
    raise AssertionError('unreachable')


def _changes(rows, histograms):
    """Pair released rows of one protocol in consecutive calendar months.

    Inputs are only rows and histograms that already passed suppression, so
    every value shown is a released count or a ratio of released counts.
    Non-adjacent rows become explicit gaps and are never compared.
    """
    series = {}
    for month, protocol, checks, passed, _ in rows:
        series.setdefault(protocol, []).append((month, checks, passed))
    cells = {}
    for month, protocol, lower, upper, n in histograms:
        cells.setdefault((month, protocol), []).append((lower, upper, n))
    pairs, gaps = [], []
    for protocol in sorted(series):
        ordered = sorted(series[protocol])
        for old, new in zip(ordered, ordered[1:]):
            if _next(old[0]) != new[0]:
                gaps.append((protocol, old[0], new[0], _gap(old[0], new[0])))
                continue
            speed = tuple(_speed(cells.get((month, protocol), ())) for month in (old[0], new[0]))
            pairs.append((protocol, old, new, None if None in speed else speed))
    return pairs, gaps


def _comparison(rows, histograms):
    pairs, gaps = _changes(rows, histograms)
    points = lambda old, new: _points(old, new).replace('<', '&lt;')
    rates, speeds = [], []
    for protocol, (m1, n1, y1), (m2, n2, y2), speed in pairs:
        rates.append((protocol, m1, f'<tr><th scope="row">{protocol}</th><td>{m1}</td><td>{m2}</td>'
                     f'<td>{n1:,}</td><td>{n2:,}</td><td>{n2 - n1:+,}</td>'
                     f'<td>{y1:,}/{n1:,} = {_percent(y1, n1)}</td><td>{y2:,}/{n2:,} = {_percent(y2, n2)}</td>'
                     f'<td>{points((y1, n1), (y2, n2))}</td></tr>'))
        if speed is None:
            speeds.append(f'<tr><th scope="row">{protocol}</th><td>{m1}</td><td>{m2}</td>'
                          '<td colspan="5">Not compared. A month lacks a released histogram '
                          'with measured latency.</td></tr>')
            continue
        (t1, f1, b1), (t2, f2, b2) = speed
        speeds.append(f'<tr><th scope="row">{protocol}</th><td>{m1}</td><td>{m2}</td>'
                      f'<td>{f1:,}/{t1:,} = {_percent(f1, t1)}</td><td>{f2:,}/{t2:,} = {_percent(f2, t2)}</td>'
                      f'<td>{points((f1, t1), (f2, t2))}</td><td>{b1}</td><td>{b2}</td></tr>')
    for protocol, m1, m2, missing in gaps:
        span = missing[0] if len(missing) == 1 else f'{missing[0]} to {missing[-1]}, {len(missing)} months'
        rates.append((protocol, m1, f'<tr><th scope="row">{protocol}</th><td>{m1}</td><td>{m2}</td>'
                     f'<td colspan="6">Not compared. No released row for {span}.</td></tr>'))
    if not rates:
        return ('<h2>Month over month</h2><p>No protocol has released rows in two months, '
                'so no change is available.</p>')
    rates = ''.join(row for *_, row in sorted(rates))
    speeds = ''.join(speeds) or '<tr><td colspan="8">No consecutive released months.</td></tr>'
    # Every substitution is a validated month, a fixed protocol or a number.
    return f"""<h2>Month over month</h2>
<p>Rows compare the same protocol in consecutive UTC calendar months when both months are released.
A missing or withheld month is listed as a gap, and months on either side of it are not compared.
Changes in percentage points use unrounded rates, so they can differ by 0.1 from the difference of
the displayed rates. A change below 0.1 points is shown as &lt;0.1. Repeated checks of the same hosts
are not independent, so no confidence interval or significance test is given. Profiles, targets and
check frequency can change between months. The earliest month may cover only part of the month.</p>
<div><table><caption>Pass rate by consecutive month</caption><thead><tr><th scope="col">Protocol</th>
<th scope="col">From</th><th scope="col">To</th><th scope="col">Checks from</th><th scope="col">Checks to</th>
<th scope="col">Check change</th><th scope="col">Pass rate from</th><th scope="col">Pass rate to</th>
<th scope="col">Pass rate change</th></tr></thead><tbody>{rates}</tbody></table></div>
<p>Latency uses only passed checks with a saved latency, from histograms where every nonempty bucket
covers at least {MIN_HOSTS} distinct IPs. Fast means below {FAST_MS:,} ms. The median bucket holds the
lower median measured check. Raw latency values are not stored, so no average or exact median exists.</p>
<div><table><caption>Passed-check latency by consecutive month</caption><thead><tr><th scope="col">Protocol</th>
<th scope="col">From</th><th scope="col">To</th><th scope="col">Fast from</th><th scope="col">Fast to</th>
<th scope="col">Fast share change</th><th scope="col">Median bucket from</th>
<th scope="col">Median bucket to</th></tr></thead><tbody>{speeds}</tbody></table></div>"""


def _html(rows, before, histograms=()):
    checks = sum(row[2] for row in rows)
    passed = sum(row[3] for row in rows)
    summary = (f'{passed:,} of {checks:,} released checks passed ({_percent(passed, checks)}).'
               if checks else 'No groups meet the inclusion and privacy rules. No pass rate is available.')
    peak = max((row[2] for row in rows), default=0)
    body = []
    for month, protocol, n, yes, no in rows:
        share = _percent(yes, n)
        body.append(f'<tr><th scope="row">{month}</th><td>{protocol}</td>'
                    f'<td><progress aria-label="Relative check volume" max="{peak}" value="{n}"></progress> {n:,}</td>'
                    f'<td>{yes:,}</td><td>{no:,}</td><td><meter aria-label="Pass rate" '
                    f'min="0" max="{n}" value="{yes}"></meter> {share}</td></tr>')
    # Every substitution is generated from numbers, a validated date or the
    # fixed protocol vocabulary. No user-controlled text is embedded.
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Saved checks by month</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;color:#142c3d;margin:3rem auto;max-width:62rem;padding:0 1rem}}
h1{{line-height:1.15}} strong{{font-size:1.25rem}} div{{overflow:auto}} table{{width:100%;border-collapse:collapse}}
th,td{{padding:.55rem;text-align:right;white-space:nowrap;border-bottom:1px solid #c0d0da;font-variant-numeric:tabular-nums}}
th:first-child,td:nth-child(2){{text-align:left}} thead{{background:#ebf4f4}} meter,progress{{width:7rem}}
@media print{{div{{overflow:visible}} body{{margin:0;font-size:10pt}} tr{{break-inside:avoid}}}}
</style>
<main><p>Proxy Workbench · UTC · Before {before}</p>
<h1>Saved checks by month</h1><p><strong>{summary}</strong></p>
<p>The sample includes conclusive public checks. Each repeat counts again.
The rate uses all released checks, so frequently checked hosts carry more weight.
Volume bars are relative to the largest released group. Pass rates run from zero to 100%.</p>
<div><table><thead><tr><th>Month</th><th>Protocol</th><th>Checks</th>
<th>Passed</th><th>Failed</th><th>Pass rate</th></tr></thead><tbody>{''.join(body)}</tbody></table></div>
<p>Each nonempty outcome must cover at least {MIN_HOSTS} distinct public IPs, or the whole row is omitted.
Gaps may reflect exclusions or suppression. Profiles may differ. These figures describe the released
sample only and cannot establish current availability.</p>
{_comparison(rows, histograms)}</main></html>
"""


def _method(before, sqlite=False, measurements=False):
    text = f"""# Saved checks by month

Proxy Workbench {PRODUCT_VERSION} · {SCHEMA} · Workbench schema {db.SCHEMA_VERSION}

Reproduce from the same closed standalone database, using the same Workbench and Python versions.

    python -m proxy_workbench.research_report --db INPUT --before {before} --output NEW_DIRECTORY{' --sqlite' if sqlite else ''}{' --measurements' if measurements else ''}

We scan saved observations started after the Unix epoch and finished before {before} at 00:00 UTC.
Each row groups checks by UTC start month and proxy protocol. SOCKS5h joins SOCKS5.
No current results, inferred retries or live probes are added.

Only the public collection and default consumer revision 1 qualify. The saved access must be
credential-free. We check the endpoint, profile revision and check time against the verdict.
We skip hostnames, nonpublic addresses, invalid or ambiguous records and verdicts larger than
{quality.VERDICT_LIMIT} bytes. IPv4-mapped IPv6 shares its IPv4 host identity.

The stored Boolean check decision determines the outcome. For older verdicts a valid last-success
time equal to the check time means success. A prior time or null means failure. Inconclusive run
and target error codes are excluded. Each completed check counts once, including repeats.
Checks equal passes plus failures. Divide summed passes by summed checks for a pooled rate.
Profiles, targets and run conditions can differ. The rate describes this sample only.

Every nonempty outcome must contain at least {MIN_HOSTS} distinct IPs across all ports.
Otherwise the entire month and protocol row is withheld. Totals cover released rows only.
A gap may reflect missing records, retention or suppression. Selection can bias rates.
No addresses, labels, site names or individual timestamps are exported. Suppression cannot
prevent inference from outside data or differences between successive releases.

The report compares the same protocol in consecutive UTC months when both rows are released.
A missing or withheld month is a gap and its neighbours are not compared. The change in pass
rate is the difference of unrounded rates in percentage points, rounded half to even to 0.1.
Latency compares the share of measured passed checks below {FAST_MS} ms and the bucket holding
the lower median. It uses only latency histograms in which every nonempty bucket covers at least
{MIN_HOSTS} distinct IPs. Repeated checks are correlated, so no interval or test is reported.
"""
    if measurements:
        text += f"""
## Private measurement rows

`{MEASUREMENTS}` (measurements/1) contains every qualifying check before aggregate
suppression, including rare outcomes. Keep this file private. The rows can reveal
withheld counts, and outside information may identify an observation.

`sequence` starts at 1 in database storage order after filtering. It identifies neither
a host nor a time. `month_utc` is the UTC start month. `protocol` uses the groups above.
`result` is passed or failed. `latency_ms` is saved latency rounded to a whole millisecond
(ties to even), from zero to one day. `requests` is the stored integer count from zero
to 1,000,000. Missing, invalid and out-of-range values are blank. No values are inferred
from samples. Repeat with the identical database file to preserve the same order.
"""
    if not sqlite:
        return text
    edges = ', '.join(str(edge) for edge in LATENCY_EDGES)
    return text + f"""
## SQLite dataset

`{DATASET}` ({DATASET_SCHEMA}) repeats the released rows in table `checks_by_month`
and adds table `passed_latency`, a histogram of saved latency for passed checks.
Bucket bounds are {edges} ms. `lower_ms` is inclusive, `upper_ms` is exclusive,
NULL `upper_ms` is open. A row with both bounds NULL counts passed checks without a
valid saved latency. Failed checks have no latency rows.

A histogram exists only for a released month and protocol row. Every nonempty bucket must
contain at least {MIN_HOSTS} distinct IPs, otherwise the whole histogram is withheld.
Empty buckets are omitted. Its buckets sum to the row's passed count:

    SELECT c.month_utc, c.protocol, c.passed, sum(l.checks)
      FROM checks_by_month c JOIN passed_latency l USING (month_utc, protocol)
     GROUP BY 1, 2;

Table `meta` names the dataset schema, release and cutoff. The dataset holds only months,
fixed protocol names, bucket bounds and counts.
"""


def _dataset(rows, histograms, before):
    """Serialize a deterministic SQLite file, then read it back and compare."""
    meta = (('schema', DATASET_SCHEMA), ('report_schema', SCHEMA), ('product_version', PRODUCT_VERSION),
            ('workbench_schema', str(db.SCHEMA_VERSION)), ('before_utc', before), ('min_hosts', str(MIN_HOSTS)))
    with closing(sqlite3.connect(':memory:', isolation_level=None)) as conn:
        conn.execute('PRAGMA page_size=4096')
        conn.execute('PRAGMA user_version=1')
        conn.executescript('''
            BEGIN;
            CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;
            CREATE TABLE checks_by_month(
                month_utc TEXT NOT NULL, protocol TEXT NOT NULL,
                checks INTEGER NOT NULL, passed INTEGER NOT NULL, failed INTEGER NOT NULL,
                PRIMARY KEY (month_utc, protocol),
                CHECK (passed>=0 AND failed>=0 AND checks=passed+failed AND checks>0)) STRICT;
            CREATE TABLE passed_latency(
                month_utc TEXT NOT NULL, protocol TEXT NOT NULL,
                lower_ms INTEGER, upper_ms INTEGER, checks INTEGER NOT NULL CHECK (checks>0),
                FOREIGN KEY (month_utc, protocol) REFERENCES checks_by_month(month_utc, protocol)) STRICT;
            CREATE UNIQUE INDEX passed_latency_bucket ON passed_latency(month_utc, protocol, ifnull(lower_ms, -1));
        ''')
        conn.executemany('INSERT INTO meta VALUES (?,?)', meta)
        conn.executemany('INSERT INTO checks_by_month VALUES (?,?,?,?,?)', rows)
        conn.executemany('INSERT INTO passed_latency VALUES (?,?,?,?,?)', histograms)
        conn.execute('COMMIT')
        blob = conn.serialize()
    with closing(sqlite3.connect(':memory:')) as check:
        check.deserialize(blob)
        order = 'ORDER BY month_utc, protocol, lower_ms IS NULL, lower_ms'
        if (check.execute('PRAGMA integrity_check').fetchall() != [('ok',)]
                or check.execute('PRAGMA foreign_key_check').fetchall()
                or check.execute('SELECT * FROM checks_by_month ORDER BY 1, 2').fetchall() != rows
                or check.execute(f'SELECT * FROM passed_latency {order}').fetchall() != histograms
                or check.execute('''SELECT count(*) FROM checks_by_month c
                                     JOIN (SELECT month_utc, protocol, sum(checks) n FROM passed_latency GROUP BY 1, 2) l
                                    USING (month_utc, protocol) WHERE l.n<>c.passed''').fetchone() != (0,)):
            raise ReportError('The dataset failed its consistency check. Nothing was written.')
    return blob


def _write(target, files, measurements=None, *, csv_name=MEASUREMENTS):
    """Create every file or none. Only files this call created are removed."""
    target.mkdir(mode=0o700)
    created = []

    def track(path, stream):
        created.append(path)
        if csv_name == HISTORY and hasattr(os, 'fchmod'):
            os.fchmod(stream.fileno(), 0o600)

    try:
        for name, content in files.items():
            with (target / name).open('xb') as stream:
                track(target / name, stream)
                stream.write(content)
        if measurements is not None:
            path = target / csv_name
            with path.open('x', encoding='ascii', newline='') as stream:
                track(path, stream)
                shutil.copyfileobj(measurements, stream, length=64 * 1024)
    except BaseException:
        for path in created:
            try:
                path.unlink()
            except OSError:
                pass
        try:
            target.rmdir()
        except OSError:
            pass
        raise


def _inventory(target, names):
    """Reject extra entries without opening them. Retain at most five file stamps."""
    location = target.lstat()
    if not stat.S_ISDIR(location.st_mode) or _is_link(location):
        raise ReportError(UNSAFE)
    stamps = {}
    with os.scandir(target) as entries:
        for entry in entries:
            if entry.name not in names:
                raise ReportMismatch(MISMATCH)
            # Windows DirEntry.stat() can omit the file identity and link count.
            info = os.lstat(entry.path)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or _is_link(info):
                raise ReportError(UNSAFE)
            stamps[entry.name] = _identity(info)
    if stamps.keys() != names:
        raise ReportMismatch(MISMATCH)
    return _identity(location), stamps


def _compare_file(path, stamp, expected):
    # Do not parse a supplied database, HTML, Markdown or CSV. Even if a file
    # changed after enumeration, only read a verified regular file descriptor.
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as actual:
        info = os.fstat(actual.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or _identity(info) != stamp:
            raise ReportError(UNSAFE)
        while chunk := expected.read(VERIFY_BLOCK):
            if isinstance(chunk, str):
                chunk = chunk.encode('ascii')
            if actual.read(len(chunk)) != chunk:
                raise ReportMismatch(MISMATCH)
        if actual.read(1):
            raise ReportMismatch(MISMATCH)
        if _identity(os.fstat(actual.fileno())) != stamp:
            raise ReportError(UNSAFE)


def export(database, output, before, sqlite=False, *, measurements=False, verify=False):
    if type(measurements) is not bool:
        raise ReportError('An explicit Boolean choice is required for measurement rows.')
    source, target = _local(database), _local(output)
    if type(verify) is not bool:
        raise ReportError('An explicit Boolean choice is required for verification.')
    if not verify and (os.path.lexists(target) or not target.parent.is_dir()):
        raise ReportError('Choose a new directory inside an existing local directory.')
    try:
        end = date.fromisoformat(before)
    except ValueError:
        raise ReportError('Use the first day of a month in YYYY-MM-DD format.') from None
    if end.isoformat() != before or end.day != 1 or end > datetime.now(timezone.utc).date() or end.year < 1970:
        raise ReportError('Use a first day of the month in YYYY-MM-DD format up to today.')
    cutoff = datetime(end.year, end.month, 1, tzinfo=timezone.utc).timestamp()
    if verify:
        names = {'observations.csv', 'methodology.md', 'report.html'}
        if sqlite:
            names.add(DATASET)
        if measurements:
            names.add(MEASUREMENTS)
        snapshot = _stamp(source)
        original = _inventory(target, names)
    # Stage only the allowlisted CSV. No output directory exists until the
    # source stamp and all datasets have passed their consistency checks.
    with (tempfile.TemporaryFile(mode='w+', encoding='ascii', newline='')
          if measurements else nullcontext()) as stream:
        rows, histograms = _scan(source, cutoff, stream)
        files = {name: content.encode('utf-8') for name, content in (
            ('observations.csv', _csv(rows)), ('methodology.md', _method(before, sqlite, measurements)),
            ('report.html', _html(rows, before, histograms)))}
        if sqlite:
            files[DATASET] = _dataset(rows, histograms, before)
        if verify:
            _, stamps = original
            for name, content in files.items():
                _compare_file(target / name, stamps[name], io.BytesIO(content))
            if stream is not None:
                _compare_file(target / MEASUREMENTS, stamps[MEASUREMENTS], stream)
            if _inventory(target, names) != original or _stamp(source) != snapshot:
                raise ReportError(UNSAFE)
        else:
            _write(target, files, stream)
    return len(rows)


# Retain a row even for an orphaned observation. Project bounded fields only.
# In particular a private access or oversized verdict never reaches json.loads.
_HISTORY_QUERY = """
    SELECT CASE WHEN typeof(o.started_at) IN ('integer','real') THEN o.started_at END,
           CASE WHEN typeof(o.finished_at) IN ('integer','real') THEN o.finished_at END,
           CASE WHEN typeof(o.endpoint_id)='text' AND length(CAST(o.endpoint_id AS BLOB))=16
                THEN o.endpoint_id END,
           CASE WHEN typeof(e.canonical)='text' AND length(CAST(e.canonical AS BLOB)) BETWEEN 1 AND 512
                THEN e.canonical END,
           CASE WHEN typeof(o.profile_id)='text' AND length(CAST(o.profile_id AS BLOB)) BETWEEN 1 AND 256
                THEN o.profile_id END,
           CASE WHEN typeof(o.profile_revision)='integer' AND o.profile_revision>0 THEN o.profile_revision END,
           CASE WHEN typeof(o.error_code)='text' AND length(CAST(o.error_code AS BLOB))<=128
                THEN o.error_code END,
           CASE WHEN a.mode='none' AND a.secret_ref IS NULL
                  AND typeof(o.access_revision)='integer' AND o.access_revision>0
                  AND (o.error_code IS NULL OR (typeof(o.error_code)='text' AND length(CAST(o.error_code AS BLOB))<=128))
                  AND typeof(o.verdict)='text' AND length(CAST(o.verdict AS BLOB)) BETWEEN 1 AND ?
                THEN o.verdict END
      FROM observations o
      LEFT JOIN endpoints e ON e.id=o.endpoint_id
      LEFT JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
                            AND a.access_revision=o.access_revision
     ORDER BY o.rowid
"""


def _history_values(sequence, record):
    at, finished, endpoint, canonical, profile, revision, error, raw = record
    unknown = (sequence, None, None, 'unknown', None, None)
    if not (endpoint and canonical and profile and revision and raw):
        return (*unknown, 'withheld')
    if at is None or finished is None or not 0 < at <= finished < 253402300800:
        return (*unknown, 'incomplete')
    try:
        verified = _validated_record((endpoint.decode(), canonical.decode(), profile.decode(), revision,
                                      at, error.decode() if error is not None else None, raw))
    except UnicodeError:
        verified = None
    if verified is None:
        return (*unknown, 'withheld')
    row, protocol, _, at, error = verified
    if row.get('access_ref') or row.get('credentials_state') == 'reference':
        return (*unknown, 'withheld')
    passed = _outcome(row, at, error)
    if (passed is None or row.get('cancelled') or row.get('incomplete')
            or row.get('state') in ('pending', 'cancelled', 'paused', 'stopped')
            or (row.get('reputation') and row.get('requests') == 0 and not row.get('samples'))
            or any(value in ('LOCAL_DENIED', 'E_SCOPE_DENYLIST', 'INCOMPLETE')
                   for value in (error, row.get('error_code'), row.get('error')))):
        return (*unknown, 'inconclusive')
    month = datetime.fromtimestamp(int(at), timezone.utc).strftime('%Y-%m')
    return (*_measurement_values(row, sequence, month, protocol, passed), None)


def _history_files(source, stream):
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow((*MEASUREMENT_HEADER, 'reason'))
    with _snapshot(source, all_rows=True) as conn:
        conn.text_factory = bytes  # A damaged TEXT value only withholds its own row.
        count, = conn.execute('SELECT count(*) FROM observations').fetchone()
        for sequence, record in enumerate(conn.execute(_HISTORY_QUERY, (quality.VERDICT_LIMIT,)), 1):
            writer.writerow(_history_values(sequence, record))
    stream.seek(0)
    digest = hashlib.sha256()
    lines = 0
    while block := stream.read(VERIFY_BLOCK):
        lines += block.count('\n')
        digest.update(block.encode('ascii'))
    if lines != count + 1:
        raise ReportError('The history count is inconsistent. Nothing was written.')
    stream.seek(0)
    method = f"""# Private local history

Keep this directory private. Rare observations, ordering and counts can identify activity.
Format research-history/1. Workbench {PRODUCT_VERSION}. Database schema {db.SCHEMA_VERSION}.
One row per stored observation, including the current month. Rows excluding header = {count}.
Sequence starts at 1 in SQLite rowid order in this snapshot. No cutoff or cohort threshold.
Use the identical closed snapshot and release to reproduce the files.

    python -m proxy_workbench research-report --all-history --db DATABASE --output NEW
    python -m proxy_workbench research-report --all-history --db DATABASE --output NEW --verify

Only completed, matched public anonymous checks of global literal addresses qualify.
The month is the UTC start month. Protocol socks5 includes socks5h.
Passed and failed follow the saved Boolean verdict or legacy last-success marker.
Latency is rounded to whole milliseconds (0 to 86400000). Requests are saved integers
from 0 to 1000000. Blank numbers are unavailable. No new checks are executed.

An unknown result contributes neither a pass nor a failure. Only the sequence and a
fixed reason remain. Withheld covers restricted, unreadable or unmatched evidence.
Incomplete means invalid or missing timing. Inconclusive means no reliable verdict,
including interrupted checks and target failures. Missing observations are never inferred.
SHA256SUMS covers the CSV and this file. Verification regenerates both and the checksums.
""".encode('utf-8')
    sums = f'{digest.hexdigest()}  {HISTORY}\n{hashlib.sha256(method).hexdigest()}  methodology.md\n'
    return count, {'methodology.md': method, 'SHA256SUMS': sums.encode('ascii')}


def all_history(database, output, *, verify=False):
    """Keep row coverage separate from the public aggregation and cutoff."""
    source, target = _local(database), _local(output)
    if type(verify) is not bool:
        raise ReportError('An explicit Boolean choice is required for verification.')
    if not verify and (os.path.lexists(target) or not target.parent.is_dir()):
        raise ReportError('Choose a new directory inside an existing local directory.')
    snapshot = _stamp(source)
    names = {HISTORY, 'methodology.md', 'SHA256SUMS'}
    if verify:
        original = _inventory(target, names)
    with tempfile.TemporaryFile(mode='w+', encoding='ascii', newline='') as stream:
        count, files = _history_files(source, stream)
        if _stamp(source) != snapshot:
            raise ReportError(BUSY)
        if verify:
            _, stamps = original
            for name, content in files.items():
                _compare_file(target / name, stamps[name], io.BytesIO(content))
            _compare_file(target / HISTORY, stamps[HISTORY], stream)
            if _inventory(target, names) != original or _stamp(source) != snapshot:
                raise ReportError(UNSAFE)
        else:
            _write(target, files, stream, csv_name=HISTORY)
    return count


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally repeats unrecognized arguments and invalid values.
        super().error('Invalid arguments. See --help.')


def reproduce(output, *, verify=False):
    """Run the built-in fixtures. Never load a supplied plan as executable input."""
    from . import research_reproduce
    target = _local(output)
    if not verify and (os.path.lexists(target) or not target.parent.is_dir()):
        raise ReportError('Choose a new directory inside an existing local directory.')
    names = {'protocol.json', 'methodology.md', MEASUREMENTS, DATASET}
    if verify:
        original = _inventory(target, names)
    try:
        files = research_reproduce.build()
        if files.keys() != names:
            raise ValueError
    except Exception:
        raise ReportError('The offline reference runs failed or disagreed. Nothing was written.') from None
    if verify:
        for name, content in files.items():
            _compare_file(target / name, original[1][name], io.BytesIO(content))
        if _inventory(target, names) != original:
            raise ReportError(UNSAFE)
    else:
        _write(target, files)


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.research_report', description=__doc__, allow_abbrev=False)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--db', help='closed local database file or standalone backup')
    source.add_argument('--reproduce', action='store_true', help='run the built-in offline HTTP reference set twice')
    parser.add_argument('--before', help='exclusive UTC cutoff, first of the month YYYY-MM-DD '
                        '(required with --db unless --all-history)')
    parser.add_argument('--all-history', action='store_true',
                        help='private local CSV of all stored observations, including unknown outcomes')
    parser.add_argument('--output', required=True, help='new local report directory, existing with --verify')
    parser.add_argument('--verify', action='store_true',
                        help='recompute and compare the exact file set and bytes without changing the report')
    parser.add_argument('--sqlite', action='store_true',
                        help=f'also write {DATASET} with released groups and latency histograms')
    parser.add_argument('--measurements', action='store_true',
                        help=f'also write private {MEASUREMENTS} with every eligible check, including rare groups')
    args = parser.parse_args(argv)
    if args.reproduce or args.all_history:
        if (args.reproduce and args.all_history) or args.before is not None or args.sqlite or args.measurements:
            parser.error('Invalid combination.')
    elif args.before is None:
        parser.error('Invalid combination.')
    try:
        if args.all_history:
            count = all_history(args.db, args.output, verify=args.verify)
            print('Verified. All private history files match.' if args.verify
                  else f'Private history written. Keep these files local. Observations: {count}')
            return 0
        if args.reproduce:
            reproduce(args.output, verify=args.verify)
            print('Verified. Both offline runs and all files match.' if args.verify
                  else 'Both offline runs match. Reference dataset written.')
            return 0
        count = export(args.db, args.output, args.before, args.sqlite,
                       measurements=args.measurements, verify=args.verify)
    except ReportMismatch as exc:
        message = 'The reference dataset differs. Check the files and software versions.'
        print(message if args.reproduce else exc, file=sys.stderr)
        return 1
    except ReportError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, UnicodeError, OverflowError):
        print('Could not read the snapshot or create the report. Check the files and permissions.', file=sys.stderr)
        return 2
    print('Verified. All report files match.' if args.verify else f'Released groups: {count}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
