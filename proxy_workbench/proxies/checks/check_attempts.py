"""Validate saved check records and reconstruct their attempts offline.

Result rows, plans and direct-test summaries may contain different levels of
detail. Keep their validation, timing attribution and stage classification
together so attempt summaries and whole-check explanations agree.
"""
from __future__ import annotations

import re

from proxy_workbench.base import diagnostics
from . import probes, wire_report

VERDICTS = ('positive', 'negative', 'undetermined')
OWNERS = ('proxy', 'network', 'site', 'proxy_or_site', 'local', 'unknown')
STAGES = ('dns', 'connect', 'handshake', 'tls', 'response', 'transfer', 'checks')
STAGE_STATES = ('passed', 'failed', 'stopped', 'skipped', 'not_reached', 'unknown')
ATTEMPT_KINDS = ('passed', 'proxy_auth', 'proxy_rejected', 'rate_limit', 'target_unavailable',
                 'latency', 'blocked', 'budget', 'size_rule', 'format', 'http_status', 'incomplete',
                 'device_network', 'dns', 'tcp', 'handshake', 'protocol', 'tls', 'timeout', 'other')

_PROXY_SCHEMES = frozenset({'http', 'https', 'socks4', 'socks5', 'socks5h'})
_TARGET_SCHEMES = frozenset({'http', 'https'})
# gateway.open_tunnel emits a decimal REP after validating the reply header.
# Only standard refusal codes are meaningful here. Never parse an error description.
_SOCKS_REPLIES = {
    'SOCKS5_REJECTED_1': ('общая ошибка SOCKS', 'general SOCKS failure'),
    'SOCKS5_REJECTED_2': ('запрещено правилами', 'connection denied by rules'),
    'SOCKS5_REJECTED_3': ('сеть недоступна', 'network unreachable'),
    'SOCKS5_REJECTED_4': ('узел недоступен', 'host unreachable'),
    'SOCKS5_REJECTED_5': ('соединение отклонено', 'connection refused'),
    'SOCKS5_REJECTED_6': ('истёк TTL', 'TTL expired'),
    'SOCKS5_REJECTED_7': ('команда не поддерживается', 'command unsupported'),
    'SOCKS5_REJECTED_8': ('тип адреса не поддерживается', 'address type unsupported'),
}
_TUNNEL_CODES = frozenset({*_SOCKS_REPLIES, 'SOCKS5_AUTH', 'SOCKS5_BAD_REPLY', 'CONNECT_REFUSED'})
# Engine values that are not in the diagnostics catalogue but are written today.
_ENGINE_VALUES = frozenset({
    'ReadError', 'WriteError', 'CloseError', 'DecodingError', 'REFERENCE_UNVERIFIED', 'E_PROBE_CONNECT', 'E_CONFIRMATION_FAILED',
    'E_CONFIRMATION_REQUIRED', 'E_STATE_LATENCY', 'E_TARGET_LATENCY_EXCEEDED',
    'LOCAL_NETWORK_UNAVAILABLE', 'NetworkError', 'TransportError', 'ConnectionError',
})
_HTTP_CODE = re.compile(r'HTTP_[1-5][0-9]{2}')
_UNAVAILABLE_CODES = {502: 'HTTP_502', 503: 'HTTP_503', 504: 'HTTP_504'}
_ASSERTION_CODES = frozenset({'CONTENT_MISMATCH', 'HASH_MISMATCH', 'CONTENT_TYPE', 'JSON_ASSERT',
                              'BODY_TOO_SMALL', 'REDIRECT_LOOP', 'REDIRECT_TOO_MANY'})
_LATENCY_CODES = frozenset({'E_TARGET_LATENCY_EXCEEDED', 'E_STATE_LATENCY'})
_BUDGET_CODES = frozenset({'E_LIMIT_BUDGET', 'BUDGET_EXHAUSTED'})
_NETWORK_CODES = frozenset({'DEVICE_NETWORK_DOWN', 'LOCAL_NETWORK_UNAVAILABLE'})
# Recorded engine stage -> stage of this walkthrough.
# Probe-module codes folded onto the catalogue entry that explains them.
_HELP_ALIASES = {'CONNECT_TIMEOUT': 'TCP_TIMEOUT', 'HANDSHAKE_TIMEOUT': 'HANDSHAKE_ERROR',
                 'HANDSHAKE_PROTOCOL': 'HANDSHAKE_ERROR', 'READ_TIMEOUT': 'TIMEOUT',
                 'WHOLE_PROBE_TIMEOUT': 'TIMEOUT'}
# Values that name the proxy's own handshake, unlike a generic protocol error.
_PROXY_HANDSHAKE = frozenset({'ProxyError', 'HANDSHAKE_ERROR', 'HANDSHAKE_PROTOCOL', 'HANDSHAKE_TIMEOUT',
                              'AUTH_FAILED'})
_STAGE_MAP = {'dns': 'dns', 'tcp': 'connect', 'device_network': 'connect', 'handshake': 'handshake',
              'auth': 'handshake', 'tls': 'tls', 'target': 'response', 'rate_limit': 'response',
              'assertion': 'checks', 'assert': 'checks'}


class ReportFormatError(ValueError):
    """The input is not a saved single-check report. ``code`` is stable."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


# --- sanitising: only fixed tokens and bounded numbers pass ------------------

def _known_codes():
    return (set(diagnostics.CODES) | set(diagnostics.EXCEPTION_CODES)
            | set(probes.MEASUREMENT_CODES) | _ENGINE_VALUES | _TUNNEL_CODES)


def _safe_code(value, known):
    if not isinstance(value, str):
        return None
    if value in known or _HTTP_CODE.fullmatch(value):
        return value
    return None


def _status(value):
    return value if type(value) is int and 100 <= value <= 599 else None


def _ms(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not 0 <= value <= 10_000_000:
        return None
    return round(float(value), 2)


def _count(value):
    return value if type(value) is int and 0 <= value <= 1 << 53 else None


def _scheme(url, allowed):
    if not isinstance(url, str) or '://' not in url[:16]:
        return None
    scheme = url.partition('://')[0].lower()
    return scheme if scheme in allowed else None


# --- saved report formats -----------------------------------------------------

def _direct_plan(data):
    """Accept only a completed single-endpoint test --json envelope, never a filtered batch."""
    items = data.get('items')
    if (not isinstance(items, list) or len(items) != 1 or _count(data.get('unique')) != 1
            or _count(data.get('checked')) != 1 or _count(data.get('pending')) != 0):
        raise ReportFormatError('not_single_check')
    item = items[0]
    if (not isinstance(item, dict) or type(item.get('ok')) is not bool
            or item.get('state') != ('passed' if item['ok'] else 'failed')
            or not isinstance(item.get('proxy'), str) or not isinstance(item.get('targets'), list)):
        raise ReportFormatError('unsupported_format')
    targets = []
    summaries = item['targets']
    if any(not isinstance(t, dict) or _count(t.get('index')) is None for t in summaries):
        raise ReportFormatError('invalid_target')
    for index, target in enumerate(sorted(summaries, key=lambda t: t['index'])):
        if (type(target.get('ok')) is not bool or target['index'] != index
                or _count(target.get('attempts')) is None):
            raise ReportFormatError('invalid_target')
        # Direct test provides no target URL, scheme or per-stage timings.
        targets.append({k: target[k] for k in ('ok', 'attempts', 'successes', 'status', 'code', 'stage',
                                               'bytes', 'total_ms', 'proxy_status', 'socks5_rep') if k in target})
    plan = dict(endpoint=item['proxy'], ok=item['ok'], targets=targets)
    if 'attempt_details' in item:
        details = item['attempt_details']
        if not isinstance(details, list):
            raise ReportFormatError('invalid_samples')
        seen = set()
        totals = [0] * len(targets)
        passed = [0] * len(targets)
        for sample in details:
            if not isinstance(sample, dict) or type(sample.get('ok')) is not bool:
                raise ReportFormatError('invalid_sample')
            index, number = _count(sample.get('target')), _count(sample.get('attempt'))
            if (index is None or index >= len(targets) or not number or number > targets[index]['attempts']
                    or (index, number) in seen):
                raise ReportFormatError('invalid_sample')
            seen.add((index, number))
            totals[index] += 1
            passed[index] += int(sample['ok'])
        for index, target in enumerate(targets):
            omitted = target['attempts'] - totals[index]
            successes = _count(target.get('successes'))
            if (('successes' in target and (successes is None or not passed[index] <= successes <= passed[index] + omitted))
                    or (target['ok'] and (successes == 0 or not (passed[index] or omitted)))):
                raise ReportFormatError('invalid_target')
        plan['direct_samples'] = details
    return plan


def _detect(data):
    if isinstance(data.get('endpoint'), str) and isinstance(data.get('targets'), list) and 'evidence' in data:
        for item in data['targets']:
            if not isinstance(item, dict) or not isinstance(item.get('ok'), bool):
                raise ReportFormatError('invalid_target')
        if not isinstance(data.get('ok'), bool):
            raise ReportFormatError('invalid_verdict')
        return 'plan_outcome'
    if 'samples' in data or 'probe_targets' in data or (
            isinstance(data.get('proxy'), str) and ('checked_at' in data or 'error' in data)):
        samples = data.get('samples', [])
        if not isinstance(samples, list):
            raise ReportFormatError('invalid_samples')
        for item in samples:
            if not isinstance(item, dict) or not isinstance(item.get('ok'), bool):
                raise ReportFormatError('invalid_sample')
        targets = data.get('probe_targets', [])
        if not isinstance(targets, list) or any(not isinstance(item, dict) for item in targets):
            raise ReportFormatError('invalid_target')
        return 'result_row'
    if 'items' in data and 'unique' in data:
        _direct_plan(data)
        return 'direct_test'
    raise ReportFormatError('unsupported_format')


# --- one attempt -------------------------------------------------------------

def _origin(target_scheme):
    """Only a response inside a verified TLS tunnel is known to come from the site."""
    return 'site' if target_scheme == 'https' else 'proxy_or_site'


def _accepted_connect(proxy_status):
    return proxy_status is not None and 200 <= proxy_status < 300


def _decode_failed(sample):
    return (sample.get('error') == 'DecodingError'
            and sample.get('error_code') in (None, 'DecodingError', 'UNKNOWN_FAILURE')
            and sample.get('error_stage') in (None, 'target')
            and sample.get('outcome') in (None, 'other'))


def _classify(sample, target_scheme, known):
    """Return (kind, failing stage, owner, verdict, help code) from recorded facts only."""
    status, proxy_status = _status(sample.get('status')), _status(sample.get('proxy_status'))
    error = _safe_code(sample.get('error'), known)
    code = _safe_code(sample.get('error_code'), known) or error
    outcome = sample.get('outcome') if isinstance(sample.get('outcome'), str) else None
    recorded = sample.get('error_stage') if isinstance(sample.get('error_stage'), str) else None
    origin = _origin(target_scheme) if status is not None else 'unknown'
    if sample.get('ok') is True:
        return 'passed', None, None, 'positive', None
    if code in _TUNNEL_CODES:
        return 'protocol', 'handshake', 'unknown', 'undetermined', None
    if proxy_status == 407 or status == 407 or error == 'HTTP_407' or outcome == 'proxy_auth':
        return 'proxy_auth', 'handshake', 'proxy', 'negative', 'AUTH_FAILED'
    if proxy_status == 429:
        return 'rate_limit', 'handshake', 'proxy', 'undetermined', 'HTTP_429'
    if proxy_status in _UNAVAILABLE_CODES:
        return 'proxy_rejected', 'handshake', 'proxy', 'undetermined', _UNAVAILABLE_CODES[proxy_status]
    if proxy_status is not None and not _accepted_connect(proxy_status):
        # The proxy refused the tunnel. Its reason text is not stored, so the
        # cause may be the proxy itself or a site it could not reach.
        return 'proxy_rejected', 'handshake', 'proxy_or_site', 'undetermined', f'HTTP_{proxy_status}'
    if status == 429 or error == 'HTTP_429' or outcome == 'rate_limit':
        return 'rate_limit', 'response', origin, 'undetermined', 'RATE_LIMITED'
    if code in _LATENCY_CODES or error in _LATENCY_CODES:
        return 'latency', 'checks', 'proxy_or_site', 'negative', None
    if outcome == 'verification_required':
        return 'blocked', 'checks', origin, 'negative', None
    if status == 403 or outcome == 'forbidden':
        return 'blocked', 'response', origin, 'negative', 'HTTP_403'
    if error == 'BODY_TOO_LARGE' or code == 'BODY_TOO_LARGE':
        if sample.get('budget_limited') is True:
            return 'budget', 'transfer', 'local', 'undetermined', 'E_LIMIT_BUDGET'
        return 'size_rule', 'checks', origin, 'negative', 'BODY_TOO_LARGE'
    if code == 'REFERENCE_UNVERIFIED':
        # The client could not establish a comparable body. Even a recorded
        # HTTP 200 does not establish a complete transfer or a difference.
        return 'other', None, 'unknown', 'undetermined', None
    if (code in _ASSERTION_CODES or error in _ASSERTION_CODES or recorded in ('assertion', 'assert')
            or outcome in ('assertion', 'hash_mismatch')):
        return 'format', 'checks', origin, 'negative', code if code in diagnostics.CODES else 'CONTENT_MISMATCH'
    # A status accepted by the profile may precede a failed body check or a
    # broken transfer. Only a consistent HTTP rejection explains this stage.
    refusal = _UNAVAILABLE_CODES.get(status)
    if sample.get('status') is None:
        refusal = next((value for value in (error, code) if value in _UNAVAILABLE_CODES.values()), None)
    if refusal:
        if (sample.get('error_stage') in (None, 'target') and sample.get('outcome') in (None, 'http_5xx')
                and all(sample.get(key) in (None, '', refusal, 'HTTP_5XX', 'TARGET_UNAVAILABLE')
                        for key in ('error', 'error_code'))):
            return 'target_unavailable', 'response', origin, 'undetermined', refusal
        if any(value and _HTTP_CODE.fullmatch(value) for value in (error, code)):
            return 'other', None, 'unknown', 'undetermined', None
    if status is not None and error and _HTTP_CODE.fullmatch(error):
        return 'http_status', 'response', origin, 'negative', error
    if status is not None and _decode_failed(sample):
        return 'incomplete', 'transfer', 'unknown', 'undetermined', None
    if status is not None:
        # A reset, a timeout or a protocol error after a valid status line.
        return 'incomplete', 'transfer', 'unknown', 'undetermined', 'CONTENT_TRUNCATED'
    if code in ('TARGET_UNAVAILABLE', 'TARGET_OUTAGE'):
        return 'target_unavailable', None, 'unknown', 'undetermined', None
    if code in _BUDGET_CODES or recorded == 'budget':
        return 'budget', None, 'local', 'undetermined', 'E_LIMIT_BUDGET'
    if code in _NETWORK_CODES or recorded == 'device_network':
        return 'device_network', 'connect', 'network', 'undetermined', 'DEVICE_NETWORK_DOWN'
    stage, mapped = diagnostics.classification(_HELP_ALIASES.get(code, code)) if code else ('', '')
    stage = recorded or stage
    if mapped not in diagnostics.CODES or mapped == 'UNKNOWN_FAILURE':
        mapped = ''
    if stage == 'dns' or mapped in ('DNS_ERROR', 'DNS_TIMEOUT', 'DEVICE_DNS_FAILURE'):
        help_code = mapped if mapped in ('DNS_TIMEOUT', 'DEVICE_DNS_FAILURE') else 'DNS_ERROR'
        return 'dns', 'dns', 'network', 'undetermined', help_code
    if stage == 'tcp':
        return 'tcp', 'connect', 'proxy', 'negative', mapped or 'UNREACHABLE'
    if stage in ('handshake', 'auth'):
        if error in _PROXY_HANDSHAKE or code in _PROXY_HANDSHAKE:
            return 'handshake', 'handshake', 'proxy', 'negative', mapped or 'HANDSHAKE_ERROR'
        return 'protocol', 'handshake', 'unknown', 'undetermined', None
    if stage == 'tls':
        if mapped == 'TLS_CERT_INVALID':
            return 'tls', 'tls', 'proxy_or_site', 'undetermined', mapped
        return 'tls', 'tls', 'unknown', 'undetermined', 'TLS_ERROR'
    if mapped == 'TIMEOUT':
        return 'timeout', 'response', 'proxy_or_site', 'undetermined', 'TIMEOUT'
    return 'other', _STAGE_MAP.get(stage), 'unknown', 'undetermined', None


def _stages(kind, failed_at, target_scheme, code, timings, *, proxy_scheme=None, proxy_status=None):
    """Every stage before the failing one is implied by the protocol order."""
    total, ttfb, transfer = timings.get('total_ms'), timings.get('ttfb_ms'), timings.get('transfer_ms')
    connect, handshake = timings.get('connect_ms'), timings.get('handshake_ms')
    # The built-in transport stamps one moment into connect, handshake and
    # first byte. Show earlier marks only when they are distinct measurements.
    distinct = ttfb is not None and connect is not None and handshake is not None and connect <= handshake < ttfb
    elapsed = {'connect': connect if distinct else None, 'handshake': handshake if distinct else None,
               'response': ttfb}
    durations = {'transfer': transfer}
    if distinct:
        durations.update(connect=connect, handshake=round(handshake - connect, 2))
    if kind == 'passed':
        order = {name: 'passed' for name in STAGES}
    elif failed_at is None:
        order = {name: 'unknown' for name in STAGES}
    else:
        last = STAGES.index(failed_at)
        order = {}
        for index, name in enumerate(STAGES):
            if index < last:
                order[name] = 'passed'
            elif index == last:
                order[name] = 'stopped' if kind == 'budget' else 'failed'
            else:
                order[name] = 'not_reached'
        if kind == 'tls' and not _accepted_connect(proxy_status):
            # TLS to an HTTPS proxy precedes CONNECT. With two TLS hops
            # the saved exception alone cannot locate the failure.
            if proxy_scheme == 'https' and target_scheme == 'http':
                order['handshake'] = 'not_reached'
            elif proxy_scheme in (None, 'https') or target_scheme != 'https':
                order['handshake'] = 'unknown'
        if kind == 'device_network' or (failed_at == 'connect' and code in ('UNREACHABLE', 'ConnectError', 'OSError')):
            # A generic connect error can hide a resolver failure.
            order['dns'] = 'unknown'
    # A TLS failure on an http:// target can only be TLS to an https:// proxy: keep it.
    if order['tls'] in ('passed', 'not_reached'):
        if target_scheme == 'http':
            order['tls'] = 'skipped'
        elif target_scheme is None and order['tls'] == 'passed':
            order['tls'] = 'unknown'
    result = []
    for name in STAGES:
        measured = order[name] in ('passed', 'failed', 'stopped')
        stage = {'stage': name, 'status': order[name],
                 'elapsed_ms': elapsed.get(name) if measured else None,
                 'duration_ms': durations.get(name) if measured else None}
        if order[name] in ('failed', 'stopped') and stage['elapsed_ms'] is None:
            stage['elapsed_ms'] = total
        result.append(stage)
    if kind == 'passed' and total is not None:
        result[-1]['elapsed_ms'] = total
    return result


def _legacy_gateway_hash_error(sample):
    """A legacy assertion identifies the failed rule, without a verified digest outcome."""
    codes = [sample[k] for k in ('error', 'error_code', 'code') if sample.get(k) is not None]
    return (_status(sample.get('status')) in _UNAVAILABLE_CODES and sample.get('ok') is False
            and sample.get('outcome') is None and sample.get('error_stage') in (None, 'assertion', 'assert')
            and bool(codes) and all(code == 'HASH_MISMATCH' for code in codes)
            and sample.get('reference', 'mismatch') == 'mismatch'
            and 'reference_length' not in sample and 'exact_length' not in sample
            and sample.get('budget_limited', False) is False)


def _has_conflicting_markers(raw, entry, proxy_scheme):
    if any(raw.get(k) is not None and _status(raw[k]) is None for k in ('status', 'proxy_status')):
        return True
    if entry['proxy_status'] is not None and proxy_scheme in ('socks5', 'socks5h', 'socks4'):
        return True
    wire = entry.get('wire', {})
    if wire:
        if wire.get('conflict'):
            return True
        early_failures = ('dns', 'tcp', 'device_network')
        if raw.get('error_stage') in early_failures or entry['kind'] in early_failures:
            return True
        if 'status' in wire and raw.get('proxy_status') not in (None, wire['status']):
            return True
        if 'reply' in wire:
            rep = wire['reply'][1]
            if (raw.get('socks5_rep') not in (None, rep)
                    or (entry['code'] in _SOCKS_REPLIES and rep != int(entry['code'][-1]))
                    or (rep and (raw.get('ok') or entry['status'] is not None or raw.get('method')))
                    or raw.get('outcome') == 'proxy_auth'):
                return True
        if 'selection' in wire and wire['selection'][1] not in wire['hello'][2:]:
            if raw.get('ok') or entry['status'] is not None or raw.get('method') or 'socks5_rep' in raw:
                return True
    if 'socks5_rep' in raw:
        rep = raw['socks5_rep']
        if (type(rep) is not int or not 1 <= rep <= 8 or proxy_scheme not in ('socks5', 'socks5h')
                or raw.get('ok') is not False or entry['status'] is not None or entry['proxy_status'] is not None
                or raw.get('error_stage') != 'handshake' or raw.get('outcome') not in (None, 'transport_error')
                or raw.get('error') not in ('ProxyError', 'HANDSHAKE_ERROR')
                or raw.get('error_code') not in (None, 'HANDSHAKE_ERROR') or raw.get('code') is not None):
            return True
    for field in ('error', 'error_code'):
        code = raw.get(field)
        if not isinstance(code, str) or code not in _TUNNEL_CODES:
            continue
        schemes = ('http', 'https') if code == 'CONNECT_REFUSED' else ('socks5', 'socks5h')
        stages = (None, 'handshake', 'auth') if code == 'SOCKS5_AUTH' else (None, 'handshake')
        if (proxy_scheme not in schemes or entry['status'] is not None or entry['proxy_status'] is not None
                or raw.get('error_stage') not in stages
                or raw.get('outcome') not in (None, 'transport_error', 'proxy_rejected', 'other')
                or any(raw.get(k) not in (None, '', code, 'UpstreamError') for k in ('error', 'error_code', 'code'))):
            return True
    # A successful CONNECT and an HTTP reply inside the tunnel belong
    # to different stages. Require corroboration from the same attempt.
    accepted = _accepted_connect(entry['proxy_status'])
    if accepted:
        if (proxy_scheme not in ('http', 'https') or entry['target_scheme'] != 'https'
                or raw.get('outcome') in ('proxy_rejected', 'proxy_auth')
                or raw.get('error_stage') in ('dns', 'tcp', 'device_network', 'auth', 'handshake')
                or entry['status'] == 407 or entry['kind'] == 'proxy_auth'
                or (entry['status'] is not None and raw.get('error_stage') == 'tls')
                or (entry['status'] is None and entry['kind'] != 'tls' and 'status' not in wire)):
            return True
    if (entry['proxy_status'] is not None and not accepted
            and (raw.get('ok') is True or raw.get('headers_sent') is True)):
        return True
    if raw.get('ok') is True and raw.get('outcome') not in (None, 'passed'):
        return True
    if raw.get('ok') is False and raw.get('outcome') == 'passed':
        return True
    if raw.get('ok') is True and any(raw.get(k) not in (None, '') for k in ('error', 'error_code', 'code')):
        return True
    if not accepted and entry['status'] is not None and entry['proxy_status'] is not None:
        return True
    http_codes = set()
    if entry['status'] is not None:
        http_codes.add(entry['status'])
    if entry['proxy_status'] is not None and not accepted:
        http_codes.add(entry['proxy_status'])
    for field in ('error', 'error_code', 'code'):
        val = raw.get(field)
        if isinstance(val, str) and _HTTP_CODE.fullmatch(val):
            http_codes.add(int(val[5:]))
    if len(http_codes) > 1:
        return True
    if 'reference_status' in raw:
        # Private GET comparison is independent of the site's text rule,
        # and has a different contract from the public digest rule.
        state = raw['reference_status']
        if state not in ('matched', 'changed', 'unverified') or entry.get('integrity') is not None:
            return True
        if state != 'unverified':
            codes = [raw[k] for k in ('error', 'error_code', 'code') if raw.get(k) is not None]
            text_rule = (not raw['ok'] and codes and all(c == 'CONTENT_MISMATCH' for c in codes)
                         and raw.get('outcome') in (None, 'assertion'))
            if (entry['status'] != 200 or raw.get('budget_limited', False) is not False
                    or raw.get('error_stage') not in (None, 'assertion', 'assert')
                    or not (raw['ok'] or text_rule)):
                return True
    if entry.get('integrity') == 'unverified' and not _legacy_gateway_hash_error(raw):
        # A claimed match, mismatch or direction rejected by _integrity
        # conflicts with the other marks. A plain unverified result need not.
        if ('reference_length' in raw or ('reference' in raw and 'exact_length' in raw)
                or any(raw[k] != 'unverified' for k in ('reference', 'exact_length') if k in raw)
                or raw.get('outcome') == 'hash_mismatch' or entry.get('code') == 'HASH_MISMATCH'):
            return True
    return False


def _attempt(sample, index, target_scheme, known, timings, proxy_scheme):
    kind, failed_at, owner, verdict, help_code = _classify(sample, target_scheme, known)
    code = _safe_code(sample.get('error_code'), known) or _safe_code(sample.get('error'), known)
    if kind == 'incomplete' and _decode_failed(sample):
        code = 'DecodingError'
    elif kind == 'incomplete' and sample.get('error') == 'ReadError' and code == 'UNKNOWN_FAILURE':
        code = 'ReadError'
    if kind == 'target_unavailable' and help_code:
        code = help_code
    recognized = all(sample.get(key) in (None, '') or _safe_code(sample[key], known) is not None
                     for key in ('error', 'error_code'))
    entry = {
        'index': index,
        'target': _count(sample.get('target')),
        'attempt': _count(sample.get('attempt')),
        'target_scheme': target_scheme,
        'result': 'passed' if sample.get('ok') is True else 'failed',
        'kind': kind, 'verdict': verdict, 'owner': owner,
        'code': code, 'help_code': help_code, 'code_recognized': recognized,
        'status': _status(sample.get('status')), 'proxy_status': _status(sample.get('proxy_status')),
        'total_ms': timings.get('total_ms'), 'bytes': _count(sample.get('bytes')),
    }
    if wire := wire_report.clean(sample.get('wire'), proxy_scheme, target_scheme):
        entry['wire'] = wire
        # A separate observation does not alter the engine's proxy_status,
        # which admission and retry logic reserve for tunnel refusals.
        if 'status' in wire:
            entry['proxy_status'] = wire['status']
            if wire['status'] >= 300 and not sample['ok']:
                kind, failed_at, owner, verdict, help_code = _classify(
                    dict(sample, proxy_status=wire['status']), target_scheme, known)
                entry.update(kind=kind, owner=owner, verdict=verdict, help_code=help_code)
    integrity = _integrity(sample)
    if code == 'REFERENCE_UNVERIFIED' and integrity is None:
        integrity = 'unverified'
    if integrity is not None:
        entry['integrity'] = integrity
    if _has_conflicting_markers(sample, entry, proxy_scheme):
        if 'wire' in entry:
            entry['wire'] = {'conflict': True}
            entry['proxy_status'] = None
        entry.update(kind='other', owner='unknown', verdict='undetermined', help_code=None)
        if integrity is not None:
            entry['integrity'] = 'unverified'
        entry['stages'] = _stages('other', None, None, None, {})
    else:
        if (sample.get('headers_sent') is True and sample.get('method') in probes.METHODS
                and failed_at not in ('dns', 'connect', 'handshake', 'tls')):
            entry['sent_method'] = sample['method']
        if 'socks5_rep' in sample:
            # Preserve the engine's original error and outcome in the input.
            # The walkthrough can interpret this additional refusal marker.
            kind = 'protocol'
            entry.update(kind=kind, code=f"SOCKS5_REJECTED_{sample['socks5_rep']}", owner='unknown',
                         verdict='undetermined', help_code=None)
        if code == 'REFERENCE_UNVERIFIED' and entry['status'] is not None and kind == 'other':
            failed_at = 'transfer'
        wire = entry.get('wire', {})
        # The engine uses "target" as a fallback even for failures before
        # any HTTP request. A partial CONNECT or SOCKS exchange establishes
        # TCP, but cannot prove tunnel success or locate a read deadline.
        if (failed_at == 'response' and entry['status'] is None and 'sent_method' not in entry
                and (kind == 'other' or (wire and kind in ('timeout', 'target_unavailable', 'rate_limit')))):
            failed_at = None
            if kind == 'timeout':
                entry.update(owner='unknown', help_code=None)
        entry['stages'] = _stages(kind, failed_at, target_scheme, code, timings,
                                  proxy_scheme=proxy_scheme, proxy_status=entry['proxy_status'])
        if wire and failed_at is None and kind != 'passed':
            for stage in entry['stages'][:2]:
                stage['status'] = 'passed'
        if 'status' in wire or 'reply' in wire:
            handshake = next(s for s in entry['stages'] if s['stage'] == 'handshake')
            if handshake['status'] == 'unknown':
                refused = wire.get('status', 200) >= 300 or ('reply' in wire and wire['reply'][1])
                handshake['status'] = 'failed' if refused else 'passed'
        if code == 'REFERENCE_UNVERIFIED' and kind == 'other':
            # Receipt of a status proves neither body completion nor a failed read.
            for stage in entry['stages'][-2:]:
                stage.update(status='unknown', elapsed_ms=None, duration_ms=None)
    return entry


# --- whole check -------------------------------------------------------------

def _integrity(sample):
    """Use only the selected attempt's comparison, never a body cap or aggregate."""
    digest = sample.get('reference')
    direction = sample.get('reference_length')
    length = sample.get('exact_length')
    codes = [sample[k] for k in ('error', 'error_code', 'code') if sample.get(k) is not None]
    mismatch = 'HASH_MISMATCH' in codes or sample.get('outcome') == 'hash_mismatch'
    if not mismatch and not any(k in sample for k in ('reference', 'reference_length', 'exact_length')):
        return None
    status = _status(sample.get('status'))
    if ((sample.get('proxy_status') is not None and not _accepted_connect(_status(sample['proxy_status'])))
            or sample.get('budget_limited', False) is not False
            or (sample.get('status') is not None and status is None)
            or status in (407, 429)
            or any(not isinstance(code, str) or code != codes[0] for code in codes)):
        return 'unverified'
    ok, outcome = sample['ok'], sample.get('outcome')
    # A gateway response may be allowed by the profile. Require a completed
    # comparison outcome before using a failed attempt as digest evidence.
    if status in _UNAVAILABLE_CODES and not ok and (
            outcome not in ('assertion', 'hash_mismatch')
            or sample.get('error_stage') not in (None, 'assertion', 'assert')):
        return 'unverified'
    code = codes[0] if codes else None
    if 'exact_length' in sample:
        if 'reference' in sample or 'reference_length' in sample or status != 200:
            return 'unverified'
        if length == 'matched' and ok and not codes and outcome in (None, 'passed'):
            return 'length_matched'
        direction = length
    elif 'reference_length' in sample:
        if digest != 'unverified' or status != 200:
            return 'unverified'
    elif digest == 'matched':
        # A JSON assertion can fail after the fingerprint has matched.
        if ((ok and not codes and outcome in (None, 'passed'))
                or (not ok and code == 'JSON_ASSERT' and outcome in (None, 'assertion'))):
            return 'matched'
    elif digest == 'mismatch' or (mismatch and 'reference' not in sample):
        if not ok and code in (None, 'HASH_MISMATCH') and outcome in (None, 'hash_mismatch'):
            return 'hash_mismatch'
    if not ok and direction == 'longer' and code == 'BODY_TOO_LARGE' and outcome in (None, 'response_limit'):
        return 'longer'
    if not ok and direction == 'shorter' and code == 'BODY_TOO_SMALL' and outcome in (None, 'assertion'):
        return 'shorter'
    return 'unverified'


def _target_timings(details, total, single):
    timings = {'total_ms': total}
    if not single or not isinstance(details, dict):
        return timings
    marks = {k: _ms(details.get(k)) for k in ('connect_ms', 'handshake_ms', 'ttfb_ms', 'transfer_ms')}
    elapsed = [marks[k] for k in ('connect_ms', 'handshake_ms', 'ttfb_ms') if marks[k] is not None]
    # Values are rounded individually to hundredths of a millisecond.
    if elapsed != sorted(elapsed) or (total is not None and
            ((elapsed and elapsed[-1] > total) or
             (marks['ttfb_ms'] or 0) + (marks['transfer_ms'] or 0) > total + 0.011)):
        timings['invalid_timing'] = True
    else:
        timings.update(marks)
    return timings


def _row_attempt(sample, number, targets, single, known, proxy_scheme):
    target = sample.get('target')
    details = targets[target] if type(target) is int and 0 <= target < len(targets) else None
    scheme = _scheme(details.get('url'), _TARGET_SCHEMES) if isinstance(details, dict) else None
    timings = _target_timings(details, _ms(sample.get('ms')), single)
    return _attempt(sample, number, scheme, known, timings, proxy_scheme)


def _row_inputs(row):
    targets = row.get('probe_targets') or []
    samples = row.get('samples') or []
    requests = row.get('requests', len(samples))
    complete = type(requests) is int and requests == len(samples)
    per_target = {}
    for sample in samples:
        target = sample.get('target')
        if type(target) is not int or not 0 <= target < len(targets):
            complete = False
        else:
            per_target[target] = per_target.get(target, 0) + 1
    for sample in samples:
        target = sample.get('target')
        details = targets[target] if type(target) is int and 0 <= target < len(targets) else None
        count = details.get('attempts', 1) if details else None
        single = complete and per_target[target] == 1 and type(count) is int and count == 1
        yield sample, details, single


def _row_attempts(row, known):
    targets = row.get('probe_targets') or []
    proxy_scheme = _scheme(row.get('proxy'), _PROXY_SCHEMES)
    return [_row_attempt(sample, number, targets, single, known, proxy_scheme)
            for number, (sample, _, single) in enumerate(_row_inputs(row), 1)]


def attempt_summary(row, number):
    """Project one validated position onto the local UI's fixed vocabulary."""
    samples = row.get('samples')
    if not isinstance(samples, list) or type(number) is not int or not 1 <= number <= len(samples):
        raise ReportFormatError('attempt_out_of_range')
    sample = samples[number - 1]
    if type(sample) is not dict or type(sample.get('ok')) is not bool:
        raise ReportFormatError('invalid_sample')
    target = sample.get('target')
    targets = row.get('probe_targets')
    if type(targets) is not list:
        targets = []
    # Missing or damaged siblings could be other attempts at the same target.
    # Never renumber samples or shift a target into an empty slot.
    requests = row.get('requests', len(samples))
    single = (type(requests) is int and requests == len(samples)
              and all(isinstance(s, dict) and type(s.get('target')) is int and type(s.get('ok')) is bool
                      for s in samples)
              and sum(s['target'] == target for s in samples) == 1)
    if single and 0 <= target < len(targets) and isinstance(targets[target], dict):
        count = targets[target].get('attempts', 1)
        single = type(count) is int and count == 1
    item = _row_attempt(sample, number, targets, single, _known_codes(), _scheme(row.get('proxy'), _PROXY_SCHEMES))
    if (item['kind'] not in ATTEMPT_KINDS or item['verdict'] not in VERDICTS
            or item['owner'] not in (None, *OWNERS)
            or tuple(step['stage'] for step in item['stages']) != STAGES
            or any(step['status'] not in STAGE_STATES for step in item['stages'])):
        raise ReportFormatError('invalid_sample')
    result = {k: item[k] for k in ('verdict', 'owner', 'kind', 'status', 'proxy_status', 'total_ms')}
    if 'integrity' in item:
        result['integrity'] = item['integrity']
    result['stages'] = [{k: step[k] for k in ('stage', 'status', 'elapsed_ms', 'duration_ms')}
                        for step in item['stages']]
    return result


def _plan_inputs(plan, *, direct=False):
    if direct and 'direct_samples' in plan:
        # A retry has only its own total. Aggregate status and timing can refer
        # to a different attempt even when the target ultimately passed.
        for sample in plan['direct_samples']:
            yield sample, plan['targets'][sample['target']], True, {'total_ms': _ms(sample.get('ms'))}
        return
    for index, target in enumerate(plan.get('targets') or ()):
        count = target.get('attempts', 1)
        single = type(count) is int and count == 1
        # A target summary can mix a successful threshold, the last failure
        # and a byte count pooled across retries. It is not a single response.
        sample = dict(ok=target['ok'], target=index)
        if single:
            sample.update(status=target.get('status'), error=target.get('code'),
                          proxy_status=target.get('proxy_status'),
                          error_stage=target.get('stage') if not target['ok'] else None,
                          bytes=target.get('bytes'))
            if 'socks5_rep' in target:
                sample['socks5_rep'] = target['socks5_rep']
        timings = _target_timings(target, _ms(target.get('total_ms')) if single else None, single)
        yield sample, target, single, timings


def _plan_attempts(plan, known, *, direct=False):
    attempts = []
    proxy_scheme = _scheme(plan.get('endpoint'), _PROXY_SCHEMES)
    for number, (sample, target, single, timings) in enumerate(_plan_inputs(plan, direct=direct), 1):
        entry = _attempt(sample, number, _scheme(target.get('url'), _TARGET_SCHEMES), known, timings, proxy_scheme)
        if not single:
            entry['stages'] = _stages('other', None, None, None, {})
        if direct and entry['kind'] == 'timeout' and entry['status'] is None:
            # A read deadline can expire while waiting for CONNECT itself.
            entry['stages'] = _stages('other', None, None, None, {})
            entry.update(owner='unknown', help_code=None)
        entry['attempts_recorded'] = _count(target.get('attempts'))
        attempts.append(entry)
    return attempts


def _no_attempts(data, known):
    """Rows written before any HTTP attempt: prefilter, reputation or a limit."""
    error = (_safe_code(data.get('error_code'), known) or _safe_code(data.get('error'), known)
             or _safe_code(data.get('code'), known))
    if error in ('DNS_ERROR', 'DEVICE_DNS_FAILURE', 'DNS_TIMEOUT'):
        return 'dns', 'network', 'undetermined', error
    if error in ('TARGET_OUTAGE', 'TARGET_UNAVAILABLE'):
        return 'target_unavailable', 'unknown', 'undetermined', None
    if error == 'UNREACHABLE':
        return 'tcp', 'proxy', 'negative', 'UNREACHABLE'
    if data.get('reputation') is not None:
        return 'reputation', 'local', 'undetermined', None
    if error in _BUDGET_CODES:
        return 'budget', 'local', 'undetermined', 'E_LIMIT_BUDGET'
    if error in _NETWORK_CODES:
        return 'device_network', 'network', 'undetermined', 'DEVICE_NETWORK_DOWN'
    return 'no_observation', 'unknown', 'undetermined', None


def _all_attempts(report, source, known):
    if source in ('plan_outcome', 'direct_test'):
        return _plan_attempts(report, known, direct=source == 'direct_test')
    return _row_attempts(report, known)


def _direct_results(report, attempts):
    recorded = {}
    for entry in attempts:
        if 'direct_samples' in report or entry['attempts_recorded'] == 1:
            index = entry['target']
            recorded[index] = recorded.get(index, 0) + 1
    results = []
    for index, target in enumerate(report['targets']):
        count = target['attempts']
        successes = _count(target.get('successes'))
        results.append(dict(target=index, ok=target['ok'] if count else None, attempts=count,
                            successes=successes if successes is not None and successes <= count else None,
                            recorded=recorded.get(index, 0)))
    return results


def _deciding_failures(report, attempts, failed, source):
    if source == 'direct_test' and 'direct_samples' in report:
        # Validated target counts may include unrecorded successful retries.
        return [item for item in failed if not report['targets'][item['target']]['ok']]
    if source != 'result_row':
        return failed
    # A target that met its threshold can still contain negative retries.
    # Require the saved target verdict and a matching set of observations.
    targets = report.get('probe_targets') or []
    totals, successes = {}, {}
    for item in attempts:
        target = item['target']
        totals[target] = totals.get(target, 0) + 1
        if item['verdict'] == 'positive':
            successes[target] = successes.get(target, 0) + 1
    passed = {i for i, t in enumerate(targets)
              if t.get('ok') is True and i in successes
              and _count(t.get('attempts')) == totals[i]
              and _count(t.get('successes', successes[i])) == successes[i]}
    return [item for item in failed if item['target'] not in passed]
