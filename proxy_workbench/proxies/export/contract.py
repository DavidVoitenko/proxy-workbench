"""Export scope, policy options and the versioned snapshot status contract."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

from proxy_workbench.base import admission as core
from ..checks.geography import exit_regions
from proxy_workbench.base.i18n import tr
from ..checks.engine import PROTOCOLS


# 1 is what ``proxytool.SNAPSHOT_SCHEMA_VERSION`` writes today; it stays
# readable so an export published by the old engine is never a hard error.
# 2 is this contract: scope/profile/policy digests, kind, compat report,
# credentials policy, merge mode and a set lifetime separate from row TTLs.
SNAPSHOT_SCHEMA_VERSION = 2
SUPPORTED_SCHEMA_VERSIONS = (1, 2)

GENERATION_PREFIX = '.generation-'
# ``tempfile.mkdtemp`` may emit ``_``, which is outside the contracted charset
# [A-Za-z0-9-], so the name is drawn here instead of borrowed.
GENERATION_PATTERN = re.compile(r'^\.generation-[A-Za-z0-9-]{8,}$')
POINTER_NAME = 'current.json'
DIAGNOSTIC_POINTER_NAME = 'diagnostic.json'

ARTIFACT_KINDS = ('published', 'selection', 'diagnostic')
# F27: how a refresh of a bound feed is expected to interact with a
# collection.  Recorded in the artifact so a later download can be checked
# against the refresh that produced it; nothing here performs a refresh.
MERGE_MODES = ('none', 'merge', 'replace')

CREDENTIALS_REDACT = 'redact'
CREDENTIALS_REFERENCE = 'reference'
CREDENTIALS_MODES = (CREDENTIALS_REDACT, CREDENTIALS_REFERENCE)
CREDENTIALS_PERMISSION = 'export.secret'

EMPTY_FAIL_CLOSED = 'fail_closed'
EMPTY_ERROR = 'error'
EMPTY_POLICIES = (EMPTY_FAIL_CLOSED, EMPTY_ERROR)

# Fields of a published row.  The legacy list comes first and keeps its names:
# existing readers must not have their columns renamed (§4.4).
ROW_FIELDS = (
    'proxy', 'score', 'latency_ms', 'jitter_ms', 'reliability', 'min_target_reliability',
    'successes', 'requests', 'checked_at', 'valid_until', 'reputation_status',
    'reputation_sources', 'anonymity', 'anonymity_signals', 'country', 'exit_ip',
    'exit_country', 'asn', 'provider', 'hosting', 'mbps', 'listed_in', 'source_keys',
    'recommended', 'checks', 'passes',
    # added by the snapshot contract
    'protocol', 'uptime', 'age_seconds', 'admission_reason', 'time_state', 'tags',
    'access_id', 'access_revision', *exit_regions.FIELDS,
)

# Codes outside the shared canon are defined here; the ones already in the
# canon are reused unchanged.
EXPORT_CODES = {
    'E_EXPORT_PROTOCOL_UNSUPPORTED': (
        'Формат {format} не поддерживает протокол {protocol}.',
        'The {format} format does not support the {protocol} protocol.'),
    'E_EXPORT_TLS_UNSUPPORTED': (
        'Формат {format} не поддерживает прокси с TLS ({proxy}).',
        'The {format} format does not support a TLS proxy ({proxy}).'),
    'E_EXPORT_AUTH_UNSUPPORTED': (
        'Формат {format} не может нести учётные данные адреса.',
        'The {format} format cannot carry credentials for this address.'),
    'E_EXPORT_HOSTNAME_UNSUPPORTED': (
        'Формат {format} принимает только IP-адреса, а адрес задан именем хоста.',
        'The {format} format accepts IP addresses only, but the address is a hostname.'),
    'E_EXPORT_IPV6_UNSUPPORTED': (
        'Формат {format} не поддерживает IPv6 ({proxy}).',
        'The {format} format does not support IPv6 ({proxy}).'),
    'E_EXPORT_DNS_LOCAL': (
        'Адрес {proxy} передаёт DNS прокси, а клиент {target} разрешает его локально.',
        'Address {proxy} sends DNS through the proxy, but client {target} resolves locally.'),
    'E_EXPORT_LIMIT_TRUNCATED': (
        'Формат {format} ограничен {limit} строками, {dropped} строк(и) не вошло.',
        'The {format} format is limited to {limit} rows; {dropped} row(s) did not fit.'),
    'E_EXPORT_TARGET_UNKNOWN': (
        'Версия клиента {target!r} не разобрана; совместимость не подтверждена.',
        'Client version {target!r} could not be parsed; compatibility is unverified.'),
    'E_EXPORT_TARGET_UNPINNED': (
        'Версия клиента не задана, поэтому файл не проверён целевым клиентом. Задайте client_target '
        '(например 1.14.0), переменную PROXY_WORKBENCH_SINGBOX_TARGET или client.json рядом со снимками.',
        'No client version is pinned, so the file was not checked by a target client. Set client_target '
        '(e.g. 1.14.0), PROXY_WORKBENCH_SINGBOX_TARGET, or client.json next to the snapshots.'),
    'E_EXPORT_TARGET_LEGACY_OPTIN': (
        'Отказ через outbound block устарел с sing-box 1.11.0 и записан только по явному запросу legacy-block.',
        'The block-outbound reject is deprecated since sing-box 1.11.0 and is written only on an '
        'explicit legacy-block request.'),
    'E_EXPORT_TARGET_UNVERIFIED': (
        'Версия клиента {target} новее проверенной ({verified}); файл не публикуется без проверки.',
        'Client version {target} is newer than the verified one ({verified}); the file is not published unchecked.'),
    'E_EXPORT_TARGET_UNSUPPORTED': (
        'Версия клиента {target} старее проверяемой ({minimum}).',
        'Client version {target} is older than the checkable one ({minimum}).'),
    'E_EXPORT_CREDENTIALS_NOT_GRANTED': (
        'Включение учётных данных требует разрешения {permission}.',
        'Including credentials requires the {permission} permission.'),
    'E_EXPORT_CLIENT_REJECTED': (
        'Клиент {target} отверг файл: {detail}',
        'Client {target} rejected the file: {detail}'),
    'E_EXPORT_DIRECT_FORBIDDEN': (
        'Файл для {target} содержит outbound типа direct; скрытый DIRECT запрещён.',
        'The file for {target} contains a direct outbound; a hidden DIRECT is forbidden.'),
    'E_EXPORT_CLIENT_MISSING': (
        'Проверка совместимости с клиентом {target} не выполнена: {detail}',
        'Compatibility with client {target} was not checked: {detail}'),
    'E_EXPORT_EMPTY_OUTBOUNDS_UNVERIFIED': (
        'Отказ для {target} задан правилом route без списка outbounds; проверьте его установленным клиентом.',
        'The {target} reject is a route rule with no outbounds; verify it with an installed client.'),
    'E_STATE_PUBLISH_UNCONFIRMED': (
        'Публикация меняет активный пул и требует явного подтверждения.',
        'Publication changes the active pool and requires an explicit confirmation.'),
    'E_STATE_SNAPSHOT_IMMUTABLE': (
        'Поколение {generation} уже записано и не переписывается.',
        'Generation {generation} is already written and is never rewritten.'),
    'E_STATE_SNAPSHOT_MIXED': (
        'Указатель {pointer} ссылается на {generation}, а status.json поколения — {declared}.',
        'Pointer {pointer} points at {generation}, but that status.json declares {declared}.'),
    'E_STATE_SNAPSHOT_MANIFEST': (
        'Контрольная сумма {name} в поколении {generation} не совпала.',
        'The checksum of {name} in generation {generation} does not match the manifest.'),
    'E_DATA_MIGRATION_FAILED': (
        'Таблица export_artifact не соответствует контракту (миграция 11): {detail}',
        'Table export_artifact does not match the contract (migration 11): {detail}'),
}


class ExportError(Exception):
    """Contract failure with a stable ``E_*`` code and a localizable detail."""

    def __init__(self, code: str, message: str = '', **context: Any):
        self.code = code
        self.context = dict(context)
        self.detail = message or _reason_text(code, **context)
        super().__init__(self.detail)


def _reason_text(code: str, **context: Any) -> str:
    template = EXPORT_CODES.get(code)
    if not template:
        return code
    ru, en = template
    text = tr(ru, en)
    for name, value in context.items():
        # ``str.format`` conversions belong to the template (``{target!r}``).
        # Substituting only the bare name left the placeholder in the message
        # the user is shown, which is the opposite of actionable.
        text = text.replace('{' + name + '!r}', repr(value))
        text = text.replace('{' + name + '!s}', str(value))
        text = text.replace('{' + name + '}', str(value))
    return text


def generation_name() -> str:
    """A fresh generation directory name inside the contracted charset."""
    return GENERATION_PREFIX + secrets.token_hex(8)


def valid_generation_name(name: Any) -> bool:
    """Only the contracted charset; the name becomes part of a filesystem path."""
    return isinstance(name, str) and bool(GENERATION_PATTERN.fullmatch(name))


@dataclass(frozen=True)
class ExportScope:
    """The area a table shows and an artifact was cut from.

    ``identity`` is the admission scope of :mod:`core`; the remaining fields are
    the filters, the explicit selection and the feed binding that decide which
    admitted rows land in this artifact.  ``digest`` covers the *table* scope
    and deliberately ignores the selection, so a top-5 download and the table
    it came from can be proven to describe the same area (§5.3).
    """

    identity: core.Scope
    protocol: str = 'all'
    countries: tuple[str, ...] = ()
    exclude_hosting: bool = False
    query: str = ''
    quick: str = ''
    network_id: str = 'default'
    selection: tuple[str, ...] = ()
    top: int = 0
    merge_mode: str = 'none'
    source_binding: str | None = None

    def __post_init__(self) -> None:
        if self.protocol not in PROTOCOLS:
            raise ExportError('E_VALIDATION_FIELD', f'protocol must be one of {PROTOCOLS}')
        if self.merge_mode not in MERGE_MODES:
            raise ExportError('E_VALIDATION_FIELD', f'merge_mode must be one of {MERGE_MODES}')
        if not isinstance(self.top, int) or isinstance(self.top, bool) or self.top < 0:
            raise ExportError('E_VALIDATION_FIELD', 'top must be a non-negative integer')
        object.__setattr__(self, 'countries', tuple(str(item).upper() for item in self.countries))
        object.__setattr__(self, 'selection', tuple(str(item) for item in self.selection))

    @property
    def core_scope(self) -> core.Scope:
        """The scope object :func:`core.admit` expects."""
        if self.identity.network_id == self.network_id:
            return self.identity
        return core.Scope(self.identity.collection_id, self.identity.profile_id,
                          self.identity.profile_revision, self.network_id)

    def canonical(self) -> dict[str, Any]:
        return {
            'collection_id': self.identity.collection_id,
            'profile_id': self.identity.profile_id,
            'profile_revision': self.identity.profile_revision,
            'network_id': self.network_id,
            'protocol': self.protocol,
            'countries': list(self.countries),
            'exclude_hosting': bool(self.exclude_hosting),
            'query': self.query,
            'quick': self.quick,
            'merge_mode': self.merge_mode,
            'source_binding': self.source_binding,
        }

    def digest(self) -> str:
        return _digest(self.canonical())

    def artifact_digest(self, kind: str, policy: str, rows: Iterable[Mapping[str, Any]]) -> str:
        """Identity of one artifact: its scope plus exactly which rows it holds."""
        return _digest({'scope': self.canonical(), 'kind': kind, 'policy': policy,
                        'selection': list(self.selection), 'top': self.top,
                        'rows': sorted(str(row.get('proxy') or '') for row in rows)})


def _digest(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                         default=str).encode('utf-8')
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class SecretGrant:
    """Proof that one caller may put credential *references* into an artifact.

    The grant never carries a secret value: what may be included is a reference
    the vault owner resolves later, under its own permission check.  Anything
    that needs a real direct-auth URI is a different, explicitly requested
    action and is not produced here.
    """

    permission: str = CREDENTIALS_PERMISSION
    allowed: bool = False
    scope_digest: str | None = None
    issued_by: str | None = None

    def check(self, scope: 'ExportScope') -> None:
        if not self.allowed or self.permission != CREDENTIALS_PERMISSION:
            raise ExportError('E_EXPORT_CREDENTIALS_NOT_GRANTED', permission=CREDENTIALS_PERMISSION)
        if self.scope_digest and self.scope_digest != scope.digest():
            raise ExportError('E_AUTH_SCOPE',
                              'The grant was issued for another scope',
                              permission=CREDENTIALS_PERMISSION)


@dataclass(frozen=True)
class ExportOptions:
    """Everything about how one artifact is produced, including what it may contain."""

    sort: str = 'quality'
    top: int = 0
    limits: Mapping[str, int] = field(default_factory=dict)
    credentials: str = CREDENTIALS_REDACT
    client_target: str | None = None
    client_binary: str | None = None
    empty_policy: str = EMPTY_FAIL_CLOSED
    published_at: float | None = None
    set_ttl_seconds: float | None = None
    readonly: bool = True
    unsupported_limit: int = 50
    keep_generations: int = 3

    def __post_init__(self) -> None:
        if self.credentials not in CREDENTIALS_MODES:
            raise ExportError('E_VALIDATION_FIELD', f'credentials must be one of {CREDENTIALS_MODES}')
        if self.empty_policy not in EMPTY_POLICIES:
            raise ExportError('E_VALIDATION_FIELD', f'empty_policy must be one of {EMPTY_POLICIES}')
        if not isinstance(self.top, int) or isinstance(self.top, bool) or self.top < 0:
            raise ExportError('E_VALIDATION_FIELD', 'top must be a non-negative integer')
        if not isinstance(self.limits, Mapping):
            raise ExportError('E_VALIDATION_FIELD', 'limits must be a mapping')

    def limit(self, fmt: str) -> int:
        value = self.limits.get(fmt)
        return int(value) if isinstance(value, int) and value > 0 else 0

    @property
    def wants_credentials(self) -> bool:
        return self.credentials == CREDENTIALS_REFERENCE


# --------------------------------------------------------------------------
# Status
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class SnapshotStatus:
    """``status.json`` as a value object, with the fields consumers read.

    Legacy names survive verbatim (``generated_at``, ``valid_until``, ``stale``,
    ``empty_export``, the duplicated filter fields); the new contract fields are
    added, not substituted (§4.3).
    """

    kind: str
    generation: str
    state: str
    state_detail: str
    stop_reason: str
    scope: ExportScope
    policy: core.Policy
    options: ExportOptions
    published_at: float
    expires_at: float | None
    counts: Mapping[str, int]
    selection: Mapping[str, Any]
    compat: Mapping[str, Any]
    digest: str
    artifact_digest: str
    deficit_reasons: tuple[str, ...] = ()
    desired: int | None = None
    next_attempt_at: float | None = None
    legacy: bool = False
    extra: Mapping[str, Any] = field(default_factory=dict)

    @property
    def profile(self) -> str:
        return self.scope.identity.profile_id

    @property
    def stale(self) -> bool:
        """Whether the set itself is stale at publication time; never a row TTL."""
        return self.state == core.SELECTION_STALE

    def as_dict(self) -> dict[str, Any]:
        counts = dict(self.counts)
        now = self.published_at
        report: dict[str, Any] = {
            'schema_version': SNAPSHOT_SCHEMA_VERSION,
            'kind': self.kind,
            'profile': self.profile,
            'profile_id': self.scope.identity.profile_id,
            'profile_revision': self.scope.identity.profile_revision,
            'collection_id': self.scope.identity.collection_id,
            'generation': self.generation,
            'state': self.state,
            'state_detail': self.state_detail,
            'stop_reason': self.stop_reason,
            'scope': {'protocol': self.scope.protocol, 'countries': list(self.scope.countries),
                      'exclude_hosting': bool(self.scope.exclude_hosting)},
            'scope_digest': self.digest,
            'artifact_digest': self.artifact_digest,
            'merge_mode': self.scope.merge_mode,
            'source_binding': self.scope.source_binding,
            'max_age_seconds': self.policy.max_age_seconds,
            'min_success': self.policy.min_success,
            'sort': self.options.sort,
            'top': self.options.top,
            'credentials': self.options.credentials,
            'client_target': (self.compat.get('client_target')
                              if self.compat.get('client_target') is not None else self.options.client_target),
            'client_target_state': self.compat.get('client_target_state', 'unconfigured'),
            'client_target_source': self.compat.get('client_target_source', 'unconfigured'),
            'client_binary': self.compat.get('client_binary'),
            'client_target_required': self.compat.get('client_target_required', False),
            'min_anonymity': self.policy.min_anonymity,
            'protocol': self.scope.protocol,
            'countries': list(self.scope.countries),
            'exclude_hosting': bool(self.scope.exclude_hosting),
            'max_latency': self.policy.max_latency_ms,
            'query': self.scope.query,
            'quick': self.scope.quick,
            'watch_minutes': 0.0,
            'generated_at': now,
            'published_at': now,
            'valid_until': self.expires_at,
            'expires_at': self.expires_at,
            'stale': self.stale,
            'empty_export': self.state == core.SELECTION_EMPTY,
            'complete': self.state == core.SELECTION_COMPLETE and counts.get('exported', 0) > 0,
            'exported': counts.get('exported', 0),
            'admitted': counts.get('admitted', counts.get('exported', 0)),
            'rejected': counts.get('rejected', 0),
            'admission_counts': dict(counts.get('admission_counts') or {}),
            'checked': counts.get('checked', 0),
            'pending': counts.get('pending', 0),
            'passed': counts.get('passed', 0),
            'candidates': counts.get('candidates', 0),
            'scope_candidates': counts.get('scope_candidates', 0),
            'local_filtered': counts.get('local_filtered', 0),
            'selection_requested': self.selection.get('requested', 0),
            'selection_exported': self.selection.get('exported', 0),
            'selection_missing': list(self.selection.get('missing') or ()),
            'selection_truncated': self.selection.get('truncated', 0),
            'deficit_reasons': list(self.deficit_reasons),
            'desired': self.desired,
            'next_attempt_at': self.next_attempt_at,
            'compat': dict(self.compat),
            # Profile and measurement detail the engine owns.  They keep their
            # names and are always present, so a consumer never has to test for
            # absence; an engine that reports them overwrites these defaults.
            'targets': [], 'request_profile': '', 'request_profile_digest': '',
            'reputation': {}, 'anonymity': {}, 'source_quality': {},
            'source_health_basis': '', 'breakdown': {'protocols': {}, 'countries': {}},
        }
        if self.legacy:
            report['legacy'] = True
        report.update(dict(self.extra))
        return report


def build_status(*, kind: str, generation: str, scope: ExportScope, policy: core.Policy,
                 options: ExportOptions, rows: Sequence[Mapping[str, Any]],
                 selection: core.Selection | None = None, now: float | None = None,
                 run_state: Mapping[str, Any] | None = None,
                 compat: Mapping[str, Any] | None = None,
                 extra: Mapping[str, Any] | None = None) -> SnapshotStatus:
    """Assemble one status from a scope, a policy and the rows that were published."""
    if kind not in ARTIFACT_KINDS:
        raise ExportError('E_VALIDATION_FIELD', f'kind must be one of {ARTIFACT_KINDS}')
    published_at = float(now if now is not None
                         else (options.published_at if options.published_at is not None else time.time()))
    if selection is not None:
        state, detail = selection.state, selection.state_detail
        expires_at = selection.expires_at
    elif rows:
        state, detail = core.SELECTION_COMPLETE, core.DETAIL_OK
        expires_at = published_at + (options.set_ttl_seconds or policy.max_age_seconds)
    else:
        state, detail = core.SELECTION_EMPTY, core.DETAIL_NO_MATCH
        expires_at = None
    run_state = dict(run_state or {})
    if run_state.get('state') in core.SELECTION_STATES:
        state, detail = str(run_state['state']), str(run_state.get('state_detail') or detail)
    if run_state.get('expires_at') is not None:
        expires_at = float(run_state['expires_at'])
    missing = set(scope.selection)
    if missing:
        missing.difference_update(str(row.get('proxy') or '') for row in rows)
    counts = {
        'exported': len(rows),
        'admitted': len(selection.admitted) if selection is not None else len(rows),
        'rejected': len(selection.rejected) if selection is not None else 0,
        'admission_counts': dict(selection.counts) if selection is not None else {},
        'checked': int(run_state.get('checked', len(rows))),
        'scope_candidates': int(run_state.get('scope_candidates', len(rows))),
        'candidates': int(run_state.get('candidates', len(rows))),
        'passed': int(run_state.get('passed', len(rows))),
        'local_filtered': int(run_state.get('local_filtered', 0)),
        'pending': max(0, counts_scope(run_state, len(rows)) - int(run_state.get('checked', len(rows)))),
    }
    compat = dict(compat or {'files': {}, 'unsupported': [], 'warnings': [],
                              'client_checks': {}, 'credentials': options.credentials,
                              'client_target': options.client_target})
    stop_reason = str(run_state.get('stop_reason') or
                      ('complete' if state == core.SELECTION_COMPLETE else
                       'expired' if state == core.SELECTION_STALE else
                       'stopped' if state == core.SELECTION_PARTIAL else 'complete'))
    return SnapshotStatus(kind=kind, generation=generation, state=state, state_detail=detail,
                          stop_reason=stop_reason, scope=scope, policy=policy, options=options,
                          published_at=published_at, expires_at=expires_at, counts=counts,
                          selection={'requested': len(scope.selection), 'exported': len(rows),
                                     'missing': sorted(missing),
                                     'truncated': max(0, len(rows) - len(scope.selection))
                                     if scope.selection else 0},
                          compat=compat,
                          digest=scope.digest(),
                          artifact_digest=scope.artifact_digest(
                              kind, _digest({'sort': options.sort, 'top': options.top,
                                             'credentials': options.credentials,
                                             'max_age': policy.max_age_seconds}), rows),
                          deficit_reasons=tuple(run_state.get('deficit_reasons') or ()),
                          desired=run_state.get('desired'),
                          next_attempt_at=run_state.get('next_attempt_at'),
                          extra=dict(extra or {}))


def counts_scope(run_state: Mapping[str, Any], fallback: int) -> int:
    try:
        return int(run_state.get('scope_candidates', fallback))
    except (TypeError, ValueError):
        return fallback


def status_from_dict(data: Mapping[str, Any]) -> SnapshotStatus:
    """Rebuild a status for a reader, refusing what this version cannot serve.

    A version-1 status is accepted and flagged ``legacy``; an unknown version is
    a refusal, because serving an unvalidated snapshot as valid is exactly the
    failure the contract forbids.
    """
    if not isinstance(data, Mapping):
        raise ExportError('E_VALIDATION_SCHEMA', 'status.json is not an object')
    version = data.get('schema_version')
    if not isinstance(version, int) or isinstance(version, bool) or version not in SUPPORTED_SCHEMA_VERSIONS:
        raise ExportError('E_STATE_SNAPSHOT_SCHEMA',
                          f'snapshot schema_version {version!r} is not supported')
    legacy = version < SNAPSHOT_SCHEMA_VERSION
    if not legacy and not data.get('scope_digest'):
        raise ExportError('E_VALIDATION_SCHEMA', 'a version-2 status must carry scope_digest')
    scope = ExportScope(
        identity=core.Scope(_as_text(data.get('collection_id') or ''),
                            _as_text(data.get('profile_id') or data.get('profile') or ''),
                            _as_int(data.get('profile_revision'), 1)),
        protocol=_as_text(data.get('protocol') or 'all'),
        countries=tuple(data.get('countries') or ()),
        exclude_hosting=bool(data.get('exclude_hosting')),
        query=_as_text(data.get('query') or ''),
        quick=_as_text(data.get('quick') or ''),
        merge_mode=_as_text(data.get('merge_mode') or 'none'),
        source_binding=data.get('source_binding'))
    policy = core.Policy(max_age_seconds=_as_float(data.get('max_age_seconds'),
                                                   core.DEFAULT_MAX_AGE_SECONDS),
                         # ``--min-success 0`` is recorded as 0 ("no threshold");
                         # the policy is defined on (0, 1], so it is read with
                         # the same clamp the exporter applied.  Reading 0 as is
                         # refused the whole generation: every reader (API, GUI,
                         # gateway) reported a broken snapshot.
                         min_success=(_as_float(data.get('min_success'), 2 / 3)
                                      if _as_float(data.get('min_success'), 2 / 3) > 0 else 1e-9),
                         min_anonymity=_as_text(data.get('min_anonymity') or 'any'))
    options = ExportOptions(sort=_as_text(data.get('sort') or 'quality'), top=_as_int(data.get('top'), 0),
                            credentials=_as_text(data.get('credentials') or CREDENTIALS_REDACT),
                            client_target=data.get('client_target'))
    known = ('schema_version', 'legacy', 'kind', 'profile', 'profile_id', 'profile_revision',
             'collection_id', 'generation', 'state', 'state_detail', 'stop_reason', 'scope',
             'scope_digest', 'artifact_digest', 'merge_mode', 'source_binding', 'max_age_seconds',
             'min_success', 'min_anonymity', 'sort', 'top', 'credentials', 'client_target',
             'client_target_state', 'client_target_source', 'client_binary', 'client_target_required',
             'protocol', 'countries', 'exclude_hosting', 'max_latency', 'query', 'quick',
             'watch_minutes', 'generated_at', 'published_at', 'valid_until', 'expires_at',
             'stale', 'empty_export', 'complete', 'exported', 'admitted', 'rejected',
             'admission_counts', 'checked', 'pending', 'passed', 'candidates',
             'scope_candidates', 'local_filtered', 'selection_requested', 'selection_exported',
             'selection_missing', 'selection_truncated', 'deficit_reasons', 'desired',
             'next_attempt_at', 'compat')
    extra = {name: value for name, value in data.items() if name not in known}
    return SnapshotStatus(
        kind=_as_text(data.get('kind') or 'published'), generation=_as_text(data.get('generation') or ''),
        state=_as_text(data.get('state') or core.SELECTION_PARTIAL),
        state_detail=_as_text(data.get('state_detail') or core.DETAIL_OK),
        stop_reason=_as_text(data.get('stop_reason') or 'stopped'), scope=scope, policy=policy,
        options=options,
        published_at=_as_float(data.get('published_at') or data.get('generated_at'), 0.0),
        expires_at=data.get('expires_at', data.get('valid_until')),
        counts={'exported': _as_int(data.get('exported'), 0), 'admitted': _as_int(data.get('admitted'), 0),
                'rejected': _as_int(data.get('rejected'), 0), 'checked': _as_int(data.get('checked'), 0),
                'pending': _as_int(data.get('pending'), 0), 'passed': _as_int(data.get('passed'), 0),
                'candidates': _as_int(data.get('candidates'), 0),
                'scope_candidates': _as_int(data.get('scope_candidates'), 0),
                'local_filtered': _as_int(data.get('local_filtered'), 0),
                'admission_counts': dict(data.get('admission_counts') or {})},
        selection={'requested': _as_int(data.get('selection_requested'), 0),
                   'exported': _as_int(data.get('selection_exported'), 0),
                   'missing': list(data.get('selection_missing') or ()),
                   'truncated': _as_int(data.get('selection_truncated'), 0)},
        compat=dict(data.get('compat') or {}), digest=_as_text(data.get('scope_digest') or ''),
        artifact_digest=_as_text(data.get('artifact_digest') or ''),
        deficit_reasons=tuple(data.get('deficit_reasons') or ()),
        desired=data.get('desired'), next_attempt_at=data.get('next_attempt_at'),
        legacy=bool(legacy), extra=extra)


def _as_int(value: Any, default: int) -> int:
    if value is None or isinstance(value, bool):
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ExportError('E_VALIDATION_SCHEMA', f'expected an integer, got {value!r}') from None


def _as_float(value: Any, default: float) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ExportError('E_VALIDATION_SCHEMA', f'expected a number, got {value!r}') from None


def _as_text(value: Any) -> str:
    if value is None or isinstance(value, bool):
        return ''
    return str(value)


@dataclass(frozen=True)
class Artifact:
    """One written generation.  Its directory is immutable from here on."""

    id: str
    kind: str
    generation: str
    directory: Path
    files: tuple[str, ...]
    manifest: Mapping[str, Mapping[str, int]]
    status: SnapshotStatus

    def as_dict(self) -> dict[str, Any]:
        return {'id': self.id, 'kind': self.kind, 'generation': self.generation,
                'directory': str(self.directory), 'files': list(self.files),
                'manifest': dict(self.manifest), 'status': self.status.as_dict()}


@dataclass(frozen=True)
class Pointer:
    """The atomic switch: which generation consumers must read."""

    generation: str
    kind: str
    schema_version: int
    state: str
    files: tuple[str, ...]
    manifest: Mapping[str, Any]
    scope_digest: str
    published_at: float | None
    expires_at: float | None
    profile_id: str | None
    profile_revision: int | None
    collection_id: str | None

    def as_dict(self) -> dict[str, Any]:
        return {'generation': self.generation, 'kind': self.kind,
                'schema_version': self.schema_version, 'state': self.state,
                'files': list(self.files), 'manifest': dict(self.manifest),
                'scope_digest': self.scope_digest, 'published_at': self.published_at,
                'expires_at': self.expires_at, 'profile_id': self.profile_id,
                'profile_revision': self.profile_revision,
                'collection_id': self.collection_id}


@dataclass(frozen=True)
class LoadedSnapshot:
    """One coherent generation, read through a pinned name.

    ``rows`` keeps expired members and ``fresh_rows`` does not, so a consumer
    chooses; the reader never empties a set because of one stale row.
    """

    generation: str
    kind: str
    status: SnapshotStatus
    rows: tuple[Mapping[str, Any], ...]
    manifest: Mapping[str, Any]
    now: float
    client_checks: Mapping[str, str] = field(default_factory=dict)

    @property
    def fresh_rows(self) -> tuple[Mapping[str, Any], ...]:
        return tuple(row for row in self.rows if _row_freshness(row, self.now) == 'fresh')

    @property
    def expired_rows(self) -> tuple[Mapping[str, Any], ...]:
        return tuple(row for row in self.rows if _row_freshness(row, self.now) == 'expired')

    @property
    def unknown_rows(self) -> tuple[Mapping[str, Any], ...]:
        """Rows that never recorded a deadline; they are not fresh and not stale."""
        return tuple(row for row in self.rows if _row_freshness(row, self.now) == 'unknown')

    @property
    def expired(self) -> bool:
        expires_at = self.status.expires_at
        return expires_at is not None and float(expires_at) <= self.now

    def public_rows(self) -> list[dict[str, Any]]:
        """Rows as a consumer sees them, with the age of the measurement.

        ``admission_reason`` is passed through exactly as the admission left
        it.  A row that never went through admission stays ``None`` here rather
        than being labelled admitted by the reader.
        """
        now = self.now
        result = []
        for row in self.rows:
            item = dict(row)
            item['age_seconds'] = _age(item, now)
            item['freshness'] = _row_freshness(item, now)
            item['stale'] = item['freshness'] == 'expired'
            result.append(item)
        return result


def _age(row: Mapping[str, Any], now: float) -> float | None:
    checked = row.get('checked_at')
    if isinstance(checked, bool) or not isinstance(checked, (int, float)):
        return None
    return max(0.0, now - float(checked))


def _row_freshness(row: Mapping[str, Any], now: float) -> str:
    """``fresh`` / ``expired`` / ``unknown`` for one row, as a reader may see it.

    A row without a recorded deadline is ``unknown``, not fresh: defect 1 forbids
    treating a missing TTL as an endless one, and only the admission decides
    whether such a row may be used at all.
    """
    valid_until = row.get('valid_until')
    if isinstance(valid_until, bool) or not isinstance(valid_until, (int, float)):
        return 'unknown'
    return 'expired' if float(valid_until) <= now else 'fresh'
