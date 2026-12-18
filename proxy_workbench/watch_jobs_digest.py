"""Validate saved HTTPS evidence before a watch publishes any of the group."""
from . import apiv1, target_health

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


def project(data, counts, kind):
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
        _check(data.get('last_run') in ('NETWORK_UNCERTAIN', 'LOCAL_NETWORK_UNAVAILABLE', 'TARGET_UNAVAILABLE',
                                        'INCONCLUSIVE', 'RATE_LIMITED', 'complete', 'partial'))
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
        until = data['wait_until']
        _check(type(until) in (float, int) and 0 < until <= 253402300799)
        result['wait_until'] = until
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
        _check(('runs' in data) == ('runs' in service))
        if 'runs' in data:
            row['runs'] = _runs(service['runs'], result['runs'], total * attempts)
        result['services'].append(row)
    return result
