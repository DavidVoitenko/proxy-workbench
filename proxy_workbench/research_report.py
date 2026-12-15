"""Create a standalone report, research CSV and optional SQLite dataset from a stopped Workbench database."""
from __future__ import annotations

import argparse
from contextlib import closing
import csv
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
import io
import json
import os
from pathlib import Path
import sqlite3
import sys

from . import db, network_overlap, quality, sourcedesk
from .branding import PRODUCT_VERSION


MIN_HOSTS = 10
SCHEMA = 'research-report/1'
PROTOCOLS = {'http': 'http', 'https': 'https', 'socks4': 'socks4', 'socks5': 'socks5', 'socks5h': 'socks5'}
HEADER = ('month_utc', 'protocol', 'checks', 'passed', 'failed')
BUSY = 'Use a closed database or a standalone Workbench backup without journals.'
DATASET = 'dataset.sqlite'
DATASET_SCHEMA = 'research-dataset/1'
# Upper bounds in milliseconds for latency of passed checks. The last
# measured bucket is open. Passed checks without a valid latency share a
# separate bucket, so released buckets always sum to the passed count.
LATENCY_EDGES = (100, 250, 500, 1000, 2000, 5000)
UNMEASURED = len(LATENCY_EDGES) + 1


class ReportError(ValueError):
    """Fixed messages only. Raw database rows and file names stay local."""


def _local(value):
    raw = os.fspath(value)
    if not raw.strip() or not raw.isprintable() or '://' in raw or raw.startswith(('//', '\\\\')):
        raise ReportError('Use local paths.')
    path = Path(raw).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ReportError('Symbolic links are not supported.')
    return path


def _stamp(path):
    if path.is_symlink() or not path.is_file():
        raise ReportError('Select a regular Workbench database file.')
    # An immutable SQLite reader cannot see outstanding WAL transactions.
    if any(os.path.lexists(str(path) + suffix) for suffix in ('-wal', '-shm', '-journal')):
        raise ReportError(BUSY)
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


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


def _measure(record):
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
    passed = _outcome(row, at, error)
    if passed is None:
        return None
    month = datetime.fromtimestamp(int(at), timezone.utc).strftime('%Y-%m')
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


def _read(path, cutoff):
    return _scan(path, cutoff)[0]


def _scan(path, cutoff):
    """Stream qualifying checks once. Memory grows with groups, not rows."""
    initial = _stamp(path)
    groups = {}
    latency = {}
    uri = path.as_uri() + '?mode=ro&immutable=1'
    with closing(sqlite3.connect(uri, uri=True, timeout=0)) as conn:
        # Also bound SQLite's own conversions before the SELECT length checks.
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * quality.VERDICT_LIMIT)
        conn.execute('PRAGMA query_only=ON')
        conn.execute('PRAGMA trusted_schema=OFF')
        if db.read_header(conn) != (db.SCHEMA_VERSION, db.APPLICATION_ID):
            raise ReportError('Expected a database from the current Workbench schema.')
        if conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND "
                        "name IN ('observations','accesses','endpoints')").fetchone()[0] != 3:
            raise ReportError('The database lacks the saved check tables.')
        for record in conn.execute(_QUERY, (cutoff, quality.VERDICT_LIMIT)):
            sample = _measure(record)
            if sample is None:
                continue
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


def _html(rows, before):
    checks = sum(row[2] for row in rows)
    passed = sum(row[3] for row in rows)
    summary = (f'{passed:,} of {checks:,} released checks passed ({100 * passed / checks:.1f}%).'
               if checks else 'No groups meet the inclusion and privacy rules. No pass rate is available.')
    peak = max((row[2] for row in rows), default=0)
    body = []
    for month, protocol, n, yes, no in rows:
        share = f'{100 * yes / n:.1f}%'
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
sample only and cannot establish current availability.</p></main></html>
"""


def _method(before, sqlite=False):
    text = f"""# Saved checks by month

Proxy Workbench {PRODUCT_VERSION} · {SCHEMA} · Workbench schema {db.SCHEMA_VERSION}

Reproduce from the same closed standalone database, using the same Workbench and Python versions.

    python -m proxy_workbench.research_report --db INPUT --before {before} --output NEW_DIRECTORY{' --sqlite' if sqlite else ''}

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


def _write(target, files):
    """Create every file or none. Only files this call created are removed."""
    target.mkdir(mode=0o700)
    created = []
    try:
        for name, content in files.items():
            with (target / name).open('xb') as stream:
                created.append(target / name)
                stream.write(content)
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


def export(database, output, before, sqlite=False):
    source, target = _local(database), _local(output)
    if os.path.lexists(target) or not target.parent.is_dir():
        raise ReportError('Choose a new directory inside an existing local directory.')
    try:
        end = date.fromisoformat(before)
    except ValueError:
        raise ReportError('Use the first day of a month in YYYY-MM-DD format.') from None
    if end.isoformat() != before or end.day != 1 or end > datetime.now(timezone.utc).date() or end.year < 1970:
        raise ReportError('Use a first day of the month in YYYY-MM-DD format up to today.')
    cutoff = datetime(end.year, end.month, 1, tzinfo=timezone.utc).timestamp()
    rows, histograms = _scan(source, cutoff)
    # Build and verify everything before the directory exists.
    files = {name: content.encode('utf-8') for name, content in (
        ('observations.csv', _csv(rows)), ('methodology.md', _method(before, sqlite)),
        ('report.html', _html(rows, before)))}
    if sqlite:
        files[DATASET] = _dataset(rows, histograms, before)
    _write(target, files)
    return len(rows)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse normally repeats unrecognized arguments and invalid values.
        super().error('Invalid arguments. See --help.')


def main(argv=None):
    parser = _Parser(prog='python -m proxy_workbench.research_report', description=__doc__, allow_abbrev=False)
    parser.add_argument('--db', required=True, help='closed local database file or standalone backup')
    parser.add_argument('--before', required=True, help='exclusive UTC cutoff, first of the month YYYY-MM-DD')
    parser.add_argument('--output', required=True, help='new local report directory')
    parser.add_argument('--sqlite', action='store_true',
                        help=f'also write {DATASET} with released groups and latency histograms')
    args = parser.parse_args(argv)
    try:
        count = export(args.db, args.output, args.before, args.sqlite)
    except ReportError as exc:
        print(exc, file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, UnicodeError, OverflowError):
        print('Could not read the snapshot or create the report. Check the files and permissions.', file=sys.stderr)
        return 2
    print(f'Released groups: {count}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
