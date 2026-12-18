"""Single-file declarative Workbench configuration: export, check, plan, and apply.

Usage::

    python -m proxy_workbench.workspace_plan export --data DIR --output FILE [--yaml] [--confirm EXPORT_ID]
    python -m proxy_workbench.workspace_plan check FILE [--strict] [--yaml]
    python -m proxy_workbench.workspace_plan plan  --data DIR [--to NEW_DIR] [--yaml] FILE
    python -m proxy_workbench.workspace_plan apply --data DIR [--to NEW_DIR] [--yaml] FILE --confirm PLAN_ID [--approve-policy POLICY_ID]

By default, FILE is UTF-8 JSON, the dependency-free subset of YAML 1.2
(``.json``, ``.yaml``, or ``.yml``). With ``--yaml``, FILE is parsed using the
explicit restricted block-YAML subset in :mod:`proxy_workbench.workspace_yaml`.
Only the fixed API token environment name is allowed in runtime.
Includes, environment interpolation, arbitrary client URLs, secrets, private links,
activation flags, and code constructs are refused.
"""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass, field
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys
from typing import Any

from . import (
    backup_guard,
    container_health,
    db,
    gallery_bundle,
    group_plan,
    group_ports,
    pools,
    profile_gallery,
    profiles,
    route_policy,
    scheduler,
    servicecatalog,
    source_catalog,
    workspace_plan_store,
    workspace_upgrade,
    workspace_yaml,
)

SCHEMA = 1
MAX_BYTES = 256 * 1024
MAX_JSON_DEPTH = 16
MAX_SOURCES = 256
MAX_PROFILES = 64
MAX_POOLS = 64
MAX_SCHEDULES = 64
MAX_GROUPS = 256
MAX_NAME_LEN = 120
MAX_DESC_LEN = 400

_TOP_ALLOWED = frozenset((
    'schema', 'name', 'description', 'sources', 'profiles', 'pools', 'schedules', 'groups', 'runtime', 'account_plans',
))
_SOURCE_ALLOWED = frozenset(('set', 'catalog_ids', 'disabled_ids', 'use_sources', 'catalog_revision'))
_PROFILE_ALLOWED = frozenset(('id', 'gallery_id', 'entry', 'is_default'))
_POOL_ALLOWED = frozenset(('id', 'profile', 'collection_id', 'desired', 'minimum', 'reserve', 'policy'))
_SCHEDULE_ALLOWED = frozenset((
    'id', 'name', 'enabled', 'pool_id', 'action', 'collection_id',
    'kind', 'interval_minutes', 'slots', 'windows', 'quiet_hours', 'timezone',
    'budgets', 'power', 'notify', 'notifications',
    'dst_policy', 'catch_up', 'max_catch_up', 'catch_up_grace_s', 'wake_gap_s',
))
_GROUP_ALLOWED = frozenset(('id', 'create', *group_plan.SAFE_FIELDS, 'destinations'))

_WINDOW_ALLOWED = frozenset(('window', 'range', 'start', 'end', 'weekdays', 'label'))
_SLOT_ALLOWED = frozenset(('at', 'weekdays', 'label'))
_BUDGETS_ALLOWED = frozenset((
    'requests', 'bytes', 'seconds', 'concurrency', 'reset', 'timezone',
    'inflight_reserve_requests', 'inflight_reserve_bytes',
    'inflight_reserve_seconds', 'inflight_reserve_concurrency',
))
_POWER_ALLOWED = frozenset(('on_battery', 'battery_min_percent', 'metered', 'unknown_metered'))
_NOTIFY_ALLOWED = frozenset((
    'enter_below', 'exit_above', 'min_events', 'repeat_window_s', 'reset_after_s', 'alert_on_unknown',
))
_NOTIFICATIONS_ALLOWED = frozenset(('in_app', 'os_notifications', 'email', 'webhook'))

_VALID_COLLECTIONS = frozenset((db.PUBLIC_COLLECTION_ID, db.LEGACY_COLLECTION_ID))
_LOGICAL_ID_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}$')
_SCHEDULE_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_SHA256_RE = re.compile(r'^[0-9a-f]{64}$')

_ARCHIVE_SUFFIXES = frozenset({
    '.zip', '.jar', '.whl', '.tar', '.gz', '.tgz', '.bz2', '.xz', '.7z', '.rar',
})
_SCRIPT_SUFFIXES = frozenset({
    '.py', '.pyc', '.pyo', '.sh', '.bash', '.zsh', '.ps1', '.bat', '.cmd',
    '.js', '.mjs', '.cjs', '.exe', '.dll', '.so', '.dylib',
})
_BINARY_PREFIXES = (
    b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08', b'\x1f\x8b', b'BZh',
    b'\xfd7zXZ\x00', b'7z\xbc\xaf\x27\x1c', b'#!', b'\x7fELF', b'MZ',
    b'\xfe\xed\xfa\xce', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xcf',
    b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe',
)

_FORBIDDEN_KEYS = frozenset({
    'include', '$include', 'includes', '$ref', 'ref', 'file', 'files', 'path',
    'source_path', 'bundle', 'config_path', 'env', 'environ',
    'script', 'code', 'exec', 'command', 'plugin', 'hook',
    'password', 'passwd', 'secret', 'token', 'api_key', 'apikey',
    'cookie', 'credentials', 'authorization', 'private_key', 'privatekey',
    'urls', 'href', 'link', 'links', 'webhook', 'email', 'endpoint',
    'proxy', 'proxies', 'custom_sources', 'specs',
    'selection', 'members', 'route_policy', 'target_id',
    'used_bytes', 'period_start', 'spent_until',
})

_PRIVATE_KEY_RE = re.compile(
    r'-----BEGIN\b|PRIVATE\s+KEY|\bssh-(?:rsa|ed25519)\b|\becdsa-sha2-'
    r'|\bprivate[-_ ]?key\b',
    re.IGNORECASE,
)
_EXEC_OR_ENV_RE = re.compile(
    r'#!|<script\b|javascript:|vbscript:|data:text/|file://|file:/'
    r'|\beval\s*\(|\bexec\s*\(|__import__|\bsubprocess\b|\bos\.system\b'
    r'|\bpowershell\b|\bcmd\.exe\b|\bbash\s+-c\b|\bsh\s+-c\b'
    r'|\$\{[^}]*\}|\$\([^)]*\)|`[^`]+`',
    re.IGNORECASE,
)
_SHORT_BASIC_RE = re.compile(r'\bBasic\s+([A-Za-z0-9+/]{2,11}={0,2})(?![A-Za-z0-9+/=])', re.I)
_BIDI_OR_ZW_RE = re.compile(r'[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]')

_NAMEABLE_FIELDS = frozenset((
    *_TOP_ALLOWED, *_SOURCE_ALLOWED, *_PROFILE_ALLOWED, *_POOL_ALLOWED,
    *_SCHEDULE_ALLOWED, *_GROUP_ALLOWED,
    *_WINDOW_ALLOWED, *_SLOT_ALLOWED, *_BUDGETS_ALLOWED, *_POWER_ALLOWED, *_NOTIFY_ALLOWED,
    'email', 'webhook', 'api_token_env',
))


class WorkspacePlanError(ValueError):
    """Refusal with machine-readable code and location only; never echoes input values."""

    def __init__(
        self,
        code: str,
        *,
        section: str | None = None,
        index: int | None = None,
        field: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        self.code = code
        self.section = section
        self.index = index
        self.field = field if field in _NAMEABLE_FIELDS else None
        self.details = dict(details or {})
        super().__init__(code)

    def payload(self) -> dict[str, Any]:
        out: dict[str, Any] = {'error': self.code}
        if self.section is not None:
            out['section'] = self.section
        if self.index is not None:
            out['index'] = self.index
        if self.field is not None:
            out['field'] = self.field
        if self.details:
            out.update(self.details)
        return out


@dataclass(frozen=True)
class PlannedProfile:
    logical_id: str
    entry: profile_gallery.GalleryEntry
    is_default: bool


@dataclass(frozen=True)
class PlannedPool:
    id: str
    profile: str
    collection_id: str
    desired: int
    minimum: int
    reserve: int
    policy_dict: dict[str, Any]


@dataclass(frozen=True)
class PlannedSchedule:
    id: str
    spec: scheduler.ScheduleSpec


@dataclass(frozen=True)
class WorkspacePlanModel:
    schema: int
    name: str
    description: str
    sources: dict[str, Any]
    profiles: tuple[PlannedProfile, ...]
    pools: tuple[PlannedPool, ...]
    schedules: tuple[PlannedSchedule, ...]
    groups: tuple[dict[str, Any], ...]
    source_sha256: str
    normalized_doc: dict[str, Any]
    normalized_sha256: str
    catalog_revision: int
    catalog_sha256: str
    service_catalog_sha256: str
    has_group_policies: bool
    source_bytes: bytes = field(repr=False)
    source_format: str = 'json'


def _canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def _canonical_sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode('utf-8')).hexdigest()


def _finding(
    code: str,
    *,
    section: str | None = None,
    index: int | None = None,
    field: str | None = None,
    **extra: Any,
) -> dict[str, Any]:
    item: dict[str, Any] = {'code': code}
    if section is not None:
        item['section'] = section
    if index is not None:
        item['index'] = index
    if field is not None:
        item['field'] = field if field in _NAMEABLE_FIELDS else None
    item.update(extra)
    return item


class _Pairs(dict):
    duplicates: list[str] = []


def _collect_pairs(pairs: list[tuple[str, Any]]) -> _Pairs:
    result = _Pairs()
    duplicates: list[str] = []
    for key, value in pairs:
        if key in result:
            duplicates.append(key)
        else:
            result[key] = value
    result.duplicates = duplicates
    return result


def _has_duplicates(value: Any) -> bool:
    if isinstance(value, dict):
        return bool(getattr(value, 'duplicates', ())) or any(_has_duplicates(item) for item in value.values())
    if isinstance(value, list):
        return any(_has_duplicates(item) for item in value)
    return False


def _duplicate_findings(doc: Any) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if not isinstance(doc, dict):
        return findings
    for key in getattr(doc, 'duplicates', ()):
        findings.append(_finding('duplicate_field', field=key))
    for key, value in doc.items():
        if key in ('profiles', 'pools', 'schedules', 'groups') and isinstance(value, list):
            for idx, item in enumerate(value):
                if isinstance(item, dict):
                    for dup in getattr(item, 'duplicates', ()):
                        findings.append(_finding('duplicate_field', section=key, index=idx, field=dup))
                    for subkey, subval in item.items():
                        if _has_duplicates(subval):
                            findings.append(_finding('duplicate_field', section=key, index=idx, field=subkey, nested=True))
                elif _has_duplicates(item):
                    findings.append(_finding('duplicate_field', section=key, index=idx, nested=True))
        elif _has_duplicates(value):
            findings.append(_finding('duplicate_field', section=key if key in _TOP_ALLOWED else None, field=key, nested=True))
    return findings


def _no_constant(_name: str) -> Any:
    raise ValueError('invalid_number')


def _check_depth(node: Any, depth: int = 0, *, error_code: str = 'invalid_json') -> None:
    if depth > MAX_JSON_DEPTH:
        raise WorkspacePlanError(error_code)
    if isinstance(node, dict):
        for value in node.values():
            _check_depth(value, depth + 1, error_code=error_code)
    elif isinstance(node, list):
        for item in node:
            _check_depth(item, depth + 1, error_code=error_code)


def _read_raw(path_value: Any) -> bytes:
    if isinstance(path_value, Path):
        text_path = os.fspath(path_value)
    elif isinstance(path_value, str):
        text_path = path_value
    else:
        raise WorkspacePlanError('invalid_file')
    if not text_path or '\x00' in text_path or text_path.startswith(('//', '\\\\')) or '://' in text_path:
        raise WorkspacePlanError('invalid_file')
    path = Path(text_path)
    suffixes = {part.lower() for part in path.suffixes}
    if suffixes & _ARCHIVE_SUFFIXES or suffixes & _SCRIPT_SUFFIXES:
        raise WorkspacePlanError('invalid_file')
    try:
        before = os.lstat(path)
    except OSError:
        raise WorkspacePlanError('invalid_file') from None
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        raise WorkspacePlanError('invalid_file')
    if before.st_size > MAX_BYTES:
        raise WorkspacePlanError('file_too_large')
    flags = (
        os.O_RDONLY
        | getattr(os, 'O_NOFOLLOW', 0)
        | getattr(os, 'O_NONBLOCK', 0)
        | getattr(os, 'O_BINARY', 0)
    )
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, 'rb') as handle:
            opened = os.fstat(handle.fileno())
            if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(before, opened):
                raise WorkspacePlanError('invalid_file')
            raw = handle.read(MAX_BYTES + 1)
            after = os.lstat(path)
            if (not os.path.samestat(before, after) or len(raw) != after.st_size
                    or before.st_size != after.st_size or before.st_mtime_ns != after.st_mtime_ns):
                raise WorkspacePlanError('invalid_file')
    except WorkspacePlanError:
        raise
    except OSError:
        raise WorkspacePlanError('invalid_file') from None
    if len(raw) > MAX_BYTES:
        raise WorkspacePlanError('file_too_large')
    for prefix in _BINARY_PREFIXES:
        if raw.startswith(prefix):
            raise WorkspacePlanError('invalid_file')
    if len(raw) >= 263 and raw[257:262] == b'ustar':
        raise WorkspacePlanError('invalid_file')
    return raw


def _loads_raw_with_comments(
    raw: bytes,
    *,
    hook: Any = route_policy.unique_fields,
    yaml: bool = False,
) -> tuple[Any, list[str]]:
    if yaml:
        try:
            doc, comments = workspace_yaml.loads_yaml_with_comments(
                raw,
                object_pairs_hook=hook,
                max_bytes=MAX_BYTES,
                max_depth=MAX_JSON_DEPTH,
            )
        except workspace_yaml.WorkspaceYamlError as exc:
            raise WorkspacePlanError(exc.code, details=exc.details) from None
        except ValueError as exc:
            raise WorkspacePlanError('duplicate_field' if str(exc) == 'duplicate_field' else 'invalid_yaml') from None
        except RecursionError:
            raise WorkspacePlanError('invalid_yaml') from None
        _check_depth(doc, error_code='invalid_yaml')
        try:
            json.dumps(doc, ensure_ascii=False, allow_nan=False).encode('utf-8')
        except (ValueError, TypeError, RecursionError):
            raise WorkspacePlanError('invalid_yaml') from None
        return doc, comments

    try:
        text = raw.decode('utf-8')
    except UnicodeError:
        raise WorkspacePlanError('invalid_encoding') from None
    if text.startswith('\ufeff'):
        raise WorkspacePlanError('invalid_encoding')
    if not text.lstrip().startswith('{'):
        raise WorkspacePlanError('json_subset_required')
    try:
        doc = json.loads(text, object_pairs_hook=hook, parse_constant=_no_constant)
    except json.JSONDecodeError as exc:
        err = WorkspacePlanError('invalid_json')
        err.details = {'line': exc.lineno, 'column': exc.colno}
        raise err from None
    except ValueError as exc:
        raise WorkspacePlanError('duplicate_field' if str(exc) == 'duplicate_field' else 'invalid_json') from None
    except RecursionError:
        raise WorkspacePlanError('invalid_json') from None
    _check_depth(doc)
    try:
        json.dumps(doc, ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, RecursionError):
        raise WorkspacePlanError('invalid_json') from None
    return doc, []


def _loads_raw(raw: bytes, *, hook: Any = route_policy.unique_fields, yaml: bool = False) -> Any:
    doc, _ = _loads_raw_with_comments(raw, hook=hook, yaml=yaml)
    return doc


def _embedded_auth(text: str) -> bool:
    if re.search(r'\bBearer\s+\S', text, re.I):
        return True
    for match in _SHORT_BASIC_RE.finditer(text):
        try:
            if b':' in base64.b64decode(match[1] + '=' * (-len(match[1]) % 4), validate=True):
                return True
        except ValueError:
            continue
    return False


def _location_from_path(key_path: tuple[str, ...]) -> tuple[str | None, int | None, str | None]:
    if not key_path:
        return None, None, None
    section = key_path[0] if key_path[0] in _TOP_ALLOWED else None
    index: int | None = None
    field: str | None = None
    if len(key_path) >= 2 and key_path[1].isdigit():
        index = int(key_path[1])
        if len(key_path) >= 3 and key_path[2] in _NAMEABLE_FIELDS:
            field = key_path[2]
    elif len(key_path) >= 2 and key_path[1] in _NAMEABLE_FIELDS:
        field = key_path[1]
    elif key_path[0] in _NAMEABLE_FIELDS:
        field = key_path[0]
    return section, index, field


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in value)


def _screen_string(value: str) -> str | None:
    if _has_control_chars(value) or _BIDI_OR_ZW_RE.search(value):
        return 'forbidden_content'
    try:
        has_cred = backup_guard.contains_credential(value, extra_check=_embedded_auth)
    except (RecursionError, ValueError):
        return 'forbidden_content'
    if has_cred:
        return 'secret_in_file'
    if _PRIVATE_KEY_RE.search(value):
        return 'secret_in_file'
    if _EXEC_OR_ENV_RE.search(value):
        return 'forbidden_content'
    lower = value.lower()
    if '://' in value or 'www.' in lower or lower.startswith(('http:', 'https:', 'ftp:')):
        return 'forbidden_url'
    return None


def _is_schedule_notification_channel(key_path: tuple[str, ...]) -> bool:
    return (
        len(key_path) == 4
        and key_path[0] == 'schedules'
        and key_path[1].isdigit()
        and key_path[2] == 'notifications'
        and key_path[3].lower() in ('email', 'webhook')
    )


def _screen_document(doc: Any) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    def walk(node: Any, key_path: tuple[str, ...]) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                child_path = (*key_path, key)
                sec, idx, fld = _location_from_path(child_path)
                low = key.lower()
                if low == 'url':
                    findings.append(_finding('forbidden_url', section=sec, index=idx, field=fld))
                    continue
                if _is_schedule_notification_channel(child_path):
                    walk(value, child_path)
                    continue
                if low in _FORBIDDEN_KEYS:
                    code = 'secret_in_file' if low in (
                        'password', 'passwd', 'secret', 'token', 'api_key', 'apikey',
                        'cookie', 'credentials', 'authorization', 'private_key', 'privatekey',
                    ) else 'forbidden_field'
                    findings.append(_finding(code, section=sec, index=idx, field=fld))
                    continue
                key_problem = _screen_string(key)
                if key_problem:
                    findings.append(_finding(key_problem, section=sec, index=idx, field=fld))
                    continue
                try:
                    if backup_guard.contains_credential({key: value}, extra_check=_embedded_auth):
                        findings.append(_finding('secret_in_file', section=sec, index=idx, field=fld))
                        continue
                except (RecursionError, ValueError):
                    findings.append(_finding('forbidden_content', section=sec, index=idx, field=fld))
                    continue
                walk(value, (*key_path, key))
        elif isinstance(node, list):
            for idx, item in enumerate(node):
                walk(item, (*key_path, str(idx)))
        elif isinstance(node, str):
            problem = _screen_string(node)
            if problem:
                sec, idx, fld = _location_from_path(key_path)
                findings.append(_finding(problem, section=sec, index=idx, field=fld))

    walk(doc, ())
    return findings


def _screen_comments(comments: list[str] | tuple[str, ...]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for comment in comments:
        if _has_control_chars(comment) or _BIDI_OR_ZW_RE.search(comment):
            findings.append(_finding('forbidden_content'))
            continue
        try:
            has_cred = backup_guard.contains_credential(comment, extra_check=_embedded_auth)
        except (RecursionError, ValueError):
            findings.append(_finding('forbidden_content'))
            continue
        if has_cred or _PRIVATE_KEY_RE.search(comment):
            findings.append(_finding('secret_in_file'))
            continue
        if re.search(r'\$\{[^}]*\}|\$\([^)]*\)|<script\b|javascript:|vbscript:|file://', comment, re.I):
            findings.append(_finding('forbidden_content'))
    return findings


def _validate_top_structure(doc: Any) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    if not isinstance(doc, dict):
        return [_finding('invalid_document')]
    if 'schema' not in doc:
        findings.append(_finding('invalid_document', field='schema', reason='missing'))
    elif type(doc['schema']) is not int or doc['schema'] != SCHEMA:
        findings.append(_finding(
            'invalid_document',
            field='schema',
            reason='invalid_value' if type(doc['schema']) is int else 'invalid_type',
        ))
    for key in doc:
        if key not in _TOP_ALLOWED:
            findings.append(_finding('unsupported_field', field=key))
    for key, limit in (('name', MAX_NAME_LEN), ('description', MAX_DESC_LEN)):
        if key in doc:
            val = doc[key]
            if not isinstance(val, str) or not val.strip() or len(val) > limit:
                findings.append(_finding('invalid_document', field=key, reason='invalid_value'))
    # A closed declaration, never an arbitrary environment lookup or template.
    if 'runtime' in doc and doc['runtime'] != {'api_token_env': container_health.API_TOKEN}:
        findings.append(_finding('invalid_runtime_reference', section='runtime', field='api_token_env'))
    if 'sources' in doc and not isinstance(doc['sources'], dict):
        findings.append(_finding('invalid_section', section='sources', field='sources', reason='invalid_type'))
    for list_key, limit in (
        ('profiles', MAX_PROFILES),
        ('pools', MAX_POOLS),
        ('schedules', MAX_SCHEDULES),
        ('groups', MAX_GROUPS),
    ):
        if list_key in doc:
            val = doc[list_key]
            if not isinstance(val, list):
                findings.append(_finding('invalid_section', section=list_key, field=list_key, reason='invalid_type'))
            elif len(val) > limit:
                findings.append(_finding('invalid_section', section=list_key, field=list_key, reason='too_many', limit=limit))
    return findings


def _validate_sources_section(
    raw_sources: Any,
    catalog: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if raw_sources is None:
        return {
            'use_sources': False,
            'selected_ids': [],
            'disabled_ids': [],
            'sets': [],
            'catalog_revision': catalog['revision'],
            'catalog_sha256': _canonical_sha256({'revision': catalog['revision'], 'sources': []}),
        }, errors, warnings
    if not isinstance(raw_sources, dict):
        return {}, [_finding('invalid_section', section='sources', field='sources', reason='invalid_type')], warnings

    for key in raw_sources:
        if key not in _SOURCE_ALLOWED:
            errors.append(_finding('unsupported_field', section='sources', field=key))

    if 'catalog_revision' in raw_sources:
        rev = raw_sources['catalog_revision']
        if type(rev) is not int:
            errors.append(_finding('invalid_type', section='sources', field='catalog_revision'))
        elif rev != catalog['revision']:
            errors.append(_finding('catalog_revision_mismatch', section='sources', field='catalog_revision'))

    set_id = raw_sources.get('set')
    set_members: list[str] = []
    if 'set' in raw_sources and set_id is not None:
        if not isinstance(set_id, str) or not set_id.strip():
            errors.append(_finding('invalid_type', section='sources', field='set'))
        elif set_id == source_catalog.CUSTOM_SET_ID:
            errors.append(_finding('unknown_source_set', section='sources', field='set'))
        else:
            definition = next((item for item in catalog.get('sets', []) if item.get('id') == set_id), None)
            if definition is None:
                errors.append(_finding('unknown_source_set', section='sources', field='set'))
            else:
                for member_id in source_catalog.set_members(definition, ()):
                    src = source_catalog.source_by_id(catalog, member_id)
                    if src is not None and source_catalog.collectable_source(src):
                        set_members.append(member_id)

    explicit_ids: list[str] = []
    if 'catalog_ids' in raw_sources:
        raw_ids = raw_sources['catalog_ids']
        if not isinstance(raw_ids, list):
            errors.append(_finding('invalid_type', section='sources', field='catalog_ids'))
        elif len(raw_ids) > MAX_SOURCES:
            errors.append(_finding('invalid_value', section='sources', field='catalog_ids'))
        else:
            seen_explicit: set[str] = set()
            for idx, sid in enumerate(raw_ids):
                if not isinstance(sid, str) or not sid.strip():
                    errors.append(_finding('invalid_type', section='sources', index=idx, field='catalog_ids'))
                    continue
                if sid in seen_explicit:
                    errors.append(_finding('duplicate_source', section='sources', index=idx, field='catalog_ids'))
                    continue
                seen_explicit.add(sid)
                src = source_catalog.source_by_id(catalog, sid)
                if src is None:
                    errors.append(_finding('unknown_source', section='sources', index=idx, field='catalog_ids'))
                    continue
                if not source_catalog.collectable_source(src):
                    errors.append(_finding('uncollectable_source', section='sources', index=idx, field='catalog_ids'))
                    continue
                explicit_ids.append(sid)

    selected_ids = list(dict.fromkeys([*set_members, *explicit_ids]))
    if len(selected_ids) > MAX_SOURCES:
        errors.append(_finding('invalid_value', section='sources', field='catalog_ids'))

    disabled_ids: list[str] = []
    if 'disabled_ids' in raw_sources:
        raw_dis = raw_sources['disabled_ids']
        if not isinstance(raw_dis, list):
            errors.append(_finding('invalid_type', section='sources', field='disabled_ids'))
        else:
            selected_set = set(selected_ids)
            seen_dis: set[str] = set()
            for idx, sid in enumerate(raw_dis):
                if not isinstance(sid, str) or not sid.strip():
                    errors.append(_finding('invalid_type', section='sources', index=idx, field='disabled_ids'))
                    continue
                if sid in seen_dis:
                    errors.append(_finding('duplicate_source', section='sources', index=idx, field='disabled_ids'))
                    continue
                seen_dis.add(sid)
                if sid not in selected_set:
                    errors.append(_finding('unknown_disabled_source', section='sources', index=idx, field='disabled_ids'))
                    continue
                disabled_ids.append(sid)

    if 'use_sources' in raw_sources:
        if type(raw_sources['use_sources']) is not bool:
            errors.append(_finding('invalid_type', section='sources', field='use_sources'))
            use_sources = False
        else:
            use_sources = raw_sources['use_sources']
    else:
        use_sources = bool(selected_ids)

    active_ids = set(selected_ids) - set(disabled_ids)
    if use_sources and not active_ids and not errors:
        warnings.append(_finding('no_active_sources', section='sources', field='use_sources'))

    sets_meta: list[dict[str, Any]] = []
    if isinstance(set_id, str) and set_members:
        sets_meta.append({'id': set_id, 'members': list(set_members)})
    elif selected_ids:
        sets_meta.append({'id': 'workspace-plan', 'members': list(selected_ids)})

    selected_records = [
        source_catalog.source_by_id(catalog, sid)
        for sid in selected_ids
        if source_catalog.source_by_id(catalog, sid) is not None
    ]
    normalized_sources = {
        'use_sources': use_sources,
        'selected_ids': selected_ids,
        'disabled_ids': disabled_ids,
        'sets': sets_meta,
        'catalog_revision': catalog['revision'],
        'catalog_sha256': _canonical_sha256({
            'revision': catalog['revision'],
            'selected_ids': selected_ids,
            'records': selected_records,
        }),
    }
    return normalized_sources, errors, warnings


def _validate_profiles_section(
    raw_profiles: Any,
    svc_catalog: Any,
    *,
    do_roundtrip: bool,
) -> tuple[list[PlannedProfile], str, list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if raw_profiles is None:
        raw_profiles = []
    if not isinstance(raw_profiles, list):
        return [], _canonical_sha256({'presets': []}), errors

    planned: list[PlannedProfile] = []
    seen_logical: dict[str, int] = {}
    seen_entry_ids: dict[str, int] = {}
    seen_names: dict[str, int] = {}
    seen_digests: dict[str, int] = {}
    default_count = 0
    preset_records: list[dict[str, Any]] = []

    for idx, item in enumerate(raw_profiles):
        if not isinstance(item, dict):
            errors.append(_finding('invalid_profile', section='profiles', index=idx, reason='invalid_type'))
            continue
        for key in item:
            if key not in _PROFILE_ALLOWED:
                errors.append(_finding('unsupported_field', section='profiles', index=idx, field=key))

        logical_id = item.get('id')
        if not isinstance(logical_id, str) or not _LOGICAL_ID_RE.fullmatch(logical_id):
            errors.append(_finding('invalid_profile', section='profiles', index=idx, field='id'))
            continue
        if logical_id in seen_logical:
            errors.append(_finding('duplicate_profile', section='profiles', index=idx, field='id', first=seen_logical[logical_id]))
            continue
        seen_logical[logical_id] = idx

        has_gallery_id = 'gallery_id' in item and item['gallery_id'] is not None
        has_entry = 'entry' in item and item['entry'] is not None
        if has_gallery_id == has_entry:
            errors.append(_finding('invalid_profile', section='profiles', index=idx))
            continue

        is_default = item.get('is_default', False)
        if type(is_default) is not bool:
            errors.append(_finding('invalid_type', section='profiles', index=idx, field='is_default'))
            continue
        if is_default:
            default_count += 1
            if default_count > 1:
                errors.append(_finding('multiple_default_profiles', section='profiles', index=idx, field='is_default'))
                continue

        entry: profile_gallery.GalleryEntry | None = None
        try:
            if has_gallery_id:
                gid = item['gallery_id']
                if not isinstance(gid, str) or not profile_gallery._ENTRY_ID.fullmatch(gid):
                    errors.append(_finding('invalid_profile', section='profiles', index=idx, field='gallery_id'))
                    continue
                gpath = profile_gallery.DEFAULT_GALLERY / f'{gid}.json'
                raw_entry = profile_gallery.load_entry(gpath)
                entry = profile_gallery.validate_entry(raw_entry, catalog=svc_catalog, where=f'profiles[{idx}]')
            else:
                raw_entry = item['entry']
                if not isinstance(raw_entry, dict):
                    errors.append(_finding('invalid_profile', section='profiles', index=idx, field='entry'))
                    continue
                gallery_bundle._screen_raw_entry(raw_entry, f'profiles[{idx}].entry')
                entry = profile_gallery.validate_entry(raw_entry, catalog=svc_catalog, where=f'profiles[{idx}].entry')
        except profile_gallery.GalleryError as exc:
            code = 'forbidden_content' if exc.code == profile_gallery.E_GALLERY_FORBIDDEN else 'invalid_profile'
            errors.append(_finding(code, section='profiles', index=idx, field='gallery_id' if has_gallery_id else 'entry'))
            continue

        # ProfileStore persists rule IDs, not inline demo probe definitions.
        # The worker must be able to resolve every ID from its service catalog.
        if entry.entry_class != 'service':
            errors.append(_finding('invalid_profile', section='profiles', index=idx,
                                   reason='catalog_targets_required'))
            continue
        name_key = gallery_bundle._name_key(entry.name)
        dup_found = False
        for val, table, fld in (
            (entry.entry_id, seen_entry_ids, 'entry'),
            (name_key, seen_names, 'entry'),
            (entry.digest, seen_digests, 'entry'),
        ):
            if val in table:
                errors.append(_finding('duplicate_profile', section='profiles', index=idx, field=fld, first=table[val]))
                dup_found = True
                break
        if dup_found:
            continue

        if do_roundtrip:
            try:
                profile_gallery.roundtrip(entry, catalog=svc_catalog)
            except profile_gallery.GalleryError:
                errors.append(_finding('invalid_profile', section='profiles', index=idx, field='entry'))
                continue

        seen_entry_ids[entry.entry_id] = idx
        seen_names[name_key] = idx
        seen_digests[entry.digest] = idx
        for preset_id in sorted(entry.presets):
            preset = svc_catalog.preset(preset_id)
            preset_records.append({'id': preset_id, 'version': preset.version, 'digest': preset.digest})

        planned.append(PlannedProfile(logical_id=logical_id, entry=entry, is_default=is_default))

    service_catalog_sha256 = _canonical_sha256({'presets': preset_records})
    return planned, service_catalog_sha256, errors


def _validate_pools_section(
    raw_pools: Any,
    profile_ids: set[str],
) -> tuple[list[PlannedPool], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if raw_pools is None:
        raw_pools = []
    if not isinstance(raw_pools, list):
        return [], errors

    planned: list[PlannedPool] = []
    seen_ids: dict[str, int] = {}

    for idx, item in enumerate(raw_pools):
        if not isinstance(item, dict):
            errors.append(_finding('invalid_pool', section='pools', index=idx, reason='invalid_type'))
            continue
        for key in item:
            if key not in _POOL_ALLOWED:
                errors.append(_finding('unsupported_field', section='pools', index=idx, field=key))

        pool_id = item.get('id')
        if not isinstance(pool_id, str) or not pools._POOL_ID.fullmatch(pool_id):
            errors.append(_finding('invalid_pool', section='pools', index=idx, field='id'))
            continue
        if pool_id in seen_ids:
            errors.append(_finding('duplicate_pool', section='pools', index=idx, field='id', first=seen_ids[pool_id]))
            continue
        seen_ids[pool_id] = idx

        profile_ref = item.get('profile')
        if not isinstance(profile_ref, str) or not profile_ref.strip():
            errors.append(_finding('invalid_pool', section='pools', index=idx, field='profile'))
            continue
        if profile_ref not in profile_ids:
            errors.append(_finding('unknown_profile_ref', section='pools', index=idx, field='profile'))
            continue

        collection_id = item.get('collection_id', db.PUBLIC_COLLECTION_ID)
        if not isinstance(collection_id, str) or collection_id not in _VALID_COLLECTIONS:
            errors.append(_finding('unknown_collection_ref', section='pools', index=idx, field='collection_id'))
            continue

        if 'desired' not in item:
            errors.append(_finding('invalid_pool', section='pools', index=idx, field='desired'))
            continue
        desired = item['desired']
        minimum = item.get('minimum', 0)
        reserve = item.get('reserve', 0)
        policy_raw = item.get('policy', {})
        if policy_raw is None:
            policy_raw = {}
        if not isinstance(policy_raw, dict):
            errors.append(_finding('invalid_pool', section='pools', index=idx, field='policy'))
            continue

        try:
            desired_int = pools._count(desired, 'desired')
            minimum_int = pools._count(minimum, 'minimum')
            reserve_int = pools._count(reserve, 'reserve')
            if max(desired_int, minimum_int, reserve_int) >= 2**63:
                raise ValueError
            if minimum_int > desired_int:
                raise pools.PoolError('E_VALIDATION_FIELD', 'minimum > desired')
            policy_obj = pools.Policy.from_dict(policy_raw)
        except (pools.PoolError, ValueError, TypeError, OverflowError):
            errors.append(_finding('invalid_pool', section='pools', index=idx))
            continue

        planned.append(PlannedPool(
            id=pool_id,
            profile=profile_ref,
            collection_id=collection_id,
            desired=desired_int,
            minimum=minimum_int,
            reserve=reserve_int,
            policy_dict=policy_obj.to_dict(),
        ))

    return planned, errors


def _check_nested_keys(value: Any, allowed: frozenset[str], section: str, idx: int, field: str) -> list[dict[str, Any]]:
    if not isinstance(value, dict):
        return [_finding('invalid_type', section=section, index=idx, field=field)]
    return [_finding('unsupported_field', section=section, index=idx, field=k) for k in value if k not in allowed]


def _validate_schedules_section(
    raw_schedules: Any,
    pool_collections: dict[str, str],
) -> tuple[list[PlannedSchedule], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if raw_schedules is None:
        raw_schedules = []
    if not isinstance(raw_schedules, list):
        return [], errors

    planned: list[PlannedSchedule] = []
    seen_ids: dict[str, int] = {}

    for idx, item in enumerate(raw_schedules):
        if not isinstance(item, dict):
            errors.append(_finding('invalid_schedule', section='schedules', index=idx, reason='invalid_type'))
            continue
        for key in item:
            if key not in _SCHEDULE_ALLOWED:
                errors.append(_finding('unsupported_field', section='schedules', index=idx, field=key))

        sched_id = item.get('id')
        if not isinstance(sched_id, str) or not _SCHEDULE_ID_RE.fullmatch(sched_id):
            errors.append(_finding('invalid_schedule', section='schedules', index=idx, field='id'))
            continue
        if sched_id in seen_ids:
            errors.append(_finding('duplicate_schedule', section='schedules', index=idx, field='id', first=seen_ids[sched_id]))
            continue
        seen_ids[sched_id] = idx

        enabled = item.get('enabled', False)
        if type(enabled) is not bool:
            errors.append(_finding('invalid_type', section='schedules', index=idx, field='enabled'))
            continue
        if enabled is not False:
            errors.append(_finding('activation_forbidden', section='schedules', index=idx, field='enabled'))
            continue

        pool_ref = item.get('pool_id')
        if pool_ref is not None:
            if not isinstance(pool_ref, str):
                errors.append(_finding('invalid_type', section='schedules', index=idx, field='pool_id'))
                continue
            if pool_ref and pool_ref not in pool_collections:
                errors.append(_finding('unknown_pool_ref', section='schedules', index=idx, field='pool_id'))
                continue
            if pool_ref == '':
                pool_ref = None

        action = item.get('action', '')
        if not isinstance(action, str):
            errors.append(_finding('invalid_type', section='schedules', index=idx, field='action'))
            continue
        if action == 'refill' and not pool_ref:
            errors.append(_finding('missing_pool_ref', section='schedules', index=idx, field='pool_id'))
            continue

        collection_id = item.get('collection_id')
        if collection_id is not None:
            if not isinstance(collection_id, str) or collection_id not in _VALID_COLLECTIONS:
                errors.append(_finding('unknown_collection_ref', section='schedules', index=idx, field='collection_id'))
                continue
            if pool_ref and pool_collections[pool_ref] != collection_id:
                errors.append(_finding('collection_mismatch', section='schedules', index=idx, field='collection_id'))
                continue
        invalid = [key for key in ('name', 'kind', 'timezone', 'dst_policy')
                   if key in item and not isinstance(item[key], str)]
        invalid.extend(key for key in ('interval_minutes', 'wake_gap_s', 'catch_up_grace_s')
                       if key in item and type(item[key]) not in (int, float))
        if invalid:
            errors.append(_finding('invalid_type', section='schedules', index=idx, field=invalid[0]))
            continue
        catch_up = item.get('max_catch_up', 1)
        if type(catch_up) is not int or not 1 <= catch_up < 2**63:
            errors.append(_finding('invalid_value', section='schedules', index=idx, field='max_catch_up'))
            continue

        nested_errors: list[dict[str, Any]] = []
        for list_field, allowed_keys in (('windows', _WINDOW_ALLOWED), ('quiet_hours', _WINDOW_ALLOWED), ('slots', _SLOT_ALLOWED)):
            if list_field in item and item[list_field] is not None:
                if not isinstance(item[list_field], list):
                    nested_errors.append(_finding('invalid_type', section='schedules', index=idx, field=list_field))
                else:
                    for elem in item[list_field]:
                        nested_errors.extend(_check_nested_keys(elem, allowed_keys, 'schedules', idx, list_field))
        for dict_field, allowed_keys in (
            ('budgets', _BUDGETS_ALLOWED),
            ('power', _POWER_ALLOWED),
            ('notify', _NOTIFY_ALLOWED),
            ('notifications', _NOTIFICATIONS_ALLOWED),
        ):
            if dict_field in item and item[dict_field] is not None:
                nested_errors.extend(_check_nested_keys(item[dict_field], allowed_keys, 'schedules', idx, dict_field))
        if isinstance(item.get('notifications'), dict):
            notifications = item['notifications']
            if any(type(notifications.get(key, False)) is not bool for key in ('in_app', 'os_notifications')):
                nested_errors.append(_finding('invalid_type', section='schedules', index=idx, field='notifications'))
            if notifications.get('os_notifications') is True:
                nested_errors.append(_finding('activation_forbidden', section='schedules', index=idx,
                                              field='os_notifications'))
            for ext_chan in ('email', 'webhook'):
                if item['notifications'].get(ext_chan) is not None:
                    nested_errors.append(_finding('external_channel_forbidden', section='schedules', index=idx, field=ext_chan))
        if nested_errors:
            errors.extend(nested_errors)
            continue

        for bool_field in ('catch_up',):
            if bool_field in item and type(item[bool_field]) is not bool:
                errors.append(_finding('invalid_type', section='schedules', index=idx, field=bool_field))
                break
        else:
            payload = dict(item, enabled=False, pool_id=pool_ref)
            try:
                spec = scheduler.ScheduleSpec.from_dict(payload)
                scheduler._tz(spec.timezone)
                scheduler._tz(spec.budgets.timezone)
            except (scheduler.ScheduleError, ValueError, TypeError, OverflowError, AttributeError):
                errors.append(_finding('invalid_schedule', section='schedules', index=idx))
                continue
            planned.append(PlannedSchedule(id=sched_id, spec=spec))

    return planned, errors


def _validate_groups_section(
    raw_groups: Any,
    pool_ids: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    errors: list[dict[str, Any]] = []
    if raw_groups is None:
        raw_groups = []
    if not isinstance(raw_groups, list):
        return [], errors

    planned: list[dict[str, Any]] = []
    seen_ids: dict[str, int] = {}
    seen_ports: dict[int, int] = {}

    for idx, item in enumerate(raw_groups):
        if not isinstance(item, dict):
            errors.append(_finding('invalid_group', section='groups', index=idx, reason='invalid_type'))
            continue
        for key in item:
            if key not in _GROUP_ALLOWED:
                errors.append(_finding('unsupported_field', section='groups', index=idx, field=key))

        gid = item.get('id')
        if not isinstance(gid, str) or not group_ports._ID.fullmatch(gid):
            errors.append(_finding('invalid_group', section='groups', index=idx, field='id'))
            continue
        if gid in seen_ids:
            errors.append(_finding('duplicate_group', section='groups', index=idx, field='id', first=seen_ids[gid]))
            continue
        seen_ids[gid] = idx

        if 'create' in item:
            if type(item['create']) is not bool or item['create'] is not True:
                errors.append(_finding('invalid_group', section='groups', index=idx, field='create'))
                continue

        missing_req = [req for req in ('name', 'port') if req not in item]
        if missing_req:
            for req in missing_req:
                errors.append(_finding('invalid_group', section='groups', index=idx, field=req, reason='missing'))
            continue

        value_failed = False
        for key in group_plan.SAFE_FIELDS:
            if key in item:
                prob = group_plan._value_problem(key, item[key])
                if prob:
                    errors.append(_finding(prob, section='groups', index=idx, field=key))
                    value_failed = True
        if value_failed:
            continue

        port = item['port']
        if port in seen_ports:
            errors.append(_finding('duplicate_port', section='groups', index=idx, field='port', first=seen_ports[port]))
            continue
        seen_ports[port] = idx

        pool_ref = item.get('pool_id', '')
        if pool_ref:
            if pool_ref not in pool_ids:
                errors.append(_finding('unknown_pool_ref', section='groups', index=idx, field='pool_id'))
                continue

        candidate = dict(
            id=gid,
            **group_plan._CREATE_DEFAULTS,
            selection=None,
            used_bytes=0,
            period_start=None,
        )
        candidate.update({key: item[key] for key in group_plan.SAFE_FIELDS if key in item})
        if isinstance(candidate.get('country'), str):
            candidate['country'] = candidate['country'].strip().upper()

        if 'destinations' in item:
            try:
                if not isinstance(item['destinations'], dict):
                    raise ValueError('invalid_policy')
                candidate['route_policy'] = route_policy.Policy(item['destinations']).document()
            except ValueError:
                errors.append(_finding('invalid_policy', section='groups', index=idx, field='destinations'))
                continue

        try:
            group_ports._validate(candidate)
            group_ports._validate_window(candidate)
        except (group_ports.GroupPortError, ValueError, TypeError, KeyError):
            errors.append(_finding('invalid_group', section='groups', index=idx))
            continue

        planned.append(candidate)

    return planned, errors


def _build_normalized_doc(
    *,
    name: str,
    description: str,
    sources_cfg: dict[str, Any],
    planned_profiles: list[PlannedProfile],
    planned_pools: list[PlannedPool],
    planned_schedules: list[PlannedSchedule],
    planned_groups: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        'schema': SCHEMA,
        'name': name,
        'description': description,
        'sources': {
            'use_sources': sources_cfg['use_sources'],
            'catalog_revision': sources_cfg['catalog_revision'],
            'selected_ids': list(sources_cfg['selected_ids']),
            'disabled_ids': list(sources_cfg['disabled_ids']),
            'sets': list(sources_cfg['sets']),
        },
        'profiles': [
            {
                'id': item.logical_id,
                'is_default': item.is_default,
                'entry': item.entry.as_dict(),
            }
            for item in planned_profiles
        ],
        'pools': [
            {
                'id': item.id,
                'profile': item.profile,
                'collection_id': item.collection_id,
                'desired': item.desired,
                'minimum': item.minimum,
                'reserve': item.reserve,
                'policy': item.policy_dict,
            }
            for item in planned_pools
        ],
        'schedules': [item.spec.to_dict() for item in planned_schedules],
        'groups': list(planned_groups),
    }


def _evaluate_document(
    doc: Any,
    raw_bytes: bytes,
    *,
    source_catalog_doc: dict[str, Any] | None = None,
    svc_catalog: Any = None,
    do_roundtrip: bool = True,
    comments: list[str] | tuple[str, ...] = (),
    source_format: str = 'json',
) -> tuple[WorkspacePlanModel | None, list[dict[str, Any]], list[dict[str, Any]]]:
    catalog = source_catalog_doc if source_catalog_doc is not None else source_catalog.load_bundled()
    service_cat = svc_catalog if svc_catalog is not None else servicecatalog.load_catalog()

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    errors.extend(_duplicate_findings(doc))
    errors.extend(_validate_top_structure(doc))
    errors.extend(_screen_document(doc))
    errors.extend(_screen_comments(comments))

    if not isinstance(doc, dict):
        return None, errors, warnings

    sources_cfg, src_errors, src_warnings = _validate_sources_section(doc.get('sources'), catalog)
    errors.extend(src_errors)
    warnings.extend(src_warnings)

    planned_profiles, svc_sha256, prof_errors = _validate_profiles_section(
        doc.get('profiles'), service_cat, do_roundtrip=do_roundtrip
    )
    errors.extend(prof_errors)

    profile_ids = {item.logical_id for item in planned_profiles}
    planned_pools, pool_errors = _validate_pools_section(doc.get('pools'), profile_ids)
    errors.extend(pool_errors)

    pool_ids = {item.id for item in planned_pools}
    planned_schedules, sched_errors = _validate_schedules_section(
        doc.get('schedules'), {pool.id: pool.collection_id for pool in planned_pools})
    errors.extend(sched_errors)

    planned_groups, group_errors = _validate_groups_section(doc.get('groups'), pool_ids)
    errors.extend(group_errors)
    accounts = []
    if 'account_plans' in doc:
        from . import workspace_accounts
        try:
            accounts = workspace_accounts.validate(doc['account_plans'])
        except workspace_plan_store.WorkspaceStoreError as exc:
            errors.append(_finding(exc.code, section='account_plans'))

    if not any((
        sources_cfg.get('selected_ids'),
        planned_profiles,
        planned_pools,
        planned_schedules,
        planned_groups,
        accounts,
    )) and not errors:
        warnings.append(_finding('empty_workspace_plan'))

    if errors:
        return None, errors, warnings

    plan_name = doc.get('name', '').strip() if isinstance(doc.get('name'), str) else ''
    plan_desc = doc.get('description', '').strip() if isinstance(doc.get('description'), str) else ''
    normalized_doc = _build_normalized_doc(
        name=plan_name,
        description=plan_desc,
        sources_cfg=sources_cfg,
        planned_profiles=planned_profiles,
        planned_pools=planned_pools,
        planned_schedules=planned_schedules,
        planned_groups=planned_groups,
    )
    if 'runtime' in doc:
        normalized_doc['runtime'] = dict(doc['runtime'])
    if accounts:
        normalized_doc['account_plans'] = accounts
    model = WorkspacePlanModel(
        schema=SCHEMA,
        name=plan_name,
        description=plan_desc,
        sources=sources_cfg,
        profiles=tuple(planned_profiles),
        pools=tuple(planned_pools),
        schedules=tuple(planned_schedules),
        groups=tuple(planned_groups),
        source_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        normalized_doc=normalized_doc,
        normalized_sha256=_canonical_sha256(normalized_doc),
        catalog_revision=catalog['revision'],
        catalog_sha256=sources_cfg['catalog_sha256'],
        service_catalog_sha256=svc_sha256,
        has_group_policies=any('route_policy' in group for group in planned_groups),
        source_bytes=raw_bytes,
        source_format=source_format,
    )
    return model, [], warnings


def _raise_first_finding(findings: list[dict[str, Any]]) -> None:
    first = findings[0]
    extra = {
        k: v for k, v in first.items()
        if k not in ('code', 'section', 'index', 'field')
    }
    raise WorkspacePlanError(
        first['code'],
        section=first.get('section'),
        index=first.get('index'),
        field=first.get('field'),
        details=extra,
    )


def load_plan(
    path: Any,
    *,
    source_catalog_doc: dict[str, Any] | None = None,
    svc_catalog: Any = None,
    yaml: bool = False,
) -> WorkspacePlanModel:
    """Strictly read, screen, validate, and normalize a workspace plan file."""
    return load_plan_bytes(_read_raw(path), source_catalog_doc=source_catalog_doc,
                           svc_catalog=svc_catalog, yaml=yaml)


def load_plan_bytes(raw: bytes, *, source_catalog_doc=None, svc_catalog=None, yaml=False) -> WorkspacePlanModel:
    """Use the same strict loader for local files and bounded desktop uploads."""
    if type(raw) is not bytes or not raw or len(raw) > MAX_BYTES:
        raise WorkspacePlanError('invalid_file')
    if raw.startswith(_BINARY_PREFIXES) or raw[257:262] == b'ustar':
        raise WorkspacePlanError('invalid_file')
    doc, comments = _loads_raw_with_comments(raw, hook=route_policy.unique_fields, yaml=yaml)
    model, errors, _warnings = _evaluate_document(
        doc,
        raw,
        source_catalog_doc=source_catalog_doc,
        svc_catalog=svc_catalog,
        do_roundtrip=True,
        comments=comments,
        source_format='yaml' if yaml else 'json',
    )
    if errors or model is None:
        _raise_first_finding(errors)
    return model


def _resolve_plan_input(
    spec_or_path: Any,
    *,
    source_catalog_doc: dict[str, Any] | None = None,
    svc_catalog: Any = None,
    yaml: bool = False,
) -> WorkspacePlanModel:
    if isinstance(spec_or_path, WorkspacePlanModel):
        # frozen=True does not freeze the nested policy and schedule dictionaries.
        # Never pass a mutable cached object to the writer on an old approval.
        raw = spec_or_path.source_bytes
        if type(raw) is not bytes or len(raw) > MAX_BYTES or spec_or_path.source_format not in ('json', 'yaml'):
            raise WorkspacePlanError('invalid_document')
        if yaml and spec_or_path.source_format != 'yaml':
            raise WorkspacePlanError('stale_plan')
        use_yaml = yaml or (spec_or_path.source_format == 'yaml')
        doc, comments = _loads_raw_with_comments(raw, yaml=use_yaml)
        checked, errors, _ = _evaluate_document(
            doc,
            raw,
            source_catalog_doc=source_catalog_doc,
            svc_catalog=svc_catalog,
            comments=comments,
            source_format='yaml' if use_yaml else 'json',
        )
        if errors or checked is None:
            _raise_first_finding(errors)
        if checked != spec_or_path:
            raise WorkspacePlanError('stale_plan')
        return checked
    if isinstance(spec_or_path, (str, Path)):
        return load_plan(spec_or_path, source_catalog_doc=source_catalog_doc, svc_catalog=svc_catalog, yaml=yaml)
    if isinstance(spec_or_path, dict):
        raw = _canonical_json(spec_or_path).encode('utf-8')
        if len(raw) > MAX_BYTES:
            raise WorkspacePlanError('file_too_large')
        doc = _loads_raw(raw, hook=route_policy.unique_fields)
        model, errors, _warnings = _evaluate_document(
            doc, raw, source_catalog_doc=source_catalog_doc, svc_catalog=svc_catalog, do_roundtrip=True
        )
        if errors or model is None:
            _raise_first_finding(errors)
        return model
    raise WorkspacePlanError('invalid_document')


def _sections_summary(model: WorkspacePlanModel) -> dict[str, Any]:
    active_sources = (len(model.sources['selected_ids']) - len(model.sources['disabled_ids'])
                      if model.sources['use_sources'] else 0)
    pool_collections = {pool.id: pool.collection_id for pool in model.pools}

    def calendar(entries):
        # Use the scheduler's normalized times and weekdays, omitting free-text labels.
        return [{k: v for k, v in entry.to_dict().items() if k in ('at', 'window', 'weekdays')}
                for entry in entries]

    return {
        **({'runtime': dict(model.normalized_doc['runtime'])} if 'runtime' in model.normalized_doc else {}),
        **({'account_plans': model.normalized_doc['account_plans'], 'automatic': False}
           if 'account_plans' in model.normalized_doc else {}),
        'sources': {
            'use_sources': model.sources['use_sources'],
            'catalog_revision': model.catalog_revision,
            'selected': len(model.sources['selected_ids']),
            'disabled': len(model.sources['disabled_ids']),
            'active': active_sources,
        },
        'profiles': [
            {
                'id': item.logical_id,
                'entry_id': item.entry.entry_id,
                'class': item.entry.entry_class,
                'name': item.entry.name,
                'digest': item.entry.digest,
                'is_default': item.is_default,
                'targets': [target.id for target in item.entry.spec.targets],
            }
            for item in model.profiles
        ],
        'pools': [
            {
                'id': item.id,
                'profile': item.profile,
                'collection_id': item.collection_id,
                'desired': item.desired,
                'minimum': item.minimum,
                'reserve': item.reserve,
                'state': pools.STATE_EMPTY,
            }
            for item in model.pools
        ],
        'schedules': [
            {
                'id': item.id,
                'pool_id': item.spec.pool_id,
                'action': item.spec.effective_action,
                'collection_id': pool_collections.get(
                    item.spec.pool_id, item.spec.collection_id or db.PUBLIC_COLLECTION_ID),
                'kind': item.spec.kind,
                'timezone': item.spec.timezone,
                'interval_minutes': item.spec.interval_minutes,
                'slots': calendar(item.spec.slots),
                'windows': calendar(item.spec.windows),
                'quiet_hours': calendar(item.spec.quiet_hours),
                'catch_up': item.spec.catch_up,
                'max_catch_up': item.spec.max_catch_up,
                'enabled': False,
            }
            for item in model.schedules
        ],
        'groups': [
            {
                'id': group['id'],
                'name': group['name'],
                'port': group['port'],
                'pool_id': group['pool_id'],
                'stopped': True,
                'has_destinations': 'route_policy' in group,
                **(
                    {'destinations_policy': group_plan._policy_change(None, group['route_policy'])}
                    if 'route_policy' in group else {}
                ),
            }
            for group in model.groups
        ],
    }


def check(path: Any, *, roundtrip: bool = True, yaml: bool = False) -> dict[str, Any]:
    """Offline validation of a workspace plan file: reads no data directory and writes nothing."""
    report: dict[str, Any] = {
        'format': 1,
        'ok': False,
        'errors': [],
        'warnings': [],
        'source_sha256': None,
        'normalized_sha256': None,
        'summary': None,
    }
    try:
        raw = _read_raw(path)
        report['source_sha256'] = hashlib.sha256(raw).hexdigest()
        doc, comments = _loads_raw_with_comments(raw, hook=_collect_pairs, yaml=yaml)
    except WorkspacePlanError as exc:
        report['errors'].append(_finding(exc.code, **exc.details))
        return report

    model, errors, warnings = _evaluate_document(
        doc,
        raw,
        do_roundtrip=roundtrip,
        comments=comments,
        source_format='yaml' if yaml else 'json',
    )
    report['errors'] = errors
    report['warnings'] = warnings
    report['ok'] = not errors
    if model is not None:
        report['normalized_sha256'] = model.normalized_sha256
        report['summary'] = _sections_summary(model)
    return report


def _plan_id(
    target: Path,
    status: str,
    model: WorkspacePlanModel,
    *,
    existing_files: dict[str, str] | None = None,
) -> str:
    payload: dict[str, Any] = {
        'kind': 'proxy-workbench/workspace-plan/1',
        'target': str(target),
        'status': status,
        'normalized_sha256': model.normalized_sha256,
        'source_sha256': model.source_sha256,
        'catalog_revision': model.catalog_revision,
        'catalog_sha256': model.catalog_sha256,
        'service_catalog_sha256': model.service_catalog_sha256,
    }
    if existing_files is not None:
        payload['existing_files'] = existing_files
    return _canonical_sha256(payload)


def _upgrade_summary(report: dict[str, Any]) -> dict[str, Any]:
    """Reflect runtime switches preserved by the upgrader in the effective preview."""
    enabled = {warning['id'] for warning in report.get('warnings', ())
               if warning.get('code') == 'schedule_runtime_enabled_preserved'}
    for schedule in report.get('sections', {}).get('schedules', ()):
        if schedule['id'] in enabled:
            schedule['enabled'] = True
    return report


def plan(data: Any, spec_or_path: Any, *, to: Any = None, yaml: bool = False) -> dict[str, Any]:
    """Read-only plan against ``data`` (or upgrade preview into ``to``): returns create/upgrade/noop/conflict."""
    if to is not None:
        resolved = _resolve_plan_input(spec_or_path, yaml=True) if yaml else spec_or_path
        return _upgrade_summary(workspace_upgrade.plan_upgrade(data, to, resolved))
    catalog = source_catalog.load_bundled()
    svc_catalog = servicecatalog.load_catalog()
    model = _resolve_plan_input(spec_or_path, source_catalog_doc=catalog, svc_catalog=svc_catalog, yaml=yaml)
    target = workspace_plan_store.resolve_target_dir(data)

    try:
        target.lstat()
        exists = True
    except FileNotFoundError:
        exists = False
    except OSError:
        raise WorkspacePlanError('invalid_data_path') from None

    if not exists:
        plan_id = _plan_id(target, 'create', model)
        files_to_create = sorted(['gui-settings.json', db.DB_FILENAME, workspace_plan_store.STATE_FILENAME]
                                 + ([group_ports.CONFIG] if model.groups else []))
        result: dict[str, Any] = {
            'status': 'create',
            'can_apply': True,
            'will_write': True,
            'data': str(target),
            'plan_id': plan_id,
            'normalized_sha256': model.normalized_sha256,
            'source_sha256': model.source_sha256,
            'catalog_revision': model.catalog_revision,
            'catalog_sha256': model.catalog_sha256,
            'service_catalog_sha256': model.service_catalog_sha256,
            'files_to_create': files_to_create,
            'sections': _sections_summary(model),
        }
        if model.has_group_policies:
            result['policy_id'] = hashlib.sha256(
                b'proxy-workbench/workspace-plan/policy/1\0' + plan_id.encode('ascii')
            ).hexdigest()
        return result

    inspection = workspace_plan_store.inspect_existing(
        target, model, source_catalog_doc=catalog, service_catalog_obj=svc_catalog
    )
    if inspection['status'] == 'noop':
        plan_id = _plan_id(target, 'noop', model, existing_files=inspection['files'])
        return {
            'status': 'noop',
            'can_apply': False,
            'will_write': False,
            'data': str(target),
            'plan_id': plan_id,
            'normalized_sha256': model.normalized_sha256,
            'source_sha256': model.source_sha256,
            'catalog_revision': model.catalog_revision,
            'catalog_sha256': model.catalog_sha256,
            'service_catalog_sha256': model.service_catalog_sha256,
            'changes': [],
            'files': inspection['files'],
            'sections': _sections_summary(model),
        }

    return {
        'status': 'conflict',
        'can_apply': False,
        'will_write': False,
        'data': str(target),
        'normalized_sha256': model.normalized_sha256,
        'source_sha256': model.source_sha256,
        'conflicts': inspection['conflicts'],
    }


def apply(
    data: Any,
    spec_or_path: Any,
    confirm: str,
    *,
    approve_policy: str | None = None,
    to: Any = None,
    yaml: bool = False,
    expected_parent: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Atomically apply a reviewed workspace plan into a brand-new data directory."""
    if to is not None:
        if yaml:
            if not isinstance(confirm, str) or not _SHA256_RE.fullmatch(confirm):
                raise WorkspacePlanError('confirmation_required')
            spec_or_path = _resolve_plan_input(spec_or_path, yaml=True)
        return _upgrade_summary(workspace_upgrade.apply_upgrade(
            data, to, spec_or_path, confirm, approve_policy=approve_policy
        ))
    if not isinstance(confirm, str) or not _SHA256_RE.fullmatch(confirm):
        raise WorkspacePlanError('confirmation_required')

    catalog = source_catalog.load_bundled()
    svc_catalog = servicecatalog.load_catalog()
    model = _resolve_plan_input(spec_or_path, source_catalog_doc=catalog, svc_catalog=svc_catalog, yaml=yaml)
    preview = plan(data, model, yaml=yaml)

    if preview['status'] == 'conflict':
        raise WorkspacePlanError('target_conflict', details={'conflicts': preview['conflicts']})

    if preview['plan_id'] != confirm:
        raise WorkspacePlanError('stale_plan')

    if 'policy_id' in preview and approve_policy is None:
        raise WorkspacePlanError('policy_confirmation_required')
    if approve_policy != preview.get('policy_id'):
        raise WorkspacePlanError('stale_policy')

    if preview['status'] == 'noop':
        return {
            'applied': False,
            'status': 'noop',
            'plan_id': confirm,
            'data': preview['data'],
            'normalized_sha256': preview['normalized_sha256'],
            'source_sha256': preview['source_sha256'],
            'files': preview['files'],
        }

    target = workspace_plan_store.resolve_target_dir(data)
    options = {} if expected_parent is None else {'expected_parent': expected_parent}
    published = workspace_plan_store.stage_and_publish(
        target, model, source_catalog_doc=catalog, service_catalog_obj=svc_catalog, **options
    )
    return {
        'applied': True,
        'status': 'created',
        'plan_id': confirm,
        'data': published['data'],
        'normalized_sha256': model.normalized_sha256,
        'source_sha256': model.source_sha256,
        'canonical_state_sha256': published['canonical_state_sha256'],
        'files': published['files'],
        'state_file': published['state_file'],
        'profile_refs': published['profile_refs'],
        'sections': preview['sections'],
    }


def check_runtime(data: Any, path: Any, *, yaml: bool = False) -> dict[str, bool]:
    """Check the applied API binding immediately before serve reads the same environment."""
    model = load_plan(path, yaml=yaml)
    runtime = model.normalized_doc.get('runtime')
    if not runtime:
        raise WorkspacePlanError('runtime_reference_required', section='runtime')
    workspace_plan_store.require_runtime_receipt(data, model)
    token = os.environ.get(runtime['api_token_env'])
    if not token:
        raise WorkspacePlanError('runtime_variable_missing', section='runtime')
    if not token.isascii() or not token.isprintable() or token != token.strip():
        raise WorkspacePlanError('runtime_variable_invalid', section='runtime')
    return {'ok': True}


def export(data: Any, output: Any, *, yaml: bool = False, confirm: str | None = None,
           include_accounts: bool = False) -> dict[str, Any]:
    """Preview a portable configuration or exclusively create the confirmed file."""
    from .workspace_export import export_plan
    return export_plan(data, output, yaml=yaml, confirm=confirm, include_accounts=include_accounts)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # Argument values can be paths or sensitive strings.
        self.exit(2, '{"error": "invalid_arguments"}\n')


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog='python -m proxy_workbench.workspace_plan',
        allow_abbrev=False,
        description='Validate, preview, and atomically stage a new Proxy Workbench data directory.',
    )
    commands = parser.add_subparsers(dest='command', required=True)

    exporter = commands.add_parser('export', allow_abbrev=False,
                                   help='Preview a stopped workspace or write its approved configuration')
    exporter.add_argument('--data', required=True, help='Existing local workspace directory')
    exporter.add_argument('--output', required=True, help='New configuration file outside the workspace')
    exporter.add_argument('--yaml', action='store_true', help='Write restricted block YAML instead of JSON')
    exporter.add_argument('--confirm', help='export_id printed by the preview')
    exporter.add_argument('--include-accounts', action='store_true',
                          help='Include inert schedules and caps for system-store linked logins')

    accounts = commands.add_parser('accounts', allow_abbrev=False,
                                   help='List local linked login codes and portable settings without secrets')
    accounts.add_argument('--data', required=True, type=Path)
    bind = commands.add_parser('bind-account', allow_abbrev=False,
                               help='Preview or confirm a local login binding without enabling refresh')
    bind.add_argument('--data', required=True, type=Path)
    bind.add_argument('--template', required=True, help='Portable login alias')
    bind.add_argument('--login', required=True, help='Local 12-character login code from accounts')
    bind.add_argument('--confirm', help='bind_id from this exact binding preview')
    bind.add_argument('--yaml', action='store_true')
    bind.add_argument('file', type=Path)

    checker = commands.add_parser('check', allow_abbrev=False,
                                  help='Validate a workspace plan file offline without a data directory')
    checker.add_argument('file', type=Path, help='JSON (YAML 1.2 subset) workspace plan file')
    checker.add_argument('--strict', action='store_true', help='Also fail on warnings')
    checker.add_argument('--yaml', action='store_true', help='Parse the plan file using the restricted block YAML format')

    runtime = commands.add_parser('check-runtime', allow_abbrev=False,
                                  help='Check the applied API environment reference without starting a service')
    runtime.add_argument('--data', type=Path, required=True)
    runtime.add_argument('--yaml', action='store_true')
    runtime.add_argument('file', type=Path)

    planner = commands.add_parser('plan', allow_abbrev=False,
                                  help='Preview creating a new data directory, upgrading into --to, or detecting no-op / conflict')
    planner.add_argument('--data', type=Path, required=True, help='Target new data directory (or existing source with --to)')
    planner.add_argument('--to', type=Path, default=None, help='New destination data directory for safe offline upgrade migration')
    planner.add_argument('--yaml', action='store_true', help='Parse the plan file using the restricted block YAML format')
    planner.add_argument('file', type=Path, help='JSON (YAML 1.2 subset) workspace plan file')

    applier = commands.add_parser('apply', allow_abbrev=False,
                                  help='Atomically stage, verify, and publish a new or upgraded data directory')
    applier.add_argument('--data', type=Path, required=True, help='Target new data directory (or existing source with --to)')
    applier.add_argument('--to', type=Path, default=None, help='New destination data directory for safe offline upgrade migration')
    applier.add_argument('--yaml', action='store_true', help='Parse the plan file using the restricted block YAML format')
    applier.add_argument('file', type=Path, help='JSON (YAML 1.2 subset) workspace plan file')
    applier.add_argument('--confirm', required=True, help='plan_id printed by plan')
    applier.add_argument('--approve-policy', default=None,
                         help='Separate policy_id printed when groups configure destination rules')
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == 'check':
            report = check(args.file, yaml=args.yaml)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0 if report['ok'] and not (args.strict and report['warnings']) else 1
        if args.command in ('accounts', 'bind-account'):
            from . import workspace_accounts
            if args.command == 'accounts':
                templates, mapping = workspace_accounts.export_templates(workspace_upgrade.resolve_source_dir(args.data))
                result = dict(status='available', account_plans=templates, local_logins=mapping)
            else:
                result = workspace_accounts.bind(args.data, load_plan(args.file, yaml=args.yaml),
                                                  args.template, args.login, args.confirm)
            print(json.dumps(result, indent=2))
            return 0
        if args.command == 'export':
            result = export(args.data, args.output, yaml=args.yaml, confirm=args.confirm,
                            include_accounts=args.include_accounts)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == 'check-runtime':
            print(json.dumps(check_runtime(args.data, args.file, yaml=args.yaml)))
            return 0
        if args.command == 'plan':
            result = plan(args.data, args.file, to=args.to, yaml=args.yaml)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 2 if result['status'] == 'conflict' else 0
        result = apply(
            args.data, args.file, args.confirm, approve_policy=args.approve_policy, to=args.to, yaml=args.yaml
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (WorkspacePlanError, workspace_plan_store.WorkspaceStoreError) as exc:
        print(json.dumps(exc.payload(), ensure_ascii=False), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error, db.DbError, profiles.ProfileError, profile_gallery.GalleryError,
            pools.PoolError, scheduler.ScheduleError, group_ports.GroupPortError):
        # Standard writers may include private paths or values in their messages.
        print(json.dumps({'error': 'storage_failed'}), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
