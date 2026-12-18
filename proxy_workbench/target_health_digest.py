"""One offline reading of a saved HTTPS queue. Keep controls and attempts separate."""
import math
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from . import db, jobs, local_failures, outage_retry, proxytool
from . import target_health as health
from . import target_health_batch as batch
from . import target_health_history as history


def _private(conn, key, directory, now):
    """Require the same recent private, credential-free queue accepted by interruption review."""
    if not key or key not in outage_retry._recent(conn):
        raise ValueError
    job = jobs.JobStore(conn).job(key)
    if (not health._timestamp(job.created_at) or job.created_at > now
            or job.terminal and (not health._timestamp(job.finished_at) or not job.created_at <= job.finished_at <= now)):
        raise ValueError
    if job.kind not in ('check', 'recheck') or conn.execute(
            "SELECT 1 FROM checkpoint WHERE job_id=? AND name=?", (key, history._CONTROL)).fetchone():
        raise ValueError
    config, _ = outage_retry._profile(conn, job)
    path = directory / 'denylist.txt'
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError
    rules = proxytool.load_local_denylist(directory)
    outage_retry._protected_queue(conn, job, config, rules, directory)
    scope, raw = history._profile(conn, key)
    if health._decode(raw) != config:
        raise ValueError
    scope['collection_id'] = job.collection_id
    execution = outage_retry._execution(conn, key)
    interruption = None
    if 'interruption' in execution:
        interruption = outage_retry._continuation(conn, job, execution, rules, directory, observation_only=True)
        latest = interruption['windows'][-1]
        if (interruption.get('reason') == 'changed' or latest['offset'] > now - job.created_at
                or latest['checked'] != interruption['finished']
                or latest['pending'] != interruption['total'] - interruption['finished']):
            raise ValueError
    elif job.state == 'paused':
        raise ValueError
    return scope, config, interruption


def desktop(directory, body):
    """The owner must explicitly select one Jobs row. No latest-job fallback."""
    if (type(body) is not dict or set(body) != {'digest', 'job_id', 'collection_id'}
            or body['digest'] is not True or type(body['job_id']) is not str
            or not outage_retry._JOB.fullmatch(body['job_id'])
            or type(body['collection_id']) is not str or not 1 <= len(body['collection_id']) <= 128):
        raise local_failures.LocalFailureError('invalid_request')
    try:
        result = read(directory, body['job_id'], time.time(), collection_id=body['collection_id'])
    except (ValueError, KeyError, TypeError, RecursionError, OverflowError, AttributeError, IndexError):
        raise local_failures.LocalFailureError('job_unavailable') from None
    # Desktop localizes the fixed codes. No journal text or CLI prose.
    for entry in [result, *result['services']]:
        entry.pop('summary', None)
        entry.pop('recommendation', None)
        if 'comparison' in entry:
            entry['comparison'].pop('recommendation', None)
    return result


def read(directory, key, now, *, collection_id=None):
    with history.journal(directory) as conn:
        if collection_id is not None and not conn.execute(
                "SELECT 1 FROM job WHERE id=? AND collection_id=?", (key, collection_id)).fetchone():
            raise ValueError
        keys = ([job['job_id'] for job in local_failures.recent(conn)['jobs']]
                if collection_id in (None, db.PUBLIC_COLLECTION_ID) else [])
        interruption = None
        try:
            if key is None or key in keys:
                if not keys:
                    raise ValueError
                scope, raw = history._profile(conn, key or keys[0])
                config = health._decode(raw)
            else:
                scope, config, interruption = _private(conn, key, Path(directory), now)
                keys = None  # Public controls never supplement private observations.
                if collection_id is not None and conn.execute("""
                        SELECT 1 FROM job_item i JOIN job j ON j.id=i.job_id
                        LEFT JOIN membership m ON m.endpoint_id=i.endpoint_id AND m.collection_id=j.collection_id
                        WHERE j.id=? AND (m.added_at IS NULL OR m.added_at<=0 OR m.added_at>j.created_at)
                        LIMIT 1""", (key,)).fetchone():
                    raise ValueError
            health._check_profile(config)
            if (config.get('tls_verified', True) is not True or any(
                    urlsplit(t['url']).scheme != 'https' or t.get('tls_verified', True) is not True
                    for t in config['targets'])):
                raise ValueError
            observations = _Observations(config, now)
            report = batch.review(conn, scope, config, now, keys=keys, digest=observations)
            pending, = conn.execute("""SELECT count(*) FROM job_item WHERE job_id=? AND state='pending'
                                       AND observation_id IS NULL AND error_code IS NULL""",
                                    (scope['job_id'],)).fetchone()
            result = observations.result(report, pending, interruption, keys is None)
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


class _Observations:
    """Collect counts in the original job pass, before old window details roll off."""

    def __init__(self, config, now):
        self.now = now
        self.config = config
        self.first = self.latest = None
        self.fresh_until = now + proxytool.TARGET_OUTAGE_WINDOW_S
        self.measured = self.complete = self.confirmed = self.fresh = 0
        self.failed_item = None
        self.services = [{'service': i, 'confirmed': 0, 'complete': 0, 'attempts': Counter(), 'repeats': 0,
                          'observations': Counter()} for i in range(1, len(config['targets']) + 1)]

    def add(self, position, row, reasons, reports, finished):
        at = row['checked_at']
        if not health._timestamp(finished) or not at <= finished <= self.now or finished >= row['valid_until']:
            return
        self.first = min(self.first or at, at)
        self.latest = max(self.latest or at, at)
        self.fresh_until = min(self.fresh_until, row['valid_until'], at + proxytool.TARGET_OUTAGE_WINDOW_S)
        self.measured += 1
        self.fresh += self.now - at <= proxytool.TARGET_OUTAGE_WINDOW_S and proxytool.row_fresh(row, self.now)
        self.confirmed += len(reasons.get('valid', ())) == len(reports)
        settled = (row.get('aborted', False) is False and type(row.get('requests')) is int
                   and row['requests'] == len(row['samples']))
        self.complete += settled and all(r['complete'] for r in reports)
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
                service['attempts'].update(report['counts'])
                service['observations'][reason] += 1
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
        result = _conclusion(report, coverage, self.services, interruption, isolated)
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
    for i, series in enumerate(interruption['service_history']):
        latest = series['windows'][-1]
        service = services[i]
        service['runs'] = {'latest': latest['finding'], 'event': latest['event'], 'incidents': series['incidents'],
                           'recoveries': series['recoveries'], 'last_attempts': windows[-1]['services'][i]}
        if 'refusals' in windows[-1]:
            service['runs']['last_refusals'] = windows[-1]['refusals'][i]
        if latest['event'] == 'recovery':
            service['summary'] = ('All observed attempts in the latest run passed after an earlier failure. '
                                  'The set of paths may have changed.')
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


def _conclusion(report, coverage, services, interruption, isolated):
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
    if coverage['pending'] or coverage['unavailable'] or coverage['incomplete']:
        return _decision('incomplete', 'Some entries lack a complete, usable measurement.',
                         'Review queue progress and gaps before drawing conclusions about failures.')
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
