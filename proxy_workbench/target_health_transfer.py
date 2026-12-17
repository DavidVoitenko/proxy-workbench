"""Conservative reading of failed response bodies. No I/O or live verdict changes."""
from urllib.parse import urlsplit


# request_once stores the exception class and its generic diagnostics mapping.
# In particular, HTTPX also raises RemoteProtocolError *after* response headers.
_INTERRUPTED = {
    'CONTENT_TRUNCATED': ('target', 'CONTENT_TRUNCATED'),
    'IncompleteRead': ('target', 'CONTENT_TRUNCATED'),
    'RemoteProtocolError': ('handshake', 'HANDSHAKE_ERROR'),
    'ReadError': ('target', 'UNKNOWN_FAILURE'),
    'ConnectionResetError': ('tcp', 'TCP_RESET'),
    'ConnectionAbortedError': ('tcp', 'TCP_RESET'),
}


def _unknown(reason):
    return dict(finding='unknown', reason=reason)


def target_response(sample):
    if (sample.get('proxy_status') is not None or sample.get('socks5_rep') is not None
            or sample.get('headers_sent', True) is not True):
        return False
    wire = sample.get('wire', {})
    if type(wire) is not dict:
        return False
    if 'status' in wire and (type(wire['status']) is not int or not 200 <= wire['status'] < 300):
        return False
    if 'reply' not in wire:
        return True
    reply = wire['reply']
    return type(reply) is list and reply == [5, 0] and all(type(n) is int for n in reply)


def _body_failure(sample, cap):
    """Distinguish a local ceiling from a partial read below that ceiling."""
    size = sample.get('bytes')
    if (sample['ok'] or type(sample.get('status')) is not int or sample['status'] != 200
            or type(size) is not int or not 0 < size <= cap
            or any(sample.get(key) not in (None, 'unverified') for key in
                   ('reference', 'reference_status', 'exact_length'))
            or type(sample.get('budget_limited', False)) is not bool):
        return None
    marker = sample.get('error') or sample.get('error_code') or sample.get('code')
    limited = sample.get('budget_limited', False)
    if marker == 'BODY_TOO_LARGE':
        if (sample.get('outcome') not in (None, 'response_limit')
                or sample.get('reference_length') not in (None, 'longer')
                or limited != (size < cap)):
            return None
        stage, code = 'target', marker
        kind = 'run_budget' if limited else 'body_limit'
    else:
        if (type(marker) is not str or marker not in _INTERRUPTED or limited or size >= cap
                or sample.get('outcome') not in (None, 'other', 'transport_error')
                or sample.get('reference_length') is not None):
            return None
        stage, code = _INTERRUPTED[marker]
        kind = 'interrupted'
    if (any(sample.get(k) not in (None, stage) for k in ('stage', 'error_stage'))
            or any(sample.get(k) not in (None, code) for k in ('code', 'error_code'))):
        return None
    return kind


def _summary_matches(item, samples, cap):
    last = samples[-1]  # plan_outcome_of records the last failure.
    outcomes = {}
    for sample in samples:
        outcome = sample.get('outcome')
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
    counts = dict(attempts=len(samples), http_responses=len(samples), successes=0,
                  bytes=sum(s['bytes'] for s in samples), body_limit=cap)
    return (item.get('ok', False) is False and item.get('skipped', False) is False
            and type(item.get('status', 200)) is int and item.get('status', 200) == 200
            and item.get('proxy_status') is None
            and item.get('socks5_rep') is None and item.get('tls_verified', True) is True
            and type(item.get('reliability', 0)) in (float, int) and item.get('reliability', 0) == 0
            and all(type(item.get(k, v)) is int and item.get(k, v) == v for k, v in counts.items())
            and item.get('outcomes', outcomes) == outcomes
            and all(type(n) is int for n in item.get('outcomes', outcomes).values())
            and item.get('outcome') in (None, last.get('outcome'))
            and all(item.get(k) in (None, last.get('error_stage')) for k in ('stage', 'error_stage'))
            and item.get('error') in (None, last.get('error'))
            and all(item.get(k) in (None, last.get('error_code') or last.get('error'))
                    for k in ('code', 'error_code')))


def review(row, config, report, *, engine=False):
    """Use the verifier contract only for the engine's own pinned observations."""
    if not report['complete'] or row.get('aborted', False) is not False:
        return _unknown('incomplete')
    target = report['target']
    profile = config['targets'][target]
    samples = [s for s in row['samples'] if isinstance(s, dict) and s.get('target') == target]
    if (len(samples) != report['observed'] or type(row.get('requests', 0)) is not int
            or row.get('requests', len(row['samples'])) != len(row['samples'])):
        return _unknown('incomplete')
    if (profile.get('method', 'GET') != 'GET'
            or any(s.get('method', 'GET') != 'GET' or not target_response(s) for s in samples)):
        return _unknown('not_target_get')
    if report['finding'] in ('http_502', 'http_503', 'http_504'):
        if (report['attribution'] == 'target'
                and all(s.get('status') in (502, 503, 504) for s in samples)):
            return dict(finding='service_response', reason=report['finding'])
        return _unknown('unconfirmed_response')
    if (200 not in profile.get('statuses', range(200, 300))
            or any(s['ok'] or s.get('status') != 200 for s in samples)):
        return _unknown('no_failed_body_series')
    global_cap = config.get('max_bytes')
    target_cap = profile.get('max_body_bytes', global_cap)
    if any(type(n) is not int or not 0 < n < 2**53 for n in (global_cap, target_cap)):
        return _unknown('missing_limit')
    cap = min(global_cap, target_cap)
    kinds = {_body_failure(s, cap) for s in samples}
    if len(kinds) != 1 or None in kinds:
        return _unknown('inconsistent_or_unsupported')
    recorded = row.get('probe_targets')
    if recorded is not None:
        if (type(recorded) is not list or target >= len(recorded) or type(recorded[target]) is not dict
                or recorded[target].get('url') != profile['url']
                or not _summary_matches(recorded[target], samples, cap)):
            return _unknown('summary_conflict')
    kind = kinds.pop()
    if kind != 'interrupted':
        return dict(finding='client_limit', reason=kind, limit_bytes=cap)
    if (row.get('budget_limited', False) is not False
            or recorded and recorded[target].get('budget_limited', False) is not False):
        return _unknown('inconsistent_or_unsupported')
    if len(samples) < 2:
        return _unknown('insufficient_attempts')
    if (urlsplit(profile['url']).scheme != 'https'
            or any(s.get('tls_verified', engine) is not True for s in samples)
            or any(item.get('tls_verified', True) is not True for item in (row, config, profile))):
        return _unknown('unverified_response')
    sizes = {s['bytes'] for s in samples}
    if len(sizes) != 1:
        # A single series still requires exact agreement. Only a batch can
        # compare the full range of verified read errors across hosts.
        return dict(_unknown('different_lengths'), min_bytes=min(sizes), max_bytes=max(sizes), limit_bytes=cap)
    return dict(finding='repeated_interruption', received_bytes=samples[0]['bytes'], limit_bytes=cap,
                verification='recorded' if all('tls_verified' in s for s in samples) else 'engine_policy')
