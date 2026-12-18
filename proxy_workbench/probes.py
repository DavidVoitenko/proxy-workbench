"""Honest check modes, measurement arithmetic and probe parameter validation.

This module is a leaf.  It owns no database, no source fetching and no network
code of its own: every socket call goes through an injected ``Transport`` and
every duration through an injected ``Clock``.  ``proxytool.py`` stays the single
network entry point, and the integration
wires its own transport to :func:`run_plan` / :func:`run_speed_test`.

Scope: F01 (check modes), F07 (advanced parameters), F20 (measurements) and
defects 13 (judge validation before ``elite``), 14 (DNSBL reverse and outcomes)
and 15 (speed window and insufficient sample).

Two rules run through the whole module:

* an endpoint is only a working proxy when a *transfer* happened, so the mode
  declares the strongest evidence it can ever produce and nothing is promoted
  above it (F01 acceptance: a TCP-only endpoint is not a transferring proxy);
* a measurement that did not complete stays ``unknown``/``insufficient`` and
  never produces a number, a level or a clean verdict.
"""
from __future__ import annotations

import asyncio
import hashlib
import inspect as inspect
import ipaddress as ipaddress
import json
import math
import re
import time
from dataclasses import dataclass, replace
from urllib.parse import parse_qs, urljoin, urlsplit

# Preserve the original probe imports for transports, profiles and clients.
from .probe_contract import (
    E_VALIDATION_SCHEMA, E_VALIDATION_FIELD, E_VALIDATION_UNKNOWN_FIELD,
    E_VALIDATION_ANONYMITY_REQUIRED, E_VALIDATION_SCOPE, E_VALIDATION_TARGET_UNSAFE,
    E_VALIDATION_RETRY_UNSAFE, E_LIMIT_BUDGET, UNREACHABLE, CONNECT_TIMEOUT as CONNECT_TIMEOUT,
    HANDSHAKE_TIMEOUT as HANDSHAKE_TIMEOUT, HANDSHAKE_PROTOCOL as HANDSHAKE_PROTOCOL,
    READ_TIMEOUT as READ_TIMEOUT, WHOLE_PROBE_TIMEOUT, DNS_ERROR as DNS_ERROR,
    INVALID_PROXY as INVALID_PROXY, BODY_TOO_LARGE, BODY_TOO_SMALL, CONTENT_MISMATCH, HASH_MISMATCH,
    CONTENT_TYPE, JSON_ASSERT, REDIRECT_LOOP, REDIRECT_TOO_MANY, JUDGE_INVALID as JUDGE_INVALID,
    JUDGE_CHALLENGE as JUDGE_CHALLENGE, JUDGE_UNVERIFIED as JUDGE_UNVERIFIED,
    NO_DNSBL_ZONES as NO_DNSBL_ZONES, DNSBL_TIMEOUT as DNSBL_TIMEOUT, DNSBL_ERROR as DNSBL_ERROR,
    DNSBL_QUOTA as DNSBL_QUOTA, DNSBL_ACCESS as DNSBL_ACCESS,
    INSUFFICIENT_SAMPLE as INSUFFICIENT_SAMPLE, BUDGET_EXHAUSTED as BUDGET_EXHAUSTED,
    TARGET_UNAVAILABLE, WS_HANDSHAKE as WS_HANDSHAKE, WS_NOT_UPGRADED as WS_NOT_UPGRADED,
    WS_PONG_MISSING as WS_PONG_MISSING, WS_CLOSED as WS_CLOSED,
    CONNECTION_SHORT as CONNECTION_SHORT, CONNECTION_CLOSED as CONNECTION_CLOSED,
    MEDIA_MANIFEST_FAILED as MEDIA_MANIFEST_FAILED, MEDIA_NO_MANIFEST as MEDIA_NO_MANIFEST,
    MEDIA_SEGMENT_FAILED as MEDIA_SEGMENT_FAILED, MEDIA_SEGMENT_SHORT as MEDIA_SEGMENT_SHORT,
    TRANSPORT_MISSING, MEASUREMENT_CODES, CAPABILITY_STAGES as CAPABILITY_STAGES, STAGES,
    RETRYABLE_CODES, TARGET_FAILURE_CODES, ProbeError, Clock, SystemClock, ProbeRequest,
    ProbeResponse, TargetOutcome, PlanOutcome,
)
from .probe_targets import (
    DNS_MODES, SCOPES as SCOPES, METHODS as METHODS, IDEMPOTENT_METHODS, MAX_TARGETS,
    MAX_BASIC_PROBES, MAX_REDIRECTS as MAX_REDIRECTS, Limit, LIMITS,
    DEFAULT_OPTIONS as DEFAULT_OPTIONS, PRESETS, PRESET_ALIASES, PRESET_NAMES, resolve_preset,
    presets_manifest, _number as _number, _choice as _choice, _reject_unknown, ProbeOptions,
    validate_options, TimeBudget, time_budget, plan_attempts, body_budget, SAFE_HEADERS,
    SECRET_HEADERS as SECRET_HEADERS, JSON_OPS as JSON_OPS, JSON_TYPES as JSON_TYPES,
    _REDIRECT_STATUSES, _DATE_RE as _DATE_RE, _MEDIA_TYPE_RE as _MEDIA_TYPE_RE, build_ssl_context,
    SecretRef, TargetProfile, _validate_url as _validate_url,
    _validate_json_assertions as _validate_json_assertions, validate_target,
)
from .probe_speed import (
    SpeedTarget, validate_speed_timeout, validate_speed_target, SpeedLimits, SPEED_LIMITS,
    TransferTrace, SpeedMeasurement, measure_speed, comparable_speed, mixed_speed_connections,
    download_kwargs as download_kwargs, run_speed_test,
)
from .probe_judge import (
    ANONYMITY_LEVELS, MIN_LEVELS as MIN_LEVELS, LEVEL_RANK as LEVEL_RANK,
    PROXY_REVEALING_HEADERS as PROXY_REVEALING_HEADERS, _HEADER_PATTERNS as _HEADER_PATTERNS,
    _IPV4 as _IPV4, _IPV6 as _IPV6, _EXIT_IP as _EXIT_IP, _CHALLENGE_MARKERS as _CHALLENGE_MARKERS,
    JudgeSpec, validate_judge_spec, validate_min_level, require_anonymity, extract_addresses,
    looks_like_challenge, reveal_signals, labelled_exit_address, AnonymityOutcome, classify_echo,
    anonymity_allows,
)
from .probe_dnsbl import (
    DNSBL_STATUSES, reverse_ip, reverse_host, DnsblZone, generic_zone, validate_dnsbl_zones,
    DnsAnswer, _match_code as _match_code, ZoneOutcome, classify_dnsbl, DnsblReport, DnsQueryError,
    check_dnsbl, dnsbl_blocks,
)
from .probe_capabilities import (
    WEBSOCKET_LIMITS as WEBSOCKET_LIMITS, DURATION_LIMITS as DURATION_LIMITS,
    MEDIA_LIMITS as MEDIA_LIMITS, CAPABILITY_KINDS, CAPABILITY_LIMITS, CAPABILITY_DEFAULTS,
    CAPABILITY_STATES, CapabilitySpec, validate_capability, validate_capabilities,
    capabilities_manifest, CapabilityOutcome, WsTrace, HoldTrace, summarize_websocket,
    summarize_duration, _HLS_SEGMENT as _HLS_SEGMENT, parse_media_manifest, run_websocket,
    run_duration, run_media, CAPABILITIES, capability_matrix,
)

__all__ = [
    # errors
    'ProbeError', 'E_VALIDATION_SCHEMA', 'E_VALIDATION_FIELD', 'E_VALIDATION_UNKNOWN_FIELD',
    'E_VALIDATION_ANONYMITY_REQUIRED', 'E_VALIDATION_SCOPE', 'E_VALIDATION_TARGET_UNSAFE',
    'E_VALIDATION_RETRY_UNSAFE', 'E_LIMIT_BUDGET',
    'MEASUREMENT_CODES', 'STAGES', 'TARGET_FAILURE_CODES',
    # modes
    'MODES', 'EVIDENCE', 'Mode', 'resolve_mode', 'evidence_for', 'is_working', 'evidence_at_least',
    # options and targets
    'Limit', 'LIMITS', 'ProbeOptions', 'validate_options', 'TimeBudget', 'plan_attempts', 'body_budget',
    'PRESETS', 'PRESET_NAMES', 'PRESET_ALIASES', 'resolve_preset', 'presets_manifest',
    'SecretRef', 'TargetProfile', 'validate_target', 'MAX_TARGETS', 'SAFE_HEADERS',
    'DNS_MODES', 'build_ssl_context', 'SpeedTarget', 'validate_speed_target', 'validate_speed_timeout',
    # basic probes
    'BASIC_PROBES', 'basic_profiles', 'fallback_chain', 'MAX_BASIC_PROBES', 'probes_manifest',
    'ProbePlan', 'build_plan', 'plan_digest',
    # execution
    'Clock', 'SystemClock', 'ProbeRequest', 'ProbeResponse', 'TargetOutcome', 'PlanOutcome',
    'run_probe', 'run_stage', 'run_plan', 'check_targets', 'BasicSummary', 'summarize_basic',
    'target_failure_signal', 'evaluate_response', 'check_json_assertions', 'plan_digest',
    # speed
    'SpeedLimits', 'SPEED_LIMITS', 'TransferTrace', 'SpeedMeasurement', 'measure_speed',
    'run_speed_test', 'comparable_speed', 'mixed_speed_connections',
    # anonymity
    'JudgeSpec', 'validate_judge_spec', 'AnonymityOutcome', 'classify_echo', 'require_anonymity',
    'validate_min_level', 'anonymity_allows', 'ANONYMITY_LEVELS', 'extract_addresses',
    # dnsbl
    'reverse_ip', 'DnsblZone', 'DnsAnswer', 'ZoneOutcome', 'DnsblReport', 'classify_dnsbl',
    'check_dnsbl', 'dnsbl_blocks', 'generic_zone', 'validate_dnsbl_zones', 'DnsQueryError', 'DNSBL_STATUSES',
    'reverse_host', 'reveal_signals', 'looks_like_challenge', 'labelled_exit_address', 'STAGES',
    # recheck
    'RecheckItem', 'plan_recheck',
    # capability matrix and the self-hosted reference probe
    'CAPABILITIES', 'capability_matrix', 'serve_reference_probe',
    'REFERENCE_PROBE_MAX_BYTES', 'reference_probe_targets', 'time_budget',
    # bounded capabilities
    'CAPABILITY_KINDS', 'CAPABILITY_LIMITS', 'CAPABILITY_DEFAULTS', 'CAPABILITY_STATES',
    'CapabilitySpec', 'validate_capability', 'validate_capabilities', 'capabilities_manifest',
    'CapabilityOutcome', 'WsTrace', 'HoldTrace', 'parse_media_manifest',
    'summarize_websocket', 'summarize_duration',
    'run_capability', 'run_capabilities', 'run_websocket', 'run_duration', 'run_media',
    'TRANSPORT_MISSING', 'reference_probe_capabilities',
]


# --------------------------------------------------------------------------
# check modes and the evidence ladder
# --------------------------------------------------------------------------

COLLECT_ONLY = 'collect_only'
TCP = 'tcp'
HANDSHAKE = 'handshake'
BASIC = 'basic'
SERVICES = 'services'
CUSTOM = 'custom'
RECHECK = 'recheck'
MONITOR = 'monitor'

# Strongest evidence first.  Nothing may claim a level above the one its mode
# can measure (F01: "TCP-only endpoint не считается передающим HTTP proxy").
EVIDENCE = ('none', 'collected', 'tcp_open', 'handshake_ok', 'transfer_ok')
_EVIDENCE_RANK = {name: index for index, name in enumerate(EVIDENCE)}

MODES = (COLLECT_ONLY, TCP, HANDSHAKE, BASIC, SERVICES, CUSTOM, RECHECK, MONITOR)

_ALIASES = {
    'collect': COLLECT_ONLY, 'collect_only': COLLECT_ONLY, 'collect-only': COLLECT_ONLY,
    'only_collect': COLLECT_ONLY, 'только_собрать': COLLECT_ONLY,
    'tcp': TCP, 'reachable': TCP, 'reachability': TCP, 'tcp_open': TCP, 'доступность': TCP,
    'handshake': HANDSHAKE, 'protocol': HANDSHAKE, 'protocol_handshake': HANDSHAKE, 'протокол': HANDSHAKE,
    'basic': BASIC, 'https': BASIC, 'basic_transfer': BASIC, 'базовый': BASIC,
    'services': SERVICES, 'service': SERVICES, 'наборы': SERVICES,
    'custom': CUSTOM, 'profile': CUSTOM, 'custom_profile': CUSTOM, 'свой_профиль': CUSTOM,
    'recheck': RECHECK, 're-check': RECHECK, 'recheck_passing': RECHECK, 'перепроверка': RECHECK,
    'monitor': MONITOR, 'monitoring': MONITOR, 'watch': MONITOR, 'pool': MONITOR, 'мониторинг': MONITOR,
}

_BASE_MODES = (COLLECT_ONLY, TCP, HANDSHAKE, BASIC, SERVICES, CUSTOM)
_MEASURING_MODES = (TCP, HANDSHAKE, BASIC, SERVICES, CUSTOM)


@dataclass(frozen=True)
class Mode:
    """One user-facing check mode and the strongest claim it can support."""

    name: str
    evidence: str
    network: bool
    needs_targets: bool
    checks_transfer: bool
    monitoring: bool = False
    base: str | None = None
    description: str = ''
    # What the user actually picked.  ``monitor`` and ``recheck`` resolve to
    # their base mode, so without this a row could not say which job mode ran
    # it (F01: мониторинг — режим задания, а не новый вердикт).
    requested: str = ''

    @property
    def collects_only(self) -> bool:
        return self.name == COLLECT_ONLY

    @property
    def is_measurement(self) -> bool:
        return self.name in _MEASURING_MODES

    def to_public(self) -> dict:
        return {'name': self.name, 'evidence': self.evidence, 'network': self.network,
                'needs_targets': self.needs_targets, 'checks_transfer': self.checks_transfer,
                'monitoring': self.monitoring, 'base': self.base,
                'requested': self.requested or self.name, 'description': self.description}


_MODE_SPECS = {
    COLLECT_ONLY: dict(evidence='collected', network=False, needs_targets=False, checks_transfer=False,
                       description='Собрать адреса без сетевых проверок: результат не доказывает работоспособность.'),
    TCP: dict(evidence='tcp_open', network=True, needs_targets=False, checks_transfer=False,
              description='TCP-доступность адреса: доказывает, что порт принимает соединение, но не передачу.'),
    HANDSHAKE: dict(evidence='handshake_ok', network=True, needs_targets=False, checks_transfer=False,
                    description='Рукопожатие протокола прокси (HTTP CONNECT или SOCKS): прокси говорит на языке протокола.'),
    BASIC: dict(evidence='transfer_ok', network=True, needs_targets=True, checks_transfer=True,
                description='Базовая передача HTTP/HTTPS через встроенные небольшие probes без ввода URL.'),
    SERVICES: dict(evidence='transfer_ok', network=True, needs_targets=True, checks_transfer=True,
                   description='Проверка выбранных наборов сервисов по определениям каталога.'),
    CUSTOM: dict(evidence='transfer_ok', network=True, needs_targets=True, checks_transfer=True,
                 description='Собственный target-профиль с явными целями и параметрами.'),
}


def resolve_mode(name, *, base=None, monitoring=False) -> Mode:
    """Normalize a mode name, including the two derived modes.

    ``recheck`` re-measures with the mode the stored profile used and
    ``monitor`` is a job/pool mode that re-runs another mode.  Neither one adds
    a verdict of its own: the evidence level is exactly the base mode's, and
    ``monitoring`` is only a flag the scheduler and pools read.
    """
    if not isinstance(name, str) or not name.strip():
        raise ProbeError(E_VALIDATION_FIELD, 'Режим проверки: нужна строка.')
    key = _ALIASES.get(name.strip().lower().replace(' ', '_'))
    if key is None:
        raise ProbeError(E_VALIDATION_FIELD,
                         f'Неизвестный режим проверки: {name}. Доступно: {", ".join(MODES)}.')
    if key == RECHECK:
        base_key = _ALIASES.get(str(base or BASIC).strip().lower().replace(' ', '_'), BASIC)
        if base_key not in _MEASURING_MODES:
            raise ProbeError(E_VALIDATION_FIELD,
                             'Повторная проверка измеряет, а не собирает: нужен базовый режим из '
                             f'{", ".join(_MEASURING_MODES)}.')
        return Mode(name=RECHECK, base=base_key, monitoring=False, requested=RECHECK,
                    **_MODE_SPECS[base_key])
    if key == MONITOR:
        if not monitoring:
            # ``monitor`` without a base is the pool controller itself: it
            # re-runs the job's own mode, never a new kind of verdict.
            monitoring = True
        base_key = _ALIASES.get(str(base or '').strip().lower().replace(' ', '_'))
        if base_key not in _MEASURING_MODES:
            raise ProbeError(E_VALIDATION_FIELD,
                             'Мониторинг — режим задания или пула: укажите базовый режим из '
                             f'{", ".join(_MEASURING_MODES)}, иначе нечем измерять.')
        spec = _MODE_SPECS[base_key]
        return Mode(name=base_key, base=base_key, monitoring=True, requested=MONITOR, **spec)
    if base not in (None, '', key):
        raise ProbeError(E_VALIDATION_FIELD, f'Режим {key} не принимает базовый режим.')
    if monitoring:
        raise ProbeError(E_VALIDATION_FIELD, 'Мониторинг задаётся режимом monitor, а не флагом у другого режима.')
    return Mode(name=key, base=key, monitoring=False, **_MODE_SPECS[key])


def evidence_at_least(evidence, minimum) -> bool:
    return _EVIDENCE_RANK.get(evidence, -1) >= _EVIDENCE_RANK.get(minimum, 0)


def _effective_mode(outcome) -> str | None:
    """The mode whose evidence ladder applies to a finished outcome.

    ``recheck`` and ``monitor`` are wrappers: the evidence comes from the base
    mode they re-run.  Reading them as their own name would find no spec and
    report ``none`` even for a completed transfer.
    """
    name = getattr(outcome, 'mode', None)
    if name in (RECHECK, MONITOR):
        base = getattr(outcome, 'base', None) or getattr(outcome, 'mode_base', None)
        return base if base in _MEASURING_MODES else None
    return name


def evidence_for(outcome) -> str:
    """Evidence a finished probe actually earned, never more than its mode allows.

    A TCP or handshake mode can only ever reach its own level, and a transfer
    mode reaches ``transfer_ok`` only when a target actually answered through
    the proxy.
    """
    if not getattr(outcome, 'ok', False):
        return 'none'
    spec = _MODE_SPECS.get(_effective_mode(outcome))
    if spec is None:
        return 'none'
    if not spec['checks_transfer']:
        return spec['evidence']
    return 'transfer_ok' if any(item.ok for item in (getattr(outcome, 'targets', ()) or ())) else 'none'


def is_working(outcome) -> bool:
    """True only for a measurement that carried a payload through the proxy."""
    return bool(getattr(outcome, 'ok', False)) and evidence_for(outcome) == 'transfer_ok'


# --------------------------------------------------------------------------
# built-in basic probes
# --------------------------------------------------------------------------

# Small, validation-carrying probes a newcomer gets without typing a URL.
# The definitions are IANA documentation endpoints, they are small, and the
# body budget per probe is 64 KiB, so "basic" never turns into load on a demo
# endpoint.  ``verified_at`` stays None until a human checks the definition
# against a real answer: F01 asks for the honest label, not for a promise.
BASIC_PROBES = (
    {'id': 'basic-https-example', 'name': 'Example Domain (HTTPS через CONNECT)', 'kind': 'basic',
     'url': 'https://example.com/', 'statuses': [200], 'content_type': 'text/html',
     'contains': 'Example Domain', 'min_body_bytes': 64, 'max_body_bytes': 65_536,
     'definition_version': 1, 'verified_at': None},
    {'id': 'basic-http-example', 'name': 'Example Domain (обычный HTTP)', 'kind': 'basic',
     'url': 'http://example.com/', 'statuses': [200], 'content_type': 'text/html',
     'contains': 'Example Domain', 'min_body_bytes': 64, 'max_body_bytes': 65_536,
     'definition_version': 1, 'verified_at': None},
    {'id': 'basic-iana-reserved', 'name': 'IANA: зарезервированные домены', 'kind': 'basic',
     'url': 'https://www.iana.org/domains/reserved', 'statuses': [200], 'content_type': 'text/html',
     'contains': 'reserved', 'min_body_bytes': 64, 'max_body_bytes': 65_536,
     'definition_version': 1, 'verified_at': None},
)


def basic_profiles() -> tuple[TargetProfile, ...]:
    return tuple(validate_target(item) for item in BASIC_PROBES)


def fallback_chain(profiles, limit=2) -> tuple[TargetProfile, ...]:
    """The primary probe plus at most ``limit`` validated fallbacks.

    The chain is bounded on purpose: an unreachable neutral target must not turn
    into a sweep over the whole list for every candidate proxy.
    """
    if limit < 0:
        raise ProbeError(E_VALIDATION_FIELD, 'fallback: limit не может быть отрицательным.')
    chain = tuple(profiles)
    if not chain:
        raise ProbeError(E_VALIDATION_FIELD, 'fallback: пустой список проб.')
    if len(chain) > MAX_BASIC_PROBES:
        raise ProbeError(E_VALIDATION_FIELD, f'Базовый набор ограничен {MAX_BASIC_PROBES} пробами.')
    return chain[:limit + 1]


def probes_manifest() -> dict:
    """What the built-in probes are and how well they are confirmed."""
    items = []
    for profile in basic_profiles():
        value = profile.to_public()
        value['verified'] = bool(profile.verified_at)
        items.append(value)
    return {'version': 1, 'probes': items,
            'note': 'Встроенные probes описаны явно; дата проверки определения проставляется после ручной сверки ответа.',
            'max_body_bytes_per_probe': max(item['max_body_bytes'] for item in items),
            'verified_count': sum(1 for item in items if item['verified'])}


# --------------------------------------------------------------------------
# one target: attempts, redirects and assertions
# --------------------------------------------------------------------------


def _header_matches(content_type, expected) -> bool:
    if not content_type:
        return False
    actual = content_type.split(';', 1)[0].strip().lower()
    wanted = expected.split(';', 1)[0].strip().lower()
    return actual == wanted or actual.startswith(wanted + '+')


def _json_type(value) -> str:
    if isinstance(value, bool):
        return 'boolean'
    if isinstance(value, (int, float)):
        return 'number'
    if isinstance(value, str):
        return 'string'
    if isinstance(value, list):
        return 'array'
    if isinstance(value, dict):
        return 'object'
    if value is None:
        return 'null'
    return 'unknown'


def _json_path(document, path):
    current = document
    for part in path.split('.'):
        if isinstance(current, list):
            if not re.fullmatch(r'-?\d+', part):
                raise KeyError(path)
            index = int(part)
            if not -len(current) <= index < len(current):
                raise KeyError(path)
            current = current[index]
        elif isinstance(current, dict):
            current = current[part]
        else:
            raise KeyError(path)
    return current


def _json_equal(actual, expected):
    """Compare JSON values without treating booleans as numbers, even inside containers."""
    if _json_type(actual) != _json_type(expected):
        return False
    if isinstance(actual, list):
        return len(actual) == len(expected) and all(_json_equal(a, b) for a, b in zip(actual, expected))
    if isinstance(actual, dict):
        return actual.keys() == expected.keys() and all(_json_equal(actual[k], expected[k]) for k in actual)
    return actual == expected


def _finite_json_float(text):
    value = float(text)
    if not math.isfinite(value):
        raise ValueError('non-finite JSON number')
    return value


def check_json_assertions(body, assertions):
    """Returns ``(ok, detail)``; a body that is not JSON fails the assertion."""
    if not assertions:
        return True, None
    try:
        document = json.loads(body.decode('utf-8'), parse_float=_finite_json_float, parse_constant=_finite_json_float)
    except (ValueError, RecursionError):
        return False, 'body is not valid JSON'
    for assertion in assertions:
        try:
            value = _json_path(document, assertion['path'])
        except (KeyError, IndexError, TypeError):
            if assertion['op'] == 'exists':
                return False, f"{assertion['path']}: поля нет"
            if assertion['op'] in ('not_equals', 'min', 'max', 'contains'):
                value = None
            else:
                return False, f"{assertion['path']}: поля нет"
        op = assertion['op']
        if op == 'exists':
            continue
        if op == 'equals' and not _json_equal(value, assertion['value']):
            return False, f"{assertion['path']} != {assertion['value']!r}"
        if op == 'not_equals' and _json_equal(value, assertion['value']):
            return False, f"{assertion['path']} == {assertion['value']!r}"
        if op == 'type' and _json_type(value) != assertion.get('value'):
            return False, f"{assertion['path']}: тип {_json_type(value)}"
        if op == 'contains':
            expected = assertion['value']
            if isinstance(value, str) and isinstance(expected, str):
                if expected not in value:
                    return False, f"{assertion['path']}: нет {expected!r}"
            elif isinstance(value, list):
                if not any(_json_equal(item, expected) for item in value):
                    return False, f"{assertion['path']}: нет {expected!r}"
            else:
                return False, f"{assertion['path']}: contains неприменим к типу {_json_type(value)}"
        if op == 'min' and (isinstance(value, bool) or not isinstance(value, (int, float)) or value < assertion['value']):
            return False, f"{assertion['path']} < {assertion['value']}"
        if op == 'max' and (isinstance(value, bool) or not isinstance(value, (int, float)) or value > assertion['value']):
            return False, f"{assertion['path']} > {assertion['value']}"
    return True, None


def evaluate_response(target: TargetProfile, response: ProbeResponse, *, body_limit=None) -> TargetOutcome:
    """Assert one answer.  The order is fixed so a failure is reproducible.

    ``body_limit`` is the effective budget (:func:`body_budget`); without it a
    direct call uses the target's own limit.
    """
    limit = target.max_body_bytes if body_limit is None else int(body_limit)
    common = dict(target_id=target.id, status=response.status, url=response.url or target.url,
                  bytes=len(response.body or b''), connect_ms=response.connect_ms,
                  handshake_ms=response.handshake_ms, ttfb_ms=response.ttfb_ms,
                  transfer_ms=response.transfer_ms, total_ms=response.total_ms,
                  body_limit=limit)
    if response.code:
        return TargetOutcome(ok=False, code=response.code, stage=response.stage or 'target', **common)
    if response.status not in target.statuses:
        return TargetOutcome(ok=False, code=f'HTTP_{response.status}', stage='target', **common)
    body = response.body or b''
    if target.content_type and not _header_matches(response.header('content-type'), target.content_type):
        return TargetOutcome(ok=False, code=CONTENT_TYPE, stage='assert',
                             detail=f"ожидался {target.content_type}, получен {response.header('content-type')!r}", **common)
    if len(body) > limit:
        return TargetOutcome(ok=False, code=BODY_TOO_LARGE, stage='assert',
                             detail=f"тело {len(body)} байт при лимите {limit}", **common)
    if len(body) < target.min_body_bytes:
        return TargetOutcome(ok=False, code=BODY_TOO_SMALL, stage='assert',
                             detail=f"тело {len(body)} байт при минимуме {target.min_body_bytes}", **common)
    if target.contains is not None and target.contains.encode() not in body:
        return TargetOutcome(ok=False, code=CONTENT_MISMATCH, stage='assert',
                             detail='нет ожидаемой подстроки', **common)
    if target.not_contains is not None and target.not_contains.encode() in body:
        return TargetOutcome(ok=False, code=CONTENT_MISMATCH, stage='assert',
                             detail=f'ответ содержит запрещённую подстроку {target.not_contains!r}', **common)
    if target.sha256 and hashlib.sha256(body).hexdigest() != target.sha256:
        return TargetOutcome(ok=False, code=HASH_MISMATCH, stage='assert', **common)
    ok, detail = check_json_assertions(body, target.json_assertions)
    if not ok:
        return TargetOutcome(ok=False, code=JSON_ASSERT, stage='assert', detail=detail, **common)
    return TargetOutcome(ok=True, stage='target', **common)


async def run_probe(target: TargetProfile, options: ProbeOptions, transport, *, clock=None) -> TargetOutcome:
    """Measure one target through the proxy within the whole-probe budget.

    ``transport.send(request, options=options)`` returns a :class:`ProbeResponse`.
    A transport failure is reported with ``code`` and ``stage`` so a dead proxy
    (``tcp``) is never confused with a live proxy whose target misbehaved
    (``target``).
    """
    clock = clock or SystemClock()
    time_budget(options)
    limit = body_budget(target, options)
    request = ProbeRequest(
        url=target.url, method=target.method, headers=target.headers, body=target.body,
        max_bytes=limit, dns_mode=target.dns_mode, read_timeout_s=options.read_timeout_s,
        connect_timeout_s=options.connect_timeout_s, handshake_timeout_s=options.handshake_timeout_s)
    started = clock.monotonic()
    delays = plan_attempts(options)
    outcome = None
    for attempt in range(1, options.attempts + 1):
        remaining = options.whole_probe_timeout_s - (clock.monotonic() - started)
        if attempt > 1:
            delay = delays[attempt - 2]
            if delay >= remaining:
                return _replace(outcome, code=WHOLE_PROBE_TIMEOUT, stage='target', attempts=attempt,
                                detail=f'общий срок пробы исчерпан до попытки {attempt}')
            await asyncio.sleep(delay)
            remaining -= delay
        try:
            async with asyncio.timeout(max(remaining, 0.001)):
                outcome = await _attempt(target, request, options, transport, attempt, limit)
        except (TimeoutError, asyncio.TimeoutError):
            return TargetOutcome(target_id=target.id, ok=False, code=WHOLE_PROBE_TIMEOUT, stage='target',
                                 attempts=attempt, url=target.url, body_limit=limit,
                                 detail=f"весь срок {options.whole_probe_timeout_s:g} с исчерпан")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # a broken proxy raises more than httpx errors
            outcome = TargetOutcome(target_id=target.id, ok=False, code=type(exc).__name__, stage='target',
                                    attempts=attempt, url=target.url, body_limit=limit,
                                    detail=f'транспорт бросил {type(exc).__name__}')
        if outcome.ok or outcome.code not in RETRYABLE_CODES:
            break
    return replace(outcome, attempts=attempt)


async def run_stage(stage, address, options: ProbeOptions, transport, *, clock=None) -> TargetOutcome:
    """A ``tcp`` or ``handshake`` check of one address with the same retry policy.

    The transport opens the connection to the proxy address itself, so a mode
    without targets still gets a measurement — and it stays a measurement of
    the stage it claims: an open port is never reported as a transfer.
    """
    if stage not in ('tcp', 'handshake'):
        raise ProbeError(E_VALIDATION_FIELD, f'Этап {stage} не является проверкой адреса.')
    clock = clock or SystemClock()
    started = clock.monotonic()
    delays = plan_attempts(options)
    request = ProbeRequest(url=address, stage=stage, max_bytes=0, dns_mode='proxy',
                           read_timeout_s=options.connect_timeout_s,
                           connect_timeout_s=options.connect_timeout_s,
                           handshake_timeout_s=options.handshake_timeout_s)
    outcome = None
    for attempt in range(1, options.attempts + 1):
        remaining = options.whole_probe_timeout_s - (clock.monotonic() - started)
        if attempt > 1:
            delay = delays[attempt - 2]
            if delay >= remaining:
                return _replace(outcome, code=WHOLE_PROBE_TIMEOUT, stage=stage, attempts=attempt, url=address,
                                detail=f'общий срок пробы исчерпан до попытки {attempt}')
            await asyncio.sleep(delay)
            remaining -= delay
        try:
            async with asyncio.timeout(max(remaining, 0.001)):
                response = await transport.send(request, options=options)
        except (TimeoutError, asyncio.TimeoutError):
            return TargetOutcome(target_id=stage, ok=False, code=WHOLE_PROBE_TIMEOUT, stage=stage,
                                 attempts=attempt, url=address,
                                 detail=f"весь срок {options.whole_probe_timeout_s:g} с исчерпан")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            response = ProbeResponse(code=type(exc).__name__, stage=stage)
        if response.code:
            outcome = TargetOutcome(target_id=stage, ok=False, code=response.code,
                                    stage=response.stage or stage, status=response.status,
                                    attempts=attempt, url=address,
                                    connect_ms=response.connect_ms, handshake_ms=response.handshake_ms)
            if response.code not in RETRYABLE_CODES:
                break
            continue
        outcome = TargetOutcome(target_id=stage, ok=True, stage=stage, status=response.status,
                                attempts=attempt, url=address, connect_ms=response.connect_ms,
                                handshake_ms=response.handshake_ms, total_ms=response.total_ms)
        break
    return replace(outcome, attempts=attempt)


async def _attempt(target, request, options, transport, attempt, body_limit=None):
    current = request
    seen = [current.url]
    limit = options.max_redirects if target.max_redirects is None else target.max_redirects
    for hop in range(limit + 1):
        current = replace(current, hop=hop)
        response = await transport.send(current, options=options)
        if response.code:
            return TargetOutcome(target_id=target.id, ok=False, code=response.code,
                                 stage=response.stage or 'target', status=response.status, attempts=attempt,
                                 url=current.url, bytes=len(response.body or b''), body_limit=body_limit,
                                 connection=current.connection)
        if response.status in _REDIRECT_STATUSES and hop < limit:
            location = response.header('location')
            if not location:
                return TargetOutcome(target_id=target.id, ok=False, code=CONTENT_MISMATCH, stage='assert',
                                     status=response.status, attempts=attempt, url=current.url,
                                     body_limit=body_limit, connection=current.connection,
                                     detail=f'редирект {response.status} без заголовка Location')
            nxt = urljoin(current.url, location.strip())
            if nxt in seen:
                return TargetOutcome(target_id=target.id, ok=False, code=REDIRECT_LOOP, stage='target',
                                     status=response.status, attempts=attempt, url=nxt, body_limit=body_limit,
                                     connection=current.connection, detail='цикл редиректов')
            seen.append(nxt)
            current = replace(current, url=nxt)
            continue
        if response.status in _REDIRECT_STATUSES:
            detail = ('редиректы для этой цели не разрешены' if not limit
                      else f'цепочка длиннее {limit} переходов')
            return TargetOutcome(target_id=target.id, ok=False, code=REDIRECT_TOO_MANY, stage='target',
                                 status=response.status, attempts=attempt, url=current.url, body_limit=body_limit,
                                 connection=current.connection, detail=detail)
        return replace(evaluate_response(target, response, body_limit=body_limit), attempts=attempt)
    raise AssertionError('unreachable')


def _replace(outcome, **changes):
    if outcome is None:
        return TargetOutcome(**changes)
    return replace(outcome, **changes)


# --------------------------------------------------------------------------
# plans
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class ProbePlan:
    """A validated check configuration: mode, options, targets and extras."""

    mode: Mode
    options: ProbeOptions
    targets: tuple[TargetProfile, ...] = ()
    judge: JudgeSpec | None = None
    min_anonymity: str = 'any'
    zones: tuple[DnsblZone, ...] = ()
    speed: SpeedTarget | None = None
    capabilities: tuple[CapabilitySpec, ...] = ()

    def identity(self) -> dict:
        """What is actually measured, without the derived mode wrappers.

        ``recheck`` and ``monitor`` re-run another mode, so they must not mint
        a new profile identity: otherwise every pool tick would look like a new
        configuration and republish the world.
        """
        mode = self.mode
        return {
            'measures': mode.base or mode.name,
            'checks_transfer': mode.checks_transfer,
            'options': self.options.to_public(),
            'targets': [item.to_public() for item in self.targets],
            'judge': self.judge.to_public() if self.judge else None,
            'min_anonymity': self.min_anonymity,
            'dnsbl_zones': [zone.name for zone in self.zones],
            'speed': self.speed.to_public() if self.speed else None,
            'capabilities': [item.to_public() for item in self.capabilities],
        }

    def to_public(self) -> dict:
        return {
            'mode': self.mode.to_public(),
            # The preset is what the user picked, shown next to the values it
            # produced; it is deliberately not part of ``identity()``.
            'preset': self.options.preset,
            'options': self.options.to_public(),
            'option_limits': self.options.describe(),
            'targets': [item.to_public() for item in self.targets],
            'judge': self.judge.to_public() if self.judge else None,
            'min_anonymity': self.min_anonymity,
            'dnsbl_zones': [zone.name for zone in self.zones],
            'speed': self.speed.to_public() if self.speed else None,
            'capabilities': [item.to_public() for item in self.capabilities],
        }


def plan_digest(plan: ProbePlan) -> str:
    """Content address of what a plan measures, computed from its public view."""
    encoded = json.dumps(plan.identity(), sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(encoded.encode('utf-8')).hexdigest()[:20]


def build_plan(settings) -> ProbePlan:
    """The one validation entry for GUI, CLI and API.

    Unknown keys are rejected, every number is range-checked against
    :data:`LIMITS`, and a required anonymity level without a judge raises
    instead of being dropped to ``any``.
    """
    if not isinstance(settings, dict):
        raise ProbeError(E_VALIDATION_SCHEMA, 'Настройки проверки: ожидается объект.')
    _reject_unknown(settings, ('mode', 'base_mode', 'monitor', 'options', 'targets', 'anonymity',
                               'min_anonymity', 'dnsbl', 'speed', 'services', 'capabilities'),
                    'Настройки проверки')
    mode = resolve_mode(settings.get('mode'), base=settings.get('base_mode'),
                        monitoring=bool(settings.get('monitor', False)))
    options = validate_options(settings.get('options'))
    time_budget(options)
    raw_targets = settings.get('targets')
    if raw_targets is None and mode.name == BASIC:
        raw_targets = [dict(item) for item in BASIC_PROBES]
    if raw_targets is None and mode.name == RECHECK and mode.base == BASIC:
        # A recheck re-measures with the profile's own targets; the built-in
        # basic probes are the honest fallback when the caller has none.
        raw_targets = [dict(item) for item in BASIC_PROBES]
    if raw_targets is None and mode.name == SERVICES:
        raw_targets = settings.get('services')
    if mode.needs_targets:
        if not isinstance(raw_targets, (list, tuple)) or not raw_targets:
            raise ProbeError(E_VALIDATION_FIELD, f'Режим {mode.name} требует хотя бы одной цели проверки.')
        if len(raw_targets) > MAX_TARGETS:
            raise ProbeError(E_VALIDATION_FIELD, f'Цели: максимум {MAX_TARGETS}.')
        if mode.name == BASIC and len(raw_targets) > MAX_BASIC_PROBES:
            raise ProbeError(E_VALIDATION_FIELD, f'Базовый набор ограничен {MAX_BASIC_PROBES} пробами.')
        targets = tuple(validate_target(item, own_profile=(mode.name == CUSTOM)) for item in raw_targets)
        if options.attempts > 1 and any(target.method not in IDEMPOTENT_METHODS for target in targets):
            raise ProbeError(E_VALIDATION_RETRY_UNSAFE,
                             'Метод, меняющий состояние, нельзя повторять: attempts должен быть 1. '
                             'Небезопасный повтор POST/PUT/PATCH/DELETE запрещён.')
    elif raw_targets:
        raise ProbeError(E_VALIDATION_FIELD, f'Режим {mode.name} не измеряет цели: уберите targets.')
    else:
        targets = ()
    anonymity = settings.get('anonymity')
    judge = validate_judge_spec(anonymity) if anonymity else None
    min_anonymity = validate_min_level(settings.get('min_anonymity', 'any'))
    require_anonymity(min_anonymity, judge)
    zones = validate_dnsbl_zones(settings.get('dnsbl'))
    speed = validate_speed_target(settings.get('speed'))
    capabilities = validate_capabilities(settings.get('capabilities'))
    return ProbePlan(mode=mode, options=options, targets=targets, judge=judge,
                     min_anonymity=min_anonymity, zones=zones, speed=speed, capabilities=capabilities)


async def run_plan(plan: ProbePlan, transport, *, endpoint='', fail_fast=True, clock=None) -> PlanOutcome:
    """Run a plan against one endpoint.  The transport carries the proxy itself."""
    clock = clock or SystemClock()
    if plan.mode.collects_only:
        raise ProbeError(E_VALIDATION_FIELD,
                         'Режим collect_only не измеряет: он только собирает кандидатов и не даёт вердикта.')
    started_at = clock.time()
    started = clock.monotonic()
    if plan.mode.needs_targets:
        if not plan.targets:
            raise ProbeError(E_VALIDATION_FIELD, f'Режим {plan.mode.name} требует хотя бы одной цели проверки.')
        outcomes = []
        for target in plan.targets:
            outcome = await run_probe(target, plan.options, transport, clock=clock)
            outcomes.append(outcome)
            if outcome.ok and fail_fast:
                break
    else:
        outcomes = [await run_stage(plan.mode.name, endpoint, plan.options, transport, clock=clock)]
    finished = clock.monotonic()
    ok = any(item.ok for item in outcomes)
    failed = [item for item in outcomes if not item.ok]
    code = None if ok else (failed[0].code if failed else None)
    stage = None if ok else (failed[0].stage if failed else None)
    # ``mode`` says what the user picked, ``base`` says which ladder produced
    # the evidence.  A ``recheck`` therefore never files a row it cannot back
    # up, and ``monitor`` stays a job mode.
    outcome = PlanOutcome(endpoint=endpoint, mode=plan.mode.name, base=plan.mode.base or plan.mode.name,
                          evidence='none', ok=ok,
                          targets=tuple(outcomes), code=code, stage=stage, monitoring=plan.mode.monitoring,
                          requested_mode=plan.mode.requested or plan.mode.name,
                          started_at=started_at, finished_at=started_at + (finished - started),
                          whole_probe_timeout_s=plan.options.whole_probe_timeout_s)
    return replace(outcome, evidence=evidence_for(outcome))


async def check_targets(transport, targets, options, *, limit=2) -> tuple[TargetOutcome, ...]:
    """Bounded direct check of the neutral targets, to separate them from proxies.

    This is the honest way to tell "the target is down" from "all proxies are
    down": the same transport contract is used, only without a proxy, and only
    for the first ``limit`` targets so the control traffic stays small.
    """
    checked = []
    for target in tuple(targets)[:max(0, limit)]:
        checked.append(await run_probe(target, options, transport))
    return tuple(checked)


@dataclass(frozen=True)
class BasicSummary:
    """What a basic run means, including who is to blame for an empty result."""

    working: int
    total: int
    evidence: str
    code: str | None = None
    target_check: tuple[TargetOutcome, ...] = ()

    @property
    def target_unavailable(self) -> bool:
        return self.code == TARGET_UNAVAILABLE

    def to_public(self) -> dict:
        return {'working': self.working, 'total': self.total, 'evidence': self.evidence, 'code': self.code,
                'target_check': [item.to_public() for item in self.target_check]}


def _target_attributable(code) -> bool:
    """Whether a failure code says something about the target, not the proxy.

    Transport failures (refused, timeout, DNS) belong to the proxy path; an
    HTTP answer or a failed assertion is the target's own behaviour.
    """
    if not isinstance(code, str):
        return False
    return code in TARGET_FAILURE_CODES or code.startswith('HTTP_')


def target_failure_signal(outcomes, *, min_examples=2) -> str | None:
    """Attribute a set of failures to the target or to the proxies.

    A target-stage failure is not proof that the target is down, so a code is
    returned only when at least ``min_examples`` independent endpoints failed
    the same way.  Otherwise ``None``: the run simply found no working proxy.
    """
    failures = [item for item in outcomes if not item.ok]
    if not failures:
        return None
    at_target = [item for item in failures
                 if item.stage in ('target', 'assert') and _target_attributable(item.code)]
    if len(at_target) == len(failures) and len(failures) >= max(2, min_examples):
        if len({item.code for item in at_target}) == 1:
            return TARGET_UNAVAILABLE
    return None


def summarize_basic(outcomes, *, evidence='transfer_ok', target_check=()) -> BasicSummary:
    """Summarize a basic run, including who is to blame for an empty result.

    A direct target check is stronger evidence than the "many proxies failed the
    same way" heuristic, so it wins when both are available.
    """
    working = [item for item in outcomes if is_working(item)]
    check = tuple(target_check)
    code = None
    if not working:
        proven = [item for item in check if not item.ok and item.stage in ('target', 'assert')]
        if proven:
            code = TARGET_UNAVAILABLE
        else:
            code = target_failure_signal(outcomes)
            if code is None and all(item.targets for item in outcomes):
                # Every endpoint stopped at tcp/handshake: the proxies are gone.
                stages = {item.stage for item in outcomes if item.code}
                if stages and stages <= {'tcp', 'handshake'}:
                    code = UNREACHABLE
    return BasicSummary(working=len(working), total=len(outcomes), evidence=evidence, code=code,
                        target_check=check)


# --------------------------------------------------------------------------
# recheck planning
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class RecheckItem:
    proxy: str
    reason: str
    age_seconds: float | None = None

    def to_public(self) -> dict:
        return {'proxy': self.proxy, 'reason': self.reason, 'age_seconds': self.age_seconds}


RECHECK_REASONS = ('no_measurement', 'time_unknown', 'clock_anomaly', 'expired', 'forced', 'failed_before')

# Broken time first, then expired, then what was measured and simply needs a
# fresh look.  The order is a contract: it decides what a limited budget covers.
_RECHECK_PRIORITY = {'clock_anomaly': 0, 'time_unknown': 1, 'no_measurement': 1, 'expired': 2,
                     'failed_before': 3, 'forced': 4}


def plan_recheck(rows, *, now, max_age_s, limit=0, remeasure_passing=False, passing_threshold=2 / 3) -> tuple[RecheckItem, ...]:
    """Which rows must be measured again before they may be published.

    A row with no usable measurement time is re-measured instead of being
    treated as fresh, and passing rows are only re-measured when the caller
    asked for it — which is what "повторно проверять истёкшие" means
   without a second scan engine.
    """
    items = []
    for row in rows or ():
        if not isinstance(row, dict):
            continue
        proxy = row.get('proxy')
        if not proxy:
            continue
        checked = row.get('checked_at')
        valid_until = row.get('valid_until')
        try:
            checked_at = float(checked) if checked not in (None, '') else None
        except (TypeError, ValueError):
            checked_at = None
        if checked_at is None:
            items.append(RecheckItem(proxy, 'time_unknown', None))
            continue
        if checked_at > float(now) + 1.0:
            items.append(RecheckItem(proxy, 'clock_anomaly', round(float(now) - checked_at, 3)))
            continue
        age = float(now) - checked_at
        if valid_until not in (None, ''):
            try:
                if float(valid_until) <= float(now):
                    items.append(RecheckItem(proxy, 'expired', round(age, 3)))
                    continue
            except (TypeError, ValueError):
                items.append(RecheckItem(proxy, 'time_unknown', round(age, 3)))
                continue
        elif age > float(max_age_s):
            items.append(RecheckItem(proxy, 'expired', round(age, 3)))
            continue
        if remeasure_passing:
            try:
                reliability = float(row.get('min_target_reliability', 0))
            except (TypeError, ValueError):
                reliability = 0.0
            if reliability + 1e-12 < passing_threshold:
                items.append(RecheckItem(proxy, 'failed_before', round(age, 3)))
            else:
                items.append(RecheckItem(proxy, 'forced', round(age, 3)))
    items.sort(key=lambda item: (_RECHECK_PRIORITY.get(item.reason, 9),
                                 -(item.age_seconds if item.age_seconds is not None else 0.0),
                                 item.proxy))
    if limit and limit > 0:
        items = items[:limit]
    return tuple(items)


# Dispatch here so clients can still replace individual runners through probes.
async def run_capability(spec: CapabilitySpec, options: ProbeOptions, transport) -> CapabilityOutcome:
    """Dispatch one capability to its runner; each has a distinct vocabulary."""
    if spec.kind == 'websocket':
        return await run_websocket(spec, options, transport)
    if spec.kind == 'duration':
        return await run_duration(spec, options, transport)
    if spec.kind == 'media':
        return await run_media(spec, options, transport)
    raise ProbeError(E_VALIDATION_FIELD, f'Неизвестный вид измерения: {spec.kind}.')


async def run_capabilities(specs, options: ProbeOptions, transport, *, fail_fast=True):
    """Run every configured capability and stop at the first failure on request."""
    outcomes = []
    for spec in specs or ():
        outcome = await run_capability(spec, options, transport)
        outcomes.append(outcome)
        if fail_fast and not outcome.ok:
            break
    return tuple(outcomes)


REFERENCE_PROBE_MAX_BYTES = 8 * 1024 * 1024
_REFERENCE_CHUNK = 64 * 1024
_REFERENCE_HOLD_MAX_S = 30.0


def _reference_targets(base_url: str) -> tuple[dict, ...]:
    """Target profiles pointing at a running reference probe."""
    return (
        {'id': 'reference-health', 'name': 'Reference probe: health', 'kind': 'custom',
         'url': f'{base_url}/health', 'statuses': [200], 'content_type': 'application/json',
         'min_body_bytes': 2, 'max_body_bytes': 65_536,
         'json_assertions': [{'path': 'status', 'op': 'equals', 'value': 'ok'},
                             {'path': 'service', 'op': 'type', 'value': 'string'}]},
        {'id': 'reference-echo', 'name': 'Reference probe: judge echo', 'kind': 'custom',
         'url': f'{base_url}/echo', 'statuses': [200], 'content_type': 'application/json',
         'min_body_bytes': 2, 'max_body_bytes': 65_536,
         'json_assertions': [{'path': 'origin', 'op': 'exists'},
                             {'path': 'origin', 'op': 'type', 'value': 'string'}]},
    )


def reference_probe_targets(base_url: str) -> tuple[TargetProfile, ...]:
    return tuple(validate_target(item) for item in _reference_targets(base_url.rstrip('/')))


def reference_probe_capabilities(base_url: str) -> tuple[CapabilitySpec, ...]:
    """The three bounded capabilities against a running reference probe.

    Every one of them is a local endpoint this module serves, with a budget
    small enough for a laptop, and a negative twin (``/ws-none``,
    ``/hold-flaky``, ``/manifest-empty.m3u8``) for the other side of the check.
    """
    base = base_url.rstrip('/')
    return (
        validate_capability({'kind': 'websocket', 'id': 'reference-ws', 'url': f'{base}/ws',
                             'budget': {'handshake_timeout_s': 3.0, 'ping_timeout_s': 3.0,
                                        'max_pings': 2, 'max_frame_bytes': 4096}}),
        validate_capability({'kind': 'duration', 'id': 'reference-hold', 'url': f'{base}/hold?seconds=2',
                             'budget': {'hold_s': 3.0, 'min_sustained_s': 1.5, 'min_bytes': 1}}),
        validate_capability({'kind': 'media', 'id': 'reference-media', 'url': f'{base}/manifest.m3u8',
                             'budget': {'manifest_max_bytes': 65_536, 'max_segments': 1,
                                        'segment_max_bytes': 131_072, 'min_segment_bytes': 16}}),
    )


# Negative twins: same kinds, deliberately broken endpoints, so the local
# scenarios can prove that each measurement really discriminates.
REFERENCE_PROBE_NEGATIVE = {
    'websocket_no_upgrade': '/ws-none',
    'websocket_no_pong': '/ws-silent',
    'duration_closed_early': '/hold-flaky',
    'media_no_manifest': '/manifest-empty.m3u8',
    'media_manifest_missing': '/manifest-missing.m3u8',
    'media_bad_segment': '/manifest-bad-segment.m3u8',
    'api_broken_json': '/api/broken',
    'judge_challenge': '/challenge',
    'speed_truncated': '/bytes/2048',
}


# --------------------------------------------------------------------------
# a minimal RFC 6455 endpoint, enough to prove an upgrade and a pong
# --------------------------------------------------------------------------

_WS_GUID = b'258EAFA5-E914-47DA-95CA-C5AB0DC85B11'


def _ws_accept(key: str) -> str:
    import base64
    import hashlib
    digest = hashlib.sha1(key.encode('ascii') + _WS_GUID).digest()
    return base64.b64encode(digest).decode('ascii')


def _ws_frame(opcode: int, payload: bytes) -> bytes:
    """A server-to-client frame; unmasked, which is what RFC 6455 requires."""
    header = bytes([0x80 | opcode])
    size = len(payload)
    if size < 126:
        header += bytes([size])
    elif size < 65536:
        header += bytes([126]) + size.to_bytes(2, 'big')
    else:
        header += bytes([127]) + size.to_bytes(8, 'big')
    return header + payload


def _ws_read_frame(handle) -> tuple[int, bytes] | None:
    """One client frame, or None when the peer went away."""
    def read_exact(count):
        data = b''
        while len(data) < count:
            part = handle.read(count - len(data))
            if not part:
                return None
            data += part
        return data

    head = read_exact(2)
    if head is None:
        return None
    opcode = head[0] & 0x0F
    masked = bool(head[1] & 0x80)
    size = head[1] & 0x7F
    if size == 126:
        raw = read_exact(2)
        if raw is None:
            return None
        size = int.from_bytes(raw, 'big')
    elif size == 127:
        raw = read_exact(8)
        if raw is None:
            return None
        size = int.from_bytes(raw, 'big')
    mask = read_exact(4) if masked else None
    if size > REFERENCE_PROBE_MAX_BYTES:
        return None
    payload = read_exact(size) if size else b''
    if payload is None:
        return None
    if mask:
        payload = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    return opcode, payload


def _reference_handler_class(version: str):
    from http.server import BaseHTTPRequestHandler

    service = f'proxy-workbench-reference/{version}'

    class Handler(BaseHTTPRequestHandler):
        """A tiny local endpoint: health, an echo judge, bounded bytes, redirects."""

        protocol_version = 'HTTP/1.1'
        server_version = service
        sys_version = ''

        def log_message(self, *args):  # the reference probe must not spam the console
            return

        def _send(self, status, body=b'', content_type='application/json', extra=()):
            self.send_response(status)
            self.send_header('Content-Type', content_type)
            self.send_header('Content-Length', str(len(body)))
            for name, value in extra:
                self.send_header(name, value)
            self.end_headers()
            if body and self.command != 'HEAD':
                self.wfile.write(body)

        def do_HEAD(self):
            self._route(body=False)

        def do_GET(self):
            self._route(body=True)

        def _route(self, body):
            parsed = urlsplit(self.path)
            path = parsed.path
            query = parse_qs(parsed.query)
            if path == '/health':
                payload = json.dumps({'service': service, 'status': 'ok',
                                      'reference_probe': {'version': version}})
                return self._send(200, payload.encode())
            if path == '/echo':
                origin = self.client_address[0] if self.client_address else ''
                payload = json.dumps({'service': service, 'origin': origin, 'path': path,
                                      'headers': {name: value for name, value in self.headers.items()}})
                return self._send(200, payload.encode())
            if path == '/challenge':
                # A judge answer that proves nothing: a JS challenge page.
                page = ('<html><head><title>Just a moment...</title></head><body>'
                        '<div id="cf-challenge">Checking your browser before accessing.</div>'
                        '</body></html>')
                return self._send(503, page.encode(), 'text/html; charset=utf-8')
            if path.startswith('/api/'):
                return self._route_api(path, query)
            if path.startswith('/ws'):
                return self._route_ws(path, query)
            if path.startswith('/hold'):
                return self._route_hold(query, body)
            if path.startswith('/manifest'):
                return self._route_manifest(path, query, body)
            if path.startswith('/segment/'):
                return self._route_segment(path, query, body)
            if path.startswith('/bytes/'):
                raw = path[len('/bytes/'):].replace('_', '')
                if not raw.isdigit():
                    return self._send(400, b'{"error":"size"}')
                size = min(int(raw), REFERENCE_PROBE_MAX_BYTES)
                # ``rate`` throttles the stream so a local scenario can have a
                # transfer window long enough for an honest number; without it
                # loopback finishes in milliseconds and the measurement says
                # ``insufficient``, which is the correct answer for a window
                # that short.
                try:
                    rate = int((query.get('rate') or ['0'])[0].replace('_', ''))
                except ValueError:
                    return self._send(400, b'{"error":"rate"}')
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length', str(size))
                self.end_headers()
                if body:
                    block = b'0' * _REFERENCE_CHUNK
                    sent = 0
                    started = time.monotonic()
                    while sent < size:
                        if rate > 0:
                            due = started + sent / rate
                            delay = due - time.monotonic()
                            if delay > 0:
                                time.sleep(min(delay, 1.0))
                        piece = block[:min(_REFERENCE_CHUNK, size - sent)]
                        self.wfile.write(piece)
                        sent += len(piece)
                return None
            if path.startswith('/redirect/'):
                raw = path[len('/redirect/'):]
                if raw.isdigit() and int(raw) > 0:
                    return self._send(302, b'', 'text/plain', (('Location', f'/redirect/{int(raw) - 1}'),))
                return self._send(302, b'', 'text/plain', (('Location', '/health'),))
            return self._send(404, b'{"error":"not_found"}')

        # -- HTTP API assertions: one nested, typed JSON document -------------
        def _route_api(self, path, query):
            if path == '/api/broken':
                return self._send(200, b'{"status": "ok", ', 'application/json')
            if path == '/api/empty':
                return self._send(200, b'', 'application/json')
            document = {
                'service': service,
                'status': 'ok',
                'quota': {'requests_per_minute': 60, 'used': 12, 'exhausted': False},
                'regions': [{'code': 'eu', 'latency_ms': 12.5}, {'code': 'us', 'latency_ms': 41.0}],
                'limits': {'bandwidth_mbps': 100, 'slots': None},
                'build': 'reference',
            }
            if query.get('status') == ['degraded']:
                document['status'] = 'degraded'
                document['quota']['exhausted'] = True
            return self._send(200, json.dumps(document).encode(), 'application/json')

        # -- WebSocket: a real 101 upgrade, a real pong, or neither ------------
        def _route_ws(self, path, query):
            key = self.headers.get('Sec-WebSocket-Key')
            if path == '/ws-none' or not key or 'websocket' not in (self.headers.get('Upgrade') or '').lower():
                # Deliberately refuses to upgrade: a plain HTTP answer.
                return self._send(400, b'{"error":"expected_websocket_upgrade"}')
            silent = path == '/ws-silent'
            self.send_response(101, 'Switching Protocols')
            self.send_header('Upgrade', 'websocket')
            self.send_header('Connection', 'Upgrade')
            self.send_header('Sec-WebSocket-Accept', _ws_accept(key))
            protocol = self.headers.get('Sec-WebSocket-Protocol')
            if protocol:
                self.send_header('Sec-WebSocket-Protocol', protocol.split(',')[0].strip())
            self.end_headers()
            self.close_connection = True
            if silent:
                # Upgrades, then never answers a ping: proves that a handshake
                # alone must not be reported as a working socket.
                return None
            try:
                self.wfile.write(_ws_frame(0x1, json.dumps(
                    {'service': service, 'kind': 'reference-ws', 'origin': self.client_address[0]}
                ).encode()))
                self.wfile.flush()
                while True:
                    frame = _ws_read_frame(self.rfile)
                    if frame is None:
                        break
                    opcode, payload = frame
                    if opcode == 0x8:
                        self.wfile.write(_ws_frame(0x8, payload[:2]))
                        break
                    if opcode == 0x9:
                        self.wfile.write(_ws_frame(0xA, payload))
                    elif opcode == 0x1:
                        self.wfile.write(_ws_frame(0x1, payload))
                    self.wfile.flush()
            except OSError:
                pass
            return None

        # -- long-lived connection: holds the socket, or closes it early -------
        def _route_hold(self, query, body):
            try:
                seconds = float((query.get('seconds') or ['2'])[0])
            except ValueError:
                return self._send(400, b'{"error":"seconds"}')
            flaky = (query.get('flaky') or ['0'])[0] not in ('', '0')
            seconds = max(0.0, min(seconds, _REFERENCE_HOLD_MAX_S))
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            if not body:
                return None
            deadline = time.monotonic() + seconds
            try:
                while time.monotonic() < deadline:
                    self.wfile.write(b'.' * 1024)
                    self.wfile.flush()
                    if flaky:
                        # Closes after the first burst: a real "short" answer.
                        return None
                    time.sleep(0.05)
            except OSError:
                pass
            return None

        # -- media: a manifest that names a segment, or one that does not -----
        def _route_manifest(self, path, query, body):
            if path == '/manifest-missing.m3u8':
                return self._send(404, b'not found', 'text/plain')
            if path == '/manifest-empty.m3u8':
                return self._send(200, b'#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:4\n',
                                  'application/vnd.apple.mpegurl')
            if path == '/manifest-bad-segment.m3u8':
                return self._send(200, ('#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:4\n'
                                        '#EXTINF:4.0,\n/no-such-segment/1\n#EXT-X-ENDLIST\n').encode(),
                                  'application/vnd.apple.mpegurl')
            try:
                count = max(1, min(int((query.get('segments') or ['2'])[0]), 5))
            except ValueError:
                return self._send(400, b'{"error":"segments"}')
            lines = ['#EXTM3U', '#EXT-X-VERSION:3', '#EXT-X-TARGETDURATION:4', '#EXT-X-MEDIA-SEQUENCE:0']
            for index in range(count):
                lines.append('#EXTINF:4.0,')
                lines.append(f'/segment/{index}?bytes=65536')
            lines.append('#EXT-X-ENDLIST')
            return self._send(200, ('\n'.join(lines) + '\n').encode(),
                              'application/vnd.apple.mpegurl')

        def _route_segment(self, path, query, body):
            raw = path[len('/segment/'):]
            if not raw.isdigit():
                return self._send(404, b'{"error":"no_such_segment"}')
            try:
                size = min(int((query.get('bytes') or ['65536'])[0]), REFERENCE_PROBE_MAX_BYTES)
            except ValueError:
                return self._send(400, b'{"error":"bytes"}')
            start = 0
            header = self.headers.get('Range')
            if header and header.startswith('bytes=') and '-' in header:
                head = header.split('=', 1)[1].split('-', 1)[0]
                if head.isdigit():
                    start = min(int(head), max(0, size - 1))
            length = max(0, size - start)
            status = 206 if header else 200
            self.send_response(status)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Content-Length', str(length))
            if status == 206:
                self.send_header('Content-Range', f'bytes {start}-{size - 1}/{size}')
            self.end_headers()
            if not body:
                return None
            block = b'\x00' * _REFERENCE_CHUNK
            left = length
            while left > 0:
                self.wfile.write(block[:min(left, _REFERENCE_CHUNK)])
                left -= _REFERENCE_CHUNK
            return None

    return Handler


def serve_reference_probe(host='127.0.0.1', port=0, *, version=1):
    """Run the reference probe in a background thread; yields its base URL.

    This is the self-hosted endpoint F20 asks for: a user can point the
    workbench at their own machine and verify a profile without any cloud
    service.  It binds to loopback by default and serves bounded bodies only.
    """
    import contextlib
    import threading
    from http.server import ThreadingHTTPServer

    server = ThreadingHTTPServer((host, port), _reference_handler_class(str(version)))
    server.daemon_threads = True
    # A short poll interval keeps shutdown() from adding half a second to every
    # caller that starts and stops the probe around a single check.
    thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02},
                              name='reference-probe', daemon=True)
    thread.start()

    @contextlib.contextmanager
    def running():
        try:
            yield {'url': f'http://{server.server_address[0]}:{server.server_address[1]}',
                   'host': server.server_address[0], 'port': server.server_address[1],
                   'version': str(version), 'service': f'proxy-workbench-reference/{version}'}
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    return running()
