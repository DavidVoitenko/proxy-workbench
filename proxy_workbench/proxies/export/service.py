"""One snapshot contract for every export artifact and every reader.

The API, gateway, GUI and CLI share one writer for rows and status, one
atomic publication pointer and one verified reader. The snapshot models
live in ``export_contract``, compatibility checks in ``export_clients`` and
retained report comparisons in ``export_reports``.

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
and the clock belong to :mod:`proxy_workbench.base.admission`, and this module calls it
rather than keeping a second copy.  DDL belongs to :mod:`proxy_workbench.base.storage.db`;
nothing here creates a table.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import stat
import sys
import time
from collections.abc import Mapping
from contextlib import closing
from dataclasses import replace
from itertools import islice
from pathlib import Path
from typing import Any, Iterable, Sequence
from urllib.parse import urlsplit

from proxy_workbench.base import admission as core, project_sign
from ..checks.geography import exit_regions
from . import formats

# Preserve existing imports, including the helpers used by readers outside __all__.
from .clients import (
    CLIENT_BINARY_ENV, CLIENT_SIDECAR_NAME, CLIENT_TARGET_ENV,
    CLIENT_TARGET_SOURCES as CLIENT_TARGET_SOURCES, SINGBOX_LEGACY_OPTIN as SINGBOX_LEGACY_OPTIN,
    SINGBOX_MAX_VERIFIED, SINGBOX_MIN_VERIFIED, SINGBOX_RULE_ACTIONS_FROM as SINGBOX_RULE_ACTIONS_FROM,
    CompatReport, ResolvedClientTarget, SingBoxTarget, Unsupported, _capabilities, _compatibility,
    _format_report, _is_ip, _is_ipv6 as _is_ipv6, _version_text, check_singbox as check_singbox,
    client_check, read_client_sidecar, resolve_client_target, singbox_target,
)
from .contract import (
    ARTIFACT_KINDS, CREDENTIALS_MODES as CREDENTIALS_MODES,
    CREDENTIALS_PERMISSION as CREDENTIALS_PERMISSION, CREDENTIALS_REDACT as CREDENTIALS_REDACT,
    CREDENTIALS_REFERENCE as CREDENTIALS_REFERENCE, DIAGNOSTIC_POINTER_NAME, EMPTY_ERROR,
    EMPTY_FAIL_CLOSED as EMPTY_FAIL_CLOSED, EMPTY_POLICIES as EMPTY_POLICIES, EXPORT_CODES,
    GENERATION_PATTERN as GENERATION_PATTERN, GENERATION_PREFIX, MERGE_MODES, POINTER_NAME, ROW_FIELDS,
    SNAPSHOT_SCHEMA_VERSION, SUPPORTED_SCHEMA_VERSIONS, Artifact, ExportError, ExportOptions, ExportScope,
    LoadedSnapshot, Pointer, SecretGrant, SnapshotStatus, _age as _age, _as_float as _as_float,
    _as_int as _as_int, _as_text as _as_text, _digest, _reason_text, _row_freshness as _row_freshness,
    build_status, counts_scope as counts_scope, generation_name, status_from_dict, valid_generation_name,
)
from .reports import (
    _REPORT_CHECKSUM, _REPORT_COUNTS as _REPORT_COUNTS, _REPORT_FILES as _REPORT_FILES,
    _REPORT_MEMBER_BYTES as _REPORT_MEMBER_BYTES, _REPORT_METADATA_BYTES as _REPORT_METADATA_BYTES,
    _report_comparison_key, _report_json, _report_members as _report_members,
    _retained_report as _retained_report, compare_export_reports, list_export_reports,
)
from proxy_workbench.base.i18n import tr
from ..checks.engine import (
    PROTOCOL_ALIASES as PROTOCOL_ALIASES, PROTOCOL_EXPORTS, PROTOCOLS as PROTOCOLS, PROXYCHAINS_TYPES,
    _EncodedSamples, _FAST_IPV4_PROXY, normalize_custom, proxy_protocol, reputation_status,
    retry_file_access,
)

__all__ = [
    'ARTIFACT_KINDS', 'CLIENT_BINARY_ENV', 'CLIENT_SIDECAR_NAME', 'CLIENT_TARGET_ENV', 'DIAGNOSTIC_POINTER_NAME',
    'EXPORT_CODES', 'GENERATION_PREFIX', 'MERGE_MODES', 'POINTER_NAME', 'ROW_FIELDS',
    'SUPPORTED_SCHEMA_VERSIONS', 'SNAPSHOT_SCHEMA_VERSION', 'Artifact', 'CompatReport', 'ExportError',
    'ExportOptions', 'ExportScope', 'LoadedSnapshot', 'Pointer', 'ResolvedClientTarget', 'SecretGrant',
    'SingBoxTarget', 'SnapshotStatus', 'Unsupported', 'attach_admission', 'build_status', 'client_check',
    'compare_export_reports', 'compat_report', 'generation_name', 'list_export_reports',
    'load_snapshot', 'prune_generations', 'publish', 'read_client_sidecar',
    'read_pointer', 'record_artifact', 'redact_row', 'render_clash', 'render_csv', 'render_current_results',
    'render_curl_script', 'render_glider', 'render_markdown_table', 'render_proxychains_conf',
    'render_quantumult', 'render_squid', 'render_telegram_links', 'render_xray', 'render_zeroomega',
    'render_hostport', 'render_json', 'render_nginx_stream', 'render_pac',
    'render_playwright', 'render_prometheus_sd', 'render_protocol_files',
    'render_proxychains', 'render_singbox', 'render_snapshot_txt', 'render_surge',
    'render_threeproxy', 'render_txt', 'resolve_client_target', 'singbox_target',
    'status_from_dict', 'write_snapshot',
]

# Ordered publication proofs share the atomic pointer switch. Independently
# cap metadata even when an application requests longer file retention.
_PUBLICATION_LIMIT = 64


# --------------------------------------------------------------------------
# Row rendering
# --------------------------------------------------------------------------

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
        '# Proxy snapshot.',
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
        *project_sign.comment(end='').splitlines(),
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
              '(HTTPS proxies are not supported there).\n' + project_sign.comment())
    lines = []
    for row in rows:
        proxy = str(row.get('proxy') or '')
        if not proxy or proxy_protocol(proxy) not in PROXYCHAINS_TYPES:
            continue
        host, _, port = _address(proxy).rpartition(':')
        lines.append(f'{PROXYCHAINS_TYPES[proxy_protocol(proxy)]} {host.strip("[]")} {port}\n')
    return header + ''.join(lines)


def _address(proxy: Any) -> str:
    return str(proxy).partition('://')[2] or str(proxy)


def _csv_safe(value: Any) -> Any:
    """Prefix spreadsheet formula triggers on string cells without altering numeric types."""
    if isinstance(value, str) and value:
        stripped = value.lstrip(' \t\r\n')
        if value[0] in ('=', '+', '-', '@', '\t', '\r') or (stripped and stripped[0] in ('=', '+', '-', '@')):
            return "'" + value
    return value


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
    return [_csv_safe(data.get(name)) if name is not None else None for name in columns]


# --------------------------------------------------------------------------
# Client previews and rendering
# --------------------------------------------------------------------------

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


def _limit_rows(rows: Sequence[Mapping[str, Any]], supported: Sequence[str], cap: int) -> list[Mapping[str, Any]]:
    wanted = set(supported)
    chosen = [row for row in rows if str(row.get('proxy') or '') in wanted]
    return chosen[:cap] if cap else chosen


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
    return formats.clash(_limit_rows(rows, report.supported, options.limit('clash')), left=formats.without_clash(rows))


def _redacted_program_rows(rows):
    for row in rows:
        item = row if isinstance(row, Mapping) else {'proxy': row}
        # Redaction rebuilds URLs. Reject malformed paths and controls before they disappear.
        if formats._valid_endpoint(item.get('proxy')) is not None:
            yield redact_row(item)


def render_playwright(rows: Sequence[Mapping[str, Any]], *, limit: int = formats.CLASH_LIMIT) -> str:
    """Playwright proxy config list (JSON) with redacted endpoints."""
    return formats.playwright(_redacted_program_rows(rows), limit=limit)


def render_prometheus_sd(rows: Sequence[Mapping[str, Any]], *, limit: int = formats.CLASH_LIMIT) -> str:
    """Prometheus file_sd_configs JSON targets with redacted endpoints."""
    return formats.prometheus_sd(_redacted_program_rows(rows), limit=limit)


def render_surge(rows: Sequence[Mapping[str, Any]], *, limit: int = formats.CLASH_LIMIT) -> str:
    """Surge configuration; empty set fails closed with FINAL,REJECT."""
    return formats.surge(_redacted_program_rows(rows), limit=limit)


def render_threeproxy(rows: Sequence[Mapping[str, Any]], *, limit: int = formats.THREEPROXY_LIMIT) -> str:
    """3proxy configuration; empty set fails closed with deny *."""
    return formats.threeproxy(_redacted_program_rows(rows), limit=limit)


def render_nginx_stream(rows: Sequence[Mapping[str, Any]], *, limit: int = formats.CLASH_LIMIT) -> str:
    """nginx stream configuration; empty set fails closed with deny all."""
    return formats.nginx_stream(_redacted_program_rows(rows), limit=limit)


def render_squid(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.squid(_redacted_program_rows(rows), limit=limit)


def render_glider(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.glider(_redacted_program_rows(rows), limit=limit)


def render_xray(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.xray(_redacted_program_rows(rows), limit=limit)


def render_proxychains_conf(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.proxychains_conf(_redacted_program_rows(rows), limit=limit)


def render_zeroomega(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.zeroomega(_redacted_program_rows(rows), limit=limit)


def render_quantumult(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.quantumult(_redacted_program_rows(rows), limit=limit)


def render_curl_script(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.curl_script(_redacted_program_rows(rows), limit=limit)


def render_telegram_links(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.telegram_links(_redacted_program_rows(rows), limit=limit)


def render_markdown_table(rows, *, limit: int = formats.CLASH_LIMIT) -> str:
    return formats.markdown_table(_redacted_program_rows(rows), limit=limit)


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


# --------------------------------------------------------------------------
# Writing and publishing
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# Reading and verification
# --------------------------------------------------------------------------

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


_ADDRESS_FIELD = '{"proxy": '


def _repeated_measurements(batch):
    """Recognize complete repeated field sets in one API read, excluding the address."""
    seen = set()
    repeated = {}
    for row in batch[:8]:
        if type(row) is not dict or type(row.get('proxy')) is not str or 'samples' not in row:
            continue
        fields = row.copy()
        del fields['proxy']
        # Re-encode a *complete* object without the address, including
        # attempts. A duplicate key or extra bytes cannot enter the suffix.
        try:
            tail = ', ' + json.dumps(fields, ensure_ascii=False)[1:] + ','
        except (ValueError, RecursionError):
            continue
        if tail not in seen:
            seen.add(tail)
            continue
        del fields['samples']
        # Keep each row's own mutable values. Leave deeper trees to the
        # general decoder rather than retaining or copying private graphs.
        mutable = [key for key, value in fields.items() if isinstance(value, (list, dict))]
        for key in mutable:
            value = fields[key]
            items = value.values() if isinstance(value, dict) else value
            if any(isinstance(item, (list, dict)) for item in items):
                break
        else:
            repeated[tail] = fields, mutable
    return repeated


def _address_batch(text, repeated):
    """Accept only a JSON string and an exact, previously parsed suffix per line."""
    parse = json.JSONDecoder().raw_decode
    batch = []
    # The outer reader already removed and checked the final delimiter.
    # Supply its comma so the same suffix check covers every row boundary.
    for line in (text + ',').split('\n'):
        if not line.startswith(_ADDRESS_FIELD + '"'):
            return None
        address, end = parse(line, len(_ADDRESS_FIELD))
        match = repeated.get(line[end:])
        if match is None:
            return None
        fields, mutable = match
        row = fields.copy()
        row['proxy'] = address
        for key in mutable:
            row[key] = row[key].copy()
        batch.append(row)
    return batch


def _short_summaries(stream, block: bytes, digest=None, *, chunks=None) -> list | None:
    """Decode and hash the same batches. Never commit a partial list.

    Each block ends at a literal array separator or the closing bracket.
    Decoding its interior between brackets checks the omitted attempts too.
    A separator inside a nested array can split a valid row. Retry the
    complete document in that case, without reusing any rows or digest.
    """
    rows = []
    # Only the API asks for block reuse. Inspect the first changed batch
    # once, and stop trying as soon as the format or measurements vary.
    repeated = None if chunks is not None else {}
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
                text = block[start:end].decode('utf-8')
                if repeated:
                    batch = _address_batch(text, repeated)
                    if batch is None:
                        repeated.clear()
                if batch is None:
                    batch = json.loads('[' + text + ']')
                    if repeated is None:
                        repeated = _repeated_measurements(batch)
                    for row in batch:
                        if type(row) is not dict:
                            return None
                        row.pop('samples', None)
            except json.JSONDecodeError:
                return None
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
