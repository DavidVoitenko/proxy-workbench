"""Stricter offline connectivity timeline over already validated comparisons."""

from . import target_health as health, target_health_transfer as transfer


def _no_connection(item, *, summary=False, dns_only=False):
    """A refusal, reset, TLS failure or late read can mean a responder was reached."""
    if (item.get('wire') or item.get('headers_sent', False) is not False
            or item.get('bytes', 0) != 0 or not health._path_failure(item)):
        return False
    markers = [item[k] for k in ('error', 'error_code', 'code') if item.get(k) is not None]
    if not markers:
        stages = (None, 'dns') if dns_only else (None, 'dns', 'tcp')
        return summary and all(item.get(k) in stages for k in ('stage', 'error_stage'))
    if any(type(marker) is not str for marker in markers):
        return False
    # The checker promotes HTTPX ConnectError to DNS_ERROR on resolver failures.
    if item.get('error') == 'ConnectError' and item.get('error_code') == 'DNS_ERROR':
        markers.remove('ConnectError')
    if dns_only and not any(marker in ('DNS_ERROR', 'DNS_TIMEOUT') for marker in markers):
        return False  # Free text can mention DNS without identifying the failed stage.
    diagnoses = {health._classify_marker(marker) for marker in markers}
    if len(diagnoses) != 1:
        return False
    stage, code = diagnoses.pop()
    return ((not dns_only or stage == 'dns')
            and code in ('DNS_ERROR', 'DNS_TIMEOUT', 'TCP_TIMEOUT', 'UNREACHABLE')
            and all(item.get(k) in (None, stage) for k in ('stage', 'error_stage')))


def blocker(row, control, passed, targets, *, dns_only=False):
    """Apply only after the history or batch checks for a unanimous pass or device failure."""
    samples = row['samples']
    summaries = row.get('probe_targets') or ()
    count = len(samples)
    successes = count if passed else 0
    outcomes = {'passed' if passed else 'transport_error': count}
    if (any(type(row.get(k, n)) is not int or row.get(k, n) != n for k, n in
            (('requests', count), ('successes', successes), ('http_responses', successes)))
            or row.get('outcomes', outcomes) != outcomes
            or any(row.get(k, passed) is not passed for k in ('check_passed', 'is_working'))
            or any(s.get('budget_limited', False) is not False or s.get('tls_verified', True) is not True
                   for s in (row, *targets, *samples, *summaries))):
        return 'summary_conflict'
    probes = control['probes']
    dns, tcp, *direct = probes
    if not any(probe['target'] == targets[0]['url'] for probe in direct):
        return 'first_control_missing'
    if any(p.get('wire') or p.get('headers_sent') or p.get('bytes') or p.get('stage') or p.get('error_stage')
           or p.get('outcome') for p in (dns, tcp)):
        return 'control_conflict'
    if passed:
        attempts = count // len(targets)
        if (any(item.get('http_responses', attempts) != attempts for item in summaries)
                or any(row.get(k) is not None for k in ('code', 'error', 'error_code', 'stage', 'error_stage'))
                or any(not transfer.target_response(s) or type(s.get('status')) is not int
                       or not 200 <= s['status'] < 400 for s in (*samples, *summaries, *direct))):
            return 'recovery_conflict'
        return None
    if dns_only:
        # A numeric service URL needs no lookup. A DNS failure reported for
        # such a request cannot corroborate a problem resolving service names.
        if any(not isinstance(health._comparison_host(t['url']), str) for t in targets):
            return 'numeric_target'
        if dns['ok'] or dns.get('code') != 'DEVICE_DNS_FAILURE' or not tcp['ok']:
            return 'control_conflict'
        if any(p.get('tls_verified', True) is not True for p in probes):
            return 'control_conflict'
        if any(p.get('method', 'GET') != 'GET' or p.get('headers') for p in (*direct, *targets, *samples)):
            return 'control_mismatch'
    elif dns['ok'] or tcp['ok']:
        return 'partial_device_failure'
    if not all(_no_connection(p, dns_only=dns_only) for p in direct):
        return 'direct_failure_unconfirmed'
    if (not all(_no_connection(s, dns_only=dns_only) for s in samples)
            or not all(_no_connection(s, summary=True, dns_only=dns_only) for s in (row, *summaries))):
        return 'ambiguous_connection'
    return None


def timeline(windows, blockers, control_times, seconds, *, whole_jobs=False):
    """Count controls by saved time, never by the number of paths paired with one GET."""
    result = []
    controls = []
    for base in windows:
        indices = [i - 1 for i in base['rows']]
        times = {control_times[i] for i in indices} - {None}
        controls.append(times)
        finding = base['finding']
        reasons = {blockers[i] for i in indices if blockers[i]}
        if finding in ('unknown', 'unstable'):
            reasons.update(base['reasons'] or ['inconsistent_observations'])
        if reasons:
            finding = 'unknown'
        elif finding in health._GATEWAYS:
            finding = 'target'
        elif finding in ('connection', 'single_address'):
            finding = 'path'
        elif finding == 'dns_failure':
            if len(times) < 2:
                finding = 'unknown'
                reasons.add('insufficient_control_times')
            else:
                reasons.add('dns_failed_tcp_passed')
        result.append(dict(rows=base['rows'], start_offset_s=base['start_offset_s'],
                           end_offset_s=base['end_offset_s'], finding=finding,
                           control_times=len(times), reasons=sorted(reasons)))
        if base.get('gap_before'):
            result[-1]['gap_before'] = True

    # A job can have just one direct check. Accept a repeat in an adjacent
    # window, but never bridge a contradictory window or a long gap.
    confirmed = [set() for _ in result]
    for i, window in enumerate(result):
        if window['finding'] != 'device_network':
            continue
        if window['control_times'] >= 2:
            confirmed[i].update(controls[i])
        if (i and not window.get('gap_before') and result[i - 1]['finding'] == 'device_network'
                and window['start_offset_s'] - result[i - 1]['start_offset_s'] <= 2 * seconds
                and (not whole_jobs or min(controls[i]) - max(controls[i - 1]) <= 2 * seconds)):
            for index in (i - 1, i):
                confirmed[index].update(controls[i - 1], controls[i])
    for i, window in enumerate(result):
        if len(confirmed[i]) >= 2:
            if whole_jobs:
                window['supporting_control_times'] = len(confirmed[i])
            window.update(finding='internet_connection', reasons=['dns_tcp_and_all_paths_failed'])
        elif window['finding'] == 'device_network':
            window.update(finding='unknown', reasons=['insufficient_control_times'])
    return dict(windows=result, **health._events(result, {'internet_connection'}, timed=True))


def from_history(config, history, comparisons, seconds):
    targets = config['targets']
    blockers = [None] * len(history)
    ids = [entry['row'].get('network_id') for entry in history]
    mixed = any(value != ids[0] or value is not None and (type(value) is not str or not value.strip())
                for value in ids)
    windows = []
    for window in comparisons:
        # Only a validated multi-control comparison reaches this branch.
        # Preserve its broader device_network signal in the original report.
        dns_only = window['finding'] == 'device_network' and all(
            history[i - 1]['control']['probes'][1]['ok'] for i in window['rows'])
        windows.append(dict(window, finding='dns_failure') if dns_only else window)
        if window['finding'] == 'unknown':
            continue
        for position in window['rows']:
            entry = history[position - 1]
            if mixed:
                blockers[position - 1] = 'network_mismatch'
            elif window['target_hosts'] != len(targets):
                blockers[position - 1] = 'repeated_target_host'
            elif window['finding'] in ('device_network', 'passed'):
                blockers[position - 1] = blocker(entry['row'], entry['control'], window['finding'] == 'passed',
                                                 targets, dns_only=dns_only)
    return timeline(windows, blockers, [e.get('control_at') for e in history], seconds)


def same_paths(group):
    paths = group[0].get('endpoints')
    return bool(paths) and all(r.get('endpoints') == paths for r in group)


def path_gap(group):
    """Positions identify rows within a queue only, never paths across queues."""
    failed = {r.get('failed_endpoint') for r in group}
    if len(failed) > 1 and None not in failed:
        return 'different_path'
    if None in failed or not same_paths(group):
        return 'paths_not_comparable'


def from_jobs(records, seconds):
    """One vote per whole job. Preserve gaps and overlap with other jobs' controls."""
    intervals = []
    signals = []
    controls = []
    for i, record in enumerate(records):
        direct = record['direct']
        intervals.append((record['start'], direct or record['end'], i))
        controls.append(direct)
        verdict = record['diagnosis']
        finding = verdict['finding']
        if finding == 'possible_internet_connection' or (record['dns_only'] and direct):
            finding = 'device_network'
        elif finding in ('target', 'gateway_response'):
            finding = f"http_{verdict['status']}"
        elif finding == 'path':
            finding = 'connection'
        elif finding == 'unknown':
            finding = verdict['reason']
        signals.append(finding)

    groups = health._history_windows(intervals, seconds)
    origin = min(r['start'] for r in records)
    offsets = [r['start'] - origin for r in records]
    windows = health._window_findings(groups, signals, times=offsets)
    gaps = [gap for record in records for gap in record.get('gaps', ())]
    previous_end = None
    for indices, window in zip(groups, windows):
        start = min(intervals[i][0] for i in indices)
        end = max(intervals[i][1] for i in indices)
        if end - start > seconds:
            window.update(finding='unknown', reasons=['extended_window'])
        elif any(a <= end and b >= start for a, b in gaps):
            window.update(finding='unknown', reasons=['unpaired_observations'])
        elif window['finding'] == 'device_network':
            # As in a file review, a working IP control must agree across
            # the entire window. A mixed window cannot confirm either cause.
            dns = {records[i]['dns_only'] for i in indices}
            if dns == {True}:
                window['finding'] = 'dns_failure'
            elif len(dns) > 1:
                window.update(finding='unknown', reasons=['partial_device_failure'])
        if previous_end is not None and any(previous_end < a <= b < start for a, b in gaps):
            window['gap_before'] = True
        previous_end = end
    result = timeline(windows, [None] * len(records), controls, seconds, whole_jobs=True)
    result['jobs'] = len(records)
    for window in result['windows']:
        if window['finding'] == 'path':
            group = [records[i - 1] for i in window['rows']]
            window['failed_items'] = [dict(job=i, item=r['diagnosis']['failed_item'])
                                      for i, r in zip(window['rows'], group)]
            if len(group) > 1 and (gap := path_gap(group)):
                window.update(finding='unknown', reasons=[gap])
        if window['finding'] == 'target':
            # Equal status codes alone cannot merge errors from different
            # services or transfer a direct confirmation to an untested URL.
            verdicts = (records[i - 1]['diagnosis'] for i in window['rows'])
            patterns = {(v['finding'], v['target'], v['status']) for v in verdicts}
            if len(patterns) != 1:
                window.update(finding='unknown', reasons=['inconsistent_observations'])
            else:
                finding, target, status = patterns.pop()
                window.update(finding=finding, target=target, status=status)
                if finding == 'gateway_response':
                    window['reasons'] = ['target_control_missing']
        if len(records) in window['rows']:
            window['selected'] = True
            window['latest_window_fresh'] = all(records[i - 1]['diagnosis']['latest_window_fresh']
                                                for i in window['rows'])
    return result
