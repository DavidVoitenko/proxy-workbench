"""Summarize confirmed proxy outcomes from the selected result's saved timeline."""
from . import quality, target_health


def _proxy_failure(item):
    """Only explicit connection refusal or proxy authentication is attributable.

    A target 401 was historically also classified as AUTH_FAILED. A generic
    transport error (even UNREACHABLE) can mean a device or route failure.
    """
    stage, outcome = item.get('error_stage'), item.get('outcome')
    errors = (item.get('error'), item.get('error_code'))
    status, proxy_status = item.get('status'), item.get('proxy_status')
    if any(code is not None and (type(code) is not int or code != 407) for code in (status, proxy_status)):
        return False
    auth = ('HTTP_407', 'E_SECRET_UPSTREAM_AUTH_FAILED', 'E_SECRET_UPSTREAM_AUTH_REQUIRED')
    if (status == 407 or proxy_status == 407 or outcome == 'proxy_auth'
            or any(error in auth for error in errors)):
        return (stage in (None, '', 'auth', 'handshake') and outcome in (None, '', 'proxy_auth')
                and all(error in (*auth, None, '', 'AUTH_FAILED', 'ProxyError', 'HTTP_4XX') for error in errors))
    refused = ('TCP_REFUSED', 'ConnectionRefusedError')
    return (stage in (None, '', 'tcp') and outcome in (None, '', 'transport_error')
            and any(error in refused for error in errors)
            and all(error in (*refused, None, '', 'ConnectError') for error in errors))


def _confirmed(row, passed, config):
    """An observation is one verdict, no matter how many targets or retries."""
    if (row.get('last_observation_state', 'measured') != 'measured' or row.get('aborted')
            or row.get('confirmed', True) is not True):
        return False
    if not passed and (row.get('error') or row.get('error_code')) and not _proxy_failure(row):
        return False
    attempts = target_health.valid_attempts(row, config)
    if not attempts:
        return not passed and row.get('samples') in (None, []) and _proxy_failure(row)
    if any(item is None for item in attempts):
        return False
    planned = config.get('attempts')
    if type(planned) is int and any(item.get('attempt', 1) > planned + int(config.get('confirm_passed') is True)
                                    for item in attempts):
        return False
    if passed:
        # history.last_ok records the original profile verdict. Require actual
        # transfer evidence too, and never reconstruct a pass from HTTP alone.
        return (not row.get('error') and not row.get('error_code')
                and row.get('is_working', True) is True and row.get('evidence', 'transfer_ok') == 'transfer_ok'
                and any(item['ok'] and not item.get('error') and not item.get('error_code')
                        and item.get('proxy_status') is None
                        and item.get('outcome', 'passed') == 'passed'
                        and type(item.get('status')) is int and 200 <= item['status'] < 400
                        for item in attempts))
    # A mixture of target errors, successes or uncertain attempts cannot
    # establish why this observation failed.
    return all(not item['ok'] and _proxy_failure(item) for item in attempts)


def detail(conn, row, config, status, access, now):
    """Read the 20-point chart and aggregate the bounded history in one pass."""
    network = status.get('request_profile_digest') or status.get('network_id') or 'default'
    try:
        transfer = target_health.checks_transfer(config)
    except (ValueError, TypeError):
        transfer = False
    comparable = (transfer and isinstance(config.get('targets'), list) and config['targets']
                  and status.get('published') and status.get('collection_id') == row.get('collection_id')
                  and row.get('generation', status.get('generation')) == status.get('generation')
                  and status.get('profile') == row.get('profile_id')
                  and type(status.get('profile_revision')) is int
                  and status['profile_revision'] == row.get('profile_revision')
                  and network == row.get('network_id') and access.access_id == row.get('access_id')
                  and access.access_revision == row.get('access_revision')
                  and type(row.get('checked_at')) in (int, float) and 0 < row['checked_at'] <= now)
    if not comparable:
        return quality.check_history(conn, row, recent=True)['checks'], None

    summary = dict(checks_24h=0, passed_24h=0, checks_7d=0, passed_7d=0,
                   recent_checks=0, recent_passed=0, last_ok=None, score=None, first_seen=None,
                   failure_streak=None, avg_latency_ms_24h=None, avg_latency_ms_7d=None,
                   latency_samples_24h=0, latency_samples_7d=0)
    windows = (('24h', now - quality.DAY), ('7d', now - 7 * quality.DAY))
    timeout = config.get('timeout')
    means = {'24h': 0.0, '7d': 0.0}
    retained = failures = 0
    oldest = previous_failure = None
    ambiguous = False

    def observe(saved, passed):
        nonlocal retained, failures, oldest, previous_failure, ambiguous
        if saved.get('generation', status.get('generation')) != status.get('generation'):
            return
        retained += 1
        oldest = saved['checked_at']
        if not _confirmed(saved, passed, config):
            return
        at = saved['checked_at']
        summary['first_seen'] = at
        # The reader is newest first. Only the leading confirmed failures
        # belong to this streak. A tie must not invent an order.
        if passed:
            if summary['last_ok'] is None:
                summary['last_ok'] = at
                ambiguous = at == previous_failure
        elif summary['last_ok'] is None:
            failures += 1
            previous_failure = at
        elif summary['last_ok'] == at:
            ambiguous = True
        latency = saved.get('latency_ms')
        measured = (passed and quality._measured(latency)
                    and (timeout is None or quality._measured(timeout) and timeout > 0 and latency / 1000 <= timeout))
        for window, start in windows:
            if at < start:
                continue
            summary['checks_' + window] += 1
            summary['passed_' + window] += passed
            if measured:
                key = 'latency_samples_' + window
                summary[key] += 1
                means[window] += (latency - means[window]) / summary[key]
        if summary['recent_checks'] < 10:
            summary['recent_checks'] += 1
            summary['recent_passed'] += passed

    history = quality.check_history(conn, row, recent=True, observe=observe)
    summary['limited'] = history['limited']
    lifetime = row.get('history')
    lifetime = lifetime if isinstance(lifetime, dict) else {}
    first, checks = lifetime.get('first_checked'), lifetime.get('checks')
    missing_start = (history['limited'] or oldest is None
                     or type(checks) is int and checks > retained
                     or type(first) in (float, int) and 0 < first < oldest)
    if missing_start:
        summary['first_seen'] = None
    for window, _ in windows:
        if summary['latency_samples_' + window]:
            summary['avg_latency_ms_' + window] = round(means[window], 2)
    if summary['recent_checks']:
        if not ambiguous and not history['limited'] and (not missing_start or summary['last_ok'] is not None):
            summary['failure_streak'] = failures
        summary['score'] = round(100 * summary['recent_passed'] / summary['recent_checks'])
    return history['checks'], summary
