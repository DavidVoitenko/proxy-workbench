"""Opt-in interruption handling for the durable private HTTPS check queue."""
from __future__ import annotations

import time
from types import SimpleNamespace

from . import db, http_outcomes, jobs, proxytool, quality, target_health
from .personal_recovery import NetworkWindow
from .route_policy import unique_fields


SETTING = 'outage-pause.json'
STOPS = ('NETWORK_UNCERTAIN', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE', 'INCONCLUSIVE')
_MAX_WINDOWS = 20
_REFUSALS = {'429', '502', '503', '504'}


def enabled(data):
    try:
        with (data / SETTING).open('rb') as stream:
            return stream.read(5) == b'true'
    except FileNotFoundError:
        return False


def _recent_pass(conn, job, config):
    """One recent success on this queue, network, private list and profile revision."""
    now = time.time()
    scope = dict(collection_id=job.collection_id, profile_id=job.profile_id, profile_revision=job.profile_revision,
                 access_id=db.PUBLIC_ACCESS_ID, access_revision=1, network_id=proxytool.snapshot_network(config))
    sql = """SELECT r.job_id, r.endpoint_id, r.checked_at, CAST(r.payload AS BLOB)
             FROM job_item i JOIN results r ON r.endpoint_id=i.endpoint_id
                 AND r.profile_id=? AND r.profile_revision=? AND r.access_id=i.access_id
                 AND r.access_revision=i.access_revision
             WHERE i.job_id=? AND r.checked_at BETWEEN ? AND ? AND length(CAST(r.payload AS BLOB))<=?"""
    remaining = 8 * 1024 * 1024
    for key, endpoint, at, raw in conn.execute(sql, (job.profile_id, job.profile_revision, job.id,
                                                   now - 86400, now, quality.VERDICT_LIMIT)):
        remaining -= len(raw)
        if remaining < 0:
            break
        observed = quality._observation(raw, dict(scope, job_id=key), endpoint, at, object_pairs_hook=unique_fields)
        if (observed and observed[1] and observed[0].get('check_passed') is True
                and observed[0].get('last_observation_state') == 'measured'):
            return True
    return False


def _silence(sample):
    """No HTTP or tunnel answer. Refusals, TLS and post-header timeouts are evidence of a responder."""
    return (sample.get('ok') is False and sample.get('status') is None
            and sample.get('proxy_status') is None and sample.get('socks5_rep') is None
            and not sample.get('bytes') and not sample.get('budget_limited')
            and sample.get('outcome') == 'transport_error'
            and sample.get('error_stage') in ('tcp', 'target', 'dns')
            and (sample.get('error') in ('ConnectTimeout', 'ReadTimeout', 'TimeoutError')
                 or sample.get('error_code') == 'DNS_TIMEOUT'))


def _multiple_refusals(samples):
    """The normal one-target guard treats simultaneous refusals as mixed."""
    failures = {}
    answered = set()
    for sample in samples or ():
        index = sample['target']
        if sample['ok']:
            answered.add(index)
            continue
        code = http_outcomes.temporary_refusal(sample)
        if not code or failures.setdefault(index, code) != code:
            return None
    if len(failures) > 1 and answered.isdisjoint(failures):
        return tuple(sorted(failures.items()))
    return None


class RecoveryRun(proxytool._CheckRun):
    """Use the ordinary request limiter, service guard and manual-check silence window."""

    def __init__(self, config, options, *, armed, digest, previous, created, queue):
        super().__init__(options.get('rate', 100), config, min_success=options['min_success'])
        self.network = NetworkWindow((), None, resuming=armed)
        self.protect_tail = armed
        self.digest = digest
        self.previous = previous
        self.goal = options.get('want', 0)
        self.created = created
        self.spacing = max(self.interval, options.get('min_host_interval_s', 0))
        self.earliest = 0
        self.limited = False
        self.positions = {item[1]: i for i, item in enumerate(queue, 1)}
        self.planned = len(config['targets']) * config['attempts']
        self.first = None
        self.peers = set()
        self.suspect = None
        self.comparable = len({proxytool.urlsplit(t['url']).hostname.rstrip('.').lower()
                               for t in config['targets']}) >= 2
        # Per service, count only the attempts we saw. An unanswered position
        # cannot borrow the batch's HTTP status. No request or response data.
        self.counts = [dict(passed=0, silence=0, service=0, transport=0, other=0) for _ in config['targets']]
        # The primary pause can name only one of several concurrent refusals.
        self.refusals = [{} for _ in config['targets']]

    def dispatched(self):
        super().dispatched()
        self.earliest = time.time() + self.spacing

    def _pause_target(self, index, status, until):
        # A concurrent longer Retry-After can replace the displayed status.
        # An observed rate limit must still disable continuation here.
        self.limited |= status == 429
        super()._pause_target(index, status, until)

    def observe_interruption(self, target, sample, deferred):
        # Called at the end of one dispatched request, including an explicit
        # service delay that prevents the endpoint from returning a verdict.
        index = self._targets[id(target)]
        if sample['ok']:
            outcome = 'passed'
        elif _silence(sample):
            outcome = 'silence'
        elif deferred is not None or http_outcomes.temporary_refusal(sample):
            outcome = 'service'
            status = str(sample['status'])
            codes = self.refusals[index]
            codes[status] = codes.get(status, 0) + 1
        elif target_health._reason(sample) in ('connect', 'proxy_auth', 'dns', 'tls', 'timeout'):
            outcome = 'transport'
        else:
            outcome = 'other'
        self.counts[index][outcome] += 1

    def record(self, proxy, samples, passed, verdict, save):
        host = proxytool._candidate_host(proxy)
        if passed:
            self.protect_tail = False
        now = time.monotonic()
        if self.first is None:
            self.first = now
        if self.comparable:
            if not samples or len(samples) != self.planned or now - self.first > proxytool.TARGET_OUTAGE_WINDOW_S:
                self.comparable = False
            elif passed and all(s['ok'] for s in samples):
                self.peers.add(host)
            elif (not passed and self.suspect is None and all(
                    not s['ok'] and s.get('status') is None and
                    (_silence(s) or target_health._reason(s) in ('connect', 'proxy_auth', 'dns', 'tls'))
                    for s in samples)):
                self.suspect = host, self.positions[db.endpoint_id(proxy)]
            else:
                self.comparable = False
        if self.backoff:
            self.network.pause()
            # Retain late successes and unambiguous failures only.
            if not passed and any(_silence(s) or http_outcomes.temporary_refusal(s) for s in samples or ()):
                return
        no_reply = not passed and bool(samples) and all(_silence(s) for s in samples)
        refusals = _multiple_refusals(samples) if not passed and not no_reply else None
        receipt = SimpleNamespace(status='passed' if passed else 'failed', args=(proxy, samples, passed, verdict))
        for ready in self.network.observe(host, receipt, no_reply, refusals):
            super().record(*ready.args, save)
        if self.network.paused and not self.backoff:
            if refusals:
                # The leading service is the stop marker. Each service
                # retains its own counts in the interval.
                self._pause_target(*refusals[0], None)
            self.backoff = dict(stop_reason='NETWORK_UNCERTAIN')
            self.control.pause()
            self.want_reached()
            self.check()

    def settle_failures(self, save):
        if (self.protect_tail and not self.backoff and (self.network.held or self._possible_outages)):
            # A resumed queue can contain fewer than three hosts. Without
            # any successful peer this segment cannot settle the final
            # suspects. Do not claim a three-host incident.
            self.backoff = dict(stop_reason='INCONCLUSIVE')
        if self.backoff:
            # Even the first two suspects and other services' provisional
            # responses stay pending if the machine goes offline mid-window.
            self.network.pause()
            self._possible_outages.clear()
            return
        for ready in self.network.release():
            super().record(*ready.args, save)
        super().settle_failures(save)

    def capture(self, counters):
        """Carry the stop through the final batch commit, even if a manual pause wins."""
        isolated = (not self.previous and self.comparable and self.suspect
                    and not self.backoff and not counters.get('pending')
                    and len(self.peers) >= 2 and self.suspect[0] not in self.peers)
        if not (self.backoff or self.previous or isolated):
            return
        if not counters.get('stop_reason'):
            counters.update(self.backoff)
        complete = not counters.get('pending') or self.goal and counters['found'] >= self.goal
        reason = self.backoff.get('stop_reason', 'complete' if complete else 'partial')
        item = dict(offset=max(0, int(time.time() - self.created)), reason=reason,
                    checked=counters['checked'], pending=counters['pending'], services=self.counts,
                    refusals=self.refusals)
        if 'target_status' in self.backoff:
            item.update(status=self.backoff['target_status'], target=self.backoff['target_index'])
        if isolated:
            item['failed_item'] = self.suspect[1]
        counters['interruption'] = dict(digest=self.digest, earliest=self.earliest, limited=self.limited,
                                        windows=[*self.previous, item][-_MAX_WINDOWS:])
        if self.goal:
            counters['interruption']['goal'] = self.goal


def history(saved, digest, targets):
    """Only bounded numeric fields and fixed codes can leave this checkpoint."""
    event = saved['interruption']
    windows = event['windows']
    if (event['digest'] != digest or type(event['limited']) is not bool
            or type(event['earliest']) not in (int, float) or not 0 <= event['earliest'] <= 253402300799
            or type(windows) is not list or not 1 <= len(windows) <= _MAX_WINDOWS):
        raise jobs.Validation('invalid interruption')
    for item in windows:
        if (type(item) is not dict or item.get('reason') not in (*STOPS, 'RATE_LIMITED', 'complete', 'partial')
                or any(type(item.get(k)) is not int or not 0 <= item[k] < 2**53
                       for k in ('offset', 'checked', 'pending'))
                or type(item.get('services')) is not list or len(item['services']) != targets):
            raise jobs.Validation('invalid interruption')
        fields = {'offset', 'checked', 'pending', 'reason', 'services'}
        if ('failed_item' in item and item['reason'] == 'complete' and type(item['failed_item']) is int
                and 1 <= item['failed_item'] <= item['checked']):
            fields.add('failed_item')
        if item['reason'] in ('RATE_LIMITED', 'TARGET_UNAVAILABLE'):
            fields.update(('target', 'status'))
            if (type(item.get('target')) is not int or not 0 <= item['target'] < targets
                    or type(item.get('status')) is not int or item['status'] not in (429, 502, 503, 504)):
                raise jobs.Validation('invalid interruption')
        if 'refusals' in item:
            fields.add('refusals')
        if set(item) != fields or any(
                type(counts) is not dict or set(counts) != {'passed', 'silence', 'service', 'transport', 'other'}
                or any(type(n) is not int or not 0 <= n < 2**53 for n in counts.values())
                for counts in item['services']):
            raise jobs.Validation('invalid interruption')
        if 'refusals' in item:
            codes = item['refusals']
            if (type(codes) is not list or len(codes) != targets
                    or any(type(row) is not dict or not row.keys() <= _REFUSALS
                           or any(type(n) is not int or not 1 <= n <= 50000 for n in row.values())
                           or sum(row.values()) != counts['service']
                           for row, counts in zip(codes, item['services']))
                    or 'status' in item and str(item['status']) not in codes[item['target']]
                    or any('429' in row for row in codes) and (not event['limited'] or item is not windows[-1])):
                raise jobs.Validation('invalid interruption')
    return windows


def _finding(window, index):
    # Older checkpoints combine different gateway replies and rate limits.
    # Their primary stop cannot be assigned to any individual attempt.
    if 'refusals' not in window:
        return 'unknown'
    counts = window['services'][index]
    codes = window['refusals'][index]
    if len(codes) > 1 or sum(bool(n) for n in counts.values()) > 1:
        return 'unstable'
    if codes:
        return 'rate_limit' if '429' in codes else 'http_' + next(iter(codes))
    if counts['passed']:
        return 'passed'
    if counts['silence']:
        return 'connection'
    if counts['transport']:
        return 'transport'
    if not counts['other'] and window['pending']:
        return 'pending'
    return 'unknown'


def review_history(windows, progress, execution, attempts):
    """Compare observed attempts in dispatch order, separately for each service."""
    latest = windows[-1]
    consistent = (latest['checked'] == progress['finished'] == execution.get('checked')
                  and latest['pending'] == progress['unfinished'] == execution.get('pending'))
    offset = checked = requests = 0
    for run in windows:
        available = progress['total'] - checked
        if (run['offset'] < offset or run['checked'] < checked
                or run['checked'] + run['pending'] != progress['total']
                or any(sum(row.values()) > available * attempts for row in run['services'])):
            consistent = False
        requests += sum(sum(row.values()) for row in run['services'])
        offset, checked = run['offset'], run['checked']
    # The retained suffix can cover fewer requests than the entire job.
    if requests > execution['requests']:
        consistent = False

    series = []
    for index in range(len(latest['services'])):
        timeline = [dict(finding=_finding(run, index) if consistent else 'unknown') for run in windows]
        events = target_health._events(timeline, target_health._GATEWAYS | {'connection'}, timed=False)
        series.append(dict(windows=timeline, **events))

    # A resumed subset cannot single out an entry in the original queue.
    # Require the saved one-host comparison and consistent full coverage.
    if any('failed_item' in run for run in windows):
        isolated = (consistent and len(windows) == 1 and 'refusals' in latest
                    and not latest['pending'] and progress['total'] >= 3 and len(series) >= 2
                    and all(row['passed'] == (progress['total'] - 1) * attempts
                            and row['silence'] + row['transport'] == attempts for row in latest['services']))
        if not isolated:
            windows = [{k: v for k, v in run.items() if k != 'failed_item'} for run in windows]
    return windows, series
