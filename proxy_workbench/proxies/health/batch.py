"""Compare complete saved paths in one job, without retaining its measurements."""
from collections import Counter, deque
import math
import re
import time
from urllib.parse import urlsplit

from proxy_workbench.base.storage import db
from proxy_workbench.base import http_outcomes
from . import local_failures
from ..results import quality
from . import summary as health, history, plan as target_health_plan
from . import connectivity, diagnosis as target_health_diagnosis, https as target_health_https
from ..checks.engine import TARGET_OUTAGE_HOSTS, TARGET_OUTAGE_WINDOW_S, normalize_custom, row_fresh, snapshot_network


_GATEWAYS = {'http_502', 'http_503', 'http_504'}
_COMPARABLE = _GATEWAYS | {'passed', 'connection', 'unstable', 'repeated_interruption'}
_MAX_HOSTS = 4096
_MAX_WINDOWS = 20


def desktop(conn, body, *, dns=None):
    """Read the selected public queue and optionally its earlier checks in the same snapshot."""
    if (type(body) is not dict or body.get('batch') is not True
            or type(body.get('job_id')) is not str or not re.fullmatch('job-[0-9a-f]{16}', body['job_id'])):
        raise local_failures.LocalFailureError('invalid_request')
    key = body['job_id']
    if 'period' in body and dns is None:
        _validate_period(body)
    elif set(body) - {'job_id', 'batch', 'connectivity'} or body.get('connectivity', True) is not True:
        raise local_failures.LocalFailureError('invalid_request')
    if conn is None or db.read_header(conn)[1] != db.APPLICATION_ID:
        raise local_failures.LocalFailureError('job_unavailable')
    keys = [job['job_id'] for job in local_failures.recent(conn)['jobs']]
    if key not in keys:
        raise local_failures.LocalFailureError('job_unavailable')
    try:
        scope, raw = history._profile(conn, key)
        config = health._decode(raw)
        if 'period' in body:
            return _period(conn, scope, config, keys[keys.index(key):], body)
        if dns is not None:
            # Match CLI history coverage, without Desktop's live recovery offers.
            return review(conn, scope, config, dns.now, keys=keys, dns=dns)
        return review(conn, scope, config, time.time(), keys=keys if body.get('connectivity') else None,
                      desktop=True)
    except local_failures.LocalFailureError:
        raise
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError, IndexError):
        raise local_failures.LocalFailureError('batch_unavailable') from None


def _validate_period(body):
    choices = body['period'] == 'choices'
    fields = {'job_id', 'batch', 'period', 'jobs'}
    keys = body.get('jobs')
    if (body['period'] not in ('choices', 'review')
            or set(body) != (fields if choices else fields | {'service'})
            or type(keys) is not list or not (1 if choices else 2) <= len(keys) <= 20
            or keys[0] != body['job_id']
            or any(type(k) is not str or not re.fullmatch('job-[0-9a-f]{16}', k) for k in keys)
            or len(set(keys)) != len(keys)
            or not choices and (type(body['service']) is not int or not 1 <= body['service'] <= 20)):
        raise local_failures.LocalFailureError('invalid_request')


def _period(conn, scope, config, keys, body):
    """Revalidate both ends and all intermediate jobs in the current read snapshot."""
    health._check_profile(config)
    positions = [i for i, key in enumerate(keys) if conn.execute(
        'SELECT 1 FROM job WHERE id=? AND profile_id=? AND profile_revision=?',
        (key, scope['profile_id'], scope['profile_revision'])).fetchone()]
    if body['period'] == 'choices':
        # Return positions in the caller's already displayed list, never a profile ID or URL.
        if keys != body['jobs']:
            raise local_failures.LocalFailureError('job_unavailable')
        return dict(positions=positions, services=len(config['targets']))
    selected = body['jobs']
    if selected != [keys[i] for i in positions[:len(selected)]]:
        raise local_failures.LocalFailureError('job_unavailable')
    if body['service'] > len(config['targets']):
        raise local_failures.LocalFailureError('invalid_request')
    return review(conn, scope, config, time.time(), keys=selected, period_service=body['service'])


def _ordered(conn, key, now, *, detect_duplicates=False):
    # A worker may finish out of order. Sort only queue numbers, rowids and
    # times in SQLite. Fetch each bounded verdict separately by primary key.
    duplicate = 'q.seq != min(q.seq) OVER (PARTITION BY o.rowid)' if detect_duplicates else '0'
    repeated = 'count(*) OVER (PARTITION BY endpoint_id) > 1' if detect_duplicates else '0'
    queue = conn.execute(f"""
        WITH queue AS (
            SELECT rowid AS seq, row_number() OVER (ORDER BY rowid) AS position, {repeated} AS repeated
            FROM job_item WHERE job_id=?)
        SELECT q.position, q.seq,
            CASE WHEN typeof(o.started_at) IN ('integer','real') AND o.started_at>0 AND o.started_at<=?
                 THEN o.started_at END AS measured, {duplicate}, q.repeated,
            i.state='pending' AND i.observation_id IS NULL AND i.error_code IS NULL
        FROM queue q JOIN job_item i ON i.rowid=q.seq
        LEFT JOIN observations o ON o.id=i.observation_id AND o.job_id=i.job_id
            AND o.endpoint_id=i.endpoint_id
        ORDER BY measured, q.position""", (key, now))
    start = None
    for position, seq, at, duplicate, repeated, pending in queue:
        if start is None or at - start > TARGET_OUTAGE_WINDOW_S:
            start = at
        yield position, seq, at, start, duplicate, repeated, pending


class _FollowUp:
    """One slot per queue position and service, independent of overlapping comparisons."""
    def __init__(self, targets, now, digest=None):
        self.digest = digest
        self.plan = target_health_plan.Queue(targets, now)
        self.width = len(targets)
        self.groups = {}
        self.items = 0

    def add(self, signals):
        touched = set()
        for index, reason in enumerate(signals):
            if reason == 'passed':
                continue
            if reason not in self.groups:
                self.groups[reason] = dict(items=0, by_target=[0] * self.width)
            group = self.groups[reason]
            group['by_target'][index] += 1
            if reason not in touched:
                group['items'] += 1
                touched.add(reason)
        if touched:
            self.items += 1

    def result(self, report):
        pause = report.get('service_pause', {})
        # Verified pending positions have no observation and already belong to untimed.
        pending = pause.get('pending', 0)
        groups = self.groups.copy()
        for reason, count in (('pending', pending), ('untimed', report['untimed'] - pending)):
            if count:
                groups[reason] = dict(items=count, by_target=[count] * self.width)
        finding = report['diagnosis']['finding']
        step, retry = 'unknown', 'unknown'
        if pause.get('delay') == 'active':
            step, retry = 'wait_for_pause', 'after_pause_and_confirmation'
        elif pause:
            step = 'confirm_before_retry'
            if pause['delay'] == 'expired':
                retry = 'confirmation_required'
        elif 'duplicate_observation' not in groups:
            if finding in ('possible_internet_connection', 'internet_connection', 'dns_failure'):
                step = 'check_network'
            elif finding == 'path':
                step = 'inspect_path'
            elif finding in ('target', 'gateway_response'):
                step = 'review_service'
            elif finding == 'passed' and not groups:
                step, retry = 'none', 'not_indicated'
        checks = sum(sum(group['by_target']) for group in groups.values())
        return dict(items=self.items + report['untimed'], checks=checks, reasons=groups, next_step=step, retry=retry)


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
        elif local == 'unsupported' and report['transfer'].get('reason') == 'different_lengths':
            # Every attempt was interrupted. Compare lengths at window scope.
            local = 'repeated_interruption'
        observed.append(local)
    if all(signal == 'connection' for signal in observed) and (
            row.get('is_working') is True or row.get('check_passed') is True):
        raise ValueError
    if not pair:
        return observed, None
    if observed[0] in ('repeated_interruption', 'client_limit'):
        # Keep status evidence separate from the optional direct body comparison.
        direct = reports[0]['control']
        control = pair['control']
        probe = control['probes'][-1]
        if (direct in health._REFUSALS.values()
                or direct == 'reachable' and control.get('code') is None
                and health._clean_success(probe, targets[0].get('statuses', range(200, 300)))):
            return observed, f"http_{probe['status']}"
        return observed, 'unusable'
    _, paired = health._local_signals(dict(row=row, **pair), targets[0], reports[0])
    if (paired == 'connection' and 'direct_body' in pair
            and pair['direct_body']['state'] != 'complete'):
        # An incomplete direct transfer cannot serve as a successful comparator.
        return observed, 'unusable'
    return observed, paired


def selected_read(row, reports, pair, targets):
    """Compare only this job's first target. A history window can contain other jobs."""
    result = dict(direct_body=pair['direct_body'], direct_status=pair['control']['probes'][-1].get('status'))
    try:
        signals, paired = _signals(row, reports, pair, targets)
        if (signals[0] != 'repeated_interruption' or paired != 'http_200'
                or target_health_diagnosis.row_conflict(row, targets)):
            return result
        transfer = reports[0]['transfer']
        count = transfer.get('received_bytes')
        bounds = dict(min_bytes=transfer.get('min_bytes', count), max_bytes=transfer.get('max_bytes', count))
        result.update(**bounds, direct_comparison=target_health_diagnosis._direct_comparison([pair], bounds))
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
        pass  # An inconsistent proxy summary cannot establish a comparison.
    return result


class _Families:
    """Compare numeric proxy hosts only. Never infer the service's address family."""
    def __init__(self):
        self.transport = None
        self.signals = {}
        self.first = {}
        self.last = {}

    def add(self, host, row, signals, paired):
        if (isinstance(host, str) or paired not in ('passed', 'connection')
                or set(signals) != {paired}):
            return False
        url = urlsplit(row['proxy'])
        transport = url.scheme, url.port
        family = host.version
        if (not all(transport) or self.transport not in (None, transport)
                or self.signals.get(family, paired) != paired):
            return False
        if paired == 'connection':
            # DNS, handshake, reset and read errors cannot establish this pattern.
            if any(s.get('error_code') not in ('TCP_TIMEOUT', 'UNREACHABLE')
                   or not connectivity._no_connection(s) for s in row['samples']):
                return False
            for item in (row, *row['probe_targets']):
                if (not connectivity._no_connection(item, summary=True)
                        or any(item.get(k) not in (None, 'tcp') for k in ('stage', 'error_stage'))
                        or any(health._classify_marker(item[k])[0] != 'tcp'
                               for k in ('code', 'error_code', 'error') if item.get(k))):
                    return False
        self.transport = transport
        self.signals[family] = paired
        self.first.setdefault(family, row['checked_at'])
        self.last[family] = row['checked_at']
        return True

    def evidence(self, hosts):
        # If all IPv4 checks preceded all IPv6 checks, a change in network
        # conditions during the job would explain the same observations.
        if len(self.signals) != 2 or max(self.first.values()) > min(self.last.values()):
            return None
        counts = Counter(host.version for host in hosts)
        if min(counts.values()) < 2:
            return None
        failed = [f for f, signal in self.signals.items() if signal == 'connection']
        if len(failed) == 2:
            return None
        return dict(cohort=(self.transport, hosts), ipv4_hosts=counts[4], ipv6_hosts=counts[6],
                    failed=failed[0] if failed else None)


def _family_report(records):
    """The selected queue comes first. Compare only its immediate predecessor."""
    selected = records[0]
    sample = selected.get('families')
    if not sample:
        return None
    result = dict(ipv4_hosts=sample['ipv4_hosts'], ipv6_hosts=sample['ipv6_hosts'],
                  latest_window_fresh=selected['diagnosis']['latest_window_fresh'])
    failed = sample['failed']
    if failed:
        passed = 4 if failed == 6 else 6
        return dict(result, finding='asymmetry', failed_family=failed, passed_family=passed,
                    summary=f'Every path through an IPv{failed} proxy failed to connect. '
                            f'All services passed through IPv{passed} proxies. The direct check passed.',
                    recommendation='Review connection logs for the affected proxy paths. '
                                   'The cause and the service IP family are unknown.')
    if len(records) > 1:
        previous = records[1]
        earlier = previous.get('families')
        if (earlier and earlier['failed'] and earlier['cohort'] == sample['cohort']
                and previous['observed_until'] < selected['start']
                and all(r['observed_until'] < previous['start'] for r in records[2:])):
            return dict(result, finding='recovery', recovered_family=earlier['failed'],
                        summary=f"Previously failing IPv{earlier['failed']} proxy paths passed. "
                                'The same proxies passed every service on both families. The direct check passed.')


class _Window:
    def __init__(self, start, targets, *, peers=False):
        self.peers = peers
        self.families = None if peers else _Families()
        self.blocker = None
        self.direct_at = None
        self.control = None
        self.endpoints = {}
        self.shortest = None
        self.cut_path = None
        self.body_limit = None
        self.dns_only = False
        self.fresh = True
        self.start = self.end = start
        self.hosts = set()
        self.capped = False
        self.rows = 0
        self.counts = [Counter() for _ in targets]
        self.reads = [{} for _ in targets]
        self.pairs = Counter()
        self.reasons = set()
        self.failed_item = None
        self.failed_host = None
        self.failed_endpoint = self.failed_at = None

    def measure(self, conn, position, seq, at, scope, config, now, *, overlap=None, https=None,
                started=None, follow_up=None, repeated=False, record=None):
        if record is None:
            record = history._records(conn, scope, 1, seq=seq).fetchone()
        windows = (self, overlap) if overlap else (self,)
        for window in windows:
            window.rows += 1
            window.end = at
        try:
            row, reports, pair = health._saved_observation(record, scope, config, {}, now)
            if (row is None or record[4] != scope['access_revision']
                    or row.get('network_id') != snapshot_network(config)
                    or row.get('mode') != config.get('mode', 'services')):
                raise ValueError
            host = health._comparison_host(normalize_custom(row['proxy']))
            if host is None:
                raise ValueError
            # The legacy windows, device and transfer diagnoses describe the first service.
            first_pair = {} if pair.get('target') else pair
            signals, paired = _signals(row, reports, first_pair, config['targets'])
            if https is not None:
                https.add(position, row, reports, pair, signals, record[8], started)
            for window in windows:
                if not first_pair or now - at > TARGET_OUTAGE_WINDOW_S or not row_fresh(row, now):
                    window.fresh = False
                window.add(position, record, config, row, reports, first_pair, host, signals,
                           'missing' if pair.get('target') else paired)
        except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
            for window in windows:
                window.fresh = False
                window.reasons.add('unavailable')
                for counts in window.counts:
                    counts['unavailable'] += 1
            if follow_up is not None:
                follow_up.add(['unavailable'] * len(self.counts))
                follow_up.plan.gap(position, 'unavailable')
        else:
            if follow_up is not None:
                # A complete one-attempt plan lacks repetition, not an attempt.
                reasons = ['insufficient_attempts' if reason == 'incomplete' and report['complete']
                           and report['planned'] == 1 else reason for reason, report in zip(signals, reports)]
                follow_up.add(reasons)
                if repeated:
                    follow_up.plan.gap(position, 'duplicate_endpoint')
                else:
                    follow_up.plan.add(position, row, reasons, reports, digest=follow_up.digest, finished=record[8])
        return record[0]

    def add(self, position, record, config, row, reports, pair, host, signals, paired):
        if not self.peers and not self.blocker and target_health_diagnosis.row_conflict(row, config['targets']):
            self.blocker = 'summary_conflict'
        if not self.blocker and paired in ('device_network', 'passed'):
            expected = 'passed' if paired == 'passed' else 'connection'
            if set(signals) == {expected}:
                # All rows in a job share one bound control. Only a second
                # independent job can corroborate a DNS failure.
                self.dns_only = (not self.peers and paired == 'device_network'
                                 and pair['control']['probes'][1]['ok'])
                self.blocker = connectivity.blocker(row, pair['control'], paired == 'passed', config['targets'],
                                                    dns_only=self.dns_only)
        if self.families and (self.blocker or host in self.hosts or self.capped
                              or not self.families.add(host, row, signals, paired)):
            self.families = None
        if not self.peers and len(self.endpoints) < _MAX_HOSTS:
            self.endpoints[record[0]] = position
        if signals[0] == 'repeated_interruption':
            self.cut_path = (position, record[0])
        if signals[0] == 'client_limit' and reports[0]['transfer']['reason'] == 'body_limit':
            self.body_limit = reports[0]['transfer']['limit_bytes']
        if pair:
            self.direct_at = pair['control_at']
            dns, tcp, http = pair['control']['probes']
            self.control = dict(dns_passed=dns['ok'], tcp_passed=tcp['ok'], http_status=http.get('status'))
            if 'direct_body' in pair:
                self.control['direct_body'] = pair['direct_body']
            if not self.peers and paired == 'passed' and signals[0] == 'passed':
                # A successful but shorter body does not demonstrate progress.
                cap = config.get('max_bytes')
                limit = config['targets'][0].get('max_body_bytes', cap)
                bodies = [s for s in row['samples'] if s['target'] == 0]
                size = min(s['bytes'] for s in bodies) if (
                    type(cap) is int and type(limit) is int and http.get('status') == 200
                    and all(s['status'] == 200 and s['bytes'] <= min(cap, limit) for s in bodies)) else 0
                self.shortest = min(self.shortest, size) if self.shortest is not None else size
        self.pairs[paired or ('unusable' if record[6] is not None else 'missing')] += 1
        for counts, signal, report, reads in zip(self.counts, signals, reports, self.reads):
            counts[signal] += 1
            if signal == 'repeated_interruption':
                transfer = report['transfer']
                if 'received_bytes' in transfer:
                    low = high = transfer['received_bytes']
                else:
                    low, high = transfer['min_bytes'], transfer['max_bytes']
                reads.update(min_bytes=min(low, reads.get('min_bytes', low)),
                             max_bytes=max(high, reads.get('max_bytes', high)),
                             limit_bytes=transfer['limit_bytes'],
                             attempts=reads.get('attempts', 0) + report['observed'])
            if signal not in _COMPARABLE:
                self.reasons.add(signal)
        if set(signals) == {'connection'}:
            if self.failed_item is not None or host in self.hosts:
                self.reasons.add('multiple_or_inconsistent_paths')
            self.failed_item, self.failed_host = position, host
            self.failed_endpoint, self.failed_at = record[0], row['checked_at']
        elif host == self.failed_host:
            self.reasons.add('multiple_or_inconsistent_paths')
        if len(self.hosts) < _MAX_HOSTS:
            self.hosts.add(host)
        elif host not in self.hosts:
            self.capped = True

    def path_evidence(self, evidence):
        """Keep the original path and measurement time private to the history comparison."""
        evidence['endpoints'] = self.endpoints.keys() if len(self.endpoints) == self.rows else None
        if evidence['diagnosis']['finding'] == 'path':
            evidence.update(failed_endpoint=self.failed_endpoint, failed_at=self.failed_at)

    def transfer_evidence(self, evidence, summary):
        """Keep whole-queue comparisons separate from connectivity verdicts."""
        if (self.blocker or len(self.counts) < 2
                or any(c != {'passed': self.rows} for c in self.counts[1:])):
            return
        if summary['reasons'] == ['client_limit']:
            if (self.pairs == {'http_200': self.rows} and self.body_limit
                    and self.counts[0] == {'client_limit': self.rows}):
                evidence['body_limit'] = self.body_limit
            return
        isolated = (summary['finding'] == 'unstable' and self.rows == len(self.hosts)
                    and self.counts[0] == {'repeated_interruption': 1, 'passed': self.rows - 1})
        if not isolated and summary['finding'] != 'similar_interruptions':
            return
        expected = {'http_200': 1, 'passed': self.rows - 1} if isolated else {'http_200': self.rows}
        if self.pairs != expected:
            evidence['transfer_gap'] = ('control_missing' if 'missing' in self.pairs else
                                        'control_unusable' if 'unusable' in self.pairs else 'control_conflict')
        elif not isolated:
            evidence['interruption'] = summary['targets'][0]['interruption']
        else:
            read = self.reads[0]
            if read['min_bytes'] == read['max_bytes']:
                if self.shortest > read['max_bytes']:
                    evidence.update(cut_path=self.cut_path, interruption=read)
                else:
                    evidence['transfer_gap'] = 'peer_progress_unconfirmed'

    def result(self, origin, target_hosts, attempts, untimed):
        reasons = self.reasons
        if attempts < 2:
            reasons.add('insufficient_attempts')
        if len(self.hosts) < TARGET_OUTAGE_HOSTS:
            reasons.add('insufficient_endpoint_hosts')
        # A single URL suffices to compare read positions, never to isolate
        # a service from other targets or establish a cause.
        reads_only = self.counts == [{'repeated_interruption': self.rows}]
        if None in target_hosts or len(target_hosts) < 2 and not reads_only:
            reasons.add('insufficient_target_hosts')
        elif len(target_hosts) != len(self.counts):
            reasons.add('repeated_target_host')
        result = dict(start_offset_s=self.start - origin, end_offset_s=self.end - origin, rows=self.rows,
                      endpoint_hosts=len(self.hosts), hosts_capped=self.capped,
                      targets=[dict(target=i, counts=c) for i, c in enumerate(self.counts)],
                      first_target_pairs=self.pairs, finding='unknown', cause='unknown')
        for target, reads in zip(result['targets'], self.reads):
            if target['counts'] != {'repeated_interruption': self.rows}:
                continue
            # Compare the extremes, never successive pairs or a chosen subset.
            spread = reads['max_bytes'] - reads['min_bytes']
            tolerance = min(1024, reads['min_bytes'] // 100)
            finding = 'unknown'
            if None not in target_hosts and len(self.hosts) >= TARGET_OUTAGE_HOSTS:
                finding = 'similar_interruptions' if spread <= tolerance else 'different_lengths'
            target['interruption'] = dict(reads, tolerance_bytes=tolerance, finding=finding)
            if target['target'] == 0 and len(self.pairs) == 1:
                direct = next(iter(self.pairs))
                if direct.startswith('http_'):
                    read = target['interruption']
                    read['direct_status'] = int(direct[5:])
                    if self.control and 'direct_body' in self.control:
                        read['direct_body'] = self.control['direct_body']
                        if not self.blocker and direct == 'http_200':
                            read['direct_comparison'] = target_health_diagnosis._direct_comparison([self.control], reads)
        if all(c == {'connection': self.rows} for c in self.counts):
            reasons.discard('multiple_or_inconsistent_paths')
        elif self.failed_item and untimed:
            reasons.add('untimed_items')
        if not reasons:
            self._classify(result)
        return dict(result, reasons=sorted(reasons))

    def _classify(self, result):
        only = [next(iter(c)) if len(c) == 1 else None for c in self.counts]
        for target in result['targets']:
            if 'interruption' in target:
                only[target['target']] = target['interruption']['finding']
        if all(signal == 'passed' for signal in only):
            result.update(finding='passed')
        elif all(signal == 'connection' for signal in only):
            result.update(finding='shared_connection')
            if self.pairs == {'device_network': self.rows}:
                result.update(cause='device_network')
        elif all(signal in ('passed', 'similar_interruptions', 'different_lengths') for signal in only):
            failed = [i for i, signal in enumerate(only) if signal != 'passed']
            findings = {only[i] for i in failed}
            result.update(finding=findings.pop() if len(findings) == 1 else 'unstable', failed_targets=failed)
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


def _job(conn, scope, config, now, *, follow_up=None, staged=None):
    """Stream the entire queue. Keep recent details and totals over all windows."""
    health._check_profile(config)
    targets = config['targets']
    hosts = {health._comparison_host(t['url']) for t in targets}
    windows = deque(maxlen=_MAX_WINDOWS)
    findings = Counter()
    diagnosis = target_health_diagnosis.Diagnosis()
    # Independently anchor one 60-second comparison at the saved control.
    # Include every row in that span, even an invalid, late or conflicting one.
    started, anchor, control_target = history.control_interval(conn, scope, config, now)
    https = target_health_https.Comparison(config, now, control_target)
    control_end = anchor
    if control_target:
        anchor = None  # Only a direct check of the first service can anchor a legacy window.
    origin = window = observed = None
    before = after = 0
    last_before = first_after = None
    total = unavailable = untimed = 0

    def finish():
        nonlocal unavailable
        summary = window.result(origin, hosts, config['attempts'], untimed)
        unavailable += window.counts[0]['unavailable']
        findings[summary['finding']] += 1
        diagnosis.batch(summary, window.blocker, dns_only=window.dns_only)
        windows.append(summary)

    queue = _ordered(conn, scope['job_id'], now, detect_duplicates=follow_up is not None)
    for position, seq, at, start, duplicate, repeated, pending in queue:
        total += 1
        if at is None:  # SQLite sorts all gaps first, before any window is assessed.
            if follow_up is not None:
                follow_up.plan.gap(position, 'pending' if pending else 'untimed')
            untimed += 1
            unavailable += 1
            continue
        if window is None:
            origin = at
        elif start != window.start:
            finish()
            window = None
        if window is None:
            window = _Window(at, targets)
        overlap = None
        if anchor:
            if at < anchor - TARGET_OUTAGE_WINDOW_S:
                last_before = at
                before += 1
            elif at > started:
                first_after = first_after or at
                after += 1
            else:
                if observed is None:
                    observed = _Window(at, targets)
                overlap = observed
        if duplicate:
            follow_up.add(['duplicate_observation'] * len(targets))
            follow_up.plan.gap(position, 'duplicate_observation')
        window.measure(conn, position, seq, at, scope, config, now, overlap=overlap,
                       https=https, started=started, repeated=repeated, follow_up=None if duplicate else follow_up,
                       record=staged.get(seq) if staged else None)
    if window:
        finish()
    report = dict(version=1, total=total, unavailable=unavailable, untimed=untimed,
                  target_hosts=len(hosts - {None}), window_seconds=TARGET_OUTAGE_WINDOW_S,
                  diagnosis=diagnosis.result(untimed=untimed),
                  findings=findings, omitted_windows=sum(findings.values()) - len(windows), windows=list(windows))
    report['diagnosis']['latest_window_fresh'] = bool(window and window.fresh and not untimed)
    # Keep absolute times private. A control that covers only part of a job
    # cannot support that job as an independent observation.
    evidence = None
    if window and not untimed:
        direct = window.direct_at if report['diagnosis'].get('control_times') else None
        evidence = dict(start=origin, end=window.end, direct=direct, diagnosis=report['diagnosis'],
                        observed_until=max(window.end, anchor or 0),
                        dns_only=window.dns_only and window.rows == total)
        summary = windows[-1]
        if window.rows == total:
            window.transfer_evidence(evidence, summary)
            window.path_evidence(evidence)
        # Keep the paired device checks visible even when only TCP failed,
        # or when the direct status disagreed with a partial HTTP 200.
        # A single interrupted path and its peers use different pair labels
        # even when they share the same fully paired direct response.
        transfer_pair = ('cut_path' in evidence or evidence.get('transfer_gap') in
                         ('peer_progress_unconfirmed', 'control_conflict'))
        if direct or (window.rows == total and window.direct_at and not window.dns_only and (
                transfer_pair or any(window.pairs[k] == total for k in
                                     ('device_network', 'http_200', 'http_429', 'http_502', 'http_503', 'http_504')))):
            evidence.update(control=window.control, control_at=window.direct_at, shortest=window.shortest)
        if (window.families and window.rows == total == len(window.hosts)
                and len(hosts) == len(targets) >= 2 and None not in hosts
                and config['attempts'] >= 2 and window.direct_at):
            evidence['families'] = window.families.evidence(window.hosts)
        if observed and observed.direct_at and (before or after):
            summary = observed.result(origin, hosts, config['attempts'], untimed)
            scoped = target_health_diagnosis.Diagnosis()
            scoped.batch(summary, observed.blocker, dns_only=observed.dns_only)
            verdict = scoped.result()
            verdict['latest_window_fresh'] = observed.fresh
            report['control_window'] = dict(summary, before=before, after=after,
                                            control_offset_s=anchor - origin, diagnosis=verdict)
            # Retain uncovered spans as barriers between independent controls.
            gaps = []
            if before:
                gaps.append((origin, last_before))
            if after:
                gaps.append((first_after, window.end))
            evidence['observed'] = dict(start=observed.start, end=anchor, gaps=gaps, diagnosis=verdict,
                                        dns_only=observed.dns_only,
                                        direct=anchor if verdict.get('control_times') else None)
            observed.path_evidence(evidence['observed'])
    report['https_comparison'], services = https.result(report)
    report['https_comparisons'] = services
    if evidence:
        if 'interruption' in evidence:
            evidence['verified_read'] = https.supports_transfer(report)
        evidence.update(https=services, https_end=max(window.end, https.latest or 0), https_expires=https.expires,
                        https_control_end=control_end, https_index=control_target,
                        positions=window.endpoints if window.rows == total == len(window.endpoints) else None,
                        https_paths=window.endpoints.keys() if window.rows == total == len(window.endpoints) else None,
                        https_failed=tuple(path.endpoint for path in https.paths))
    return report, evidence


def _offer_recovery(conn, scope, keys, records, service, now):
    """An offline display hint only. Desktop reauthorizes from scratch at preview and execution."""
    decision = service['review']
    if (decision.get('event') != 'paths_recovered' or decision['finding'] != 'paths_passed'
            or not decision['latest_window_fresh']):
        return
    key = scope['job_id']
    if conn.execute('SELECT 1 FROM checkpoint WHERE job_id=? AND name=?', (key, history._CONTROL)).fetchone():
        return
    for newer in keys[:keys.index(key)]:
        if conn.execute('SELECT 1 FROM job WHERE id=? AND profile_id=? AND profile_revision=?',
                        (newer, scope['profile_id'], scope['profile_revision'])).fetchone():
            return
    # The review groups by measurement time, independent of job creation order.
    current = sorted(records, key=lambda r: r['start'])[-decision['jobs']:]
    until = min(current[0]['start'] + TARGET_OUTAGE_WINDOW_S, *(r['https_expires'] for r in current))
    if until > now:
        service['recovery_ms'] = int((until - now) * 1000)


def _queue_stop(conn, scope, config, now, total):
    """Explain a terminal stop without turning an execution checkpoint into samples."""
    key = scope['job_id']
    row = conn.execute("""
        SELECT j.started_at, CAST(c.state_json AS BLOB), e.code, CAST(j.scope_json AS BLOB)
        FROM job j JOIN checkpoint c ON c.job_id=j.id AND c.name='execution'
        JOIN job_event e ON e.job_id=j.id AND e.seq=(
            SELECT max(seq) FROM job_event WHERE job_id=j.id AND type='job.state')
        WHERE j.id=? AND j.state='partial' AND j.created_at<=j.started_at
          AND j.started_at<=j.finished_at AND e.at=j.finished_at AND j.finished_at<=c.at AND c.at<=?
          AND e.code IN ('RATE_LIMITED','TARGET_UNAVAILABLE','E_LIMIT_BUDGET','DEADLINE_EXCEEDED')
          AND length(CAST(c.state_json AS BLOB))<=? AND length(CAST(j.scope_json AS BLOB))<=?
        """, (key, now, quality.VERDICT_LIMIT, quality.VERDICT_LIMIT)).fetchone()
    if not row:
        return
    started, raw, reason, original = row
    try:
        saved = health._decode(raw)
        pinned = health._decode(original)
    except (ValueError, RecursionError, OverflowError):
        return
    if (type(pinned) is not dict or type(pinned.get('profile_revision')) is not int
            or any(pinned.get(k) != scope[k] for k in ('profile_id', 'profile_revision', 'collection_id'))):
        return
    if (type(saved) is not dict or saved.get('state') != 'partial' or saved.get('stop_reason') != reason
            or saved.get('profile') != scope['profile_id']):
        return
    status, index, pending = (saved.get(k) for k in ('target_status', 'target_index', 'pending'))
    count, = conn.execute("""SELECT count(*) FROM job_item WHERE job_id=? AND state='pending'
                             AND observation_id IS NULL AND error_code IS NULL""", (key,)).fetchone()
    if (type(pending) is not int or pending < 1 or count != pending
            or type(saved.get('checked')) is not int or saved['checked'] < 0
            or type(saved.get('scope_candidates')) is not int or saved['scope_candidates'] != pending + saved['checked']
            or saved['scope_candidates'] != total):
        return
    if reason in ('E_LIMIT_BUDGET', 'DEADLINE_EXCEEDED'):
        return dict(stop_reason=reason)
    if 'next_attempt_at' not in saved:
        return
    expected = (429,) if reason == 'RATE_LIMITED' else http_outcomes.TRANSIENT_TARGET_STATUSES
    if (type(status) is not int or status not in expected
            or type(index) is not int or not 0 <= index < len(config['targets'])):
        return
    accepted = config['targets'][index].get('statuses')
    if (type(accepted) is not list or not accepted or status in accepted
            or any(type(s) is not int or not 100 <= s <= 599 for s in accepted)):
        return
    until = saved['next_attempt_at']
    result = dict(target=index, http_status=status, pending=pending, stop_reason=reason)
    if until is None:
        if status != 429 and pending < TARGET_OUTAGE_HOSTS:
            return
        delay = 'unspecified'
        timing = 'No wait time was recorded.'
    elif not health._timestamp(until) or not started < until <= 253402300799:
        return
    elif until > now:
        delay = 'active'
        result['remaining_s'] = math.ceil(until - now)
        timing = f"At review time, {result['remaining_s']} s remained in the requested wait."
    else:
        delay = 'expired'
        result['remaining_s'] = 0
        timing = 'The requested wait has ended. Recovery is unconfirmed.'
    cause = 'a rate limit' if status == 429 else 'repeated gateway errors' if until is None else 'a gateway error'
    return dict(result, delay=delay,
                summary=f'Service {index + 1} returned HTTP {status}. The check stopped after {cause}. {timing} '
                        f'Pending checks ({pending}) have no verdict. This stop provides no direct comparison.')


def review(conn, scope, config, now, *, keys=None, desktop=False, dns=None, period_service=None, digest=None,
           staged=None):
    """Keep the original queue report. Optionally compare earlier complete jobs."""
    follow_up = _FollowUp(config['targets'], now, digest)
    report, selected = _job(conn, scope, config, now, follow_up=follow_up, staged=staged)
    records = []
    stop = None
    if not selected:
        stop = _queue_stop(conn, scope, config, now, report['total'])
        if stop and 'http_status' in stop:
            report['service_pause'] = stop
        for service in report['https_comparisons']:
            service['review'] = target_health_https.inconclusive('incomplete_interval')
        report['service_review'] = dict(report['diagnosis'], windows=[])
    else:
        records = _compare_jobs(conn, scope, config, now, keys, desktop, report, selected)
    if period_service is not None:
        # Keep the first-service controls separate from the requested service's
        # own HTTPS comparisons. Both timelines use only anonymous job numbers.
        windows = target_health_https.service_windows(records, period_service - 1) if records else []
        return dict(service=period_service, service_review=report['service_review'], service_windows=windows,
                    service_pause=report.get('service_pause'))
    report['follow_up'] = follow_up.result(report)
    report['recheck_plan'] = follow_up.plan.result(report, records, stop and stop['stop_reason'])
    if dns is not None:
        dns.attach(report, records, scope, config)
    return report


def _compare_jobs(conn, scope, config, now, keys, desktop, report, selected):
    # A family split needs only this queue. Recovery needs the preceding one.
    records = [selected]
    cutoff = selected['direct'] or selected['end']
    stopped = None
    earlier = keys[keys.index(scope['job_id']) + 1:] if keys else ()
    for key in earlier:
        if not conn.execute('SELECT 1 FROM job WHERE id=? AND profile_id=? AND profile_revision=?',
                            (key, scope['profile_id'], scope['profile_revision'])).fetchone():
            continue
        _, evidence = _job(conn, dict(scope, job_id=key), config, now)
        # With no reliable order we cannot decide which observations a gap
        # separated. Never use a later verdict to explain an earlier job.
        if not evidence or (evidence['direct'] or evidence['end']) > cutoff:
            stopped = 'untimed_items' if not evidence else 'later_observation'
            break
        evidence['recent'] = keys.index(key) + 1
        records.append(evidence)
    families = _family_report(records)
    if families:
        report['endpoint_families'] = families
    records.reverse()
    for service in report['https_comparisons']:
        service['review'] = target_health_https.review(records, service['target'])
        if desktop and keys:
            _offer_recovery(conn, scope, keys, records, service, now)
    report['service_review'] = target_health_diagnosis.service_review(records, TARGET_OUTAGE_WINDOW_S, stopped)
    if len(records) > 1 or stopped:
        result = connectivity.from_jobs(records, TARGET_OUTAGE_WINDOW_S)
        if stopped:
            result['stopped_at'] = stopped
        report['connectivity'] = result
        report['diagnosis'] = target_health_diagnosis.with_connectivity(report['diagnosis'], result)
        if any('observed' in record for record in records):
            # A job gets exactly one vote. Never feed an interval result back
            # into the queue-wide diagnosis or claim later recovery for it.
            samples = [record.get('observed', record) for record in records]
            cutoff = samples[-1]['direct'] or samples[-1]['end']
            for i in range(len(samples) - 2, -1, -1):
                if (samples[i]['direct'] or samples[i]['end']) > cutoff:
                    samples = samples[i + 1:]
                    stopped = 'later_observation'
                    break
            scoped = connectivity.from_jobs(samples, TARGET_OUTAGE_WINDOW_S)
            scoped['partial_jobs'] = [i for i, sample in enumerate(samples, 1) if sample.get('gaps')]
            if stopped:
                scoped['stopped_at'] = stopped
            scoped['diagnosis'] = target_health_diagnosis.with_connectivity(samples[-1]['diagnosis'], scoped)
            report['control_history'] = scoped
    return records


def _peers(conn, scope, config, now, row, at, direct):
    """Use exactly the batch window containing the anchor, even outside the last 20."""
    window = selected = None
    untimed = 0
    for position, seq, measured, start, *_ in _ordered(conn, scope['job_id'], now):
        if measured is None:
            untimed += 1
        elif start > at:
            break
        elif at - start <= TARGET_OUTAGE_WINDOW_S:
            if window is None:
                window = _Window(start, config['targets'], peers=True)
            endpoint = window.measure(conn, position, seq, measured, scope, config, now)
            if endpoint == row['endpoint_id']:
                selected = position
    if selected is None:
        raise ValueError
    hosts = {health._comparison_host(t['url']) for t in config['targets']}
    summary = window.result(window.start, hosts, config['attempts'], untimed)
    finding, cause = summary['finding'], summary['cause']
    detail = dict(finding=finding, endpoint_hosts=len(window.hosts), hosts_capped=window.capped,
                  rows=window.rows, untimed=untimed, first_target_pairs=window.pairs,
                  reasons=summary['reasons'])
    if 'failed_targets' in summary:
        detail['failed_targets'] = summary['failed_targets']
    # Under the stricter recovery rule, a gap cannot attest to a clean window.
    if untimed:
        signal = 'untimed_items'
    elif finding == 'single_address' and summary['failed_item'] != selected:
        signal = 'other_address'
    elif cause == 'path':
        signal = 'connection'
    elif cause == 'device_network':
        signal = cause
    elif cause == 'target':
        signal = next(iter(window.pairs))
    elif finding == 'passed' and window.pairs == {'passed': window.rows}:
        signal = 'passed'
    elif finding == 'unstable':
        signal = 'unstable'
    elif finding == 'unknown':
        signal = 'insufficient_evidence'
    else:
        signal = 'unconfirmed'
    return dict(detail, signal=signal), window.start, max(window.end, direct or at), window.blocker


def recovery(conn, scope, config, now, records, origin):
    """Count corroborated episodes separately. Only unanimous passes close them."""
    comparisons, intervals, times, blockers = [], [], [], []
    for index, (key, row, at, direct) in enumerate(records):
        if row is None:
            detail, start, end, blocker = dict(signal='unavailable', finding='unknown'), at, at, None
        else:
            detail, start, end, blocker = _peers(conn, dict(scope, job_id=key), config, now, row, at, direct)
        blockers.append(blocker)
        comparisons.append(detail)
        intervals.append((start, end, index))
        times.append(at - origin)
    groups = health._history_windows(intervals, TARGET_OUTAGE_WINDOW_S)
    signals = [item['signal'] for item in comparisons]
    for group in groups:
        # Overlapping measurements cannot provide independent events. A chain
        # of overlapping pairs must not extend the corroboration interval.
        if max(intervals[i][1] for i in group) - min(intervals[i][0] for i in group) > TARGET_OUTAGE_WINDOW_S:
            for i in group:
                signals[i] = 'extended_window'
    windows = health._window_findings(groups, signals, times=times)
    for window in windows:
        window['events'] = {}
    failures = dict(target=_GATEWAYS, path={'connection'}, device_network={'device_network'})
    causes = {cause: health._events(windows, values, timed=True, cause=cause)
              for cause, values in failures.items()}
    direct_times = [direct for _, _, _, direct in records]
    return dict(comparisons=comparisons, windows=windows, causes=causes,
                connectivity=connectivity.timeline(windows, blockers, direct_times, TARGET_OUTAGE_WINDOW_S))
