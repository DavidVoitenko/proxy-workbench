"""Compare complete saved paths in one job, without retaining its measurements."""
from collections import Counter, deque
import re
import time

from . import db, http_outcomes, local_failures, target_health as health, target_health_history as history
from .proxytool import TARGET_OUTAGE_HOSTS, TARGET_OUTAGE_WINDOW_S, normalize_custom, snapshot_network


_GATEWAYS = {'http_502', 'http_503', 'http_504'}
_COMPARABLE = _GATEWAYS | {'passed', 'connection', 'unstable'}
_MAX_HOSTS = 4096
_MAX_WINDOWS = 20


def desktop(conn, body):
    """Use only the selected public job in the GUI's read-only transaction."""
    if (type(body) is not dict or set(body) != {'job_id', 'batch'} or body['batch'] is not True
            or type(body['job_id']) is not str or not re.fullmatch('job-[0-9a-f]{16}', body['job_id'])):
        raise local_failures.LocalFailureError('invalid_request')
    key = body['job_id']
    if (conn is None or db.read_header(conn)[1] != db.APPLICATION_ID
            or not any(job['job_id'] == key for job in local_failures.recent(conn)['jobs'])):
        raise local_failures.LocalFailureError('job_unavailable')
    try:
        scope, raw = history._profile(conn, key)
        config = health._decode(raw)
        return review(conn, scope, config, time.time())
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError, IndexError):
        raise local_failures.LocalFailureError('batch_unavailable') from None


def _ordered(conn, key, now):
    # A worker may finish out of order. Sort only queue numbers, rowids and
    # times in SQLite. Fetch each bounded verdict separately by primary key.
    return conn.execute("""
        WITH queue AS (
            SELECT rowid AS seq, row_number() OVER (ORDER BY rowid) AS position
            FROM job_item WHERE job_id=?)
        SELECT q.position, q.seq,
            CASE WHEN typeof(o.started_at) IN ('integer','real') AND o.started_at>0 AND o.started_at<=?
                 THEN o.started_at END AS measured
        FROM queue q JOIN job_item i ON i.rowid=q.seq
        LEFT JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id
            AND o.endpoint_id=i.endpoint_id
        ORDER BY measured, q.position""", (key, now))


def _signals(row, reports, pair, targets):
    """Measure all targets first. A job's one direct GET only checks target zero."""
    counts = http_outcomes.counts(row['samples'])
    if (type(row.get('successes')) is not int or row['successes'] != sum(s['ok'] for s in row['samples'])
            or any(row.get(k) != counts[k] for k in ('outcomes', 'http_responses'))
            or row.get('valid_until') is None or row.get('tls_verified', True) is not True):
        raise ValueError
    observed = []
    for target, report in zip(targets, reports):
        local, _ = health._local_signals(dict(row=row), target, dict(report, control='missing'))
        if local == 'connection':
            # Reply metadata or body bytes contradict a pre-response failure.
            samples = (s for s in row['samples'] if s['target'] == report['target'])
            summary = row['probe_targets'][report['target']]
            if any(s.get('wire') or s.get('headers_sent') or s.get('bytes') for s in (summary, *samples)):
                local = 'ambiguous_connection'
        if report['transfer']['finding'] == 'client_limit':
            local = 'client_limit'
        observed.append(local)
    if all(signal == 'connection' for signal in observed) and (
            row.get('is_working') is True or row.get('check_passed') is True):
        raise ValueError
    if not pair:
        return observed, None
    _, paired = health._local_signals(dict(row=row, **pair), targets[0], reports[0])
    return observed, paired


class _Window:
    def __init__(self, start, targets):
        self.start = self.end = start
        self.hosts = set()
        self.capped = False
        self.rows = 0
        self.counts = [Counter() for _ in targets]
        self.pairs = Counter()
        self.reasons = set()
        self.failed_item = None
        self.failed_host = None

    def add(self, position, record, scope, config, now):
        self.rows += 1
        row, reports, pair = health._saved_observation(record, scope, config, {}, now)
        if (row is None or record[4] != scope['access_revision']
                or row.get('network_id') != snapshot_network(config)
                or row.get('mode') != config.get('mode', 'services')):
            raise ValueError
        host = health._comparison_host(normalize_custom(row['proxy']))
        if host is None:
            raise ValueError
        signals, paired = _signals(row, reports, pair, config['targets'])
        self.pairs[paired or ('unusable' if record[6] is not None else 'missing')] += 1
        for counts, signal in zip(self.counts, signals):
            counts[signal] += 1
            if signal not in _COMPARABLE:
                self.reasons.add(signal)
        if set(signals) == {'connection'}:
            if self.failed_item is not None or host in self.hosts:
                self.reasons.add('multiple_or_inconsistent_paths')
            self.failed_item, self.failed_host = position, host
        elif host == self.failed_host:
            self.reasons.add('multiple_or_inconsistent_paths')
        if len(self.hosts) < _MAX_HOSTS:
            self.hosts.add(host)
        elif host not in self.hosts:
            self.capped = True

    def result(self, origin, target_hosts, attempts, untimed):
        reasons = self.reasons
        if attempts < 2:
            reasons.add('insufficient_attempts')
        if len(self.hosts) < TARGET_OUTAGE_HOSTS:
            reasons.add('insufficient_endpoint_hosts')
        if None in target_hosts or len(target_hosts) < 2:
            reasons.add('insufficient_target_hosts')
        elif len(target_hosts) != len(self.counts):
            reasons.add('repeated_target_host')
        result = dict(start_offset_s=self.start - origin, end_offset_s=self.end - origin, rows=self.rows,
                      endpoint_hosts=len(self.hosts), hosts_capped=self.capped,
                      targets=[dict(target=i, counts=c) for i, c in enumerate(self.counts)],
                      first_target_pairs=self.pairs, finding='unknown', cause='unknown')
        if all(c == {'connection': self.rows} for c in self.counts):
            reasons.discard('multiple_or_inconsistent_paths')
        elif self.failed_item and untimed:
            reasons.add('untimed_items')
        if not reasons:
            self._classify(result)
        return dict(result, reasons=sorted(reasons))

    def _classify(self, result):
        only = [next(iter(c)) if len(c) == 1 else None for c in self.counts]
        if all(signal == 'passed' for signal in only):
            result.update(finding='passed')
        elif all(signal == 'connection' for signal in only):
            result.update(finding='shared_connection')
            if self.pairs == {'device_network': self.rows}:
                result.update(cause='device_network')
        elif self.failed_item and all(c == {'passed': self.rows - 1, 'connection': 1} for c in self.counts):
            if self.capped:
                self.reasons.add('host_limit')
                return
            result.update(finding='single_address', failed_item=self.failed_item)
            if self.pairs == {'passed': self.rows - 1, 'connection': 1}:
                result.update(cause='path')
        elif all(signal == 'passed' or signal in _GATEWAYS for signal in only):
            failed = [i for i, signal in enumerate(only) if signal in _GATEWAYS]
            result.update(finding='target' if len(failed) == 1 else 'multiple_targets', failed_targets=failed)
            if 0 in failed and self.pairs == {only[0]: self.rows}:
                result.update(corroborated_target=0)
                if len(failed) == 1:
                    result.update(cause='target')
        elif any(len(c) > 1 or 'unstable' in c for c in self.counts):
            result.update(finding='unstable')
        else:
            self.reasons.add('inconsistent_observations')


def review(conn, scope, config, now):
    """Stream the entire queue. Keep recent details and totals over all windows."""
    health._check_profile(config)
    targets = config['targets']
    hosts = {health._comparison_host(t['url']) for t in targets}
    windows = deque(maxlen=_MAX_WINDOWS)
    findings = Counter()
    origin = window = None
    total = unavailable = untimed = 0

    def finish():
        summary = window.result(origin, hosts, config['attempts'], untimed)
        findings[summary['finding']] += 1
        windows.append(summary)

    for position, seq, at in _ordered(conn, scope['job_id'], now):
        total += 1
        if at is None:  # SQLite sorts all gaps first, before any window is assessed.
            untimed += 1
            unavailable += 1
            continue
        if window is None:
            origin = at
        elif at - window.start > TARGET_OUTAGE_WINDOW_S:
            finish()
            window = None
        if window is None:
            window = _Window(at, targets)
        window.end = at
        record = history._records(conn, scope, 1, seq=seq).fetchone()
        try:
            window.add(position, record, scope, config, now)
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            unavailable += 1
            window.reasons.add('unavailable')
            for counts in window.counts:
                counts['unavailable'] += 1
    if window:
        finish()
    return dict(version=1, total=total, unavailable=unavailable, untimed=untimed,
                target_hosts=len(hosts - {None}), window_seconds=TARGET_OUTAGE_WINDOW_S,
                findings=findings, omitted_windows=sum(findings.values()) - len(windows), windows=list(windows))
