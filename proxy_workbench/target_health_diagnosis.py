"""One conservative, read-only recommendation over saved service comparisons."""
from . import target_health as health, target_health_connectivity as connectivity, target_health_transfer as transfer
from . import target_health_https as https
from .proxytool import normalize_custom


_ADVICE = {
    'dns_failure': (
        'Name resolution failed on the device, on direct requests and across all measured paths. '
        'The direct TCP check by IP succeeded.',
        'Review the device DNS settings and resolver logs for that period before changing any proxy.'),
    'target': ('The same gateway error occurred directly and through every measured proxy. Other services passed.',
               'Check the service and its gateway logs. Keep the proxy list unchanged.'),
    'gateway_response': (
        'Every measured proxy received the same gateway error for one service. Other services passed. '
        'The direct check passed for the first service only. The cause remains unknown.',
        'Compare the affected service and gateway logs with the saved status. Keep the proxy list unchanged.'),
    'path': ('One proxy path failed across services. Other paths and the direct check passed.',
             'Review the failed path and its saved recovery history before changing the proxy list.'),
    'possible_internet_connection': (
        'DNS, TCP, the direct request and every proxy path failed. Only one direct check was recorded.',
        'Check the device connection first. Compare independent saved checks before removing any proxy.'),
    'internet_connection': (
        'Repeated failures of DNS, TCP, direct requests and every proxy path suggest a shared connection loss.',
        'Check the device and its network first. Keep the proxy list unchanged.'),
    'passed': ('All measured paths and the direct check passed.', 'No change is indicated by these checks.'),
    'unstable': ('The saved attempts or time windows disagree. There is no single reliable cause.',
                 'Compare the time windows and the latest direct check before changing any address.'),
    'unknown': ('The saved evidence cannot isolate a cause.',
                'Review the gaps and direct checks. Keep the proxy list unchanged.'),
}


def row_conflict(row, targets, *, reports=None):
    """Check optional evidence that could contradict an otherwise coherent pattern."""
    samples = row['samples']
    summaries = row.get('probe_targets') or ()
    passed = sum(s['ok'] for s in samples)
    replies = sum(s.get('status') is not None for s in samples)
    for field, value in (('requests', len(samples)), ('successes', passed), ('http_responses', replies)):
        if type(row.get(field, value)) is not int or row.get(field, value) != value:
            return True
    if any(item.get('tls_verified', True) is not True or item.get('budget_limited', False) is not False
           for item in (row, *targets, *summaries, *samples)):
        return True
    all_passed = passed == len(samples)
    if any(row.get(k, all_passed) is not all_passed for k in ('check_passed', 'is_working')):
        return True
    for sample in samples:
        method = targets[sample['target']].get('method', 'GET')
        if sample.get('method', method) != method:
            return True
    if not replies:
        return any(not health._path_failure(item) or item.get('wire') or item.get('headers_sent')
                   or item.get('bytes', 0) != 0 for item in (row, *summaries, *samples))
    if replies < len(samples) and reports is not None:
        # A TCP timeout has no HTTP status. Keep whole-job diagnoses conservative
        # and verify each service separately for the saved queue's coverage.
        try:
            https.service_outcomes(row, reports, targets)
            return False
        except (ValueError, KeyError, TypeError, IndexError, OverflowError):
            return True
    if all_passed and any(row.get(k) is not None for k in ('code', 'error', 'error_code', 'stage', 'error_stage')):
        return True
    if any(not transfer.target_response(item) for item in summaries):
        return True
    return any(not transfer.target_response(s) or type(s.get('status')) is not int
               or s['ok'] and not 200 <= s['status'] < 400 for s in samples)


class Diagnosis:
    """Track changes even across windows that roll out of the detailed batch report."""
    def __init__(self):
        self.last = None
        self.pattern = None
        self.changed = False
        self.gap = None

    def add(self, pattern, finding, reason, **details):
        if pattern is not None:
            if self.pattern is not None and self.pattern != pattern:
                self.changed = True
            self.pattern = pattern
        # A complete DNS observation still needs a second job's control.
        if finding == 'unknown' and not self.gap and not details.get('control_times'):
            self.gap = reason
        if finding == 'unstable':
            self.changed = True
        self.last = dict(finding=finding, reason=reason, **details)

    def batch(self, window, blocker, *, dns_only=False):
        finding = window['finding']
        pairs = window['first_target_pairs']
        pattern = finding
        details = {}
        if finding == 'target':
            index, = window['failed_targets']
            status = next(iter(window['targets'][index]['counts']))
            pattern = (finding, index, status)
            details = dict(target=index, status=int(status[5:]))
        elif finding == 'single_address':
            pattern = (finding, window['failed_item'])
            details = dict(failed_item=window['failed_item'])

        if finding == 'unknown':
            self.add(None, 'unknown', window['reasons'][0])
        elif finding == 'unstable':
            self.add(None, 'unstable', 'inconsistent_observations')
        elif finding in ('multiple_targets', 'similar_interruptions', 'different_lengths'):
            self.add(pattern, 'unknown', finding)
        elif blocker:
            self.add(pattern, 'unknown', blocker)
        elif window['cause'] == 'device_network' and dns_only:
            self.add(pattern, 'unknown', 'insufficient_control_times', control_times=1)
        elif window['cause'] == 'device_network':
            self.add(pattern, 'possible_internet_connection', 'insufficient_control_times', control_times=1)
        elif window['cause'] in ('target', 'path'):
            self.add(pattern, window['cause'], 'direct_and_peers_agree', control_times=1, **details)
        elif finding == 'target' and details['target'] != 0 and pairs == {'passed': window['rows']}:
            # One bound GET of the first URL can verify a healthy comparator,
            # never a refusal on a different URL.
            self.add(pattern, 'gateway_response', 'target_control_missing', control_times=1, **details)
        elif finding == 'passed' and pairs == {'passed': window['rows']}:
            self.add(pattern, 'passed', 'all_paths_passed', control_times=1)
        else:
            reason = ('control_missing' if 'missing' in pairs else 'control_unusable' if 'unusable' in pairs
                      else 'control_conflict' if 'conflict' in pairs else 'unconfirmed')
            self.add(pattern, 'unknown', reason)

    def result(self, *, untimed=0):
        if untimed or not self.last:
            result = dict(finding='unknown', reason='untimed_items' if untimed else 'no_observations')
        elif self.changed or self.gap:
            result = dict(finding='unstable' if self.changed else 'unknown',
                          reason='inconsistent_observations' if self.changed else self.gap,
                          latest_finding=self.last['finding'])
        else:
            result = self.last
        summary, recommendation = _ADVICE[result['finding']]
        return dict(result, summary=summary, recommendation=recommendation)


def from_history(config, history, comparisons, connectivity):
    review = Diagnosis()
    for comparison, window in zip(comparisons, connectivity['windows'], strict=True):
        finding = window['finding']
        if finding == 'unknown':
            review.add(None, finding, window['reasons'][0])
            continue
        entries = [history[i - 1] for i in window['rows']]
        rows = [entry['row'] for entry in entries]
        # The saved independent HTTP control is a GET without custom headers.
        probes = [p for entry in entries for p in entry['control']['probes'] if p['kind'] == 'http']
        checked = {p['target'] for p in probes}
        profiles = [t for t in config['targets'] if t['url'] in checked]
        if any(item.get('method', 'GET') != 'GET' or item.get('headers') for item in (*profiles, *probes)):
            review.add(None, 'unknown', 'control_mismatch')
            continue
        if any(row_conflict(row, config['targets']) for row in rows):
            review.add(None, 'unknown', 'summary_conflict')
            continue
        pattern = finding
        details = dict(control_times=window['control_times'])
        if finding == 'target':
            index = comparison['target']
            status = next(s['status'] for s in rows[0]['samples'] if s['target'] == index)
            pattern = (finding, index, status)
            details.update(target=index, status=status)
        elif finding == 'path':
            failed = comparison['failed_rows']
            host = health._comparison_host(normalize_custom(history[failed[0] - 1]['row']['proxy']))
            pattern = (finding, host)
            details.update(failed_rows=failed)
        reason = 'dns_failed_tcp_passed' if finding == 'dns_failure' else 'direct_and_peers_agree'
        review.add(pattern, finding, reason, **details)
    return review.result()


def with_connectivity(selected, result):
    """Explain the selected job, preserving any earlier incidents in the timeline."""
    window = next(w for w in result['windows'] if w.get('selected'))
    return dict(_selected(selected, window), latest_window_fresh=window['latest_window_fresh'])


def _selected(selected, window):
    if window['finding'] in ('dns_failure', 'internet_connection'):
        review = Diagnosis()
        details = dict(control_times=window['control_times'])
        if window['finding'] == 'internet_connection':
            details.update(event=window['event'], control_times=window['supporting_control_times'])
        review.add(None, window['finding'], window['reasons'][0], **details)
        return review.result()
    if window['finding'] in ('target', 'gateway_response', 'path'):
        return dict(selected, control_times=window['control_times'])
    if window.get('event') == 'recovery':
        return dict(selected, event='recovery', reason='all_paths_recovered',
                    summary='All measured paths and the direct check passed after a shared connection loss.')
    if window['finding'] == 'unknown' and (
            len(window['rows']) > 1 or 'unpaired_observations' in window['reasons']):
        reason = window['reasons'][0]
        if reason == 'different_path' and 'failed_items' in window:
            return dict(finding='unstable', reason=reason,
                        summary='Different proxy paths failed across services in the same window.',
                        recommendation='Compare the failed queue items in each job before changing any proxy.')
        if reason != 'insufficient_control_times':
            review = Diagnosis()
            review.add(None, 'unstable' if reason == 'inconsistent_observations' else 'unknown', reason)
            return review.result()
    return selected


def _read_range(jobs):
    """Compare the extremes, including reads from every intermediate job."""
    reads = [job['interruption'] for job in jobs]
    low = min(r['min_bytes'] for r in reads)
    high = max(r['max_bytes'] for r in reads)
    return dict(target=0, min_bytes=low, max_bytes=high, limit_bytes=reads[0]['limit_bytes'],
                tolerance_bytes=min(1024, low // 100), attempts=sum(r['attempts'] for r in reads))


def _transfer_path_gap(group, bounds):
    # Queue positions can change between jobs. Compare private endpoint IDs
    # and require every peer to have read beyond the entire observed range.
    if not connectivity.same_paths(group):
        return 'paths_not_comparable'
    if 'cut_path' not in group[0]:
        return
    if len({r['cut_path'][1] for r in group}) != 1:
        return 'different_path'
    if min(r['shortest'] for r in group) <= bounds['max_bytes']:
        return 'peer_progress_unconfirmed'


_DIRECT_MESSAGES = {
    'direct_read_further': 'Every direct GET in this window completed beyond the interrupted reads.',
    'direct_same_threshold': 'Direct reads also stopped in the same byte range. Check the service and gateway logs.',
    'direct_also_interrupted': 'Direct reads also broke off. The byte counts do not show a common threshold.',
    'direct_shorter': 'A completed direct response did not exceed the longest interrupted read.',
    'direct_unconfirmed': 'The direct checks do not establish whether a longer body completed.',
}


def _direct_comparison(controls, bounds):
    bodies = [c.get('direct_body') for c in controls]
    if not any(bodies):
        return None
    states = {body and body['state'] for body in bodies}
    if states == {'complete'}:
        if min(b['bytes'] for b in bodies) > bounds['max_bytes']:
            return 'direct_read_further'
        return 'direct_shorter'
    if states == {'interrupted'}:
        sizes = [b['bytes'] for b in bodies]
        low, high = min(bounds['min_bytes'], min(sizes)), max(bounds['max_bytes'], max(sizes))
        if low and high - low <= min(1024, low // 100):
            return 'direct_same_threshold'
        return 'direct_also_interrupted'
    return 'direct_unconfirmed'


def _transfer_window(window, group):
    if window['reasons'] == ['client_limit'] and all('body_limit' in r for r in group):
        window.update(finding='client_limit', reasons=['body_limit'], target=0,
                      limit_bytes=group[0]['body_limit'])
        return
    if window['reasons'] not in (['similar_interruptions'], ['inconsistent_observations']):
        return
    if not all('interruption' in r for r in group):
        if all('transfer_gap' in r or 'interruption' in r for r in group):
            window['reasons'] = sorted({r['transfer_gap'] for r in group if 'transfer_gap' in r})
            window['transfer_unconfirmed'] = True
        elif any(r['diagnosis']['reason'] != 'similar_interruptions' for r in group):
            window['reasons'] = ['inconsistent_observations']
        return
    bounds = _read_range(group)
    comparison = _direct_comparison(window['controls'], bounds)
    if comparison:
        window['direct_comparison'] = comparison
    if bounds['max_bytes'] - bounds['min_bytes'] > bounds['tolerance_bytes']:
        window.update(reasons=['different_lengths'], **bounds)
    elif any('cut_path' in r for r in group):
        if not all('cut_path' in r for r in group):
            return
        gap = _transfer_path_gap(group, bounds)
        if gap:
            window.update(reasons=[gap], **bounds)
            return
        if comparison and comparison != 'direct_read_further':
            window.update(finding='unknown', reasons=[comparison], transfer_unconfirmed=True, **bounds)
            return
        newest = group[window['rows'].index(max(window['rows']))]
        window.update(finding='path_interruption', reasons=['peers_read_further'],
                      failed_item=newest['cut_path'][0], min_completed_bytes=min(r['shortest'] for r in group),
                      **bounds)
    else:
        window.update(finding='interrupted_transfer', reasons=[comparison or 'direct_status_only'], **bounds)


def _sequence(windows, jobs, seconds):
    """A control shared by all paths is one observation. Never chain tolerances."""
    last = windows[-1]
    first = len(windows) - 1
    while first and windows[first - 1]['finding'] == last['finding']:
        previous, current = windows[first - 1:first + 1]
        if (current['start_offset_s'] - previous['start_offset_s'] > 2 * seconds
                or min(c['offset_s'] for c in current['controls'])
                - max(c['offset_s'] for c in previous['controls']) > 2 * seconds):
            break
        first -= 1
    group = [jobs[i - 1] for w in windows[first:] for i in w['rows']]
    times = len({r['direct'] for r in group})
    if last['finding'] == 'path':
        if len(group) < 2:
            return
        failures = len({r['failed_at'] for r in group})
        finding = connectivity.path_gap(group)
        if not finding:
            finding = ('insufficient_control_times' if times < 2 else
                       'insufficient_failure_times' if failures < 2 else 'repeated_path')
        last['sequence'] = dict(finding=finding, jobs=len(group), control_times=times, failure_times=failures,
                                start_offset_s=windows[first]['start_offset_s'])
        return
    single_path = last['finding'] == 'path_interruption'
    if single_path and len(group) == 1:
        return
    bounds = _read_range(group)
    gap = _transfer_path_gap(group, bounds)
    if times < 2:
        finding = 'insufficient_control_times'
    elif gap:
        finding = gap
    elif bounds['max_bytes'] - bounds['min_bytes'] > bounds['tolerance_bytes']:
        finding = 'different_lengths'
    else:
        finding = 'repeated_threshold'
    if single_path:
        bounds['min_completed_bytes'] = min(r['shortest'] for r in group)
    last['sequence'] = dict(finding=finding, jobs=len(group), control_times=times,
                            start_offset_s=windows[first]['start_offset_s'], **bounds)


def _transition(previous, current, jobs):
    """Only adjacent, comparable windows can show a return to service."""
    failure = previous['finding']
    if current['finding'] != 'passed' or failure not in (
            'dns_failure', 'internet_connection', 'target', 'gateway_response', 'path',
            'interrupted_transfer', 'path_interruption'):
        return
    series = previous.get('sequence', previous)
    if failure in ('path', 'gateway_response', 'interrupted_transfer', 'path_interruption'):
        # Service responses confirmed directly and device controls do not
        # depend on which proxies happened to be present in a later queue.
        group = [jobs[i - 1] for i in previous['rows'] + current['rows']]
        if not connectivity.same_paths(group) or series['finding'] == 'paths_not_comparable':
            current.update(event='unconfirmed', reasons=['paths_not_comparable'])
            return
        if series['finding'] == 'different_path':
            current.update(event='unconfirmed', reasons=['different_path'])
            return
    if failure in ('interrupted_transfer', 'path_interruption'):
        if series['finding'] == 'peer_progress_unconfirmed':
            current.update(event='unconfirmed', reasons=[series['finding']])
            return
        shortest = min(jobs[i - 1]['shortest'] or 0 for i in current['rows'])
        if shortest <= series['max_bytes']:
            current.update(event='unconfirmed', reasons=['read_progress_unconfirmed'])
            return
        current['min_completed_bytes'] = shortest
    current.update(event='recovery', recovered_from=failure,
                   elapsed_s=current['start_offset_s'] - previous['start_offset_s'])


def _transfer_result(latest):
    result = dict(finding=latest['finding'], reason=latest['reasons'][0], control_times=latest['control_times'],
                  latest_window_fresh=latest['latest_window_fresh'])
    if latest['finding'] == 'client_limit':
        return dict(result, limit_bytes=latest['limit_bytes'],
                    summary=f"Every service 1 read reached the configured {latest['limit_bytes']}-byte limit.",
                    recommendation='Check the saved body limit and expected response size.')
    series = latest.get('sequence')
    if series:
        result['sequence'] = series
    repeated = series and series['finding'] == 'repeated_threshold'
    bounds = series if repeated else latest
    low, high = bounds['min_bytes'], bounds['max_bytes']
    size = f'{low} to {high} bytes' if low != high else f'{low} bytes'
    if low == high and not low % 1024:
        size += f' ({low // 1024} KiB)'
    if latest['finding'] == 'path_interruption':
        message = f"Service 1 reads through path {latest['failed_item']} of the selected job stopped after {size}"
        if repeated:
            message += f" across {series['jobs']} checks"
        message += f". Every other path completed at least {bounds['min_completed_bytes']} bytes."
        if series and not repeated:
            message += ' ' + {
                'different_path': 'The interrupted path changed between checks.',
                'paths_not_comparable': 'The proxy lists could not be matched.',
                'insufficient_control_times': 'The checks share one direct control time.',
                'peer_progress_unconfirmed': 'Earlier and later peer reads do not all exceed the full range.',
                'different_lengths': 'The byte counts across checks do not show a common threshold.',
            }[series['finding']]
        result.update(failed_item=latest['failed_item'])
    elif repeated:
        message = (f"Service 1 reads repeatedly stopped at {size} across {series['jobs']} checks. "
                   f"The limit was {series['limit_bytes']} bytes.")
    elif series['finding'] == 'different_lengths':
        message = "Service 1 reads stopped at different byte counts across checks. No common threshold was found."
    else:
        message = (f"Service 1 reads stopped after {size} on every measured path in the latest window. "
                   "A repeat across checks is unconfirmed.")
    direct = _DIRECT_MESSAGES.get(latest.get('direct_comparison'), 'Direct HTTP 200 confirms headers only.')
    return dict(result, summary=message + ' Other services passed. ' + direct,
                recommendation='Compare the byte range with saved service and gateway transfer logs. '
                               'The cause of the interruption is unknown.')


def service_review(records, seconds, stopped):
    """Use one independent control per whole queue. Keep source times relative."""
    # A status-only control can time an interrupted read, but cannot vote
    # for a service outage. Include its full span in this comparison only.
    jobs = []
    cutoff = records[-1].get('control_at', records[-1]['end'])
    for record in records:
        if record.get('control_at', record['end']) > cutoff:
            jobs.clear()
            stopped = 'later_observation'
            continue
        jobs.append(dict(record, direct=record.get('control_at')))
    timeline = connectivity.from_jobs(jobs, seconds)
    origin = min(r['start'] for r in jobs)
    windows = []
    for base in timeline['windows']:
        group = [jobs[i - 1] for i in base['rows']]
        window = dict(base)
        # Re-evaluate recovery here. The connectivity timeline can span
        # several intervening unknown windows before a first recorded pass.
        if window['event'] in (None, 'recovery'):
            del window['event']
        window['end_offset_s'] = max(r['end'] for r in group) - origin
        window['controls'] = [dict(r['control'], job=i, offset_s=r['direct'] - origin)
                              for i, r in zip(base['rows'], group) if r['direct']]
        _transfer_window(window, group)
        if windows:
            _transition(windows[-1], window, jobs)
        windows.append(window)
        if window['finding'] in ('interrupted_transfer', 'path_interruption', 'path'):
            _sequence(windows, jobs, seconds)

    latest = windows[-1]
    selected = jobs[-1]['diagnosis']
    if latest['finding'] == 'passed':
        result = dict(selected, control_times=latest['control_times'])
    else:
        result = _selected(selected, latest)
    result = dict(result, latest_window_fresh=latest['latest_window_fresh'])
    if latest['finding'] in ('interrupted_transfer', 'client_limit', 'path_interruption'):
        result = _transfer_result(latest)
    elif latest['finding'] == 'path' and 'sequence' in latest:
        series = latest['sequence']
        message = {
            'repeated_path': f"The same proxy path failed across {series['jobs']} checks.",
            'different_path': 'The failing proxy path changed between checks.',
            'paths_not_comparable': 'The proxy lists could not be matched across checks.',
            'insufficient_control_times': 'The checks share one direct control time. A repeat is unconfirmed.',
            'insufficient_failure_times': 'The failed measurements share one time. A repeat is unconfirmed.',
        }[series['finding']]
        result.update(sequence=series, summary=result['summary'] + ' ' + message)
    elif latest.get('transfer_unconfirmed'):
        reason = latest['reasons'][0]
        message = {
            **_DIRECT_MESSAGES,
            'control_missing': 'No saved direct check covers the interrupted reads.',
            'control_unusable': 'The saved direct check cannot be paired with every read.',
            'control_conflict': 'The saved direct check did not confirm a matching HTTP 200.',
            'peer_progress_unconfirmed': 'The other paths did not all complete longer responses.',
        }[reason]
        result.update(finding='unknown', reason=reason, summary='Service 1 reads were interrupted. ' + message,
                      recommendation='Compare the saved checks and service logs. The cause remains unknown.')
    elif latest['finding'] == 'unknown' and latest['reasons'] == ['different_path'] and 'failed_items' not in latest:
        result.update(finding='unstable', reason='different_path',
                      summary='Different proxy paths had interrupted reads in the same window.',
                      recommendation='Compare the individual paths and service logs.')
    elif latest['reasons'] == ['different_lengths'] and 'min_bytes' in latest:
        result.update(summary='Service 1 reads stopped at different byte counts. No common threshold was found.',
                      recommendation='Compare the saved transfer sizes and service logs.')
    elif latest['finding'] == 'passed' and latest.get('event'):
        if latest['event'] == 'unconfirmed':
            result.update(event='unconfirmed', reason=latest['reasons'][0],
                          summary='The latest checks passed. Recovery from the previous failure is unconfirmed.',
                          recommendation=('Compare completed HTTP 200 body sizes with the earlier interruption.'
                                          if latest['reasons'] == ['read_progress_unconfirmed'] else
                                          'Compare saved checks covering the same proxy paths.'))
        else:
            result.update(event='recovery', recovered_from=latest['recovered_from'], elapsed_s=latest['elapsed_s'],
                          reason='all_paths_recovered',
                          summary='All measured paths and the direct check passed in the next window.')
    if 'direct_comparison' in latest:
        result['direct_comparison'] = latest['direct_comparison']
    if stopped:
        result['stopped_at'] = stopped
    return dict(result, windows=windows)
