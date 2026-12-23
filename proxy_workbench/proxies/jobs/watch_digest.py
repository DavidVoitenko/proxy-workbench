"""Validate saved HTTPS evidence before a watch publishes any of the group."""
import re
from itertools import groupby

from proxy_workbench.web.api import v1 as apiv1
from ..health import summary as target_health

_STOPS = ('NETWORK_UNCERTAIN', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE',
          'INCONCLUSIVE', 'RATE_LIMITED', 'complete', 'partial')
_FAILURES = ('connection', 'device_network', 'http_502', 'http_503', 'http_504')
_GROUPS = ('recovered', 'still_failing', 'unconfirmed')
_FINDINGS = ('unknown', 'paths_passed', 'rate_limit', 'service_pause', 'device_offline', 'timeout',
             'goal_reached', 'incomplete', 'isolated_observation', 'unstable', 'gateway_observed',
             'mixed_transfers', 'client_limit', 'partial_transfer', 'path_interruption', 'interrupted_transfer')
_RUN_FINDINGS = ('passed', 'pending', 'unknown', 'transport', 'connection', 'unstable', 'rate_limit',
                 'http_502', 'http_503', 'http_504')
_OBSERVATIONS = {'valid', 'expired', 'rate_limit', 'http_403', 'incomplete', 'insufficient_attempts',
                 'client_limit', 'repeated_interruption', 'conflict', 'summary_conflict', 'unstable',
                 'connection', 'ambiguous_connection', 'unsupported', *target_health._GATEWAYS}
_ATTEMPTS = {'passed', *target_health._ISSUE_REASONS, *target_health._GATEWAYS}


def _check(valid):
    if not valid:
        raise ValueError


def _count(value, maximum, minimum=0):
    _check(type(value) is int and minimum <= value <= maximum)
    return value


def _counters(data, fields, maximum):
    _check(isinstance(data, dict))
    return {key: _count(data.get(key), maximum) for key in fields}


def _deadline(value):
    _check(type(value) in (float, int) and 0 < value <= 253402300799)
    return value


def _path_item(entry, service, previous, size, gap, runs):
    _check(isinstance(entry, dict) and _count(entry.get('service'), 20) == service)
    item = _count(entry.get('item'), size, previous + 1)
    first = _count(entry.get('first_run'), runs, gap + 1)
    failure = entry.get('first_failure')
    _check(failure in _FAILURES)
    row = dict(service=service, item=item, first_run=first, first_failure=failure, outcome='unconfirmed')
    if 'last_run' in entry:
        last = _count(entry['last_run'], runs, first + 1)
        code = entry.get('last_result')
        _check(code in (*_FAILURES, 'passed', 'rate_limit', 'inconclusive'))
        row.update(last_run=last, last_result=code)
        if code == 'passed':
            _check(_count(entry.get('last_pass_run'), runs) == last)
            row.update(last_pass_run=last, outcome='recovered')
        else:
            if code in _FAILURES:
                row['outcome'] = 'still_failing'
            if 'last_pass_run' in entry:
                row['last_pass_run'] = _count(entry['last_pass_run'], last - 1, first + 1)
            if code == 'rate_limit':
                _check(last == runs)
    _check(entry.keys() == row.keys() and entry['outcome'] == row['outcome'])
    return row


def path_page(value, job, service, offset, previous):
    """Reconstruct only fixed evidence. Neither cursors nor source markers reach output."""
    data = value.get('path_recovery')
    _check(value.get('id') == job and isinstance(data, dict) and _count(data.get('version'), 1) == 1)
    services = _count(data.get('services'), 20, service)
    size = _count(data.get('queue_size'), 500, 1)
    runs = _count(data.get('runs'), 20, 1)
    state, stop = data.get('state'), data.get('last_run')
    _check(_count(data.get('service'), services) == service and state in ('paused', 'partial', 'succeeded')
           and stop in _STOPS)
    gaps = data.get('unavailable_runs')
    _check(isinstance(gaps, list) and len(gaps) <= runs)
    gap = 0
    for run in gaps:
        gap = _count(run, runs, gap + 1)
    counts = _counters(data.get('counts'), _GROUPS, size)
    total = _count(data.get('total'), size)
    _check(sum(counts.values()) == total and (not total or gap < runs))
    summary = dict(version=1, state=state, service=service, services=services, queue_size=size,
                   runs=runs, last_run=stop, unavailable_runs=gaps, counts=counts, total=total)
    if stop in ('RATE_LIMITED', 'TARGET_UNAVAILABLE'):
        status = data.get('http_status')
        _check(type(status) is int and status in (429, 502, 503, 504))
        summary.update(stop_service=_count(data.get('stop_service'), services, 1), http_status=status)
    else:
        _check('http_status' not in data and 'stop_service' not in data)
    if 'wait_until' in data:
        summary['wait_until'] = _deadline(data['wait_until'])
    source, items = data.get('source'), data.get('items')
    limit = _count(data.get('limit'), 100, 1)
    _check(type(source) is str and re.fullmatch('[0-9a-f]{64}', source)
           and isinstance(items, list) and _count(data.get('offset'), size) == offset
           and (not offset or offset < total) and len(items) == min(limit, total - offset))
    end = offset + len(items)
    cursor = apiv1.encode_cursor('paths:' + source, end) if end < total else None
    _check('next_cursor' in data and data['next_cursor'] == cursor)
    rows = []
    for entry in items:
        row = _path_item(entry, service, previous, size, gap, runs)
        rows.append(row)
        previous = row['item']
    return summary, source, limit, rows, cursor


def _buckets(data, allowed, maximum):
    _check(isinstance(data, dict) and data.keys() <= allowed)
    result = _counters(data, data, maximum)
    _check(sum(result.values()) <= maximum)
    return result


def _trend(data, jobs, paths):
    """The API compares paths by identity. Counts alone cannot establish a repeat."""
    _check(isinstance(data, dict))
    finding = data.get('finding')
    _check(finding in ('unknown', 'passed', 'paths_recovered', 'repeated_path', 'repeated_service', 'repeated_shared'))
    result = dict(finding=finding)
    if jobs >= 2:
        failed = data.get('failed_paths')
        _check(isinstance(failed, list) and len(failed) == jobs)
        result['failed_paths'] = [_count(value, paths) for value in failed]
    else:
        _check(finding == 'unknown' and 'failed_paths' not in data)
    if finding == 'unknown':
        _check(not data.keys() & {'consecutive', 'failed_item', 'http_status'})
        return result

    length = _count(data.get('consecutive'), jobs, 1 if finding == 'paths_recovered' else 2)
    result['consecutive'] = length
    _check(('failed_item' in data) == (finding == 'repeated_path'))
    if finding in ('passed', 'paths_recovered'):
        _check('http_status' not in data and not any(failed[-length:]))
        _check(length == jobs if finding == 'passed' else length < jobs and failed[-length - 1] > 0)
    else:
        _check(len(set(failed[-length:])) == 1)
        if finding == 'repeated_path':
            _check(failed[-1] == 1)
            result['failed_item'] = _count(data['failed_item'], paths, 1)
        elif finding == 'repeated_service':
            _check(failed[-1] > 1)
        else:
            _check(failed[-1] == paths)
        if 'http_status' in data:
            result['http_status'] = _count(data['http_status'], 599, 400)
    return result


def _failure(entry, paths, failed):
    """Only public parts of the signature. Transport codes and path sets stay on the server."""
    scope, stage = entry.get('scope'), entry.get('stage')
    _check(scope in ('path', 'service', 'shared')
           and stage in ('http', 'connection', 'tls_negotiation', 'certificate_verification'))
    count = _count(entry.get('failed_paths'), paths, 1)
    _check(all(value == count for value in failed) and (count == 1) == (scope == 'path')
           and (scope != 'shared' or count == paths))
    result = dict(scope=scope, stage=stage, failed_paths=count)
    if scope == 'path':
        result['failed_item'] = _count(entry.get('failed_item'), paths, 1)
    if stage == 'http':
        status = _count(entry.get('http_status'), 599, 400)
        _check(status not in (407, 429))
        result['http_status'] = status
    return result


def _recurrence(data, trend, coverage):
    """Check links against the visible timeline, never against job or endpoint IDs."""
    _check(isinstance(data, dict))
    jobs = coverage['jobs']
    if jobs < 2:
        result = dict(finding='unknown', evidence='insufficient_jobs')
        _check(data == result)
        return result
    evidence = 'proxy_paths' if coverage['fresh_jobs'] == jobs else 'historical'
    entries = data.get('episodes')
    _check(data.get('evidence') == evidence and isinstance(entries, list))
    episodes, recovered = [], {}
    finding = 'passed'
    failures = trend['failed_paths']
    for failed, group in groupby(range(jobs), key=lambda i: bool(failures[i])):
        if not failed:
            continue
        indices = list(group)
        first, last = indices[0] + 1, indices[-1] + 1
        _check(len(episodes) < len(entries))
        entry = entries[len(episodes)]
        _check(isinstance(entry, dict) and _count(entry.get('first_job'), jobs) == first
               and _count(entry.get('last_job'), jobs) == last)
        row = dict(first_job=first, last_job=last)
        episodes.append(row)
        if entry.get('scope') == 'mixed':
            row['scope'] = 'mixed'
            _check(entry.keys() == row.keys())
            recovered.clear()
            finding = 'unknown'
            continue
        signature = _failure(entry, coverage['paths'], failures[first - 1:last])
        row.update(signature)
        if 'returned_from' in entry:
            source = _count(entry['returned_from'], first - 2, 1)
            _check(recovered.get(source) == signature)
            row['returned_from'] = source
            finding = 'recurrence'
        elif recovered:
            changes = entry.get('changes')
            _check(isinstance(changes, list) and changes
                   and changes == [key for key in ('scope', 'paths', 'result') if key in changes])
            row['changes'] = changes
            finding = 'different_failure'
        else:
            finding = 'first_failure'
        if last < jobs:
            _check(_count(entry.get('recovered_job'), jobs) == last + 1)
            row['recovered_job'] = last + 1
            recovered[first] = signature
            finding = 'recovered'
        _check(entry.keys() == row.keys())
    recoveries = sum('recovered_job' in row for row in episodes)
    recurrences = sum('returned_from' in row for row in episodes)
    _check(len(entries) == len(episodes) and data.get('finding') == finding
           and _count(data.get('recoveries'), jobs) == recoveries
           and _count(data.get('recurrences'), jobs) == recurrences)
    return dict(finding=finding, evidence=evidence, episodes=episodes, recoveries=recoveries, recurrences=recurrences)


def _runs(data, runs, maximum):
    result = _counters(data, ('incidents', 'recoveries'), runs)
    latest, event = data.get('latest'), data.get('event')
    incidents, recoveries = result['incidents'], result['recoveries']
    _check(latest in _RUN_FINDINGS and 'event' in data and incidents + recoveries <= runs
           and incidents - recoveries in (0, 1))
    if latest in ('connection', 'http_502', 'http_503', 'http_504'):
        _check(incidents > recoveries and event in ('incident', 'repeated', 'recurrence'))
        if event == 'repeated':
            _check(incidents + recoveries < runs)
        else:
            _check(event == ('incident' if incidents == 1 else 'recurrence'))
    elif event is not None:
        _check(event == 'recovery' and latest == 'passed' and incidents == recoveries > 0)
    last = _counters(data.get('last_attempts'), ('passed', 'silence', 'service', 'transport', 'other'), maximum)
    _check(sum(last.values()) <= maximum)
    if 'last_refusals' in data:
        codes = _buckets(data['last_refusals'], {'429', '502', '503', '504'}, maximum)
        _check(sum(codes.values()) == last['service'] and all(codes.values()))
        result['last_refusals'] = codes
    return dict(result, latest=latest, event=event, last_attempts=last)


def _search(data, measured, finished, confirmed):
    result = _counters(data, ('found', 'reused', 'reused_confirmed'), finished)
    _check(result['reused_confirmed'] <= min(confirmed, result['reused']) and result['reused'] <= measured)
    for field in ('successor', 'stopped_at_goal'):
        _check(type(data.get(field)) is bool)
        result[field] = data[field]
    _check('goal' in data)
    goal = data['goal']
    if goal is not None:
        _count(goal, 1000, 1)
    if result['stopped_at_goal']:
        _check(result['found'] >= (goal or 1))
    return dict(result, goal=goal)


def project(data, counts, kind, *, recurrence=False):
    """Only copy bounded evidence and fixed codes. No free text or internal identifiers."""
    _check(isinstance(data, dict) and data.get('scope') == 'private' and _count(data.get('version'), 1) == 1
           and data.get('finding') in _FINDINGS and type(data.get('fresh')) is bool)
    total = _count(counts['total'], 500, 1)
    queue = _counters(data.get('queue'), ('total', 'pending', 'unavailable', 'incomplete', 'complete',
                                         'confirmed', 'fresh'), total)
    measured = queue['complete'] + queue['incomplete']
    _check(queue['total'] == total == measured + queue['unavailable'] + queue['pending']
           and queue['pending'] <= counts['unfinished'] and queue['confirmed'] <= queue['complete']
           and queue['fresh'] <= measured and (not data['fresh'] or queue['complete'] == queue['fresh'] == total))
    queue['confirmed_percent'] = round(100 * queue['confirmed'] / total, 2)

    history = data.get('history')
    _check(isinstance(history, dict) and history.get('direct_confirmed') is False
           and _count(history.get('paths'), total) == total)
    jobs = _count(history.get('jobs'), apiv1.DIGEST_LIMIT)
    coverage = dict(jobs=jobs, paths=total, direct_confirmed=False)
    if jobs:
        coverage['fresh_jobs'] = _count(history.get('fresh_jobs'), jobs)
    services = data.get('services')
    _check(isinstance(services, list) and 1 <= len(services) <= 20)
    attempts = _count(data.get('attempts_per_service'), 100, 1)
    result = dict(version=1, scope='private', finding=data['finding'], fresh=data['fresh'], queue=queue,
                  history=coverage, attempts_per_service=attempts, services=[])
    if 'runs' in data:
        result['runs'] = _count(data['runs'], 20, 1)
        _check(data.get('last_run') in _STOPS)
        result['last_run'] = data['last_run']
    if 'search' in data:
        _check(kind == 'run')
        result['search'] = _search(data['search'], measured, counts['finished'], queue['confirmed'])
    if 'pause' in data:
        pause = data['pause']
        _check(isinstance(pause, dict) and pause.get('delay') in ('active', 'expired', 'unspecified')
               and (pause['delay'] == 'active') == ('wait_until' in data)
               and type(pause.get('http_status')) is int and pause['http_status'] in (429, 502, 503, 504))
        result['pause'] = dict(service=_count(pause.get('service'), len(services), 1),
                               http_status=pause['http_status'], delay=pause['delay'])
    if 'wait_until' in data:
        result['wait_until'] = _deadline(data['wait_until'])
    for field, low, high in (('service', 1, len(services)), ('failed_item', 1, total), ('http_status', 100, 599)):
        if field in data:
            result[field] = _count(data[field], high, low)

    for index, service in enumerate(services, 1):
        row = _counters(service, ('confirmed', 'complete'), measured)
        _check(_count(service.get('service'), len(services)) == index
               and queue['complete'] <= row['complete'] and queue['confirmed'] <= row['confirmed'] <= row['complete'])
        observations = _buckets(service.get('observations'), _OBSERVATIONS, measured)
        _check(sum(observations.values()) == measured and observations.get('valid', 0) == row['confirmed'])
        settled = _buckets(service.get('attempts'), _ATTEMPTS, measured * attempts)
        row.update(service=index, attempts=settled, observations=observations,
                   repeats=_count(service.get('repeats'), measured * (attempts - 1)),
                   history=_trend(service.get('history'), jobs, total))
        if recurrence:
            row['history']['recurrence'] = _recurrence(service['history'].get('recurrence'), row['history'], coverage)
        _check(('runs' in data) == ('runs' in service))
        if 'runs' in data:
            row['runs'] = _runs(service['runs'], result['runs'], total * attempts)
        result['services'].append(row)
    return result
