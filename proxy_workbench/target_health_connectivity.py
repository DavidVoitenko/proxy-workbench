"""Stricter offline connectivity timeline over already validated comparisons."""

from . import target_health as health, target_health_transfer as transfer


def _no_connection(item, *, summary=False):
    """A refusal, reset, TLS failure or late read can mean a responder was reached."""
    if (item.get('wire') or item.get('headers_sent', False) is not False
            or item.get('bytes', 0) != 0 or not health._path_failure(item)):
        return False
    markers = [item[k] for k in ('error', 'error_code', 'code') if item.get(k) is not None]
    if not markers:
        return summary and all(item.get(k) in (None, 'dns', 'tcp') for k in ('stage', 'error_stage'))
    if any(type(marker) is not str for marker in markers):
        return False
    # The checker promotes HTTPX ConnectError to DNS_ERROR on resolver failures.
    if item.get('error') == 'ConnectError' and item.get('error_code') == 'DNS_ERROR':
        markers.remove('ConnectError')
    diagnoses = {health._classify_marker(marker) for marker in markers}
    if len(diagnoses) != 1:
        return False
    stage, code = diagnoses.pop()
    return (code in ('DNS_ERROR', 'DNS_TIMEOUT', 'TCP_TIMEOUT', 'UNREACHABLE')
            and all(item.get(k) in (None, stage) for k in ('stage', 'error_stage')))


def blocker(row, control, passed, targets):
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
    if dns['ok'] or tcp['ok']:
        return 'partial_device_failure'
    if not all(_no_connection(p) for p in direct):
        return 'direct_failure_unconfirmed'
    if (not all(_no_connection(s) for s in samples)
            or not all(_no_connection(s, summary=True) for s in (row, *summaries))):
        return 'ambiguous_connection'
    return None


def timeline(windows, blockers, control_times, seconds):
    """Count controls by saved time, never by the number of paths paired with one GET."""
    result = []
    for base in windows:
        indices = [i - 1 for i in base['rows']]
        times = {control_times[i] for i in indices} - {None}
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
        result.append(dict(rows=base['rows'], start_offset_s=base['start_offset_s'],
                           end_offset_s=base['end_offset_s'], finding=finding,
                           control_times=len(times), reasons=sorted(reasons)))

    # A job can have just one direct check. Accept a repeat in an adjacent
    # window, but never bridge a contradictory window or a long gap.
    confirmed = set()
    for i, window in enumerate(result):
        if window['finding'] != 'device_network':
            continue
        if window['control_times'] >= 2:
            confirmed.add(i)
        if (i and result[i - 1]['finding'] == 'device_network'
                and window['start_offset_s'] - result[i - 1]['start_offset_s'] <= 2 * seconds):
            confirmed.update((i - 1, i))
    for i, window in enumerate(result):
        if i in confirmed:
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
    for window in comparisons:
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
                                                 targets)
    return timeline(comparisons, blockers, [e.get('control_at') for e in history], seconds)
