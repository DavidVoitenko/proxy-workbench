"""Format capabilities, client version selection and compatibility checks."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from proxy_workbench.base import admission as core
from . import formats
from .contract import CREDENTIALS_REDACT, CREDENTIALS_REFERENCE, ExportError, ExportOptions, _reason_text
from ..checks.engine import PROTOCOL_ALIASES, PROXYCHAINS_TYPES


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
# The single version-dependent construct ``exportsvc`` writes is the *reject* for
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
#: None of these need a change in ``proxytool.py`` or ``web/api/server.py``: the snapshot
#: root and the environment are read here, so a CLI flag, a GUI field or an API
#: parameter only has to hand its value to ``ExportOptions``.
CLIENT_TARGET_ENV = 'PROXY_WORKBENCH_SINGBOX_TARGET'
CLIENT_BINARY_ENV = 'PROXY_WORKBENCH_SINGBOX_BIN'
CLIENT_SIDECAR_NAME = 'client.json'
CLIENT_TARGET_SOURCES = ('options', CLIENT_TARGET_ENV, CLIENT_SIDECAR_NAME, 'unconfigured')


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
