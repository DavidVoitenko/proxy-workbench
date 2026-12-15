"""Summarize confirmed proxy outcomes from the selected result's saved timeline."""
from . import quality, target_health


def _proxy_failure(item):
    """Only explicit connection refusal or proxy authentication is attributable.

    A target 401 was historically also classified as AUTH_FAILED. A generic
    transport error (even UNREACHABLE) can mean a device or route failure.
    """
    if item.get('error') == 'HTTP_401' or item.get('error_code') == 'HTTP_401':
        return False
    status, proxy_status = item.get('status'), item.get('proxy_status')
    if status is not None or proxy_status is not None:
        return (status is None or type(status) is int and status == 407) and (
            proxy_status is None or type(proxy_status) is int and proxy_status == 407)
    return (item.get('outcome') == 'proxy_auth' or
            (item.get('error_code') or item.get('error')) in (
                'TCP_REFUSED', 'ConnectionRefusedError', 'HTTP_407',
                'E_SECRET_UPSTREAM_AUTH_FAILED', 'E_SECRET_UPSTREAM_AUTH_REQUIRED'))


def _confirmed(row, passed, config):
    """An observation is one verdict, no matter how many targets or retries."""
    if row.get('last_observation_state', 'measured') != 'measured':
        return False
    if not passed and (row.get('error') or row.get('error_code')) and not _proxy_failure(row):
        return False
    attempts = target_health.valid_attempts(row, config)
    if not attempts:
        return not passed and row.get('samples') in (None, []) and _proxy_failure(row)
    if any(item is None for item in attempts):
        return False
    if passed:
        # history.last_ok records the original profile verdict. Require actual
        # transfer evidence too, and never reconstruct a pass from HTTP alone.
        return (not row.get('error') and not row.get('error_code') and not row.get('aborted')
                and row.get('is_working', True) is True and row.get('evidence', 'transfer_ok') == 'transfer_ok'
                and any(item['ok'] and not item.get('error') and not item.get('error_code')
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
                  and status.get('profile') == row.get('profile_id')
                  and type(status.get('profile_revision')) is int
                  and status['profile_revision'] == row.get('profile_revision')
                  and network == row.get('network_id') and access.access_id == row.get('access_id')
                  and access.access_revision == row.get('access_revision')
                  and type(row.get('checked_at')) in (int, float) and 0 < row['checked_at'] <= now)
    if not comparable:
        return quality.check_history(conn, row, recent=True)['checks'], None

    summary = dict(checks_24h=0, passed_24h=0, checks_7d=0, passed_7d=0,
                   recent_checks=0, recent_passed=0, last_ok=None, score=None)

    def observe(saved, passed):
        if not _confirmed(saved, passed, config):
            return
        at = saved['checked_at']
        if passed and summary['last_ok'] is None:
            summary['last_ok'] = at
        if at >= now - 7 * quality.DAY:
            summary['checks_7d'] += 1
            summary['passed_7d'] += passed
        if at >= now - quality.DAY:
            summary['checks_24h'] += 1
            summary['passed_24h'] += passed
        if summary['recent_checks'] < 10:
            summary['recent_checks'] += 1
            summary['recent_passed'] += passed

    history = quality.check_history(conn, row, recent=True, observe=observe)
    summary['limited'] = history['limited']
    if summary['recent_checks']:
        summary['score'] = round(100 * summary['recent_passed'] / summary['recent_checks'])
    return history['checks'], summary
