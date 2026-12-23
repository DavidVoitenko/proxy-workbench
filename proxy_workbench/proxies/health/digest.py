"""One offline reading of a saved HTTPS queue. Keep controls and attempts separate."""
import math
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from proxy_workbench.base import branding
from proxy_workbench.base.storage import db
from ..jobs import store as jobs
from . import local_failures, outage_retry
from ..checks import engine as proxytool
from ..results import quality
from . import summary as health
from . import batch
from . import history
from . import plan
from . import private


def _search_goal(conn, job, execution, directory, store):
    """Only the selected queue's goal. Never recompute a handoff from today's matches."""
    from proxy_workbench.web.api import v1 as apiv1
    from ..sources import collection_find
    from ..own.search import advance as private_find_advance
    from ..results import quick_find_plan

    flags = job.scope.filters
    want = flags['want']
    saved = execution.get('interruption', {}).get('goal')
    try:
        if flags.get('desktop_find'):
            chain = collection_find._chain(store, job)
            wb = proxytool.Workbench(directory, conn=conn)
            pointer = quick_find_plan._policy(wb, job, desktop=True)[0]
            if collection_find._marker(store, job).get('digest') != quick_find_plan._digest(pointer):
                raise ValueError
            if len(chain) > 1:
                # Desktop keeps the original want in each scope. Only a
                # protected interruption records the actual reduced goal.
                return saved, True
        else:
            marker = private_find_advance._marker(store, job.id)
            if marker or 'find_parent' in flags:
                for queue in private_find_advance._chain(store, job, marker):
                    if queue.id != job.id and queue.state != 'succeeded':
                        raise ValueError
                private_find_advance.require_handoff(store, job, execution)
    except (collection_find.Refusal, apiv1.ApiError, proxytool.WorkbenchError):
        raise ValueError from None
    if saved is not None and saved != want:
        raise ValueError
    return want, 'find_parent' in flags


def _current_members(conn, job, rules):
    """Check settled and pending positions alike before exposing the original queue."""
    from ..results import quick_find

    addresses = conn.execute(f"""
        SELECT e.canonical, m.added_at, {quick_find._restricted_member_sql(conn)}
        FROM job_item i JOIN endpoints e ON e.id=i.endpoint_id
        LEFT JOIN membership m ON m.endpoint_id=i.endpoint_id AND m.collection_id=?
        WHERE i.job_id=?""", (job.collection_id, job.id))
    if any(restricted or not health._timestamp(added) or added > job.created_at or rules.match(address)
           for address, added, restricted in addresses):
        raise ValueError


def _run(conn, job, config, execution, directory, total, rules, store):
    """Accept only a frozen search or stored sweep with a zero-source handoff."""
    frozen = outage_retry._stored_run(conn, job)
    if (any(type(frozen[k]) is not int or frozen[k] != 0 for k in
            ('requests', 'bytes', 'added', 'blocked', 'raw_rows', 'sources_total', 'sources_done'))
            or type(frozen['collection_size']) is not int or frozen['collection_size'] < total
            or type(frozen['collection_before']) is not int
            or frozen['collection_before'] != frozen['collection_size']
            or config['request_profile_digest'] != branding.profile_digest(config['request_profile'])
            or execution.get('profile') != job.profile_id
            or type(execution.get('scope_candidates')) is not int or execution['scope_candidates'] != total
            or 'interruption' not in execution and store.has_search_pause(job.id)):
        raise ValueError
    _current_members(conn, job, rules)
    if not job.private_search:
        return None
    goal, successor = _search_goal(conn, job, execution, directory, store)
    finished = store.queue_progress(job)['finished']
    found = execution['found']
    reached = execution.get('stop_reason') == 'want_reached'
    if (execution.get('count_what') != 'endpoint'
            or any(type(execution[k]) is not int or execution[k] != value for k, value in
                   (('checked', finished), ('pending', total - finished)))
            or type(found) is not int or not 0 <= found <= finished
            or reached and (not job.terminal or not found or goal is not None and found < goal)):
        raise ValueError
    return dict(goal=goal, successor=successor, found=found, stopped_at_goal=reached, reused=0, reused_confirmed=0)


def _private(conn, key, directory, now, rules, *, store=None, compare_paths=False):
    """Require the same recent private, credential-free queue accepted by interruption review."""
    store = store or jobs.JobStore(conn)
    job = store.job(key)
    if (not health._timestamp(job.created_at) or job.created_at > now
            or job.terminal and (not health._timestamp(job.finished_at) or not job.created_at <= job.finished_at <= now)):
        raise ValueError
    if job.kind not in ('check', 'recheck', 'run') or job.cli_owned or conn.execute(
            "SELECT 1 FROM checkpoint WHERE job_id=? AND name=?", (key, history._CONTROL)).fetchone():
        raise ValueError
    config, _ = outage_retry._profile(conn, job)
    queue = outage_retry._protected_queue(conn, job, config, rules, directory)
    scope, raw = history._profile(conn, key)
    if health._decode(raw) != config:
        raise ValueError
    scope['collection_id'] = job.collection_id
    execution = outage_retry._execution(conn, key)
    interruption = None
    if 'interruption' in execution:
        interruption = outage_retry._continuation(conn, job, execution, rules, directory, observation_only=True,
                                                  at=now, compare_paths=compare_paths)
        latest = interruption['windows'][-1]
        if (interruption.get('reason') == 'changed' or latest['offset'] > now - job.created_at
                or latest['checked'] != interruption['finished']
                or latest['pending'] != interruption['total'] - interruption['finished']):
            raise ValueError
    elif job.state == 'paused':
        raise ValueError
    search = _run(conn, job, config, execution, directory, len(queue), rules, store) if job.kind == 'run' else None
    return scope, config, interruption, search, job


def _private_history(conn, directory, now, keys, rules, selected, period, report, comparisons=None):
    """Stop at a gap in the same collection and revision. Never skip forward in time."""
    if not period.complete(report):
        return []
    periods = [period]
    for key in keys[keys.index(selected.id) + 1:]:
        if not conn.execute("""SELECT 1 FROM job WHERE id=? AND collection_id=?
                               AND profile_id=? AND profile_revision=?""",
                            (key, selected.collection_id, selected.profile_id, selected.profile_revision)).fetchone():
            continue
        try:
            scope, config, interruption, search, job = _private(conn, key, directory, now, rules)
            earlier = private.Period(conn, job, config, rules)
            if not earlier.valid or earlier.access != period.access:
                break
            follow_up = batch._FollowUp(config['targets'], now, earlier)
            previous, _ = batch._job(conn, scope, config, now, follow_up=follow_up)
            if not earlier.complete(previous) or earlier.end >= periods[-1].first:
                break
        except (jobs.JobError, ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError, IndexError):
            break
        if comparisons is not None and not interruption and search is None:
            from ..own.search import service_control as private_service_control
            comparisons[earlier] = private_service_control.comparison(
                conn, directory, scope, job, config, earlier, previous, rules, now)
        periods.append(earlier)
    return periods


def desktop(directory, body, *, owner=True):
    """The owner must explicitly select one Jobs row. No latest-job fallback."""
    if (type(body) is not dict or set(body) - {'recurrence'} != {'digest', 'job_id', 'collection_id'}
            or body.get('recurrence', True) is not True
            or body['digest'] is not True or type(body['job_id']) is not str
            or not outage_retry._JOB.fullmatch(body['job_id'])
            or type(body['collection_id']) is not str or not 1 <= len(body['collection_id']) <= 128):
        raise local_failures.LocalFailureError('invalid_request')
    try:
        result = read(directory, body['job_id'], time.time(), collection_id=body['collection_id'],
                      recurrence='recurrence' in body, desktop_control=owner)
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError, IndexError):
        raise local_failures.LocalFailureError('job_unavailable') from None
    return codes(result)


def codes(result):
    """Fixed codes and counts for Desktop and local clients. No journal text or CLI prose."""
    if 'path_recovery' in result:
        result['path_recovery'].pop('summary', None)
    for entry in [result, *result['services']]:
        entry.pop('summary', None)
        entry.pop('recommendation', None)
        if 'history' in entry:
            entry['history'].pop('summary', None)
            if 'recurrence' in entry['history']:
                entry['history']['recurrence'].pop('summary', None)
        if 'comparison' in entry:
            entry['comparison'].pop('recommendation', None)
    return result


def read(directory, key, now, *, collection_id=None, recurrence=False, desktop_control=False):
    if recurrence and collection_id in (None, db.PUBLIC_COLLECTION_ID):
        raise ValueError
    with history.journal(directory) as conn:
        if collection_id is not None and not conn.execute(
                "SELECT 1 FROM job WHERE id=? AND collection_id=?", (key, collection_id)).fetchone():
            raise ValueError
        keys = ([job['job_id'] for job in local_failures.recent(conn)['jobs']]
                if collection_id in (None, db.PUBLIC_COLLECTION_ID) else [])
        interruption = search = period = None
        try:
            if key is None or key in keys:
                if not keys:
                    raise ValueError
                scope, raw = history._profile(conn, key or keys[0])
                config = health._decode(raw)
            else:
                private_keys = outage_retry._recent(conn)
                if key not in private_keys:
                    raise ValueError
                directory = Path(directory)
                path = directory / 'denylist.txt'
                if path.is_symlink() or path.exists() and not path.is_file():
                    raise ValueError
                rules = proxytool.load_local_denylist(directory)
                scope, config, interruption, search, job = _private(
                    conn, key, directory, now, rules, compare_paths=True)
                period = private.Period(conn, job, config, rules)
                keys = None  # Public controls never supplement private observations.
                if collection_id is not None and job.kind != 'run':
                    _current_members(conn, job, rules)
            result, report, observations = measure(conn, scope, config, now, keys, search, period, interruption)
            if period:
                # Only the local CLI or the primary Desktop session can read
                # private receipts. Keep them out of the shared Period object.
                comparisons = {} if collection_id is None or desktop_control else None
                periods = _private_history(conn, directory, now, private_keys, rules, job, period, report, comparisons)
                private.attach(result, periods, now, include_recurrence=collection_id is None,
                               desktop_recurrence=recurrence)
                if comparisons is not None:
                    from ..own.search import service_control as private_service_control
                    if not interruption and search is None:
                        view = private_service_control.comparison(
                            conn, directory, scope, job, config, period, report, rules, now, desktop=desktop_control)
                        if view:
                            result['private_comparison'] = comparisons[period] = view
                    private_service_control.attach_history(result, periods, comparisons, now, desktop=desktop_control)
            if collection_id is not None and interruption:
                latest = interruption['windows'][-1]
                result['last_run_offset_s'] = latest['offset']
                if 'status' in latest and 'pause' not in result:
                    result.update(service=latest['target'] + 1, http_status=latest['status'])
            if collection_id is not None and result['fresh']:
                result['fresh_ms'] = max(0, math.floor(1000 * (observations.fresh_until - now)))
            return result
        except (jobs.JobError, AttributeError, KeyError, IndexError):
            raise ValueError from None


def measure(conn, scope, config, now, keys, search, period, interruption, staged=None):
    """Read the selected queue once within the caller's existing snapshot."""
    health._check_profile(config)
    if (config.get('tls_verified', True) is not True or any(
            urlsplit(t['url']).scheme != 'https' or t.get('tls_verified', True) is not True
            for t in config['targets'])):
        raise ValueError
    observations = _Observations(config, now, search, period)
    report = batch.review(conn, scope, config, now, keys=keys, digest=observations, staged=staged)
    if search:
        observations.reused(conn, scope)
    pending, = conn.execute("""SELECT count(*) FROM job_item WHERE job_id=? AND state='pending'
                               AND observation_id IS NULL AND error_code IS NULL""",
                            (scope['job_id'],)).fetchone()
    result = observations.result(report, pending, interruption, keys is None)
    return result, report, observations


class _Observations:
    """Collect counts in the original job pass, before old window details roll off."""

    def __init__(self, config, now, search, period):
        self.period = period
        self.now = now
        self.config = config
        self.search = search
        self.first = self.latest = None
        self.fresh_until = now + proxytool.TARGET_OUTAGE_WINDOW_S
        self.next_change = math.inf
        self.measured = self.complete = self.confirmed = self.fresh = 0
        self.failed_item = None
        self.services = [{'service': i, 'confirmed': 0, 'complete': 0, 'attempts': Counter(), 'repeats': 0,
                          'observations': Counter()} for i in range(1, len(config['targets']) + 1)]

    def reused(self, conn, scope):
        """Credit only the exact prior verdict pinned by this queue. Never import its requests or control."""
        queue = plan.Queue(self.config['targets'], self.now)
        rows = conn.execute("""
            SELECT o.job_id, r.valid_until, i.endpoint_id, o.started_at, e.canonical, o.access_id, o.access_revision,
                   CAST(o.verdict AS BLOB), NULL, NULL, o.finished_at
            FROM job_item i JOIN job j ON j.id=i.job_id JOIN endpoints e ON e.id=i.endpoint_id
            JOIN observations o ON o.id=i.observation_id AND o.endpoint_id=i.endpoint_id AND o.job_id<>j.id
                AND o.profile_id=j.profile_id AND o.profile_revision=j.profile_revision
                AND o.access_revision=i.access_revision AND o.finished_at<=j.created_at
            JOIN job prior ON prior.id=o.job_id AND prior.collection_id=j.collection_id
                AND prior.profile_id=j.profile_id AND prior.profile_revision=j.profile_revision
                AND prior.created_at<=o.started_at
            JOIN job_item original ON original.job_id=prior.id AND original.item_id=i.item_id
                AND original.endpoint_id=i.endpoint_id AND original.observation_id=o.id AND original.state='done'
                AND original.access_id=i.access_id AND original.access_revision=i.access_revision
            JOIN accesses a ON a.id=o.access_id AND a.endpoint_id=o.endpoint_id
                AND a.access_revision=o.access_revision AND a.mode='none' AND a.secret_ref IS NULL
            JOIN results r ON r.observation_id=o.id AND r.endpoint_id=i.endpoint_id AND r.job_id=o.job_id
                AND r.profile_id=j.profile_id AND r.profile_revision=j.profile_revision
                AND r.access_id=i.access_id AND r.access_revision=i.access_revision AND r.proxy=e.canonical
                AND r.checked_at=o.started_at AND r.valid_until>j.created_at AND r.payload=o.verdict
            WHERE i.job_id=? AND i.state='done' AND length(CAST(o.verdict AS BLOB))<=?
            """, (scope['job_id'], quality.VERDICT_LIMIT))
        for source, until, *record in rows:
            row, reports, _ = health._saved_observation(record, dict(scope, job_id=source), self.config, {}, self.now)
            if (not row or row.get('valid_until') != until or row.get('network_id') != proxytool.snapshot_network(self.config)
                    or row.get('mode') != self.config.get('mode', 'services')):
                raise ValueError
            signals, _ = batch._signals(row, reports, {}, self.config['targets'])
            self.add(None, row, queue.reasons(row, signals, reports), reports, record[8])
        # A foreign observation ID cannot silently become an unmeasured
        # slot while the search still advertises its saved match count.
        expected, = conn.execute("""
            SELECT count(*) FROM job_item i LEFT JOIN observations o ON o.id=i.observation_id
            WHERE i.job_id=? AND i.state='done' AND o.job_id IS NOT i.job_id""", (scope['job_id'],)).fetchone()
        if self.search['reused'] != expected:
            raise ValueError

    def add(self, position, row, reasons, reports, finished):
        at = row['checked_at']
        if not health._timestamp(finished) or not at <= finished <= self.now or finished >= row['valid_until']:
            return
        if self.period:
            self.period.add(position, row, reasons, reports, finished)
        self.first = min(self.first or at, at)
        self.latest = max(self.latest or at, at)
        self.fresh_until = min(self.fresh_until, row['valid_until'], at + proxytool.TARGET_OUTAGE_WINDOW_S)
        # A partial queue can contain both expired and still valid observations.
        # The next change may differ from the oldest freshness deadline.
        for boundary in (row['valid_until'], math.nextafter(at + proxytool.TARGET_OUTAGE_WINDOW_S, math.inf)):
            if boundary > self.now:
                self.next_change = min(self.next_change, boundary)
        self.measured += 1
        self.fresh += self.now - at <= proxytool.TARGET_OUTAGE_WINDOW_S and proxytool.row_fresh(row, self.now)
        confirmed = len(reasons.get('valid', ())) == len(reports)
        self.confirmed += confirmed
        settled = (row.get('aborted', False) is False and type(row.get('requests')) is int
                   and row['requests'] == len(row['samples']))
        self.complete += settled and all(r['complete'] for r in reports)
        # Reused rows have no attempt position in this job.
        if position is None:
            self.search['reused'] += 1
            self.search['reused_confirmed'] += confirmed
        else:
            if (all(r['finding'] == 'connection' for r in reports)
                    and all(s.get('status') is None and not s['ok'] for s in row['samples'])
                    and row.get('check_passed') is False and row.get('is_working') is False):
                self.failed_item = position
            for sample in health.valid_attempts(row, self.config):
                if sample and 1 < sample.get('attempt', 0) <= self.config['attempts']:
                    self.services[sample['target']]['repeats'] += 1
        for reason, indices in reasons.items():
            for i in indices:
                service = self.services[i]
                report = reports[i]
                service['complete'] += settled and report['complete']
                service['confirmed'] += reason == 'valid'
                service['observations'][reason] += 1
                if position is None:
                    continue
                service['attempts'].update(report['counts'])
                read = report['transfer']
                if reason in ('repeated_interruption', 'client_limit'):
                    examples = service.setdefault('read_examples', [])
                    if len(examples) < 3:
                        examples.append({'item': position, 'reason': reason, 'limit_bytes': read['limit_bytes']})
                if reason == 'repeated_interruption':
                    low = read.get('min_bytes', read.get('received_bytes'))
                    high = read.get('max_bytes', read.get('received_bytes'))
                    service['min_bytes'] = min(low, service.get('min_bytes', low))
                    service['max_bytes'] = max(high, service.get('max_bytes', high))
                    service['limit_bytes'] = read['limit_bytes']
                elif reason == 'client_limit':
                    service['limit_bytes'] = read['limit_bytes']

    def result(self, report, pending, interruption, private):
        total = report['total']
        coverage = {'total': total, 'pending': pending, 'unavailable': total - self.measured - pending,
                    'incomplete': self.measured - self.complete, 'complete': self.complete, 'confirmed': self.confirmed,
                    'confirmed_percent': round(100 * self.confirmed / total, 2), 'fresh': self.fresh}
        if self.measured:
            coverage.update(oldest_age_s=math.ceil(self.now - self.first), newest_age_s=math.floor(self.now - self.latest))
        for service, comparison in zip(self.services, report['https_comparisons']):
            _describe(service, comparison, total)
        isolated = (self.failed_item if all(s['observations']['valid'] + s['observations']['expired'] == total - 1
                                           for s in self.services) else None)
        result = _conclusion(report, coverage, self.services, interruption, isolated, self.search, self.period)
        if self.search:
            result['search'] = self.search
            found, goal, reused = self.search['found'], self.search['goal'], self.search['reused']
            result['summary'] += f" At its last stop this queue had {found} {'match' if found == 1 else 'matches'}."
            if goal is not None:
                result['summary'] += f" The queue goal was {goal}."
            if reused:
                noun = 'result' if reused == 1 else 'results'
                result['summary'] += f" The search reused {reused} earlier {noun} without new attempts."
        if interruption:
            _runs(result, interruption, self.services)
            result['last_run_age_s'] = math.ceil(self.now - interruption['created_at']
                                                 - interruption['windows'][-1]['offset'])
            if interruption.get('reason') == 'wait':
                result['wait_s'] = max(0, math.ceil(interruption['until'] - self.now))
        if report.get('service_pause'):
            pause = report['service_pause']
            result['pause'] = {'service': pause['target'] + 1, 'http_status': pause['http_status'], 'delay': pause['delay']}
            if 'remaining_s' in pause:
                result['pause']['remaining_s'] = pause['remaining_s']
        comparable = result.pop('latest_window_fresh', True)
        result['fresh'] = self.complete == total and self.fresh == total and comparable
        if (self.fresh < self.measured or (not comparable and result['finding'] != 'unknown')
                or result.get('last_run_age_s', 0) > proxytool.TARGET_OUTAGE_WINDOW_S):
            result['summary'] = 'Historical observations. ' + result['summary']
        result['summary'] += (f" {self.confirmed}/{total} entries have unexpired passes for every service."
                              f" {pending} pending.")
        return dict(result, queue=coverage, scope='private' if private else 'public',
                    attempts_per_service=self.config['attempts'], services=self.services, version=1)


def _details(review):
    return {k: review[k] for k in ('finding', 'summary', 'recommendation', 'reason', 'control_times',
                                  'latest_window_fresh', 'failed_item', 'event', 'elapsed_s', 'recovered_from',
                                  'stage', 'http_status', 'previous_status', 'sequence') if k in review}


def _runs(result, interruption, services):
    """Run counters include provisional requests. Never add them to settled attempts."""
    windows = interruption['windows']
    result['runs'] = len(windows)
    result['last_run'] = windows[-1]['reason']
    if 'path_recovery' in interruption:
        result['path_recovery'] = interruption['path_recovery']
        result['summary'] += ' ' + interruption['path_recovery']['summary']
    for i, series in enumerate(interruption['service_history']):
        latest = series['windows'][-1]
        service = services[i]
        service['runs'] = {'latest': latest['finding'], 'event': latest['event'], 'incidents': series['incidents'],
                           'recoveries': series['recoveries'], 'last_attempts': windows[-1]['services'][i]}
        if 'refusals' in windows[-1]:
            service['runs']['last_refusals'] = windows[-1]['refusals'][i]
        if latest['event'] == 'recovery':
            note = ('See path_recovery for the original entries.' if 'path_recovery' in interruption
                    else 'The set of paths may have changed.')
            service['summary'] = 'All observed attempts in the latest run passed after an earlier failure. ' + note
        elif latest['finding'].startswith('http_'):
            service['summary'] = f"Every observed attempt in the latest run returned HTTP {latest['finding'][5:]}."
        elif latest['finding'] == 'rate_limit':
            service['summary'] = 'The latest run recorded HTTP 429.'
        elif latest['finding'] == 'pending':
            service['summary'] = 'The latest run had no attempts for this service.'


def _describe(service, comparison, total):
    review = comparison['review']
    counts = service['observations']
    attempts = service['attempts']
    if review['finding'] != 'unknown':
        service['comparison'] = _details(review)
        service['summary'] = service['comparison'].pop('summary')
    elif comparison['finding'] != 'unknown':
        service['comparison'] = {k: comparison[k] for k in ('finding', 'stage', 'http_status',
                                                            'failed_paths', 'passed_paths', 'latest_window_fresh')}
        service['comparison']['reason'] = review['reason']
        if comparison['finding'] == 'passed':
            service['summary'] = 'Every saved path passed. Direct success is unconfirmed.'
        else:
            service['summary'] = 'The proxy paths show a failure. The direct comparison is inconclusive.'
    elif counts['rate_limit']:
        service['summary'] = 'HTTP 429 was recorded. Respect the service limit.'
    elif counts['client_limit'] and counts['repeated_interruption']:
        service['summary'] = 'Some reads reached the configured limit. Others stopped short of it.'
    elif counts['client_limit']:
        service['summary'] = 'A configured read limit stopped the response.'
    elif counts['repeated_interruption']:
        service['summary'] = 'Repeated HTTP 200 reads stopped below the configured limit.'
    elif counts['conflict'] or counts['summary_conflict'] or counts['unstable']:
        service['summary'] = 'The saved attempts or their summaries disagree.'
    elif counts['valid'] + counts['expired'] == total:
        service['summary'] = 'Every saved path passed. Direct success is unconfirmed.'
    elif attempts['timeout']:
        service['summary'] = 'Timeouts occurred. They cannot identify the failing component.'
    elif attempts['dns']:
        service['summary'] = 'Name resolution errors were recorded on proxy paths.'
    elif counts['http_403']:
        service['summary'] = 'HTTP 403 was recorded. Review the service access policy.'
    else:
        service['summary'] = 'The saved attempts cannot isolate a cause.'


def _decision(finding, summary, recommendation, **details):
    return dict(finding=finding, summary=summary, recommendation=recommendation, **details)


_REVIEW = 'Compare saved attempts and service logs before changing the collection.'


def _conclusion(report, coverage, services, interruption, isolated, search, period):
    pause = report.get('service_pause')
    if (interruption and interruption.get('reason') == 'rate'
            or pause and pause['http_status'] == 429 or any(s['observations']['rate_limit'] for s in services)):
        return _decision('rate_limit', 'A rate limit was recorded. Pending entries have no verdict.',
                         'Respect the service limit and any requested delay. Do not retry automatically.')
    if pause:
        return _decision('service_pause', pause['summary'], 'Respect the delay and check service and gateway logs.')
    if interruption and coverage['pending']:
        last = interruption['windows'][-1]
        stop = last['reason']
        if stop == 'LOCAL_NETWORK_UNAVAILABLE':
            return _decision('device_offline', 'The device reported a disconnected network.',
                             'Check the device connection before reviewing pending entries.')
        if stop == 'NETWORK_UNCERTAIN':
            return _decision('timeout', 'Several hosts stopped answering. A shared connection loss is possible.',
                             'Check the device connection and DNS. Keep pending entries unchanged.')
        if stop == 'TARGET_UNAVAILABLE':
            return _decision('service_pause',
                             f"Service {last['target'] + 1} returned HTTP {last['status']}. The queue stopped.",
                             'Respect the delay and review the service and gateway logs.')
    if search and search['stopped_at_goal'] and coverage['pending']:
        return _decision('goal_reached', 'The search met its goal before checking the entire queue.',
                         'Review the unexpired passes. The unchecked entries have no verdict from this search.')
    if coverage['pending'] or coverage['unavailable'] or coverage['incomplete']:
        return _decision('incomplete', 'Some entries lack a complete, usable measurement.',
                         'Review queue progress and gaps before drawing conclusions about failures.')
    if period and (service := period.timeout_service(report)):
        return _decision('timeout', f'Only service {service} recorded connection timeouts. Other services passed. '
                         'The cause is unconfirmed.', _REVIEW, service=service)
    overall = report['service_review']
    for service, comparison in zip(services, report['https_comparisons']):
        review = comparison['review']
        if review['finding'] not in ('unknown', 'passed', 'paths_passed') or review.get('event'):
            decision = _details(review)
            decision['service'] = service['service']
            decision['summary'] = f"Service {service['service']} — {review['summary']}"
            return decision
    if overall['finding'] != 'unknown':
        decision = _details(overall)
        if 'target' in overall:
            decision.update(service=overall['target'] + 1, http_status=overall['status'])
        return decision
    # A private interruption stores a single-run comparison even with one attempt.
    # Require the selected observations to agree on the same entry and its peers.
    window = report['windows'][0] if len(report['windows']) == 1 and not report['omitted_windows'] else None
    if (isolated and window and window['endpoint_hosts'] >= proxytool.TARGET_OUTAGE_HOSTS
            and report['target_hosts'] == len(services) >= 2
            and (interruption and interruption['windows'][-1].get('failed_item') == isolated
                 or window['finding'] == 'single_address' and overall['reason'] == 'control_missing'
                 and window['failed_item'] == isolated)):
        return _decision('isolated_observation',
                         f'Entry {isolated} failed across services while peers passed. No direct comparison is available.',
                         'Inspect the saved connection and login details for this entry. The cause remains unknown.',
                         failed_item=isolated)
    observations = sum((s['observations'] for s in services), Counter())
    if observations['conflict'] or observations['summary_conflict'] or observations['unstable']:
        return _decision('unstable', 'The saved attempts or summaries disagree.', _REVIEW)
    if overall['reason'] in ('control_conflict', 'inconsistent_observations', 'different_path'):
        return _decision('unstable', 'The saved observations do not support one consistent explanation.',
                         _REVIEW, reason=overall['reason'])
    if window and window['finding'] == 'target' and overall['reason'] == 'control_missing':
        index, = window['failed_targets']
        code = int(next(iter(window['targets'][index]['counts']))[5:])
        return _decision('gateway_observed',
                         f'Every path returned HTTP {code} for service {index + 1}. Other services passed. '
                         'No direct comparison confirms a cause.',
                         'Review service and gateway logs for that period.', service=index + 1, http_status=code)
    if observations['client_limit'] and observations['repeated_interruption']:
        return _decision('mixed_transfers', 'Some reads hit a configured limit. Others stopped short of it.',
                         'Compare limits and saved byte counts separately for each affected entry.')
    if observations['client_limit']:
        return _decision('client_limit', 'A configured read limit was reached.',
                         'Compare the configured limit and expected body size.')
    if observations['repeated_interruption']:
        return _decision('partial_transfer', 'Repeated HTTP 200 reads stopped before completion.',
                         'Compare the byte counts below with service and gateway logs.')
    if any(s['attempts']['timeout'] for s in services):
        return _decision('timeout', 'Timeouts occurred. Their cause is unconfirmed.',
                         'Check the device connection and compare independent saved observations.')
    if (coverage['confirmed'] == coverage['total'] and overall['reason'] in
            ('insufficient_attempts', 'insufficient_target_hosts', 'insufficient_endpoint_hosts', 'control_missing')):
        return _decision('paths_passed', 'All proxy measurements passed. Direct success is unconfirmed.',
                         'No change is indicated by the saved path checks.')
    return _details(overall)
