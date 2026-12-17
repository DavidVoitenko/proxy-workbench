"""Offline validation, preview and --config compilation for declarative check bundles."""
from __future__ import annotations

import argparse
import base64
import copy
import hashlib
import ipaddress
import json
import math
import os
import re
import stat
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Iterable, Sequence
from urllib.parse import urlsplit

from . import backup_guard, probes, proxytool

SCHEMA_VERSION = 1
MAX_BUNDLE_BYTES = 256 * 1024
MAX_JSON_DEPTH = 16
MAX_SITES = 16
MAX_TEMPLATES = 32
MAX_CHECKS = probes.MAX_TARGETS  # 20
MAX_RULES_PER_TEMPLATE = 32
MAX_RULES_PER_CHECK = 32
MAX_JSON_ASSERTIONS = 32
MAX_STATUS_CODES = 16
MAX_ORIGIN_LEN = 256
MAX_PATH_LEN = 512
MAX_URL_LEN = 768
MAX_TEXT_LEN = 4096
MAX_MEDIA_TYPE_LEN = 128
MAX_NAME_LEN = 120
MAX_DESCRIPTION_LEN = 400
DEFAULT_MAX_BYTES = 1_048_576
MAX_BODY_BYTES = 8 * 1024 * 1024

METHODS = ('GET', 'HEAD')
RULE_TYPES = ('status', 'content_type', 'text', 'json', 'sha256', 'size')
JSON_OPS = probes.JSON_OPS
JSON_TYPES = probes.JSON_TYPES

E_CHECK_BUNDLE_IO = 'E_CHECK_BUNDLE_IO'
E_CHECK_BUNDLE_JSON = 'E_CHECK_BUNDLE_JSON'
E_CHECK_BUNDLE_SCHEMA = 'E_CHECK_BUNDLE_SCHEMA'
E_CHECK_BUNDLE_REFERENCE = 'E_CHECK_BUNDLE_REFERENCE'
E_CHECK_BUNDLE_COLLISION = 'E_CHECK_BUNDLE_COLLISION'
E_CHECK_BUNDLE_FORBIDDEN = 'E_CHECK_BUNDLE_FORBIDDEN'
E_CHECK_BUNDLE_ENGINE = 'E_CHECK_BUNDLE_ENGINE'

__all__ = [
    'SCHEMA_VERSION', 'MAX_BUNDLE_BYTES', 'MAX_JSON_DEPTH', 'MAX_SITES',
    'MAX_TEMPLATES', 'MAX_CHECKS', 'MAX_RULES_PER_TEMPLATE', 'MAX_RULES_PER_CHECK',
    'MAX_JSON_ASSERTIONS', 'MAX_STATUS_CODES', 'MAX_ORIGIN_LEN', 'MAX_PATH_LEN',
    'MAX_URL_LEN', 'MAX_TEXT_LEN', 'DEFAULT_MAX_BYTES', 'MAX_BODY_BYTES',
    'METHODS', 'RULE_TYPES', 'JSON_OPS', 'JSON_TYPES',
    'E_CHECK_BUNDLE_IO', 'E_CHECK_BUNDLE_JSON', 'E_CHECK_BUNDLE_SCHEMA',
    'E_CHECK_BUNDLE_REFERENCE', 'E_CHECK_BUNDLE_COLLISION',
    'E_CHECK_BUNDLE_FORBIDDEN', 'E_CHECK_BUNDLE_ENGINE',
    'CheckBundleError', 'CompiledCheck', 'CompiledBundle',
    'parse_bundle', 'load_bundle', 'preview_bundle', 'convert_bundle',
    '_parser', 'main',
]

_ID_RE = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
_HOST_LABEL_RE = re.compile(r'^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$')
_TLD_RE = re.compile(r'^[a-z]{2,63}$')
_PATH_RE = re.compile(r'^/[A-Za-z0-9._~/-]*$')
_SHA256_RE = re.compile(r'^[0-9a-fA-F]{64}$')
_JSON_SEGMENT_FORBIDDEN_RE = re.compile(r'[\s{}\[\]$*?]')

_ARCHIVE_SUFFIXES = frozenset({
    '.zip', '.jar', '.whl', '.tar', '.gz', '.tgz', '.bz2', '.xz', '.7z', '.rar',
})
_SCRIPT_SUFFIXES = frozenset({
    '.py', '.pyc', '.pyo', '.sh', '.bash', '.zsh', '.ps1', '.bat', '.cmd',
    '.js', '.mjs', '.cjs', '.exe', '.dll', '.so', '.dylib',
})
_BINARY_PREFIXES = (
    (b'PK\x03\x04', 'ZIP archives are forbidden.'),
    (b'PK\x05\x06', 'ZIP archives are forbidden.'),
    (b'PK\x07\x08', 'ZIP archives are forbidden.'),
    (b'\x1f\x8b', 'Compressed archives are forbidden.'),
    (b'BZh', 'Compressed archives are forbidden.'),
    (b'\xfd7zXZ\x00', 'Compressed archives are forbidden.'),
    (b'7z\xbc\xaf\x27\x1c', 'Compressed archives are forbidden.'),
    (b'#!', 'Executable scripts are forbidden.'),
    (b'\x7fELF', 'Executable binaries are forbidden.'),
    (b'MZ', 'Executable binaries are forbidden.'),
    (b'\xfe\xed\xfa\xce', 'Executable binaries are forbidden.'),
    (b'\xce\xfa\xed\xfe', 'Executable binaries are forbidden.'),
    (b'\xfe\xed\xfa\xcf', 'Executable binaries are forbidden.'),
    (b'\xcf\xfa\xed\xfe', 'Executable binaries are forbidden.'),
    (b'\xca\xfe\xba\xbe', 'Executable binaries are forbidden.'),
)

_BLOCKED_HOST_SUFFIXES = (
    '.localdomain', '.corp', '.home', '.private', '.intranet', '.arpa', '.onion',
)
_BLOCKED_PATH_TOKENS = frozenset({
    'login', 'signin', 'sign-in', 'oauth', 'oauth2', 'auth',
    'authenticate', 'sso', 'captcha', 'recaptcha', 'hcaptcha',
    'turnstile', 'bypass', 'unblock',
})

_SHORT_BASIC_RE = re.compile(r'\bBasic\s+([A-Za-z0-9+/]{2,11}={0,2})(?![A-Za-z0-9+/=])', re.I)
_PRIVATE_KEY_RE = re.compile(
    r'-----BEGIN\b|PRIVATE\s+KEY|\bssh-(?:rsa|ed25519)\b|\becdsa-sha2-'
    r'|\bprivate[-_ ]?key\b',
    re.IGNORECASE,
)
_EXEC_CODE_RE = re.compile(
    r'#!|<script\b|javascript:|vbscript:|data:text/|file://|file:/'
    r'|\beval\s*\(|\bexec\s*\(|__import__|\bsubprocess\b|\bos\.system\b'
    r'|(?:^|[;\n])\s*(?:from\s+[\w.]+\s+)?import\s+[\w.]|\$\([^)]*\)|`[^`]+`'
    r'|\bpowershell\b|\bcmd\.exe\b|\bbash\s+-c\b|\bsh\s+-c\b',
    re.IGNORECASE,
)
_CAPTCHA_RE = re.compile(
    r'captcha|altcha|cf-turnstile|challenge-platform',
    re.IGNORECASE,
)
_TEMPLATE_EXPR_RE = re.compile(r'\{[^}]*\}|\$\{')
_BIDI_RE = re.compile(r'[\u202a-\u202e\u2066-\u2069]')

_TOP_ALLOWED = frozenset({'version', 'name', 'description', 'sites', 'templates', 'checks'})
_TOP_REQUIRED = frozenset({'version', 'name', 'templates', 'checks'})
_SITE_ALLOWED = frozenset({'origin', 'path_prefix', 'description'})
_TEMPLATE_ALLOWED = frozenset({'description', 'method', 'rules'})
_CHECK_ALLOWED = frozenset({'id', 'name', 'template', 'site', 'origin', 'path', 'rules'})


class CheckBundleError(ValueError):
    """Refusal while reading, validating or compiling a check bundle."""

    def __init__(self, code: str, message: str, *, where: str = ''):
        super().__init__(f'{where}: {message}' if where else message)
        self.code = code
        self.message = message
        self.where = where


def _fail(code: str, message: str, where: str = '') -> CheckBundleError:
    return CheckBundleError(code, message, where=where)


@dataclass(frozen=True)
class CompiledCheck:
    """Validated check compiled into one --config target entry."""

    id: str
    name: str
    template: str
    site: str | None
    origin: str
    host: str
    path: str
    method: str
    statuses: tuple[int, ...]
    rule_types: tuple[str, ...]
    target: dict[str, Any]

    def preview_item(self) -> dict[str, Any]:
        return {
            'id': self.id,
            'name': self.name,
            'template': self.template,
            'site': self.site,
            'method': self.method,
            'origin': self.origin,
            'host': self.host,
            'path': self.path,
            'statuses': list(self.statuses),
            'rule_types': list(self.rule_types),
            'content_type': self.target.get('content_type'),
            'min_body_bytes': self.target.get('min_body_bytes'),
            'max_body_bytes': self.target.get('max_body_bytes'),
            'json_assertions_count': len(self.target.get('json_assertions', ())),
            'has_text_contains': 'contains' in self.target,
            'has_text_not_contains': 'not_contains' in self.target,
            'has_sha256': 'sha256' in self.target,
        }


@dataclass(frozen=True)
class CompiledBundle:
    """Validated bundle metadata and compiled --config payload."""

    version: int
    name: str
    description: str | None
    bundle_sha256: str
    config_sha256: str
    sites_count: int
    templates_count: int
    checks: tuple[CompiledCheck, ...]
    hosts: tuple[str, ...]
    rule_types: tuple[str, ...]
    config: dict[str, Any]


def _canonical_sha256(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(payload.encode('utf-8')).hexdigest()


def _local_path(value: Any, *, where: str = 'path') -> Path:
    if isinstance(value, Path):
        text = os.fspath(value)
    elif isinstance(value, str):
        text = value
    else:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Expected a local file path.', where)
    if not text or '\x00' in text:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Invalid local file path.', where)
    if '://' in text or text.startswith(('//', '\\\\')):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Network paths and URLs are forbidden for local files.', where)
    path = Path(text)
    suffixes = {part.lower() for part in path.suffixes}
    if suffixes & _ARCHIVE_SUFFIXES:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Archives are forbidden; only JSON files are accepted.', where)
    if suffixes & _SCRIPT_SUFFIXES:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Executable files and scripts are forbidden.', where)
    return path


def _read_local_bytes(path: Path, *, max_bytes: int = MAX_BUNDLE_BYTES, where: str = 'bundle') -> bytes:
    try:
        info = os.lstat(path)
    except OSError:
        raise _fail(E_CHECK_BUNDLE_IO, 'Bundle file does not exist or is unreadable.', where) from None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise _fail(E_CHECK_BUNDLE_IO, 'Expected a regular local file, not a symlink or directory.', where)
    if info.st_size > max_bytes:
        raise _fail(E_CHECK_BUNDLE_IO, f'Bundle exceeds {max_bytes} bytes.', where)
    flags = (
        os.O_RDONLY
        | getattr(os, 'O_NOFOLLOW', 0)
        | getattr(os, 'O_BINARY', 0)
        | getattr(os, 'O_NONBLOCK', 0)
    )
    try:
        fd = os.open(path, flags)
        with os.fdopen(fd, 'rb') as handle:
            finfo = os.fstat(handle.fileno())
            if not stat.S_ISREG(finfo.st_mode) or not os.path.samestat(info, finfo):
                raise _fail(E_CHECK_BUNDLE_IO, 'File changed or became a symlink while opening.', where)
            raw = handle.read(max_bytes + 1)
    except CheckBundleError:
        raise
    except OSError:
        raise _fail(E_CHECK_BUNDLE_IO, 'Failed to read bundle file.', where) from None
    if len(raw) > max_bytes:
        raise _fail(E_CHECK_BUNDLE_IO, f'Bundle exceeds {max_bytes} bytes.', where)
    for prefix, reason in _BINARY_PREFIXES:
        if raw.startswith(prefix):
            raise _fail(E_CHECK_BUNDLE_FORBIDDEN, reason, where)
    if len(raw) >= 263 and raw[257:262] == b'ustar':
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'TAR archives are forbidden.', where)
    return raw


def _check_depth(node: Any, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise _fail(E_CHECK_BUNDLE_JSON, f'JSON nesting depth exceeds {MAX_JSON_DEPTH}.')
    if isinstance(node, dict):
        for value in node.values():
            _check_depth(value, depth + 1)
    elif isinstance(node, list):
        for item in node:
            _check_depth(item, depth + 1)


def _strict_json(raw: bytes, *, where: str = 'bundle') -> Any:
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise _fail(E_CHECK_BUNDLE_JSON, 'Expected valid UTF-8 JSON.', where) from None
    if text.startswith('\ufeff'):
        raise _fail(E_CHECK_BUNDLE_JSON, 'UTF-8 BOM is forbidden.', where)

    def unique_pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise _fail(E_CHECK_BUNDLE_JSON, 'Duplicate JSON key.', where)
            result[key] = value
        return result

    def reject_constant(name: str) -> Any:
        raise _fail(E_CHECK_BUNDLE_JSON, f'Non-standard JSON constant ({name}) is forbidden.', where)

    try:
        data = json.loads(text, object_pairs_hook=unique_pairs, parse_constant=reject_constant)
    except CheckBundleError:
        raise
    except RecursionError:
        raise _fail(E_CHECK_BUNDLE_JSON, 'JSON nesting depth exceeded.', where) from None
    except ValueError:
        raise _fail(E_CHECK_BUNDLE_JSON, 'Malformed JSON document.', where) from None

    _check_depth(data)
    try:
        json.dumps(data, ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, RecursionError):
        raise _fail(E_CHECK_BUNDLE_JSON, 'JSON document contains non-finite numbers or invalid surrogates.', where) from None
    return data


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


def _has_control_chars(value: str, *, allow_newline_tab: bool = False) -> bool:
    for ch in value:
        code = ord(ch)
        if allow_newline_tab and ch in ('\n', '\t'):
            continue
        if code < 0x20 or code == 0x7F:
            return True
    return False


def _screen_text(
    value: str,
    where: str,
    *,
    forbid_urls: bool = False,
    forbid_templates: bool = False,
    allow_newline_tab: bool = False,
) -> None:
    if _has_control_chars(value, allow_newline_tab=allow_newline_tab):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Control characters are forbidden.', where)
    if _BIDI_RE.search(value):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Bidirectional control characters are forbidden.', where)
    try:
        has_cred = backup_guard.contains_credential(value, extra_check=_embedded_auth)
    except (RecursionError, ValueError):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'String failed safety screening.', where) from None
    if has_cred:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Credentials, tokens and secrets are forbidden.', where)
    if _PRIVATE_KEY_RE.search(value):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Private key material is forbidden.', where)
    if _EXEC_CODE_RE.search(value):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Executable code and active URI schemes are forbidden.', where)
    if _CAPTCHA_RE.search(value):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Captcha and anti-bot challenge rules are forbidden.', where)
    if forbid_templates and _TEMPLATE_EXPR_RE.search(value):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Template substitution syntax is forbidden.', where)
    if forbid_urls:
        lower = value.lower()
        if '://' in value or 'www.' in lower or lower.startswith(('http:', 'https:', 'ftp:')):
            raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'URLs are forbidden in metadata fields.', where)


def _normalize_host(raw_host: Any, where: str) -> str:
    if not isinstance(raw_host, str) or not raw_host or not raw_host.isascii():
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Expected an ASCII public hostname.', where)
    if raw_host != raw_host.strip() or len(raw_host) > 253:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Invalid hostname length or whitespace.', where)
    if any(ch in raw_host for ch in '[]():/?#@\\%{}$') or _has_control_chars(raw_host):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Invalid characters in hostname.', where)
    if raw_host.startswith('.') or raw_host.endswith('.') or '..' in raw_host:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Hostname must not have leading, trailing or empty labels.', where)
    host = raw_host.lower()
    if proxytool._is_blocked_source_hostname(host) or host.endswith(_BLOCKED_HOST_SUFFIXES):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Local, internal or metadata hostnames are forbidden.', where)
    if proxytool._source_ip_literal(host) is not None:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'IP address literals are forbidden; use a public hostname.', where)
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'IP address literals are forbidden; use a public hostname.', where)
    labels = host.split('.')
    if len(labels) < 2 or not all(_HOST_LABEL_RE.fullmatch(label) for label in labels):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Hostname must be a dotted public DNS name.', where)
    if not _TLD_RE.fullmatch(labels[-1]):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Hostname must end with an alphabetic TLD label.', where)
    return host


def _validate_origin(value: Any, where: str) -> tuple[str, str]:
    if not isinstance(value, str) or not value.isascii():
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Origin must be an ASCII https:// URL.', where)
    if not 1 <= len(value) <= MAX_ORIGIN_LEN or value != value.strip():
        raise _fail(E_CHECK_BUNDLE_SCHEMA, f'Origin must be 1..{MAX_ORIGIN_LEN} characters without outer whitespace.', where)
    if _has_control_chars(value) or any(ch.isspace() for ch in value):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Origin must not contain whitespace or control characters.', where)
    if any(ch in value for ch in '?#@\\%[]{} $'):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Origin must not contain credentials, queries, fragments, escapes or substitutions.', where)
    if not value.startswith('https://'):
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Only lowercase https:// origins are permitted.', where)
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Invalid origin URL or port.', where) from None
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username is not None or parsed.password is not None:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Origin must be an https:// host[:port] without credentials.', where)
    if parsed.path != '' or parsed.query != '' or parsed.fragment != '':
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Origin must not include a path, trailing slash, query or fragment.', where)
    if parsed.netloc.count(':') > 1 or parsed.netloc.endswith(':'):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Invalid origin port syntax.', where)
    if port is not None and not 1 <= port <= 65535:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Origin port must be in 1..65535.', where)
    host = _normalize_host(parsed.hostname, where)
    canonical = f'https://{host}' if port in (None, 443) else f'https://{host}:{port}'
    return canonical, host


def _validate_path(value: Any, where: str, *, is_prefix: bool = False) -> str:
    if not isinstance(value, str) or not value.isascii():
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Path must be an ASCII string starting with /.', where)
    if not 1 <= len(value) <= MAX_PATH_LEN or value != value.strip():
        raise _fail(E_CHECK_BUNDLE_SCHEMA, f'Path must be 1..{MAX_PATH_LEN} characters without outer whitespace.', where)
    _screen_text(value, where, forbid_urls=False, forbid_templates=True)
    if not _PATH_RE.fullmatch(value) or '//' in value:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Path contains disallowed characters or double slashes.', where)
    segments = value.split('/')
    if '.' in segments or '..' in segments:
        raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Dot segments (. or ..) are forbidden in paths.', where)
    if is_prefix and value != '/' and value.endswith('/'):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'path_prefix other than / must not end with /.', where)
    for segment in segments:
        if not segment:
            continue
        if segment.lower() in _BLOCKED_PATH_TOKENS:
            raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Auth, login, captcha and bypass paths are forbidden.', where)
    return value


def _path_within_prefix(path: str, prefix: str | None) -> bool:
    if prefix is None or prefix == '/':
        return True
    return path == prefix or path.startswith(prefix + '/')


def _check_allowed_keys(obj: Any, *, allowed: frozenset[str], required: frozenset[str], where: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Expected a JSON object.', where)
    keys = set(obj)
    unknown = keys - allowed
    if unknown:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Object contains unsupported fields.', where)
    missing = required - keys
    if missing:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Object is missing required fields.', where)
    return obj


def _validate_id(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.isascii() or not _ID_RE.fullmatch(value):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Identifier must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$.', where)
    _screen_text(value, where, forbid_urls=True, forbid_templates=True)
    return value


def _validate_text_field(value: Any, where: str, *, max_len: int) -> str:
    if not isinstance(value, str) or not value or len(value) > max_len or not value.strip():
        raise _fail(E_CHECK_BUNDLE_SCHEMA, f'Expected non-empty string up to {max_len} characters.', where)
    _screen_text(value, where, forbid_urls=True, forbid_templates=True)
    return value


def _screen_json_value(value: Any, where: str) -> None:
    if isinstance(value, str):
        _screen_text(value, where, forbid_urls=False, forbid_templates=True, allow_newline_tab=True)
    elif isinstance(value, list):
        for idx, item in enumerate(value):
            _screen_json_value(item, f'{where}[{idx}]')
    elif isinstance(value, dict):
        for key, item in value.items():
            _screen_text(key, where, forbid_urls=False, forbid_templates=True)
            _screen_json_value(item, where)


def _validate_rule(raw: Any, where: str) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Rule must be a JSON object.', where)
    rule_type = raw.get('type')
    if not isinstance(rule_type, str) or rule_type not in RULE_TYPES:
        raise _fail(E_CHECK_BUNDLE_REFERENCE, 'Unsupported rule type.', where)

    if rule_type == 'status':
        _check_allowed_keys(raw, allowed=frozenset({'type', 'codes'}), required=frozenset({'type', 'codes'}), where=where)
        codes = raw['codes']
        if not isinstance(codes, list) or not 1 <= len(codes) <= MAX_STATUS_CODES:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, f'status.codes must contain 1..{MAX_STATUS_CODES} integers.', where)
        clean_codes: list[int] = []
        seen_codes: set[int] = set()
        for idx, code in enumerate(codes):
            if type(code) is not int or not 100 <= code <= 599:
                raise _fail(E_CHECK_BUNDLE_SCHEMA, 'HTTP status codes must be integers in 100..599.', f'{where}.codes[{idx}]')
            if code in seen_codes:
                raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate status code in status rule.', f'{where}.codes[{idx}]')
            seen_codes.add(code)
            clean_codes.append(code)
        return {'type': 'status', 'codes': tuple(clean_codes)}

    if rule_type == 'content_type':
        _check_allowed_keys(raw, allowed=frozenset({'type', 'value'}), required=frozenset({'type', 'value'}), where=where)
        value = raw['value']
        if (
            not isinstance(value, str)
            or not value.isascii()
            or not 1 <= len(value) <= MAX_MEDIA_TYPE_LEN
            or '\r' in value
            or '\n' in value
            or not probes._MEDIA_TYPE_RE.fullmatch(value.strip())
        ):
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Invalid content_type media type.', f'{where}.value')
        _screen_text(value, f'{where}.value', forbid_urls=True, forbid_templates=True)
        return {'type': 'content_type', 'value': value.strip()}

    if rule_type == 'text':
        _check_allowed_keys(
            raw,
            allowed=frozenset({'type', 'contains', 'not_contains'}),
            required=frozenset({'type'}),
            where=where,
        )
        if 'contains' not in raw and 'not_contains' not in raw:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'text rule requires contains and/or not_contains.', where)
        out: dict[str, Any] = {'type': 'text'}
        for key in ('contains', 'not_contains'):
            if key in raw:
                val = raw[key]
                if not isinstance(val, str) or not 1 <= len(val) <= MAX_TEXT_LEN:
                    raise _fail(E_CHECK_BUNDLE_SCHEMA, f'text.{key} must be a non-empty string up to {MAX_TEXT_LEN} chars.', f'{where}.{key}')
                _screen_text(val, f'{where}.{key}', forbid_urls=False, forbid_templates=True, allow_newline_tab=True)
                out[key] = val
        if 'contains' in out and 'not_contains' in out:
            if out['contains'] in out['not_contains'] or out['not_contains'] in out['contains']:
                raise _fail(E_CHECK_BUNDLE_SCHEMA, 'text.contains and text.not_contains contradict each other.', where)
        return out

    if rule_type == 'json':
        if 'op' not in raw or not isinstance(raw['op'], str) or raw['op'] not in JSON_OPS:
            raise _fail(E_CHECK_BUNDLE_REFERENCE, 'Unsupported json assertion operator.', f'{where}.op')
        op = raw['op']
        if op == 'exists':
            _check_allowed_keys(raw, allowed=frozenset({'type', 'path', 'op'}), required=frozenset({'type', 'path', 'op'}), where=where)
        else:
            _check_allowed_keys(raw, allowed=frozenset({'type', 'path', 'op', 'value'}), required=frozenset({'type', 'path', 'op', 'value'}), where=where)
        path = raw['path']
        if (
            not isinstance(path, str)
            or not path.isascii()
            or not 1 <= len(path) <= 200
            or _JSON_SEGMENT_FORBIDDEN_RE.search(path)
            or any(not part for part in path.split('.'))
        ):
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Invalid JSON field path.', f'{where}.path')
        _screen_text(path, f'{where}.path', forbid_urls=True, forbid_templates=True)
        assertion: dict[str, Any] = {'path': path, 'op': op}
        if op in ('equals', 'not_equals', 'contains'):
            value = raw['value']
            if op == 'contains' and value == '':
                raise _fail(E_CHECK_BUNDLE_SCHEMA, 'json contains value must not be empty.', f'{where}.value')
            # Check key/value pairs together: inspecting each literal alone loses
            # the meaning of sensitive fields in nested response examples.
            try:
                sensitive = backup_guard.contains_credential({path: value}, extra_check=_embedded_auth)
            except (RecursionError, ValueError):
                sensitive = True
            if sensitive:
                raise _fail(E_CHECK_BUNDLE_FORBIDDEN, 'Sensitive JSON assertion value.', where)
            _screen_json_value(value, f'{where}.value')
            assertion['value'] = value
        elif op in ('min', 'max'):
            number = raw['value']
            if type(number) not in (int, float) or (isinstance(number, float) and not math.isfinite(number)):
                raise _fail(E_CHECK_BUNDLE_SCHEMA, 'json min/max requires a finite number.', f'{where}.value')
            assertion['value'] = number
        elif op == 'type':
            val = raw['value']
            if not isinstance(val, str) or val not in JSON_TYPES:
                raise _fail(E_CHECK_BUNDLE_REFERENCE, 'Unsupported JSON type name.', f'{where}.value')
            assertion['value'] = val
        try:
            validated = probes._validate_json_assertions([assertion], where)
        except probes.ProbeError:
            raise _fail(E_CHECK_BUNDLE_ENGINE, 'JSON assertion rejected by probe engine.', where) from None
        return {'type': 'json', 'assertion': dict(validated[0])}

    if rule_type == 'sha256':
        _check_allowed_keys(raw, allowed=frozenset({'type', 'value'}), required=frozenset({'type', 'value'}), where=where)
        digest = raw['value']
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'sha256 rule requires 64 hex characters.', f'{where}.value')
        return {'type': 'sha256', 'value': digest.lower()}

    # rule_type == 'size'
    _check_allowed_keys(
        raw,
        allowed=frozenset({'type', 'min_bytes', 'max_bytes'}),
        required=frozenset({'type'}),
        where=where,
    )
    if 'min_bytes' not in raw and 'max_bytes' not in raw:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'size rule requires min_bytes and/or max_bytes.', where)
    out = {'type': 'size'}
    if 'min_bytes' in raw:
        min_bytes = raw['min_bytes']
        if type(min_bytes) is not int or not 0 <= min_bytes <= DEFAULT_MAX_BYTES:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, f'size.min_bytes must be an int in 0..{DEFAULT_MAX_BYTES}.', f'{where}.min_bytes')
        out['min_bytes'] = min_bytes
    if 'max_bytes' in raw:
        max_bytes = raw['max_bytes']
        if type(max_bytes) is not int or not 1 <= max_bytes <= MAX_BODY_BYTES:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, f'size.max_bytes must be an int in 1..{MAX_BODY_BYTES}.', f'{where}.max_bytes')
        out['max_bytes'] = max_bytes
    if 'min_bytes' in out and 'max_bytes' in out and out['min_bytes'] > out['max_bytes']:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'size.min_bytes cannot exceed size.max_bytes.', where)
    return out


def _check_json_consistency(assertions: list[dict[str, Any]], where: str) -> None:
    """Check merged rules using the engine's typed comparison for fixed JSON values."""
    by_path: dict[str, list[dict[str, Any]]] = {}
    for item in assertions:
        by_path.setdefault(item['path'], []).append(item)

    for path, rules in by_path.items():
        # The engine treats a missing path as null for not_equals. A check
        # bundle requires the field to be present even for a negative test.
        if all(r['op'] == 'not_equals' and r['value'] is not None for r in rules):
            assertions.append({'path': path, 'op': 'exists'})
    if len(assertions) > MAX_JSON_ASSERTIONS:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Too many JSON assertions including presence checks.', where)

    conflict = _fail(E_CHECK_BUNDLE_SCHEMA, 'Contradictory JSON assertions.', where)
    for path, rules in by_path.items():
        possible = set(JSON_TYPES)
        low, high = -math.inf, math.inf
        fixed = []
        for rule in rules:
            op, value = rule['op'], rule.get('value')
            if op == 'equals':
                fixed = [value]
            elif op == 'type':
                possible.intersection_update({value})
            elif op in ('min', 'max'):
                possible.intersection_update({'number'})
                if op == 'min':
                    low = max(low, value)
                else:
                    high = min(high, value)
            elif op == 'contains':
                possible.intersection_update({'array', 'string'} if isinstance(value, str) else {'array'})

        children = [r for r in assertions if r['path'].startswith(path + '.')]
        if children:
            possible.intersection_update({'object', 'array'})
            if any(not re.fullmatch(r'-?\d+', r['path'][len(path) + 1:].split('.')[0]) for r in children):
                possible.discard('array')
        if not possible or low > high:
            raise conflict
        if not fixed:
            if low == high:
                fixed = [low]
            elif possible == {'null'}:
                fixed = [None]
            elif possible == {'boolean'}:
                fixed = [True, False]
        if fixed:
            # Use a synthetic root so nested assertions also apply to an
            # exact object or array specified at its parent path.
            relative = [dict(r, path='root' + r['path'][len(path):]) for r in rules + children]
            if not any(probes.check_json_assertions(
                    json.dumps({'root': value}).encode(), relative)[0] for value in fixed):
                raise conflict


def _compile_rules(
    *,
    method: str,
    template_rules: Sequence[dict[str, Any]],
    check_rules: Sequence[dict[str, Any]],
    where: str,
) -> tuple[dict[str, Any], tuple[str, ...]]:
    statuses: list[int] | None = None
    content_type: str | None = None
    contains: str | None = None
    not_contains: str | None = None
    sha256: str | None = None
    has_size = False
    min_body_bytes: int | None = None
    max_body_bytes: int | None = None
    json_assertions: list[dict[str, Any]] = []
    seen_json_keys: set[str] = set()
    used_types: list[str] = []

    def mark_type(rule_type: str) -> None:
        if rule_type not in used_types:
            used_types.append(rule_type)

    for source_label, rules in (('template', template_rules), ('check', check_rules)):
        for idx, rule in enumerate(rules):
            rule_where = f'{where}.{source_label}.rules[{idx}]'
            rtype = rule['type']
            mark_type(rtype)
            if rtype == 'status':
                if statuses is not None:
                    raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate status rule.', rule_where)
                statuses = list(rule['codes'])
            elif rtype == 'content_type':
                if content_type is not None:
                    raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate content_type rule.', rule_where)
                content_type = rule['value']
            elif rtype == 'text':
                if 'contains' in rule:
                    if contains is not None:
                        raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate text.contains rule.', rule_where)
                    contains = rule['contains']
                if 'not_contains' in rule:
                    if not_contains is not None:
                        raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate text.not_contains rule.', rule_where)
                    not_contains = rule['not_contains']
            elif rtype == 'sha256':
                if sha256 is not None:
                    raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate sha256 rule.', rule_where)
                sha256 = rule['value']
            elif rtype == 'size':
                if has_size:
                    raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate size rule.', rule_where)
                has_size = True
                if 'min_bytes' in rule:
                    min_body_bytes = rule['min_bytes']
                if 'max_bytes' in rule:
                    max_body_bytes = rule['max_bytes']
            elif rtype == 'json':
                assertion = dict(rule['assertion'])
                key = json.dumps(assertion, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                if key in seen_json_keys:
                    raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate json assertion rule.', rule_where)
                if len(json_assertions) >= MAX_JSON_ASSERTIONS:
                    raise _fail(E_CHECK_BUNDLE_SCHEMA, f'At most {MAX_JSON_ASSERTIONS} json assertions per check.', rule_where)
                seen_json_keys.add(key)
                json_assertions.append(assertion)

    if contains is not None and not_contains is not None:
        if contains in not_contains or not_contains in contains:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Combined text.contains and text.not_contains contradict each other.', where)

    _check_json_consistency(json_assertions, where)
    if contains and len(contains.encode('utf-8')) > (max_body_bytes or DEFAULT_MAX_BYTES):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Required text exceeds the response size limit.', where)
    if statuses and all(code < 200 or code in (204, 205, 304) for code in statuses):
        if contains or json_assertions or min_body_bytes or (sha256 and sha256 != hashlib.sha256(b'').hexdigest()):
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Selected status codes cannot return a response body.', where)

    if method == 'HEAD':
        if contains is not None or not_contains is not None or sha256 is not None or json_assertions:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'HEAD checks cannot use body text, json or sha256 rules.', where)
        if min_body_bytes is not None and min_body_bytes > 0:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'HEAD checks cannot require min_bytes > 0.', where)

    target_fields: dict[str, Any] = {
        'statuses': statuses if statuses is not None else [200],
    }
    if content_type is not None:
        target_fields['content_type'] = content_type
    if contains is not None:
        target_fields['contains'] = contains
    if not_contains is not None:
        target_fields['not_contains'] = not_contains
    if sha256 is not None:
        target_fields['sha256'] = sha256
    if min_body_bytes is not None:
        target_fields['min_body_bytes'] = min_body_bytes
    if max_body_bytes is not None:
        target_fields['max_body_bytes'] = max_body_bytes
    if json_assertions:
        target_fields['json_assertions'] = json_assertions

    return target_fields, tuple(used_types)


def _normalize_allow_hosts(allow_hosts: Iterable[str] | None) -> frozenset[str] | None:
    if allow_hosts is None:
        return None
    if isinstance(allow_hosts, (str, bytes)):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'allow_hosts must be an iterable of hostnames.', 'allow_hosts')
    return frozenset(_normalize_host(item, f'allow_hosts[{idx}]') for idx, item in enumerate(allow_hosts))


def parse_bundle(raw: bytes, *, allow_hosts: Iterable[str] | None = None) -> CompiledBundle:
    """Validate a check-bundle JSON document and compile it into a --config payload."""
    if not isinstance(raw, (bytes, bytearray)):
        raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Expected raw UTF-8 bytes.', 'bundle')
    raw_bytes = bytes(raw)
    if len(raw_bytes) > MAX_BUNDLE_BYTES:
        raise _fail(E_CHECK_BUNDLE_IO, f'Bundle exceeds {MAX_BUNDLE_BYTES} bytes.', 'bundle')

    allowed_hosts = _normalize_allow_hosts(allow_hosts)
    data = _strict_json(raw_bytes, where='bundle')
    _check_allowed_keys(data, allowed=_TOP_ALLOWED, required=_TOP_REQUIRED, where='bundle')

    version = data['version']
    if type(version) is not int or version != SCHEMA_VERSION:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, f'Unsupported bundle version; expected {SCHEMA_VERSION}.', 'version')

    name = _validate_text_field(data['name'], 'name', max_len=MAX_NAME_LEN)
    description: str | None = None
    if 'description' in data:
        description = _validate_text_field(data['description'], 'description', max_len=MAX_DESCRIPTION_LEN)

    sites: dict[str, dict[str, Any]] = {}
    if 'sites' in data:
        raw_sites = data['sites']
        if not isinstance(raw_sites, dict) or not 1 <= len(raw_sites) <= MAX_SITES:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, f'sites must be an object with 1..{MAX_SITES} entries.', 'sites')
        seen_site_fold: set[str] = set()
        for idx, (site_id, raw_site) in enumerate(raw_sites.items()):
            where = f'sites[{idx}]'
            clean_id = _validate_id(site_id, where)
            folded = clean_id.lower()
            if folded in seen_site_fold:
                raise _fail(E_CHECK_BUNDLE_COLLISION, 'Site ID collides case-insensitively with another site.', where)
            seen_site_fold.add(folded)
            _check_allowed_keys(raw_site, allowed=_SITE_ALLOWED, required=frozenset({'origin'}), where=where)
            origin, host = _validate_origin(raw_site['origin'], f'{where}.origin')
            path_prefix: str | None = None
            if 'path_prefix' in raw_site:
                path_prefix = _validate_path(raw_site['path_prefix'], f'{where}.path_prefix', is_prefix=True)
            if 'description' in raw_site:
                _validate_text_field(raw_site['description'], f'{where}.description', max_len=MAX_DESCRIPTION_LEN)
            sites[clean_id] = {'origin': origin, 'host': host, 'path_prefix': path_prefix}

    raw_templates = data['templates']
    if not isinstance(raw_templates, dict) or not 1 <= len(raw_templates) <= MAX_TEMPLATES:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, f'templates must be an object with 1..{MAX_TEMPLATES} entries.', 'templates')
    templates: dict[str, dict[str, Any]] = {}
    seen_tmpl_fold: set[str] = set()
    for idx, (tmpl_id, raw_tmpl) in enumerate(raw_templates.items()):
        where = f'templates[{idx}]'
        clean_id = _validate_id(tmpl_id, where)
        folded = clean_id.lower()
        if folded in seen_tmpl_fold:
            raise _fail(E_CHECK_BUNDLE_COLLISION, 'Template ID collides case-insensitively with another template.', where)
        seen_tmpl_fold.add(folded)
        _check_allowed_keys(raw_tmpl, allowed=_TEMPLATE_ALLOWED, required=frozenset({'rules'}), where=where)
        if 'description' in raw_tmpl:
            _validate_text_field(raw_tmpl['description'], f'{where}.description', max_len=MAX_DESCRIPTION_LEN)
        method = raw_tmpl.get('method', 'GET')
        if not isinstance(method, str) or method not in METHODS:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'template.method must be GET or HEAD.', f'{where}.method')
        raw_rules = raw_tmpl['rules']
        if not isinstance(raw_rules, list) or not 1 <= len(raw_rules) <= MAX_RULES_PER_TEMPLATE:
            raise _fail(
                E_CHECK_BUNDLE_SCHEMA,
                f'template.rules must contain 1..{MAX_RULES_PER_TEMPLATE} rules.',
                f'{where}.rules',
            )
        parsed_rules = tuple(_validate_rule(item, f'{where}.rules[{r_idx}]') for r_idx, item in enumerate(raw_rules))
        # Validate template rules standalone as well so unused templates cannot hide contradictions.
        _compile_rules(method=method, template_rules=parsed_rules, check_rules=(), where=where)
        templates[clean_id] = {'method': method, 'rules': parsed_rules}

    raw_checks = data['checks']
    if not isinstance(raw_checks, list) or not 1 <= len(raw_checks) <= MAX_CHECKS:
        raise _fail(E_CHECK_BUNDLE_SCHEMA, f'checks must be a list of 1..{MAX_CHECKS} entries.', 'checks')

    seen_check_fold: set[str] = set()
    seen_endpoints: set[tuple[str, str]] = set()
    compiled_checks: list[CompiledCheck] = []
    targets: list[dict[str, Any]] = []
    hosts_ordered: list[str] = []
    all_rule_types: list[str] = []

    for idx, raw_check in enumerate(raw_checks):
        where = f'checks[{idx}]'
        _check_allowed_keys(raw_check, allowed=_CHECK_ALLOWED, required=frozenset({'id', 'template', 'path'}), where=where)
        check_id = _validate_id(raw_check['id'], f'{where}.id')
        folded_id = check_id.lower()
        if folded_id in seen_check_fold:
            raise _fail(E_CHECK_BUNDLE_COLLISION, 'Check ID collides with another check.', f'{where}.id')
        seen_check_fold.add(folded_id)

        check_name = check_id
        if 'name' in raw_check:
            check_name = _validate_text_field(raw_check['name'], f'{where}.name', max_len=MAX_NAME_LEN)

        tmpl_ref = raw_check['template']
        if not isinstance(tmpl_ref, str) or tmpl_ref not in templates:
            raise _fail(E_CHECK_BUNDLE_REFERENCE, 'Unknown template reference.', f'{where}.template')
        tmpl = templates[tmpl_ref]

        has_site = 'site' in raw_check
        has_origin = 'origin' in raw_check
        if has_site == has_origin:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, 'Check requires exactly one of site or origin.', where)

        path = _validate_path(raw_check['path'], f'{where}.path', is_prefix=False)
        site_ref: str | None = None
        if has_site:
            raw_site_ref = raw_check['site']
            if not isinstance(raw_site_ref, str) or raw_site_ref not in sites:
                raise _fail(E_CHECK_BUNDLE_REFERENCE, 'Unknown site reference.', f'{where}.site')
            site_ref = raw_site_ref
            site = sites[site_ref]
            origin = site['origin']
            host = site['host']
            if not _path_within_prefix(path, site['path_prefix']):
                raise _fail(E_CHECK_BUNDLE_REFERENCE, 'Check path is outside site.path_prefix.', f'{where}.path')
        else:
            origin, host = _validate_origin(raw_check['origin'], f'{where}.origin')

        if allowed_hosts is not None and host not in allowed_hosts:
            raise _fail(E_CHECK_BUNDLE_REFERENCE, 'Target host is not in --allow-host allowlist.', where)

        url = origin + path
        if len(url) > MAX_URL_LEN:
            raise _fail(E_CHECK_BUNDLE_SCHEMA, f'Combined URL exceeds {MAX_URL_LEN} characters.', where)
        endpoint_key = (tmpl['method'], url)
        if endpoint_key in seen_endpoints:
            raise _fail(E_CHECK_BUNDLE_COLLISION, 'Duplicate (method, url) target in checks.', where)
        seen_endpoints.add(endpoint_key)

        raw_check_rules = raw_check.get('rules', [])
        if not isinstance(raw_check_rules, list) or len(raw_check_rules) > MAX_RULES_PER_CHECK:
            raise _fail(
                E_CHECK_BUNDLE_SCHEMA,
                f'check.rules must be a list of at most {MAX_RULES_PER_CHECK} rules.',
                f'{where}.rules',
            )
        parsed_check_rules = tuple(
            _validate_rule(item, f'{where}.rules[{r_idx}]') for r_idx, item in enumerate(raw_check_rules)
        )
        compiled_fields, used_rule_types = _compile_rules(
            method=tmpl['method'],
            template_rules=tmpl['rules'],
            check_rules=parsed_check_rules,
            where=where,
        )

        target: dict[str, Any] = {
            'name': check_id,
            'url': url,
            'method': tmpl['method'],
            **compiled_fields,
        }
        targets.append(target)
        if host not in hosts_ordered:
            hosts_ordered.append(host)
        for rtype in used_rule_types:
            if rtype not in all_rule_types:
                all_rule_types.append(rtype)

        compiled_checks.append(
            CompiledCheck(
                id=check_id,
                name=check_name,
                template=tmpl_ref,
                site=site_ref,
                origin=origin,
                host=host,
                path=path,
                method=tmpl['method'],
                statuses=tuple(compiled_fields['statuses']),
                rule_types=used_rule_types,
                target=target,
            )
        )

    config = {'targets': targets}
    engine_args = SimpleNamespace(attempts=1, timeout=10.0, max_bytes=DEFAULT_MAX_BYTES)
    try:
        proxytool.validate_targets(copy.deepcopy(config['targets']), engine_args)
    except Exception:
        raise _fail(E_CHECK_BUNDLE_ENGINE, 'Compiled --config rejected by proxytool target validator.', 'checks') from None

    return CompiledBundle(
        version=version,
        name=name,
        description=description,
        bundle_sha256=hashlib.sha256(raw_bytes).hexdigest(),
        config_sha256=_canonical_sha256(config),
        sites_count=len(sites),
        templates_count=len(templates),
        checks=tuple(compiled_checks),
        hosts=tuple(hosts_ordered),
        rule_types=tuple(all_rule_types),
        config=config,
    )


def load_bundle(bundle_path: Any, *, options=None, allow_hosts: Iterable[str] | None = None) -> CompiledBundle:
    if bundle_path == '@signed':
        from . import asset_catalog_bundles
        try:
            return parse_bundle(asset_catalog_bundles.read('check_bundle', options), allow_hosts=allow_hosts)
        except asset_catalog_bundles.VpnError as exc:
            raise _fail(E_CHECK_BUNDLE_IO, exc.code, 'bundle') from None
    path = _local_path(bundle_path, where='bundle')
    raw = _read_local_bytes(path, max_bytes=MAX_BUNDLE_BYTES, where='bundle')
    return parse_bundle(raw, allow_hosts=allow_hosts)


def _summary(bundle: CompiledBundle) -> dict[str, Any]:
    return {
        'ok': True,
        'version': bundle.version,
        'name': bundle.name,
        'bundle_sha256': bundle.bundle_sha256,
        'config_sha256': bundle.config_sha256,
        'sites': bundle.sites_count,
        'templates': bundle.templates_count,
        'checks': len(bundle.checks),
        'hosts': list(bundle.hosts),
        'rule_types': list(bundle.rule_types),
    }


def preview_bundle(bundle_path: Any, *, options=None, allow_hosts: Iterable[str] | None = None) -> dict[str, Any]:
    bundle = load_bundle(bundle_path, options=options, allow_hosts=allow_hosts)
    out = _summary(bundle)
    out['items'] = [item.preview_item() for item in bundle.checks]
    return out


def _write_new(path: Path, config: dict[str, Any]) -> None:
    if path.is_symlink() or path.exists():
        raise FileExistsError('Output file already exists.')
    if not path.parent.exists() or not path.parent.is_dir():
        raise _fail(E_CHECK_BUNDLE_IO, 'Output parent directory does not exist.', 'output')
    payload = json.dumps(config, ensure_ascii=False, indent=2) + '\n'
    with tempfile.TemporaryDirectory(dir=path.parent, prefix='.check-bundle-') as directory:
        staged = Path(directory) / 'config.json'
        staged.write_text(payload, encoding='utf-8')
        os.link(staged, path)


def convert_bundle(bundle_path: Any, output_path: Any, *, options=None, allow_hosts: Iterable[str] | None = None) -> dict[str, Any]:
    bundle = load_bundle(bundle_path, options=options, allow_hosts=allow_hosts)
    out_path = _local_path(output_path, where='output')
    _write_new(out_path, bundle.config)
    return {
        'ok': True,
        'version': bundle.version,
        'name': bundle.name,
        'bundle_sha256': bundle.bundle_sha256,
        'config_sha256': bundle.config_sha256,
        'targets': len(bundle.config['targets']),
        'hosts': list(bundle.hosts),
        'rule_types': list(bundle.rule_types),
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='python -m proxy_workbench.check_bundle',
        allow_abbrev=False,
        description='Offline validation, preview and --config compilation for declarative check bundles.',
    )
    commands = parser.add_subparsers(dest='command', required=True)
    for name, help_text in (
        ('check', 'validate a declarative check bundle without writing files'),
        ('preview', 'validate and print normalized target summary without writing files'),
        ('convert', 'validate and compile a check bundle into a new --config JSON file'),
    ):
        cmd = commands.add_parser(name, allow_abbrev=False, help=help_text)
        cmd.add_argument('bundle', help='local UTF-8 JSON check-bundle file or @signed')
        cmd.add_argument('--data', type=Path, help='Workbench data folder for @signed')
        cmd.add_argument(
            '--allow-host',
            action='append',
            default=None,
            metavar='HOST',
            help='repeatable public hostname allowlist filter',
        )
        if name == 'convert':
            cmd.add_argument('--output', required=True, metavar='FILE', help='new local --config JSON file')
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.data is not None and args.bundle != '@signed':
            raise _fail(E_CHECK_BUNDLE_SCHEMA, '--data requires @signed.')
        if args.command == 'check':
            bundle = load_bundle(args.bundle, options=args, allow_hosts=args.allow_host)
            result = _summary(bundle)
        elif args.command == 'preview':
            result = preview_bundle(args.bundle, options=args, allow_hosts=args.allow_host)
        else:
            result = convert_bundle(args.bundle, args.output, options=args, allow_hosts=args.allow_host)
    except CheckBundleError as exc:
        print(f'{exc.code}: {exc}', file=sys.stderr)
        return 2
    except FileExistsError:
        print(f'{E_CHECK_BUNDLE_IO}: Output file already exists.', file=sys.stderr)
        return 2
    except OSError:
        print(f'{E_CHECK_BUNDLE_IO}: Cannot read bundle or create output file.', file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
