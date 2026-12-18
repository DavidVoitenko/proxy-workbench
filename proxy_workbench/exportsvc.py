"""One snapshot contract for every export artifact and every reader.

the shared contract and F28 ask for the same five things everywhere: ``rows``,
``status``, ``scope``, ``profile``, ``policy``, plus an immutable publication
behind an atomic pointer.  This module is the only place that writes them, so
API, gateway, GUI and CLI stop keeping their own copies of the rule.

Three decisions are the contract, not implementation detail:

* **Writing a generation and switching the active pointer are two acts.**  A
  selection, a top-N slice or a search result is written with
  :func:`write_snapshot` and never moves the active pool.  Only
  :func:`publish` moves it, only for ``kind='published'`` and only with an
  explicit confirmation.
* **A published generation is immutable.**  It is written once, checksummed
  into a manifest, and read through a pointer swap that either happens or does
  not.  A failure leaves the previous generation as the only published one.
* **A set has a lifetime of its own.**  ``expires_at`` is the newest admitted
  member's deadline, never ``min()`` over rows, so one expired member cannot
  hide the rest.

The admission decision itself is **not** here: thresholds, denylist, anonymity
and the clock belong to :mod:`proxy_workbench.core`, and this module calls it
rather than keeping a second copy.  DDL belongs to :mod:`proxy_workbench.db`;
nothing here creates a table.
"""
from __future__ import annotations

import csv
import hashlib
import io
import ipaddress
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass, field, replace
from itertools import islice
from pathlib import Path
from typing import Any, Iterable, Sequence
from urllib.parse import urlsplit

from . import core, exit_regions, formats
from .i18n import tr
from .proxytool import (PROTOCOL_ALIASES, PROTOCOL_EXPORTS, PROTOCOLS, PROXYCHAINS_TYPES,
                        _EncodedSamples, _FAST_IPV4_PROXY, normalize_custom, proxy_protocol,
                        reputation_status, retry_file_access)

__all__ = [
    'ARTIFACT_KINDS', 'CLIENT_BINARY_ENV', 'CLIENT_SIDECAR_NAME', 'CLIENT_TARGET_ENV', 'DIAGNOSTIC_POINTER_NAME',
    'EXPORT_CODES', 'GENERATION_PREFIX', 'MERGE_MODES', 'POINTER_NAME', 'ROW_FIELDS',
    'SUPPORTED_SCHEMA_VERSIONS', 'SNAPSHOT_SCHEMA_VERSION', 'Artifact', 'CompatReport', 'ExportError',
    'ExportOptions', 'ExportScope', 'LoadedSnapshot', 'Pointer', 'ResolvedClientTarget', 'SecretGrant',
    'SingBoxTarget', 'SnapshotStatus', 'Unsupported', 'attach_admission', 'build_status', 'client_check',
    'compare_export_reports', 'compat_report', 'generation_name', 'list_export_reports',
    'load_snapshot', 'prune_generations', 'publish', 'read_client_sidecar',
    'read_pointer', 'record_artifact', 'redact_row', 'render_clash', 'render_csv', 'render_current_results',
    'render_hostport', 'render_json', 'render_pac', 'render_protocol_files', 'render_proxychains',
    'render_singbox', 'render_snapshot_txt', 'render_txt', 'resolve_client_target', 'singbox_target',
    'status_from_dict', 'write_snapshot',
]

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
# Ordered publication proofs share the atomic pointer switch. Independently
# cap metadata even when an application requests longer file retention.
_PUBLICATION_LIMIT = 64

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

# Version rules, and the pages they were read from (read 2026-09-26, official
# documentation only, four pages):
#
# * https://sing-box.sagernet.org/migration/ — "Legacy special outbounds are
#   deprecated and can be replaced by rule actions"; the documented migration
#   is ``{"outbound": "block"}`` → ``{"action": "reject"}``.  The same page is
#   the one that names 1.15.0, the newest release line the docs describe.
# * https://sing-box.sagernet.org/configuration/route/rule/ — the rule ``action``
#   field appears under "Changes in sing-box 1.11.0" next to ``outbound``, so
#   rule actions exist from 1.11.0 and not from some later release.  (The
#   dedicated rule-action page carries "Since sing-box 1.13.0" for the *fields
#   of an action*, which is a later extension and not the field's origin.)
# * https://sing-box.sagernet.org/configuration/route/ — "Default outbound tag.
#   the first outbound will be used if empty."  That is why an empty
#   ``outbounds`` list with no ``final`` is marked unverified rather than
#   assumed to fail closed, and why a ``direct`` outbound is forbidden outright.
# * https://sing-box.sagernet.org/configuration/outbound/urltest/ — the member
#   list is ``outbounds`` and ``interval`` takes a duration such as ``"5m"``.
#
# The single version-dependent construct this module writes is the *reject* for
# a set with no usable outbound.  ``route.final`` and the ``urltest`` member
# list carry no deprecation notice in any of these pages, so a set that has
# usable outbounds produces the same file at every version.
SINGBOX_RULE_ACTIONS_FROM = (1, 11, 0)
SINGBOX_MIN_VERIFIED = (1, 0, 0)
SINGBOX_MAX_VERIFIED = (1, 15, 0)

#: A named request for the pre-1.11 reject.  It exists so the deprecated form
#: is reachable on purpose instead of by accident: shipping it because nobody
#: said which client the file is for is what defect 20 is about.
SINGBOX_LEGACY_OPTIN = 'legacy-block'

#: Where a pinned target may come from, in the order the resolver reads it.
#: None of these need a change in ``proxytool.py`` or ``api.py``: the snapshot
#: root and the environment are read here, so a CLI flag, a GUI field or an API
#: parameter only has to hand its value to ``ExportOptions``.
CLIENT_TARGET_ENV = 'PROXY_WORKBENCH_SINGBOX_TARGET'
CLIENT_BINARY_ENV = 'PROXY_WORKBENCH_SINGBOX_BIN'
CLIENT_SIDECAR_NAME = 'client.json'
CLIENT_TARGET_SOURCES = ('options', CLIENT_TARGET_ENV, CLIENT_SIDECAR_NAME, 'unconfigured')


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
# Compatibility preview
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Unsupported:
    """One row this format cannot carry, with the reason it cannot."""

    proxy: str
    fmt: str
    reasons: tuple[str, ...]
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return {'proxy': self.proxy, 'format': self.fmt, 'reasons': list(self.reasons),
                'detail': self.detail}


@dataclass(frozen=True)
class CompatReport:
    """What a format does with a set of rows, including what it drops and why.

    ``client_check`` is the result of running the pinned client against the
    generated file: ``passed``, ``failed`` or ``not_run``.  It is never reported
    as ``passed`` on the strength of a JSON parse alone.
    """

    fmt: str
    total: int
    supported: tuple[str, ...] = ()
    unsupported: tuple[Unsupported, ...] = ()
    warnings: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    dropped_by_limit: int = 0
    limit: int = 0
    fail_closed: bool = False
    state_detail: str | None = None
    target: str | None = None
    target_state: str = 'unconfigured'
    client_check: str = 'not_run'
    client_detail: str = ''

    @property
    def ok(self) -> bool:
        return not self.unsupported and not self.reasons

    def as_dict(self, unsupported_limit: int = 50) -> dict[str, Any]:
        """Status-ready summary; long ``unsupported`` lists are truncated, and say so."""
        total = len(self.unsupported)
        return {
            'format': self.fmt,
            'total': self.total,
            'supported': len(self.supported),
            'unsupported': total,
            'unsupported_total': total,
            'unsupported_shown': min(total, unsupported_limit),
            'unsupported_limit': unsupported_limit,
            'reasons': list(self.reasons),
            'warnings': list(self.warnings),
            'dropped_by_limit': self.dropped_by_limit,
            'limit': self.limit,
            'fail_closed': self.fail_closed,
            'state_detail': self.state_detail,
            'target': self.target,
            'target_state': self.target_state,
            'client_check': self.client_check,
            'client_detail': self.client_detail,
            'rows': [item.as_dict() for item in self.unsupported[:unsupported_limit]],
        }


def _endpoint(proxy: str) -> tuple[str, str, int] | None:
    """(scheme, host without brackets, port); None when the address is unusable.

    ``urlsplit`` rather than a manual split on the last colon: a proxy string
    that carries userinfo must still yield the host, or redaction would write
    the credentials straight back out.
    """
    raw = str(proxy or '').strip()
    if not raw:
        return None
    # The shared IPv4 grammar excludes userinfo. All other spellings,
    # including credentials, still use the full URL parser below.
    match = _FAST_IPV4_PROXY.fullmatch(raw)
    if match:
        scheme, host, port = match.groups()
        number = int(port)
        return (scheme or 'http', host, number) if 1 <= number <= 65535 else None
    try:
        parsed = urlsplit(raw if '://' in raw else 'http://' + raw)
        port = parsed.port
    except (TypeError, ValueError):
        return None
    scheme, host = parsed.scheme, (parsed.hostname or '')
    if not scheme or not host or not port or port <= 0 or port > 65535:
        return None
    return scheme, host.strip('[]'), int(port)


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _is_ipv6(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).version == 6
    except ValueError:
        return False


# Capabilities are derived from the format modules themselves, so there is no
# second protocol table to drift out of sync.  ``credentials`` says whether a
# format can carry an access *reference* at all; the value is never in a file.
def _capabilities(fmt: str) -> dict[str, Any]:
    if fmt in ('json', 'csv'):
        return {'protocols': ('http', 'https', 'socks4', 'socks5'), 'credentials': CREDENTIALS_REFERENCE,
                'hostname': False, 'ipv6': True, 'tls': True}
    if fmt in ('txt', 'protocol'):
        return {'protocols': ('http', 'https', 'socks4', 'socks5'), 'credentials': CREDENTIALS_REDACT,
                'hostname': False, 'ipv6': True, 'tls': True}
    if fmt == 'pac':
        return {'protocols': tuple(formats.PAC_TYPES), 'credentials': CREDENTIALS_REDACT,
                'hostname': True, 'ipv6': True, 'tls': 'https' in formats.PAC_TYPES}
    if fmt == 'clash':
        return {'protocols': tuple(formats.CLASH_TYPES), 'credentials': CREDENTIALS_REFERENCE,
                'hostname': True, 'ipv6': True, 'tls': 'https' in formats.CLASH_TYPES}
    if fmt == 'singbox':
        return {'protocols': tuple(formats.SINGBOX_TYPES), 'credentials': CREDENTIALS_REFERENCE,
                'hostname': True, 'ipv6': True, 'tls': 'https' in formats.SINGBOX_TYPES}
    if fmt == 'proxychains':
        return {'protocols': tuple(PROXYCHAINS_TYPES), 'credentials': CREDENTIALS_REDACT,
                'hostname': True, 'ipv6': True, 'tls': 'https' in PROXYCHAINS_TYPES}
    raise ExportError('E_VALIDATION_FIELD', f'unknown format: {fmt}')


def compat_report(rows: Sequence[Mapping[str, Any]], fmt: str, *, options: ExportOptions | None = None,
                  target: str | None = None, target_state: str = 'unconfigured',
                  client_check_result: str = 'not_run',
                  client_detail: str = '') -> CompatReport:
    """Preview one format against a set of rows before anything is written.

    A row is never dropped quietly: it lands in ``unsupported`` with the reason
    (``E_EXPORT_TLS_UNSUPPORTED`` rather than a generic "wrong protocol"), or it
    is reported as a warning when the format carries it with different semantics.
    """
    facts = _compat_rows(rows, check_ip=not _capabilities(fmt)['hostname'])
    return _format_report(facts, fmt, options or ExportOptions(), target=target, target_state=target_state,
                          client_check_result=client_check_result, client_detail=client_detail)


def _compat_rows(rows, *, check_ip=True):
    """Extract the format-independent facts once per row in this snapshot."""
    previous_host, is_ip = None, False
    for row in rows:
        proxy = str(row.get('proxy') or '')
        parsed = _endpoint(proxy)
        scheme, host, _ = parsed or (None, '', None)
        if check_ip and host != previous_host:
            previous_host, is_ip = host, _is_ip(host)
        yield (proxy, scheme, host, proxy_protocol(proxy), is_ip,
               bool(row.get('access_id') or row.get('access_ref')))


def _format_report(facts, fmt, options, *, target=None, target_state='unconfigured',
                   client_check_result='not_run', client_detail=''):
    caps = _capabilities(fmt)
    protocols = {PROTOCOL_ALIASES.get(item, item) for item in caps['protocols']}
    limit = options.limit(fmt)
    supported: list[str] = []
    unsupported: list[Unsupported] = []
    warnings: list[str] = []
    seen_warnings = set()
    total = 0
    for proxy, scheme, host, protocol, is_ip, has_access in facts:
        total += 1
        if scheme is None:
            unsupported.append(Unsupported(proxy, fmt, ('E_VALIDATION_FIELD',),
                                           _reason_text('E_VALIDATION_FIELD')))
            continue
        reasons: list[str] = []
        if scheme == 'https' and not caps['tls']:
            reasons.append('E_EXPORT_TLS_UNSUPPORTED')
        elif protocol not in protocols:
            reasons.append('E_EXPORT_PROTOCOL_UNSUPPORTED')
        if not caps['hostname'] and not is_ip:
            reasons.append('E_EXPORT_HOSTNAME_UNSUPPORTED')
        if not caps['ipv6'] and _is_ipv6(host):
            reasons.append('E_EXPORT_IPV6_UNSUPPORTED')
        if has_access and caps['credentials'] == CREDENTIALS_REDACT:
            reasons.append('E_EXPORT_AUTH_UNSUPPORTED')
        if reasons:
            unsupported.append(Unsupported(proxy, fmt, tuple(reasons),
                                           _reason_text(reasons[0], format=fmt, protocol=protocol, proxy=proxy)))
            continue
        if scheme == 'socks5h':
            # Remote DNS is a different behaviour, not a different address: the
            # row is kept, but the difference is stated instead of being dropped.
            note = _reason_text('E_EXPORT_DNS_LOCAL', proxy=proxy, target=target or fmt)
            if note not in seen_warnings:
                seen_warnings.add(note)
                warnings.append(note)
        supported.append(proxy)
    dropped = 0
    if limit and len(supported) > limit:
        dropped = len(supported) - limit
        supported = supported[:limit]
        warnings.append(_reason_text('E_EXPORT_LIMIT_TRUNCATED', format=fmt, limit=limit, dropped=dropped))
    return CompatReport(fmt=fmt, total=total, supported=tuple(supported),
                        unsupported=tuple(unsupported), warnings=tuple(warnings),
                        dropped_by_limit=dropped, limit=limit, target=target,
                        target_state=target_state, client_check=client_check_result,
                        client_detail=client_detail)


# --------------------------------------------------------------------------
# sing-box: one reject, expressed the way the target version reads it
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class SingBoxTarget:
    """A parsed client version and the one construct that depends on it.

    ``state`` says how much is actually known: ``configured`` (a version the
    user pinned), ``unconfigured`` (none pinned), ``legacy_optin`` (somebody
    asked by name for the pre-1.11 reject), ``unknown`` (unparsable),
    ``unsupported`` (older than anything checkable) and ``unverified`` (newer
    than the newest version whose rules were read).
    """

    version: str
    numeric: tuple[int, ...] | None
    uses_rule_actions: bool = False
    state: str = 'unconfigured'
    reason: str | None = None

    @property
    def supported(self) -> bool:
        return self.reason is None

    @property
    def configured(self) -> bool:
        return self.state == 'configured'

    @property
    def legacy_optin(self) -> bool:
        """Somebody asked for the deprecated reject by name."""
        return self.state == 'legacy_optin'

    @property
    def version_dependent_reject_available(self) -> bool:
        """Whether the version says which reject form this client reads.

        A pinned version always does: below 1.11.0 that is the ``block``
        outbound, from 1.11.0 on it is the rule action.  Only a target that was
        never established leaves the choice open, and then the only shapes left
        are a construct deprecated since 1.11.0 and one whose acceptance the
        docs do not state - so the generator refuses instead of choosing.
        """
        return self.configured or self.legacy_optin

    def require(self) -> 'SingBoxTarget':
        if not self.supported:
            raise ExportError(self.reason or 'E_EXPORT_TARGET_UNVERIFIED', target=self.version,
                              verified=_version_text(SINGBOX_MAX_VERIFIED),
                              minimum=_version_text(SINGBOX_MIN_VERIFIED))
        return self


def _version_text(numeric: Sequence[int]) -> str:
    return '.'.join(str(part) for part in numeric)


def singbox_target(version: str | None) -> SingBoxTarget:
    """Parse ``1.11.0`` / ``v1.11`` / ``latest`` / ``legacy-block`` for the renderer.

    A pinned version produces the reject the pinned client reads.  No pinned
    version produces the version-independent shape, and the artifact says the
    target was unconfigured and that no client check ran.  An unparsable or
    unverified version is refused: falling back silently would mean shipping a
    config for a client nobody checked.  ``legacy-block`` is the one
    named exception, and it is only a named exception.
    """
    raw = (version or '').strip()
    if not raw:
        return SingBoxTarget('legacy', None, False, 'unconfigured')
    if raw.lower() in ('latest', 'current'):
        return SingBoxTarget(_version_text(SINGBOX_MAX_VERIFIED), SINGBOX_MAX_VERIFIED, True, 'configured')
    if raw.lower() == SINGBOX_LEGACY_OPTIN:
        return SingBoxTarget(SINGBOX_LEGACY_OPTIN, None, False, 'legacy_optin')
    match = re.fullmatch(r'v?(\d+)(?:\.(\d+))?(?:\.(\d+))?', raw)
    if not match:
        return SingBoxTarget(raw, None, False, 'unknown', 'E_EXPORT_TARGET_UNKNOWN')
    numeric = tuple(int(part or 0) for part in match.groups())
    if numeric < SINGBOX_MIN_VERIFIED:
        return SingBoxTarget(raw, numeric, False, 'unsupported', 'E_EXPORT_TARGET_UNSUPPORTED')
    if numeric > SINGBOX_MAX_VERIFIED:
        return SingBoxTarget(raw, numeric, True, 'unverified', 'E_EXPORT_TARGET_UNVERIFIED')
    return SingBoxTarget(raw, numeric, numeric >= SINGBOX_RULE_ACTIONS_FROM, 'configured')


@dataclass(frozen=True)
class ResolvedClientTarget:
    """Where a target version and a client binary came from, and their values.

    The value is what :func:`singbox_target` parses; ``source`` is which of
    ``options`` / the environment / the snapshot sidecar supplied it, so an
    artifact can record that its compatibility was pinned by a setting rather
    than by the user typing it into this run.
    """

    target: SingBoxTarget
    binary: str | None = None
    source: str = 'unconfigured'
    binary_source: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {'client_target': self.target.version, 'client_target_state': self.target.state,
                'client_target_source': self.source,
                'client_binary': self.binary, 'client_binary_source': self.binary_source}

    @property
    def verified_by(self) -> bool:
        """Whether a client binary was configured and the file was sent to it."""
        return bool(self.binary)


def read_client_sidecar(directory: Any) -> dict[str, Any]:
    """``client.json`` next to the snapshots: a pinned target for every run.

    A file, not a setting, so a portable data directory carries its own
    compatibility contract; a missing or unreadable file is "nothing pinned",
    never an error that stops an export.
    """
    try:
        data = json.loads((Path(directory) / CLIENT_SIDECAR_NAME).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, Mapping) else {}


def resolve_client_target(options: 'ExportOptions | None' = None, *, directory: Any = None,
                          environ: Mapping[str, str] | None = None) -> ResolvedClientTarget:
    """Find the target version and the client binary, in one documented order.

    ``options`` (a CLI flag, a GUI field or an API parameter) wins, then
    ``PROXY_WORKBENCH_SINGBOX_TARGET`` / ``PROXY_WORKBENCH_SINGBOX_BIN``, then
    ``client.json`` in the snapshot root, then nothing at all - which is a
    state, not a failure.  The same value flows into the status of every
    artifact, so "was this file compatibility-checked" is answerable from the
    file itself.
    """
    options = options or ExportOptions()
    environ = os.environ if environ is None else environ
    sidecar = read_client_sidecar(directory) if directory is not None else {}
    version, source = options.client_target, 'options'
    if not version:
        version, source = environ.get(CLIENT_TARGET_ENV) or '', CLIENT_TARGET_ENV
    if not version:
        version, source = str(sidecar.get('target') or sidecar.get('client_target') or ''), CLIENT_SIDECAR_NAME
    if not version:
        source = 'unconfigured'
    binary, binary_source = options.client_binary, 'options'
    if not binary:
        binary, binary_source = environ.get(CLIENT_BINARY_ENV) or '', CLIENT_BINARY_ENV
    if not binary:
        binary, binary_source = str(sidecar.get('binary') or sidecar.get('client_binary') or ''), CLIENT_SIDECAR_NAME
    return ResolvedClientTarget(singbox_target(version), binary or None,
                                source if version else 'unconfigured',
                                binary_source if binary else None)


def render_singbox(rows: Sequence[Mapping[str, Any]], *, options: ExportOptions | None = None,
                   target: str | SingBoxTarget | None = None) -> str:
    """A sing-box config that fails closed for this exact client version.

    For a version that predates rule actions the fail-closed reject is the
    ``block`` outbound, reachable only for a pinned ``<1.11`` client or for an
    explicit ``legacy-block`` request.  From 1.11.0 on that outbound is
    deprecated and the same refusal is a route rule with ``action: reject``.
    Nothing here ever emits a ``direct`` outbound, so an empty or
    unsupported-only set cannot turn into an unproxied connection,
    and a set with usable outbounds is version-independent, so it is written
    even when no target was pinned - marked unverified, never marked checked.
    """
    options = options or ExportOptions()
    resolved = target if isinstance(target, SingBoxTarget) else singbox_target(
        options.client_target if target is None else target)
    if not resolved.supported:
        raise ExportError(resolved.reason or 'E_EXPORT_TARGET_UNVERIFIED', target=resolved.version,
                          verified=_version_text(SINGBOX_MAX_VERIFIED),
                          minimum=_version_text(SINGBOX_MIN_VERIFIED))
    report = compat_report(rows, 'singbox', options=options, target=resolved.version)
    return _render_singbox(rows, options, resolved, report)


def _render_singbox(rows, options, resolved, report):
    cap = options.limit('singbox') or formats.CLASH_LIMIT
    usable = _limit_rows(rows, report.supported, cap)
    if not usable and not resolved.version_dependent_reject_available:
        # The reject is the only construct here whose form depends on the
        # version, and nothing established the version.  Writing either form
        # would be a guess; refusing is the fail-closed answer, and
        # ``_singbox_with_report`` records the reason next to the file that is
        # missing.
        raise ExportError('E_EXPORT_TARGET_UNPINNED', target=resolved.version)
    if resolved.uses_rule_actions:
        return _singbox_rule_actions(usable)
    return formats.singbox(usable, cap, fail_closed='block')


def _singbox_rule_actions(rows: Sequence[Mapping[str, Any]]) -> str:
    """Route-rule reject, valid from 1.11.0 where the block outbound is legacy.

    With no usable row the config has no outbound at all and a catch-all
    ``reject`` rule.  That shape is the documented migration target, but the
    official docs read for this module do not state whether an empty
    ``outbounds`` list is accepted, so the artifact is marked
    ``E_EXPORT_EMPTY_OUTBOUNDS_UNVERIFIED`` and the pinned client decides.
    """
    outbounds: list[dict[str, Any]] = []
    tags: list[str] = []
    for row in rows:
        proxy = str(row.get('proxy') or '')
        parsed = _endpoint(proxy)
        if parsed is None:
            continue
        scheme, host, port = parsed
        kind, version = formats.SINGBOX_TYPES.get(proxy_protocol(proxy), (None, None))
        if not kind:
            continue
        shown = f'[{host}]:{port}' if ':' in host else f'{host}:{port}'
        tag = f"{row.get('country') or '??'} {scheme} {shown}"
        outbound = {'type': kind, 'tag': tag, 'server': host, 'server_port': port}
        if version:
            outbound['version'] = version
        outbounds.append(outbound)
        tags.append(tag)
    route: dict[str, Any] = {'rules': [{'action': 'reject'}]}
    if tags:
        outbounds.insert(0, {'type': 'urltest', 'tag': 'auto', 'outbounds': tags,
                             'url': 'http://www.gstatic.com/generate_204', 'interval': '5m'})
        route['final'] = 'auto'
    config = {'log': {'level': 'warn'},
              'inbounds': [{'type': 'mixed', 'tag': 'in', 'listen': '127.0.0.1', 'listen_port': 2080}],
              'outbounds': outbounds, 'route': route}
    return json.dumps(config, ensure_ascii=False, indent=2) + '\n'


def check_singbox(config: Mapping[str, Any], target: str | SingBoxTarget | None = None) -> tuple[bool, tuple[str, ...]]:
    """Structural check of a generated config against the target version's rules.

    This is not proof that a client accepts the file; it only refuses the two
    shapes the target version is known to reject: a deprecated special outbound
    from 1.11.0 on, and a rule action before it existed.  ``client_check()`` is
    the part that needs the real binary.
    """
    resolved = target if isinstance(target, SingBoxTarget) else singbox_target(target)
    if not resolved.supported:
        return False, (resolved.reason or 'E_EXPORT_TARGET_UNVERIFIED',)
    outbounds = config.get('outbounds')
    outbounds = outbounds if isinstance(outbounds, list) else []
    route = config.get('route') if isinstance(config.get('route'), Mapping) else {}
    rules = route.get('rules') if isinstance(route, Mapping) else None
    tags = {item.get('tag') for item in outbounds if isinstance(item, Mapping)}
    failures: list[str] = []
    if resolved.uses_rule_actions:
        if any(isinstance(item, Mapping) and item.get('type') in ('block', 'dns') for item in outbounds):
            failures.append('E_EXPORT_TARGET_UNVERIFIED')
        # An empty set has no outbound to reject through, so the refusal is the
        # route rule itself.  Whether an empty outbounds list is accepted is
        # exactly what the pinned client is asked about.
        if not outbounds:
            failures.append('E_EXPORT_EMPTY_OUTBOUNDS_UNVERIFIED')
        if route.get('final') is not None and route.get('final') not in tags:
            failures.append('E_EXPORT_TARGET_UNVERIFIED')
    else:
        if any(isinstance(rule, Mapping) and rule.get('action') for rule in (rules or [])):
            failures.append('E_EXPORT_TARGET_UNVERIFIED')
        if not outbounds:
            failures.append('E_EXPORT_EMPTY_OUTBOUNDS_UNVERIFIED')
    if any(isinstance(item, Mapping) and item.get('type') == 'direct' for item in outbounds):
        failures.append('E_EXPORT_DIRECT_FORBIDDEN')
    return not failures, tuple(dict.fromkeys(failures))


def client_check(config_text: str, target: str | SingBoxTarget | None = None, *,
                 binary: str | None = None, timeout: float = 20.0) -> tuple[str, str]:
    """Run the pinned client over a generated file: ``passed``, ``failed``, ``not_run``.

    There is no substitute for this in the codebase: a JSON parse proves
    nothing about a client's schema, which is the whole of R14.  When the
    binary is absent the answer is ``not_run`` with the reason, never ``passed``.
    """
    resolved = target if isinstance(target, SingBoxTarget) else singbox_target(target)
    if binary is None:
        return 'not_run', _reason_text('E_EXPORT_CLIENT_MISSING', target=resolved.version,
                                       detail='no pinned client binary is configured')
    try:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'config.json'
            path.write_text(config_text, encoding='utf-8')
            done = subprocess.run([binary, 'check', '-c', str(path), '--log-level', 'error'],
                                  capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError:
        return 'not_run', _reason_text('E_EXPORT_CLIENT_MISSING', target=resolved.version,
                                       detail='the pinned client binary was not found')
    except (OSError, subprocess.SubprocessError) as exc:
        return 'failed', f'{type(exc).__name__}: {exc}'
    if done.returncode == 0:
        return 'passed', (done.stdout or done.stderr or '').strip()[:400]
    return 'failed', (done.stdout or done.stderr or '').strip()[:400]


# --------------------------------------------------------------------------
# Row rendering
# --------------------------------------------------------------------------

def _limit_rows(rows: Sequence[Mapping[str, Any]], supported: Sequence[str], cap: int) -> list[Mapping[str, Any]]:
    wanted = set(supported)
    chosen = [row for row in rows if str(row.get('proxy') or '') in wanted]
    return chosen[:cap] if cap else chosen


def _row_key(row: Mapping[str, Any]) -> str:
    return str(row.get('endpoint_id') or row.get('proxy') or '')


# Keys a row must never carry into an artifact.  ``access_id`` and
# ``access_revision`` are references and stay; anything that smells like a value
# is dropped, because a caller handing us a row with a secret in it is enough to
# leak that secret into a file the user then shares.
REDACTED_KEYS = ('password', 'passwd', 'pass', 'username', 'user', 'login', 'token',
                 'secret', 'api_key', 'apikey', 'credential', 'credentials', 'auth', 'secret_ref', 'direct_auth_uri')
_REDACTED_KEYS = frozenset(REDACTED_KEYS)


def redact_row(row: Mapping[str, Any]) -> dict[str, Any]:
    """One row without any value that could authenticate somebody.

    A published row refers to its access (``access_id``) and never carries the
    access itself, and ``proxy`` keeps only ``scheme://host:port`` even if a
    caller passed userinfo in it (F28, §4.4).
    """
    item = {name: value for name, value in row.items()
            if name.lower() not in _REDACTED_KEYS or (name == 'direct_auth_uri' and value is None)}
    proxy = item.get('proxy')
    parsed = _endpoint(str(proxy)) if proxy else None
    if parsed is None and proxy and '@' in str(proxy):
        # A malformed port can prevent userinfo removal. Never retain the raw URI.
        raise ExportError('E_VALIDATION_FIELD', 'Invalid credential-bearing endpoint')
    if parsed is not None:
        scheme, host, port = parsed
        # IPv6 keeps its brackets: a bare host:port is not a parseable endpoint.
        item['proxy'] = f'{scheme}://[{host}]:{port}' if ':' in host else f'{scheme}://{host}:{port}'
    return item


def attach_admission(rows: Iterable[Mapping[str, Any]], selection: core.Selection | None) -> list[dict[str, Any]]:
    """Add ``age_seconds``/``admission_reason`` to rows, computed at issue time.

    Both fields are transport, not storage: they come from the admission that
    was actually made, so a snapshot cannot claim a reason it never decided.
    Every row is redacted on the way through.
    """
    return list(_admission_rows(rows, selection))


def _admission_rows(rows, selection):
    decisions = {}
    measurements = {}
    if selection is not None:
        for decision in selection.admissions:
            key = decision.endpoint_id
            previous = decisions.get(key)
            if previous is not None:
                # Sorting, top-N and stripping public access references can
                # leave only the original measurement times to distinguish
                # two revisions. Prefer the admitted revision on an exact tie.
                for candidate in (previous, decision):
                    stamp = (key, candidate.checked_at, candidate.valid_until)
                    if candidate.admitted or stamp not in measurements:
                        measurements[stamp] = candidate
            if previous is None or decision.admitted or not previous.admitted:
                decisions[key] = decision
    for row in rows:
        item = redact_row(row)
        if 'exit_country' in item or any(k in item for k in exit_regions.FIELDS):
            item.update(exit_regions.describe(item.get('exit_country'), item.get('exit_city')))
        key = _row_key(row)
        decision = decisions.get(key)
        if measurements:
            checked, until = row.get('checked_at'), row.get('valid_until')
            if isinstance(checked, (int, float)) and isinstance(until, (int, float)):
                decision = measurements.get((key, checked, until), decision)
        if decision is not None:
            item.update(decision.as_dict())
            item['admission_reason'] = decision.reason_code or 'OK'
        else:
            item['age_seconds'] = None
            item['admission_reason'] = item.get('admission_reason')
            item['time_state'] = item.get('time_state')
        yield item


def render_txt(rows: Sequence[Mapping[str, Any]]) -> str:
    """One canonical endpoint per line; no credentials, ever."""
    return ''.join(f"{row.get('proxy')}\n" for row in rows if row.get('proxy'))


def render_hostport(rows: Sequence[Mapping[str, Any]]) -> str:
    """``host:port`` once each, in rank order.

    The list carries no protocol, so one port that works as both HTTP and
    SOCKS5 (a mixed proxy, or ``--detect-protocols``) is one line, not two.
    """
    addresses = dict.fromkeys(_address(row.get('proxy')) for row in rows if row.get('proxy'))
    return ''.join(f'{address}\n' for address in addresses)


def render_snapshot_txt(rows: Sequence[Mapping[str, Any]], *, status: Mapping[str, Any]) -> str:
    """The same list, headed by what it is, because a static file cannot expire.

    A plain ``proxies.txt`` cannot take its own TTL back, so the promise is shown
    as text rather than made silently (F09, §2.4).
    """
    lines = [
        '# Proxy Workbench snapshot.',
        f"# generation: {status.get('generation')}",
        f"# kind: {status.get('kind')}",
        f"# profile: {status.get('profile')} revision {status.get('profile_revision')}",
        f"# collection: {status.get('collection_id')}",
        f"# scope_digest: {status.get('scope_digest')}",
        f"# published_at: {status.get('published_at')}",
        f"# expires_at: {status.get('expires_at')}",
        f"# max_age_seconds: {status.get('max_age_seconds')}",
        f"# rows: {len(rows)}",
        '# ' + tr("Этот статический файл не может отозвать сам себя. Проверяйте истёкшие строки заново:",
                  "This static file cannot revoke itself. Re-check rows past expires_at."),
    ]
    return '\n'.join(lines) + '\n' + render_txt(rows)


def render_csv(rows: Sequence[Mapping[str, Any]], fields: Sequence[str] = ROW_FIELDS) -> str:
    return _redacted_csv(map(redact_row, rows), fields)


def _redacted_csv(rows, fields=ROW_FIELDS):
    buffer = io.StringIO(newline='')
    writer = csv.writer(buffer)
    fields = list(fields)
    writer.writerow(fields)
    # Preserve the public column whitelist for callers requesting a subset
    # or unknown fields. The CSV writer emits None as an empty cell.
    columns = [name if name in ROW_FIELDS else None for name in fields]
    for row in rows:
        writer.writerow(_flat(row, columns))
    return buffer.getvalue()


def render_json(rows: Sequence[Mapping[str, Any]]) -> str:
    return _redacted_json(map(redact_row, rows))


def _redacted_json(rows):
    return ''.join(_ranked_blocks(rows))


def _ranked_blocks(rows):
    """Keep the original framing and field order without one huge string."""
    encode = json.JSONEncoder(ensure_ascii=False, default=str).encode
    parts = ['[\n']
    size = 0
    for index, row in enumerate(rows):
        if index:
            parts.append(',\n')
        line = _encode_record(row, encode)
        parts.append(line)
        size += len(line)
        if size >= 256 * 1024:
            yield ''.join(parts)
            parts.clear()
            size = 0
    parts.append('\n]\n')
    yield ''.join(parts)


def _encode_record(row, encode):
    samples = row.get('samples')
    if not isinstance(samples, _EncodedSamples):
        return encode(row)
    # Keep the original key order, regardless of where samples appears.
    # Do not search and replace inside values or nested JSON objects.
    fields = iter(row.items())
    before = {}
    for name, value in fields:
        if name == 'samples':
            break
        before[name] = value
    after = dict(fields)
    return ''.join((encode(before)[:-1], ', ' if before else '', '"samples": ', samples.text,
                    ', ' if after else '', encode(after)[1:]))


def render_current_results(rows: Sequence[Mapping[str, Any]], fmt: str, *, exit_region=False) -> str:
    """Render already admitted measurements in order, without re-reading the clock."""
    if fmt not in ('txt', 'csv', 'json'):
        raise ValueError(tr('Неизвестный формат результатов.', 'Unknown results format.'))
    fields = ('proxy', 'country', 'checked_at', 'valid_until', 'latency_ms', 'min_target_reliability')

    if exit_region:
        fields += ('exit_country', *exit_regions.FIELDS)

    def number(value):
        # Also rejects bool, non-finite floats and integers too large for a double.
        return value if type(value) in (int, float) and 0 <= value <= sys.float_info.max else None

    projected = []
    for row in rows:
        proxy = row.get('proxy') if isinstance(row, Mapping) else None
        # Require the canonical spelling. Never repair userinfo, paths or scoped
        # IPv6 addresses that could disclose a local interface name.
        if type(proxy) is not str or '%' in proxy or not proxy.isascii() or normalize_custom(proxy) != proxy:
            raise ValueError(tr('Некорректный адрес в результатах.', 'Invalid address in results.'))
        checked = number(row.get('checked_at'))
        until = number(row.get('valid_until'))
        if not checked or until is None or until <= checked:
            raise ValueError(tr('Некорректный срок действия замера.', 'Invalid measurement lifetime.'))
        country = row.get('country')
        reliability = number(row.get('min_target_reliability'))
        projected.append(dict(
            proxy=proxy,
            country=country.upper() if type(country) is str and re.fullmatch('[a-zA-Z]{2}', country) else None,
            checked_at=checked, valid_until=until,
            latency_ms=number(row.get('latency_ms')),
            min_target_reliability=reliability if reliability is not None and reliability <= 1 else None))
        if exit_region:
            code = row.get('exit_country')
            code = code.upper() if type(code) is str and re.fullmatch('[a-zA-Z]{2}', code) else None
            projected[-1].update(exit_country=code, **exit_regions.describe(code, row.get('exit_city')))
    if fmt == 'txt':
        return render_txt(projected)
    if fmt == 'csv':
        return render_csv(projected, fields)
    return render_json(projected)


def render_protocol_files(rows: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """``host:port`` per protocol; a row of another protocol is simply not here."""
    buckets: dict[str, list[str]] = {scheme: [] for scheme in PROTOCOL_EXPORTS}
    for row in rows:
        proxy = str(row.get('proxy') or '')
        if not proxy:
            continue
        scheme = proxy_protocol(proxy)
        if scheme in buckets:
            buckets[scheme].append(_address(proxy))
    return {name: ''.join(f'{line}\n' for line in buckets[scheme])
            for scheme, name in PROTOCOL_EXPORTS.items()}


def render_proxychains(rows: Sequence[Mapping[str, Any]]) -> str:
    header = ('# Paste into the [ProxyList] section of proxychains.conf '
              '(HTTPS proxies are not supported there).\n')
    lines = []
    for row in rows:
        proxy = str(row.get('proxy') or '')
        if not proxy or proxy_protocol(proxy) not in PROXYCHAINS_TYPES:
            continue
        host, _, port = _address(proxy).rpartition(':')
        lines.append(f'{PROXYCHAINS_TYPES[proxy_protocol(proxy)]} {host.strip("[]")} {port}\n')
    return header + ''.join(lines)


def render_pac(rows: Sequence[Mapping[str, Any]], options: ExportOptions | None = None) -> str:
    """Browser PAC from the usable rows; never a DIRECT fallback."""
    options = options or ExportOptions()
    report = compat_report(rows, 'pac', options=options)
    return _render_pac(rows, options, report)


def _render_pac(rows, options, report):
    usable = _limit_rows(rows, report.supported, options.limit('pac'))
    return formats.pac([str(row.get('proxy')) for row in usable])


def render_clash(rows: Sequence[Mapping[str, Any]], options: ExportOptions | None = None) -> str:
    """A Clash/Mihomo config; empty stays ``MATCH,REJECT`` (formats.clash)."""
    options = options or ExportOptions()
    report = compat_report(rows, 'clash', options=options)
    return _render_clash(rows, options, report)


def _render_clash(rows, options, report):
    return formats.clash(_limit_rows(rows, report.supported, options.limit('clash')))


def _address(proxy: Any) -> str:
    return str(proxy).partition('://')[2] or str(proxy)


def _flat(row: Mapping[str, Any], columns: Sequence[str | None]) -> list[Any]:
    """CSV view: nested verdict objects become columns, credentials never appear.

    ``reputation_status`` is derived with the engine's own function when the row
    does not carry it, so the column is a verdict and not an empty cell.
    """
    data = dict(row)
    speed = data.get('speed') if isinstance(data.get('speed'), Mapping) else {}
    anonymity = data.get('anonymity') if isinstance(data.get('anonymity'), Mapping) else {}
    history = data.get('history') if isinstance(data.get('history'), Mapping) else {}
    data['anonymity'] = anonymity.get('level', '')
    data['anonymity_signals'] = ','.join(str(item) for item in (anonymity.get('signals') or []))
    data['checks'] = history.get('checks', data.get('checks', ''))
    data['passes'] = history.get('passes', data.get('passes', ''))
    data['mbps'] = speed.get('mbps', data.get('mbps', ''))
    data['reputation_status'] = data.get('reputation_status') or reputation_status(data)
    source_keys = data.get('source_keys')
    if isinstance(source_keys, (list, tuple, set, frozenset)):
        data['source_keys'] = ','.join(str(item) for item in source_keys)
    tags = data.get('tags')
    if isinstance(tags, (list, tuple, set, frozenset)):
        data['tags'] = ','.join(str(item) for item in tags)
    return [data.get(name) if name is not None else None for name in columns]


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


# --------------------------------------------------------------------------
# Writing and publishing
# --------------------------------------------------------------------------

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


def _atomic_write(path: Path, content: str) -> None:
    """Replace one file in one step; a reader never sees a half-written pointer."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    retry_file_access(lambda: temporary.write_bytes(content.encode('utf-8')))
    retry_file_access(lambda: os.replace(temporary, path))


class _DigestWriter:
    """csv.writer and the JSON encoder share the same exact UTF-8 byte accounting."""

    def __init__(self, stream):
        self.stream = stream
        self.digest = hashlib.sha256()

    def write(self, text):
        raw = text.encode('utf-8')
        self.stream.write(raw)
        self.digest.update(raw)
        return len(text)

    def metadata(self):
        return {'bytes': self.stream.tell(), 'sha256': self.digest.hexdigest()}


def _write_ranked(directory, rows, selection, options):
    """Emit the full measurements once. Later formats only need endpoint facts."""
    compact = []
    with (directory / 'ranked.csv').open('wb') as table, (directory / 'ranked.json').open('wb') as ranked:
        csv_output, json_output = _DigestWriter(table), _DigestWriter(ranked)
        writer = csv.writer(csv_output)
        writer.writerow(ROW_FIELDS)

        def records():
            for row in _admission_rows(rows, selection):
                if options.wants_credentials:
                    row = _with_access_reference(row)
                writer.writerow(_flat(row, ROW_FIELDS))
                compact.append({'proxy': row.get('proxy'), 'country': row.get('country'),
                                'access_id': row.get('access_id') or row.get('access_ref')})
                yield row

        for block in _ranked_blocks(records()):
            json_output.write(block)
        return compact, {'ranked.json': json_output.metadata(), 'ranked.csv': csv_output.metadata()}


def write_snapshot(directory: Any, rows: Iterable[Mapping[str, Any]], *, scope: ExportScope,
                   options: ExportOptions | None = None, kind: str = 'published',
                   policy: core.Policy | None = None, grant: SecretGrant | None = None,
                   selection: core.Selection | None = None, now: float | None = None,
                   run_state: Mapping[str, Any] | None = None,
                   extra: Mapping[str, Any] | None = None,
                   client: ResolvedClientTarget | None = None,
                   denylist_digest: str | None = None) -> Artifact:
    """Write one immutable generation and return it.  The pointer is not touched.

    Nothing here can change the active pool: that is :func:`publish`'s job, and
    only for ``kind='published'``.  A selection, a top-N slice and a search
    result all land here.

    ``client`` is the resolved target version and client binary.  Left out, it
    is resolved from the options, the environment and ``client.json`` beside
    the snapshots, so a caller that never mentions a client still gets the
    compatibility decision recorded honestly instead of an unverified file.
    """
    if kind not in ARTIFACT_KINDS:
        raise ExportError('E_VALIDATION_FIELD', f'kind must be one of {ARTIFACT_KINDS}')
    options = options or ExportOptions()
    policy = policy or core.Policy()
    if options.wants_credentials:
        (grant or SecretGrant()).check(scope)
    root = Path(directory)
    resolved_client = client or resolve_client_target(options, directory=root)
    generations = root / 'generations'
    generations.mkdir(parents=True, exist_ok=True)
    published_at = float(now if now is not None
                         else (options.published_at if options.published_at is not None else time.time()))
    name = generation_name()
    generation = generations / name
    manifest = {}
    generation.mkdir()
    try:
        selected = islice(rows, min(sys.maxsize, options.top)) if options.top else rows
        granted_rows, ranked = _write_ranked(generation, selected, selection, options)
        if not granted_rows and options.empty_policy == EMPTY_ERROR:
            raise ExportError('E_STATE_NO_PROXIES',
                              tr('Задание не дало ни одной строки, а политика требует явной ошибки.',
                                 'The job produced no rows and the policy asks for an explicit error.'))
        facts = list(_compat_rows(granted_rows))
        reports = {fmt: _format_report(facts, fmt, options) for fmt in ('pac', 'clash', 'txt')}
        files = {
            'proxies.txt': render_txt(granted_rows),
            'hostport.txt': render_hostport(granted_rows),
            **ranked,
            'proxychains.txt': render_proxychains(granted_rows),
            'proxy.pac': _render_pac(granted_rows, options, reports['pac']),
            'clash.yaml': _render_clash(granted_rows, options, reports['clash'])}
        files.update(render_protocol_files(granted_rows))
        singbox, reports['singbox'] = _singbox_with_report(granted_rows, options, resolved_client.target, facts)
        if singbox is not None:
            files['singbox.json'] = singbox
        compat = _compatibility(facts, options, reports, resolved_client, written=tuple(files))
        del facts, reports
        extra = dict(extra or {})
        if kind == 'published':
            extra['comparison_key'] = _report_comparison_key(scope, policy, options, extra, compat,
                                                            denylist_digest)

        status = build_status(kind=kind, generation=name, scope=scope, policy=policy,
                              options=options, rows=granted_rows, selection=selection,
                              now=published_at, run_state=run_state, compat=compat, extra=extra)
        files['snapshot.txt'] = render_snapshot_txt(granted_rows, status=status.as_dict())
        for filename, content in files.items():
            target = generation / filename
            # Manifest hashes describe bytes, so write those exact bytes.
            # Text mode translates LF to CRLF on Windows and otherwise makes
            # every freshly published generation fail its own verification.
            if isinstance(content, str):
                raw = content.encode('utf-8')
                target.write_bytes(raw)
                manifest[filename] = {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
            else:
                # The two ranked files were streamed before rendering the other formats.
                manifest[filename] = content
            if options.readonly:
                target.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        # status.json carries the manifest of everything else, so a reader that
        # pinned this generation can verify it without the pointer.
        report = status.as_dict()
        report['manifest'] = manifest
        target = generation / 'status.json'
        target.write_bytes((json.dumps(report, indent=2, ensure_ascii=False, default=str) + '\n').encode('utf-8'))
        if options.readonly:
            target.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    except BaseException:
        remove_generation(generation)
        raise
    return Artifact(id=secrets.token_hex(8), kind=kind, generation=name, directory=generation,
                    files=(*files, 'status.json'), manifest=manifest, status=status)


def _report_comparison_key(scope, policy, options, extra, compat, denylist_digest):
    """Identity of the rules, independent of rows, counts and publication time."""
    criterion = policy.country_criterion
    if ((criterion is not None and not callable(getattr(criterion, 'digest', None)))
            or (policy.deny_match is not None and denylist_digest is None)):
        return None
    return _digest({
        'version': 1,
        'scope': scope.canonical(),
        'network': scope.core_scope.network_id,
        'profile_network': scope.identity.network_id,
        'request_profile': extra.get('request_profile_digest'),
        'max_age': policy.max_age_seconds,
        'min_success': policy.min_success,
        'min_anonymity': policy.min_anonymity,
        'strict': policy.strict,
        'protocol': policy.protocol,
        'countries': sorted(policy.countries),
        'unknown_country': policy.unknown_country,
        'country_criterion': criterion.digest() if criterion is not None else None,
        'exclude_hosting': policy.exclude_hosting,
        'denied': sorted(policy.denied),
        'denylist': denylist_digest,
        'max_latency': policy.max_latency_ms,
        'required_capabilities': sorted(policy.required_capabilities),
        'future_tolerance': policy.future_tolerance_seconds,
        'backfill_legacy_ttl': policy.backfill_legacy_ttl,
        'allow_missing_identity': policy.allow_missing_identity,
        'sort': options.sort,
        'top': options.top,
        'limits': dict(options.limits),
        'credentials': options.credentials,
        'client_target': compat.get('client_target'),
        'client_target_state': compat.get('client_target_state'),
        'empty_policy': options.empty_policy,
        'set_ttl_seconds': options.set_ttl_seconds,
    })


def _with_access_reference(row: Mapping[str, Any]) -> dict[str, Any]:
    """Attach the *reference* to the access.  The value lives in the vault.

    A direct-auth URI is deliberately not built: the file says where the
    credential is, not what it is, so a copy of the artifact is not a copy of
    the secret (F28, §5.2).
    """
    item = dict(row)
    access_id = item.get('access_id')
    if access_id:
        item['access_ref'] = f'access:{access_id}@{int(item.get("access_revision") or 1)}'
        item['credentials_state'] = 'reference'
        item['direct_auth_uri'] = None
    return item


def _singbox_with_report(rows: Sequence[Mapping[str, Any]], options: ExportOptions,
                         target: SingBoxTarget, facts) -> tuple[str | None, CompatReport]:
    """Render the file and say, in the report, how far it was checked.

    Returns ``(None, report)`` when the only thing left to write is the
    version-dependent reject and no version was established: the artifact then
    carries every other file, the sing-box entry is marked as not written, and
    the reason plus the action are in ``status.json`` where a GUI or an API can
    show them.  That is a fail-closed generation error, not a silent choice of
    a deprecated shape.
    """
    if not target.supported:
        raise ExportError(target.reason or 'E_EXPORT_TARGET_UNVERIFIED', target=target.version,
                          verified=_version_text(SINGBOX_MAX_VERIFIED),
                          minimum=_version_text(SINGBOX_MIN_VERIFIED))
    report = _format_report(facts, 'singbox', options, target=target.version, target_state=target.state)
    if not report.supported and not target.version_dependent_reject_available:
        return None, replace(report,
                             reasons=('E_EXPORT_TARGET_UNPINNED',),
                             warnings=tuple(report.warnings) + (_reason_text('E_EXPORT_TARGET_UNPINNED'),),
                             state_detail=core.DETAIL_NO_MATCH)
    text = _render_singbox(rows, options, target, report)
    if options.client_binary:
        result, detail = client_check(text, target, binary=options.client_binary)
        report = replace(report, client_check=result, client_detail=detail)
        if result == 'failed':
            raise ExportError('E_EXPORT_CLIENT_REJECTED', target=target.version, detail=detail)
    elif not target.configured:
        report = replace(report, warnings=tuple(report.warnings)
                         + (_reason_text('E_EXPORT_TARGET_LEGACY_OPTIN' if target.legacy_optin
                                         else 'E_EXPORT_TARGET_UNPINNED'),))
    return text, report


def _compatibility(facts, options: ExportOptions,
                   reports: Mapping[str, CompatReport], client: ResolvedClientTarget,
                   written: Sequence[str] = ()) -> dict[str, Any]:
    """Per-file preview plus the rows no file could carry, with reasons."""
    files: dict[str, Any] = {}
    unsupported: list[dict[str, Any]] = []
    counted_formats = set()
    unsupported_total = 0
    warnings: list[str] = []
    per_file: Sequence[tuple[str, str]] = (('proxies.txt', 'txt'), ('snapshot.txt', 'txt'),
                                           ('hostport.txt', 'txt'), ('ranked.json', 'json'),
                                           ('ranked.csv', 'csv'), ('protocol files', 'protocol'),
                                           ('proxychains.txt', 'proxychains'), ('proxy.pac', 'pac'),
                                           ('clash.yaml', 'clash'), ('singbox.json', 'singbox'))
    for name, fmt in per_file:
        report = reports.get(fmt) or _format_report(facts, fmt, options)
        fail_closed = not report.supported and bool(facts)
        summary = report.as_dict(unsupported_limit=options.unsupported_limit)
        summary['fail_closed'] = fail_closed or summary['fail_closed']
        summary['written'] = bool(written) is False or name in written
        summary['state_detail'] = core.DETAIL_NO_MATCH if fail_closed else summary['state_detail']
        files[name] = summary
        warnings.extend(report.warnings)
        if fmt in counted_formats:
            continue
        counted_formats.add(fmt)
        # Count unique (format, proxy) pairs without expanding all rejected
        # records to dictionaries when only the first few are shown.
        seen = set()
        for item in report.unsupported:
            if item.proxy in seen:
                continue
            seen.add(item.proxy)
            if options.unsupported_limit < 0 or len(unsupported) < options.unsupported_limit:
                unsupported.append(item.as_dict())
        unsupported_total += len(seen)
    return {'files': files,
            'unsupported': unsupported[:options.unsupported_limit],
            'unsupported_total': unsupported_total,
            'warnings': sorted(set(warnings)),
            'credentials': options.credentials,
            'client_target': client.target.version,
            'client_target_state': client.target.state,
            'client_target_source': client.source,
            'client_binary': client.binary,
            'client_check': reports['singbox'].client_check,
            'client_target_required': options.client_target is None and client.source == 'unconfigured'}


def _publication_digest(status):
    """Bind the event fields and every file checksum, without copying private metadata."""
    return _digest({key: status.get(key) for key in (
        'generation', 'kind', 'state', 'published_at', 'expires_at', 'schema_version', 'manifest',
        'stop_reason', 'selection_requested', 'scope_candidates', 'checked', 'passed', 'exported')})


def _publication_window(pointer):
    """Oldest first. Older exporters commit only the current generation."""
    if 'recent_publications' not in pointer:
        return {}
    entries = pointer['recent_publications']
    if (pointer.get('kind') != 'published' or not isinstance(entries, list)
            or not 1 <= len(entries) <= _PUBLICATION_LIMIT):
        raise ValueError
    result = {}
    for pair in entries:
        if (not isinstance(pair, list) or len(pair) != 2 or not valid_generation_name(pair[0])
                or len(pair[0]) > 128 or pair[0] in result
                or not isinstance(pair[1], str) or not _REPORT_CHECKSUM.fullmatch(pair[1])):
            raise ValueError
        result[pair[0]] = pair[1]
    if entries[-1][0] != pointer.get('generation'):
        raise ValueError
    return result


def _publication_entries(root, artifact):
    try:
        previous = _report_json(root / POINTER_NAME)
        recent = _publication_window(previous) if isinstance(previous, dict) else {}
    except (OSError, ValueError, RecursionError):
        recent = {}
    # Republish / rollback starts a new chain. Do not retain later releases.
    if artifact.generation in recent:
        recent.clear()
    report = artifact.status.as_dict()
    report['manifest'] = artifact.manifest
    recent[artifact.generation] = _publication_digest(report)
    keep = max(1, min(int(artifact.status.options.keep_generations), _PUBLICATION_LIMIT))
    return list(recent.items())[-keep:]


def publish(artifact: Artifact, directory: Any, *, confirm: bool = False,
            pointer_name: str = POINTER_NAME) -> Pointer:
    """Switch the active pointer.  The only act that changes the active pool.

    ``kind='selection'`` is refused outright: exporting what the user
    highlighted must never repoint an already connected client (defect 7,
    R04).  ``kind='diagnostic'`` may only reach the diagnostic pointer, never
    the active one.  The confirmation is required because a running client
    cannot be moved back to the previous generation by this call.
    """
    if artifact.kind == 'selection':
        raise ExportError('E_VALIDATION_FIELD',
                          tr('Выделенная выборка публикуется только как отдельный артефакт.',
                             'A selected slice is published only as its own artifact.'))
    if artifact.kind == 'diagnostic' and pointer_name != DIAGNOSTIC_POINTER_NAME:
        raise ExportError('E_VALIDATION_FIELD',
                          tr('Диагностический снимок не переключает активный указатель.',
                             'A diagnostic snapshot never switches the active pointer.'))
    if artifact.kind not in ARTIFACT_KINDS:
        raise ExportError('E_VALIDATION_FIELD', f'kind must be one of {ARTIFACT_KINDS}')
    if not confirm:
        raise ExportError('E_STATE_PUBLISH_UNCONFIRMED')
    root = Path(directory)
    pointer = Pointer(generation=artifact.generation, kind=artifact.kind,
                      schema_version=SNAPSHOT_SCHEMA_VERSION, state=artifact.status.state,
                      files=artifact.files, manifest=dict(artifact.manifest),
                      scope_digest=artifact.status.digest, published_at=artifact.status.published_at,
                      expires_at=artifact.status.expires_at,
                      profile_id=artifact.status.scope.identity.profile_id,
                      profile_revision=artifact.status.scope.identity.profile_revision,
                      collection_id=artifact.status.scope.identity.collection_id)
    document = pointer.as_dict()
    if pointer_name == POINTER_NAME and artifact.kind == 'published':
        document['recent_publications'] = _publication_entries(root, artifact)
    _atomic_write(root / pointer_name, json.dumps(document, ensure_ascii=False, default=str) + '\n')
    prune_generations(root, keep=artifact.status.options.keep_generations, current=artifact.generation)
    return pointer


def remove_generation(path: Any) -> None:
    """Delete a generation directory, clearing the read-only bit it was given."""
    directory = Path(path)
    if not directory.is_dir():
        return
    for item in directory.iterdir():
        try:
            item.chmod(stat.S_IRUSR | stat.S_IWUSR)
        except OSError:
            pass
    shutil.rmtree(directory, ignore_errors=True)


def prune_generations(directory: Any, *, keep: int = 3, current: str | None = None) -> tuple[list[str], list[str]]:
    """Drop old generations, newest first, never the current one."""
    root = Path(directory) / 'generations'
    if not root.is_dir():
        return [], []
    entries = sorted((item for item in root.iterdir()
                      if item.is_dir() and valid_generation_name(item.name)),
                     key=lambda item: item.stat().st_mtime, reverse=True)
    if current is None:
        pointer = read_pointer(root.parent)
        current = pointer.generation if pointer else None
    others = [item for item in entries if item.name != current]
    keep_others = max(0, int(keep) - (1 if current else 0))
    removed, failed = [], []
    for item in others[keep_others:]:
        try:
            remove_generation(item)
            removed.append(item.name)
        except OSError:
            failed.append(item.name)
    return removed, failed


def read_pointer(directory: Any, pointer_name: str = POINTER_NAME) -> Pointer | None:
    """Read one pointer.  A broken name is not a path, so it is not followed."""
    path = Path(directory) / pointer_name
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(data, Mapping) or not valid_generation_name(data.get('generation')):
        return None
    return Pointer(generation=str(data['generation']), kind=str(data.get('kind') or 'published'),
                   schema_version=int(data.get('schema_version') or 1), state=str(data.get('state') or ''),
                   files=tuple(data.get('files') or ()), manifest=dict(data.get('manifest') or {}),
                   scope_digest=str(data.get('scope_digest') or ''), published_at=data.get('published_at'),
                   expires_at=data.get('expires_at'), profile_id=data.get('profile_id'),
                   profile_revision=data.get('profile_revision'),
                   collection_id=data.get('collection_id'))


_SUMMARY_MIN_BYTES = 256 * 1024
_SUMMARY_CHUNK = 64 * 1024


def _short_attempts(prefix: bytes) -> bool:
    # Rows with many attempts benefit more from the SQLite projection.
    count = prefix.count(b'\n') - 1  # Exclude the opening bracket.
    return (prefix.startswith(b'[\n{') and count >= 32 and b'"samples"' in prefix
            and prefix.count(b'"attempt":') < 12 * count)


def _summary_records(raw: bytes, *, allow_short_rows: bool = False) -> list | None:
    """Project rows written by _redacted_json, or request normal decoding.

    The API never exposes individual attempts. SQLite can validate them
    without allocating a Python object for every sample. Accept only the
    writer's one-object-per-line framing, with every separator accounted for.
    """
    if len(raw) < _SUMMARY_MIN_BYTES or not raw.startswith(b'[\n{') or not raw.endswith(b'}\n]\n'):
        return None
    # Short rows can still hold many attempt dictionaries. Estimate the
    # allocation cost on a prefix. Both decoders still validate every
    # row including the omitted attempts.
    prefix = raw[:_SUMMARY_CHUNK]
    complete_rows = prefix.count(b'\n') - 1  # Exclude the opening bracket.
    if b'"samples"' not in prefix:
        return None
    if complete_rows >= 32:
        if not allow_short_rows:
            return None
        if _short_attempts(prefix):
            with io.BytesIO(raw) as stream:
                return _short_summaries(stream, stream.read(_SUMMARY_CHUNK))
    limit = sys.get_int_max_str_digits()
    long_integer = re.compile(rb'[0-9]{%d}' % (limit + 1)) if limit else None
    # Any run longer than the limit contains at least four consecutive
    # digits when sampled at this stride, regardless of its starting offset.
    # Only scan the full line with the expensive regex on a possible hit.
    stride = max(1, limit // 4)
    digit_run = re.compile(rb'[0-9]{4}')
    stmt = "SELECT CASE WHEN json_valid(?1) THEN json_remove(?1,'$.samples') END"
    records = io.StringIO()
    records.write('[')
    try:
        with closing(sqlite3.connect(':memory:')) as conn, io.BytesIO(raw) as stream:
            stream.seek(2)
            end = len(raw) - 2
            while stream.tell() < end:
                line = stream.readline()
                last = stream.tell() == end
                suffix = b'\n' if last else b',\n'
                if not line.startswith(b'{') or not line.endswith(b'}' + suffix):
                    return None
                # Do not let SQLite hide invalid suffixes or a Python integer
                # overflow in an omitted sample. Keep legacy decoding for
                # unusually deep documents as well.
                if (b'\0' in line or (long_integer and len(line) > limit
                                      and digit_run.search(line[::stride]) and long_integer.search(line))
                        or line.count(b'[') + line.count(b'{') > sys.getrecursionlimit() // 2):
                    return None
                text = line.removesuffix(suffix).decode('utf-8')
                summary = conn.execute(stmt, (text,)).fetchone()[0]
                if summary is None:
                    return None
                records.write(summary)
                records.write(']' if last else ',')
    except sqlite3.Error:
        # A Python build without SQLite's JSON extension can read the same files.
        return None
    return json.loads(records.getvalue())


def _short_summaries(stream, block: bytes, digest=None, *, chunks=None) -> list | None:
    """Decode and hash the same batches. Never commit a partial list.

    Each block ends at a literal array separator or the closing bracket.
    Decoding its interior between brackets checks the omitted attempts too.
    A separator inside a nested array can split a valid row. Retry the
    complete document in that case, without reusing any rows or digest.
    """
    rows = []
    start = 2  # Skip the opening bracket and newline on the first read.
    while True:
        block += stream.readline(_SUMMARY_CHUNK)
        if not block.startswith(b'{', start):
            return None
        last = not block.endswith(b'},\n')
        if last:
            # The final row and closing bracket can straddle the read.
            block += stream.read(2)
            if not block.endswith(b'}\n]\n') or stream.read(1):
                return None
        if digest is not None:
            digest.update(block)
        end = -3 if last else -2
        batch = chunks.lookup(len(rows), memoryview(block)[start:end]) if chunks is not None else None
        if batch is None:
            try:
                batch = json.loads('[' + block[start:end].decode('utf-8') + ']')
            except json.JSONDecodeError:
                return None
            for row in batch:
                if type(row) is not dict:
                    return None
                row.pop('samples', None)
        if chunks is not None:
            chunks.record(len(rows), len(batch))
        rows.extend(batch)
        if last:
            return rows
        start = 0
        block = stream.read(chunks.block_size if chunks is not None else _SUMMARY_CHUNK)


def _read_ranked(path: Path, generation: str, *, include_samples: bool, verify: bool,
                 chunks=None) -> tuple[list, str | None]:
    """Return all rows and, for verified loads, the SHA-256 of their source bytes."""
    rows = None
    if include_samples or path.stat().st_size < _SUMMARY_MIN_BYTES:
        if chunks is not None:
            chunks.discard()
        raw = path.read_bytes()
    else:
        with path.open('rb') as stream:
            prefix = stream.read(_SUMMARY_CHUNK)
            short = _short_attempts(prefix)
            if short:
                digest = hashlib.sha256() if verify else None
                rows = _short_summaries(stream, prefix, digest, chunks=chunks)
                if rows is not None:
                    if chunks is not None:
                        chunks.done()
                    return rows, digest.hexdigest() if verify else None
            # Rewind the same descriptor. The fallback hashes its own bytes.
            if chunks is not None:
                chunks.discard()
            stream.seek(0)
            raw = stream.read()
        if not short:
            rows = _summary_records(raw, allow_short_rows=True)
    if rows is None:
        rows = json.loads(raw.decode('utf-8'))
    if not isinstance(rows, list) or any(type(row) is not dict for row in rows):
        raise ExportError('E_VALIDATION_SCHEMA', f'ranked.json of {generation} is not a row list')
    if not include_samples:
        for row in rows:
            row.pop('samples', None)
    return rows, hashlib.sha256(raw).hexdigest() if verify else None


def _generation_status(folder, name):
    status = status_from_dict(json.loads((folder / 'status.json').read_text(encoding='utf-8')))
    if status.generation and status.generation != name:
        raise ExportError('E_STATE_SNAPSHOT_MIXED', pointer=name, generation=name,
                          declared=status.generation)
    return status


def verify_republication(directory: Any, generation: str, ranked_sha256: str) -> SnapshotStatus | None:
    """Verify a new publication of previously decoded bytes, including every manifest file."""
    if not valid_generation_name(generation) or not ranked_sha256:
        return None
    folder = Path(directory) / 'generations' / generation
    status = _generation_status(folder, generation)
    manifest = status.extra.get('manifest')
    if (status.generation != generation or status.kind != 'published' or status.legacy
            or not isinstance(manifest, dict) or not isinstance(manifest.get('ranked.json'), dict)
            or manifest['ranked.json'].get('sha256') != ranked_sha256):
        return None
    # Do not supply the previous digest as the digest of the new file.
    # Read and hash the new bytes even when the pointer claims an exact match.
    _verify_manifest(folder, generation, manifest, None)
    return status


def load_snapshot(directory: Any, generation: str | None = None, *, verify: bool = True,
                  now: float | None = None, include_samples: bool = True, _chunks=None) -> LoadedSnapshot:
    """Read one generation, by name or by pointer, and refuse what cannot be trusted.

    A consumer passes the generation it bound to and keeps reading that one: a
    later publication does not move it (defect 8, §1.2(3)).  ``schema_version``,
    the declared generation and the manifest checksums are all checked; a
    mismatch is a refusal, not an empty list. Readers that only need row
    verdicts can omit the detailed attempt arrays. Both paths verify the
    original bytes against the same manifest.
    """
    root = Path(directory)
    name = generation
    if name is None:
        pointer = read_pointer(root)
        if pointer is None:
            raise ExportError('E_STATE_NO_SNAPSHOT',
                              tr('Указатель активного поколения отсутствует или повреждён.',
                                 'The active generation pointer is missing or broken.'))
        name = pointer.generation
    if not valid_generation_name(name):
        raise ExportError('E_VALIDATION_FIELD', f'invalid generation name: {name!r}')
    directory_path = root / 'generations' / name
    try:
        status = _generation_status(directory_path, name)
        # Only the API opts into pre-projected blocks. Other consumers always
        # receive complete stored rows (optionally minus the attempts).
        reuse = _chunks is not None and verify and not include_samples and _chunks.begin(status)
        rows, ranked_sha256 = _read_ranked(directory_path / 'ranked.json', name,
                                           include_samples=include_samples, verify=verify,
                                           chunks=_chunks if reuse else None)
    except OSError as exc:
        raise ExportError('E_STATE_NO_SNAPSHOT', f'generation {name} is unreadable: {exc}') from None
    manifest = status.extra.get('manifest') or {}
    if verify:
        _verify_manifest(directory_path, name, manifest, ranked_sha256)
    moment = float(now if now is not None else time.time())
    return LoadedSnapshot(generation=name, kind=status.kind, status=status,
                          rows=tuple(rows), manifest=manifest,
                          now=moment, client_checks=dict(status.compat.get('client_checks') or {}))


def _open_manifest_member(path, flags):
    # A FIFO must not block open before we can check the actual descriptor.
    return os.open(path, flags | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0))


def _verify_manifest(directory: Path, generation: str, manifest: Mapping[str, Any], ranked_sha256: str | None) -> None:
    # The ranking digest comes from the exact bytes the decoder consumed.
    # Reuse one bounded buffer across the remaining files, including large CSV and client exports.
    buffer = memoryview(bytearray(64 * 1024))
    for name, entry in manifest.items():
        described = entry.get('sha256') if isinstance(entry, Mapping) else None
        if not described:
            continue
        try:
            if name == 'ranked.json' and ranked_sha256 is not None:
                actual = ranked_sha256
            else:
                digest = hashlib.sha256()
                if not name or '\0' in name or Path(name).name != name:
                    raise OSError('invalid manifest filename')
                with open(directory / name, 'rb', buffering=0, opener=_open_manifest_member) as stream:
                    info = os.fstat(stream.fileno())
                    if not stat.S_ISREG(info.st_mode):
                        raise OSError('not a regular snapshot file')
                    # Bound even a growing file by its initial length. Older
                    # manifests can omit the byte count.
                    remaining = info.st_size
                    if 'bytes' in entry and (type(entry['bytes']) is not int or entry['bytes'] != remaining):
                        raise OSError('incorrect snapshot file length')
                    while remaining:
                        size = stream.readinto(buffer)
                        if size is None or not 0 < size <= remaining:
                            raise OSError('incomplete or growing snapshot file')
                        digest.update(buffer[:size])
                        remaining -= size
                    # A non-blocking read returning None is not EOF.
                    if stream.readinto(buffer) != 0:
                        raise OSError('expected end of snapshot file')
                actual = digest.hexdigest()
        except OSError as exc:
            raise ExportError('E_STATE_SNAPSHOT_MANIFEST', name=name, generation=generation) from exc
        if actual != described:
            raise ExportError('E_STATE_SNAPSHOT_MANIFEST', name=name, generation=generation)


# Report listing reads bounded metadata and file sizes. The explicit compare
# request verifies and reads only the two canonical TXT membership lists.
_REPORT_METADATA_BYTES = 512 * 1024
_REPORT_MEMBER_BYTES = 8 * 1024 * 1024
_REPORT_FILES = frozenset(('proxies.txt', 'snapshot.txt', 'hostport.txt', 'ranked.json',
                          'ranked.csv', 'proxychains.txt', 'proxy.pac', 'clash.yaml',
                          *PROTOCOL_EXPORTS.values()))
_REPORT_COUNTS = ('checked', 'scope_candidates', 'passed', 'exported')
_REPORT_CHECKSUM = re.compile(r'[a-f0-9]{64}')


def _report_json(path: Path) -> Any:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > _REPORT_METADATA_BYTES:
        return None
    with path.open('rb') as handle:
        raw = handle.read(_REPORT_METADATA_BYTES + 1)
    if len(raw) > _REPORT_METADATA_BYTES:
        return None
    return json.loads(raw)


def _retained_report(directory: Path) -> tuple[dict, dict] | None:
    try:
        if not directory.is_dir() or directory.is_symlink() or directory.parent.is_symlink():
            return None
        data = _report_json(directory / 'status.json')
        if (not isinstance(data, dict) or type(data.get('schema_version')) is not int
                or data['schema_version'] not in SUPPORTED_SCHEMA_VERSIONS
                or data.get('generation') != directory.name or data.get('kind') != 'published'
                or data.get('state') not in (core.SELECTION_COMPLETE, core.SELECTION_PARTIAL, core.SELECTION_EMPTY)
                or type(data.get('selection_requested', 0)) is not int or data.get('selection_requested', 0) != 0):
            return None
        # A finished sweep may reject some or all rows. Its scope coverage
        # and stop reason are recorded independently of the result-set state.
        stop = data.get('stop_reason')
        if not isinstance(stop, str) or not (stop == 'complete' or stop.startswith(('want_short_', 'want_unreachable_'))):
            return None
        published = data.get('published_at')
        counts = {name: data.get(name) for name in _REPORT_COUNTS}
        if (type(published) not in (int, float) or not 0 < published < 8.64e12
                or any(type(value) is not int or value < 0 for value in counts.values())
                or counts['checked'] < counts['scope_candidates']):
            return None
        manifest = data.get('manifest')
        if not isinstance(manifest, dict) or not _REPORT_FILES <= manifest.keys() <= _REPORT_FILES | {'singbox.json'}:
            return None
        for name, entry in manifest.items():
            if not isinstance(entry, dict) or type(entry.get('bytes')) is not int:
                return None
            checksum = entry.get('sha256')
            info = (directory / name).lstat()
            if (not stat.S_ISREG(info.st_mode) or info.st_size != entry['bytes']
                    or not isinstance(checksum, str) or not _REPORT_CHECKSUM.fullmatch(checksum)):
                return None
        comparison_key = data.get('comparison_key')
        if not isinstance(comparison_key, str) or not _REPORT_CHECKSUM.fullmatch(comparison_key):
            comparison_key = None
        return (dict(generation=directory.name, published_at=published, comparison_key=comparison_key,
                     **counts), manifest['proxies.txt'])
    except (OSError, ValueError, RecursionError):
        return None


def list_export_reports(directory: Any) -> list[dict]:
    """List complete retained reports without opening their exported contents."""
    root = Path(directory)
    generations = root / 'generations'
    try:
        pointer = _report_json(root / POINTER_NAME)
    except (OSError, ValueError, RecursionError):
        pointer = None
    current = (pointer.get('generation') if isinstance(pointer, dict)
               and pointer.get('kind', 'published') == 'published' else None)
    candidates = []
    if not generations.is_symlink():
        try:
            with os.scandir(generations) as entries:
                candidates = [generations / item.name for item in entries
                              if valid_generation_name(item.name)]
        except OSError:
            pass
    if valid_generation_name(current) and generations / current not in candidates:
        candidates.append(generations / current)
    reports = []
    for candidate in candidates:
        record = _retained_report(candidate)
        if record is not None:
            summary, _ = record
            reports.append(dict(summary, current=summary['generation'] == current))
    return sorted(reports, key=lambda report: (report['published_at'], report['generation']), reverse=True)


def _report_members(directory: Path, summary: dict, entry: dict) -> set[bytes] | None:
    if not 0 <= entry['bytes'] <= _REPORT_MEMBER_BYTES:
        return None
    try:
        with (directory / 'proxies.txt').open('rb') as handle:
            raw = handle.read(entry['bytes'] + 1)
    except OSError:
        return None
    if len(raw) != entry['bytes'] or hashlib.sha256(raw).hexdigest() != entry['sha256']:
        return None
    lines = raw.splitlines()
    if len(lines) != summary['exported'] or not all(lines):
        return None
    return set(lines)


def compare_export_reports(directory: Any, before: str, after: str) -> dict | None:
    """Return membership totals for comparable reports, or None if either is unavailable."""
    if before == after or any(not valid_generation_name(name) or len(name) > 128 for name in (before, after)):
        raise ValueError(tr('Выберите два разных отчёта экспорта.', 'Choose two different export reports.'))
    generations = Path(directory) / 'generations'
    left = _retained_report(generations / before)
    right = _retained_report(generations / after)
    if left is None or right is None:
        return None
    first, first_entry = left
    second, second_entry = right
    before_key, after_key = first['comparison_key'], second['comparison_key']
    if not before_key or not after_key:
        return dict(comparable=False, reason='unknown')
    if before_key != after_key:
        return dict(comparable=False, reason='different')
    original = _report_members(generations / before, first, first_entry)
    updated = _report_members(generations / after, second, second_entry)
    if original is None or updated is None:
        return None
    retained = sum(endpoint in updated for endpoint in original)
    return dict(comparable=True, added=len(updated) - retained,
                removed=len(original) - retained, retained=retained)


# --------------------------------------------------------------------------
# export_artifact (migration 11)
# --------------------------------------------------------------------------

ARTIFACT_COLUMNS = ('id', 'kind', 'collection_id', 'profile_id', 'profile_revision', 'generation',
                    'published_at', 'expires_at', 'state', 'reason_code', 'manifest_json')


def record_artifact(db: sqlite3.Connection, artifact: Artifact) -> str:
    """Store what the artifact is, so a later download serves the same selection.

    The table belongs to ``db.migrate()`` (migration 11).  This module writes no
    DDL: a missing or reshaped table is reported, never created or patched.
    """
    columns = {row[1] for row in db.execute('PRAGMA table_info(export_artifact)')}
    if not columns:
        raise ExportError('E_DATA_MIGRATION_FAILED', detail='table export_artifact does not exist')
    missing = [name for name in ARTIFACT_COLUMNS if name not in columns]
    if missing:
        raise ExportError('E_DATA_MIGRATION_FAILED', detail=f'missing columns: {missing}')
    status = artifact.status
    report = status.as_dict()
    db.execute(
        'INSERT INTO export_artifact (id, kind, collection_id, profile_id, profile_revision, generation, '
        'published_at, expires_at, state, reason_code, manifest_json) VALUES (?,?,?,?,?,?,?,?,?,?,?)',
        (artifact.id, artifact.kind, status.scope.identity.collection_id or None,
         status.scope.identity.profile_id, status.scope.identity.profile_revision,
         artifact.generation, status.published_at, status.expires_at, status.state,
         report.get('state_detail'), json.dumps(dict(artifact.manifest), default=str)))
    return artifact.id
