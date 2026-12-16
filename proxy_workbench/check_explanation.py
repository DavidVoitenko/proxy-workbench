"""Offline walkthrough of one saved check of the built-in HTTP client (roadmap N38).

Input: saved engine JSON, including optional structural observations:

* a result row, as stored in ``results.payload`` by ``proxytool.check_proxy``
  (``proxy``, ``samples[]``, ``probe_targets[]``, ``is_working``, ``code``,
  ``stage``, ``error``...), or a JSON array holding exactly one such row;
* a ``probes.PlanOutcome.to_public()`` object (``endpoint``, ``ok``,
  ``evidence``, ``targets[]``), or a completed one-endpoint ``test --json`` report.

Output: ordered stages of every attempt with their status and the durations
that were actually recorded, a verdict (positive, negative or undetermined)
and who the failure belongs to (proxy, network, site). Nothing is measured
again and no socket is opened.

Privacy: only fixed tokens, numbers and translated text leave this module.
The proxy address, target URLs, target names, headers, bodies, ``detail``
strings, reputation records and credentials are never copied to the output;
only the proxy scheme and the target scheme are derived from them.

Integration interface:
    explain(report, *, lang=None, attempt=None, include_evidence=False) -> dict
    render(explanation, lang=None) -> str                 # plain text for a terminal
    render_html(report, *, lang=None, attempt=None, include_evidence=False) -> str
    compare(before, after, *, lang=None, attempt=None, include_evidence=False) -> dict
    render_comparison(comparison, lang=None) -> str
    render_comparison_html(before, after, *, lang=None, attempt=None, include_evidence=False) -> str
    load_report(path) -> dict                             # raises ReportFormatError
    main(argv=None) -> int                                # 0 explained, 2 bad input
CLI: python -m proxy_workbench.check_explanation REPORT.json [--json | --html FILE] [--lang ru|en] [--attempt N]
                                                 [--compare SECOND.json] [--evidence]
     One of REPORT and SECOND may be ``-`` for stdin.
"""
from __future__ import annotations

import argparse
from collections.abc import Mapping
import datetime as _dt
from html import escape
import json
import os
import re
import sys

from . import diagnostics, i18n, probes, wire_report

SCHEMA = 'proxy-workbench/check-explanation'
VERSION = 1
MAX_REPORT_BYTES = 8 * 1024 * 1024
MAX_ATTEMPTS_SHOWN = 32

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


def _t(ru, en, lang):
    if lang is None:
        return i18n.tr(ru, en)
    return ru if lang == 'ru' else en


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


def _timestamp(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not 0 < value < 253402300799:
        return None
    return _dt.datetime.fromtimestamp(value, _dt.timezone.utc).replace(microsecond=0).isoformat()


# --- reading -----------------------------------------------------------------

def _reject_constant(_name):
    raise ReportFormatError('invalid_json')


def _unique_fields(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ReportFormatError('invalid_json')
    return data


def parse_report(raw):
    """Decode bytes into a report object. Never echoes the content."""
    if len(raw) > MAX_REPORT_BYTES:
        raise ReportFormatError('too_large')
    try:
        data = json.loads(raw.decode('utf-8'), parse_constant=_reject_constant, object_pairs_hook=_unique_fields)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, ReportFormatError):
            raise
        raise ReportFormatError('invalid_json') from None
    if isinstance(data, list):
        if len(data) != 1:
            raise ReportFormatError('not_single_check')
        data = data[0]
    if not isinstance(data, dict):
        raise ReportFormatError('unsupported_format')
    _detect(data)
    return data


def load_report(path):
    if path == '-':
        raw = sys.stdin.buffer.read(MAX_REPORT_BYTES + 1)
    else:
        try:
            with open(path, 'rb') as handle:
                raw = handle.read(MAX_REPORT_BYTES + 1)
        except OSError:
            raise ReportFormatError('unreadable') from None
    return parse_report(raw)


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


def _text(kind, owner, verdict, lang, *, passed=0, failed=0, total=0, help_code=None):
    """Reason and owner sentences. Every sentence restates a recorded fact."""
    reasons = {
        'passed': (f'Все требования выполнены: ответ получен, правила проверки пройдены '
                   f'(успешных попыток {passed} из {total}).',
                   f'All requirements were met: a response arrived and passed the rules '
                   f'({passed} of {total} attempts succeeded).'),
        'proxy_auth': ('Прокси не принял авторизацию. Ответ сайта не получен.',
                       'Proxy authentication failed. No site response was received.'),
        'proxy_rejected': ('Прокси отказал в установке туннеля. Причина отказа не сохраняется, '
                           'поэтому неизвестно, виноват ли прокси или недоступный для него сайт.',
                           'The proxy refused to open the tunnel. Its reason is not stored, so it is '
                           'unknown whether the proxy or a site it could not reach is at fault.'),
        'rate_limit': ('Получен ответ 429: запросы ограничены по частоте. Это не доказывает, '
                       'что прокси неисправен; повторите позже.',
                       'A 429 answer arrived: requests are rate limited. This does not prove that '
                       'the proxy is broken; retry later.'),
        'target_unavailable': ('Проверка не подтвердила доступность сервиса. Причина неизвестна.',
                               'The check could not confirm service availability. The cause is unknown.'),
        'blocked': ('Ответ получен, но доступ запрещён (403) или требуется проверка «я не робот».',
                    'A response arrived, but access was denied (403) or a human verification '
                    'was required.'),
        'size_rule': ('Ответ получен, но его размер больше лимита цели.',
                      'A response arrived, but it is larger than the target limit.'),
        'format': ('Ответ получен полностью, но не прошёл правила формата или содержимого '
                   '(тип, JSON, подстрока, хеш или размер).',
                   'The response arrived in full but failed the format or content rules '
                   '(type, JSON, substring, hash or size).'),
        'http_status': ('Получен HTTP-статус, которого цель не ожидает.',
                        'An HTTP status arrived that the target does not accept.'),
        'incomplete': ('Статус ответа получен, но передача оборвалась до конца. Обрыв мог произойти '
                       'у прокси, в сети или у сайта, сохранённых данных недостаточно.',
                       'A status line arrived, but the transfer broke off before the end. The proxy, '
                       'the network or the site may have cut it; the saved data cannot tell.'),
        'dns': ('Имя не разрешилось в адрес на этом устройстве. Работа прокси этой попыткой '
                'не подтверждена и не опровергнута.',
                'A name did not resolve to an address on this device. This attempt neither confirms '
                'nor refutes that the proxy works.'),
        'device_network': ('Локальное сетевое подключение недоступно. Работу прокси оценить нельзя.',
                           'The local network connection was unavailable. The proxy could not be assessed.'),
        'tcp': ('Не удалось установить TCP-соединение с прокси (отказ, сброс или нет ответа). '
                'Контрольная проверка сети в отчёте не записана.',
                'No TCP connection to the proxy could be made (refused, reset or no answer). '
                'The report records no network control check.'),
        'handshake': ('TCP-соединение установлено, но рукопожатие с прокси не удалось.',
                      'A TCP connection was made, but the proxy handshake failed.'),
        'protocol': ('Соединение закрылось с ошибкой протокола до получения ответа. '
                     'Сохранённых данных недостаточно, чтобы назвать виновника.',
                     'The connection closed with a protocol error before a response. '
                     'The saved data is not enough to name a culprit.'),
        'tls': ('Не удалось установить TLS-соединение. Причина сбоя не установлена.',
                'TLS negotiation failed. The cause is unknown.'),
        'timeout': ('Ответ не пришёл за отведённое время. Медленным мог быть прокси или сайт.',
                    'No response arrived in time. Either the proxy or the site may have been slow.'),
        'budget': ('Проверку остановил лимит этого запуска (байты, запросы или время). '
                   'О прокси вывод не сделан.',
                   'A limit of this run (bytes, requests or time) stopped the check. '
                   'No conclusion about the proxy was drawn.'),
        'latency': ('Ответ получен, но медленнее заданного порога задержки.',
                    'A response arrived, but slower than the latency threshold.'),
        'reputation': ('Адрес не проверялся: его исключила проверка репутации до запросов.',
                       'The address was not tested: the reputation screen excluded it before any request.'),
        'no_observation': ('Нет записей о попытках. Этап сбоя определить нельзя.',
                           'No attempts were recorded. The failure stage is unknown.'),
        'no_failure': ('Проверка не засчитана, но неуспешных попыток в отчёте нет '
                       '(например, не выполнено подтверждение).',
                       'The check did not pass, but the report holds no failed attempt '
                       '(for example, a confirmation was not run).'),
        'other': ('Попытка не удалась, но сохранённый код не позволяет назвать причину.',
                  'The attempt failed, but the saved code does not identify the cause.'),
    }
    owners = {
        'proxy': ('Прокси', 'The proxy'),
        'network': ('Сеть этого устройства', 'The network of this device'),
        'site': ('Сайт (ответ пришёл через проверенный TLS-туннель)',
                 'The site (the answer came through a verified TLS tunnel)'),
        'proxy_or_site': ('Прокси или сайт: без TLS нельзя доказать, кто сформировал ответ',
                          'The proxy or the site: without TLS it cannot be proven who produced the answer'),
        'local': ('Настройки или лимиты этой проверки', 'Settings or limits of this check'),
        'unknown': ('Не определено', 'Undetermined'),
    }
    verdicts = {'positive': ('положительный', 'positive'), 'negative': ('отрицательный', 'negative'),
                'undetermined': ('не определён', 'undetermined')}
    reason = _t(*reasons.get(kind, reasons['other']), lang)
    if kind == 'tls' and owner == 'proxy_or_site':
        owners[owner] = ('Прокси или сайт. Источник ошибки сертификата неизвестен.',
                         'Proxy or site. The source of the certificate error is unknown.')
    if kind == 'rate_limit' and owner == 'proxy':
        reason = _t('Прокси ответил HTTP 429 на CONNECT. Ограничение сработало до открытия туннеля.',
                    'The proxy returned HTTP 429 to CONNECT. Rate limiting occurred before the tunnel opened.', lang)
    if kind == 'rate_limit' and owner == 'unknown':
        reason = _t('Записано ограничение частоты запросов. Отдельный статус ответа сервиса не записан.',
                    'A rate limit was reported. No separate service status was recorded.', lang)
    if kind == 'dns' and help_code == 'DNS_TIMEOUT':
        reason = _t('Время ожидания ответа DNS истекло. Подключение к прокси не проверено.',
                    'DNS resolution timed out. The proxy connection was not tested.', lang)
    if help_code in _UNAVAILABLE_CODES.values():
        status = help_code[5:]
        if kind == 'proxy_rejected':
            reason = _t(f'Прокси ответил HTTP {status} на запрос CONNECT. Клиент не получил ответа сайта.',
                        f'The proxy replied HTTP {status} to CONNECT. The client received no site response.', lang)
        elif kind == 'target_unavailable' and owner == 'unknown':
            reason = _t(f'Код ошибки указывает на HTTP {status}. Отдельный статус ответа сервиса не записан.',
                        f'The error code indicates HTTP {status}. No separate service status was recorded.', lang)
        elif kind == 'target_unavailable':
            reason = _t(f'Получен ответ HTTP {status}. По одной попытке нельзя определить причину сбоя.',
                        f'The request returned HTTP {status}. One attempt cannot establish the cause.', lang)
    if verdict == 'positive' and failed:
        reason += ' ' + _t(f'Неуспешных попыток: {failed}; итог учитывает порог успешности.',
                           f'Failed attempts: {failed}; the verdict follows the success threshold.', lang)
    return reason, (_t(*owners[owner], lang) if owner else None), _t(*verdicts[verdict], lang)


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


def _target_lines(explanation, lang):
    for target in explanation.get('target_results', ()):
        number, count, recorded = target['target'] + 1, target['attempts'], target['recorded']
        if not count:
            yield _t(f'Цель {number} · попыток нет', f'Target {number} · no attempts', lang)
            continue
        status = (_t('пройдена', 'passed', lang) if target['ok'] else _t('не пройдена', 'failed', lang))
        if target['successes'] is not None:
            status += _t(f" · успешных {target['successes']}", f" · successes {target['successes']}", lang)
        yield _t(f'Цель {number} · {status} · записей о попытках {recorded} из {count}',
                 f'Target {number} · {status} · individual records {recorded} of {count}', lang)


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


def _special_reason(item, lang):
    if item['kind'] == 'timeout' and item.get('owner') == 'unknown':
        return _t('Истекло время ожидания. Ответ не записан, точный этап неизвестен.',
                  'The deadline expired. No response was recorded and the exact stage is unknown.', lang)
    if item['kind'] == 'protocol' and item['code'] in _TUNNEL_CODES:
        code = item['code']
        if code in _SOCKS_REPLIES:
            rep = f'0x{int(code[-1]):02X}'
            return _t(f'Прокси сообщил об отказе SOCKS5 CONNECT (REP={rep}, {_SOCKS_REPLIES[code][0]}).',
                      f'The proxy reported a SOCKS5 CONNECT refusal (REP={rep}, {_SOCKS_REPLIES[code][1]}).', lang)
        if code == 'SOCKS5_AUTH':
            return _t('Сбой выбора метода SOCKS5 или авторизации. Точный шаг не записан.',
                      'SOCKS5 method selection or authentication failed. The exact step was not recorded.', lang)
        if code == 'SOCKS5_BAD_REPLY':
            return _t('Ответ SOCKS5 не прошёл проверку формата. Код REP не подтверждён.',
                      'The SOCKS5 reply failed validation. Its REP code is unconfirmed.', lang)
        return _t('HTTP CONNECT не удался. Статус ответа не записан.',
                  'HTTP CONNECT failed. No response status was recorded.', lang)
    if item['code'] == 'REFERENCE_UNVERIFIED' and item['kind'] == 'other':
        return _t('Сверку с эталоном завершить не удалось. Отличие тела ответа не подтверждено.',
                  'Reference verification could not finish. A difference in the response body was not established.', lang)
    if item['kind'] == 'incomplete' and item['code'] == 'DecodingError':
        return _t('Получен HTTP-статус. Клиенту не удалось декодировать тело ответа.',
                  'An HTTP status arrived. The client could not decode the response body.', lang)
    if item['kind'] == 'incomplete' and item['code'] == 'ReadError':
        return _t('Получен HTTP-статус. При чтении тела ответа произошла ошибка.',
                  'An HTTP status arrived. Reading the response body failed.', lang)
    return None


def explain(report, *, lang=None, attempt=None, include_evidence=False):
    """Explain one saved check. ``attempt`` (1-based) narrows the walkthrough."""
    if not isinstance(report, Mapping):
        raise ReportFormatError('unsupported_format')
    report = dict(report)
    source = _detect(report)
    if source == 'direct_test':
        report = _direct_plan(report)
    known = _known_codes()
    attempts = _all_attempts(report, source, known)
    if source in ('plan_outcome', 'direct_test'):
        working = report.get('ok') is True
        row_code = _safe_code(report.get('code'), known)
        proxy_scheme = _scheme(report.get('endpoint'), _PROXY_SCHEMES)
        checked = _timestamp(report.get('finished_at'))
        duration = _ms(report.get('duration_ms'))
    else:
        if isinstance(report.get('is_working'), bool):
            working = report['is_working']
        else:
            working = bool(attempts) and all(item['result'] == 'passed' for item in attempts)
        row_code = _safe_code(report.get('code'), known) or _safe_code(report.get('error_code'), known)
        proxy_scheme = _scheme(report.get('proxy'), _PROXY_SCHEMES)
        checked = _timestamp(report.get('checked_at'))
        duration = None
    passed = sum(item['verdict'] == 'positive' for item in attempts)
    failed = [item for item in attempts if item['result'] == 'failed']
    decisive = None
    if working and attempts and not passed:
        kind, owner, verdict, help_code = 'other', 'unknown', 'undetermined', None
    elif working:
        kind, owner, verdict, help_code = 'passed', None, 'positive', None
    elif row_code in _LATENCY_CODES:
        kind, owner, verdict, help_code = 'latency', 'proxy_or_site', 'negative', None
    elif not attempts:
        kind, owner, verdict, help_code = _no_attempts(report, known)
    elif failed and (eligible := _deciding_failures(report, attempts, failed, source)):
        matching = [item for item in eligible if row_code and item['code'] == row_code]
        negative = [item for item in eligible if item['verdict'] == 'negative']
        decisive = (matching or negative or eligible)[-1]
        kind, owner, verdict, help_code = (decisive['kind'], decisive['owner'], decisive['verdict'],
                                           decisive['help_code'])
    else:
        kind, owner, verdict, help_code = 'no_failure', 'unknown', 'undetermined', None
    reason, owner_text, verdict_text = _text(kind, owner, verdict, lang, help_code=help_code, passed=passed,
                                             failed=len(failed), total=len(attempts))
    if working and attempts and not passed:
        reason = _t('Итог не подтверждён сохранёнными попытками.',
                    'The saved attempts do not substantiate the reported success.', lang)
    elif working and not attempts:
        reason = _t('Отмечен положительный итог. Данных об HTTP-попытках нет.',
                    'The report records a positive verdict without HTTP attempt data.', lang)
    if decisive:
        reason = _special_reason(decisive, lang) or reason
    elif kind == 'no_failure' and failed:
        reason = _t('Сохранённые ошибки относятся к целям, прошедшим проверку. Причина общего отказа неизвестна.',
                    'The saved failures belong to targets that passed. The overall failure remains unexplained.', lang)
    if kind == 'tls' and decisive:
        if _accepted_connect(decisive['proxy_status']):
            reason = _t('Прокси принял CONNECT. Затем произошла ошибка TLS. HTTP-ответ сайта не записан.',
                        'The proxy accepted CONNECT. TLS then failed. No site HTTP response was recorded.', lang)
        elif proxy_scheme == 'https' and decisive['target_scheme'] == 'http':
            reason = _t('Ошибка TLS при подключении к HTTPS-прокси. Запрос к сайту не отправлен.',
                        'TLS to the HTTPS proxy failed before the site request was sent.', lang)
        elif proxy_scheme == 'https' and decisive['target_scheme'] == 'https':
            reason = _t('Ошибка TLS. Неизвестно, на каком участке произошёл сбой и был ли открыт туннель CONNECT.',
                        'TLS failed. The report does not identify the TLS hop or establish whether CONNECT succeeded.', lang)
        elif proxy_scheme == 'http' and decisive['target_scheme'] == 'https':
            reason = _t('Ошибка TLS после CONNECT. Порядок протокола указывает на открытие туннеля. '
                        'Отдельной записи об ответе на CONNECT нет.',
                        'TLS failed after CONNECT. Protocol order implies the tunnel opened. '
                        'No separate CONNECT reply was recorded.', lang)
    action = title = None
    # The generic 5xx catalogue action assigns blame to the target, even
    # when only the proxy replied. A single attempt cannot establish that.
    if help_code and help_code not in _UNAVAILABLE_CODES.values():
        help_entry = diagnostics.help_for(help_code, lang=lang or i18n.LANG)
        if help_entry.known:
            title = help_entry.title
            if not include_evidence:
                action = help_entry.action
    if attempt is not None:
        if type(attempt) is not int or not 1 <= attempt <= len(attempts):
            raise ReportFormatError('attempt_out_of_range')
        shown = [attempts[attempt - 1]]
    else:
        shown = attempts[:MAX_ATTEMPTS_SHOWN]
    stage_only = None
    if not attempts and row_code is None:
        row_code = _safe_code(report.get('error'), known)
    if not attempts and kind in ('tcp', 'dns'):
        stage_only = _stages(kind, 'dns' if kind == 'dns' else 'connect', None, help_code, {})
    result = {
        'schema': SCHEMA, 'version': VERSION, 'lang': lang or i18n.LANG,
        'network_used': False, 'source_format': source,
        'proxy_scheme': proxy_scheme, 'checked_at': checked, 'duration_ms': duration,
        'mode': report.get('mode') if report.get('mode') in probes.MODES else None,
        'evidence': report.get('evidence') if report.get('evidence') in probes.EVIDENCE else None,
        'verdict': verdict, 'verdict_text': verdict_text, 'kind': kind,
        'owner': owner, 'owner_text': owner_text,
        'code': decisive['code'] if decisive else row_code, 'title': title,
        'reason': reason, 'action': action,
        'decisive_attempt': decisive['index'] if decisive else None,
        'attempts_total': len(attempts), 'attempts_passed': passed, 'attempts_shown': len(shown),
        'attempts': shown, 'stages_without_attempts': stage_only,
    }
    if source == 'direct_test':
        result['target_results'] = _direct_results(report, attempts)
    if include_evidence:
        from . import check_evidence
        result['evidence_report'] = check_evidence.analyze(report, result, lang=lang, attempt=attempt)
        if source == 'result_row':
            _observations(report, result, result['lang'])
    return result


def _observations(report, result, lang):
    evidence = result['evidence_report']
    judge = evidence['anonymity']
    if judge['status'] == 'evaluated':
        obs = report['anonymity'].get('observation')
        if type(obs) is dict and type(obs.get('baseline')) is bool:
            fields = {'baseline': obs['baseline']}
            if status := _status(obs.get('status')):
                fields['status'] = status
                if type(obs.get('bytes')) is int and 0 <= obs['bytes'] <= 262144:
                    fields['bytes'] = obs['bytes']
            judge['observation'] = fields
            if judge['level'] != 'unknown' and (not fields['baseline'] or
                                                 'status' in fields and not 200 <= fields['status'] < 300):
                judge.update(basis='contradictory_evidence', confirmed=False, consistent=False,
                             explanation=_t('Данные судьи противоречат оценке. Уровень не подтверждён.',
                                            'The judge observations conflict with the rating. It is unconfirmed.', lang))
    for item, observed in zip(result['attempts'], evidence['stage_trace']['attempts']):
        wire, hs = item.get('wire'), observed['handshake']
        if not wire or not hs or wire.get('conflict'):
            continue
        hs['observed'] = wire
        if 'hello' in wire:
            fields = {'VER'}
            if 'selection' in wire:
                fields.add('METHOD')
            if 'reply' in wire:
                rep = wire['reply'][1]
                fields.add('REP')
                meaning = (_SOCKS_REPLIES[f'SOCKS5_REJECTED_{rep}'] if rep else
                           ('запрос на туннель принят', 'tunnel request accepted'))
                hs.update(step='connect_reply', reply_byte=rep, provenance='recorded_mark',
                          explanation=f'REP 0x{rep:02X} · ' + _t(*meaning, lang))
            hs['unrecorded_fields'] = [key for key in hs['unrecorded_fields'] if key not in fields]
        if 'status' in wire or 'reply' in wire:
            stage = next(s for s in observed['stages'] if s['stage'] == 'handshake')
            stage['provenance'] = 'recorded_mark'
            if 'status' in wire and 'proxy_status' not in stage['marks']:
                stage['marks'].append('proxy_status')


# --- text --------------------------------------------------------------------

_STAGE_NAMES = {
    'dns': ('Разрешение имён (если требовалось)', 'Name resolution (if needed)'),
    'connect': ('TCP-подключение к прокси', 'TCP connection to the proxy'),
    'handshake': ('Рукопожатие с прокси (вход, CONNECT или SOCKS)', 'Proxy handshake (login, CONNECT or SOCKS)'),
    'tls': ('Установка TLS-соединения', 'TLS negotiation'),
    'response': ('Ответ сайта (статус HTTP)', 'Site response (HTTP status)'),
    'transfer': ('Передача тела ответа', 'Response body transfer'),
    'checks': ('Правила проверки ответа', 'Response rules'),
}
_STATE_NAMES = {
    'passed': ('пройден', 'passed'), 'failed': ('ошибка', 'failed'), 'stopped': ('остановлен', 'stopped'),
    'skipped': ('не требуется', 'not needed'), 'not_reached': ('не начат', 'not reached'),
    'unknown': ('нет данных', 'no data'),
}
_INTEGRITY_NAMES = {
    'matched': ('SHA-256 совпал с эталоном.', 'SHA-256 matched the reference.'),
    'length_matched': ('Длина совпала. Совпадение содержимого не подтверждено.',
                       'Length matched. Content equality is unverified.'),
    'hash_mismatch': ('SHA-256 отличается от эталона.', 'SHA-256 differed from the reference.'),
    'longer': ('Ответ длиннее эталона.', 'The response was longer than the reference.'),
    'shorter': ('Ответ короче эталона.', 'The response was shorter than the reference.'),
    'unverified': ('Недостаточно данных для сверки с эталоном.', 'Insufficient evidence to compare the reference.'),
}


def _stage_lines(stages, lang, indent):
    lines = []
    for number, stage in enumerate(stages, 1):
        timing = []
        if stage['duration_ms'] is not None:
            timing.append(_t(f'{stage["duration_ms"]:g} мс', f'{stage["duration_ms"]:g} ms', lang))
        if stage['elapsed_ms'] is not None:
            timing.append(_t(f'к {stage["elapsed_ms"]:g} мс от начала',
                             f'at {stage["elapsed_ms"]:g} ms from start', lang))
        suffix = f' ({"; ".join(timing)})' if timing else ''
        lines.append(f'{indent}{number}. {_t(*_STAGE_NAMES[stage["stage"]], lang)}: '
                     f'{_t(*_STATE_NAMES[stage["status"]], lang)}{suffix}')
    return lines


def _attempt_heading(item, decisive, lang):
    head = _t(f'Попытка {item["index"]}', f'Attempt {item["index"]}', lang)
    if item['target'] is not None:
        head += _t(f' · цель {item["target"] + 1}', f' · target {item["target"] + 1}', lang)
    if item.get('attempt') is not None and item.get('attempts_recorded'):
        head += _t(f' · раунд {item["attempt"]}', f' · round {item["attempt"]}', lang)
    if item['target_scheme']:
        head += f' ({item["target_scheme"]})'
    if item['status'] is not None:
        head += f' · HTTP {item["status"]}'
    if item['proxy_status'] is not None:
        head += _t(f' · ответ прокси {item["proxy_status"]}', f' · proxy answer {item["proxy_status"]}', lang)
    if item['total_ms'] is not None:
        head += _t(f' · {item["total_ms"]:g} мс', f' · {item["total_ms"]:g} ms', lang)
    if item['result'] == 'passed' and item['verdict'] != 'positive':
        head += ' · ' + _t('успех не подтверждён', 'success unverified', lang)
    else:
        head += ' · ' + (_t('успешно', 'passed', lang) if item['result'] == 'passed'
                         else _t('не пройдена', 'failed', lang))
    if item['code']:
        head += f' [{item["code"]}]'
    elif not item['code_recognized']:
        head += _t(' [код не распознан]', ' [unrecognized code]', lang)
    if item['index'] == decisive:
        head += _t(' ← определила итог', ' ← decided the result', lang)
    return head


def _check_facts(e, lang):
    facts = []
    if e['proxy_scheme']:
        facts.append(_t(f'схема прокси {e["proxy_scheme"]}', f'proxy scheme {e["proxy_scheme"]}', lang))
    if e['checked_at']:
        facts.append(_t(f'проверено {e["checked_at"]}', f'checked {e["checked_at"]}', lang))
    if e['duration_ms'] is not None:
        facts.append(_t(f'длительность {e["duration_ms"]:g} мс', f'duration {e["duration_ms"]:g} ms', lang))
    return ' · '.join(facts)


def _wire_lines(item, lang, *, include_method=True):
    wire = item.get('wire')
    method = item.get('sent_method') if include_method else None
    if (not wire and not method) or (wire and wire.get('conflict')):
        return []
    wire = wire or {}
    sent = _t('Клиент отправил', 'Client sent', lang)
    received = _t('Прокси ответил', 'Proxy replied', lang)
    lines = [_t('Записанные поля этой попытки', 'Recorded fields of this attempt', lang)]
    if wire.get('connect'):
        lines.append(sent + ' · CONNECT')
        if 'status' in wire:
            lines.append(received + ' · ' + wire.get('version', 'HTTP') + ' ' + str(wire['status']))
    for key, direction, names in (('hello', sent, 'VER NMETHODS METHODS'), ('selection', received, 'VER METHOD'),
                                  ('command', sent, 'VER CMD'), ('reply', received, 'VER REP')):
        if key in wire:
            octets = ' '.join(f'0x{value:02X}' for value in wire[key])
            lines.append(f'{direction} · {names} = {octets}')
    if method:
        lines.append(_t('Отправлены заголовки запроса к сервису', 'Service request headers sent', lang) + ' · ' + method)
    return lines


def _judge_observation(anon, lang):
    obs = anon.get('observation')
    if not obs:
        return ''
    parts = [_t('Прямой ответ для сравнения получен.', 'Direct baseline available.', lang)
             if obs['baseline'] else _t('Нет прямого ответа для сравнения.', 'No direct baseline.', lang)]
    if 'status' in obs:
        parts.append(_t('Ответ судьи', 'Judge reply', lang) + f" · HTTP {obs['status']}")
    if 'bytes' in obs:
        parts.append(_t('Счётчик прочитанных байтов', 'Bytes read', lang) + f" · {obs['bytes']}")
    return ' · '.join(parts)


def render(explanation, lang=None):
    lang = lang or explanation.get('lang')
    e = explanation
    lines = [_t('Разбор проверки по сохранённому отчёту (сеть не используется)',
                'Check walkthrough from a saved report (no network used)', lang)]
    facts = _check_facts(e, lang)
    if facts:
        lines.append(facts)
    headline = _t(f'Итог: {e["verdict_text"]}', f'Result: {e["verdict_text"]}', lang)
    if e['title']:
        headline += f' — {e["title"]}'
    if e['code']:
        headline += f' [{e["code"]}]'
    lines += [headline, _t('Почему: ', 'Why: ', lang) + e['reason']]
    if e['owner_text']:
        label = (_t('Кто ответил: ', 'Responder: ', lang) if e['kind'] in ('proxy_rejected', 'target_unavailable', 'rate_limit')
                 else _t('Чья ошибка: ', 'Whose failure: ', lang))
        lines.append(label + e['owner_text'])
    if e['action']:
        lines.append(_t('Что сделать: ', 'What to do: ', lang) + e['action'])
    lines.append(_t(f'Попытки: {e["attempts_total"]}, успешных {e["attempts_passed"]}',
                    f'Attempts: {e["attempts_total"]}, passed {e["attempts_passed"]}', lang))
    lines.extend(_target_lines(e, lang))
    if e['stages_without_attempts']:
        lines += _stage_lines(e['stages_without_attempts'], lang, '  ')
    for item in e['attempts']:
        head = _attempt_heading(item, e['decisive_attempt'], lang)
        lines.append(head)
        if 'evidence_report' in e:
            lines.extend('  ' + line for line in _wire_lines(item, lang))
        if 'integrity' in item:
            message = _t(*_INTEGRITY_NAMES[item['integrity']], lang)
            if item['integrity'] in ('longer', 'shorter', 'hash_mismatch'):
                message += _t(' Причина различия неизвестна.', 'The cause of the difference is unknown.', lang)
            lines.append('  ' + message)
        lines += _stage_lines(item['stages'], lang, '  ')
    if e['attempts_shown'] < e['attempts_total']:
        lines.append(_t(f'Показаны первые {e["attempts_shown"]}; выберите попытку через --attempt N.',
                        f'First {e["attempts_shown"]} shown; pick one with --attempt N.', lang))
    if 'evidence_report' in e:
        from . import check_evidence
        lines.append('')
        lines.append(check_evidence.render(e['evidence_report'], lang))
        if observation := _judge_observation(e['evidence_report']['anonymity'], lang):
            lines.append(observation)
    return '\n'.join(lines)


# --- offline print view -------------------------------------------------------

_PRINT_CSS = """
body { max-width: 64rem; margin: auto; padding: 1.25rem; font: 1rem/1.45 system-ui, sans-serif }
h1, h2, caption { line-height: 1.25; break-after: avoid }
h1 { font-size: 1.65em }
h2 { font-size: 1.18em; margin: 0 0 .6em }
section { margin-top: 1.6em; border-top: 2px solid; padding-top: .8em }
p { margin: .45em 0 }
table { width: 100%; border-collapse: collapse; font-size: .9em; font-variant-numeric: tabular-nums }
caption { padding: .6em 0; text-align: left; font-weight: bold }
th, td { padding: .45em; text-align: left; vertical-align: top; border-bottom: 1px solid #888 }
tr, li { break-inside: avoid }
main { overflow-wrap: anywhere }
@page { margin: 14mm }
@media print {
  body { max-width: none; padding: 0; font-size: 10pt }
  section { break-inside: avoid }
  thead { display: table-header-group }
  .comparison { line-height: 1.22 }
  .comparison section { margin-top: .8em; padding-top: .45em }
  .comparison p { margin: .25em 0 }
  .comparison table { table-layout: fixed }
  .comparison th, .comparison td { padding: .3em }
  .comparison th:first-child { width: 23% }
  .comparison th:nth-child(2), .comparison th:nth-child(3) { width: 21% }
  .comparison .time { white-space: nowrap }
}
"""


def _html_stages(stages, lang, details):
    from . import check_evidence as evidence
    columns = [('Этап', 'Stage'), ('Статус', 'Status'), ('Основание', 'Basis'),
               ('От начала', 'Elapsed'), ('Длительность', 'Duration'), ('Источник времени', 'Timing source')]
    title = _t('Последовательность этапов', 'Stage timeline', lang)
    rows = [f'<table><caption>{title}</caption><thead><tr>']
    rows.extend(f'<th scope="col">{_t(*pair, lang)}</th>' for pair in columns)
    rows.append('</tr></thead><tbody>')
    for number, stage in enumerate(stages, 1):
        name = _t(*_STAGE_NAMES[stage['stage']], lang)
        status = _t(*_STATE_NAMES[stage['status']], lang)
        basis = _t(*evidence._PROVENANCE_NAMES[stage['provenance']], lang)
        if details and stage['marks']:
            basis += ' (' + ', '.join(stage['marks']) + ')'
        timing = _t(*evidence._TIMING_SOURCE_NAMES[stage['timing_source']], lang)
        elapsed = _ms_text(stage['elapsed_ms'], lang)
        duration = _ms_text(stage['duration_ms'], lang)
        rows.append(f'<tr><th scope="row">{number}. {escape(name)}</th><td>{escape(status)}</td>'
                    f'<td>{escape(basis)}</td><td>{elapsed}</td><td>{duration}</td><td>{escape(timing)}</td></tr>')
    rows.append('</tbody></table>')
    return ''.join(rows)


def _html_header(title, lang, *, comparison=False):
    main = '<main class="comparison">' if comparison else '<main>'
    return [
        f'<!doctype html><html lang="{lang}"><head><meta charset="utf-8">',
        """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<title>{title}</title><style>{_PRINT_CSS}</style></head><body>{main}<h1>{title}</h1>',
        '<p>' + _t('Разбор выполнен без сети и повторных запросов.',
                    'Prepared offline without repeating requests.', lang) + '</p>',
    ]


def _exchange(report, explanation, item, observed):
    """Keep the request's evidence separate from a CONNECT reply or a target summary."""
    method = None
    conflict = False
    if explanation['source_format'] == 'result_row':
        sample = report['samples'][item['index'] - 1]
        if sample.get('method') in probes.METHODS:
            method = sample['method']
        conflict = _has_conflicting_markers(sample, item, explanation['proxy_scheme'])
    response = next(stage for stage in observed['stages'] if stage['stage'] == 'response')
    if not conflict and item.get('sent_method'):
        sent = 'sentHeaders'
    elif (conflict or response['status'] == 'unknown'
            or item['status'] is not None and observed['response_origin'] == 'proxy'):
        sent = 'sendUnknown'
    elif item['status'] is not None and response['status'] != 'not_reached':
        sent = 'sendInferred'
    elif response['status'] == 'not_reached':
        sent = 'sendStopped'
    else:
        sent = 'sendUnknown'
    return dict(method=method, sent=sent, conflict=conflict)


def _html_exchange(report, explanation, item, observed, lang):
    exchange = _exchange(report, explanation, item, observed)
    method = exchange['method'] or _t('метод не записан', 'method not recorded', lang)
    sent = {
        'sentHeaders': ('Клиент отправил заголовки запроса.', 'The client sent the request headers.'),
        'sendUnknown': ('Отправка не подтверждена.', 'Transmission is unconfirmed.'),
        'sendInferred': ('Об отправке можно судить по статусу HTTP.', 'The HTTP status implies a request was sent.'),
        'sendStopped': ('Проверка остановилась до запроса к сервису.', 'The check stopped before the service request.'),
    }
    request = _t('Запрос к сервису', 'Service request', lang)
    facts = [request, method, _t(*sent[exchange['sent']], lang)]
    if item['bytes'] is not None and item['status'] is not None:
        facts.append(_t(f"Счётчик прочитанных байтов {item['bytes']}. Полный размер может быть больше.",
                        f"Bytes read {item['bytes']}. The full body may be larger.", lang))
    return '<p>' + escape(' · '.join(facts)) + '</p>'


def _html_judge(anon, lang):
    # The terminal explanation for this one basis lists header names.
    # Even those allowlisted names stay out of shared HTML.
    text = anon['explanation']
    if anon['basis'] == 'proxy_headers_detected':
        text = _t('Уровень anonymous. Обнаружены признаки прокси в заголовках. Утечка адреса не зафиксирована.',
                  'Level anonymous. Proxy header markers were detected without a recorded device address leak.', lang)
    title = _t('Анонимность · отдельный замер для всей проверки',
               'Anonymity · separate measurement for the whole check', lang)
    details = _judge_observation(anon, lang)
    if details:
        text = details + ' · ' + text
    return f'<section><h2>{title}</h2><p>{escape(text)}</p></section>'


def render_html(report, *, lang=None, attempt=None, include_evidence=False):
    """Build the print view from a decoded report. Only explain() projections reach markup."""
    from . import check_evidence as evidence
    lang = lang if lang in ('ru', 'en') else i18n.LANG
    e = explain(report, lang=lang, attempt=attempt, include_evidence=True)
    analysis = e['evidence_report']
    trace = analysis['stage_trace']
    title = _t('Разбор сохранённой проверки', 'Saved check walkthrough', lang)
    scope = _t('Итог всей проверки', 'Overall check result', lang)
    total, passed, shown = e['attempts_total'], e['attempts_passed'], e['attempts_shown']
    counts = _t(f'Успешных попыток {passed} из {total}. Показано {shown}.',
                f'{passed} of {total} attempts passed. Showing {shown}.', lang)
    lines = _html_header(title, lang) + [
        f'<section><h2>{scope} · {escape(e["verdict_text"])}</h2><p>{escape(e["reason"])}</p>',
        f'<p>{counts}</p>',
    ]
    lines.extend('<p>' + escape(line) + '</p>' for line in _target_lines(e, lang))
    if facts := _check_facts(e, lang):
        lines.append(f'<p>{escape(facts)}</p>')
    if e['decisive_attempt'] is not None:
        index = e['decisive_attempt']
        lines.append('<p>' + _t(f'Итог определила попытка {index}.', f'Attempt {index} decided the result.', lang) + '</p>')
    if include_evidence:
        lines.append('<p>' + escape(analysis['failure_separation']['summary']) + '</p>')
    if trace['attempts'] or trace['stages_without_attempts']:
        lines.append('<p>' + _t('Прочерк означает, что отдельного замера нет.',
                               'A dash means no separate measurement is available.', lang) + '</p>')
    lines.append('</section>')
    if trace['stages_without_attempts']:
        lines.append('<section><h2>' + _t('До HTTP-запроса', 'Before the HTTP request', lang) + '</h2>')
        lines.append(_html_stages(trace['stages_without_attempts'], lang, include_evidence))
        lines.append('</section>')
    for item, observed in zip(e['attempts'], trace['attempts']):
        heading = _attempt_heading(item, None, lang)
        lines.append(f'<section><h2>{escape(heading)}</h2>')
        if include_evidence:
            lines.extend('<p>' + escape(line) + '</p>' for line in _wire_lines(item, lang, include_method=False))
            lines.append(_html_exchange(report, e, item, observed, lang))
        origin = _t(*evidence._RESPONSE_ORIGIN_TEXT[observed['response_origin']], lang)
        lines.append(f'<p>{escape(origin)}</p>')
        if item['index'] != e['decisive_attempt'] and item['result'] == 'failed':
            reason = _special_reason(item, lang) or _text(item['kind'], item['owner'], item['verdict'],
                                                         lang, help_code=item['help_code'])[0]
            lines.append(f'<p>{escape(reason)}</p>')
        if include_evidence and observed.get('handshake'):
            lines.append('<p>' + escape(evidence.handshake_text(observed['handshake'], lang)) + '</p>')
        if observed.get('integrity_reason'):
            lines.append('<p>' + escape(observed['integrity_reason']) + '</p>')
        lines.append(_html_stages(observed['stages'], lang, include_evidence))
        lines.append('</section>')
    if include_evidence:
        lines.append(_html_judge(analysis['anonymity'], lang))
        for reference in analysis['protocol_reference']:
            lines.append('<section><h2>' + escape(reference['title']) + '</h2><ul>')
            if reference['protocol'] == 'http_connect':
                lines.append('<li>' + _t('В HTTP/1.1 слово CONNECT занимает первые семь байтов запроса. '
                                         'После версии в строке ответа идут пробел и три цифры статуса.',
                                         'In HTTP/1.1 the first seven request bytes spell CONNECT. '
                                         'The reply version is followed by a space and three status digits.', lang)
                             + ' CONNECT = 43 4F 4E 4E 45 43 54 (hex).</li>')
            elif reference['protocol'] == 'socks5':
                lines.append('<li>VER NMETHODS METHODS → VER METHOD. '
                             'VER CMD RSV ATYP → VER REP RSV ATYP.</li>')
            lines.extend('<li>' + escape(field) + '</li>' for field in reference['fields'])
            lines.append('</ul></section>')
    if include_evidence and analysis['missing_evidence']:
        lines.append('<section><h2>' + _t('Ограничения всей проверки', 'Limits of the full check', lang) + '</h2><ul>')
        lines.extend('<li>' + escape(warning['message']) + '</li>' for warning in analysis['missing_evidence'])
        lines.append('</ul></section>')
    lines.append('</main></body></html>')
    return '\n'.join(lines)


def _write_html(path, document):
    def exclusive(name, flags):
        return os.open(name, flags | getattr(os, 'O_NOFOLLOW', 0), 0o600)

    try:
        with open(path, 'x', encoding='utf-8', opener=exclusive) as handle:
            handle.write(document)
    except FileExistsError:
        raise ReportFormatError('html_exists') from None
    except (OSError, ValueError):
        raise ReportFormatError('html_unwritable') from None


# --- comparison of two saved checks ------------------------------------------

COMPARE_SCHEMA = 'proxy-workbench/check-comparison'
# Places where two checks stop being comparable. Fixed tokens only.
MISMATCHES = ('source_format', 'proxy_scheme', 'mode', 'targets', 'target_scheme', 'attempt_missing',
              'positions_only', 'profile_changed', 'target_changed', 'missing_attempt_details')
_SUMMARY_KEYS = ('source_format', 'proxy_scheme', 'checked_at', 'duration_ms', 'mode', 'evidence', 'verdict',
                 'verdict_text', 'kind', 'owner', 'code', 'reason', 'attempts_total', 'attempts_passed')


def _delta(before, after):
    return round(after - before, 2) if before is not None and after is not None else None


def _targets_count(report, source):
    items = report.get('probe_targets' if source == 'result_row' else 'targets')
    return len(items) if isinstance(items, list) else 0


def _keyed(attempts):
    """Pair attempts by (target, attempt number); fall back to the position."""
    keyed = {}
    for item in attempts:
        key = (item['target'], item['attempt']) if item['target'] is not None else ('n', item['index'])
        if key in keyed:
            key = ('n', item['index'])
        keyed[key] = item
    return keyed


def _pair(number, before, after, *, limit=None):
    side = before or after
    entry = {'pair': number, 'target': side['target'], 'attempt': side['attempt'],
             'before_index': before['index'] if before else None,
             'after_index': after['index'] if after else None}
    for key in ('target_scheme', 'result', 'kind', 'verdict', 'owner', 'code', 'status', 'proxy_status',
                'total_ms', 'integrity'):
        entry[f'{key}_before'] = before.get(key) if before else None
        entry[f'{key}_after'] = after.get(key) if after else None
    entry['total_delta_ms'] = _delta(entry['total_ms_before'], entry['total_ms_after'])
    if before is None or after is None:
        entry['comparable'], entry['mismatch'] = False, 'attempt_missing'
    elif before['target_scheme'] != after['target_scheme']:
        entry['comparable'], entry['mismatch'] = False, 'target_scheme'
    elif limit:
        entry['comparable'], entry['mismatch'] = False, limit
    else:
        entry['comparable'], entry['mismatch'] = True, None
    if not entry['comparable']:
        entry['total_delta_ms'] = None
    stages, first = [], None
    for index, name in enumerate(STAGES):
        old = before['stages'][index] if before else None
        new = after['stages'][index] if after else None
        stage = {'stage': name, 'before': old['status'] if old else None, 'after': new['status'] if new else None}
        for key in ('elapsed_ms', 'duration_ms'):
            stage[f'{key[:-3]}_before_ms'] = old[key] if old else None
            stage[f'{key[:-3]}_after_ms'] = new[key] if new else None
        stage['elapsed_delta_ms'] = _delta(stage['elapsed_before_ms'], stage['elapsed_after_ms'])
        stage['duration_delta_ms'] = _delta(stage['duration_before_ms'], stage['duration_after_ms'])
        if not entry['comparable']:
            stage['elapsed_delta_ms'] = stage['duration_delta_ms'] = None
        stage['changed'] = before is not None and after is not None and stage['before'] != stage['after']
        if stage['changed'] and first is None:
            first = name
        stages.append(stage)
    entry['stages'], entry['first_changed_stage'] = stages, first if entry['comparable'] else None
    entry['changed'] = before is not None and after is not None and (first is not None or any(
        entry[f'{key}_before'] != entry[f'{key}_after']
        for key in ('result', 'kind', 'code', 'status', 'proxy_status', 'target_scheme', 'integrity')))
    return entry


def _incomplete(before, after, lang):
    """Undetermined attempts grouped by cause: the reasons a check stayed incomplete."""
    counts = {}
    for slot, attempts in ((0, before), (1, after)):
        for item in attempts:
            if item['result'] == 'failed' and item['verdict'] == 'undetermined':
                counts.setdefault((item['kind'], _special_reason(item, lang)), [0, 0])[slot] += 1
    return [{'kind': kind, 'before': pair[0], 'after': pair[1],
             'reason': reason or _text(kind, None, 'undetermined', lang)[0]}
            for (kind, reason), pair in counts.items()]


def _recorded_replies(full):
    """Count what each run recorded, without depending on target order or display limits."""
    counts = {}
    for side, entries in zip(('before', 'after'), full):
        for item in entries:
            if item['kind'] == 'other':
                continue
            if item['proxy_status'] is not None and not _accepted_connect(item['proxy_status']):
                key = ('connect', item['proxy_status'])
            elif item['kind'] == 'protocol' and item['code'] in _SOCKS_REPLIES:
                key = ('socks5', int(item['code'][-1]))
            elif item['status'] is not None:
                key = ('http', item['status'])
            elif item['kind'] == 'timeout':
                key = ('timeout', None)
            else:
                continue
            counts.setdefault(key, dict(kind=key[0], status=key[1], before=0, after=0))[side] += 1
    return [counts[key] for key in sorted(counts)]


def _reply_label(row, lang):
    if row['kind'] == 'connect':
        return f"CONNECT · HTTP {row['status']}"
    if row['kind'] == 'socks5':
        return f"SOCKS5 · REP 0x{row['status']:02X}"
    if row['kind'] == 'http':
        return _t('Ответ на запрос', 'Request response', lang) + f" · HTTP {row['status']}"
    return _t('Тайм-аут без статуса', 'Timeout without status', lang)


def _target_differs(before, after, source, index):
    # Compare locally. Even a digest of a private URL must not leave the reader.
    key = 'probe_targets' if source == 'result_row' else 'targets'
    targets = [report.get(key, []) for report in (before, after)]
    if index is None or any(index >= len(items) for items in targets):
        return False
    urls = [items[index].get('url') for items in targets]
    return all(isinstance(url, str) and url for url in urls) and urls[0] != urls[1]


def compare(before, after, *, lang=None, attempt=None, include_evidence=False):
    """Compare two saved checks in the order given. ``attempt`` (1-based) narrows to one pair."""
    for report in (before, after):
        if not isinstance(report, Mapping):
            raise ReportFormatError('unsupported_format')
    before, after = dict(before), dict(after)
    known = _known_codes()
    sides, full = [], []
    for report in (before, after):
        body = explain(report, lang=lang)
        source = body['source_format']
        if source == 'direct_test':
            report = _direct_plan(report)
        summary = {key: body[key] for key in _SUMMARY_KEYS}
        summary['incomplete'] = body['verdict'] == 'undetermined'
        summary['targets'] = _targets_count(report, source)
        sides.append(summary)
        entries = _all_attempts(report, source, known)
        if source == 'direct_test':
            summary['target_results'] = body['target_results']
            if 'direct_samples' not in report:
                # A sole measurement is round 1. Skips and pooled summaries
                # do not provide individual observations for pairing.
                entries = [item for item in entries if item['attempts_recorded'] == 1]
                for item in entries:
                    item['attempt'] = 1
                summary['attempts_total'] = len(entries)
                summary['attempts_passed'] = sum(item['verdict'] == 'positive' for item in entries)
        if source == 'result_row':
            for raw, item in zip(report.get('samples', []), entries):
                if 'reference_status' in raw:
                    item['integrity'] = ('unverified' if _has_conflicting_markers(raw, item, body['proxy_scheme'])
                                         else raw['reference_status'])
        full.append(entries)
    mismatches = [{'where': key, 'pair': None, 'before': sides[0][key], 'after': sides[1][key]}
                  for key in ('source_format', 'proxy_scheme', 'mode', 'targets') if sides[0][key] != sides[1][key]]
    direct = any(side['source_format'] == 'direct_test' for side in sides)
    profile_changed = any(before.get(key) != after.get(key) for key in ('profile_id', 'profile_revision'))
    limit = 'positions_only' if direct else ('profile_changed' if profile_changed else None)
    if limit:
        mismatches.append(dict(where=limit, pair=None, before=None, after=None))
    if any(t['recorded'] < t['attempts'] for side in sides for t in side.get('target_results', ())):
        mismatches.append(dict(where='missing_attempt_details', pair=None, before=None, after=None))
    old, new = _keyed(full[0]), _keyed(full[1])
    keys = list(old) + [key for key in new if key not in old]
    if all(side['source_format'] == 'direct_test' for side in sides):
        keys.sort(key=lambda slot: (slot[1], slot[0]))
    pairs = []
    for number, key in enumerate(keys, 1):
        left, right = old.get(key), new.get(key)
        reason = limit
        if (not reason and left and right and sides[0]['source_format'] == sides[1]['source_format']
                and _target_differs(before, after, sides[0]['source_format'], left['target'])):
            reason = 'target_changed'
        item = _pair(number, left, right, limit=reason)
        pairs.append(item)
        if item['mismatch'] and item['mismatch'] != limit:
            mismatches.append({'where': item['mismatch'], 'pair': item['pair'],
                               'before': item['target_scheme_before'] if item['mismatch'] == 'target_scheme'
                               else item['before_index'],
                               'after': item['target_scheme_after'] if item['mismatch'] == 'target_scheme'
                               else item['after_index']})
    first = next(({'pair': item['pair'], 'stage': item['first_changed_stage']}
                  for item in pairs if item['first_changed_stage']), None)
    if attempt is not None:
        if type(attempt) is not int or not 1 <= attempt <= len(pairs):
            raise ReportFormatError('attempt_out_of_range')
        shown = [pairs[attempt - 1]]
    else:
        shown = pairs[:MAX_ATTEMPTS_SHOWN]
    result = {
        'schema': COMPARE_SCHEMA, 'version': VERSION, 'lang': lang or i18n.LANG, 'network_used': False,
        'before': sides[0], 'after': sides[1],
        'verdict_changed': sides[0]['verdict'] != sides[1]['verdict'],
        'duration_delta_ms': _delta(sides[0]['duration_ms'], sides[1]['duration_ms']),
        'comparable': not mismatches, 'mismatches': mismatches, 'first_divergence': first,
        'incomplete_reasons': _incomplete(full[0], full[1], lang),
        'pairs_total': len(pairs), 'pairs_changed': sum(item['changed'] for item in pairs),
        'pairs_shown': len(shown), 'pairs': shown,
    }
    if direct:
        result['recorded_replies'] = _recorded_replies(full)
    if include_evidence:
        from . import check_evidence
        result['evidence_comparison'] = check_evidence.compare_evidence(
            before, after, result, lang=lang, attempt=attempt)
    return result


_MISMATCH_NAMES = {
    'source_format': ('разный формат отчёта', 'different report formats'),
    'proxy_scheme': ('разная схема прокси', 'different proxy schemes'),
    'mode': ('разный режим проверки', 'different check modes'),
    'targets': ('разное число целей', 'different numbers of targets'),
    'target_scheme': ('разная схема цели', 'different target schemes'),
    'attempt_missing': ('попытка есть только в одной проверке', 'the attempt exists in only one check'),
    'positions_only': ('В test --json нет идентификаторов целей и профиля. Совпадают только номера позиций. '
                       'Порядок целей и одинаковые условия подтвердить нельзя.',
                       'test --json omits target and profile identities. Positions alone cannot confirm '
                       'matching targets, ordering or conditions.'),
    'profile_changed': ('Профиль или его версия различаются.', 'The profile or revision differs.'),
    'target_changed': ('По этому номеру записаны разные цели.', 'The same position names different targets.'),
    'missing_attempt_details': ('Часть попыток доступна только в сводке.', 'Some attempts have summary data only.'),
}


def _ms_text(value, lang, signed=False):
    if value is None:
        return '—'
    text = f'{value:+g}' if signed else f'{value:g}'
    return _t(f'{text} мс', f'{text} ms', lang)


def _change(before, after, names, lang):
    def name(value):
        return _t(*names[value], lang) if value in names else ('—' if value is None else str(value))
    return name(before) if before == after else f'{name(before)} → {name(after)}'


def _side_line(label, side, lang):
    parts = [label]
    if side['checked_at']:
        parts.append(_t(f'проверено {side["checked_at"]}', f'checked {side["checked_at"]}', lang))
    verdict = _t(f'итог {side["verdict_text"]}', f'result {side["verdict_text"]}', lang)
    if side['code']:
        verdict += f' [{side["code"]}]'
    parts.append(verdict)
    parts.append(_t(f'попыток {side["attempts_total"]}, успешных {side["attempts_passed"]}',
                    f'attempts {side["attempts_total"]}, passed {side["attempts_passed"]}', lang))
    if side['duration_ms'] is not None:
        parts.append(_t(f'длительность {side["duration_ms"]:g} мс', f'duration {side["duration_ms"]:g} ms', lang))
    return ' · '.join(parts)


def render_comparison(comparison, lang=None):
    lang = lang or comparison.get('lang')
    c = comparison
    before, after = c['before'], c['after']
    lines = [_t('Сравнение двух сохранённых проверок (сеть не используется)',
                'Comparison of two saved checks (no network used)', lang),
             _side_line(_t('Первая', 'First', lang), before, lang),
             _side_line(_t('Вторая', 'Second', lang), after, lang)]
    if c['verdict_changed']:
        lines.append(_t(f'Итог изменился: {before["verdict_text"]} → {after["verdict_text"]}',
                        f'Result changed: {before["verdict_text"]} → {after["verdict_text"]}', lang))
    else:
        lines.append(_t(f'Итог не изменился: {after["verdict_text"]}',
                        f'Result unchanged: {after["verdict_text"]}', lang))
    lines.append(_t('Почему (первая): ', 'Why (first): ', lang) + before['reason'])
    lines.append(_t('Почему (вторая): ', 'Why (second): ', lang) + after['reason'])
    if c['duration_delta_ms'] is not None:
        lines.append(_t('Изменение длительности: ', 'Duration change: ', lang)
                     + _ms_text(c['duration_delta_ms'], lang, signed=True))
    if c['comparable']:
        lines.append(_t('Сопоставимость: полная', 'Comparability: full', lang))
    else:
        lines.append(_t('Сопоставимость нарушена:', 'Comparability broken:', lang))
        for item in c['mismatches']:
            where = _t(f'пара {item["pair"]}: ', f'pair {item["pair"]}: ', lang) if item['pair'] else ''
            values = ''
            if item['where'] in ('mode', 'targets', 'source_format', 'proxy_scheme', 'target_scheme'):
                values = f' ({_change(item["before"], item["after"], {}, lang)})'
            lines.append(f'  - {where}{_t(*_MISMATCH_NAMES[item["where"]], lang)}{values}')
    if c.get('recorded_replies'):
        lines.append(_t('Записанные ответы и тайм-ауты по всем целям (первая → вторая)',
                        'Recorded replies and timeouts across all targets (first → second)', lang))
        for row in c['recorded_replies']:
            lines.append(f"  {_reply_label(row, lang)} · {row['before']} → {row['after']}")
    if c['first_divergence']:
        first = c['first_divergence']
        stage = _t(*_STAGE_NAMES[first['stage']], lang)
        lines.append(_t(f'Первое расхождение: пара {first["pair"]}, этап «{stage}»',
                        f'First divergence: pair {first["pair"]}, stage "{stage}"', lang))
    if c['incomplete_reasons']:
        lines.append(_t('Причины неполной проверки (попыток: первая → вторая):',
                        'Reasons the check was incomplete (attempts: first → second):', lang))
        for item in c['incomplete_reasons']:
            lines.append(f'  - {item["before"]} → {item["after"]}: {item["reason"]}')
    lines.append(_t(f'Пары попыток: {c["pairs_total"]}, изменились {c["pairs_changed"]}',
                    f'Attempt pairs: {c["pairs_total"]}, changed {c["pairs_changed"]}', lang))
    results = {'passed': ('успешно', 'passed'), 'failed': ('не пройдена', 'failed')}
    for item in c['pairs']:
        head = _t(f'Пара {item["pair"]}', f'Pair {item["pair"]}', lang)
        if item['target'] is not None:
            head += _t(f' · цель {item["target"] + 1}', f' · target {item["target"] + 1}', lang)
        if item['attempt'] is not None:
            head += _t(f' · попытка {item["attempt"]}', f' · attempt {item["attempt"]}', lang)
        scheme = _change(item['target_scheme_before'], item['target_scheme_after'], {}, lang)
        if scheme != '—':
            head += f' ({scheme})'
        head += ' · ' + _change(item['result_before'], item['result_after'], results, lang)
        for key, label in (('status', 'HTTP'), ('proxy_status', 'CONNECT')):
            if item[key + '_before'] != item[key + '_after']:
                head += f" · {label} " + _change(item[key + '_before'], item[key + '_after'], {}, lang)
        codes = _change(item['code_before'], item['code_after'], {}, lang)
        if codes != '—':
            head += f' [{codes}]'
        if item['total_ms_before'] is not None or item['total_ms_after'] is not None:
            head += (f' · {_ms_text(item["total_ms_before"], lang)} → {_ms_text(item["total_ms_after"], lang)}')
            if item['total_delta_ms'] is not None:
                head += f' ({_ms_text(item["total_delta_ms"], lang, signed=True)})'
        if not item['comparable']:
            head += _t(' · несопоставима', ' · not comparable', lang)
        lines.append(head)
        if item.get('integrity_before') != item.get('integrity_after'):
            labels = {**_INTEGRITY_NAMES, 'changed': ('Ответ отличается от эталона.', 'Response differs from reference.')}
            lines.append('  ' + _change(item['integrity_before'], item['integrity_after'], labels, lang))
        for number, stage in enumerate(item['stages'], 1):
            text = (f'  {number}. {_t(*_STAGE_NAMES[stage["stage"]], lang)}: '
                    f'{_change(stage["before"], stage["after"], _STATE_NAMES, lang)}')
            timing = []
            for key, ru, en in (('elapsed', 'к ', 'at '), ('duration', '', '')):
                old, new = stage[f'{key}_before_ms'], stage[f'{key}_after_ms']
                if old is None and new is None:
                    continue
                part = _t(ru, en, lang) + f'{_ms_text(old, lang)} → {_ms_text(new, lang)}'
                if stage[f'{key}_delta_ms'] is not None:
                    part += f', {_ms_text(stage[f"{key}_delta_ms"], lang, signed=True)}'
                timing.append(part)
            if timing:
                text += f' ({"; ".join(timing)})'
            lines.append(text)
    if c['pairs_shown'] < c['pairs_total']:
        lines.append(_t(f'Показаны первые {c["pairs_shown"]}; выберите пару через --attempt N.',
                        f'First {c["pairs_shown"]} shown; pick a pair with --attempt N.', lang))
    if 'evidence_comparison' in c:
        from . import check_evidence
        lines.append('')
        lines.append(check_evidence.render_comparison(c['evidence_comparison'], lang))
    return '\n'.join(lines)


def _html_comparison_stages(pair, trace, comparable, lang, details):
    from . import check_evidence as evidence
    columns = [('Этап', 'Stage'), ('Первая', 'First'), ('Вторая', 'Second'),
               ('От начала', 'Elapsed'), ('Длительность', 'Duration')]
    title = _t('Сравнение этапов', 'Stage comparison', lang)
    rows = [f'<table><caption>{title}</caption><thead><tr>']
    rows.extend(f'<th scope="col">{_t(*column, lang)}</th>' for column in columns)
    rows.append('</tr></thead><tbody>')
    for number, (stage, marks) in enumerate(zip(pair['stages'], trace['stages']), 1):
        name = _t(*_STAGE_NAMES[stage['stage']], lang)
        rows.append(f'<tr><th scope="row">{number}. {escape(name)}</th>')
        for side in ('before', 'after'):
            if stage[side] is None:
                rows.append('<td>—</td>')
                continue
            status = _t(*_STATE_NAMES[stage[side]], lang)
            basis = _t(*evidence._PROVENANCE_NAMES[marks[side + '_provenance']], lang)
            fields = [status, basis]
            timing = marks[side + '_timing_source']
            if (details and timing != 'none') or timing == 'attempt_total_only':
                fields.append(_t(*evidence._TIMING_SOURCE_NAMES[timing], lang))
            rows.append('<td>' + '<br>'.join(escape(field) for field in fields) + '</td>')
        for key in ('elapsed', 'duration'):
            old, new = stage[key + '_before_ms'], stage[key + '_after_ms']
            delta = stage[key + '_delta_ms']
            values = '—'
            if old is not None or new is not None:
                values = ' → '.join(f'<span class="time">{_ms_text(value, lang)}</span>' for value in (old, new))
            # An attempt total is not an independent stage measurement.
            if comparable and delta is not None and not marks['timing_source_changed']:
                values += f'<br><span class="time">Δ {_ms_text(delta, lang, signed=True)}</span>'
            rows.append(f'<td>{values}</td>')
        rows.append('</tr>')
    rows.append('</tbody></table>')
    return ''.join(rows)


def _html_pair_side(pair, trace, side, label, lang, details):
    from . import check_evidence as evidence
    if pair[side + '_index'] is None:
        return f'<p><strong>{label}</strong> · ' + _t('Нет записи об этой попытке', 'Attempt missing from report', lang) + '</p>'
    item = {key: pair[key + '_' + side] for key in ('kind', 'code', 'result', 'verdict', 'owner', 'status',
                                                    'proxy_status', 'target_scheme', 'total_ms')}
    item.update(target=None, index=pair[side + '_index'], code_recognized=True)
    facts = [_attempt_heading(item, None, lang)]
    if item['result'] == 'failed':
        reason = _special_reason(item, lang)
        if not reason and item['kind'] != 'other':
            reason = _text(item['kind'], item['owner'], item['verdict'], lang, help_code=item['code'])[0]
        if reason:
            facts.append(reason)
    basis = trace['integrity_basis_' + side]
    if basis is not None:
        names = evidence._REFERENCE_REASONS if basis in evidence._REFERENCE_REASONS else _INTEGRITY_NAMES
        facts.append(_t(*names[basis], lang))
    if details:
        facts.append(_t(*evidence._RESPONSE_ORIGIN_TEXT[trace['response_origin_' + side]], lang))
        info = trace.get('handshake_' + side)
        if info and info['provenance'] == 'recorded_mark' and item['code'] not in _TUNNEL_CODES:
            facts.append(evidence.handshake_text(info, lang))
    return f'<p><strong>{label}</strong> · ' + ' · '.join(escape(fact) for fact in facts) + '</p>'


def render_comparison_html(before, after, *, lang=None, attempt=None, include_evidence=False):
    """Printable comparison of two decoded reports. Render only sanitized projections."""
    lang = lang if lang in ('ru', 'en') else i18n.LANG
    c = compare(before, after, lang=lang, attempt=attempt, include_evidence=True)
    evidence = c['evidence_comparison']
    lines = _html_header(_t('Сравнение сохранённых проверок', 'Saved check comparison', lang), lang, comparison=True)
    labels = [('before', _t('Первая', 'First', lang)), ('after', _t('Вторая', 'Second', lang))]
    heading = (_t('Итог изменился', 'Result changed', lang) if c['verdict_changed']
               else _t('Итог не изменился', 'Result unchanged', lang))
    lines.append(f'<section><h2>{heading}</h2>')
    for side, label in labels:
        lines.append('<p><strong>' + escape(_side_line(label, c[side], lang)) + '</strong></p>')
        lines.append('<p>' + escape(c[side]['reason']) + '</p>')
        lines.extend('<p>' + escape(text) + '</p>' for text in _target_lines(c[side], lang))
        if include_evidence:
            lines.append('<p>' + escape(evidence['failure_separation'][side]['summary']) + '</p>')
    if c['comparable'] and c['duration_delta_ms'] is not None:
        lines.append('<p>' + _t('Изменение длительности ', 'Duration change ', lang)
                     + _ms_text(c['duration_delta_ms'], lang, signed=True) + '</p>')
    total, shown, changed = c['pairs_total'], c['pairs_shown'], c['pairs_changed']
    if 'recorded_replies' in c:
        summary = _t(f'Показано позиций {shown} из {total}. Разные результаты в {changed} позициях с двумя записями.',
                     f'Showing {shown} of {total} positions. Differing results at {changed} positions with both records.', lang)
    else:
        summary = _t(f'Всего пар {total}. Показано {shown}. Пар с изменениями помимо времени {changed}.',
                     f'Showing {shown} of {total} pairs. Pairs with changes other than timing: {changed}.', lang)
    lines.append('<p>' + summary + '</p>')
    if shown < total:
        lines.append('<p>' + _t('Чтобы увидеть другую позицию, укажите её номер через --attempt N.',
                                'Use --attempt N to display another position.', lang) + '</p>')
    mismatches = {m['where'] for m in c['mismatches']}
    if mismatches:
        lines.append('<p><strong>' + _t('Ограничения сравнения', 'Comparison limits', lang) + '</strong></p><ul>')
        lines.extend('<li>' + _t(*_MISMATCH_NAMES[key], lang) + '</li>' for key in MISMATCHES if key in mismatches)
        lines.append('</ul>')
    if total and 'recorded_replies' not in c:
        lines.append('<p>' + _t('Время указано для первой и второй проверок. Δ — вторая минус первая. '
                                'Прочерк означает отсутствие данных. Сравнение идёт по номерам целей и попыток.',
                                'Times are shown in first → second order. Δ is second minus first. A dash means no data. '
                                'Pairing uses target and attempt numbers.', lang) + '</p>')
    lines.append('</section>')
    common = not any(m['pair'] is None for m in c['mismatches'])
    if c.get('recorded_replies'):
        title = _t('Записанные ответы и тайм-ауты по всем целям', 'Recorded replies and timeouts across all targets', lang)
        lines.append(f'<section><h2>{title}</h2>')
        lines.append('<p>' + _t('Учитываются только отдельные записи. Для HTTP-ответов источник не подтверждён.',
                                'Counts use individual records only. HTTP response origin is unverified.', lang) + '</p>')
        lines.append('<table><thead><tr><th scope="col">' + _t('Наблюдение', 'Observation', lang) + '</th>')
        lines.extend(f'<th scope="col">{label}</th>' for _, label in labels)
        lines.append('</tr></thead><tbody>')
        for row in c['recorded_replies']:
            lines.append(f'<tr><th scope="row">{escape(_reply_label(row, lang))}</th>'
                         f'<td>{row["before"]}</td><td>{row["after"]}</td></tr>')
        lines.append('</tbody></table></section>')
    for pair, trace in zip(c['pairs'], evidence['stage_trace']['pairs']):
        number = pair['pair']
        heading = (_t(f'Позиция {number}', f'Position {number}', lang) if 'recorded_replies' in c
                   else _t(f'Пара {number}', f'Pair {number}', lang))
        if pair['target'] is not None:
            heading += _t(f' · цель {pair["target"] + 1}', f' · target {pair["target"] + 1}', lang)
        if pair['attempt'] is not None:
            heading += _t(f' · раунд {pair["attempt"]}', f' · round {pair["attempt"]}', lang)
        lines.append(f'<section><h2>{heading}</h2>')
        for side, label in labels:
            lines.append(_html_pair_side(pair, trace, side, label, lang, include_evidence))
        comparable = common and pair['comparable']
        if not comparable:
            lines.append('<p>' + _t('Сопоставимость не подтверждена. Разница времени не показана.',
                                    'Comparability is unconfirmed. Timing differences are withheld.', lang) + '</p>')
        elif pair['first_changed_stage']:
            stage = _t(*_STAGE_NAMES[pair['first_changed_stage']], lang)
            lines.append('<p>' + _t(f'Первое различие статусов на этапе «{stage}».',
                                    f'First status difference at “{stage}”.', lang) + '</p>')
        if comparable and pair['total_delta_ms'] is not None:
            lines.append('<p>' + _t('Изменение времени попытки ', 'Attempt time change ', lang)
                         + _ms_text(pair['total_delta_ms'], lang, signed=True) + '</p>')
        lines.append(_html_comparison_stages(pair, trace, comparable, lang, include_evidence))
        lines.append('</section>')
    lines.append('</main></body></html>')
    return '\n'.join(lines)


_ERRORS = {
    'html_conflict': ('Для --html нужен новый файл без --json.',
                      'Use --html with a new file and without --json.'),
    'html_exists': ('Файл уже существует. Выберите новое имя.', 'The file already exists. Choose a new name.'),
    'html_unwritable': ('Не удалось записать HTML-отчёт.', 'Could not write the HTML report.'),
    'unreadable': ('Не удалось прочитать файл отчёта.', 'Could not read the report file.'),
    'too_large': ('Файл отчёта больше 8 МиБ.', 'The report file is larger than 8 MiB.'),
    'invalid_json': ('Файл отчёта не является корректным JSON в UTF-8.',
                     'The report file is not valid UTF-8 JSON.'),
    'not_single_check': ('В массиве должна быть ровно одна проверка.',
                         'The array must hold exactly one check.'),
    'unsupported_format': ('Это не отчёт одной проверки: нужна строка результата или PlanOutcome.',
                           'This is not a single-check report: expected a result row or a PlanOutcome.'),
    'invalid_samples': ('Поле samples должно быть списком.', 'The samples field must be a list.'),
    'invalid_sample': ('Каждая попытка должна быть объектом с логическим полем ok.',
                       'Each attempt must be an object with a boolean ok field.'),
    'invalid_target': ('Каждая цель должна быть объектом с логическим полем ok.',
                       'Each target must be an object with a boolean ok field.'),
    'invalid_verdict': ('Поле ok должно быть логическим.', 'The ok field must be a boolean.'),
    'attempt_out_of_range': ('Такой попытки нет в отчёте.', 'The report has no such attempt.'),
    'stdin_twice': ('Стандартный ввод можно указать только для одного отчёта.',
                    'Standard input can be used for only one report.'),
}


def error_message(code, lang=None):
    return _t(*_ERRORS.get(code, _ERRORS['unsupported_format']), lang)


def main(argv=None):
    i18n.utf8_output()
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.check_explanation',
        description=_t('Объяснить одну сохранённую проверку без сетевых обращений.',
                       'Explain one saved check without network access.', None))
    parser.add_argument('report', help=_t('JSON-файл отчёта или - для stdin', 'report JSON file or - for stdin', None))
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--html', metavar='FILE', help=_t(
        'сохранить печатный отчёт в новый HTML-файл без --json',
        'save a printable report to a new HTML file without --json', None))
    parser.add_argument('--lang', choices=('ru', 'en'))
    parser.add_argument('--attempt', type=int)
    parser.add_argument('--compare', metavar='PATH',
                        help=_t('второй сохранённый отчёт того же формата для сравнения',
                                'a second saved report of the same format to compare with', None))
    parser.add_argument('--evidence', action='store_true',
                        help=_t('добавить подробную диагностику доказательств, анонимности и стадий',
                                'include detailed evidence, anonymity and stage-mark diagnostics', None))
    args = parser.parse_args(argv)
    lang = args.lang or i18n.LANG
    schema, failed_input = (COMPARE_SCHEMA if args.compare is not None else SCHEMA), 'report'
    try:
        if args.html is not None and (args.json or args.html in ('', '-')):
            raise ReportFormatError('html_conflict')
        if args.compare == '-' and args.report == '-':
            failed_input = 'compare'
            raise ReportFormatError('stdin_twice')
        first = load_report(args.report)
        if args.compare is not None:
            failed_input = 'compare'
            second = load_report(args.compare)
            failed_input = None
        if args.html is not None:
            options = dict(lang=lang, attempt=args.attempt, include_evidence=args.evidence)
            document = (render_html(first, **options) if args.compare is None
                        else render_comparison_html(first, second, **options))
            _write_html(args.html, document)
            print(_t('HTML-отчёт сохранён.', 'HTML report saved.', lang))
            return 0
        if args.compare is None:
            result = explain(first, lang=lang, attempt=args.attempt, include_evidence=args.evidence)
        else:
            result = compare(first, second, lang=lang, attempt=args.attempt, include_evidence=args.evidence)
    except ReportFormatError as exc:
        message = error_message(exc.code, lang)
        if failed_input == 'compare':
            message = _t('Второй отчёт (--compare): ', 'Second report (--compare): ', lang) + message
        if args.json:
            body = {'schema': schema, 'version': VERSION, 'error': exc.code, 'message': message}
            if args.compare is not None and failed_input:
                body['input'] = failed_input
            print(json.dumps(body, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.compare is None:
        print(render(result, lang))
    else:
        print(render_comparison(result, lang))
    return 0


if __name__ == '__main__':
    sys.exit(main())
