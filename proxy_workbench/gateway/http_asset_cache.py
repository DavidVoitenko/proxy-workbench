"""Opt-in RAM-only static HTTP asset cache with single-flight coalescing.

Designed exclusively for an explicitly opted-in, loopback-only local gateway
pinned to a single trusted upstream and an explicit allowlist of full ``http://``
origins. Disabled by default and never writes to disk.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
import contextlib
from dataclasses import dataclass, fields
from datetime import timezone
from email.utils import parsedate_to_datetime
import ipaddress
import math
import re
import threading
import time
from urllib.parse import unquote

from proxy_workbench.base import route_policy

MAX_HEAD = 64 * 1024
DEFAULT_MAX_OBJECT_BYTES = 512 * 1024
MAX_OBJECT_BYTES_LIMIT = 16 * 1024 * 1024
DEFAULT_MAX_ENTRIES = 256
MAX_ENTRIES_LIMIT = 4096
DEFAULT_MAX_TOTAL_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES_LIMIT = 128 * 1024 * 1024
DEFAULT_MAX_TTL_SECONDS = 3600
MAX_TTL_SECONDS_LIMIT = 86400
DEFAULT_MAX_WAITERS_PER_KEY = 32
MAX_WAITERS_PER_KEY_LIMIT = 256
DEFAULT_COALESCE_WAIT_TIMEOUT = 10.0
MAX_COALESCE_WAIT_TIMEOUT = 60.0
MAX_ORIGINS = 64
MAX_PATH_LENGTH = 2048
MAX_STORED_HEADER_BYTES = 4096

SUPPORTED_UPSTREAM_SCHEMES = frozenset(('http', 'https', 'socks4', 'socks4a', 'socks5', 'socks5h'))

ASSET_EXTENSION_FAMILY = {
    '.png': 'image',
    '.jpg': 'image',
    '.jpeg': 'image',
    '.jfif': 'image',
    '.gif': 'image',
    '.webp': 'image',
    '.avif': 'image',
    '.ico': 'image',
    '.bmp': 'image',
    '.svg': 'image',
    '.tif': 'image',
    '.tiff': 'image',
    '.apng': 'image',
    '.jxl': 'image',
    '.css': 'css',
    '.js': 'js',
    '.mjs': 'js',
    '.woff': 'font',
    '.woff2': 'font',
    '.ttf': 'font',
    '.otf': 'font',
    '.eot': 'font',
}

ASSET_MIME_FAMILY = {
    'image/png': 'image',
    'image/jpeg': 'image',
    'image/gif': 'image',
    'image/webp': 'image',
    'image/avif': 'image',
    'image/x-icon': 'image',
    'image/vnd.microsoft.icon': 'image',
    'image/bmp': 'image',
    'image/svg+xml': 'image',
    'image/tiff': 'image',
    'image/apng': 'image',
    'image/jxl': 'image',
    'text/css': 'css',
    'text/javascript': 'js',
    'application/javascript': 'js',
    'application/x-javascript': 'js',
    'font/woff': 'font',
    'font/woff2': 'font',
    'font/ttf': 'font',
    'font/otf': 'font',
    'application/font-woff': 'font',
    'application/font-woff2': 'font',
    'application/x-font-woff': 'font',
    'application/font-sfnt': 'font',
    'application/x-font-ttf': 'font',
    'application/x-font-truetype': 'font',
    'application/x-font-opentype': 'font',
    'application/vnd.ms-fontobject': 'font',
}

_CHARSET_CAPABLE_TYPES = frozenset((
    'text/css',
    'text/javascript',
    'application/javascript',
    'application/x-javascript',
    'image/svg+xml',
))

ALLOWED_REQUEST_HEADERS = frozenset((
    b'host',
    b'connection',
    b'proxy-connection',
    b'proxy-authorization',
    b'keep-alive',
    b'user-agent',
    b'accept',
    b'accept-encoding',
))

_HOP_RESPONSE_HEADERS = frozenset((b'connection', b'keep-alive', b'proxy-connection'))
_STORED_RESPONSE_HEADERS = frozenset((
    b'content-type',
    b'cache-control',
    b'date',
    b'expires',
    b'last-modified',
    b'etag',
    b'server',
    b'x-content-type-options',
))
ALLOWED_RESPONSE_HEADERS = _HOP_RESPONSE_HEADERS | _STORED_RESPONSE_HEADERS | frozenset((
    b'content-length',
    b'age',
    b'accept-ranges',
))

_COUNTRY_RE = re.compile(r'^[A-Za-z]{2}$')
_OWNER_ID_RE = re.compile(r'^[A-Za-z0-9._:-]{1,128}$')
_TOKEN_RE = re.compile(rb"^[!#$%&'*+.^_\x60|~0-9A-Za-z-]+$")
_STATUS_LINE_RE = re.compile(rb'^HTTP/1\.[01] 200(?: [^\x00-\x1f\x7f]*)?$')
_CONTROL_RE = re.compile(rb'[\x00-\x08\x0a-\x1f\x7f]')
_DIGITS_RE = re.compile(rb'^[0-9]{1,10}$')
_ETAG_RE = re.compile(rb'^(?:W/)?"[\x21\x23-\x7e]*"$')
_CHARSET_RE = re.compile(r'^[A-Za-z0-9!#$%&+\-^_`{}~]+$')
_HEX_RE = re.compile(r'^[0-9A-Fa-f]{2}$')


def _format_host_port(host, port):
    return f'[{host}]:{port}' if isinstance(host, ipaddress.IPv6Address) else f'{host}:{port}'


def _format_origin(host, port):
    host_text = f'[{host}]' if isinstance(host, ipaddress.IPv6Address) else str(host)
    return f'http://{host_text}' if port == 80 else f'http://{host_text}:{port}'


def normalize_http_origin(value):
    """Validate and canonicalize an explicit full ``http://`` origin."""
    if not isinstance(value, str) or not value.isascii():
        raise ValueError('origin must be an ASCII string')
    text = value.strip()
    if not text or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in text):
        raise ValueError('origin contains invalid whitespace or control characters')
    if not text[:7].lower() == 'http://':
        raise ValueError('only explicit http:// origins are allowed')
    authority = text[7:]
    if not authority or any(c in authority for c in '/?#\\@*'):
        raise ValueError('origin must not contain path, query, fragment, userinfo or wildcards')
    host, port = route_policy._authority(authority, 80)
    if isinstance(host, (ipaddress.IPv4Address, ipaddress.IPv6Address)) and host.is_unspecified:
        raise ValueError('origin host cannot be unspecified')
    return _format_origin(host, port)


def normalize_pinned_upstream(value):
    """Validate and canonicalize one trusted upstream proxy address."""
    if not isinstance(value, str) or not value.isascii():
        raise ValueError('pinned_upstream must be an ASCII string')
    text = value.strip()
    if not text or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in text):
        raise ValueError('pinned_upstream contains invalid characters')
    scheme, sep, authority = text.partition('://')
    scheme = scheme.lower()
    if not sep or scheme not in SUPPORTED_UPSTREAM_SCHEMES:
        raise ValueError('unsupported pinned_upstream scheme')
    if not authority or any(c in authority for c in '/?#\\@*'):
        raise ValueError('pinned_upstream must be scheme://host:port without userinfo or path')
    host, port = route_policy._authority(authority, 0)
    if isinstance(host, (ipaddress.IPv4Address, ipaddress.IPv6Address)) and host.is_unspecified:
        raise ValueError('pinned_upstream host cannot be unspecified')
    return f'{scheme}://{_format_host_port(host, port)}'


def _require_int(name, value, minimum, maximum):
    if type(value) is not int or not (minimum <= value <= maximum):
        raise ValueError(f'{name} must be an integer between {minimum} and {maximum}')
    return value


def _validate_identifier(name, value):
    if not isinstance(value, str):
        raise ValueError(f'{name} must be a string')
    if not value:
        return ''
    if not _OWNER_ID_RE.fullmatch(value):
        raise ValueError(f'{name} contains invalid characters')
    return value


@dataclass(frozen=True)
class HttpAssetCacheConfig:
    """Explicit opt-in configuration for :class:`HttpAssetCache`."""

    enabled: bool = False
    allowed_origins: tuple[str, ...] = ()
    pinned_upstream: str = ''
    exit_country: str = ''
    owner_id: str = ''
    owner_session: str = ''
    max_object_bytes: int = DEFAULT_MAX_OBJECT_BYTES
    max_entries: int = DEFAULT_MAX_ENTRIES
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES
    max_ttl_seconds: int = DEFAULT_MAX_TTL_SECONDS
    max_waiters_per_key: int = DEFAULT_MAX_WAITERS_PER_KEY
    coalesce_wait_timeout: float = DEFAULT_COALESCE_WAIT_TIMEOUT

    def __post_init__(self):
        if type(self.enabled) is not bool:
            raise ValueError('enabled must be a bool')
        max_obj = _require_int('max_object_bytes', self.max_object_bytes, 1, MAX_OBJECT_BYTES_LIMIT)
        max_entries = _require_int('max_entries', self.max_entries, 1, MAX_ENTRIES_LIMIT)
        max_total = _require_int('max_total_bytes', self.max_total_bytes, 1, MAX_TOTAL_BYTES_LIMIT)
        if max_obj > max_total:
            raise ValueError('max_object_bytes cannot exceed max_total_bytes')
        max_ttl = _require_int('max_ttl_seconds', self.max_ttl_seconds, 1, MAX_TTL_SECONDS_LIMIT)
        max_waiters = _require_int('max_waiters_per_key', self.max_waiters_per_key, 1, MAX_WAITERS_PER_KEY_LIMIT)
        if type(self.coalesce_wait_timeout) not in (int, float) or not math.isfinite(self.coalesce_wait_timeout):
            raise ValueError('coalesce_wait_timeout must be a finite number')
        wait_timeout = float(self.coalesce_wait_timeout)
        if not (0.0 < wait_timeout <= MAX_COALESCE_WAIT_TIMEOUT):
            raise ValueError('coalesce_wait_timeout out of range')

        if not isinstance(self.exit_country, str):
            raise ValueError('exit_country must be a string')
        country = self.exit_country.strip()
        if country:
            if not _COUNTRY_RE.fullmatch(country):
                raise ValueError('exit_country must be a 2-letter ISO code or empty')
            country = country.upper()

        owner_id = _validate_identifier('owner_id', self.owner_id)
        owner_session = _validate_identifier('owner_session', self.owner_session)

        raw_origins = self.allowed_origins
        if isinstance(raw_origins, (str, bytes)) or not hasattr(raw_origins, '__iter__'):
            raise ValueError('allowed_origins must be an iterable of http:// origins')
        origins = []
        seen = set()
        for item in raw_origins:
            canonical = normalize_http_origin(item)
            if canonical in seen:
                raise ValueError('duplicate origin in allowed_origins')
            seen.add(canonical)
            origins.append(canonical)
        if len(origins) > MAX_ORIGINS:
            raise ValueError('too many allowed_origins')
        origins_tuple = tuple(sorted(origins))

        upstream = ''
        if self.pinned_upstream:
            upstream = normalize_pinned_upstream(self.pinned_upstream)

        if self.enabled:
            if not origins_tuple:
                raise ValueError('enabled asset cache requires non-empty allowed_origins')
            if not upstream:
                raise ValueError('enabled asset cache requires pinned_upstream')

        object.__setattr__(self, 'allowed_origins', origins_tuple)
        object.__setattr__(self, 'pinned_upstream', upstream)
        object.__setattr__(self, 'exit_country', country)
        object.__setattr__(self, 'owner_id', owner_id)
        object.__setattr__(self, 'owner_session', owner_session)
        object.__setattr__(self, 'max_object_bytes', max_obj)
        object.__setattr__(self, 'max_entries', max_entries)
        object.__setattr__(self, 'max_total_bytes', max_total)
        object.__setattr__(self, 'max_ttl_seconds', max_ttl)
        object.__setattr__(self, 'max_waiters_per_key', max_waiters)
        object.__setattr__(self, 'coalesce_wait_timeout', wait_timeout)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict):
            raise ValueError('asset cache config must be a dict')
        allowed_keys = {field.name for field in fields(cls)}
        unknown = set(data) - allowed_keys
        if unknown:
            raise ValueError(f'unknown asset cache config keys: {", ".join(sorted(unknown))}')
        kwargs = dict(data)
        if 'allowed_origins' in kwargs and kwargs['allowed_origins'] is not None:
            if type(kwargs['allowed_origins']) not in (list, tuple):
                raise ValueError('allowed_origins must be a list or tuple')
            kwargs['allowed_origins'] = tuple(kwargs['allowed_origins'])
        return cls(**kwargs)

    def as_dict(self):
        return {
            'enabled': self.enabled,
            'allowed_origins': list(self.allowed_origins),
            'pinned_upstream': self.pinned_upstream,
            'exit_country': self.exit_country,
            'owner_id': self.owner_id,
            'owner_session': self.owner_session,
            'max_object_bytes': self.max_object_bytes,
            'max_entries': self.max_entries,
            'max_total_bytes': self.max_total_bytes,
            'max_ttl_seconds': self.max_ttl_seconds,
            'max_waiters_per_key': self.max_waiters_per_key,
            'coalesce_wait_timeout': self.coalesce_wait_timeout,
        }


@dataclass(frozen=True)
class ValidatedRequest:
    origin: str
    clean_path: str
    expected_family: str


@dataclass(frozen=True)
class ValidatedResponse:
    content_length: int
    stored_headers: bytes
    initial_age: float
    max_age_limit: int
    stored_at: float
    expires_at: float
    size_bytes: int


@dataclass
class _InFlight:
    key: tuple
    epoch: int
    future: asyncio.Future
    loop: asyncio.AbstractEventLoop
    waiters: int = 0
    done: bool = False


class CacheEntry:
    """Immutable cached static response stored purely in memory."""

    __slots__ = (
        'key', 'epoch', 'stored_headers', 'body', 'initial_age',
        'max_age_limit', 'stored_at', 'expires_at', 'size_bytes',
    )

    def __init__(self, key, epoch, meta: ValidatedResponse, body: bytes):
        self.key = key
        self.epoch = epoch
        self.stored_headers = meta.stored_headers
        self.body = body
        self.initial_age = meta.initial_age
        self.max_age_limit = meta.max_age_limit
        self.stored_at = meta.stored_at
        self.expires_at = meta.expires_at
        self.size_bytes = meta.size_bytes

    def is_fresh(self, now):
        if now >= self.expires_at:
            return False
        current_age = int(self.initial_age + max(0.0, now - self.stored_at))
        return current_age < self.max_age_limit

    def render(self, now):
        if not self.is_fresh(now):
            return None
        current_age = int(self.initial_age + max(0.0, now - self.stored_at))
        head = (
            b'HTTP/1.1 200 OK\r\n'
            + self.stored_headers
            + (
                f'Content-Length: {len(self.body)}\r\n'
                f'Age: {current_age}\r\n'
                f'Connection: close\r\n\r\n'
            ).encode('ascii')
        )
        return head + self.body


@dataclass(frozen=True)
class LookupResult:
    action: str  # 'hit', 'wait', 'leader', 'bypass', 'offline_miss'
    response: bytes | None = None
    inflight: _InFlight | None = None
    capture: CacheCapture | None = None


def _validate_clean_path(path):
    if not isinstance(path, str) or not path.startswith('/') or not (1 < len(path) <= MAX_PATH_LENGTH):
        return None
    for ch in path:
        code = ord(ch)
        if code < 0x21 or code > 0x7E or ch in '\\?#':
            return None
    idx = 0
    while (pos := path.find('%', idx)) != -1:
        digits = path[pos + 1:pos + 3]
        if not _HEX_RE.fullmatch(digits):
            return None
        hex_lower = digits.lower()
        if hex_lower in ('00', '2f', '5c'):
            return None
        idx = pos + 3
    decoded = unquote(path)
    for ch in decoded:
        code = ord(ch)
        if code < 0x21 or code > 0x7E or ch in '\\?#':
            return None
    raw_segments = path.split('/')[1:]
    dec_segments = decoded.split('/')[1:]
    if any(seg in ('.', '..') for seg in raw_segments) or any(seg in ('.', '..') for seg in dec_segments):
        return None
    last = raw_segments[-1]
    if not last:
        return None
    dot = last.rfind('.')
    if dot <= 0:
        return None
    ext = last[dot:].lower()
    family = ASSET_EXTENSION_FAMILY.get(ext)
    if family is None:
        return None
    return family


def _accepts_identity(value):
    text = value.decode('ascii', 'ignore').strip()
    if not text:
        return True
    identity_q = None
    star_q = None
    for item in text.split(','):
        part = item.strip()
        if not part:
            continue
        coding, *params = [seg.strip() for seg in part.split(';')]
        coding = coding.lower()
        q = 1.0
        for param in params:
            key, eq, val = param.partition('=')
            if eq and key.strip().lower() == 'q':
                try:
                    q = float(val.strip())
                except ValueError:
                    return False
                if not math.isfinite(q) or q < 0.0 or q > 1.0:
                    return False
        if coding == 'identity':
            identity_q = q
        elif coding == '*':
            star_q = q
    if identity_q is not None:
        return identity_q > 0.0
    if star_q is not None and star_q == 0.0:
        return False
    return True


def _valid_connection_tokens(value):
    tokens = [tok.strip().lower() for tok in value.split(b',') if tok.strip()]
    return bool(tokens) and all(tok in (b'close', b'keep-alive') for tok in tokens)


def _parse_http_date(value):
    try:
        text = value.decode('ascii')
        dt = parsedate_to_datetime(text)
    except (UnicodeDecodeError, ValueError, TypeError, IndexError):
        return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def _parse_content_type(value, expected_family):
    try:
        text = value.decode('ascii')
    except UnicodeDecodeError:
        return None
    base, sep, rest = text.partition(';')
    media_type = base.strip().lower()
    if ASSET_MIME_FAMILY.get(media_type) != expected_family:
        return None
    if not sep:
        return media_type
    param = rest.strip()
    if not param or ';' in param or media_type not in _CHARSET_CAPABLE_TYPES:
        return None
    pname, peq, pval = param.partition('=')
    if not peq or pname.strip().lower() != 'charset':
        return None
    pval = pval.strip()
    if len(pval) >= 2 and pval.startswith('"') and pval.endswith('"'):
        pval = pval[1:-1]
    if not pval or not _CHARSET_RE.fullmatch(pval):
        return None
    return media_type


def _parse_cache_control(values):
    has_public = False
    max_age = None
    directives_seen = 0
    for raw in values:
        try:
            text = raw.decode('ascii')
        except UnicodeDecodeError:
            return None
        for part in text.split(','):
            token = part.strip()
            if not token:
                return None
            directives_seen += 1
            name, eq, arg = token.partition('=')
            lname = name.strip().lower()
            if not eq:
                if lname == 'public':
                    has_public = True
                elif lname == 'immutable':
                    continue
                else:
                    return None
            else:
                if lname != 'max-age':
                    return None
                arg = arg.strip()
                if not arg.isdigit() or len(arg) > 10:
                    return None
                parsed = int(arg)
                if parsed <= 0 or (max_age is not None and max_age != parsed):
                    return None
                max_age = parsed
    if not directives_seen or not has_public or max_age is None or max_age <= 0:
        return None
    return max_age


class CacheCapture:
    """Streams and validates the leader response in memory before committing."""

    def __init__(self, cache, key, epoch, expected_family, inflight):
        self._cache = cache
        self._key = key
        self._epoch = epoch
        self._expected_family = expected_family
        self._inflight = inflight
        self._request_time = None
        self._meta: ValidatedResponse | None = None
        self._buffer = bytearray()
        self._finished = False

    def mark_request_sent(self):
        if self._request_time is None:
            self._request_time = self._cache._clock()

    def inspect_head(self, status, head, proxy):
        if self._finished:
            return False
        if self._cache.replay_only:
            self.abort()
            return False
        if proxy != self._cache.config.pinned_upstream:
            self.abort()
            return False
        response_time = self._cache._clock()
        request_time = response_time if self._request_time is None else self._request_time
        meta = self._cache.validate_response_head(
            status, head, self._expected_family, request_time=request_time, response_time=response_time,
        )
        if meta is None:
            self._cache._record_rejected_response()
            self.abort()
            return False
        self._meta = meta
        return True

    def feed(self, chunk):
        if self._finished or self._meta is None:
            return
        if self._cache.replay_only:
            self.abort()
            return
        if not chunk:
            return
        if len(self._buffer) + len(chunk) > self._meta.content_length:
            self._cache._record_rejected_response()
            self.abort()
            return
        self._buffer.extend(chunk)

    def finish(self, stamp_getter):
        if self._finished or self._meta is None:
            self.abort()
            return False
        if len(self._buffer) != self._meta.content_length:
            self._cache._record_rejected_response()
            self.abort()
            return False
        context = stamp_getter()
        if context is None or context[0] != self._key[2]:
            self.abort()
            return False
        body = bytes(self._buffer)
        self._buffer.clear()
        self._finished = True
        return self._cache._commit(self._key, self._epoch, self._meta, body, self._inflight, context[1])

    def abort(self):
        if self._finished:
            return
        self._finished = True
        self._meta = None
        self._buffer.clear()
        self._cache._abort_inflight(self._key, self._inflight)


class HttpAssetCache:
    """RAM-only static HTTP asset cache with conservative checks and coalescing."""

    def __init__(
        self,
        config=None,
        *,
        enabled=None,
        allowed_origins=None,
        pinned_upstream=None,
        exit_country=None,
        owner_id=None,
        owner_session=None,
        max_object_bytes=None,
        max_entries=None,
        max_total_bytes=None,
        max_ttl_seconds=None,
        max_waiters_per_key=None,
        coalesce_wait_timeout=None,
        clock=None,
        wall_clock=None,
        policy_version=None,
        admission_check=None,
    ):
        if config is None:
            base = {}
        elif isinstance(config, HttpAssetCacheConfig):
            base = config.as_dict()
        elif isinstance(config, dict):
            base = HttpAssetCacheConfig.from_dict(config).as_dict()
        else:
            raise TypeError('config must be HttpAssetCacheConfig, dict, or None')

        overrides = {
            'enabled': enabled,
            'allowed_origins': tuple(allowed_origins) if allowed_origins is not None else None,
            'pinned_upstream': pinned_upstream,
            'exit_country': exit_country,
            'owner_id': owner_id,
            'owner_session': owner_session,
            'max_object_bytes': max_object_bytes,
            'max_entries': max_entries,
            'max_total_bytes': max_total_bytes,
            'max_ttl_seconds': max_ttl_seconds,
            'max_waiters_per_key': max_waiters_per_key,
            'coalesce_wait_timeout': coalesce_wait_timeout,
        }
        for key, value in overrides.items():
            if value is not None:
                base[key] = value
        self.config = HttpAssetCacheConfig(**base) if base else HttpAssetCacheConfig()
        self._allowed_origins_set = frozenset(self.config.allowed_origins)
        self._clock = clock or time.monotonic
        self._wall_clock = wall_clock or time.time
        self._policy_version = policy_version
        self._admission_check = admission_check

        self._lock = threading.RLock()
        self._entries: OrderedDict[tuple, CacheEntry] = OrderedDict()
        self._inflight: dict[tuple, _InFlight] = {}
        self._total_bytes = 0
        self._policy_epoch = 1
        self._last_policy_stamp = None
        self._has_policy_stamp = False
        self._replay_only = False
        self._stats = {
            'hits': 0,
            'misses': 0,
            'coalesced_hits': 0,
            'bypasses': 0,
            'offline_misses': 0,
            'evictions': 0,
            'expirations': 0,
            'invalidations': 0,
            'rejected_responses': 0,
        }

    @property
    def enabled(self):
        return self.config.enabled

    @property
    def replay_only(self) -> bool:
        with self._lock:
            return self._replay_only

    def enter_replay(self) -> bool:
        """Irreversibly switch an enabled cache with live entries to replay-only mode."""
        with self._lock:
            if not self.config.enabled or self._replay_only or self._inflight:
                return False
            # A committed entry always carries its original policy stamp.
            # Reuse the lookup check for revocation and version changes.
            if not self._has_policy_stamp or not self._sync_policy_locked(self._last_policy_stamp[0]):
                return False
            now = self._clock()
            has_live = False
            for key, entry in list(self._entries.items()):
                if entry.epoch != self._policy_epoch:
                    self._remove_entry_locked(key, reason='evicted')
                elif not entry.is_fresh(now):
                    self._remove_entry_locked(key, reason='expired')
                else:
                    has_live = True
            if not has_live:
                return False
            self._replay_only = True
            return True

    def _resolve_inflight(self, inflight, value):
        if inflight.done:
            return
        inflight.done = True

        def _finish():
            if not inflight.future.done():
                inflight.future.set_result(value)

        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is inflight.loop:
            _finish()
        elif not inflight.loop.is_closed():
            with contextlib.suppress(RuntimeError):
                inflight.loop.call_soon_threadsafe(_finish)

    def _clear_locked(self, *, count_invalidation=False):
        had_state = bool(self._entries or self._inflight)
        self._entries.clear()
        self._total_bytes = 0
        self._policy_epoch += 1
        for inflight in list(self._inflight.values()):
            self._resolve_inflight(inflight, None)
        self._inflight.clear()
        if count_invalidation and had_state:
            self._stats['invalidations'] += 1
        return had_state

    def invalidate(self):
        """Drop all cached entries and abort active coalescing across threads."""
        with self._lock:
            self._has_policy_stamp = False
            self._last_policy_stamp = None
            return self._clear_locked(count_invalidation=True)

    def clear(self):
        """Clear all RAM cache state without preserving policy stamps."""
        with self._lock:
            self._has_policy_stamp = False
            self._last_policy_stamp = None
            self._clear_locked(count_invalidation=False)

    def _admission_and_stamp_locked(self, policy_stamp):
        if self._admission_check is not None:
            try:
                if not self._admission_check():
                    return False, None
            except Exception:
                return False, None
        extra_version = None
        if self._policy_version is not None:
            try:
                extra_version = self._policy_version()
            except Exception:
                return False, None
        return True, (policy_stamp, extra_version)

    def _sync_policy_locked(self, policy_stamp):
        admitted, combined_stamp = self._admission_and_stamp_locked(policy_stamp)
        if not admitted:
            self._has_policy_stamp = False
            self._last_policy_stamp = None
            self._clear_locked(count_invalidation=True)
            return False
        if self._has_policy_stamp and combined_stamp != self._last_policy_stamp:
            self._clear_locked(count_invalidation=True)
        self._last_policy_stamp = combined_stamp
        self._has_policy_stamp = True
        return True

    def validate_request(self, method, url, authority, path, host, port, version, body_size, fields):
        """Return :class:`ValidatedRequest` if strictly cacheable, else ``None``."""
        if not self.config.enabled:
            return None
        if method != b'GET' or path is None or body_size != 0:
            return None
        if version not in (b'HTTP/1.0', b'HTTP/1.1'):
            return None
        if not isinstance(url, str) or not url[:7].lower() == 'http://':
            return None
        if '?' in url or '#' in url or '\\' in url or '@' in authority:
            return None
        try:
            target_host = route_policy.http_target(authority, fields, host, port, 80)
        except ValueError:
            return None
        origin = _format_origin(target_host, port)
        if origin not in self._allowed_origins_set:
            return None

        expected_family = _validate_clean_path(path)
        if expected_family is None:
            return None

        host_count = 0
        proxy_auth_count = 0
        for name, line in fields:
            if name not in ALLOWED_REQUEST_HEADERS:
                return None
            value = line.partition(b':')[2].strip(b' \t')
            if name == b'host':
                host_count += 1
                if host_count > 1:
                    return None
            elif name == b'proxy-authorization':
                proxy_auth_count += 1
                if proxy_auth_count > 1:
                    return None
            elif name in (b'connection', b'proxy-connection'):
                if not _valid_connection_tokens(value):
                    return None
            elif name == b'accept-encoding':
                if not _accepts_identity(value):
                    return None

        if host_count != 1:
            return None
        return ValidatedRequest(origin=origin, clean_path=path, expected_family=expected_family)

    def validate_response_head(self, status, head, expected_family, *, request_time, response_time):
        """Validate response status, headers, lengths, and RFC 9111 freshness."""
        if status != 200 or not isinstance(head, bytes) or not head.endswith(b'\r\n\r\n') or len(head) > MAX_HEAD:
            return None
        raw_lines = head[:-4].split(b'\r\n')
        if not raw_lines or not _STATUS_LINE_RE.fullmatch(raw_lines[0]):
            return None

        by_name: dict[bytes, list[tuple[bytes, bytes]]] = {}
        for line in raw_lines[1:]:
            if not line or line[:1] in (b' ', b'\t'):
                return None
            name, sep, value = line.partition(b':')
            if not sep or not _TOKEN_RE.fullmatch(name) or _CONTROL_RE.search(value):
                return None
            lname = name.lower()
            if lname not in ALLOWED_RESPONSE_HEADERS:
                return None
            by_name.setdefault(lname, []).append((name, value.strip(b' \t')))

        for required in (b'content-length', b'content-type'):
            if len(by_name.get(required, ())) != 1:
                return None
        if not by_name.get(b'cache-control'):
            return None
        for single in (b'age', b'date', b'expires', b'last-modified', b'etag',
                       b'accept-ranges', b'server', b'x-content-type-options'):
            if len(by_name.get(single, ())) > 1:
                return None

        for hop in _HOP_RESPONSE_HEADERS:
            for _, val in by_name.get(hop, ()):
                if hop in (b'connection', b'proxy-connection') and not _valid_connection_tokens(val):
                    return None

        cl_val = by_name[b'content-length'][0][1]
        if not _DIGITS_RE.fullmatch(cl_val):
            return None
        content_length = int(cl_val)
        if content_length > self.config.max_object_bytes:
            return None

        ct_val = by_name[b'content-type'][0][1]
        if _parse_content_type(ct_val, expected_family) is None:
            return None

        cc_values = [val for _, val in by_name[b'cache-control']]
        max_age = _parse_cache_control(cc_values)
        if max_age is None:
            return None

        age_value = 0
        if b'age' in by_name:
            age_raw = by_name[b'age'][0][1]
            if not _DIGITS_RE.fullmatch(age_raw):
                return None
            age_value = int(age_raw)

        wall_now = self._wall_clock()
        date_ts = None
        if b'date' in by_name:
            date_ts = _parse_http_date(by_name[b'date'][0][1])
            if date_ts is None:
                return None

        if b'last-modified' in by_name:
            if _parse_http_date(by_name[b'last-modified'][0][1]) is None:
                return None

        if b'expires' in by_name:
            expires_ts = _parse_http_date(by_name[b'expires'][0][1])
            if expires_ts is None:
                return None
            reference_wall = date_ts if date_ts is not None else wall_now
            if expires_ts <= reference_wall:
                return None

        if b'etag' in by_name:
            if not _ETAG_RE.fullmatch(by_name[b'etag'][0][1]):
                return None

        if b'x-content-type-options' in by_name:
            if by_name[b'x-content-type-options'][0][1].lower() != b'nosniff':
                return None

        if b'accept-ranges' in by_name:
            if by_name[b'accept-ranges'][0][1].lower() not in (b'bytes', b'none'):
                return None

        if b'server' in by_name and len(by_name[b'server'][0][1]) > 256:
            return None

        response_delay = max(0.0, response_time - request_time)
        corrected_age = float(age_value) + response_delay
        apparent_age = max(0.0, wall_now - date_ts) if date_ts is not None else 0.0
        initial_age = max(apparent_age, corrected_age)
        max_age_limit = min(max_age, self.config.max_ttl_seconds)
        remaining_ttl = float(max_age_limit) - initial_age
        if remaining_ttl <= 0.0 or int(initial_age) >= max_age_limit:
            return None

        stored_lines = []
        for header_name in (
            b'content-type', b'cache-control', b'date', b'expires',
            b'last-modified', b'etag', b'server', b'x-content-type-options',
        ):
            for orig_name, val in by_name.get(header_name, ()):
                stored_lines.append(orig_name + b': ' + val + b'\r\n')
        stored_headers = b''.join(stored_lines)
        if len(stored_headers) > MAX_STORED_HEADER_BYTES:
            return None
        size_bytes = len(stored_headers) + content_length
        if size_bytes > self.config.max_object_bytes:
            return None

        return ValidatedResponse(
            content_length=content_length,
            stored_headers=stored_headers,
            initial_age=initial_age,
            max_age_limit=max_age_limit,
            stored_at=response_time,
            expires_at=response_time + remaining_ttl,
            size_bytes=size_bytes,
        )

    def _remove_entry_locked(self, key, *, reason):
        entry = self._entries.pop(key, None)
        if entry is None:
            return
        self._total_bytes = max(0, self._total_bytes - entry.size_bytes)
        if reason == 'expired':
            self._stats['expirations'] += 1
        elif reason == 'evicted':
            self._stats['evictions'] += 1

    def begin_lookup(
        self,
        *,
        method,
        url,
        authority,
        path,
        host,
        port,
        version,
        body_size,
        fields,
        scope_key,
        policy_stamp,
    ):
        """Look up a fresh entry, join an in-flight leader, or become leader."""
        if not self.config.enabled:
            return LookupResult('bypass')
        validated = self.validate_request(method, url, authority, path, host, port, version, body_size, fields)
        if validated is None:
            with self._lock:
                if self._replay_only:
                    self._stats['offline_misses'] += 1
                    return LookupResult('offline_miss')
                self._stats['bypasses'] += 1
            return LookupResult('bypass')

        key = (validated.origin, validated.clean_path, scope_key)
        with self._lock:
            if not self._sync_policy_locked(policy_stamp):
                if self._replay_only:
                    self._stats['offline_misses'] += 1
                    return LookupResult('offline_miss')
                self._stats['bypasses'] += 1
                return LookupResult('bypass')

            now = self._clock()
            entry = self._entries.get(key)
            if entry is not None:
                if entry.epoch != self._policy_epoch:
                    self._remove_entry_locked(key, reason='evicted')
                else:
                    rendered = entry.render(now)
                    if rendered is not None:
                        self._entries.move_to_end(key)
                        self._stats['hits'] += 1
                        return LookupResult('hit', response=rendered)
                    self._remove_entry_locked(key, reason='expired')

            if self._replay_only:
                self._stats['offline_misses'] += 1
                return LookupResult('offline_miss')

            inflight = self._inflight.get(key)
            if inflight is not None and not inflight.done and inflight.epoch == self._policy_epoch:
                if inflight.waiters >= self.config.max_waiters_per_key:
                    self._stats['bypasses'] += 1
                    return LookupResult('bypass')
                inflight.waiters += 1
                return LookupResult('wait', inflight=inflight)

            loop = asyncio.get_running_loop()
            inflight = _InFlight(
                key=key,
                epoch=self._policy_epoch,
                future=loop.create_future(),
                loop=loop,
            )
            self._inflight[key] = inflight
            self._stats['misses'] += 1
            capture = CacheCapture(self, key, self._policy_epoch, validated.expected_family, inflight)
            return LookupResult('leader', capture=capture)

    async def wait_for_inflight(self, inflight: _InFlight):
        """Wait boundedly for the leader without letting follower timeout cancel it."""
        try:
            return await asyncio.wait_for(
                asyncio.shield(inflight.future),
                timeout=self.config.coalesce_wait_timeout,
            )
        except asyncio.TimeoutError:
            return None
        finally:
            with self._lock:
                if inflight.waiters > 0:
                    inflight.waiters -= 1

    def render_coalesced_hit(self, entry: CacheEntry, scope_key, policy_stamp):
        """Re-check admission and policy before serving a coalesced result."""
        if entry is None or entry.key[2] != scope_key:
            return None
        with self._lock:
            if not self._sync_policy_locked(policy_stamp):
                return None
            if entry.epoch != self._policy_epoch:
                return None
            rendered = entry.render(self._clock())
            if rendered is None:
                return None
            self._stats['coalesced_hits'] += 1
            return rendered

    def _record_rejected_response(self):
        with self._lock:
            self._stats['rejected_responses'] += 1

    def _abort_inflight(self, key, inflight):
        with self._lock:
            if self._inflight.get(key) is inflight:
                self._inflight.pop(key, None)
            self._resolve_inflight(inflight, None)

    def _commit(self, key, epoch, meta: ValidatedResponse, body: bytes, inflight: _InFlight, policy_stamp):
        entry_to_publish = None
        with self._lock:
            try:
                if self._replay_only:
                    return False
                if not self._sync_policy_locked(policy_stamp) or epoch != self._policy_epoch:
                    return False
                now = self._clock()
                entry = CacheEntry(key, epoch, meta, body)
                if not entry.is_fresh(now):
                    return False

                if key in self._entries:
                    self._remove_entry_locked(key, reason='replaced')

                # Evict expired entries first, then LRU entries until count and RAM limits hold.
                for existing_key, existing_entry in list(self._entries.items()):
                    if not existing_entry.is_fresh(now):
                        self._remove_entry_locked(existing_key, reason='expired')
                while self._entries and (
                    len(self._entries) >= self.config.max_entries
                    or self._total_bytes + entry.size_bytes > self.config.max_total_bytes
                ):
                    oldest_key = next(iter(self._entries))
                    self._remove_entry_locked(oldest_key, reason='evicted')

                if entry.size_bytes > self.config.max_total_bytes:
                    return False

                self._entries[key] = entry
                self._total_bytes += entry.size_bytes
                entry_to_publish = entry
                return True
            finally:
                if self._inflight.get(key) is inflight:
                    self._inflight.pop(key, None)
                self._resolve_inflight(inflight, entry_to_publish)

    def snapshot(self):
        """Return aggregate, privacy-safe counters and bounds (never URLs or keys)."""
        with self._lock:
            return {
                'enabled': self.config.enabled,
                'replay_only': self._replay_only,
                'entries': len(self._entries),
                'bytes': self._total_bytes,
                'max_entries': self.config.max_entries,
                'max_total_bytes': self.config.max_total_bytes,
                'max_object_bytes': self.config.max_object_bytes,
                'max_ttl_seconds': self.config.max_ttl_seconds,
                'inflight': len(self._inflight),
                **self._stats,
            }
