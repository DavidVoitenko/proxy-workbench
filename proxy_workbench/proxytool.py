#!/usr/bin/env python3
"""Independent public proxy collector and resumable service benchmark."""
from __future__ import annotations

import argparse
import asyncio
import contextlib
from contextlib import asynccontextmanager
import csv
import errno
from functools import lru_cache
from itertools import islice
import hashlib
import heapq
import ipaddress
import json
import math
import os
from pathlib import Path
import random
import re
import shutil as shutil  # Re-exported for callers patching proxytool.shutil.copyfile.
import socket
import sqlite3
import ssl as ssl  # Backward-compatible module attribute.
import stat
import statistics
import sys
import tempfile
import time
import zlib
from urllib.parse import urlsplit, urlunsplit, urljoin, parse_qsl, urlencode

import httpx

from .branding import DEFAULT_REQUEST_PROFILE, PRODUCT_NAME, PRODUCT_VERSION, REQUEST_PROFILES, merge_headers, profile_digest, validate_profile
from .reputation import Denylist, local_denial, make_policy, result_allowed, screen_proxy, verdict_blocks
from .maintenance import clear_runtime, exclusive_lock
from . import anonymity
from . import cli_messages
from . import core
from . import db as schema
from . import diagnostics
from . import export_files
# Preserve the original import paths for CLI, API and desktop readers.
from .export_files import EXPORT_GENERATION_RETENTION, export_file, export_manifest
from .export_files import (_restore_bytes as _restore_bytes, current_generation_name as current_generation_name,
                           prune_export_generations as prune_export_generations)
from . import geoip
from . import http_outcomes
from . import socks4
from . import tls
from . import formats
from .i18n import tr, utf8_output
from . import paths
from .pipeline import AdaptiveConcurrency, MeasurementDeferred, PipelineControl

# ``exportsvc`` imports a handful of constants from this module, so it is
# imported where it is used instead of here.  One contract, one implementation:
# the export path below calls the snapshot service rather than writing its own
# generation directory a second time.

ROOT = paths.PACKAGE
TLS = tls.default_context()
# How long a run waits for the data folder lock held by a short background task.
DATA_LOCK_WAIT_S = 10.0
SCHEMES = {'http', 'https', 'socks4', 'socks5', 'socks5h'}
SAFE_TARGET_HEADERS = {'accept', 'accept-encoding', 'accept-language', 'cache-control', 'pragma', 'user-agent', 'x-client-version', 'x-request-id'}

# Source fetching is deliberately bounded before a response is handed to a parser.
# These defaults are finite so a public list cannot consume unbounded memory or CPU.
DEFAULT_SOURCE_MAX_BYTES = 32 * 1024 * 1024
PREVIEW_MAX_BYTES = DEFAULT_SOURCE_MAX_BYTES
DEFAULT_SOURCE_MAX_LINE_BYTES = 64 * 1024
DEFAULT_SOURCE_MAX_CANDIDATES = 500_000
PREVIEW_MAX_CANDIDATES = 200_000
#: What a *check* spends.  ``PREVIEW_MAX_CANDIDATES`` is the bound a caller of
#: :func:`preview_collect` gets; an interactive check wants to answer "is this
#: list readable and what is in it", and reading 200 000 rows of a 3 MB public
#: list to answer that keeps the page waiting for a minute.  The check stops
#: here and reports the truncation as a fact about the check.
PREVIEW_CHECK_CANDIDATES = 5_000
DEFAULT_SOURCE_MAX_REDIRECTS = 5
#: Pages one fetch of a paginated source will walk.  A provider that keeps
#: returning full pages must not be able to hold a collection open forever.
DEFAULT_SOURCE_PAGES = 200
MAX_SOURCE_BYTES = 512 * 1024 * 1024
MAX_SOURCE_LINE_BYTES = 16 * 1024 * 1024
MAX_SOURCE_CANDIDATES = 10_000_000
MAX_SOURCE_REDIRECTS = 20
MAX_SOURCE_PAGES = 5_000
#: Addresses ``collect`` buffers before one set-based write and commit.
COLLECT_WRITE_BATCH = 10_000
#: Local rows retained while resolving an item limit. Independent of commits.
LOCAL_ITEM_WINDOW = 256
# Coalesce repeated addresses across lookahead windows in the same transaction.
LOCAL_WRITE_WINDOW = 1024
# Only successful, short, credential-free parses live in this per-import cache.
LOCAL_PARSE_CACHE = 4096
SOURCE_REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
SOURCE_METADATA_HOSTS = frozenset({
    'metadata', 'metadata.google.internal', 'metadata.goog', 'metadata.azure.internal',
    'metadata.azure.com', 'metadata.oraclecloud.com', 'metadata.tencentyun.com',
    'metadata.hetzner.cloud', 'metadata.platformequinix.com', 'metadata.packet.net',
    'instance-data', 'instance-data.ec2.internal', 'host.docker.internal',
    'kubernetes.default.svc', '169.254.169.254', '168.63.129.16',
    '169.254.0.23', '169.254.42.42', '169.254.170.2', '100.100.100.200',
    '147.75.207.207',
})


class SourceFetchError(ValueError):
    """A source error that can be recorded without exposing response contents."""

    def __init__(self, code, *, retryable=False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class PinnedSourceTransport(httpx.AsyncBaseTransport):
    """Resolve once, then connect to the validated IP while preserving Host/SNI."""

    def __init__(self, address, hostname):
        self.address = address
        self.hostname = hostname
        self.transport = httpx.AsyncHTTPTransport(verify=TLS)

    async def handle_async_request(self, request):
        # httpx keys headers in lower case; dropping every Host variant avoids sending two.
        headers = {key: value for key, value in request.headers.items() if key.lower() != 'host'}
        host_header = f'[{self.hostname}]' if ':' in self.hostname else self.hostname
        port = request.url.port
        if port and port != (443 if request.url.scheme == 'https' else 80):
            host_header += f':{port}'
        headers['Host'] = host_header
        url = request.url.copy_with(host=self.address)
        extensions = dict(request.extensions)
        if request.url.scheme == 'https':
            extensions['sni_hostname'] = self.hostname
        pinned = httpx.Request(request.method, url, headers=headers, stream=request.stream, extensions=extensions)
        return await self.transport.handle_async_request(pinned)

    async def aclose(self):
        await self.transport.aclose()


def _source_ip_literal(value):
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        try:
            return ipaddress.ip_address(socket.inet_aton(value))
        except (OSError, TypeError, ValueError, OverflowError):
            return None


def _parse_source_url(value):
    """Parse and syntactically validate an HTTP(S) source URL."""
    if not isinstance(value, str):
        raise ValueError('нужен HTTP/HTTPS URL')
    raw = value.strip()
    if not raw or '\\' in raw or any(ord(char) < 0x20 or ord(char) == 0x7f or char.isspace() for char in raw):
        raise ValueError('некорректный URL')
    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        port = parsed.port
        username = parsed.username
        password = parsed.password
    except (TypeError, ValueError):
        raise ValueError('некорректный URL или порт') from None
    if parsed.scheme not in ('http', 'https') or not hostname or username is not None or password is not None:
        raise ValueError('нужен HTTP/HTTPS URL без логина и пароля')
    if '#' in raw or parsed.fragment:
        raise ValueError('fragment в URL источника запрещен')

    # urlsplit accepts an empty explicit port (for example ``host:``); reject it
    # instead of silently treating it as the scheme default.
    authority = parsed.netloc.rsplit('@', 1)[-1]
    if authority.startswith('['):
        closing = authority.find(']')
        suffix = authority[closing + 1:] if closing >= 0 else ''
        if closing < 0 or suffix == ':' or (suffix and not suffix.startswith(':')):
            raise ValueError('некорректный порт')
    elif authority.count(':') == 1 and authority.endswith(':'):
        raise ValueError('некорректный порт')

    if hostname.startswith('.') or '..' in hostname:
        raise ValueError('некорректный hostname')
    host = hostname[:-1].lower() if hostname.endswith('.') else hostname.lower()
    if not host or '%' in host:
        raise ValueError('некорректный hostname')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if any(char in host for char in '[]:'):
            raise ValueError('некорректный hostname') from None
        try:
            host = host.encode('idna').decode('ascii').lower()
        except (UnicodeError, ValueError):
            raise ValueError('некорректный hostname') from None
    if not host or len(host) > 253:
        raise ValueError('слишком длинный hostname')
    effective_port = port if port is not None else (443 if parsed.scheme == 'https' else 80)
    if not 1 <= effective_port <= 65535:
        raise ValueError('некорректный порт')
    return parsed, host, effective_port


def _is_blocked_source_ip(value):
    try:
        address = ipaddress.ip_address(str(value).split('%', 1)[0])
    except (TypeError, ValueError):
        return True
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return (address.is_loopback or address.is_private or address.is_link_local
            or address.is_reserved or address.is_unspecified or address.is_multicast
            or getattr(address, 'is_site_local', False) or not address.is_global)


def _is_blocked_source_hostname(host):
    host = host.rstrip('.').lower()
    return (host in SOURCE_METADATA_HOSTS or host == 'localhost' or host.endswith('.localhost')
            or host.endswith(('.local', '.internal', '.lan', '.home.arpa')))


async def _validate_source_destination(value, allow_private=False):
    """Validate a source URL and all addresses returned for its hostname."""
    try:
        parsed, host, port = _parse_source_url(value)
    except ValueError as exc:
        raise SourceFetchError('SOURCE_URL_INVALID') from exc
    if allow_private:
        return parsed, host, port, None
    if _is_blocked_source_hostname(host):
        raise SourceFetchError('SOURCE_PRIVATE_DESTINATION')
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        alternate = _source_ip_literal(host)
        if alternate is not None:
            # Do not let alternate numeric IPv4 spellings diverge between the
            # validator and httpx/libc URL parsers.
            if _is_blocked_source_ip(alternate):
                raise SourceFetchError('SOURCE_PRIVATE_DESTINATION')
            raise SourceFetchError('SOURCE_URL_INVALID')
        address = None
    if address is not None:
        if _is_blocked_source_ip(address):
            raise SourceFetchError('SOURCE_PRIVATE_DESTINATION')
        return parsed, host, port, str(address)
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError) as exc:
        raise SourceFetchError('SOURCE_DNS_ERROR', retryable=True) from exc
    addresses = [entry[4][0] for entry in infos if entry[4]]
    if not addresses or any(_is_blocked_source_ip(address) for address in addresses):
        raise SourceFetchError('SOURCE_PRIVATE_DESTINATION' if addresses else 'SOURCE_DNS_ERROR', retryable=not addresses)
    return parsed, host, port, str(addresses[0])


@asynccontextmanager
async def _source_stream(client, url, allow_private=False, headers=None):
    _, hostname, _, address = await _validate_source_destination(url, allow_private)
    # ``If-None-Match``/``If-Modified-Since`` are how a 304 happens at all, so
    # the conditional headers travel with the very first request of a source
    # whose validators were stored by the previous fetch.
    request_headers = dict(headers or {})
    if address is None:
        async with client.stream('GET', url, headers=request_headers) as response:
            yield response
        return
    transport = PinnedSourceTransport(address, hostname)
    pinned_client = httpx.AsyncClient(transport=transport, trust_env=False, verify=TLS,
                                      follow_redirects=False, timeout=15)
    try:
        async with pinned_client.stream('GET', url, headers=request_headers) as response:
            yield response
    finally:
        await pinned_client.aclose()


def _source_limit(value, name, *, minimum=1, maximum=None):
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f'{name}: ожидается целое число от {minimum} до {maximum or "∞"}')
    return value


def _declared_response_length(response):
    try:
        value = response.headers.get('content-length')
    except AttributeError:
        return None
    if value is None:
        return None
    try:
        length = int(value)
    except (TypeError, ValueError):
        return None
    return length if length >= 0 else None


COLLECT_BUDGET_ERRORS = frozenset(('SOURCE_REQUEST_BUDGET', 'SOURCE_ITEM_BUDGET', 'SOURCE_BYTE_BUDGET'))
#: One source's own limits: the origin answered, the answer did not fit.
SOURCE_LIMIT_ERRORS = frozenset(('SOURCE_TOO_LARGE', 'SOURCE_LINE_TOO_LARGE', 'SOURCE_CANDIDATE_LIMIT',
                                 'SOURCE_RECORD_LIMIT', 'SOURCE_PAGE_LIMIT', 'SOURCE_TRUNCATED'))


def _collection_budget_error(budget, code):
    if code not in budget['exhausted']:
        budget['exhausted'].append(code)
    raise SourceFetchError(code)


def _collection_body_budget(budget, size, *, declared=False):
    """Bound decoded source payload across every response in a collection."""
    if budget is None:
        return
    maximum = budget['max_bytes']
    if maximum is not None and size > maximum - budget['bytes']:
        if not declared:
            budget['bytes'] = maximum
        _collection_budget_error(budget, 'SOURCE_BYTE_BUDGET')
    if not declared:
        budget['bytes'] += size


async def _read_bounded_body(response, budget, max_bytes, *, keep_prefix=False, collection_budget=None):
    """Read a body within budget.

    ``keep_prefix`` is the check's mode: past the budget it returns what it read
    and the caller reports ``SOURCE_TRUNCATED`` as a fact about the check.  A
    real collection passes ``keep_prefix=False`` and refuses the whole body, so
    a public list cannot be walked into memory.  The prefix of a JSON array is
    not valid JSON, so the difference is what keeps a truncated check from being
    reported as "this source's format cannot be read".
    """
    remaining = max_bytes - budget['used']
    declared = _declared_response_length(response)
    if declared is not None:
        _collection_body_budget(collection_budget, declared, declared=True)
    truncated = False
    # ``Content-Length`` already says the body is past the bound, so the read
    # stops as soon as the bound is reached -- but not before: the flag is set
    # here and the loop below only stops once it has actually filled up.
    full = False
    if declared is not None and declared > remaining:
        if not keep_prefix:
            raise SourceFetchError('SOURCE_TOO_LARGE')
        truncated = True
        full = True
    body = bytearray()
    try:
        async for chunk in response.aiter_bytes():
            _collection_body_budget(collection_budget, len(chunk))
            if len(chunk) > remaining:
                if not keep_prefix:
                    raise SourceFetchError('SOURCE_TOO_LARGE')
                chunk, truncated = chunk[:remaining], True
            if chunk:
                body.extend(chunk)
                budget['used'] += len(chunk)
                remaining -= len(chunk)
            if full and not remaining:
                break
            if truncated and not full:
                break
    except httpx.HTTPError:
        if not keep_prefix:
            raise
        # A check stops reading at its own bound, and the origin closes the
        # connection when it does; the prefix it kept is the answer.
        truncated = True
    if truncated:
        budget['truncated'] = True
    return bytes(body)


async def _read_bounded_lines(response, budget, max_bytes, max_line_bytes, on_line, *,
                             keep_prefix=False, collection_budget=None):
    remaining = max_bytes - budget['used']
    declared = _declared_response_length(response)
    if declared is not None:
        _collection_body_budget(collection_budget, declared, declared=True)
    truncated = False
    # As in ``_read_bounded_body``: a declared length past the bound means the
    # read stops *at* the bound, not before the first chunk.
    full = False
    if declared is not None and declared > remaining:
        if not keep_prefix:
            raise SourceFetchError('SOURCE_TOO_LARGE')
        truncated = True
        full = True
    pending = bytearray()
    chunks = response.aiter_bytes()
    try:
        async for chunk in chunks:
            _collection_body_budget(collection_budget, len(chunk))
            if len(chunk) > remaining:
                if not keep_prefix:
                    raise SourceFetchError('SOURCE_TOO_LARGE')
                chunk, truncated = chunk[:remaining], True
            pending.extend(chunk)
            budget['used'] += len(chunk)
            remaining -= len(chunk)
            start = 0
            while True:
                newline = pending.find(b'\n', start)
                carriage_return = pending.find(b'\r', start)
                positions = [position for position in (newline, carriage_return) if position >= 0]
                if not positions:
                    if len(pending) - start > max_line_bytes:
                        if not keep_prefix:
                            raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
                        truncated = True
                    break
                end = min(positions)
                delimiter_length = 1
                if pending[end:end + 1] == b'\r' and pending[end + 1:end + 2] == b'\n':
                    delimiter_length = 2
                line = bytes(pending[start:end])
                start = end + delimiter_length
                if len(line) > max_line_bytes:
                    if not keep_prefix:
                        raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
                    truncated = True
                on_line(line)
            if start:
                del pending[:start]
            if full and not remaining:
                break
            if truncated and not full:
                break
    except httpx.HTTPError:
        if not keep_prefix:
            raise
        truncated = True
    if pending and not truncated:
        if len(pending) > max_line_bytes:
            if not keep_prefix:
                raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
            truncated = True
        else:
            on_line(bytes(pending))
    if truncated:
        budget['truncated'] = True


_OCTET = r'(?:25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])'
_PROXY_SCHEME = r'(?:(http|https|socks4|socks5|socks5h)://)?'
_IPV4_HOST = _OCTET + r'(?:\.' + _OCTET + r'){3}'
#: The shape almost every public list uses: an optional scheme, a dotted IPv4
#: address without leading zeros and a port.  ASCII digits only, so it accepts
#: nothing the general parser below would refuse.
_FAST_IPV4_PROXY = re.compile(_PROXY_SCHEME + '(' + _IPV4_HOST + r'):([0-9]{1,5})/?')
_HOST_LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
_DNS_HOST = _HOST_LABEL + r'(?:\.' + _HOST_LABEL + r')*'
_PLAIN_LOCAL = re.compile(_PROXY_SCHEME + '(' + _IPV4_HOST + '|' + _DNS_HOST + r'):([1-9][0-9]{0,4})')
_FAST_LOCAL_HOST = re.compile(_PROXY_SCHEME + '(' + _DNS_HOST + r'\.?):([0-9]{1,5})/?',
                             re.ASCII | re.IGNORECASE)


def _normalize_proxy(value, *, public_only):
    """Shared proxy URL parser for public collection and private GUI imports."""
    if not isinstance(value, str):
        return None
    # Fast path for the common ``scheme://a.b.c.d:port`` line; it returns what
    # the general parser returns for the same input (see the tests).
    raw = value.strip()
    # Local host labels also cover dotted IPv4. Only public inputs need
    # the narrower pattern and the global-address check.
    match = _FAST_IPV4_PROXY.fullmatch(raw) if public_only else None
    if match is not None:
        scheme, host, port = match.groups()
        port = int(port)
        if not 1 <= port <= 65535:
            return None
        if not ipaddress.IPv4Address(host).is_global:
            return None
        return f'{scheme or "http"}://{host}:{port}'
    if not public_only and len(raw) <= 270:
        # Already canonical local input needs neither case folding nor
        # a second copy of the URL. A missing scheme still means HTTP.
        match = _PLAIN_LOCAL.fullmatch(raw)
        if match is not None:
            if match.end(2) - match.start(2) > 253 or int(match[3]) > 65535:
                return None
            return raw if match.start(1) == 0 else 'http://' + raw
        # A local list can contain hostnames. Avoid URL parsing and a failed
        # IP conversion for every DNS name. No resolution happens here.
        match = _FAST_LOCAL_HOST.fullmatch(raw)
        if match is not None:
            scheme, host, port = match.groups()
            port = int(port)
            if not 1 <= port <= 65535 or len(host) > 253:
                return None
            return f'{(scheme or "http").lower()}://{host.rstrip(".").lower()}:{port}'
    return _normalize_proxy_general(value, public_only=public_only)


def _normalize_proxy_general(value, *, public_only):
    """The complete parser: IPv6, hostnames and every other spelling."""
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw or raw.startswith('#') or any(c.isspace() for c in raw):
        return None
    try:
        parsed = urlsplit(raw if '://' in raw else 'http://' + raw)
        if parsed.scheme not in SCHEMES or parsed.username is not None or parsed.password is not None:
            return None
        if parsed.path not in ('', '/') or parsed.query or parsed.fragment or not parsed.port:
            return None
        host = parsed.hostname
        if not host or len(host) > 253:
            return None
        try:
            ip = ipaddress.ip_address(host)
            if public_only and (not ip.is_global or (parsed.scheme == 'socks4' and ip.version != 4)):
                return None
            if ':' in host and ip.version != 6:
                return None
            canonical = f'[{ip.compressed}]' if ip.version == 6 else ip.compressed
            if parsed.scheme == 'socks4' and ip.version != 4:
                return None
        except ValueError:
            if public_only:
                return None
            # Hostnames are not resolved here. They are valid input for a
            # user's own gateway, but credentials and URL paths still are not.
            labels = host.rstrip('.').split('.')
            if (not labels or any(not label or len(label) > 63 or
                                   not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?', label)
                                   for label in labels)):
                return None
            canonical = host.rstrip('.').lower()
        # Explicit schemes are authoritative; bare addresses use HTTP.
        return f'{parsed.scheme}://{canonical}:{parsed.port}'
    except (ValueError, TypeError):
        return None


def normalize(value):
    return _normalize_proxy(value, public_only=True)


def normalize_custom(value):
    """Normalize a user proxy without retaining URL credentials.

    The public collector intentionally accepts only globally routable IPs. A
    GUI import may also name a private mock or a hostname, but it follows the
    same syntax and credential checks.
    """
    return _normalize_proxy(value, public_only=False)


def load_local_denylist(data, path=None):
    """Local rules can name private or custom endpoints without admitting them."""
    return Denylist.from_file(path or Path(data) / 'denylist.txt', normalizer=normalize_custom)


def _require_readable_denylist(denylist):
    if denylist is not None and denylist.error:
        raise _PublicRefusal(tr('Не удалось прочитать локальный список запретов. Проверьте --denylist-file и права чтения.',
                                'Could not read the local denylist. Check --denylist-file and read permissions.'), 'E_VALIDATION_FIELD')


def _local_normalizer(allow_private, *, cache_canonical=True, batch=None):
    """Reuse successful parses within one input set. Always reapply the denylist
    and account for each row, even across files and database commits.
    """
    parse = normalize_custom if allow_private else normalize
    recent = {}
    fallback = None

    def cached(value):
        nonlocal fallback
        proxy = recent.get(value)
        if proxy is None:
            # After an eviction the pending write batch can still hold
            # this canonical address. Never retain a second copy of it.
            if fallback and value in fallback:
                return value
            proxy = parse(value)
            if proxy and len(value) <= 320 and (cache_canonical or value != proxy):
                if len(recent) >= LOCAL_PARSE_CACHE:
                    recent.clear()
                    fallback = batch
                recent[value] = proxy
        return proxy

    return cached


def normalize_custom_list(value):
    """Return a canonical, credential-free newline-separated import list."""
    if not isinstance(value, str):
        raise ValueError('Список прокси должен быть строкой.')
    result, seen = [], set()
    for raw in value.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        proxy = normalize_custom(line)
        if proxy is None:
            raise ValueError('Импорт содержит некорректный адрес или логин/пароль; '
                             'укажите IP или имя хоста, порт и протокол без credentials.')
        if proxy not in seen:
            seen.add(proxy)
            result.append(proxy)
    return '\n'.join(result)


def public_url(value):
    """The host and port of a stored URL, or ``''`` for anything unusable.

    Total on purpose.  A stored value can be ``None`` -- a generation written
    by a fetch that never reached an endpoint leaves the column empty -- and
    ``urlunsplit`` then raised ``TypeError`` from deep inside ``urllib``, which
    turned one empty column into a dropped connection with no response at all
    instead of a row that says "no URL".
    """
    if not isinstance(value, str) or not value.strip():
        return ''
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except (TypeError, ValueError):
        return ''
    host = parsed.hostname or ''
    if ':' in host and not host.startswith('['):
        host = '[' + host + ']'
    authority = host + (f':{port}' if port else '')
    try:
        return urlunsplit((parsed.scheme, authority, '/', '', ''))
    except TypeError:
        return ''


ATOMIC_REPLACE_ATTEMPTS = 40


def retry_file_access(operation):
    """Retry a brief Windows file lock without hiding a persistent I/O error."""
    for attempt in range(ATOMIC_REPLACE_ATTEMPTS):
        try:
            return operation()
        except PermissionError:
            if attempt == ATOMIC_REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(0.05)


def atomic(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    retry_file_access(lambda: temp.write_text(content, encoding='utf-8'))
    # Windows refuses to replace a file another process has open for reading
    # (the GUI polls progress while the CLI writes it); such locks are brief.
    retry_file_access(lambda: temp.replace(path))


SNAPSHOT_SCHEMA_VERSION = 1
MIN_FRESHNESS_SECONDS = 2 * 60 * 60
#: An address with no credentials still has an access identity, and a named one:
#: an empty id is indistinguishable from a row that never recorded who measured
#: it, and admission refuses that.  The web
#: surface reads the same identity (``gui.App.snapshot_access``); the two have to
#: name the same thing or the table and the engine disagree about which rows
#: exist at all.
PUBLIC_ACCESS_ID = 'default'
PUBLIC_ACCESS = core.Access(PUBLIC_ACCESS_ID, 1)


def as_access(value):
    """One access identity in the shape the admission contract reads.

    The vault's record (`secrets.Access`) and the contract's own `core.Access` are
    two dataclasses with the same meaning, and passing the vault's one used to
    raise `AttributeError: 'Access' object has no attribute 'access_id'` at the
    first row: a caller that had a real credential identity could not measure
    with it.  The credential value is never touched here -- only the identity and
    its revision travel into a row.
    """
    if value is None:
        return PUBLIC_ACCESS
    if isinstance(value, core.Access):
        return value
    identifier = getattr(value, 'access_id', None) or getattr(value, 'id', None)
    if isinstance(identifier, str) and identifier:
        return core.Access(identifier, int(getattr(value, 'access_revision', 0) or 0))
    if isinstance(value, (tuple, list)) and len(value) == 2:
        return core.Access(str(value[0]), int(value[1] or 0))
    raise ValueError('Не удалось прочитать идентичность доступа: ожидается Access, '
                     '(access_id, access_revision) или None')
PROTOCOL_EXPORTS = {'http': 'http.txt', 'https': 'https.txt', 'socks4': 'socks4.txt', 'socks5': 'socks5.txt'}
PROTOCOL_ALIASES = {'socks5h': 'socks5'}

# The measurement row is written with every key column named:
# a positional insert breaks the moment a migration adds a column, which is
# exactly how a stale binary is stopped from writing into a newer schema.
_RESULT_VALUES = '''INTO results(
    profile, proxy, payload, endpoint_id, access_id, access_revision,
    profile_id, profile_revision, checked_at, valid_until, error_code, error_stage, job_id,
    observation_id)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)'''
INSERT_RESULT = 'INSERT OR REPLACE ' + _RESULT_VALUES
# On current databases a recheck changes the measurement, not its key.
# Preserve the row and its stable index entries instead of deleting it.
UPSERT_RESULT = 'INSERT ' + _RESULT_VALUES + '''
    ON CONFLICT(profile_id,profile_revision,access_id,access_revision,endpoint_id)
    DO UPDATE SET profile=excluded.profile, proxy=excluded.proxy,
        payload=excluded.payload, observation_id=excluded.observation_id,
        checked_at=excluded.checked_at, valid_until=excluded.valid_until,
        error_code=excluded.error_code, error_stage=excluded.error_stage, job_id=excluded.job_id'''


def record_candidate_meta(conn, proxy, country=None, source=None):
    """Record where an address came from, in whichever shape the table has.

    ``candidate_meta.source`` was added in 1.6 and the migrator leaves an
    existing two-column table alone, so a database that predates the column is
    still readable and still collectable: the many-to-many ``candidate_seen``
    carries the provenance either way, and this only fills the first-seen
    mirror when the column exists.  (Handoff to ``db.py``: migration 0 could
    backfill this column instead; the engine does not write DDL.)
    """
    if 'source' in meta_columns(conn):
        conn.execute('''INSERT INTO candidate_meta(proxy, country, source) VALUES (?, ?, ?)
            ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country),
            source=COALESCE(candidate_meta.source, excluded.source)''',
                       (proxy, country, source))
    elif country:
        conn.execute('''INSERT INTO candidate_meta(proxy, country) VALUES (?, ?)
            ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country)''',
                   (proxy, country))
    return True


def meta_columns(conn):
    """Column names of ``candidate_meta`` for *this* connection.

    Cached per connection, not in a module global: the workbench opens several
    databases in one process (tests, the GUI, a tool over a copied file) and a
    global answer from the first one silently describes the others.  The
    attribute lives on the connection, so it dies with it.
    """
    cached = getattr(conn, '_workbench_meta_columns', None)
    if cached is None:
        cached = {row[1] for row in conn.execute('PRAGMA table_info(candidate_meta)')}
        try:
            conn._workbench_meta_columns = cached
        except AttributeError:  # pragma: no cover - a connection without __dict__
            pass
    return cached


def collection_candidates(conn, collection_id):
    """Canonical addresses that belong to one collection, in address order.

    Membership is the scope.  A collection with no
    membership rows yields nothing rather than silently falling back to every
    address ever collected -- that fallback is how a private list turned into
    the public base.
    """
    return conn.execute(
        'SELECT e.canonical FROM membership m JOIN endpoints e ON e.id = m.endpoint_id '
        'WHERE m.collection_id = ? ORDER BY e.canonical', (collection_id,)).fetchall()


def _prefer_protocol_index(conn, collection_id, patterns):
    """Keep protocol scans proportional to the collection being checked."""
    if not patterns or not conn.execute(
            'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?',
            (collection_id, CANDIDATE_PAGE)).fetchone():
        return False

    def broad_range(size):
        # Probe only the canonical index. A range full of other collections
        # would otherwise require a separate membership lookup for every URL.
        return any(conn.execute('SELECT 1 FROM endpoints WHERE canonical GLOB ? LIMIT 1 OFFSET ?',
                                (pattern, 2 * size)).fetchone() for pattern in patterns)

    if not broad_range(CANDIDATE_PAGE):
        return True
    size = conn.execute('SELECT count(*) FROM membership WHERE collection_id=?', (collection_id,)).fetchone()[0]
    return not broad_range(size)


def collection_queue(conn, collection_id, *, limit=None, protocol='all', exclude_job_id=None, rowid_window=None):
    """Freeze matching IDs in canonical order, applying the limit after selection."""
    from .jobs import QueueItem
    keys = collection_queue_keys(conn, collection_id, limit=limit, protocol=protocol,
                                 exclude_job_id=exclude_job_id, rowid_window=rowid_window)
    return [QueueItem(key, key, PUBLIC_ACCESS_ID, 1) for key in keys]


def collection_queue_keys(conn, collection_id, *, limit=None, protocol='all', exclude_job_id=None, rowid_window=None):
    """Stream ordered membership IDs. Do not mutate the source tables while iterating."""
    maximum = -1 if limit is None else min(limit, 2**63 - 1)
    if protocol not in PROTOCOLS:
        raise ValueError('unsupported protocol')
    if maximum == 0 or (rowid_window is not None and rowid_window[0] >= rowid_window[1]):
        return
    patterns = []
    if protocol != 'all':
        patterns = [protocol + '://*']
        patterns.extend(alias + '://*' for alias, group in PROTOCOL_ALIASES.items() if group == protocol)
    if rowid_window is None and exclude_job_id is None and 0 < maximum <= CANDIDATE_PAGE:
        # A dense prefix can fill a short queue without sorting the whole
        # collection. A resume usually already owns this prefix.
        prefix = 'SELECT id, canonical FROM endpoints'
        if patterns:
            prefix = ' UNION ALL '.join([prefix + ' WHERE canonical GLOB ?'] * len(patterns))
        rows = conn.execute(
            f'SELECT e.id FROM ({prefix} ORDER BY canonical LIMIT ?) e '
            'CROSS JOIN membership m ON m.endpoint_id=e.id WHERE m.collection_id=? '
            'ORDER BY e.canonical LIMIT ?', (*patterns, max(32, maximum * 2), collection_id, maximum)).fetchall()
        if len(rows) == maximum:
            for row in rows:
                yield row[0]
            return

    # A resumed stream already owns both finished and pending items.
    # Exclude them before sorting or applying the queue limit.
    scope = 'm.collection_id=?'
    args = (collection_id,)
    if exclude_job_id is not None:
        scope += ' AND NOT EXISTS (SELECT 1 FROM job_item j WHERE j.job_id=? AND j.item_id=m.endpoint_id)'
        args += (exclude_job_id,)
    if rowid_window is not None:
        scope += ' AND m.rowid>? AND m.rowid<=?'
        args += rowid_window
    if rowid_window is None and _prefer_protocol_index(conn, collection_id, patterns):
        # A large collection can seek directly to each scheme in the
        # canonical index. Merge the ordered ranges before applying LIMIT.
        part = ('SELECT e.id, e.canonical FROM endpoints e WHERE e.canonical GLOB ? '
                f'AND EXISTS (SELECT 1 FROM membership m WHERE m.endpoint_id=e.id AND {scope})')
        query = ' UNION ALL '.join([part] * len(patterns)) + ' ORDER BY canonical LIMIT ?'
        params = [value for pattern in patterns for value in (pattern, *args)]
    else:
        # A small list can be sparse in the global address index.
        # A late batch should visit only its new membership rowids.
        source = 'membership m' if rowid_window is None else 'membership m NOT INDEXED'
        query = (f'SELECT m.endpoint_id FROM {source} CROSS JOIN endpoints e ON e.id=m.endpoint_id '
                 f'WHERE {scope}')
        if patterns:
            query += ' AND (' + ' OR '.join(['e.canonical GLOB ?'] * len(patterns)) + ')'
        query += ' ORDER BY e.canonical LIMIT ?'
        params = [*args, *patterns]
    for row in conn.execute(query, (*params, maximum)):
        yield row[0]


def _publish_legacy_files(directory, generation, names, report, before_commit=None):
    return export_files.publish_legacy_files(directory, generation, names, report, before_commit,
                                             retry_file_access=retry_file_access)


def open_db(path, **kwargs):
    """Open the workbench database through the one migrator (``db.py``).

    This function used to own the schema.  It no longer writes DDL: the
    versioned migrator checks ``user_version``/``application_id`` before any
    write, takes a technical backup of a pre-versioning file and refuses a
    database that belongs to another application or to a newer program.
   The old contract -- a bare connection -- is
    kept so every existing caller keeps working; callers that want the migration
    report call :func:`open_db_with_report`.
    """
    conn, _report = open_db_with_report(path, **kwargs)
    return conn


def open_db_with_report(path, **kwargs):
    """``open_db`` plus the migration report the CLI and the GUI show once."""
    kwargs.setdefault('app_version', PRODUCT_VERSION)
    conn, report = schema.open_db(path, **kwargs)
    try:
        ensure_public_collection(conn)
    except BaseException:
        conn.close()
        raise
    return conn, report


def ensure_public_collection(conn):
    """The public base always exists; a personal list is never seeded from it.

    Creating it here (and not in a migration) keeps a fresh database usable
    without a second code path: ``db.create_collection`` refuses a duplicate id,
    so this is a no-op on every open after the first.
    """
    row = conn.execute('SELECT 1 FROM collections WHERE id=?', (schema.PUBLIC_COLLECTION_ID,)).fetchone()
    if not row:
        conn.execute('INSERT INTO collections(id, name, kind, created_at) VALUES (?,?,?,?)',
                     (schema.PUBLIC_COLLECTION_ID, schema.PUBLIC_COLLECTION_NAME, 'public', time.time()))
        conn.commit()
    return schema.PUBLIC_COLLECTION_ID


def snapshot_network(cfg):
    """The measurement network a snapshot belongs to.

    ``gui.App.snapshot_scope`` reads the same value from
    ``request_profile_digest``, so the engine pins exactly that: a row is
    comparable with a snapshot only when both name the same network.  The status
    also carries an explicit ``network_id`` for readers that prefer it.
    """
    return str((cfg or {}).get('request_profile_digest') or 'default')


def policy_min_success(value):
    """``--min-success 0`` means "no reliability threshold", not "nothing passes".

    The admission policy is defined on ``(0, 1]``, so a zero threshold is carried
    as the smallest positive fraction.  The value the user asked for is still
    what the status reports; only the comparison uses the clamp.
    """
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 2 / 3
    return number if number > 0 else 1e-9


_ENDPOINT_COLUMNS = '__pwk_endpoint_columns__'


def endpoint_columns(conn):
    """The writable columns of ``endpoints``, read once per connection.

    ``db.upsert_endpoint`` asks ``PRAGMA table_info`` on *every* call, and a
    collection of 50 000 results makes 500 020 of them: measured at ~7 us for
    the PRAGMA against ~33 us for the whole call, so the column lookup alone is
    a fifth of the most expensive single operation in a scan.

    The cache is keyed on the connection *and* on ``PRAGMA schema_version``, so
    a migration that runs while the connection is open invalidates it by itself
    and cannot let a stale column set be written against a new schema.  The real
    fix belongs in ``db.columns``; until then this is the same answer computed
    once instead of once per row.
    """
    try:
        version = conn.execute('PRAGMA schema_version').fetchone()[0]
    except Exception:  # noqa: BLE001 - a closed or odd connection reads as "no cache"
        return set(schema.columns(conn, 'endpoints')) - {'id', 'canonical'}
    cached = getattr(conn, _ENDPOINT_COLUMNS, None)
    if cached is not None and cached[0] == version:
        return cached[1]
    known = set(schema.columns(conn, 'endpoints')) - {'id', 'canonical'}
    try:
        setattr(conn, _ENDPOINT_COLUMNS, (version, known))
    except AttributeError:  # a Connection subclass that forbids attributes
        pass
    return known


def upsert_endpoint(conn, canonical, **fields):
    """``db.upsert_endpoint`` with its column set cached (see above).

    The statement is the module's own, unchanged: an INSERT that ignores a
    conflict and an UPDATE that names only the columns that exist.
    """
    known = endpoint_columns(conn)
    identifier = schema.endpoint_id(canonical)
    written = {name: value for name, value in fields.items() if name in known}
    conn.execute('INSERT OR IGNORE INTO endpoints(id, canonical) VALUES (?,?)',
                 (identifier, canonical))
    if written:
        names = sorted(written)
        assignments = ', '.join(f'"{name}" = ?' for name in names)
        conn.execute(f'UPDATE endpoints SET {assignments} WHERE id = ?',
                     [written[name] for name in names] + [identifier])
    return identifier


def ensure_collection(conn, collection_id=None):
    """Resolve a scope collection, refusing one that does not exist.

    ``None`` means the public base, which every install has.  A named id that is
    missing is an error rather than a silent fall back: collecting into a list
    the user cannot see is worse than not collecting at all.
    """
    if collection_id in (None, '', schema.PUBLIC_COLLECTION_ID):
        return ensure_public_collection(conn)
    row = conn.execute('SELECT id FROM collections WHERE id=? AND archived_at IS NULL',
                       (str(collection_id),)).fetchone()
    if not row:
        raise ValueError(f'Коллекция не найдена: {collection_id}')
    return str(row['id'] if not isinstance(row, tuple) else row[0])


def source_key(entry):
    """Stable short id of a sources.json entry, so reports never contain URLs."""
    return hashlib.sha256(str(entry).strip().encode()).hexdigest()[:16]


def _target_pause_message(state):
    if state.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE':
        return tr('Система сообщает об отключении сети. Незавершённые проверки отложены. После восстановления связи повторите исходную команду.',
                  'The operating system reports the network is down. Unfinished checks were deferred. Retry the original command when back online.')
    index = state.get('target_index')
    label = str(index + 1) if type(index) is int and 0 <= index < 1_000_000 else '?'
    status = state.get('target_status')
    if type(status) is not int or not 100 <= status <= 599:
        return tr('Проверки отложены. Проверьте доступность цели и состояние задания.',
                  'Checks were deferred. Check the target availability and job state.')
    message = tr(f'Цель {label} вернула HTTP {status}. Незавершённые проверки отложены.',
                 f'Target {label} returned HTTP {status}. Unfinished checks were deferred.')
    retry = state.get('next_attempt_at')
    if type(retry) in (float, int) and 0 < retry < 10**12:
        delay = max(0, math.ceil(retry - time.time()))
        message += tr(f' Повторите не раньше чем через {delay} с.',
                      f' Wait at least {delay} seconds before retrying.')
    if status == 429:
        message += tr(' Снизьте частоту запросов через --rate.', 'Reduce the request rate with --rate.')
    elif status >= 500:
        message += tr(' Проверьте доступность сервиса перед повтором.', 'Check service availability before retrying.')
    return message


class Rate:
    def __init__(self, rate, *, targets=None):
        self.interval = 1 / rate if rate else 0
        # Queue clients waiting for the same start opportunity in input
        # order. Neither lock is held during arbitrary client preparation.
        self._preparation = asyncio.Lock()
        self.lock = asyncio.Lock()
        self.next = 0.0
        self.control = PipelineControl() if targets is not None else None
        self._targets = {id(target): i for i, target in enumerate(targets or ())}
        self._interrupted = asyncio.Event()
        self.backoff = {}

    def check(self):
        if self.backoff:
            raise MeasurementDeferred(self.backoff['stop_reason'], 'Target requested a delay.')
        if self._interrupted.is_set():
            raise MeasurementDeferred('want_reached', 'Search goal reached.')

    def want_reached(self):
        """Stop new attempts without cancelling responses already in flight."""
        self._interrupted.set()

    def network_down(self):
        """Stop on an explicit local interface failure, without blaming a target."""
        if self.control is None:
            return
        if not self.backoff:
            self.backoff = dict(stop_reason='LOCAL_NETWORK_UNAVAILABLE')
        self.control.pause()
        self._interrupted.set()
        self.check()

    def defer(self, target, status, headers, *, require_pause=False):
        """Stop the batch on a rate limit or an explicit service cooldown."""
        if self.control is None:
            return
        from . import sourcedesk
        now = time.time()
        try:
            until = sourcedesk.retry_after_from_response(headers, now=now)
        except (OverflowError, OSError, ValueError):
            until = None
        if until is not None and not (now < until <= 253402300799):
            until = None
        if status != 429 and until is None and not require_pause:
            return
        self._pause_target(self._targets.get(id(target)), status, until)

    def _pause_target(self, index, status, until):
        # Concurrent responses can extend, but never shorten, the delay.
        if not self.backoff or (until or 0) > (self.backoff.get('next_attempt_at') or 0):
            self.backoff = dict(stop_reason='RATE_LIMITED' if status == 429 else 'TARGET_UNAVAILABLE',
                                target_index=index, target_status=status,
                                next_attempt_at=until)
        self.control.pause()
        self._interrupted.set()
        self.check()

    async def _wait_until_ready(self, budget):
        self.check()
        # A coarse event-loop clock can wake us early on Windows.
        while (delay := self.next - time.perf_counter()) > 0:
            if budget is not None:
                budget.check_available()
            if self.control is None:
                await asyncio.sleep(delay)
            else:
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(delay):
                        await self._interrupted.wait()
                self.check()

    def dispatched(self):
        """Synchronous handoff to transport. A slow setup cannot bank time."""
        if self.interval:
            self.next = time.perf_counter() + self.interval

    async def wait(self, *, budget=None, max_bytes=0):
        """Share pacing and body reservations without serializing responses."""
        self.check()
        if not self.interval:
            return await budget.reserve(max_bytes) if budget is not None else None
        async with self.lock:
            await self._wait_until_ready(budget)
            reservation = await budget.reserve(max_bytes) if budget is not None else None
            self.dispatched()
            return reservation


#: The four formats the source catalog knows and the flat ``--sources`` list
#: could not name.  ``source_spec`` accepted nine shapes; 31 catalog entries use
#: one of these four, so ``collect`` could not reach them at all.  They are read
#: by ``source_adapters`` with the profile the catalog carries, never by a
#: second parser here.
CATALOG_ADAPTER_KINDS = ('json-records', 'fields', 'page-json', 'html-table')
#: ``line`` is both: the catalog's own name for a plain list of addresses, and
#: the streaming reader this tree has always used.  It was missing from the
#: accepted kinds, and 77 of the 150 catalog records -- including four of the
#: eight in the ``quick`` set -- name it, so every one of them was dropped from
#: every selection before the collector was ever asked for it.
LINE_KIND = 'line'
SOURCE_KINDS = ('http', 'https', 'socks4', 'socks5', 'socks5h', 'auto', 'text', 'geonode',
                'http-fields', LINE_KIND) + CATALOG_ADAPTER_KINDS
DETECT_PROTOCOLS = ('http', 'socks4', 'socks5')
#: "ip:port:Country Name"; the country is any word of letters, "Türkiye" included.
HTTP_FIELDS_LINE = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3}:\d{1,5}):[^\W\d_](?:[^\W\d_]|[ .'-])*")
#: A comment after an address, separated from it by whitespace.
INLINE_COMMENT = re.compile(r'\s#')


def _local_address(line):
    """A hash starts a note only at the start of a line or after whitespace."""
    value = line.strip()
    if '#' not in value:
        return value
    if value.startswith('#'):
        return ''
    return INLINE_COMMENT.split(value, 1)[0].rstrip()


# ip:port inside free text: "1.2.3.4:8080", "1.2.3.4 8080", CSV and HTML table cells.
LOOSE_ADDRESS = re.compile(r'(?<![\d.])(?:(https?|socks[45]h?)://)?(\d{1,3}(?:\.\d{1,3}){3})'
                           r'(?::|\s*(?:</t[dh]>\s*<t[dh][^>]*>|[\s,;|])\s*)(\d{2,5})(?!\d)', re.I)

#: Backoff after N consecutive failures of one source, and the quarantine that
#: follows when they keep coming.  F13 asks for both: a provider that is down
#: must not be asked every second, and a source that keeps failing must stop
#: being asked at all until something says it is worth trying again.
SOURCE_BACKOFF_S = (60.0, 300.0, 1800.0, 7200.0, 21600.0)
SOURCE_QUARANTINE_AFTER = 3
SOURCE_QUARANTINE_S = 3600.0


class SourcePlan:
    """One remote source: what it is, how its body is read, where it came from.

    ``kind`` is either a flat-list kind (``http``, ``auto``, ``text``,
    ``geonode``) or one of :data:`CATALOG_ADAPTER_KINDS`.  A catalog kind
    carries the adapter profile the catalog record holds, so the catalog's own
    knowledge of the format -- not a guess made at the fetch site -- decides how
    the body is parsed.
    """

    __slots__ = ('source_id', 'url', 'kind', 'profile', 'family_id', 'publisher_id',
                 'dataset_group', 'name', 'protocol', 'custom', 'legacy_specs', 'fallbacks')

    def __init__(self, source_id, url, kind='http', profile=None, *, family_id=None,
                 publisher_id=None, dataset_group=None, name=None, protocol='http', custom=False,
                 legacy_specs=(), fallbacks=()):
        self.source_id = str(source_id)
        self.url = str(url)
        self.kind = str(kind)
        self.profile = profile
        self.family_id = family_id
        self.publisher_id = publisher_id
        self.dataset_group = dataset_group
        self.name = name or self.source_id
        self.protocol = protocol
        self.custom = bool(custom)
        #: The flat specs this record used to be addressed by.  A membership
        #: row written under their hash belongs to this source, not to a
        #: stranger that happens to share its URL.
        self.legacy_specs = tuple(legacy_specs or ())
        #: Other URLs the same publisher serves the same list from.  They are
        #: the same source: a fallback that answered is not a second source,
        #: and the provenance must not split into two.
        self.fallbacks = tuple(fallbacks or ())

    @property
    def identity(self):
        return {'source_id': self.source_id, 'name': self.name, 'kind': self.kind,
                'family_id': self.family_id, 'publisher_id': self.publisher_id,
                'dataset_group': self.dataset_group, 'custom': self.custom}

    def as_dict(self):
        return dict(self.identity, url=self.url)

    def __repr__(self):
        return f'SourcePlan(id={self.source_id!r}, kind={self.kind!r})'


def sources_catalog(data_dir=None, path=None):
    """The accepted source catalog, or the bundled one.

    ``source_catalog.load_catalog`` validates and refuses a manifest that
    promises what it does not carry, so a hand-edited file cannot push an
    unparseable source into the collector.
    """
    from . import source_catalog
    if path is not None:
        return source_catalog.load_catalog(path)
    if data_dir is not None:
        candidate = Path(data_dir) / 'source-catalog.json'
        if candidate.is_file():
            try:
                accepted = source_catalog.load_catalog(candidate)
                bundled = source_catalog.load_bundled()
                return accepted if accepted['revision'] >= bundled['revision'] else bundled
            except (ValueError, OSError):
                pass
    return source_catalog.load_bundled()


def _source_settings_path(data_dir):
    return Path(data_dir) / 'gui-settings.json'


def _source_settings(data_dir):
    """The stored settings, or an empty document when there are none yet.

    Read without ``gui`` so a headless collection never needs the interface;
    a document that is not an object is refused instead of being replaced,
    because silently overwriting a user's settings is worse than a collection
    that cannot start.
    """
    path = _source_settings_path(data_dir)
    try:
        raw = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeError) as exc:
        raise ValueError(f'Не удалось прочитать {path}: {exc}') from None
    try:
        stored = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        raise ValueError(f'Файл {path} повреждён; исправьте его перед продолжением.') from None
    if not isinstance(stored, dict):
        raise ValueError(f'Файл {path} должен содержать объект настроек.')
    return stored


def write_source_settings(data_dir, settings):
    """Persist through the GUI validator using the accepted local catalog."""
    from . import source_management
    return source_management.write_settings(data_dir, settings)


def source_selection_view(data_dir=None, catalog=None, *, query='', db=None, now=None, redact=True):
    """One catalog view for the CLI and the API, built by ``source_management``.

    The CLI, the GUI and ``/v1/sources`` all answer from this, so a source's
    support status, dataset group, access kind and runtime state are the same
    numbers everywhere.
    """
    from . import source_management
    catalog = catalog if catalog is not None else sources_catalog(data_dir)
    settings = source_catalog_for(data_dir) if data_dir is not None else {}
    runtime = source_management.runtime_snapshot(db, now=now) if db is not None else None
    return source_management.build_view(catalog, settings, runtime=runtime, query=query,
                                        redact=redact, now=now, db=db)


def source_catalog_for(data_dir):
    """The migrated settings document the catalog selection lives in."""
    from . import source_catalog
    catalog = sources_catalog(data_dir)
    if not _source_settings_path(data_dir).exists():
        return source_catalog.default_settings(catalog)
    return source_catalog.migrate_settings(_source_settings(data_dir), catalog)


def catalog_source_plans(settings, catalog=None, *, include_disabled=False):
    """The user's selection, resolved into fetchable plans.

    ``source_catalog.migrate_settings`` first, so a tree that still holds the
    old flat URL list keeps every URL and every *pause* -- a source that was in
    the list and switched off used to come back switched on, which silently put
    a disabled list back into the run.
    """
    from . import source_catalog
    if catalog is None:
        catalog = sources_catalog()
    settings = source_catalog.migrate_settings(settings, catalog)
    selection = settings.get('source_selection', {}) if isinstance(settings, dict) else {}
    effective = settings
    if include_disabled:
        effective = dict(settings, source_selection=dict(selection, download_disabled_ids=[]))
    plans = [plan for item in source_catalog.materialize_selection(effective, catalog)
             if (plan := source_plan_of(item)) is not None]
    return plans, settings


async def fetch_catalog(url, *, current=None, timeout=20, max_bytes=8 * 1024 * 1024,
                        allow_private_sources=False, etag=None, last_modified=None):
    """The single bounded owner for fetching a remote source catalog.

    It reuses the same URL validation, DNS pinning, redirect and downgrade
    policy as a proxy source, sends the stored validators so a publisher with
    nothing new costs a 304 instead of a body, and decodes the answer only
    through the pure catalog validator -- no response data is imported or
    evaluated.  The caller decides whether to accept it; this function never
    writes anything.
    """
    from . import source_catalog
    current_url = str(url or '').strip()
    if not current_url:
        raise ValueError('Не указан адрес каталога источников.')
    try:
        allowed_host = urlsplit(current_url).hostname
    except ValueError:
        allowed_host = None
    validators = {}
    if etag:
        validators['If-None-Match'] = etag
    if last_modified:
        validators['If-Modified-Since'] = last_modified
    for redirect_count in range(DEFAULT_SOURCE_MAX_REDIRECTS + 1):
        try:
            if allowed_host and urlsplit(current_url).hostname != allowed_host:
                raise SourceFetchError('SOURCE_REDIRECT_HOST')
            async with httpx.AsyncClient(trust_env=False, verify=TLS, follow_redirects=False,
                                         timeout=timeout) as client:
                async with _source_stream(client, current_url, allow_private_sources,
                                          validators if not redirect_count else None) as response:
                    if response.status_code == 304:
                        return dict(state='not_modified', catalog=current, etag=etag,
                                    last_modified=last_modified)
                    if response.status_code in SOURCE_REDIRECT_STATUSES:
                        location = response.headers.get('location')
                        if not isinstance(location, str) or not location.strip():
                            raise SourceFetchError('SOURCE_REDIRECT_INVALID')
                        if redirect_count >= DEFAULT_SOURCE_MAX_REDIRECTS:
                            raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')
                        next_url = urljoin(current_url, location.strip())
                        old_scheme = _parse_source_url(current_url)[0].scheme
                        new_scheme = _parse_source_url(next_url)[0].scheme
                        if old_scheme == 'https' and new_scheme != 'https':
                            raise SourceFetchError('SOURCE_REDIRECT_DOWNGRADE')
                        current_url = next_url
                        continue
                    if response.status_code >= 400:
                        raise SourceFetchError('SOURCE_HTTP_ERROR',
                                               retryable=response.status_code >= 500)
                    body = await _read_bounded_body(response, {'used': 0}, max_bytes)
                    catalog = source_catalog.decode_catalog_bytes(body, current, max_bytes=max_bytes)
                    return dict(state='available', catalog=catalog,
                                etag=response.headers.get('etag'),
                                last_modified=response.headers.get('last-modified'),
                                body_sha256=hashlib.sha256(body).hexdigest())
        except SourceFetchError:
            raise
    raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')


def bundled_sources_path():
    """The flat URL list the collector has always read by default."""
    return ROOT / 'sources.json'


def resolve_collect_sources(args, *, data=None, catalog=None):
    """What ``collect`` and ``run`` actually fetch.

    Three rules, in this order:

    1. ``--no-sources`` fetches nothing.
    2. An explicit ``--sources FILE`` is authoritative, whatever the file holds.
       A user who names a list gets that list, never the catalog's opinion.
    3. Otherwise the user's *selection* is what is fetched, each source as a
       catalog record so it is read with its own adapter, limits and
       provenance. A fresh installation selects all supported proxy lists;
       saved custom selections and pauses are preserved.

    Rule 3 is the one that was missing.  ``--sources`` defaults to the bundled
    list of 55 URLs, so the flat list was never empty, so the selection was
    never consulted: a source switched on in the catalog screen and nothing
    else was silently never downloaded.  The migration written back here is
    idempotent, which is what turns an old flat-URL tree into a selection once
    and keeps every existing URL and every existing pause.
    """
    from . import source_catalog, source_management
    data = getattr(args, 'data', None) if data is None else data
    catalog = catalog if catalog is not None else sources_catalog(data)
    explicit = getattr(args, 'sources', None)
    if getattr(args, 'no_sources', False):
        return []
    if getattr(args, 'source_bundle', None) is not None:
        from . import source_bundle
        return source_bundle.load_bundle(args.source_bundle, options=args)[0]
    # A CLI filename is authoritative, even if it is the catalog file or
    # a symlink to it. Older programmatic callers pass the bundled path
    # to mean the saved selection without the CLI's explicit-file flag.
    if explicit is not None and (getattr(args, '_sources_explicit', False)
                                 or Path(explicit).resolve() != bundled_sources_path().resolve()):
        return read_sources_file(explicit)
    # The effective settings document: the stored one, or the defaults for an
    # install that has never saved any. ``read_settings`` migrates on the way.
    # Comparing a restart cursor is a read, not a settings edit. Running
    # a real collection still migrates the persisted selection as before.
    persist = getattr(args, 'persist_selection', True)
    if data is None:
        settings = source_catalog.default_settings(catalog)
    elif persist:
        settings = source_management.read_settings(data)
    else:
        settings = source_management.read_settings(data, persist_migration=False)
    selection = settings.get('source_selection') if isinstance(settings, dict) else None
    if not isinstance(selection, dict):
        if settings is None and data is not None and _source_settings_path(data).exists():
            raise ValueError('Не удалось прочитать настройки источников.')
        return read_sources_file(explicit or bundled_sources_path())
    _plans, migrated = catalog_source_plans(settings, catalog)
    if data is not None and persist:
        write_source_settings(data, migrated)
    return source_catalog.materialize_selection(migrated, catalog)


def read_sources_file(path):
    """The collector's ``--sources`` file, as a de-duplicated list of specs."""
    return list(dict.fromkeys(json.loads(Path(path).read_text(encoding='utf-8'))))


def source_plan_of(item, source_id=None, spec=None):
    """Turn one catalog record into a :class:`SourcePlan`, or ``None``."""
    from . import source_catalog
    if isinstance(spec, str) and isinstance(item, dict):
        item = source_catalog._plan_with_spec(source_id or item.get('id'), item, spec) or item
    elif isinstance(spec, dict) and spec.get('endpoints'):
        item = spec
    if not isinstance(item, dict):
        return None
    source_id = source_id or item.get('id')
    endpoints = item.get('endpoints') or []
    if not endpoints or not isinstance(endpoints[0], dict):
        return None
    url = endpoints[0].get('url') or ''
    if not url:
        return None
    fallbacks = tuple(str(point.get('url')) for point in endpoints[1:]
                      if isinstance(point, dict) and point.get('url'))
    adapter = item.get('adapter') or {}
    kind = str(adapter.get('kind') or 'line')
    if kind not in SOURCE_KINDS:
        return None
    profile = None
    if kind in CATALOG_ADAPTER_KINDS or kind == LINE_KIND:
        profile = {'kind': kind, 'profile': str(adapter.get('profile') or 'generic-v1'),
                   'config': dict(adapter.get('config') or {})}
    return SourcePlan(
        source_id, url, kind, profile,
        family_id=item.get('family_id'), publisher_id=(item.get('publisher') or {}).get('id'),
        dataset_group=source_catalog.dataset_group_of(item), name=item.get('name'),
        custom=bool(item.get('custom')),
        legacy_specs=tuple(item.get('legacy_specs') or ()),
        fallbacks=fallbacks)


def _dedupe_sources(values):
    """Drop a repeated source without asking a catalog record to be hashable.

    ``dict.fromkeys`` is the obvious way to de-duplicate a source list and it
    works only while every entry is a string.  A catalog record is a dict, and
    one dict in the list raised ``TypeError: unhashable type: 'dict'`` before a
    single byte was fetched, so the whole catalog half of the collector was
    unreachable through its own documented entry point.  Identity is decided by
    the same three things :func:`plan_of_legacy_spec` derives -- the id, the
    URL and the adapter -- so a record and the plain string that names the same
    list collapse into one fetch instead of two.
    """
    result, seen = [], set()
    for value in values:
        if isinstance(value, str):
            key = (value.strip(),)
        elif isinstance(value, SourcePlan):
            key = (value.source_id, value.url, value.kind)
        elif isinstance(value, dict):
            adapter = value.get('adapter') if isinstance(value.get('adapter'), dict) else {}
            url = ''
            endpoints = value.get('endpoints')
            if isinstance(endpoints, list) and endpoints and isinstance(endpoints[0], dict):
                url = str(endpoints[0].get('url') or '')
            key = (str(value.get('id') or ''), url, str(adapter.get('kind') or ''))
        else:
            key = (str(value),)
        if key in seen:
            continue
        seen.add(key)
        result.append(value)
    return result


def plan_of_legacy_spec(value, url, kind, catalog=None):
    """A flat ``kind URL`` string resolved against the catalog, or ``None``.

    Two things a flat spec must not lose on its way into the collector:

    * the *identity*.  ``source_key`` is a hash of the spec text, so the same
      list collected from ``sources.json`` and from the catalog screen would be
      two different sources with two disjoint sets of counters, and every
      per-source view would show each of them half-empty.  A spec the catalog
      owns is therefore fetched under the catalog's own id, and the membership
      rows a previous flat run already wrote under the hash are re-stated under
      the catalog id before the network is touched (see
      :func:`adopt_legacy_membership`).
    * the *format*.  A spec that names one of the four catalog formats and
      carries no profile is still that format: ``source_adapters`` ships a
      documented ``generic-v1`` profile for every one of them, and refusing it
      made ``source add --source-format json-records`` produce a source the
      collector then declined to read.
    """
    from . import source_catalog
    if not isinstance(value, str):
        return None
    text = value.strip()
    catalog = catalog if catalog is not None else sources_catalog()
    aliases = _legacy_aliases(catalog)
    source_id = aliases.get(text) or aliases.get(kind + ' ' + url)
    if source_id is not None:
        item = source_catalog.source_by_id(catalog, source_id)
        if item is not None:
            plan = source_plan_of(item, spec=text)
            if plan is not None:
                return plan
    if kind not in CATALOG_ADAPTER_KINDS:
        return None
    # A registered format with no profile of its own: the kind's documented
    # generic profile, never a second parser guessed at the fetch site.  The id
    # is the catalog's own ``custom-`` form of the spec, so the same URL named
    # once as a string and once through the catalog is one source, and any
    # membership an older flat run wrote under the spec hash is adopted by
    # :func:`adopt_legacy_membership`.
    custom = source_catalog.custom_id(text)
    return SourcePlan(custom, url, kind,
                      {'kind': kind, 'profile': 'generic-v1', 'config': {}},
                      family_id=custom, publisher_id='local',
                      name=kind, custom=True, legacy_specs=(text,))


def _legacy_aliases(catalog):
    """``{flat spec: catalog id}``, built once per catalog object.

    The map walks all 150 records; rebuilding it per source turned one run into
    ``len(sources) x len(catalog)`` work.  ``source_catalog`` owns the cache so
    the settings reader and the collector share one map instead of two.
    """
    from . import source_catalog
    return source_catalog.legacy_aliases(catalog)


def adopt_legacy_membership(db, plan):
    """Re-state membership a flat run wrote under the hash under the catalog id.

    Additive and idempotent by construction: an ``INSERT OR IGNORE`` for the
    membership pair and an ``UPDATE ... WHERE source IS NULL`` for the metadata
    the hash run left pointing at itself.  Running it twice, or on a database
    that never had a flat run, changes nothing.
    """
    legacy_specs = getattr(plan, 'legacy_specs', None) or ()
    if not legacy_specs:
        return 0
    moved = 0
    for spec in legacy_specs:
        old_id = source_key(spec)
        if old_id == plan.source_id:
            continue
        try:
            rows = [row[0] for row in
                    db.execute('SELECT proxy FROM candidate_seen WHERE source=?', (old_id,))]
        except sqlite3.Error:
            continue
        if not rows:
            continue
        moved += len(rows)
        for proxy in rows:
            endpoint = db.execute('SELECT id FROM endpoints WHERE canonical=?', (proxy,)).fetchone()
            endpoint_id = endpoint[0] if endpoint is not None else upsert_endpoint(db, proxy)
            db.execute('INSERT OR IGNORE INTO candidate_seen(proxy, source, endpoint_id) VALUES (?,?,?)',
                       (proxy, plan.source_id, endpoint_id))
        db.execute('UPDATE candidate_meta SET source=? WHERE source=?', (plan.source_id, old_id))
    if moved:
        db.execute('INSERT OR REPLACE INTO source_identity(source_id, family_id, publisher_id, metadata_json)'
                   ' VALUES (?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET'
                   ' family_id=excluded.family_id, publisher_id=excluded.publisher_id',
                   (plan.source_id, plan.family_id, plan.publisher_id, json.dumps(plan.identity, sort_keys=True)))
    return moved


def loose_addresses(line):
    """Every proxy-looking address in a line of arbitrary text."""
    return [f'{(scheme or "http").lower()}://{host}:{port}' for scheme, host, port in LOOSE_ADDRESS.findall(line)]


def source_spec(value):
    """One flat-list source: a ``(kind, url)`` pair.

    The shape is unchanged -- callers across the tree unpack two values -- and a
    :class:`SourcePlan` passes through, so a caller that already resolved the
    catalog does not have to render it back to a string the catalog cannot
    express.  :func:`source_plan_of` is the companion for callers that need the
    identity the plan carries.
    """
    if isinstance(value, SourcePlan):
        return (value.kind, value.url)
    if isinstance(value, dict):
        plan = source_plan_of(value)
        if plan is None:
            raise ValueError('Некорректная запись источника.')
        return (plan.kind, plan.url)
    if not isinstance(value, str):
        raise ValueError('Источник должен быть строкой URL или «socks4 URL» / «socks5 URL» / «geonode URL».')
    parts = value.strip().split(None, 1)
    kind, url = (parts if len(parts) == 2 else ('http', parts[0] if parts else ''))
    if kind not in SOURCE_KINDS:
        raise ValueError('Неизвестный формат источника.')
    try:
        _parse_source_url(url)
    except ValueError as exc:
        raise ValueError(f'Источник: {exc}.') from None
    # A catalog kind named as a bare string carries no adapter profile, so it
    # is accepted here (settings validation and the migration round-trip both
    # go through this function) and refused at the one place that would have to
    # guess the format: the fetch.  A settings document that could not be
    # validated would be far worse than a source that says what it needs.
    return kind, url


def _source_backoff_seconds(failures):
    index = max(0, min(len(SOURCE_BACKOFF_S) - 1, int(failures) - 1))
    return SOURCE_BACKOFF_S[index]


def _source_headers(plan, state):
    """Conditional-request headers from the stored state (F13: 304 matters)."""
    headers = {}
    if (state or {}).get('generation_status') == 206:
        # Older stores could mark a byte range as the last good list.
        return headers
    etag = (state or {}).get('etag')
    modified = (state or {}).get('last_modified')
    if etag:
        headers['If-None-Match'] = etag
    if modified:
        headers['If-Modified-Since'] = modified
    return headers


def _source_state_row(db, source_id, endpoint_id=''):
    """The stored state of one source, whatever row factory the caller set.

    ``sqlite3.Row``, a plain tuple and a dict row are all read here, because the
    same connection is handed in by the CLI, the API and the tests and each of
    them configures ``row_factory`` its own way.
    """
    cursor = db.execute('SELECT s.*, o.status AS generation_status FROM source_state s '
                        'LEFT JOIN source_generation g ON g.id=s.last_good_generation '
                        'LEFT JOIN source_observation o ON o.id=g.observation_id '
                        'WHERE s.source_id=? AND s.endpoint_id=?',
                        (source_id, endpoint_id or ''))
    row = cursor.fetchone()
    if row is None:
        return None
    if isinstance(row, sqlite3.Row):
        return dict(row)
    if isinstance(row, dict):
        return dict(row)
    return dict(zip([item[0] for item in cursor.description], row))


def _source_state_for_fetch(db, source_id):
    """Recover refusals committed before interrupted source_state writes."""
    state = _source_state_row(db, source_id)
    # The indexed newest observation normally matches the saved state. Stop
    # there so an explicit recovery isn't undone. Only a missing suffix of
    # refusals is relevant, and the backoff saturates after a few attempts.
    rows = db.execute('SELECT ended_at, status, retry_after FROM source_observation '
                      'WHERE source_id=? ORDER BY id DESC LIMIT ?', (source_id, len(SOURCE_BACKOFF_S)))
    missing = []
    for row in rows:
        if isinstance(row, dict):
            row = (row['ended_at'], row['status'], row['retry_after'])
        ended, status, retry = row
        if (ended == (state or {}).get('last_attempt_at') or type(ended) not in (int, float)
                or (status != 429 and status not in http_outcomes.TRANSIENT_TARGET_STATUSES)):
            break
        missing.append((ended, retry))
    for ended, retry in reversed(missing):
        state = state or {}
        failures = (state.get('consecutive_failures') or 0) + 1
        if type(retry) in (int, float) and 0 <= retry <= 253402300799:
            state['retry_after'] = max(retry, state.get('retry_after') or 0)
        state['backoff_until'] = max(ended + _source_backoff_seconds(failures), state.get('retry_after') or 0,
                                     state.get('backoff_until') or 0)
        if failures >= SOURCE_QUARANTINE_AFTER:
            state['quarantine_until'] = max(ended + SOURCE_QUARANTINE_S, state.get('quarantine_until') or 0)
        state.update(consecutive_failures=failures, last_attempt_at=ended)
    return state


def record_source_observation(db, run_id, plan, endpoint_url, *, started_at, ended_at,
                              http_state, parse_state, cache_state, outcome, status=None,
                              attempts=0, pages=0, nbytes=0, received=0, recognized=0,
                              accepted=0, rejected=0, duplicate=0, blocked=0,
                              new_endpoints=0, partial=0, error=None, retryable=False,
                              body_sha256=None, profile_digest=None, retry_after=None):
    """One fetch of one source, with the counters F21 compares sources by.

    Counters are about *this* fetch, not about the source in general: "raw",
    "valid", "duplicate", "new".  A source that offered nothing is recorded as
    a run that delivered nothing, which is a different statement from one that
    was never tried.
    """
    db.execute(
        'INSERT OR REPLACE INTO source_observation(run_id, source_id, endpoint_id, started_at, ended_at,'
        ' http_state, parse_state, cache_state, outcome, status, attempts, pages, bytes, received,'
        ' recognized, accepted, rejected, duplicate, duplicates_existing, blocked, new_endpoints,'
        ' partial, error, retryable, body_sha256, fallback_used, profile_digest, retry_after)'
        ' VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (run_id, plan.source_id, endpoint_url, started_at, ended_at, http_state, parse_state,
         cache_state, outcome, status, int(attempts), int(pages), int(nbytes), int(received),
         int(recognized), int(accepted), int(rejected), int(duplicate), 0, int(blocked),
         int(new_endpoints), 1 if partial else 0, error, 1 if retryable else 0, body_sha256,
         0, profile_digest, retry_after))


def stored_generation(db, source_id, now=None, endpoint_id=''):
    """The last good answer a source gave, with its age, or ``None``.

    Read by the collector when the origin answers ``304 Not Modified``: the
    conditional request proved the stored answer is still current, so the run
    reports that answer instead of an empty one.  ``record_count`` is the number
    the run counted when it was fetched; the age is measured from when it was
    written, so "delivered 51 936, 4 minutes old" is a statement about the
    source and not about this run.
    """
    clock = now or time.time
    try:
        state = _source_state_row(db, source_id, endpoint_id)
        if state is not None and state.get('generation_status') == 206:
            return None
        if state is not None and state.get('last_good_generation'):
            row = db.execute('SELECT id, record_count, created_at FROM source_generation WHERE id=?',
                             (state['last_good_generation'],)).fetchone()
        else:
            row = db.execute('SELECT g.id, g.record_count, g.created_at FROM source_generation g'
                             ' LEFT JOIN source_observation o ON o.id=g.observation_id'
                             ' WHERE g.source_id=? AND g.last_good=1 AND o.status IS NOT 206'
                             ' ORDER BY g.id DESC LIMIT 1',
                             (source_id,)).fetchone()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    created = float(row['created_at'] if isinstance(row, sqlite3.Row) else row[2] or 0)
    return {'generation_id': int(row['id'] if isinstance(row, sqlite3.Row) else row[0]),
            'rows': int(row['record_count'] if isinstance(row, sqlite3.Row) else row[1] or 0),
            'age_seconds': max(0.0, clock() - created) if created else None}


def record_source_generation(db, plan, observation_id, endpoints, *, state, now, endpoint_url=None,
                             profile_digest=None, estimated_bytes=0, metadata=None):
    """An immutable snapshot of what one source offered this time.

    A generation is a record of an answer, not a mutable list: a later fetch
    that fails leaves it alone, which is what "last good" means and what keeps
    a provider outage from wiping a working collection.
    """
    if state in ('304', 'not_modified'):
        # A 304 is a validation of the transport, not a new answer.  Creating a
        # generation here is what made "not modified" look like "delivered
        # nothing" in the source views.
        return None
    if not db.in_transaction:
        db.execute('BEGIN')
    cursor = db.execute(
        'INSERT INTO source_generation(source_id, observation_id, state, active, last_good,'
        ' created_at, record_count, estimated_bytes, profile_digest, endpoint_url)'
        ' VALUES (?,?,?,0,0,?,?,?,?,?)',
        (plan.source_id, observation_id, state, now, len(endpoints), int(estimated_bytes),
         profile_digest, endpoint_url))
    generation = cursor.lastrowid
    metadata = metadata or {}
    db.executemany('INSERT OR IGNORE INTO source_generation_entry(generation_id, endpoint_id,'
                   ' metadata_json) VALUES (?,?,?)',
                   ((generation, schema.endpoint_id(value),
                     json.dumps(metadata[value], ensure_ascii=False) if value in metadata else None)
                    for value in dict.fromkeys(endpoints)))
    db.execute('UPDATE source_generation SET active=0, last_good=0 WHERE source_id=? AND id<>?',
               (plan.source_id, generation))
    db.execute('UPDATE source_generation SET active=1, last_good=1 WHERE id=?', (generation,))
    return generation


def record_source_state(db, plan, endpoint_url, *, now, etag=None, last_modified=None,
                        final_url=None, success=False, error=None, retry_after=None,
                        previous=None, generation=None, not_modified=False, limited=False,
                        feed_digest=None):
    """Cache validators, backoff and quarantine of one source.

    A successful fetch clears the backoff and the quarantine; three failures in
    a row quarantine the source, so a provider that has gone away is asked
    hourly instead of every collection.  The previous generation is kept and
    only promoted to ``last_good`` on a real answer -- a 304 is a validation of
    the transport, not a new one.
    """
    previous = previous or {}
    # 304 is a working transport with a current answer, so it must not spend the
    # failure budget: counting it as a failure quarantined a perfectly healthy
    # source after three collections, and every collection after that stopped
    # asking it at all.
    answered = bool(success or not_modified)
    # A body past the user's own limits came from a working transport: it is
    # neither backed off nor quarantined, so raising the limit takes effect on
    # the next collection.
    healthy = answered or bool(limited)
    failures = 0 if healthy else int(previous.get('consecutive_failures') or 0) + 1
    # Validators describe the body they came with.  Only a body that was read
    # whole may replace them; otherwise a later 304 would vouch for a body
    # that was never stored.  A 304 without validators keeps the stored ones.
    if not_modified:
        etag = etag or previous.get('etag')
        last_modified = last_modified or previous.get('last_modified')
    elif not success:
        etag, last_modified = previous.get('etag'), previous.get('last_modified')
    backoff_until = None
    quarantine_until = None if healthy else previous.get('quarantine_until')
    if not healthy:
        backoff_until = now + _source_backoff_seconds(failures)
        if retry_after is not None:
            backoff_until = max(backoff_until, retry_after)
        if failures >= SOURCE_QUARANTINE_AFTER:
            quarantine_until = now + SOURCE_QUARANTINE_S
    current = previous.get('current_generation')
    last_good = previous.get('last_good_generation')
    if success and generation:
        current, last_good = generation, generation
    values = (plan.source_id, '', final_url or endpoint_url, etag, last_modified, now,
              now if answered else previous.get('last_success_at'),
              now if success else previous.get('last_body_at'),
              now if not_modified else previous.get('last_304_at'),
              current, last_good, failures, backoff_until, quarantine_until,
              None if healthy else retry_after, error,
              feed_digest if success else previous.get('profile_digest'))
    db.execute(
        'INSERT INTO source_state(source_id, endpoint_id, final_url, etag, last_modified,'
        ' last_attempt_at, last_success_at, last_body_at, last_304_at, current_generation,'
        ' last_good_generation, consecutive_failures, backoff_until, quarantine_until, retry_after,'
        ' last_error, profile_digest)'
        ' VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)'
        ' ON CONFLICT(source_id, endpoint_id) DO UPDATE SET'
        ' final_url=excluded.final_url, etag=excluded.etag, last_modified=excluded.last_modified,'
        ' last_attempt_at=excluded.last_attempt_at,'
        ' last_success_at=excluded.last_success_at, last_body_at=excluded.last_body_at,'
        ' last_304_at=excluded.last_304_at, current_generation=excluded.current_generation,'
        ' last_good_generation=excluded.last_good_generation,'
        ' consecutive_failures=excluded.consecutive_failures, backoff_until=excluded.backoff_until,'
        ' quarantine_until=excluded.quarantine_until, retry_after=excluded.retry_after,'
        ' last_error=excluded.last_error, profile_digest=excluded.profile_digest',
        values)


def record_source_identity(db, plan):
    """Family, publisher and dataset of one source.

    ``dataset_group`` is what F21 needs to tell "the same list published twice"
    from "two independent publishers"; without it two byte-identical lists look
    like independent corroboration.
    """
    db.execute('INSERT INTO source_identity(source_id, family_id, publisher_id, metadata_json)'
               ' VALUES (?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET'
               ' family_id=excluded.family_id, publisher_id=excluded.publisher_id,'
               ' metadata_json=excluded.metadata_json',
               (plan.source_id, plan.family_id, plan.publisher_id,
                json.dumps(plan.identity, sort_keys=True)))


def source_contributions(db, source_ids=()):
    """What each source actually contributed, for the source views.

    ``source_management.attach_contributions`` calls this by name and checks
    that it exists, so an exclusive set and a shared set are computed from the
    same numbers on every surface.
    """
    # Latest active generations only: historical answers never inflate the
    # contribution of the current dataset. Legacy rows remain visible as seen.
    ids = list(dict.fromkeys(source_ids)) if source_ids else [
        row[0] for row in db.execute('SELECT DISTINCT source FROM candidate_seen')]
    result = {source_id: {'seen': 0, 'accepted': 0, 'exclusive': 0, 'shared': 0}
              for source_id in ids}
    if not ids:
        return result
    marks = ','.join('?' for _ in ids)
    for source_id, count in db.execute(
            f'SELECT source,COUNT(*) FROM candidate_seen WHERE source IN ({marks}) GROUP BY source', ids):
        result[source_id]['seen'] = count
    rows = db.execute('''WITH current AS (
        SELECT source_id,MAX(id) AS id FROM source_generation WHERE active=1 GROUP BY source_id
    ), entries AS (
        SELECT c.source_id,e.endpoint_id FROM current c
        JOIN source_generation_entry e ON e.generation_id=c.id
    ), counts AS (
        SELECT endpoint_id,COUNT(DISTINCT source_id) AS suppliers FROM entries GROUP BY endpoint_id
    ) SELECT e.source_id,COUNT(*),SUM(c.suppliers=1)
      FROM entries e JOIN counts c ON c.endpoint_id=e.endpoint_id
      GROUP BY e.source_id''')
    for source_id, count, exclusive in rows:
        if source_id in result:
            result[source_id].update(accepted=count, exclusive=exclusive, shared=count-exclusive)
    return result


def _write_source_provenance(db, run_id, plan, url, *, started_at, clock, http_state, parse_state,
                             outcome, status, attempts, pages, nbytes, received, recognized,
                             accepted, rejected, duplicate, blocked, new_endpoints, partial,
                             error, body_sha256, delivered, values, previous, final_url, not_modified,
                             etag=None, last_modified=None, stale=False, metadata=None, retry_after=None,
                             feed_digest=None):
    """Observation, generation and cache state of one fetch, in that order.

    The order matters and is the whole of "last good": the observation is
    written first because the generation points at it, and the state is written
    last because a generation id is what it has to store.  A failed or empty
    fetch writes an observation and touches no generation, so the previous
    answer survives a provider outage -- and reports itself as
    ``stale_last_good`` rather than as a source that delivered nothing.
    """
    ended = clock()
    cache_state = 'not_modified' if not_modified else (
        'last_good' if delivered else ('stale_last_good' if stale else 'none'))
    record_source_observation(
        db, run_id, plan, final_url or url, started_at=started_at, ended_at=ended,
        http_state=http_state, parse_state=parse_state, cache_state=cache_state, outcome=outcome,
        status=status, attempts=attempts, pages=pages, nbytes=nbytes, received=received,
        recognized=recognized, accepted=accepted, rejected=rejected, duplicate=duplicate,
        blocked=blocked, new_endpoints=new_endpoints, partial=partial, error=error,
        body_sha256=body_sha256, retry_after=retry_after)
    observation = db.execute('SELECT id FROM source_observation WHERE run_id=? AND source_id=?'
                             ' AND endpoint_id=?', (run_id, plan.source_id, final_url or url)).fetchone()
    observation_id = observation[0] if observation is not None else None
    generation = None
    if delivered:
        generation = record_source_generation(
            db, plan, observation_id, sorted(values), state=outcome, now=ended,
            endpoint_url=final_url or url, estimated_bytes=nbytes, metadata=metadata)
    # A successful refill can stop halfway through a list. Leave both its
    # health history and the validators of its last full answer untouched.
    if error not in COLLECT_BUDGET_ERRORS and not (partial and error is None):
        record_source_state(db, plan, url, now=ended, etag=etag, last_modified=last_modified,
                            final_url=final_url, success=delivered, error=error, previous=previous,
                            generation=generation, not_modified=not_modified, retry_after=retry_after,
                            limited=error in SOURCE_LIMIT_ERRORS, feed_digest=feed_digest)
    return {'observation_id': observation_id, 'generation_id': generation,
            'cache_state': cache_state, 'outcome': outcome}


def _write_local_candidates(db, batch, collection_id, origin, stamp, meta_has_source, *, membership_candidates=None):
    """Write local files in small SQL statements, preserving first-seen metadata."""
    size = min(256, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) // 5)
    if size < 1:
        raise sqlite3.OperationalError('SQLite variable limit too small')
    pending = iter(batch.items())
    added = 0
    while group := list(islice(pending, size)):
        pairs, members, links = [], [], []
        for proxy, (endpoint, first, last) in group:
            first = stamp if first is None else first
            pairs.extend((proxy, endpoint))
            # A membership verified in this transaction need not be
            # inserted again. A manual member can still lack all the
            # local source records, so keep the other writes independent.
            if membership_candidates is None or endpoint in membership_candidates:
                members.extend((collection_id, endpoint, first, origin))
            links.extend((collection_id, endpoint, origin, first, stamp if last is None else last))

        def marks(pattern, rows=len(group)):
            return ','.join([pattern] * rows)

        addresses = marks('(?,?)')
        db.execute('INSERT OR IGNORE INTO endpoints(canonical,id) VALUES ' + addresses, pairs)
        db.execute('INSERT OR IGNORE INTO candidates(proxy,endpoint_id) VALUES ' + addresses, pairs)
        if members:
            members_added = db.execute(
                'INSERT OR IGNORE INTO membership(collection_id,endpoint_id,added_at,origin) VALUES '
                + marks('(?,?,?,?)', len(members) // 4), members)
            added += members_added.rowcount
        db.execute('INSERT OR IGNORE INTO candidate_seen(proxy,endpoint_id,source) VALUES '
                   + marks("(?,?,'local')"), pairs)
        db.execute('INSERT INTO membership_source(collection_id,endpoint_id,source_id,origin,added_at,last_seen_at) '
                   'VALUES ' + marks("(?,?,'local',?,?,?)") +
                   ' ON CONFLICT(collection_id,endpoint_id,source_id) DO UPDATE SET last_seen_at=excluded.last_seen_at',
                   links)
        if meta_has_source:
            db.execute('INSERT INTO candidate_meta(proxy,country,source) VALUES ' + marks("(?,NULL,'local')") +
                       ' ON CONFLICT(proxy) DO UPDATE SET source=excluded.source WHERE candidate_meta.source IS NULL',
                       pairs[::2])
    return added


async def collect_to_size(db, collection_id, sources, inputs, *, want=0, max_items=None,
                          collector=None, on_checkpoint=None, **options):
    """Top up an existing collection. Resolve feeds only if more members are needed."""
    collection_id = ensure_collection(db, collection_id)

    def size():
        return db.execute('SELECT COUNT(*) FROM membership WHERE collection_id=?',
                          (collection_id,)).fetchone()[0]

    before = size()
    missing = max(0, want - before)
    if want:
        max_items = min(max_items, missing) if max_items is not None else missing
    if max_items == 0:
        # Do not even open a list, resolve the catalogue or touch source health.
        budget = dict(max_items=0, max_requests=options.get('max_requests'),
                      max_bytes=options.get('max_bytes'), requests=0, bytes=0, items=0, exhausted=[])
        result = dict(raw_rows=0, blocked=0, sources_total=0, sources=[], budget=budget,
                      unique=db.execute('SELECT COUNT(*) FROM candidates').fetchone()[0],
                      denylist_error=getattr(options.get('denylist'), 'error', None), budget_exhausted=False)
    else:
        _require_readable_denylist(options.get('denylist'))
        if on_checkpoint is not None:
            def save_progress(counters):
                counters.update(collection_before=before, collection_size=before + counters['added'])
                if want:
                    counters.update(requested=want, goal_met=counters['collection_size'] >= want)
                on_checkpoint(counters)

            options['on_checkpoint'] = save_progress
        if max_items is not None:
            options['max_items'] = max_items
        if want and max_items == missing and (collector is None or collector is collect):
            # A local list can satisfy the goal without even opening the
            # source catalogue. Keep one budget if more input is needed.
            result = await collect(db, (), inputs, collection_id=collection_id,
                                   _refill_sources=sources, **options)
        else:
            result = await (collector or collect)(db, sources(), inputs, collection_id=collection_id, **options)
    after = size()
    result.update(collection_id=collection_id, collection_size=after, collection_before=before,
                  added=result.get('budget', {}).get('items', max(0, after - before)))
    if want:
        result.update(requested=want, goal_met=after >= want,
                      stop_reason='want_reached' if after >= want else 'want_short_endpoint')
    return result


def _collection_specs(urls, plans):
    specs = []
    for value in _dedupe_sources(list(urls or ()) + list(plans or ())):
        kind, url = source_spec(value)
        if isinstance(value, SourcePlan):
            plan = value
        elif isinstance(value, dict):
            plan = source_plan_of(value)
        else:
            plan = plan_of_legacy_spec(value, url, kind)
            if plan is None:
                plan = SourcePlan(source_key(value), url, kind, custom=True, legacy_specs=(value,))
        specs.append((kind, url, plan))
    return specs


def _feed_digest(plan, denylist):
    # A stable catalog ID can acquire a different URL, mirror or parser.
    # Include the effective local rules, never persist the plan itself.
    fields = {name: getattr(plan, name) for name in SourcePlan.__slots__}
    encoded = json.dumps([denylist.digest, fields], sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(encoded.encode()).hexdigest()


async def _matches_local_input(handle, fingerprint, size, expected, expired):
    """Verify on the same descriptor used for parsing if the proof fails."""
    proof = fingerprint.copy()
    # Read at most one byte beyond the committed length, even if the
    # file grows during verification. Yield between chunks for stop-file.
    remaining = size
    while remaining:
        chunk = handle.buffer.read(min(remaining, 256 * 1024))
        if not chunk:
            break
        proof.update(chunk)
        remaining -= len(chunk)
        if remaining:
            await asyncio.sleep(0)
            if expired():
                break
    if not remaining and not handle.buffer.read(1) and proof.hexdigest() == expected:
        return True
    handle.seek(0)
    return False


class _LocalGoalReached(Exception):
    """Stop a refill even in the middle of expanding one line into protocols."""


async def collect(db, urls, inputs, timeout=60, on_progress=None, denylist=None,
                  allow_private_sources=False, detect_protocols=False,
                  max_source_bytes=DEFAULT_SOURCE_MAX_BYTES,
                  max_source_line_bytes=DEFAULT_SOURCE_MAX_LINE_BYTES,
                  max_source_candidates=DEFAULT_SOURCE_MAX_CANDIDATES,
                  max_source_redirects=DEFAULT_SOURCE_MAX_REDIRECTS,
                  collection_id=None, origin='public', allow_private_endpoints=False,
                  plans=None, now=None, record_provenance=True,
                  *, preview=False, bounded_prefix=False, max_pages=DEFAULT_SOURCE_PAGES,
                  sleep=None, sample_limit=50, quiet=False,
                  max_requests=None, max_items=None, max_bytes=None, _refill_sources=None, on_checkpoint=None,
                  _completed_feeds=None, _completed_inputs=None, _batches=None, _keep_completed_page=False):
    """Download every source and put the addresses into one collection.

    ``urls`` is the flat ``--sources`` list; ``plans`` is the same thing after
    the source catalog resolved the user's selection.  Both go through
    :func:`source_spec`, so one fetch path serves both and a catalog entry is
    read by the adapter the catalog names for it.

    What a source offered is recorded, not just consumed: an observation with
    its counters, a generation (an immutable answer), and the cache validators
    plus backoff and quarantine of the next attempt.

    ``preview`` runs the identical fetch/adapter/limit path against a private
    temporary database, so a check of a source can answer every question a real
    collection would and still not touch candidates, provenance or last-good.
    ``bounded_prefix`` is that check's read mode: past the byte budget it keeps
    the prefix it read and reports the truncation as a fact about the *check*,
    where a real collection still refuses the whole body so a public list
    cannot fill memory.

    ``max_requests`` counts all requests, including redirects, retries and
    mirrors. ``max_bytes`` bounds decoded source payload across the run;
    ``max_items`` counts new memberships in the target collection, so existing
    members do not consume a refill's capacity. Zero permits no work in that
    dimension. Exhaustion is reported in ``budget`` and never penalizes the
    source's failure/backoff state.
    """
    if not isinstance(allow_private_sources, bool):
        raise ValueError('allow_private_sources: ожидается bool')
    if not isinstance(allow_private_endpoints, bool):
        raise ValueError('allow_private_endpoints: ожидается bool')
    max_source_bytes = _source_limit(max_source_bytes, 'max_source_bytes', maximum=MAX_SOURCE_BYTES)
    max_source_line_bytes = _source_limit(max_source_line_bytes, 'max_source_line_bytes', maximum=MAX_SOURCE_LINE_BYTES)
    max_source_candidates = _source_limit(max_source_candidates, 'max_source_candidates', maximum=MAX_SOURCE_CANDIDATES)
    max_source_redirects = _source_limit(max_source_redirects, 'max_source_redirects', minimum=0, maximum=MAX_SOURCE_REDIRECTS)
    if max_pages is not None:
        max_pages = _source_limit(max_pages, 'max_pages', minimum=1, maximum=MAX_SOURCE_PAGES)
    for label, value in (('max_requests', max_requests), ('max_items', max_items), ('max_bytes', max_bytes)):
        if value is not None:
            _source_limit(value, label, minimum=0)
    collection_budget = dict(max_requests=max_requests, max_items=max_items, max_bytes=max_bytes,
                             requests=0, items=0, bytes=0, exhausted=[])
    line_limit = min(max_source_line_bytes, max_source_bytes)

    reports = []
    total_rows = 0
    denylist = denylist or Denylist.empty()
    clock = now or time.time
    if preview:
        with tempfile.TemporaryDirectory(prefix='proxy-workbench-preview-') as directory:
            temporary = open_db(Path(directory) / 'preview.sqlite3')
            try:
                answer = await collect(
                    temporary, urls, inputs, timeout, on_progress, denylist, allow_private_sources,
                    detect_protocols, max_source_bytes, max_source_line_bytes, max_source_candidates,
                    max_source_redirects, collection_id=None, origin=origin,
                    allow_private_endpoints=allow_private_endpoints, plans=plans, now=now,
                    record_provenance=record_provenance, bounded_prefix=bounded_prefix,
                    max_pages=max_pages, sleep=sleep, quiet=quiet,
                    max_requests=max_requests, max_items=max_items, max_bytes=max_bytes,
                    _refill_sources=_refill_sources)
            finally:
                sample = [row[0] for row in temporary.execute(
                    'SELECT proxy FROM candidates ORDER BY proxy LIMIT ?', (int(sample_limit),))]
                temporary.close()
        answer['preview'] = True
        answer['sample'] = sample
        answer['limits'] = {'max_bytes': max_source_bytes, 'max_candidates': max_source_candidates}
        return answer
    refill = _refill_sources is not None
    specs = [] if refill else _collection_specs(urls, plans)
    run_id = f'src-{int(clock() * 1000)}-{os.urandom(8).hex()}'
    # Collecting into a named list writes membership there; the public source
    # lists keep filling the public base.  Nothing is ever copied between the two.
    collection_id = ensure_collection(db, collection_id)
    if origin not in schema.COLLECTION_ORIGINS:
        raise ValueError('origin: неизвестное происхождение членства коллекции')
    pending_writes = 0
    active_requests = saved_reports = saved_sources = saved_blocked = saved_reused = 0

    def save_cost():
        nonlocal saved_reports, saved_sources, saved_blocked, saved_reused
        # Source URLs, response content and per-source diagnostics never
        # belong in a worker checkpoint. Include attempts still in flight.
        while saved_reports < len(reports):
            report = reports[saved_reports]
            saved_sources += int('source' in report)
            saved_reused += int('source' in report and report.get('resumed') is True)
            saved_blocked += report.get('blocked', 0)
            saved_reports += 1
        on_checkpoint(dict(requests=collection_budget['requests'], bytes=collection_budget['bytes'],
                           active_requests=active_requests, added=collection_budget['items'],
                           raw_rows=total_rows, blocked=saved_blocked,
                           sources_done=saved_sources, sources_total=len(specs),
                           **({'sources_reused': saved_reused} if saved_reused else {})))

    def publish():
        if on_progress:
            on_progress(dict(phase="collecting", sources_done=sum("source" in r for r in reports),
                             sources_total=len(specs), sources=reports, raw_rows=total_rows,
                             blocked=sum(r.get('blocked', 0) for r in reports),
                             candidates=db.execute("SELECT count(*) FROM candidates").fetchone()[0]))

    local = {}
    local_reserved = None
    parse_local = _local_normalizer(allow_private_endpoints, batch=local)
    window = []
    local_transaction = None
    goal_reached = False
    tasks = []
    if _batches is not None:
        _batches.readers = tasks
        # A check may commit while a list has only delivered a prefix.
        # Save its transport usage on that same connection for CLI runs too.
        if on_checkpoint is not None:
            _batches.collect_cost = save_cost

    def close_local(*, rollback=False):
        nonlocal local_transaction
        if local_transaction and db.in_transaction:
            if local_transaction == 'savepoint':
                if rollback:
                    db.execute('ROLLBACK TO collect_local')
                db.execute('RELEASE collect_local')
            elif rollback:
                db.rollback()
            # commit() below closes a successful stand-alone transaction.
        local_transaction = None

    def flush_local(*, buffer=False):
        nonlocal local_transaction, local_reserved, count, invalid, blocked, check_early
        if not window and not local:
            return
        # A membership lookup can now precede its write by several event
        # loop turns. Reserve the writer before reading so a concurrent
        # commit cannot invalidate the snapshot while we buffer duplicates.
        if not local_transaction:
            if db.in_transaction:
                db.execute('SAVEPOINT collect_local')
                local_transaction = 'savepoint'
                # The caller may have opened a deferred transaction. Put
                # the first window on disk before yielding in that case.
                buffer = False
            else:
                db.execute('BEGIN IMMEDIATE')
                local_transaction = 'transaction'
        overflow = False
        if window:
            # None means the batch fits without any membership lookups.
            # In a narrow window reserve only the IDs still to be inserted.
            if local_reserved is None:
                local_reserved = set()
            remaining = max_items - collection_budget['items'] - len(local_reserved)
            before = remaining
            # A name retained from an earlier window has already been
            # charged if new. Its next occurrence only updates last_seen.
            addresses = dict.fromkeys(entry[0] for entry in window if entry[0] not in local)
            endpoints = {address: schema.endpoint_id(address) for address in addresses}
            known = set()
            if endpoints and (buffer or len(endpoints) > remaining or (refill and len(endpoints) == remaining)):
                ids = list(endpoints.values())
                size = max(1, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 1)
                for start in range(0, len(ids), size):
                    chunk = ids[start:start + size]
                    marks = ','.join('?' * len(chunk))
                    known.update(row[0] for row in db.execute(
                        f'SELECT endpoint_id FROM membership WHERE collection_id=? AND endpoint_id IN ({marks})',
                        (collection_id, *chunk)))
            for proxy, line_number, bad, denied, position in window:
                prior = local.get(proxy)
                if prior is None:
                    endpoint = endpoints[proxy]
                    if endpoint not in known:
                        if not remaining:
                            # The report includes the first excess address's
                            # line, never any lookahead or its timestamps.
                            count, invalid, blocked = line_number, bad, denied
                            collection_budget['bytes'] = position
                            overflow = True
                            break
                        remaining -= 1
                        local_reserved.add(endpoint)
                    first = clock()
                    local[proxy] = endpoint, first, first
                else:
                    local[proxy] = prior[0], prior[1], clock()
                if refill and remaining == 0:
                    # The bounded lookahead can include duplicates and invalid
                    # lines after the match. Do not count them or update their dates.
                    count, invalid, blocked = line_number, bad, denied
                    collection_budget['bytes'] = position
                    break
            window.clear()
            if buffer and not overflow and len(local) <= LOCAL_WRITE_WINDOW and not (refill and remaining == 0):
                check_early = refill and remaining < before
                return
        if local:
            stamp = clock() if max_items is None else None
            added = _write_local_candidates(db, local, collection_id, origin, stamp, meta_has_source,
                                            membership_candidates=local_reserved)
            collection_budget['items'] += added
            local.clear()
            local_reserved = None
            if refill:
                if collection_budget['items'] >= max_items:
                    raise _LocalGoalReached
                # Check as soon as the remaining slots could be full. During
                # a long run of existing members, keep using batched lookups.
                check_early = added > 0
        if overflow:
            _collection_budget_error(collection_budget, 'SOURCE_ITEM_BUDGET')

    def queue_local(proxy):
        nonlocal pending_writes
        remaining = None if max_items is None else max_items - collection_budget['items'] - len(local_reserved or ())
        if remaining is not None and remaining < LOCAL_ITEM_WINDOW:
            window.append((proxy, count, invalid, blocked, collection_budget['bytes']))
        else:
            prior = local.get(proxy)
            if prior is None:
                stamp = clock() if max_items is not None else None
                local[proxy] = schema.endpoint_id(proxy), stamp, stamp
            elif max_items is not None:
                local[proxy] = prior[0], prior[1], clock()
        pending_writes += 1
        if pending_writes >= COLLECT_WRITE_BATCH:
            commit()
        elif window:
            if len(window) >= LOCAL_ITEM_WINDOW or (check_early and len(window) >= remaining):
                flush_local(buffer=True)
        elif remaining is not None and (len(local) >= remaining or len(local) > LOCAL_WRITE_WINDOW):
            flush_local()
        return 'accepted'

    known_members = set()

    def prefetch_members(rows, index, *, replay=False):
        # A long known prefix can precede a one-item refill. Look ahead only
        # within the current write transaction, without accepting any rows.
        if len(pending) + len(rows) - index <= max_items - collection_budget['items']:
            return
        known_members.clear()
        batch = rows[index:index + LOCAL_ITEM_WINDOW]
        ids = [row[0] if replay else schema.endpoint_id(row) for row in batch]
        if not db.in_transaction:
            db.execute('BEGIN')
        size = max(1, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 1)
        for start in range(0, len(ids), size):
            chunk = ids[start:start + size]
            marks = ','.join('?' * len(chunk))
            known_members.update(row[0] for row in db.execute(
                f'SELECT endpoint_id FROM membership WHERE collection_id=? AND endpoint_id IN ({marks})',
                (collection_id, *chunk)))

    def queue_candidate(proxy, country=None, source=None, seen=None):
        nonlocal pending_writes
        endpoint = schema.endpoint_id(proxy)
        # Until the batch could fill the remaining slots, every row fits
        # even if all of them are new. Beyond that point only known members
        # can join it without first settling the actual cost of its prefix.
        if (max_items is not None and len(pending) >= max_items - collection_budget['items']
                and endpoint not in known_members):
            flush()
            # The prefix itself may have added this address.
            if collection_budget['items'] >= max_items and not db.execute(
                    'SELECT 1 FROM membership WHERE collection_id=? AND endpoint_id=?',
                    (collection_id, endpoint)).fetchone():
                if refill:
                    # Trim the source without exhausting a hard run budget.
                    raise SourceFetchError('SOURCE_ITEM_BUDGET')
                _collection_budget_error(collection_budget, 'SOURCE_ITEM_BUDGET')
        if not (isinstance(country, str) and geoip.COUNTRY_CODE.fullmatch(country.upper())):
            country = None
        pending.append((proxy, endpoint, country and country.upper(), source,
                        seen if source else None))
        pending_writes += 1
        if len(pending) >= COLLECT_WRITE_BATCH:
            flush()
        if pending_writes >= COLLECT_WRITE_BATCH:
            commit()
        return 'accepted'

    def add(value, protocol='http', country=None, source=None, public_only=True, seen=None):
        value = value.strip()
        raw = value if '://' in value else protocol+'://'+value
        # A remote source never gets to name a hostname or a private address,
        # whatever the flag says: only a list the user handed over locally does.
        if source == 'local' and seen is None:
            proxy = parse_local(raw)
        else:
            proxy = normalize(raw) if public_only else normalize_custom(raw)
        if not proxy:
            return 'invalid'
        if denylist.match(proxy):
            return 'blocked'
        if source == 'local' and seen is None:
            return queue_local(proxy)
        if seen is not None and proxy in seen['values']:
            seen['duplicate'] += 1
            return 'accepted'
        if seen is not None and seen.get('defer'):
            # A streamed response can break after thousands of complete lines.
            # Keep its candidates aside until the HTTP body finishes; a retry
            # may return a different list and must not leave the broken prefix
            # in the collection or its source provenance.
            seen['values'].add(proxy)
            seen['staged'].append(proxy)
            if country is not None:
                seen['staged_country'][proxy] = country
            return 'accepted'
        outcome = queue_candidate(proxy, country, source, seen)
        if source and seen is not None:
            seen['values'].add(proxy)
        return outcome

    pending = []
    country_columns = [name for name in ('country', 'country_at', 'country_source')
                       if name in endpoint_columns(db)]
    meta_has_source = 'source' in meta_columns(db)

    def flush():
        """Write the buffered addresses with one statement per table.

        The same rows and the same conflict rules as one address at a time,
        in a single short transaction: a row-by-row writer spent most of a
        large collection in SQLite call overhead and page writes.
        """
        nonlocal pending
        if not pending:
            return
        rows, pending = pending, []
        ids = list(dict.fromkeys(row[1] for row in rows))
        existing = set()
        size = 500 if max_items is None else min(500, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER))
        for start in range(0, len(ids), size):
            chunk = ids[start:start + size]
            existing.update(row[0] for row in db.execute(
                f'SELECT id FROM endpoints WHERE id IN ({",".join("?" * len(chunk))})', chunk))
        for _proxy, endpoint, _country, source, seen in rows:
            if endpoint not in existing:
                existing.add(endpoint)
                if seen is not None:
                    seen['new'] = seen.get('new', 0) + 1
        # Keep capped observations in arrival order even when writes are sorted.
        stamps = {endpoint: clock() for endpoint in ids} if max_items is not None else {}
        # Key order keeps the B-tree writes local; the conflict rules do not
        # depend on the order within one batch.
        rows.sort(key=lambda row: row[1])
        # The migrated connection uses autocommit; one explicit transaction
        # per batch keeps the write lock short for other GUI writers.
        if not db.in_transaction:
            db.execute('BEGIN')
        stamp = clock() if max_items is None else None
        # One endpoint entity per canonical address; the collection membership
        # is the scope, and the legacy ``candidates`` row keeps the old readers
        # working.
        db.executemany('INSERT OR IGNORE INTO endpoints(id, canonical) VALUES (?,?)',
                       [(endpoint, proxy) for proxy, endpoint, *_ in rows])
        if country_columns:
            # A publisher's country claim is written when there is one; a list
            # without countries leaves what an earlier source or import said.
            values = {'country': None, 'country_at': time.time(), 'country_source': 'source'}
            assignments = ', '.join(f'"{name}" = ?' for name in country_columns)
            db.executemany(f'UPDATE endpoints SET {assignments} WHERE id = ?',
                           [[country if name == 'country' else values[name] for name in country_columns]
                            + [endpoint] for _proxy, endpoint, country, *_ in rows if country])
        db.executemany('INSERT OR IGNORE INTO candidates(proxy, endpoint_id) VALUES (?, ?)',
                       [(proxy, endpoint) for proxy, endpoint, *_ in rows])
        before_membership = db.total_changes
        # ``db.add_member``, set-based.
        db.executemany('INSERT OR IGNORE INTO membership(collection_id, endpoint_id, added_at, origin)'
                       ' VALUES (?,?,?,?)', [(collection_id, endpoint, stamps.get(endpoint, stamp), origin)
                                             for _proxy, endpoint, *_ in rows])
        collection_budget['items'] += db.total_changes - before_membership
        sourced = [row for row in rows if row[3]]
        if sourced:
            # How many lists offer an address: rare ones are less crowded and tend to live longer.
            db.executemany('INSERT OR IGNORE INTO candidate_seen(proxy, source, endpoint_id) VALUES (?, ?, ?)',
                           [(proxy, source, endpoint) for proxy, endpoint, _country, source, _seen in sourced])

            def source_links(replay):
                for _proxy, endpoint, _country, source, seen in sourced:
                    if bool((seen or {}).get('replay')) == replay:
                        observed = stamps.get(endpoint, stamp)
                        yield collection_id, endpoint, source, origin, observed, observed

            db.executemany('INSERT OR REPLACE INTO membership_source(collection_id, endpoint_id, source_id,'
                           ' origin, added_at, last_seen_at) VALUES (?,?,?,?,?,?)'
                           ' ON CONFLICT(collection_id, endpoint_id, source_id) DO UPDATE SET'
                           ' last_seen_at=excluded.last_seen_at', source_links(False))
            # A replayed generation (a 304) restores what is missing and leaves
            # the rest as it was: nothing was seen again, so nothing is dated.
            db.executemany('INSERT OR IGNORE INTO membership_source(collection_id, endpoint_id, source_id,'
                           ' origin, added_at, last_seen_at) VALUES (?,?,?,?,?,?)', source_links(True))
        # ``record_candidate_meta``, set-based.
        if meta_has_source:
            db.executemany('''INSERT INTO candidate_meta(proxy, country, source) VALUES (?, ?, ?)
                ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country),
                source=COALESCE(candidate_meta.source, excluded.source)''',
                           [(proxy, country, source) for proxy, _endpoint, country, source, _seen in rows
                            if country or source])
        else:
            db.executemany('''INSERT INTO candidate_meta(proxy, country) VALUES (?, ?)
                ON CONFLICT(proxy) DO UPDATE SET country=COALESCE(excluded.country, candidate_meta.country)''',
                           [(proxy, country) for proxy, _endpoint, country, *_ in rows if country])

    def commit():
        nonlocal pending_writes, goal_reached
        flush_local()
        close_local()
        flush()
        if _batches is not None:
            # Drain pending verdicts alongside their observations before
            # a failed collection checkpoint can roll both back.
            _batches.before_commit()
        if on_checkpoint is not None:
            save_cost()
        db.commit()
        if _batches is not None and pending_writes:
            _batches.ready.set()
        known_members.clear()
        pending_writes = 0
        # Only committed new memberships count. Stop siblings before they
        # can take a released HTTP slot, retry, or start another page.
        if refill and not goal_reached and collection_budget['items'] >= max_items:
            goal_reached = True
            current = asyncio.current_task()
            for task in tasks:
                if task is not current and not task.done():
                    task.cancel()

    def add_detected(value, source=None, public_only=True, seen=None):
        """Unlabeled addresses are tried as every protocol; the checks show which one works."""
        value = value.strip()
        if '://' in value:
            return add(value, source=source, public_only=public_only, seen=seen)
        outcomes = [add(value, protocol, source=source, public_only=public_only, seen=seen)
                    for protocol in DETECT_PROTOCOLS]
        return next((o for o in ('accepted', 'blocked') if o in outcomes), 'invalid')

    def collection_deadline_expired():
        if (_batches is not None and _batches.deadline is not None
                and time.monotonic() >= _batches.deadline):
            _batches.stop_readers('DEADLINE_EXCEEDED')
            return True
        return False

    if not refill or inputs:
        publish()
    for input_index, path in enumerate(inputs, 1):
        if collection_deadline_expired():
            break
        if input_index > 1:
            await asyncio.sleep(0)
        count = invalid = blocked = 0
        input_error = None
        check_early = refill
        input_key = str(input_index)
        fingerprint = None
        start_bytes = collection_budget['bytes']
        try:
            # Validate UTF-8 per line. A broken byte beyond a budget boundary
            # must not fail the accepted prefix when the text reader buffers ahead.
            with Path(path).open(encoding='utf-8', errors='surrogateescape', newline='') as handle:
                if _completed_inputs is not None and handle.seekable():
                    info = os.fstat(handle.fileno())
                    if stat.S_ISREG(info.st_mode):
                        rules = ['local-v1', input_index, denylist.digest, allow_private_endpoints,
                                 detect_protocols, line_limit, max_source_candidates]
                        fingerprint = hashlib.sha256(json.dumps(rules).encode())
                        saved = _completed_inputs.get(input_key)
                        if saved and saved[0] == info.st_size:
                            if await _matches_local_input(handle, fingerprint, *saved, collection_deadline_expired):
                                reports.append(dict(input=f'local-input-{input_index}', rows=0, invalid=0,
                                                    blocked=0, complete=True, error=None, resumed=True))
                                continue
                            if collection_deadline_expired():
                                break
                if _completed_inputs is not None:
                    _completed_inputs.pop(input_key, None)
                # Bound allocation before reading a possibly unterminated line.
                # The extra character distinguishes a full line from a longer one.
                def read_line():
                    limit = line_limit if max_bytes is None else min(line_limit, max_bytes - collection_budget['bytes'])
                    return handle.readline(limit + 1)

                for position, line in enumerate(iter(read_line, '')):
                    if position and position % 1024 == 0:
                        # Let stop-file and job cancellation run between chunks,
                        # even when every input is a duplicate or a comment.
                        await asyncio.sleep(0)
                        if collection_deadline_expired():
                            input_error = 'SOURCE_DEADLINE'
                            break
                    if window and position % LOCAL_ITEM_WINDOW == 0:
                        flush_local(buffer=True)
                    raw = None if line.isascii() else line.encode('utf-8', errors='surrogateescape')
                    size = len(line) if raw is None else len(raw)
                    if max_bytes is not None and size > max_bytes - collection_budget['bytes']:
                        flush_local()
                    _collection_body_budget(collection_budget, size)
                    if raw is not None:
                        try:
                            raw.decode('utf-8')
                        except UnicodeDecodeError:
                            if window:
                                flush_local()
                            raise
                    if size > line_limit:
                        if window:
                            flush_local()
                        raise SourceFetchError('SOURCE_LINE_TOO_LARGE')
                    if fingerprint is not None:
                        # newline='' preserves CR/LF and the first line still
                        # includes the BOM. Hash exactly what was admitted.
                        fingerprint.update(line.encode() if raw is None else raw)
                    if not position:
                        line = line.removeprefix('\ufeff')
                    line = _local_address(line)
                    if not line:
                        continue
                    if count >= max_source_candidates:
                        if window:
                            flush_local()
                        raise SourceFetchError('SOURCE_CANDIDATE_LIMIT')
                    count += 1
                    outcome = (add_detected(line, source='local', public_only=not allow_private_endpoints)
                               if detect_protocols else add(line, source='local',
                                                            public_only=not allow_private_endpoints))
                    invalid += outcome == 'invalid'
                    blocked += outcome == 'blocked'
            flush_local()
        except _LocalGoalReached:
            goal_reached = True
        except SourceFetchError as exc:
            if exc.code not in COLLECT_BUDGET_ERRORS:
                close_local(rollback=True)
                raise
            input_error = exc.code
        except BaseException:
            close_local(rollback=True)
            raise
        report = dict(input=f'local-input-{input_index}', rows=count, invalid=invalid,
                      blocked=blocked, complete=input_error is None and not goal_reached, error=input_error)
        if goal_reached:
            report['stop_reason'] = 'want_reached'
        if report['complete'] and fingerprint is not None:
            _completed_inputs[input_key] = [collection_budget['bytes'] - start_bytes, fingerprint.hexdigest()]
        reports.append(report)
        total_rows += count
        commit()
        if input_error or goal_reached:
            break
    if refill and not goal_reached and not collection_budget['exhausted']:
        specs = _collection_specs(_refill_sources(), plans)
        publish()
    if _completed_feeds is not None:
        # The worker and CLI pass this set. Retire obsolete plans,
        # and count exact matches without touching source health or HTTP.
        digests = [_feed_digest(plan, denylist) for _, _, plan in specs]
        _completed_feeds.intersection_update(digests)
    gate = asyncio.Semaphore(8)
    # After an interruption every current list can already be committed.
    # Preserve the individual resume records without building an HTTP client.
    needs_transport = specs and (_completed_feeds is None or any(key not in _completed_feeds for key in digests))
    transport = (httpx.AsyncClient(trust_env=False, verify=TLS, follow_redirects=False, timeout=15)
                 if needs_transport else contextlib.nullcontext())
    async with transport as client:
        async def fetch(index, kind, url, plan=None):
            from . import source_adapters
            nonlocal total_rows
            plan = plan or SourcePlan(source_key(url), url, kind, custom=True)
            if kind in CATALOG_ADAPTER_KINDS and not plan.profile:
                # The string named a catalog format but carried no profile.
                # ``source_adapters`` ships a documented ``generic-v1`` profile
                # for each of the four, so the format is readable and the only
                # thing missing was a name; refusing here made
                # ``source add --source-format json-records`` produce a source
                # the collector then declined to fetch.  A format the adapters
                # do not know still ends up here with no profile, because
                # ``source_spec`` refuses unknown kinds earlier.
                plan.profile = {'kind': kind, 'profile': 'generic-v1', 'config': {}}
            if record_provenance:
                # The identity a previous flat run wrote under the spec hash
                # belongs to this catalog source, and the move is made before
                # the network so it is visible even when the fetch fails.
                adopt_legacy_membership(db, plan)
            key = plan.source_id
            count = invalid = blocked = pages = attempts = 0
            candidate_count = 0
            endpoint_count = 0
            budget = {'used': 0}
            error = None
            started_at = clock()
            state = _source_state_for_fetch(db, key) if record_provenance else None
            # The worker must refetch after a plan or local rule changes.
            # Legacy collectors share validators by catalog ID.
            feed_digest = digests[index - 1] if _completed_feeds is not None else None
            previous_digest = (state or {}).get('profile_digest')
            changed_plan = feed_digest and previous_digest and previous_digest != feed_digest
            seen = {'values': set(), 'new': 0, 'duplicate': 0, 'metadata': {},
                    'defer': False, 'staged': [], 'staged_country': {}}
            received = recognized = status_code = 0
            reject_reasons = {}
            body_digest = None
            final_url = url
            not_modified = False
            whole_feed = True
            fallback_used = False
            retry_after = None
            parse_state = 'pending'
            http_state = 'not_run'
            response_etag = None
            response_modified = None
            if record_provenance:
                record_source_identity(db, plan)
            # A quarantined source is not asked at all: three failures in a row
            # means the provider is gone, and asking again every collection
            # spends the budget of the sources that are alive.
            if state and (state.get('quarantine_until') or 0) > clock():
                reports.append(dict(source=index, source_id=key, rows=0, invalid=0, blocked=0,
                                    pages=0, attempts=0, complete=False, format=kind,
                                    error='SOURCE_QUARANTINED',
                                    quarantine_until=state.get('quarantine_until'),
                                    next_attempt_at=state.get('quarantine_until')))
                commit()
                publish()
                return
            next_attempt = max((state or {}).get('backoff_until') or 0,
                               (state or {}).get('retry_after') or 0)
            if next_attempt > clock():
                cached = stored_generation(db, key, clock)
                reports.append(dict(source=index, source_id=key, rows=0, invalid=0, blocked=0,
                                    accepted=0, recognized=0, rejected=0, pages=0, attempts=0,
                                    complete=False, format=kind, error='SOURCE_BACKOFF',
                                    http_state='not_attempted', parse_state='not_run',
                                    cache_state='stale_last_good' if cached else 'none',
                                    outcome='unavailable', retry_after=(state or {}).get('retry_after'),
                                    next_attempt_at=next_attempt))
                commit()
                publish()
                return

            def reapply_generation(generation_id):
                """Write a stored generation into the target collection again.

                The same writer as a fetched list -- denylist, item budget and
                per-source membership included -- but on a counter of its own:
                nothing was read, so the report's read counters stay at zero.
                """
                replay = {'values': set(), 'new': 0, 'duplicate': 0, 'metadata': {}, 'replay': True}
                after = ''
                while True:
                    # Keyset pages, each read whole before it is written: the
                    # writer commits, and a statement still reading across a
                    # commit is not something to rely on.
                    rows = db.execute('SELECT g.endpoint_id, e.canonical FROM source_generation_entry g'
                                      ' JOIN endpoints e ON e.id=g.endpoint_id'
                                      ' WHERE g.generation_id=? AND g.endpoint_id>?'
                                      ' ORDER BY g.endpoint_id LIMIT ?',
                                      (generation_id, after, COLLECT_WRITE_BATCH)).fetchall()
                    if not rows:
                        return
                    after = rows[-1][0]
                    for index, (_endpoint, canonical) in enumerate(rows):
                        if max_items is not None and index % LOCAL_ITEM_WINDOW == 0:
                            prefetch_members(rows, index, replay=True)
                        add(canonical, source=key, seen=replay)

            def attempt_checkpoint():
                """The per-source counters a page read starts from."""
                # Only a streamed list adds addresses while it is being read;
                # a document is parsed after its read succeeded.
                streamed = kind not in CATALOG_ADAPTER_KINDS and kind != 'geonode'
                return (dict(budget), count, invalid, blocked, recognized, candidate_count,
                        endpoint_count, seen['duplicate'], set(seen['values']) if streamed else None)

            def restore_attempt(checkpoint):
                nonlocal count, invalid, blocked, recognized, candidate_count, endpoint_count, parse_state
                (saved_budget, count, invalid, blocked, recognized, candidate_count,
                 endpoint_count, seen['duplicate'], values) = checkpoint
                budget.clear()
                budget.update(saved_budget)
                seen['staged'].clear()
                seen['staged_country'].clear()
                if values is not None:
                    seen['values'] = set(values)
                if parse_state == 'empty':
                    parse_state = 'pending'

            def publish_staged():
                """Publish only a fully read streamed attempt's candidates."""
                staged = seen['staged']
                if not staged:
                    return
                index = 0
                try:
                    for index, proxy in enumerate(staged):
                        if max_items is not None and index % LOCAL_ITEM_WINDOW == 0:
                            prefetch_members(staged, index)
                        queue_candidate(proxy, seen['staged_country'].get(proxy), key, seen)
                except SourceFetchError:
                    # An item budget may stop publication halfway through.
                    # The accepted counter must describe the stored prefix.
                    seen['values'].difference_update(staged[index:])
                    raise
                finally:
                    seen['staged'] = []
                    seen['staged_country'].clear()

            def consume_candidate():
                nonlocal candidate_count
                if candidate_count >= max_source_candidates:
                    raise SourceFetchError('SOURCE_CANDIDATE_LIMIT')
                candidate_count += 1

            line_config = ((plan.profile or {}).get('config') or {}) if kind == 'line' else {}
            # The catalog's `line` adapter carries the flat format it replaced
            # in `legacy_kind`; that is how a line of the list is read.
            line_kind = line_config.get('legacy_kind') if kind == 'line' else kind

            def consume_line(raw):
                nonlocal count, invalid, blocked, recognized
                if line_kind == 'text':
                    # Web pages may use any encoding and are mostly markup: keep only addresses.
                    for address in loose_addresses(raw.decode('utf-8', errors='replace')):
                        consume_candidate()
                        count += 1
                        recognized += 1
                        outcome = add(address, source=key, seen=seen)
                        invalid += outcome == 'invalid'
                        blocked += outcome == 'blocked'
                    return
                try:
                    line = raw.decode('utf-8')
                except UnicodeDecodeError as exc:
                    raise SourceFetchError('SOURCE_INVALID_UTF8') from exc
                if not line.strip() or line.lstrip().startswith('#'):
                    return
                if '#' in line:
                    # "1.2.3.4:8080 # HTTP [ID]": a trailing comment is a note.
                    line = INLINE_COMMENT.split(line, 1)[0].rstrip()
                consume_candidate()
                count += 1
                recognized += 1
                if line_kind == 'http-fields':
                    match = HTTP_FIELDS_LINE.fullmatch(line.strip())
                    outcome = add(match[1], source=key, seen=seen) if match else 'invalid'
                elif kind == 'auto':
                    outcome = add_detected(line, source=key, seen=seen)
                elif kind in SCHEMES:
                    outcome = add(line, kind, source=key, seen=seen)
                elif kind == 'line':
                    # The catalog's `line` adapter means a plain list of
                    # addresses, and its own record says how to read one: the
                    # protocol the list publishes, whether the address is only
                    # the first token of a line that also carries a note, and
                    # whether the list is unlabelled.  Reading the record
                    # instead of assuming HTTP is what makes a SOCKS5 list
                    # arrive as SOCKS5 rather than as 5000 unusable HTTP rows.
                    config = line_config
                    if config.get('line_address') == 'first-token':
                        # "address<tab>free-form note" is the one shape a line
                        # list uses; only the leading token is the address.
                        line = line.split(None, 1)[0]
                    if config.get('legacy_kind') == 'auto' or config.get('default_protocol') == 'auto':
                        outcome = add_detected(line, source=key, seen=seen)
                    else:
                        outcome = add(line, config.get('default_protocol') or 'http',
                                      source=key, seen=seen)
                else:
                    outcome = add(line, kind, source=key, seen=seen)
                invalid += outcome == 'invalid'
                blocked += outcome == 'blocked'

            def consume_record(record):
                nonlocal count, invalid, blocked, recognized, endpoint_count
                protocols = []
                if isinstance(record, dict) and isinstance(record.get('protocols', []), list):
                    protocols = [protocol for protocol in record['protocols']
                                 if protocol in ('http', 'https', 'socks4', 'socks5')]
                if endpoint_count + len(protocols) > max_source_candidates:
                    raise SourceFetchError('SOURCE_CANDIDATE_LIMIT')
                consume_candidate()
                count += 1
                recognized += 1
                accepted = False
                blocked_here = False
                if isinstance(record, dict):
                    host = str(record.get('ip', ''))
                    if ':' in host and not host.startswith('['):
                        host = '['+host+']'
                    for protocol in protocols:
                        # GeoNode https denotes CONNECT capability.
                        endpoint_count += 1
                        outcome = add(f"{host}:{record.get('port')}", 'http' if protocol == 'https' else protocol,
                                      record.get('country'), key, seen=seen)
                        accepted = accepted or outcome == 'accepted'
                        blocked_here = blocked_here or outcome == 'blocked'
                if not accepted:
                    blocked += blocked_here
                    invalid += not blocked_here

            def consume_adapter_records(result):
                """Feed ``source_adapters`` records into the one membership writer.

                The adapter decides what an address is (and what the publisher
                *claims* about it); normalization, the denylist and the
                collection stay here, so an adapter can never write straight
                into the database or add a private address.
                """
                nonlocal count, invalid, blocked, recognized
                for record in result.get('records') or ():
                    if isinstance(record, str):
                        candidates, country = [record], None
                        declared = {}
                    elif isinstance(record, dict):
                        # `source_adapters` returns a normalized record: `values`
                        # are the addresses it read and `value` is the same
                        # address without its protocol.  Only `values` are
                        # stored.  Adding `value` as well would invent an HTTP
                        # proxy in front of every SOCKS record, so a SOCKS-only
                        # list would deliver twice its size and half of it would
                        # not exist.  `declared` is what the *publisher* claimed;
                        # a claim is stored as a claim
                        # (`country_source='source'`), never as a measurement.
                        candidates = [item for item in (record.get('values') or ()) if item]
                        if not candidates and record.get('value'):
                            candidates = [record['value']]
                        declared = record.get('declared') if isinstance(record.get('declared'), dict) else {}
                        country = declared.get('country') or record.get('country')
                    else:
                        continue
                    if not candidates:
                        continue
                    consume_candidate()
                    count += 1
                    recognized += 1
                    outcomes = []
                    for candidate in candidates:
                        scheme = str(candidate).split('://')[0] if '://' in str(candidate) else None
                        protocol = scheme if scheme in SCHEMES else 'http'
                        outcome = add(candidate, protocol, country, key, seen=seen)
                        outcomes.append(outcome)
                        if outcome == 'accepted' and declared:
                            canonical = normalize(candidate if '://' in candidate else protocol + '://' + candidate)
                            seen['metadata'][canonical] = {'origin': 'source_claimed', **declared}
                    outcome = next((o for o in ('accepted', 'blocked') if o in outcomes), 'invalid')
                    invalid += outcome == 'invalid'
                    blocked += outcome == 'blocked'
                    if outcome == 'invalid':
                        reject_reasons['not_a_public_proxy'] = reject_reasons.get('not_a_public_proxy', 0) + 1
                # Records the adapter read and refused on sight -- a URL with
                # credentials, a row without a port -- are rejections too.  A
                # report that counted only what the barrier refused would say a
                # list of unusable rows was empty.
                for name, number in (result.get('rejects') or {}).items():
                    if isinstance(number, int) and number > 0:
                        reject_reasons[name] = reject_reasons.get(name, 0) + number
                        invalid += number

            # A return expression runs before the response's async __aexit__.
            # None is itself a valid result for a streamed list or a 304.
            unread = object()
            page_result = unread

            def received_page(data=None):
                nonlocal page_result
                page_result = data
                return data

            async def request_source(request_url, expected_page=None, headers=None):
                nonlocal attempts
                current_url = request_url
                for redirect_count in range(max_source_redirects + 1):
                    # Preparing source identity, a redirect or waiting for the
                    # transport semaphore may have used the remaining time.
                    if collection_deadline_expired():
                        raise asyncio.CancelledError
                    for limit_name, used_name, code in (
                            ('max_items', 'items', 'SOURCE_ITEM_BUDGET'),
                            ('max_bytes', 'bytes', 'SOURCE_BYTE_BUDGET'),
                            ('max_requests', 'requests', 'SOURCE_REQUEST_BUDGET')):
                        limit = collection_budget[limit_name]
                        if limit is not None and collection_budget[used_name] >= limit:
                            _collection_budget_error(collection_budget, code)
                    if 'SOURCE_BYTE_BUDGET' in collection_budget['exhausted']:
                        _collection_budget_error(collection_budget, 'SOURCE_BYTE_BUDGET')
                    collection_budget['requests'] += 1
                    attempts += 1
                    async with _source_stream(client, current_url, allow_private_sources,
                                              headers=headers) as response:
                        status = response.status_code
                        # The validators the *response* carries are what make the
                        # next conditional request possible; a digest of the body
                        # is a different thing and would never match.
                        nonlocal response_etag, response_modified, status_code, retry_after
                        status_code = status
                        if status == 206:
                            budget['partial_content'] = True
                        response_etag = response.headers.get('etag')
                        response_modified = response.headers.get('last-modified')
                        if status == 304:
                            if changed_plan:
                                raise SourceFetchError('SOURCE_HTTP_ERROR')
                            # A 304 is a validation of the transport, not an
                            # answer: nothing is parsed and, further down, no
                            # new generation is written.
                            nonlocal not_modified, final_url
                            not_modified = True
                            final_url = current_url
                            return received_page()
                        if status in SOURCE_REDIRECT_STATUSES:
                            location = response.headers.get('location')
                            location = location.strip() if isinstance(location, str) else location
                            if not location:
                                raise SourceFetchError('SOURCE_REDIRECT_INVALID')
                            if redirect_count >= max_source_redirects:
                                raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')
                            try:
                                next_url = urljoin(current_url, location)
                                current_parsed, _, _ = _parse_source_url(current_url)
                                next_parsed, _, _ = _parse_source_url(next_url)
                            except (TypeError, ValueError) as exc:
                                raise SourceFetchError('SOURCE_URL_INVALID') from exc
                            if current_parsed.scheme == 'https' and next_parsed.scheme != 'https':
                                raise SourceFetchError('SOURCE_REDIRECT_DOWNGRADE')
                            current_url = next_url
                            continue
                        if 300 <= status < 400:
                            raise SourceFetchError('SOURCE_REDIRECT_INVALID')
                        if status == 429 or status in http_outcomes.TRANSIENT_TARGET_STATUSES:
                            from . import sourcedesk
                            retry_after = sourcedesk.retry_after_from_response(response.headers, now=clock())
                            if status == 429:
                                raise SourceFetchError('SOURCE_RATE_LIMITED')
                            if retry_after is not None and retry_after > clock():
                                raise SourceFetchError('SOURCE_HTTP_ERROR')
                        response.raise_for_status()
                        if kind in CATALOG_ADAPTER_KINDS:
                            # The catalog formats are documents, not streams: the
                            # adapter needs the whole page, and its own byte
                            # budget is applied by `_read_bounded_body`.
                            nonlocal parse_state
                            body = await _read_bounded_body(response, budget, max_source_bytes,
                                                            keep_prefix=bounded_prefix, collection_budget=collection_budget)
                            if not body.strip():
                                # A 200 with no bytes is its own outcome, not a
                                # broken format (area-sources §2.2).
                                parse_state = 'empty'
                                return received_page()
                            return received_page(body)
                        if kind == 'geonode':
                            body = await _read_bounded_body(response, budget, max_source_bytes,
                                                            keep_prefix=bounded_prefix, collection_budget=collection_budget)
                            try:
                                data = json.loads(body.decode('utf-8'))
                            except UnicodeDecodeError as exc:
                                raise SourceFetchError('SOURCE_INVALID_UTF8') from exc
                            except RecursionError as exc:
                                raise ValueError('Invalid JSON page') from exc
                            if not isinstance(data, dict) or not isinstance(data.get('data'), list):
                                raise ValueError('Invalid JSON page')
                            if int(data.get('page', expected_page)) != expected_page:
                                raise ValueError('Wrong page returned')
                            return received_page(data)
                        if kind == 'text':
                            # Whole page at once: HTML tables often split host and port across lines.
                            consume_line(await _read_bounded_body(response, budget, max_source_bytes,
                                                                 keep_prefix=bounded_prefix,
                                                                 collection_budget=collection_budget))
                            return received_page()
                        await _read_bounded_lines(response, budget, max_source_bytes, line_limit, consume_line,
                                                   keep_prefix=bounded_prefix, collection_budget=collection_budget)
                        return received_page()
                raise SourceFetchError('SOURCE_REDIRECT_TOO_MANY')

            async def read_pages():
                nonlocal active_requests, whole_feed, page_result, interrupted
                nonlocal pages, error, fallback_used, final_url, http_state, parse_state
                nonlocal received, status_code, body_digest
                page = 1
                expected_total = None
                signatures = set()
                page_url = url
                while True:
                    data = None
                    succeeded = False
                    # The stored validators describe page one only: sending
                    # them on page two would ask a provider whether *that* URL
                    # changed, which it never said anything about.
                    headers = _source_headers(plan, state) if (page == 1 and not changed_plan) else {}
                    if kind == 'geonode':
                        parsed = urlsplit(page_url)
                        query = dict(parse_qsl(parsed.query))
                        query.update(page=str(page))
                        query.setdefault('limit', '500')
                        page_url = urlunsplit(parsed._replace(query=urlencode(query)))
                    # A mirror of the same list is the same source: it is tried
                    # once, after the primary has failed its retry, and whatever
                    # it delivers is credited to the same id -- two URLs, one
                    # source, and the report says which one answered.
                    candidates = [page_url]
                    if page == 1 and plan.fallbacks:
                        candidates.append(plan.fallbacks[0])
                    # One baseline per page, shared by retries and the optional mirror.
                    checkpoint = attempt_checkpoint()
                    for mirror, candidate in enumerate(candidates):
                        if mirror:
                            fallback_used = True
                            final_url = candidate
                        for retry in range(2):
                            if retry or mirror:
                                # A new attempt reads the page from its first
                                # byte: the bytes and candidates the failed one
                                # counted are not this source's, and keeping
                                # them made a large list fail its own size
                                # limit on the retry.
                                restore_attempt(checkpoint)
                            try:
                                page_result = unread
                                seen['defer'] = kind not in CATALOG_ADAPTER_KINDS and kind != 'geonode'
                                try:
                                    # One slot per active attempt, including its redirects.
                                    # Neither backoff nor page pacing holds a slot.
                                    async with gate, asyncio.timeout(timeout):
                                        active_requests += 1
                                        try:
                                            data = await request_source(candidate, page, headers)
                                        finally:
                                            active_requests -= 1
                                except (asyncio.CancelledError, httpx.CloseError) as exc:
                                    # After EOF a close failure cannot change the
                                    # page. Apply the normal parser and budgets,
                                    # then propagate any stop after the commit.
                                    if not _keep_completed_page or page_result is unread:
                                        raise
                                    data = page_result
                                    if isinstance(exc, asyncio.CancelledError):
                                        interrupted = exc
                                finally:
                                    seen['defer'] = False
                                publish_staged()
                                page_url = candidate
                                succeeded = True
                                error = None
                                break
                            except asyncio.CancelledError:
                                raise
                            except (httpx.HTTPError, TimeoutError, OSError, ValueError, OverflowError) as exc:
                                error = exc.code if isinstance(exc, SourceFetchError) else type(exc).__name__
                                if isinstance(exc, SourceFetchError) and not exc.retryable:
                                    break
                                if retry == 0:
                                    # Injected so a test can exercise a retry
                                    # without spending a wall-clock second.
                                    await (sleep(1) if sleep is not None else asyncio.sleep(1))
                        if succeeded or error in COLLECT_BUDGET_ERRORS or error == 'SOURCE_RATE_LIMITED' or (
                                retry_after is not None and retry_after > clock()):
                            break
                    if not succeeded:
                        if error == 'SOURCE_CANDIDATE_LIMIT' and seen['values']:
                            # A streamed page cut off by the candidate limit
                            # was read, and what it delivered is kept.
                            try:
                                publish_staged()
                            except SourceFetchError as exc:
                                error = exc.code
                            pages += 1
                        elif error not in COLLECT_BUDGET_ERRORS:
                            # A failed retry or mirror is not the source's
                            # answer. Earlier completed pages remain intact.
                            restore_attempt(checkpoint)
                        break
                    pages += 1
                    # The last page's status alone cannot certify the whole
                    # feed for a resumed job. Keep partial pages retryable.
                    if status_code == 206 or (not_modified and pages > 1):
                        whole_feed = False
                    if not_modified:
                        # 304: nothing was parsed and nothing changed.  The run
                        # ends here so a "not modified" answer can never be
                        # mistaken for a page that delivered nothing.
                        http_state = 'not_modified'
                        break
                    if kind in CATALOG_ADAPTER_KINDS:
                        if data is None:
                            # A 200 with no bytes: its own outcome, already
                            # recorded as `empty` by `request_source`.
                            break
                        received = budget.get('used', 0)
                        status_code = 200
                        body_digest = hashlib.sha256(data).hexdigest()
                        limits = {'max_bytes': max_source_bytes,
                                  'max_records': max_source_candidates}
                        if budget.get('truncated'):
                            # The check stopped at its own bound.  The prefix of
                            # a JSON document is not a valid document, so
                            # whatever the parser makes of it, the report is
                            # the check's truncation and never a verdict on the
                            # source's format.
                            try:
                                consume_adapter_records(source_adapters.parse_page(
                                    data, plan.profile or {'kind': kind},
                                    page_context={'page': page}, limits=limits))
                            except SourceFetchError as exc:
                                error = exc.code
                                parse_state = 'partial'
                                break
                            except source_adapters.AdapterError:
                                pass
                            error = 'SOURCE_TRUNCATED'
                            parse_state = 'partial'
                            break
                        try:
                            result = source_adapters.parse_page(
                                data, plan.profile or {'kind': kind},
                                page_context={'page': page, 'keep_document': True}, limits=limits)
                        except source_adapters.AdapterError as exc:
                            error = exc.args[0] if exc.args else 'SOURCE_ADAPTER_ERROR'
                            # A document that is refused for exceeding its
                            # budget is not a broken document, and saying so
                            # is the difference between "raise the limit" and
                            # "the source is malformed".
                            parse_state = ('budget_exceeded'
                                           if error in ('SOURCE_RECORD_LIMIT', 'SOURCE_TOO_LARGE')
                                           else 'invalid')
                            break
                        except Exception:  # noqa: BLE001 - one bad source must not cancel the others
                            # An adapter that raises something it never declared
                            # is a broken adapter, not a broken source.  Letting
                            # it out would tear down the whole run and lose
                            # every other source's answer with it.
                            error, parse_state = 'SOURCE_ADAPTER_ERROR', 'invalid'
                            break
                        parse_state = str(result.get('state') or 'complete')
                        if parse_state != 'complete':
                            whole_feed = False
                        try:
                            consume_adapter_records(result)
                        except SourceFetchError as exc:
                            error, parse_state = exc.code, 'partial'
                            break
                        if result.get('truncated'):
                            error = result.get('reason') or 'SOURCE_RECORD_LIMIT'
                            break
                        # The adapter's own pagination.  ``page_info`` and
                        # ``next_page_url`` were in the tree from the start and
                        # nothing called them, so a paginated catalog source
                        # was read as its first page and reported as complete:
                        # a source that publishes 162 records over two pages
                        # contributed 100 and looked finished.
                        # The JSON adapters hand back the document they parsed;
                        # only a format that is not JSON itself (a table inside
                        # a JSON envelope) is parsed again, and only when the
                        # body can be JSON at all.
                        document = result.pop('document', None)
                        try:
                            if document is None and data.lstrip()[:1] in (b'{', b'['):
                                document = json.loads(data.decode('utf-8'))
                            info = (source_adapters.page_info(document, plan.profile or {'kind': kind})
                                    if document is not None else {})
                        except (source_adapters.AdapterError, UnicodeDecodeError, ValueError, RecursionError):
                            info = {}
                        if max_pages is not None and pages >= max_pages:
                            if info.get('has_more') or info.get('next'):
                                whole_feed = False
                            if info.get('total') is not None and count < int(info['total']):
                                error = 'SOURCE_PAGE_LIMIT'
                            break
                        if info.get('total') is not None and count >= int(info['total']):
                            break
                        if info.get('has_more') is False or not info.get('records'):
                            if info.get('total') is not None and count < int(info['total']):
                                error = 'SOURCE_PAGINATION_EMPTY'
                            break
                        try:
                            following = source_adapters.next_page_url(
                                page_url, info, plan.profile or {'kind': kind}, page + 1)
                        except source_adapters.AdapterError as exc:
                            error = exc.args[0] if exc.args else 'SOURCE_PAGINATION_NEXT_INVALID'
                            break
                        if not following:
                            break
                        page_url = following
                        page += 1
                        commit()
                        if interrupted is not None:
                            raise interrupted
                        if goal_reached:
                            error = 'SOURCE_ITEM_BUDGET'
                            break
                        await asyncio.sleep(.1)
                        continue
                    if kind != 'geonode':
                        break
                    if max_pages is not None and pages >= max_pages:
                        # The caller's own page budget, reported as a budget
                        # rather than as a provider that stopped answering.
                        error = 'SOURCE_PAGE_LIMIT'
                        break
                    batch = data['data']
                    try:
                        if expected_total is None:
                            expected_total = max(0, int(data['total']))
                        signature = hashlib.sha256(json.dumps(batch, sort_keys=True).encode()).hexdigest()
                        if batch and signature in signatures:
                            error = 'REPEATED_PAGE'
                            break
                        signatures.add(signature)
                        for record in batch:
                            consume_record(record)
                        if count >= expected_total:
                            break
                        if not batch:
                            error = 'INCOMPLETE_PAGINATION'
                            break
                    except SourceFetchError as exc:
                        error = exc.code
                        break
                    except (KeyError, ValueError, TypeError, OverflowError, RecursionError):
                        error = 'INVALID_PAGINATION'
                        break
                    page += 1
                    commit()
                    if interrupted is not None:
                        raise interrupted
                    if goal_reached:
                        error = 'SOURCE_ITEM_BUDGET'
                        break
                    await asyncio.sleep(.1)

            interrupted = None
            try:
                await read_pages()
            except asyncio.CancelledError as exc:
                if status_code == 429 or (status_code in http_outcomes.TRANSIENT_TARGET_STATUSES
                                          and retry_after is not None and retry_after > clock()):
                    # The rejection was already received. Closing the response
                    # can still be cancelled before the ordinary error handler
                    # records its cooldown. Persist it before propagating stop.
                    error = 'SOURCE_RATE_LIMITED' if status_code == 429 else 'SOURCE_HTTP_ERROR'
                    interrupted = exc
                elif not goal_reached or not pages:
                    raise
                else:
                    # Another source filled the collection between pages.
                    error = 'SOURCE_ITEM_BUDGET'
            total_rows += count
            if (bounded_prefix and budget.get('truncated')) or (
                    budget.get('partial_content') and error is None and not not_modified):
                # Keep recognised lines, but never let a byte range replace
                # a complete generation or supply validators for a later 304.
                error, parse_state = 'SOURCE_TRUNCATED', 'partial'
            elif not not_modified and error is None and parse_state == 'pending':
                parse_state = 'complete'
            elif error in SOURCE_LIMIT_ERRORS and parse_state == 'pending':
                parse_state = 'partial' if seen['values'] else 'budget_exceeded'
            # The three fetch states the source views know
            # (``source_management.FETCH_STATES``) are named here, not invented
            # per report: a 200 with no addresses and a 200 that failed to parse
            # are different statements about a source.
            if not_modified:
                http_state = 'not_modified'
            elif error is None:
                http_state = 'empty_body' if parse_state == 'empty' else 'http_2xx_nonempty'
            elif parse_state == 'budget_exceeded' or status_code == 429 or error in (
                    'SOURCE_TRUNCATED', 'SOURCE_PAGE_LIMIT', 'SOURCE_RECORD_LIMIT') or (
                    error in SOURCE_LIMIT_ERRORS and 200 <= (status_code or 0) < 300):
                # The transport worked; the budget did not fit.  Reporting it as
                # `http_error` would send the user to look at a provider that
                # answered perfectly.
                http_state = 'http_429' if status_code == 429 else 'http_2xx_nonempty'
            else:
                http_state = 'http_error' if status_code else 'error'
            served = stored_generation(db, key, clock) if not_modified else None
            if served is not None:
                # "Not modified" means the list is still the last good one, so
                # the target collection gets that list, exactly as a 200 with
                # the same body would have given it: a second collection, or
                # one a member was removed from, is otherwise left without it
                # until the provider happens to change the file.
                try:
                    reapply_generation(served['generation_id'])
                except SourceFetchError as exc:
                    if exc.code not in COLLECT_BUDGET_ERRORS:
                        raise
                    error = exc.code
            # Buffered rows first: the report's "new" counter is decided there.
            flush()
            stopped_for_goal = refill and error == 'SOURCE_ITEM_BUDGET'
            delivered = not not_modified and error is None and bool(seen['values'])
            if stopped_for_goal:
                error = None
                if not not_modified:
                    parse_state, http_state = 'partial', 'http_2xx_nonempty'
            if served is not None:
                # 304 is an answer, not the absence of one.  The source still
                # offers everything its last good generation holds, so the run
                # reports that set, with its age and an explicit marker, instead
                # of counting zero rows and leaving the operator to wonder why a
                # source that was fine yesterday delivered nothing today.  The
                # counters this run measured stay at zero on purpose: nothing
                # was read, and only what was read may be counted.
                count = served['rows']
                total_rows += served['rows']
                parse_state = 'not_modified'
            report = dict(source=index, source_id=key, rows=count, invalid=invalid, blocked=blocked,
                          pages=pages, attempts=attempts, complete=error is None and not stopped_for_goal, error=error,
                          format=kind, http_state=http_state, parse_state=parse_state,
                          cache_state='none', new=seen['new'], duplicate=seen['duplicate'],
                          accepted=len(seen['values']), recognized=recognized,
                          rejected=invalid, reject_reasons=reject_reasons,
                          bytes=budget.get('used', 0),
                          partial=stopped_for_goal or error in COLLECT_BUDGET_ERRORS or error in (
                              'SOURCE_TRUNCATED', 'SOURCE_PAGE_LIMIT', 'SOURCE_RECORD_LIMIT')
                          # The addresses before the candidate limit were stored.
                          or (error == 'SOURCE_CANDIDATE_LIMIT' and bool(seen['values'])),
                          truncated=bool(budget.get('truncated')),
                          fallback_used=fallback_used,
                          retry_after=retry_after,
                          endpoint_url=final_url or url)
            if stopped_for_goal:
                report['stop_reason'] = 'want_reached'
            if served is not None:
                report['served_from_cache'] = True
                report['cache_age_seconds'] = served['age_seconds']
                report['cache_generation'] = served['generation_id']
            if record_provenance:
                # A fetch that failed while a previous answer is still on disk
                # serves that answer rather than reporting an empty source.
                # "Stale" is the whole point: the data is real, its age is
                # stated, and the failure is not hidden behind it.
                served_after_failure = served is not None or (
                    not delivered and stored_generation(db, key, clock) is not None)
                observation = _write_source_provenance(
                    db, run_id, plan, url, started_at=started_at, clock=clock,
                    http_state=http_state, parse_state=parse_state, outcome=(
                        'not_modified' if not_modified else
                        'empty' if parse_state == 'empty' else
                        'partial' if report.get('partial') else
                        'delivered' if delivered else 'failed'),
                    status=status_code or None, attempts=attempts, pages=pages,
                    nbytes=budget.get('used', 0), received=received, recognized=recognized,
                    accepted=len(seen['values']), rejected=invalid, duplicate=seen['duplicate'],
                    blocked=blocked, new_endpoints=seen['new'],
                    partial=report.get('partial', False), error=error,
                    body_sha256=body_digest, delivered=delivered, values=seen['values'],
                    metadata=seen['metadata'],
                    retry_after=retry_after,
                    etag=response_etag, last_modified=response_modified,
                    previous=state, final_url=final_url, not_modified=not_modified,
                    stale=served_after_failure, feed_digest=feed_digest)
                report.update(observation)
            # Last, because the observation above is what names the outcome the
            # source views filter on and it must agree with the error.
            report['outcome'] = source_outcome(report)
            reports.append(report)
            if (_completed_feeds is not None and whole_feed and report['complete'] and not report['truncated']
                    and ((delivered and parse_state == 'complete') or served is not None)):
                _completed_feeds.add(digests[index - 1])
            commit()
            if interrupted is not None:
                raise interrupted
            if record_provenance:
                # Right after the new generation is committed, the ones past the
                # bound go: every run used to add a full copy of every list.
                # Housekeeping never fails a collection; the next run retries.
                with contextlib.suppress(sqlite3.Error, schema.DbError):
                    schema.prune_source_history(db, source_ids=[key])
            publish()
            if not quiet:
                reason, hint = cli_messages.source_failure(error) if error else (None, None)
                print(tr(f'Источник {index}: строк {count}, заблокировано {blocked}, страниц {pages}, ошибка {reason or "нет"}',
                         f'Source {index}: rows {count}, blocked {blocked}, pages {pages}, error {reason or "none"}'), flush=True)
                if hint:
                    print(tr(f'Источник {index}. ', f'Source {index}. ') + hint, file=sys.stderr)
        try:
            async with asyncio.TaskGroup() as group:
                for index, (kind, url, plan) in enumerate(specs, 1):
                    # The CLI can stop checking while a later local file is
                    # still being read, before there were any tasks to cancel.
                    if (goal_reached or collection_deadline_expired()
                            or (_batches is not None and not _batches.single_job and _batches.stopped)):
                        break
                    if _completed_feeds is not None and digests[index - 1] in _completed_feeds:
                        reports.append(dict(source=index, rows=0, attempts=0, bytes=0, complete=True, resumed=True))
                        continue
                    tasks.append(group.create_task(fetch(index, kind, url, plan)))
                if on_checkpoint is not None:
                    # Long first reads and retry delays may have no writes
                    # to commit yet. Sample the shared budget at most once
                    # per interval without waiting for any particular feed.
                    interval = SCAN_IDLE_COMMIT_S
                    while tasks:
                        _, tasks = await asyncio.wait(tasks, timeout=interval)
                        if tasks and not db.in_transaction:
                            save_cost()
                        interval = SCAN_CHECKPOINT_S
        except BaseException:
            # A stopped run keeps the addresses it already read, as it did
            # when every batch was committed on its own.
            with contextlib.suppress(sqlite3.Error):
                commit()
            raise
    commit()
    publish()
    return dict(raw_rows=total_rows, unique=db.execute('SELECT count(*) FROM candidates').fetchone()[0],
                blocked=sum(r.get('blocked', 0) for r in reports), denylist_error=denylist.error,
                sources_total=len(specs), sources=reports, budget=collection_budget,
                budget_exhausted=bool(collection_budget['exhausted']))


#: How a fetch error becomes the one-word outcome a source view can filter on.
SOURCE_OUTCOMES = {
    **{code: 'limit_exceeded' for code in COLLECT_BUDGET_ERRORS},
    'SOURCE_TOO_LARGE': 'limit_exceeded', 'SOURCE_LINE_TOO_LARGE': 'limit_exceeded',
    'SOURCE_RECORD_LIMIT': 'limit_exceeded', 'SOURCE_CANDIDATE_LIMIT': 'limit_exceeded',
    'SOURCE_TRUNCATED': 'partial', 'SOURCE_PAGE_LIMIT': 'partial',
    'SOURCE_QUARANTINED': 'unavailable', 'SOURCE_RATE_LIMITED': 'rate_limited',
    'SOURCE_TIMEOUT': 'timeout', 'SOURCE_DEADLINE': 'partial',
    'SOURCE_HTML_PLACEHOLDER': 'html_placeholder', 'SOURCE_INVALID_JSON': 'invalid_json',
}


def source_outcome(entry):
    """The outcome word for one report row, in one place.

    The catalog screen, the CLI and ``source_management.preview_view`` all have
    to say the same thing about the same fetch, so the mapping lives beside the
    collector that produces the errors and not in each reader.
    """
    if not isinstance(entry, dict):
        return 'unavailable'
    if entry.get('served_from_cache'):
        return 'not_modified'
    if entry.get('stop_reason') == 'want_reached':
        return 'partial'
    error = entry.get('error')
    if not error:
        return 'empty' if entry.get('parse_state') == 'empty' else 'available'
    return SOURCE_OUTCOMES.get(error, 'unavailable')


def run_preview(db, values, **kwargs):
    """Check a list of sources (strings, plans or catalog records) and report.

    The synchronous entry point the GUI uses: :func:`preview_collect` wrapped so
    a request handler does not have to own an event loop.  ``db`` is only used
    for its schema -- the check itself runs against a private temporary
    database, so nothing it finds can reach the user's collection.
    """
    return asyncio.run(preview_collect(db, values, **kwargs))


async def preview_collect(db, urls, timeout=60, denylist=None, allow_private_sources=False,
                          *, sample_limit=50, max_source_bytes=PREVIEW_MAX_BYTES,
                          max_source_candidates=PREVIEW_MAX_CANDIDATES, **kwargs):
    """Check sources without writing anything a real collection would keep.

    The same fetch, the same adapters and the same limits run against a private
    temporary database, so a check can answer for every list the collector can
    read and cannot leave candidates, provenance, observations or last-good
    behind.  Past the byte budget the check keeps the prefix it managed to read
    and says so; a real collection still refuses the whole body.
    """
    kwargs.setdefault('quiet', True)
    return await collect(db, urls, [], timeout, None, denylist, allow_private_sources,
                         preview=True, bounded_prefix=True, sample_limit=sample_limit,
                         max_source_bytes=max_source_bytes,
                         max_source_candidates=max_source_candidates, **kwargs)


def target_config(args, denylist=None):
    if getattr(args, 'check_bundle', None) is not None:
        from . import check_bundle
        config = check_bundle.load_bundle(args.check_bundle, options=args).config
    elif args.config:
        config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    else:
        config = {'targets': [{'url': args.url or 'https://example.com/'}]}
    if not isinstance(config, dict):
        raise ValueError('config: ожидается объект')
    targets = config.get('targets')
    if not isinstance(targets, list) or not targets:
        raise ValueError('config: нужен непустой список targets')
    judge = {'judge_url': args.judge_url} if getattr(args, 'judge_url', None) else config.get('anonymity')
    speedtest = ({'url': args.speedtest_url, 'max_bytes': args.speedtest_bytes} if getattr(args, 'speedtest_url', None)
                 else config.get('speedtest'))
    if getattr(args, 'speedtest_timeout', None) is not None:
        if not isinstance(speedtest, dict) or not speedtest.get('url'):
            raise ValueError('--speedtest-timeout requires a speed test URL')
        speedtest = dict(speedtest, timeout_s=args.speedtest_timeout)
    validated = validate_targets(targets, args,
                                 request_profile=getattr(args, 'request_profile', None) or config.get('request_profile'),
                                 reputation=config.get('reputation'),
                                 denylist=denylist, anonymity_config=judge, speedtest_config=speedtest)
    for key in ('adaptive_timeout', 'confirm_passed'):
        if key in config and type(config[key]) is not bool:
            raise ValueError(f'{key} must be a boolean')
        if config.get(key) or getattr(args, key, False):
            validated[key] = True
    if validated.get('confirm_passed') and not probe_plan(validated)[0].checks_transfer:
        raise ValueError('confirm_passed requires HTTP transfer checks')
    if (getattr(args, 'command', None) in ('test', 'scan', 'run') and getattr(args, 'data', None)
            and getattr(args, 'check_bundle', None) is None):
        from . import reference_store
        reference_store.bind_defaults(args.data, validated)
    return validated


SPEEDTEST_BYTES = 5_000_000
MAX_SPEEDTEST_BYTES = 200_000_000


def validate_speedtest(config):
    """A normalized download test, omitting the optional timeout for old profiles."""
    if not config or not config.get('url'):
        return None
    url = config['url']
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError('speedtest.url: ожидается http(s) URL')
    parsed = urlsplit(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('speedtest.url: нужен http(s) URL без userinfo')
    size = config.get('max_bytes', SPEEDTEST_BYTES)
    if type(size) is not int or not 10_000 <= size <= MAX_SPEEDTEST_BYTES:
        raise ValueError('speedtest.max_bytes: от 10000 до 200000000')
    result = {'url': url, 'max_bytes': size}
    if config.get('timeout_s') is not None:
        from . import probes
        result['timeout_s'] = probes.validate_speed_timeout(config['timeout_s'])
    return result


_RESPONSE_CHECKS = frozenset({'content_type', 'not_contains', 'min_body_bytes', 'max_body_bytes', 'json_assertions'})


def _response_profile(target, max_bytes):
    """Validate opt-in response rules, including profiles reloaded directly from storage."""
    if _RESPONSE_CHECKS.isdisjoint(target):
        return None
    from . import probes
    rules = {key: target[key] for key in _RESPONSE_CHECKS if key in target}
    for key, value in rules.items():
        if value is None or (isinstance(value, (str, list, tuple)) and not value):
            raise ValueError(f'Цель: {key}: пустое условие проверки.')
    # The checker has always accepted empty GET/HEAD responses by default.
    rules.setdefault('min_body_bytes', 0)
    rules.setdefault('max_body_bytes', max_bytes)
    profile = probes.validate_target(dict(
        name='target', url=target['url'], method=target['method'], statuses=target['statuses'],
        contains=target.get('contains'), sha256=target.get('sha256'), **rules))
    if profile.min_body_bytes > max_bytes:
        raise ValueError('Цель: min_body_bytes не может превышать общий лимит max_bytes.')
    return profile


TARGET_OUTAGE_HOSTS = 3
TARGET_OUTAGE_WINDOW_S = 60


class _CheckRun(Rate):
    """Request pacing and immutable response rules shared by one check run.

    Rules stay out of the serialized profile. Separate runs always validate
    their own targets, even if they reuse the same URLs or profile name.
    """

    def __init__(self, rate, config, *, prepare_plan=True, min_success=1.0, service_limits=None):
        targets = config.get('targets') or ()
        super().__init__(rate, targets=targets)
        self._possible_outages = {}
        self._pending_status = {}
        self._unavailable = set()
        self.profiles = {}
        self.references = {}
        self._latencies = {key: [] for key in self._targets} if config.get('adaptive_timeout') else {}
        self.max_latency = None
        self.plan = None
        self.failure_limits = None
        self.minimums = (min_success,) * len(targets)
        self.timed_rules = ()
        self.optional_services = ()
        self.optional_failures = 0
        try:
            if 'reference_defaults' in config:
                from . import reference_store
                self.references = reference_store.indexed(config)
            for key in ('adaptive_timeout', 'confirm_passed'):
                if type(config.get(key, False)) is not bool:
                    raise ValueError('invalid HTTP option')
            confirm = config.get('confirm_passed', False)
            if confirm and service_limits is not None:
                # Named service profiles have an independent quorum verdict.
                raise ValueError('confirmation requires a URL profile')
            if service_limits is not None:
                rules, self.optional_failures = service_limits
                if len(rules) != len(targets):
                    raise ValueError('missing service threshold')
                self.minimums = tuple(rule.min_success for rule in rules)
                if any(rule.max_latency_ms is not None for rule in rules):
                    self.timed_rules = tuple(rules)
                self.optional_services = tuple(rule.id if rule.kind == 'optional' else None for rule in rules)
                self.failure_limits = tuple(_failure_limit(config['attempts'], threshold)
                                            for threshold in self.minimums)
            if prepare_plan or confirm:
                self.plan = probe_plan(config)
                if confirm and not self.plan[0].checks_transfer:
                    raise ValueError('confirmation requires HTTP transfer')
                if self.failure_limits is None:
                    self.failure_limits = (allowed_failures(config),) * len(targets)
            for target in targets:
                if isinstance(target, dict) and not _RESPONSE_CHECKS.isdisjoint(target):
                    self.profiles[id(target)] = _response_profile(target, config['max_bytes'])
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
            # A damaged stored assertion is a job error. It says nothing about
            # any address and must never reach the per-proxy failure handler.
            raise WorkbenchError(tr('Проверьте параметры профиля и правила ответа.',
                                    'Check the profile settings and response rules.'),
                                 'E_VALIDATION_FIELD') from None

    def plan_for(self, config):
        # A caller can inject its own probe, including wrappers that choose
        # the built-in HTTP checker only after a preliminary check.
        if self.plan is None:
            self.plan = probe_plan(config)
        return self.plan

    def timeout_for(self, target, ceiling):
        """Allow ample headroom even after a run of fast, valid responses."""
        recent = self._latencies.get(id(target))
        if not recent or len(recent) < 5:
            return ceiling
        # A new proxy may be slower. Keep at least half the user's allowance,
        # and let any slow success raise it immediately for this target.
        return min(ceiling, max(1.0, ceiling / 2, 4 * max(recent) / 1000))

    def observe_latency(self, target, sample):
        recent = self._latencies.get(id(target))
        if recent is None:
            return
        if not sample['ok']:
            # A shortened timeout must not keep the next retry on that limit.
            recent.clear()
            return
        recent.append(sample['ms'])
        del recent[:-8]

    def _resolve(self, index, save):
        self._pending_status.pop(index, None)
        held = self._possible_outages.pop(index, {})
        if index not in self._unavailable:
            for _, proxy, verdict in held.values():
                save(proxy, verdict, False)

    def _pause_target(self, index, status, until):
        # A late result cannot turn a deferred check into a negative verdict.
        self._unavailable.add(index)
        self._pending_status.pop(index, None)
        self._possible_outages.pop(index, None)
        super()._pause_target(index, status, until)

    def settle_failures(self, save):
        for index in tuple(self._possible_outages):
            self._resolve(index, save)

    def pending_failures(self):
        return (group.values() for group in self._possible_outages.values())

    def awaiting_evidence(self, proxy):
        return any(name == proxy for held in self._possible_outages.values()
                   for _, name, _ in held.values())

    def record(self, proxy, samples, passed, verdict, save):
        """Hold at most two matching temporary refusals per target.

        Only identical rejected HTTP statuses for one target are evidence.
        Count each host once across ports, protocols and attempts.
        A different response from the same target breaks the streak.
        """
        if not samples or (passed and not self._possible_outages):
            return save(proxy, verdict, passed)
        failed_target = failed_status = None
        mixed = passed
        answered = set()
        for sample in samples:
            index = sample.get('target')
            if type(index) is not int or index < 0:
                mixed = True
                continue
            status = http_outcomes.temporary_refusal(sample)
            if status is not None:
                if index in self._pending_status and self._pending_status[index] != status:
                    # An intervening response with a different status settles
                    # the earlier observations, even inside a mixed check.
                    self._resolve(index, save)
                if failed_target is not None and (failed_target != index or failed_status != status):
                    mixed = True
                failed_target, failed_status = index, status
            else:
                if not sample.get('ok'):
                    mixed = True
                if sample.get('status') is not None:
                    answered.add(index)
        for index in answered:
            if index in self._possible_outages:
                self._resolve(index, save)
        if mixed or failed_target is None or failed_target in answered:
            return save(proxy, verdict, passed)
        if failed_target in self._unavailable:
            self.check()
        now = time.monotonic()
        host = _candidate_host(proxy)
        self._pending_status[failed_target] = failed_status
        held = self._possible_outages.setdefault(failed_target, {})
        for key, (started, name, previous) in tuple(held.items()):
            if key == host or now - started > TARGET_OUTAGE_WINDOW_S:
                del held[key]
                save(name, previous, False)
        if len(held) + 1 >= TARGET_OUTAGE_HOSTS:
            self._pause_target(failed_target, failed_status, None)
        held[host] = now, proxy, verdict


def validate_targets(targets, args, request_profile=None, reputation=None, denylist=None, anonymity_config=None,
                     speedtest_config=None):
    request_profile = request_profile or getattr(args, 'request_profile', None) or DEFAULT_REQUEST_PROFILE
    validate_profile(request_profile)
    version = 2
    for t in targets:
        if not isinstance(t, dict) or not isinstance(t.get('url'), str):
            raise ValueError('target: нужен объект с URL')
        p = urlsplit(t['url'])
        if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password:
            raise ValueError('target URL: нужен http(s) URL без userinfo')
        try:
            port = p.port
        except ValueError:
            raise ValueError('target URL: некорректный порт') from None
        if port is not None and not 1 <= port <= 65535:
            raise ValueError('target URL: некорректный порт')
        if not isinstance(t.get('method', 'GET'), str):
            raise ValueError('method: ожидается строка')
        t.setdefault('method', 'GET')
        t['method'] = t['method'].upper()
        if t['method'] not in ('GET', 'HEAD'):
            raise ValueError('Поддерживаются GET и HEAD')
        t.setdefault('statuses', list(range(200, 300)))
        if not isinstance(t['statuses'], list) or not t['statuses'] or any(type(s) is not int or not 100 <= s <= 599 for s in t['statuses']):
            raise ValueError('statuses: ожидается список HTTP-кодов')
        t.setdefault('headers', {})
        if not isinstance(t['headers'], dict) or any(not isinstance(k, str) or not isinstance(v, str) or '\n' in k+v or '\r' in k+v for k, v in t['headers'].items()):
            raise ValueError('headers: ожидается объект со строковыми значениями')
        if any(name.lower() not in SAFE_TARGET_HEADERS for name in t['headers']):
            raise ValueError('headers: разрешены только безопасные HTTP-заголовки без credentials')
        t.setdefault('contains', None)
        t.setdefault('sha256', None)
        if t['contains'] is not None and not isinstance(t['contains'], str):
            raise ValueError('contains: ожидается строка')
        if t['sha256'] is not None and (not isinstance(t['sha256'], str) or not re.fullmatch('[a-fA-F0-9]{64}', t['sha256'])):
            raise ValueError('sha256: ожидается хеш из 64 hex символов')
        profile = _response_profile(t, args.max_bytes)
        if profile is not None:
            # v2 stored these keys without checking them. Never resume its successes.
            version = 3
            for key in _RESPONSE_CHECKS.intersection(t):
                value = getattr(profile, key)
                t[key] = list(value) if key == 'json_assertions' else value
    args_dnsbl = getattr(args, 'dnsbl', None)
    args_zones = getattr(args, 'dnsbl_zones', None)
    args_timeout = getattr(args, 'reputation_timeout', None)
    args_strict = getattr(args, 'strict_clean', None)
    args_local = getattr(args, 'local_denylist', None)
    policy = make_policy(reputation, denylist or Denylist.empty(),
                         local_override=args_local,
                         dnsbl_override=args_dnsbl,
                         zones_override=args_zones if args_zones else None,
                         timeout_override=args_timeout,
                         strict_override=args_strict)
    config = dict(version=version, targets=targets, attempts=args.attempts,
                  timeout=args.timeout, max_bytes=args.max_bytes,
                  request_profile=request_profile,
                  request_profile_digest=profile_digest(request_profile),
                  reputation=policy)
    # Optional keys are added only when they change measurements, so older
    # profiles keep their identity.
    connect_timeout = getattr(args, 'connect_timeout', None)
    if connect_timeout is not None and connect_timeout < args.timeout:
        config['connect_timeout'] = connect_timeout
    if getattr(args, 'fail_fast', False):
        config['fail_fast'] = {'min_success': args.min_success}
    speedtest = validate_speedtest(speedtest_config)
    if speedtest:
        config['speedtest'] = speedtest
    judge = anonymity.validate_judge(anonymity_config)
    if judge:
        config['anonymity'] = judge
    return config


def proxy_client(proxy, config):
    """A fresh client for one request through `proxy`; SOCKS4 needs its own transport."""
    options = dict(trust_env=False, timeout=request_timeout(config), follow_redirects=False)
    if proxy.startswith('socks4://'):
        return httpx.AsyncClient(transport=socks4.transport(proxy, verify=TLS), **options)
    return httpx.AsyncClient(proxy=proxy, verify=TLS, **options)


def request_timeout(config):
    """Whole-request timeout with an optional shorter limit for connecting."""
    return httpx.Timeout(config['timeout'], connect=config.get('connect_timeout', config['timeout']))


def _tunnel_host_port(url):
    parsed = urlsplit(url)
    if not parsed.hostname:
        raise ValueError('URL без хоста')
    return parsed.hostname, parsed.port or (443 if parsed.scheme in ('https', 'wss') else 80)


def _probe_stage_of(exc, stage='target'):
    """The stage and stable code of a transport failure, from the one classifier."""
    return diagnostics.classification(exc)


def _ws_frame(payload, opcode=0x1):
    """One masked client frame (RFC 6455 §5.3)."""
    import os as _os
    mask = _os.urandom(4)
    masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(payload))
    length = len(payload)
    if length < 126:
        head = bytes((0x80 | opcode, 0x80 | length))
    elif length < 65536:
        head = bytes((0x80 | opcode, 0x80 | 126)) + length.to_bytes(2, 'big')
    else:
        head = bytes((0x80 | opcode, 0x80 | 127)) + length.to_bytes(8, 'big')
    return head + mask + masked


def _ws_frames(buffer, max_frame_bytes=None):
    """Decode as many complete frames as the buffer holds; the rest is returned."""
    out = []
    while True:
        if len(buffer) < 2:
            break
        first, second = buffer[0], buffer[1]
        opcode = first & 0x0F
        length = second & 0x7F
        offset = 2
        if length == 126:
            if len(buffer) < offset + 2:
                break
            length = int.from_bytes(buffer[offset:offset + 2], 'big')
            offset += 2
        elif length == 127:
            if len(buffer) < offset + 8:
                break
            length = int.from_bytes(buffer[offset:offset + 8], 'big')
            offset += 8
        if max_frame_bytes is not None and length > max_frame_bytes:
            raise ValueError('BODY_TOO_LARGE')
        if second & 0x80:
            if len(buffer) < offset + 4:
                break
            offset += 4
        if len(buffer) < offset + length:
            break
        out.append((opcode, buffer[offset:offset + length]))
        buffer = buffer[offset + length:]
    return out, buffer


class Transport:
    """The network seam ``probes.py`` measures through.

    ``probes`` never opens a socket: it builds a request, hands it to one of
    these four methods and interprets what comes back.  Everything the probe
    ladder can measure has an entry point here, so an endpoint that cannot
    carry a transfer is never recorded as if it did:

    * :meth:`send` -- one request, bounded by ``ProbeRequest.max_bytes``;
    * :meth:`download` -- a chunk-level :class:`probes.TransferTrace`, which is
      what the throughput window is computed from;
    * :meth:`websocket` -- a real RFC 6455 upgrade plus ping/pong;
    * :meth:`hold` -- a connection that must stay open.

    ``send`` and ``download`` go through ``httpx`` (the same client, the same
    SOCKS4 transport and the same TLS context as the rest of the product);
    ``websocket`` and ``hold`` need a raw socket, so the CONNECT is issued by
    hand -- ``asyncio.open_connection`` has no proxy argument.
    """

    def __init__(self, proxy=None, config=None):
        self.proxy = proxy
        self.config = config or {}
        self.calls = 0
        self._keepalive = None

    def _client(self, timeout, connect=None):
        options = dict(trust_env=False, verify=TLS, follow_redirects=False,
                       timeout=httpx.Timeout(timeout, connect=connect or timeout))
        if self.proxy and self.proxy.startswith('socks4://'):
            return httpx.AsyncClient(transport=socks4.transport(self.proxy, verify=TLS), **options)
        if self.proxy:
            options['proxy'] = self.proxy
        return httpx.AsyncClient(**options)

    # -- 1. a single bounded request -------------------------------------

    async def send(self, request, *, options):
        from . import probes
        self.calls += 1
        started = time.perf_counter()
        try:
            async with self._client(options.read_timeout_s, options.connect_timeout_s) as client:
                async with client.stream(request.method, request.url,
                                         headers=request.header_map(),
                                         content=request.body) as response:
                    first = time.perf_counter()
                    body = bytearray()
                    # A bounded chunk size is what makes the byte budget real: a
                    # transport that only checked after a 64 KiB chunk would
                    # overshoot the ceiling by that much.
                    size = max(1, min(8192, request.max_bytes)) if request.max_bytes else 8192
                    async for chunk in response.aiter_bytes(chunk_size=size):
                        body.extend(chunk[:max(0, request.max_bytes - len(body))])
                        if len(body) >= request.max_bytes:
                            break
                    finished = time.perf_counter()
                    return probes.ProbeResponse(
                        status=response.status_code, headers=tuple(response.headers.items()),
                        body=bytes(body), url=str(response.url),
                        connect_ms=round((first - started) * 1000, 2),
                        handshake_ms=round((first - started) * 1000, 2),
                        ttfb_ms=round((first - started) * 1000, 2),
                        transfer_ms=round((finished - first) * 1000, 2),
                        total_ms=round((finished - started) * 1000, 2))
        except Exception as exc:  # a broken proxy raises more than httpx errors
            stage, code = _probe_stage_of(exc)
            return probes.ProbeResponse(code=code, stage=request.stage if stage is None else stage)

    async def send_stage(self, request, *, options):
        """``run_stage`` uses the same seam; the proxy address is the target."""
        return await self.send(request, options=options)

    # -- 2. a bounded download -------------------------------------------

    async def download(self, target, *, options, reuse=False, trace=None):
        from . import probes
        trace = trace or probes.TransferTrace(url=target.url, connection='cold')
        started = time.perf_counter()
        trace.begin(started)
        try:
            async with self._client(options.read_timeout_s, options.connect_timeout_s) as client:
                headers = merge_headers(self.config.get('request_profile', DEFAULT_REQUEST_PROFILE),
                                        dict(target.headers))
                async with client.stream('GET', target.url, headers=headers) as response:
                    trace.status = response.status_code
                    if response.status_code != 200:
                        return trace.fail(f'HTTP_{response.status_code}', time.perf_counter())
                    # Measure payload bytes without decompression or rechunking.
                    # A fixed-size iterator loses its buffered tail on timeout.
                    length = response.headers.get('content-length', '')
                    expected = int(length) if re.fullmatch('[0-9]{1,20}', length) else None
                    # Transfer-Encoding overrides Content-Length. Also avoid
                    # comparing an already decoded buffer to its encoded size.
                    if 'transfer-encoding' in response.headers or (
                            response.is_stream_consumed and response.headers.get('content-encoding')):
                        expected = None
                    chunks = response.aiter_bytes() if response.is_stream_consumed else response.aiter_raw()
                    async for chunk in chunks:
                        if not chunk:
                            continue
                        accepted = min(len(chunk), target.max_bytes - trace.bytes)
                        trace.add(accepted, time.perf_counter())
                        if trace.bytes >= target.max_bytes:
                            # Do not read past the reservation to discover EOF.
                            trace.truncated = accepted < len(chunk) or expected != trace.bytes
                            break
                    else:
                        # Only a natural EOF can establish a short response.
                        # Reaching our own cap above is not a peer disconnect.
                        if expected is not None and trace.bytes < expected:
                            return trace.fail('CONTENT_TRUNCATED', time.perf_counter())
                        if expected is not None and trace.bytes > expected:
                            trace.truncated = True
                    return trace.finish(trace.last_byte_at or time.perf_counter())
        except Exception as exc:
            # Headers already arrived even when the first body read failed.
            if trace.status == 200 and isinstance(exc, (httpx.RemoteProtocolError, httpx.ReadError)):
                return trace.fail('CONTENT_TRUNCATED', time.perf_counter())
            return trace.fail(diagnostics.classification(exc)[1], time.perf_counter())

    # -- raw socket behind the proxy --------------------------------------

    async def _open(self, url, timeout):
        host, port = _tunnel_host_port(url)
        writer = None
        try:
            # The same protocol handshake as the gateway, under one deadline.
            # Sending CONNECT to a SOCKS listener can never establish a tunnel.
            async with asyncio.timeout(timeout):
                if self.proxy:
                    from .gateway import open_tunnel
                    reader, writer = await open_tunnel(self.proxy, host, port, ssl_context=TLS)
                else:
                    reader, writer = await asyncio.open_connection(host, port)
                if urlsplit(url).scheme in ('https', 'wss'):
                    await writer.start_tls(TLS, server_hostname=host)
                return reader, writer
        except BaseException:
            if writer is not None:
                writer.close()
                with contextlib.suppress(Exception):
                    await writer.wait_closed()
            raise

    # -- 3. websocket ------------------------------------------------------

    async def websocket(self, request, *, options, spec):
        from . import probes
        trace = probes.WsTrace(connection='cold')
        started = time.perf_counter()
        writer = None
        budget = spec.budget
        try:
            reader, writer = await self._open(request.url, float(budget['handshake_timeout_s']))
            parsed = urlsplit(request.url)
            host = parsed.netloc
            path = parsed.path or '/'
            if parsed.query:
                path += '?' + parsed.query
            import base64
            import os as _os
            key = base64.b64encode(_os.urandom(16)).decode('ascii')
            lines = [f'GET {path} HTTP/1.1', f'Host: {host}', 'Upgrade: websocket',
                     'Connection: Upgrade', f'Sec-WebSocket-Key: {key}',
                     'Sec-WebSocket-Version: 13']
            for name, value in request.header_map().items():
                lines.append(f'{name}: {value}')
            writer.write(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1'))
            await writer.drain()
            head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'),
                                          float(budget['handshake_timeout_s']))
            fields = head.split(b' ')
            trace.status = int(fields[1]) if len(fields) > 1 and fields[1].isdigit() else 0
            trace.handshake_ms = round((time.perf_counter() - started) * 1000, 2)
            headers = {}
            for line in head.decode('latin-1').split('\r\n')[1:]:
                if ':' in line:
                    name, _, value = line.partition(':')
                    headers[name.strip().lower()] = value.strip()
            trace.upgrade = headers.get('upgrade')
            trace.subprotocol = headers.get('sec-websocket-protocol')
            trace.extensions = headers.get('sec-websocket-extensions')
            if trace.status != 101:
                return trace
            expected = base64.b64encode(hashlib.sha1(
                (key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode('ascii')).digest()).decode('ascii')
            if (headers.get('sec-websocket-accept') != expected
                    or 'upgrade' not in {item.strip().lower()
                                         for item in headers.get('connection', '').split(',')}):
                trace.error = 'WS_HANDSHAKE_INVALID'
                return trace
            wanted = int(budget.get('max_pings') or 0)
            buffer = b''
            for index in range(max(1, wanted)):
                ping_started = time.perf_counter()
                ping_payload = b'ping%d' % index
                writer.write(_ws_frame(ping_payload, opcode=0x9))
                await writer.drain()
                trace.pings_sent += 1
                while True:
                    remaining = float(budget['ping_timeout_s']) - (time.perf_counter() - ping_started)
                    if remaining <= 0:
                        return trace
                    try:
                        chunk = await asyncio.wait_for(reader.read(4096), remaining)
                    except (asyncio.TimeoutError, TimeoutError):
                        # No frame inside the ping budget: the trace is finished
                        # and the summarizer names it `no_pong` or `closed`
                        # from what did arrive, which is the honest verdict.
                        return trace
                    if not chunk:
                        trace.closed_by_peer = True
                        return trace
                    buffer += chunk
                    try:
                        frames, buffer = _ws_frames(buffer, int(budget['max_frame_bytes']))
                    except ValueError:
                        trace.error = 'BODY_TOO_LARGE'
                        return trace
                    for opcode, payload in frames:
                        trace.frames += 1
                        trace.bytes_in += len(payload)
                        if trace.bytes_in > int(budget['max_frame_bytes']):
                            trace.error = 'BODY_TOO_LARGE'
                            return trace
                        if opcode == 0x9:  # a ping from the server, answered
                            writer.write(_ws_frame(payload, opcode=0xA))
                            await writer.drain()
                        elif opcode == 0xA and payload == ping_payload:
                            trace.pongs += 1
                            trace.rtt_ms = round((time.perf_counter() - ping_started) * 1000, 2)
                            break
                    if trace.pongs > index:
                        break
            return trace
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            trace.error = type(exc).__name__
            trace.detail = diagnostics.classification(exc)[1]
            return trace
        finally:
            if writer is not None:
                with contextlib.suppress(Exception):
                    writer.close()

    # -- 4. a connection that must stay open -------------------------------

    async def hold(self, request, *, options, spec):
        from . import probes
        trace = probes.HoldTrace(connection='cold')
        budget = spec.budget
        want = float(budget.get('hold_s') or 0)
        minimum = float(budget.get('min_sustained_s') or 0)
        writer = None
        try:
            opened = time.perf_counter()
            reader, writer = await self._open(request.url, options.connect_timeout_s)
            parsed = urlsplit(request.url)
            path = parsed.path or '/'
            if parsed.query:
                path += '?' + parsed.query
            lines = [f'GET {path} HTTP/1.1', f'Host: {parsed.netloc}', 'Connection: keep-alive']
            for name, value in request.header_map().items():
                lines.append(f'{name}: {value}')
            writer.write(('\r\n'.join(lines) + '\r\n\r\n').encode('latin-1'))
            await writer.drain()
            trace.opened_at = opened
            buffer = await asyncio.wait_for(reader.read(4096), options.read_timeout_s)
            trace.first_byte_at = time.perf_counter()
            trace.status = 200
            trace.bytes, trace.chunks = len(buffer), 1
            deadline = trace.first_byte_at + want
            while time.perf_counter() < deadline:
                remaining = min(deadline - time.perf_counter(), options.read_timeout_s)
                if remaining <= 0:
                    break
                try:
                    chunk = await asyncio.wait_for(reader.read(4096), remaining)
                except (asyncio.TimeoutError, TimeoutError):
                    # The hold window ended with the connection still open and
                    # nothing more to deliver.  That is the measurement the
                    # caller asked for, not a failure of the connection.
                    break
                if not chunk:
                    trace.closed_by_peer = True
                    break
                trace.bytes += len(chunk)
                trace.chunks += 1
                trace.last_byte_at = time.perf_counter()
            trace.closed_at = time.perf_counter()
            sustained = trace.sustained_s or 0.0
            if not trace.closed_by_peer and sustained >= minimum and trace.chunks > 1:
                trace.error = None
            elif trace.closed_by_peer or sustained < minimum:
                trace.error = 'CONNECTION_CLOSED'
                trace.detail = f'соединение прожило {sustained:.2f} с при минимуме {minimum:.2f} с'
            return trace
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            trace.error = 'CONNECTION_CLOSED'
            trace.detail = diagnostics.classification(exc)[1]
            trace.closed_at = time.perf_counter()
            return trace
        finally:
            if writer is not None:
                with contextlib.suppress(Exception):
                    writer.close()


@contextlib.asynccontextmanager
async def _probe_io(max_bytes, rate=None, *, usage=None):
    """Reserve one request and a body allowance before opening a connection."""
    from . import pipeline as chain
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    try:
        if isinstance(rate, Rate) and budget is not None:
            reservation = await rate.wait(budget=budget, max_bytes=max_bytes)
        else:
            if rate is not None:
                await rate.wait()
            reservation = await budget.reserve(max_bytes) if budget is not None else None
    except MeasurementDeferred as exc:
        # A capability adapter can translate exceptions into diagnostics.
        # The enclosing stage still needs to know this probe never started.
        if budget is not None:
            budget.exhausted = exc
        raise
    cap = reservation.bytes if reservation is not None else max_bytes
    if usage is None:
        usage = {}
    usage.update(max_bytes=cap, bytes=0)
    try:
        yield usage
    finally:
        if reservation is not None:
            await budget.settle(reservation, usage['bytes'])


@contextlib.asynccontextmanager
async def _http_io(proxy, config, rate, cap, factory):
    """Prepare a fresh client outside the pacing lock and admit only a ready stream.

    A factory can suspend or fail on entry. Never hold a shared start lock or
    spend a request during this step. Both pacing and the wait for body space
    use the job deadline, outside the per-request time allowance.
    """
    from . import pipeline as chain
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    try:
        # Older external meters expose only reserve/settle. A real job
        # can refuse a spent budget before constructing the client.
        if isinstance(budget, chain.RequestBudget):
            budget.check_available()
        if isinstance(rate, Rate):
            if rate.interval:
                async with rate._preparation:
                    await rate._wait_until_ready(budget)
                    if isinstance(budget, chain.RequestBudget):
                        budget.check_available()
            else:
                rate.check()
    except MeasurementDeferred as exc:
        if budget is not None:
            budget.exhausted = exc
        raise
    loop = asyncio.get_running_loop()
    usage = {}
    async with asyncio.timeout(config['timeout']) as timer, factory(proxy, config) as client, \
            contextlib.AsyncExitStack() as stack:
        async def dispatch(request=None):
            # One fresh client, one attempt. A redirect or authentication
            # retry must not reuse the first request's reservation.
            if usage:
                raise ValueError('unexpected second request')
            remaining = timer.when() - loop.time()
            if remaining <= 0:
                raise TimeoutError
            timer.reschedule(None)
            await stack.enter_async_context(_probe_io(cap, rate, usage=usage))
            timer.reschedule(loop.time() + remaining)
            if isinstance(rate, Rate):
                rate.dispatched()
            usage['started'] = time.monotonic()

        # HTTPX invokes the last request hook after asynchronous preparation
        # and immediately before handing the request to its transport.
        if isinstance(client, httpx.AsyncClient) and isinstance(rate, Rate):
            hooks = client.event_hooks['request']
            hooks.append(dispatch)
            stack.callback(hooks.remove, dispatch)
        else:
            # Injected simple clients expose only the stream boundary.
            await dispatch()
        yield client, usage


async def _read_probe_body(response, usage, *, chunks=None):
    """Read at most the reserved allowance, without an extra overflow read.

    A full buffer needs an unencoded Content-Length to prove it is complete;
    otherwise it is a truncated measurement, never evidence for an assertion.
    """
    cap = usage['max_bytes']
    body = bytearray()
    if cap <= 0:
        raise ValueError('BODY_TOO_LARGE')
    # HTTPX rechunks *after* decoding. Asking it for a full buffer hides
    # every byte preceding a disconnect or timeout. Other transports can
    # bound the read at the source, so still pass them the reservation.
    chunk_size = None if isinstance(response, httpx.Response) else cap
    if chunks is None:
        chunks = response.aiter_bytes(chunk_size=chunk_size)
    async for chunk in chunks:
        remaining = cap - len(body)
        if len(chunk) > remaining:
            # HTTPX may have already delivered the whole last chunk. Only
            # count it for length evidence. Never copy or hash the excess.
            usage['observed_bytes'] = len(body) + len(chunk)
            usage['bytes'] = cap
            raise ValueError('BODY_TOO_LARGE')
        body.extend(chunk)
        usage['bytes'] = len(body)
        if len(body) >= cap:
            complete = (response.headers.get('content-length') == str(len(body))
                        and not response.headers.get('content-encoding'))
            if not complete:
                raise ValueError('BODY_TOO_LARGE')
            break
    return bytes(body)


class _ReservedDownload:
    """Keep admission outside the speed test's transfer clock and timeout."""

    def __init__(self, transport, usage, rate):
        self.transport, self.usage, self.rate = transport, usage, rate

    async def download(self, target, *, options, reuse=False, trace=None):
        from dataclasses import replace
        from . import probes
        usage = self.usage
        extra = probes.download_kwargs(self.transport, reuse=reuse, trace=trace)
        usage['bytes'] = usage['max_bytes']  # conservative for older readers
        try:
            bounded = replace(target, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            result = await self.transport.download(bounded, options=options, **extra)
        except BaseException:
            # The whole-probe deadline cancels the reader before it can return.
            if trace is not None and trace.started_at is not None:
                usage['bytes'] = trace.bytes
            raise
        usage['bytes'] = result.bytes
        return result


class _BudgetedProbeTransport:
    """Apply pacing and the shared budget to each capability request."""

    def __init__(self, transport, rate=None):
        self.transport = transport
        self.rate = rate

    async def send(self, request, *, options):
        from dataclasses import replace
        async with _probe_io(request.max_bytes, self.rate) as usage:
            usage['bytes'] = usage['max_bytes']  # conservative on interruption
            bounded = replace(request, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            response = await self.transport.send(bounded, options=options)
            usage['bytes'] = len(response.body)
            return response

    async def send_stage(self, request, *, options):
        return await self.send(request, options=options)

    async def _capability(self, method, request, *, options, spec):
        from dataclasses import replace
        key = 'max_frame_bytes' if method == 'websocket' else 'max_bytes'
        request_cap = request.max_bytes or options.max_body_bytes
        cap = min(request_cap, int(spec.budget.get(key, request_cap)))
        async with _probe_io(cap, self.rate) as usage:
            usage['bytes'] = usage['max_bytes']
            bounded = replace(spec, budget={**spec.budget, key: usage['max_bytes']})
            request = replace(request, max_bytes=usage['max_bytes'])
            if isinstance(self.rate, Rate):
                self.rate.dispatched()
            trace = await getattr(self.transport, method)(request, options=options, spec=bounded)
            usage['bytes'] = trace.bytes_in if method == 'websocket' else trace.bytes
            return trace

    async def websocket(self, request, *, options, spec):
        return await self._capability('websocket', request, options=options, spec=spec)

    async def hold(self, request, *, options, spec):
        return await self._capability('hold', request, options=options, spec=spec)


def _budgeted_transport(transport, rate=None):
    from . import pipeline as chain
    if rate is None and chain.CURRENT_REQUEST_BUDGET.get() is None:
        return transport
    return _BudgetedProbeTransport(transport, rate)


def _reference_length(target, response, usage):
    """Require a complete, unencoded GET with a corroborated exact length."""
    expected = target.get('max_body_bytes')
    if (not expected or expected != target.get('min_body_bytes') or usage['max_bytes'] != expected
            or target['method'] != 'GET' or response.status_code != 200
            or any(name in response.headers for name in ('content-encoding', 'transfer-encoding', 'content-range'))):
        return None
    observed = usage.get('observed_bytes', usage['bytes'])
    if response.headers.get('content-length') == str(observed):
        if observed == expected:
            return 'matched'
        return 'longer' if observed > expected else 'shorter'
    return None


async def request_once(proxy, target, config, rate, *, client_factory=None, body_observer=None,
                       content_reference=None):
    from . import http_outcomes, pipeline as chain
    deferred_response = None
    usage = {}
    expected = target.get('max_body_bytes')
    exact_length = (type(expected) is int and expected > 0
                    and type(target.get('min_body_bytes')) is int and expected == target['min_body_bytes'])
    length = None
    standard = comparison = None
    adaptive = isinstance(rate, _CheckRun) and config.get('adaptive_timeout')
    result = dict(ok=False, status=None, ms=None, bytes=0, error=None)
    try:
        if isinstance(rate, _CheckRun) and id(target) in rate._targets:
            profile = rate.profiles.get(id(target))
        else:
            profile = _response_profile(target, config['max_bytes'])
        cap = min(config['max_bytes'], profile.max_body_bytes) if profile else config['max_bytes']
        if profile is None and content_reference is None and body_observer is None:
            if isinstance(rate, _CheckRun) and rate.references:
                standard = rate.references.get(id(target))
            if standard is not None or '/.well-known/proxy-workbench/v1/' in target['url']:
                from . import personal_reference
                standard = standard or personal_reference.builtin(target)
        if adaptive:
            timeout = rate.timeout_for(target, config['timeout'])
            result['timeout_s'] = timeout
            if timeout < config['timeout']:
                config = dict(config, timeout=timeout,
                              connect_timeout=min(timeout, config.get('connect_timeout', timeout)))
        headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE), target['headers'])
        async with _http_io(proxy, config, rate, cap, client_factory or proxy_client) as (client, usage):
            if isinstance(proxy, str):
                from . import wire_report
                wire_report.watch(client, proxy, target, result)
            guard = getattr(rate, 'site_guard', None)
            if guard is not None:
                guard.before_request(rate)
            async with client.stream(target['method'], target['url'], headers=headers) as response:
                result['status'] = response.status_code
                if guard is not None and (response.status_code >= 300
                                          or response.headers.get('cf-mitigated') == 'challenge'):
                    guard.stop(rate, site=True)
                if response.status_code not in target['statuses']:
                    if isinstance(rate, Rate) and (
                            response.status_code == 429 or response.status_code in http_outcomes.TRANSIENT_TARGET_STATUSES):
                        try:
                            rate.defer(target, response.status_code, response.headers)
                        except MeasurementDeferred as deferred:
                            # Stream cleanup may itself raise a transport error.
                            # Only this response's own deferral takes precedence.
                            deferred_response = deferred
                            raise
                    result['error'] = f'HTTP_{response.status_code}'
                    result['error_stage'] = {407: 'auth', 429: 'rate_limit'}.get(response.status_code, 'target')
                    return result
                # A status-only success may be a request for human
                # verification. Record the refusal without keeping the
                # headers or reading an unrelated challenge body.
                status_only = (profile is None and response.status_code == 200 and target['method'] == 'GET'
                               and not target['contains'] and not target['sha256'])
                if ((status_only or standard) and response.headers.get('cf-mitigated') == 'challenge'
                        and response.headers.get('content-type', '').partition(';')[0].strip().lower() == 'text/html'):
                    result.update(error='CONTENT_MISMATCH', outcome='verification_required')
                    return result
                try:
                    if standard is not None:
                        body, comparison = await personal_reference.measure(response, usage, standard, _read_probe_body)
                    elif content_reference is None:
                        body = await _read_probe_body(response, usage)
                    else:
                        from . import personal_reference
                        body, result['reference_status'] = await personal_reference.measure(
                            response, usage, content_reference, _read_probe_body
                        )
                except ValueError as exc:
                    if str(exc) == 'BODY_TOO_LARGE' and usage['max_bytes'] < cap:
                        # The run cut the response short. This does not
                        # establish that the target's size rule failed.
                        result['budget_limited'] = True
                    raise
                finally:
                    result['bytes'] = usage['bytes']
                    if exact_length:
                        length = _reference_length(target, response, usage)
                if guard is not None and http_outcomes.verification_form(body, response.headers.get('content-type', '')):
                    guard.stop(rate, site=True)
                if profile is not None:
                    from . import probes
                    answer = probes.ProbeResponse(
                        status=response.status_code, body=body,
                        headers=(('content-type', response.headers.get('content-type', '')),))
                    outcome = probes.evaluate_response(profile, answer, body_limit=usage['max_bytes'])
                    # The optional diagnostic detail may contain private response data.
                    result['ok'] = outcome.ok
                    if not outcome.ok:
                        result.update(error=outcome.code, error_code=outcome.code,
                                      error_stage=diagnostics.stage_of(outcome.code))
                elif target['contains'] is not None and target['contains'].encode() not in body:
                    result['error'] = 'CONTENT_MISMATCH'
                elif ((status_only or standard) and
                      http_outcomes.verification_form(body, response.headers.get('content-type', ''))):
                    result.update(error='CONTENT_MISMATCH', outcome='verification_required')
                elif standard is not None:
                    if comparison == 'changed':
                        result['error'] = 'HASH_MISMATCH'
                    elif comparison != 'matched' and target['sha256']:
                        result.update(error='REFERENCE_UNVERIFIED', error_stage='assertion')
                    else:
                        result['ok'] = True
                elif target['sha256'] and hashlib.sha256(body).hexdigest() != target['sha256'].lower():
                    result['error'] = 'HASH_MISMATCH'
                else:
                    result['ok'] = True
                if body_observer is not None and result['ok']:
                    body_observer(body)
    except (chain.BudgetExhausted, MeasurementDeferred):
        raise
    except Exception as exc:
        if deferred_response is not None:
            raise deferred_response from None
        local = local_os_error(exc)
        if local is not None:
            if isinstance(rate, Rate) and _network_down(local):
                rate.network_down()
            # This machine ran out of sockets: no verdict about the proxy.
            raise
        # Broken proxies raise more than httpx errors (socksio parses raw replies).
        # The stage and the stable code come from the one classifier, so the
        # funnel in a diagnostic packet can tell "the proxy died at the TCP
        # stage" from "the target answered 503".
        result['ok'] = False
        too_large = isinstance(exc, ValueError) and str(exc) == 'BODY_TOO_LARGE'
        result['error'] = 'BODY_TOO_LARGE' if too_large else type(exc).__name__
        result['error_stage'], result['error_code'] = diagnostics.classification(result['error'] if too_large else exc)
        # A rejected CONNECT has a proxy response, no target response. Retain
        # only a leading status code, never the proxy's free-form reason.
        refused = isinstance(exc, httpx.ProxyError) and re.match(r'^([45][0-9]{2})(?:\s|$)', str(exc))
        if refused:
            result['proxy_status'] = int(refused[1])
            if result['proxy_status'] == 407:
                result.update(error='HTTP_407', error_stage='auth', error_code='AUTH_FAILED')
            else:
                result['outcome'] = 'proxy_rejected'
        elif (isinstance(exc, httpx.ProxyError) and proxy.startswith(('socks5://', 'socks5h://'))
              and str(exc) == 'Invalid username/password'):
            # HTTPX maps an RFC 1929 rejection to this local error. Never
            # attach the exception text or invent an HTTP response code.
            result.update(outcome='proxy_auth', error_stage='auth', error_code='AUTH_FAILED')
        elif isinstance(exc, httpx.TransportError):
            result['outcome'] = 'transport_error'
            if isinstance(exc, httpx.ProxyError) and proxy.startswith(('socks5://', 'socks5h://')):
                http_outcomes.record_socks5_refusal(result, str(exc))
    finally:
        start = usage.get('started')
        if start is not None:
            result['ms'] = round((time.monotonic() - start) * 1000, 2)
            if adaptive:
                rate.observe_latency(target, result)
        if result['error'] in ('CONTENT_MISMATCH', 'HASH_MISMATCH'):
            result['error_stage'] = 'assertion'
        if 'outcome' not in result:
            result['outcome'] = http_outcomes.classify(result)
        if ((length == 'longer' and result['error'] != 'BODY_TOO_LARGE')
                or (length == 'shorter' and result['error'] != 'BODY_TOO_SMALL')
                or (length == 'matched' and not result['ok'])):
            length = None
        if content_reference is not None and (
                result.get('outcome') == 'verification_required'
                or (not result['ok'] and result.get('error') != 'CONTENT_MISMATCH')):
            result['reference_status'] = 'unverified'
        if standard is not None:
            result['reference'] = 'unverified'
            if result['ok'] and comparison == 'matched':
                result['reference'] = 'matched'
            elif result['error'] == 'HASH_MISMATCH' and comparison == 'changed':
                result['reference'] = 'mismatch'
        elif target.get('sha256'):
            # evaluate_response checks the fingerprint before JSON assertions.
            if result['ok'] or result['error'] == 'JSON_ASSERT':
                result['reference'] = 'matched'
            elif result['error'] == 'HASH_MISMATCH':
                result['reference'] = 'mismatch'
            else:
                result['reference'] = 'unverified'
                if length in ('longer', 'shorter'):
                    result['reference_length'] = length
        elif exact_length:
            # Keep length-only evidence separate from SHA-256 counters.
            result['exact_length'] = length or 'unverified'
    return result


def _measurement_counts(samples):
    counts = http_outcomes.counts(samples)
    if 'reference_checks' in counts:
        changes = {}
        for sample in samples:
            if direction := sample.get('reference_length'):
                changes[direction] = changes.get(direction, 0) + 1
        if changes:
            counts['reference_length_checks'] = changes
    return counts


def summarize(proxy, samples, config):
    successful = [s['ms'] for s in samples if s['ok']]
    reliability = len(successful) / len(samples)
    per_target = []
    for i in range(len(config['targets'])):
        subset = [s for s in samples if s['target'] == i]
        per_target.append(sum(s['ok'] for s in subset) / len(subset) if subset else 0.0)
    median = statistics.median(successful) if successful else None
    jitter = statistics.pstdev(successful) if successful else None
    score = 100 * min(per_target) / (1 + (median + jitter) / 1000) if successful else 0
    return dict(proxy=proxy, reliability=reliability, min_target_reliability=min(per_target),
                latency_ms=median, jitter_ms=jitter, score=round(score, 5),
                successes=len(successful), requests=len(samples), checked_at=time.time(), samples=samples,
                **_measurement_counts(samples))


def next_history(previous, ok, checked_at):
    """Running record of how often a proxy passed across re-checks."""
    previous = previous or {}
    return {
        'checks': previous.get('checks', 0) + 1,
        'passes': previous.get('passes', 0) + int(ok),
        'first_checked': previous.get('first_checked') or checked_at,
        'last_ok': checked_at if ok else previous.get('last_ok'),
    }


def row_history(row, min_success=2/3):
    """History of a stored row; rows from before 1.6 count as one check."""
    return row.get('history') or next_history(None, result_allowed(row, min_success), row.get('checked_at'))


def freshness_seconds(watch_minutes=0):
    """A result is fresh for two watch intervals, but never less than two hours."""
    try:
        watch = max(0.0, float(watch_minutes))
    except (TypeError, ValueError):
        watch = 0.0
    return max(MIN_FRESHNESS_SECONDS, 2 * watch * 60)


def stamp_freshness(row, watch_minutes=0, fallback_checked_at=None):
    """Add the freshness contract without resurrecting an already expired row."""
    checked_at = row.get('checked_at')
    if not isinstance(checked_at, (int, float)) or isinstance(checked_at, bool) or not math.isfinite(checked_at) or checked_at <= 0:
        checked_at = fallback_checked_at or time.time()
        row['checked_at'] = checked_at
    existing = row.get('valid_until')
    try:
        valid = float(existing)
        preserve = math.isfinite(valid) and valid > 0
    except (TypeError, ValueError, OverflowError):
        preserve = False
    if preserve:
        row['valid_until'] = valid
    else:
        row['valid_until'] = checked_at + freshness_seconds(watch_minutes)
    return row


def row_fresh(row, now=None):
    """Whether a ranked row is currently usable; legacy rows without TTL stay compatible."""
    valid_until = row.get('valid_until')
    if valid_until is None:
        return True
    try:
        return float(valid_until) > (time.time() if now is None else now)
    except (TypeError, ValueError, OverflowError):
        return False


REPUTATION_STATUSES = frozenset({'clean', 'listed', 'unknown', 'local_denied'})


def reputation_status(row):
    """Return a truthful quality label when a legacy/malformed row has no verdict."""
    verdict = row.get('reputation') if isinstance(row, dict) else None
    status = verdict.get('status') if isinstance(verdict, dict) else None
    return status if status in REPUTATION_STATUSES else 'unknown'


def _failure_limit(attempts, minimum):
    needed = max(1, math.ceil(minimum * attempts - 1e-9))
    return attempts - needed


def allowed_failures(config):
    """Failures per target a proxy may have and still pass, or None without fail-fast."""
    fail_fast = config.get('fail_fast')
    if not fail_fast:
        return None
    return _failure_limit(config['attempts'], fail_fast['min_success'])


def probe_plan(config):
    """The check mode and its limits, from the modes module.

    One place decides what "recheck" or "monitor" means and how long a single
    probe may take; the engine asks it instead of re-deriving the numbers, so a
    mode behaves the same from the CLI, the GUI and the API.
    """
    from . import probes
    mode = probes.resolve_mode(str(config.get('mode') or 'services'))
    connect = float(config.get('connect_timeout') or 4.0)
    read = float(config.get('timeout') or 8.0)
    attempts = max(1, int(config.get('attempts') or 1))
    targets = max(1, len(config.get('targets') or ()))
    # This estimate can be larger than the probe engine's ceiling even
    # for valid defaults (20 targets x 3 attempts). Bound only the derived
    # value. User timeouts, attempt limits and the run deadline still apply.
    bounds = probes.LIMITS['whole_probe_timeout_s']
    estimate = (connect + connect + read) * attempts * targets
    options = probes.validate_options({
        'attempts': attempts,
        'connect_timeout_s': connect,
        # A handshake cannot outlive the connect it grows out of, so it is the
        # same bound -- stated once, measured once.
        'handshake_timeout_s': connect,
        'read_timeout_s': read,
        'whole_probe_timeout_s': min(bounds.maximum, max(bounds.minimum, estimate)),
        'max_body_bytes': int(config.get('max_bytes') or 262144),
    })
    return mode, options


def capability_manifest():
    """What is really measured, and what is declared unsupported.

    A websocket, a long connection, a media segment, UDP or HTTP/3 is not
    measured here, so it is reported as unsupported rather than as a passing
    probe that only ever did a GET.
    """
    from . import probes
    return probes.probes_manifest()


def plan_outcome_of(proxy, config, mode, samples, *, own_ips=None, minimums=None, passed=None, timed_rules=()):
    """The ``probes`` verdict of what ``request_once`` already measured.

    The samples are the network work; the *level of evidence* is a rule of
    :mod:`probes`, so it is asked there instead of being re-derived here.  That
    is what keeps the promise of F01: a row measured in ``tcp``/``handshake``
    can never carry ``transfer_ok`` even when a target answered on a later
    attempt, because ``evidence_for`` reads the mode's own ladder.
    """
    from . import probes
    outcomes = []
    by_probe = {}
    for sample in samples:
        by_probe.setdefault(sample.get('target'), []).append(sample)
    for index, target in enumerate(config['targets']):
        subset = by_probe.get(index, ())
        successes = sum(item['ok'] for item in subset)
        threshold = minimums[index] if minimums is not None else 1.0
        ok = successes > 0 and successes / len(subset) + 1e-12 >= threshold
        last = subset[-1] if subset else {}
        if last.get('confirmation') and not last['ok']:
            # A high average cannot compensate for a failed confirmation.
            ok = False
        failure = next((item for item in reversed(subset) if not item['ok']), {})
        slow = None
        if timed_rules and timed_rules[index].max_latency_ms is not None:
            slow = next((item for item in subset if item['ok']
                         and timed_rules[index].exceeds_latency(item.get('ms'))), None)
            if slow is not None:
                # Keep the HTTP sample intact. The response was valid but
                # missed the service's latency requirement.
                ok = False
                failure = slow
        body_limit = int(config.get('max_bytes') or 0) or None
        if type(target.get('max_body_bytes')) is int and target['max_body_bytes'] > 0:
            body_limit = min(body_limit or target['max_body_bytes'], target['max_body_bytes'])
        outcomes.append(probes.TargetOutcome(
            target_id=str(target.get('name') or index), ok=ok,
            code='E_TARGET_LATENCY_EXCEEDED' if slow is not None else failure.get('error_code') or failure.get('error'),
            stage='target' if slow is not None else failure.get('error_stage'), status=(failure or last).get('status'),
            bytes=sum(item.get('bytes') or 0 for item in subset),
            attempts=len(subset), url=str(target.get('url') or ''),
            total_ms=(failure or last).get('ms'), body_limit=body_limit,
            connection='cold'))
    ok = bool(outcomes) and (all(item.ok for item in outcomes) if passed is None
                             else passed and any(item.ok for item in outcomes))
    span = max((item.get('ms') or 0.0 for item in samples), default=0.0)
    finished = time.time()
    return probes.PlanOutcome(
        endpoint=proxy, mode=mode.name, base=mode.base or mode.name,
        evidence='none', ok=ok, targets=tuple(outcomes),
        code=None if ok else next((item.code for item in outcomes if not item.ok), None),
        stage=None if ok else next((item.stage for item in outcomes if not item.ok), None),
        requested_mode=mode.requested or mode.name,
        started_at=finished - span / 1000.0, finished_at=finished)


async def _check_target_batch(proxy, config, rate, start, width):
    """Run distinct targets in one attempt. Preserve target order on return."""
    targets = config['targets']
    if width == 1:
        return [await request_once(proxy, targets[start], config, rate)]
    tasks = [asyncio.create_task(request_once(proxy, target, config, rate))
             for target in targets[start:start + width]]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        # A local resource failure, cancellation or exhausted budget is not
        # a partial verdict. Finish closing the other transports before exit.
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


async def check_proxy(proxy, config, rate, own_ips=None):
    from . import pipeline as chain, probes
    samples = []
    mode, _options = rate.plan_for(config) if isinstance(rate, _CheckRun) else probe_plan(config)
    targets = config['targets']
    limits = rate.failure_limits if isinstance(rate, _CheckRun) else None
    minimums = rate.minimums if isinstance(rate, _CheckRun) else None
    if minimums is None and config.get('fail_fast'):
        minimums = (config['fail_fast']['min_success'],) * len(targets)
    optional = rate.optional_services if isinstance(rate, _CheckRun) else ()
    timed_rules = rate.timed_rules if isinstance(rate, _CheckRun) else ()
    failed_optional = set() if optional else None
    if limits is None:
        limits = (allowed_failures(config),) * len(targets)
    failures = [0] * len(targets)
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    parallel = (budget is not None and budget.hosts is not None
                and budget.hosts.max_per_host > 1 and not budget.hosts.min_interval_s
                and len(targets) > 1)
    transport = Transport(proxy, config)
    confirm = config.get('confirm_passed') is True

    def report(*, aborted=False, error=None):
        row = summarize(proxy, samples, config)
        row['mode'] = mode.name
        if aborted:
            row['aborted'] = True
        outcome = plan_outcome_of(proxy, config, mode, samples, minimums=minimums,
                                  passed=False if aborted or error else None, timed_rules=timed_rules)
        if confirm:
            row['confirmed'] = error is None
            if error:
                # Preserve actual ratios, but forbid a later, more lenient
                # selection from admitting an unconfirmed measurement.
                if error == 'E_CONFIRMATION_REQUIRED':
                    error = outcome.code or error
                row.update(error=error, error_code=error, error_stage=outcome.stage or 'target')
        return _stamp_evidence(row, outcome)

    for attempt in range(config['attempts'] + int(confirm)):
        confirming = attempt == config['attempts']
        if confirming:
            # URL profiles share one threshold across mandatory targets.
            # Test the original rounds before another success can lift it.
            baseline = summarize(proxy, samples, config)
            if not result_allowed(baseline, minimums[0] if minimums else 1.0):
                return report(error='E_CONFIRMATION_REQUIRED')
            if not matches_selection(baseline, max_latency=getattr(rate, 'max_latency', None)):
                return report(error='E_STATE_LATENCY')
        index = 0
        while index < len(targets):
            if failed_optional and optional[index] in failed_optional:
                index += 1
                continue
            end = index + 1
            if parallel and not confirming:
                # Do not speculate past a decisive result. Independent
                # alternatives can overlap while every possible loss in
                # this batch still leaves the requested quorum reachable.
                urls = {targets[index]['url']}
                at_risk = set() if optional else None
                last = min(len(targets), index + min(budget.hosts.max_per_host, probes.MAX_TARGETS))
                while end < last:
                    if failed_optional and optional[end] in failed_optional:
                        break
                    limit = limits[end - 1]
                    if ((timed_rules and timed_rules[end - 1].max_latency_ms is not None)
                            or (limit is not None and failures[end - 1] >= limit)):
                        if not optional or not optional[end - 1]:
                            break
                        at_risk.add(optional[end - 1])
                        if len(failed_optional) + len(at_risk) > rate.optional_failures:
                            break
                    if at_risk and optional[end] in at_risk:
                        break
                    if targets[end]['url'] in urls:
                        break
                    urls.add(targets[end]['url'])
                    end += 1
            if end == index + 1:
                batch = [await request_once(proxy, targets[index], config, rate)]
            else:
                async with budget.target_slots(end - index, config['max_bytes']) as width:
                    batch = await _check_target_batch(proxy, config, rate, index, width)
            for sample in batch:
                if sample.get('budget_limited'):
                    raise chain.BudgetExhausted(chain.E_LIMIT_BUDGET, 'Response cut short by the byte budget.')
                samples.append(dict(sample, target=index, attempt=attempt + 1))
                if confirming:
                    samples[-1]['confirmation'] = True
                    if not sample['ok']:
                        return report(aborted=True, error='E_CONFIRMATION_FAILED')
                failures[index] += not sample['ok']
                limit = limits[index]
                slow = timed_rules and sample['ok'] and timed_rules[index].exceeds_latency(sample.get('ms'))
                if slow or (limit is not None and failures[index] > limit):
                    if optional and optional[index] and len(failed_optional) < rate.optional_failures:
                        # Every URL in a service must meet its threshold. Once
                        # one cannot, spend no further attempts on that service.
                        failed_optional.add(optional[index])
                        index += 1
                        continue
                    return report(aborted=True, error='E_CONFIRMATION_REQUIRED' if confirm else None)
                index += 1
    row = report()
    # The judge is asked only through proxies that already work for a target.
    if config.get('anonymity') and own_ips and row['successes']:
        row['anonymity'] = await judge_proxy(proxy, config, rate, own_ips)
    # Bandwidth is measured only for proxies that work for every target.
    if config.get('speedtest') and row['min_target_reliability'] > 0:
        row['speed'] = await measure_speed(proxy, config, rate)
    # The capability kinds F20 added are measured only where the module says
    # they can be, and each one files its own state; a transport that cannot do
    # them says so instead of silently reporting the basic ladder.
    if config.get('capabilities'):
        row['capabilities'] = await check_capabilities(proxy, config, transport, rate=rate)
    return row


def _stamp_evidence(row, outcome):
    """Put the ladder's verdict into the row, so the level is not re-derived."""
    from . import probes
    row['evidence'] = probes.evidence_for(outcome)
    row['is_working'] = probes.is_working(outcome)
    row['code'] = outcome.code
    row['stage'] = outcome.stage
    row['probe_targets'] = [item.to_public() for item in outcome.targets]
    groups = [[] for _ in outcome.targets]
    for sample in row['samples']:
        groups[sample['target']].append(sample)
    for target, samples in zip(row['probe_targets'], groups):
        count = sum(sample['ok'] for sample in samples)
        attempts = target['attempts']
        target.update(successes=count, reliability=count / attempts if attempts else None,
                      skipped=not attempts, **_measurement_counts(samples))
    return row


async def check_capabilities(proxy, config, transport=None, *, rate=None):
    """Run the declared capability kinds and file one state per kind.

    Each kind is measured by :mod:`probes` against the very same
    :class:`Transport` the basic ladder uses, so "websocket supported" means a
    real 101 and a real pong came back through this proxy -- never a promise.
    """
    from . import probes
    transport = _budgeted_transport(transport or Transport(proxy, config), rate)
    settings = {'mode': 'collect_only', 'capabilities': config.get('capabilities')}
    try:
        plan = probes.build_plan(settings)
    except probes.ProbeError as exc:
        return [{'kind': 'unknown', 'id': 'capabilities', 'state': 'error', 'code': exc.code,
                 'detail': exc.detail, 'connection': 'cold', 'metrics': {}}]
    results = []
    for spec in plan.capabilities:
        outcome = await probes.run_capability(spec, plan.options, transport)
        results.append(outcome.to_public())
    return results


async def measure_speed(proxy, config, rate):
    """Download throughput through the proxy in Mbit/s, counted from the first response byte.

    The window, the minimums and the "one chunk is not a measurement" rule are
    :mod:`probes`' -- this function only supplies the bytes. Only confirmed
    measurements populate mbps. Partial estimates stay separate.
    """
    from . import probes
    test = config['speedtest']
    target = probes.validate_speed_target({'url': test['url'], 'max_bytes': int(test.get('max_bytes') or 5_000_000),
                                           'timeout_s': test.get('timeout_s')})
    mode, options = rate.plan_for(config) if isinstance(rate, _CheckRun) else probe_plan(config)
    if target.timeout_s is not None and target.timeout_s > options.whole_probe_timeout_s:
        # The scanner derives this estimate from unrelated service attempts.
        # Extend only this download's local copy. The outer job deadline,
        # per-read timeout, connection timeout and byte reservation still apply.
        from dataclasses import replace
        options = replace(options, whole_probe_timeout_s=target.timeout_s)
    async with _probe_io(target.max_bytes, rate) as usage:
        transport = _ReservedDownload(Transport(proxy, config), usage, rate)
        measurement = await probes.run_speed_test(target, options, transport)
    result = dict(measurement.to_public())
    result['max_bytes'] = usage['max_bytes']
    # The historical keys stay: the row, the profile evaluation and the export
    # all read them.  `ms` is the whole-probe time the old row carried.
    result['mbps'] = measurement.mbps
    result['bytes'] = measurement.bytes
    result['ms'] = measurement.total_ms if measurement.total_ms is not None else measurement.transfer_ms
    result['error'] = None if measurement.state == 'ok' else (measurement.code or measurement.state)
    return result


async def detect_own_ips(config):
    """IPs of this machine as the judge sees them; kept in memory only.

    ``global_only=False`` is deliberate: a self-hosted judge echoes the
    loopback or LAN address it saw, and dropping it left the baseline empty --
    which then made every endpoint look "elite" for want of a comparison, or
    "unknown" because the judge could not be verified.  The judge host's own
    addresses are still subtracted, so its server address never becomes ours.
    """
    url = config['anonymity']['judge_url']
    headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE))
    async with httpx.AsyncClient(trust_env=False, verify=TLS, timeout=config['timeout'],
                                 follow_redirects=False) as client:
        body = await anonymity.fetch_judge(client, url, headers)
    own = anonymity.extract_public_ips(body.decode('utf-8', errors='replace'), global_only=False)
    # Judges such as azenv also print their own server address; never treat it as ours.
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(urlsplit(url).hostname, None)
        own -= {ipaddress.ip_address(info[4][0].split('%')[0]).compressed for info in infos}
    except (OSError, ValueError):
        pass
    if not own:
        raise ValueError('judge URL не показал IP этого устройства')
    return own


async def judge_proxy(proxy, config, rate, own_ips):
    """The anonymity verdict, with the code that explains an ``unknown``.

    ``classify_detail`` and not ``classify``: the two-key form throws away the
    very thing the user needs when the level is ``unknown`` -- whether the
    answer was empty, a CAPTCHA, or an unverified judge -- and it throws away
    the exit address the judge itself labelled.  Both now travel into the row.
    """
    from . import pipeline as chain
    from . import wire_report
    usage = {}
    response = None

    def observed(*args, **kwargs):
        return dict(anonymity.result(*args, **kwargs),
                    observation=wire_report.judge_fields(response, usage, own_ips))

    headers = merge_headers(config.get('request_profile', DEFAULT_REQUEST_PROFILE))
    try:
        async with _http_io(proxy, config, rate, anonymity.MAX_JUDGE_BYTES, proxy_client) as (client, usage):
            async with client.stream('GET', config['anonymity']['judge_url'], headers=headers) as response:
                if not 200 <= response.status_code < 300:
                    raise ValueError(f'HTTP_{response.status_code}')
                body = await _read_probe_body(response, usage)
    except (chain.BudgetExhausted, MeasurementDeferred):
        raise
    except ValueError as exc:
        return observed('unknown', error=str(exc), started=usage.get('started'))
    except Exception as exc:
        # An anonymity check that failed is unknown, never a pass: the level the
        # user asked for is not granted on a failed request.
        return observed('unknown', error=diagnostics.classification(exc)[1], started=usage.get('started'))
    # ``judge_verified`` says the direct bootstrap really did show one of our
    # addresses.  Without that baseline an echo that leaks nothing proves
    # nothing, and the level stays ``unknown`` rather than ``elite``.
    detail = anonymity.classify_detail(body, own_ips, judge_verified=bool(own_ips))
    return observed(detail['level'], detail['signals'], started=usage.get('started'),
                            exit_address=detail.get('exit_ip') or anonymity.exit_ip(body),
                            code=detail.get('code'))


def fit_workers(requested):
    """How many full checks this process can really run at once.

    The same descriptor arithmetic the chain derives its own worker count from
    (``open_fd_budget``), so the pre-check sizing and the run agree.
    """
    try:
        return max(1, min(requested, (open_fd_budget(requested) - 32) // FDS_PER_REQUEST))
    except (ImportError, OSError, ValueError):
        return min(requested, 128)


def fit_prefilter(workers, requested):
    """Connections left for the reachability pre-check once the full-check workers are counted."""
    if requested <= 0:
        return 0
    if os.name == 'nt':
        # The Windows proactor loop has no per-process select() limit.
        return requested
    return max(1, min(requested, fit_workers(workers + requested) - workers))


#: Connect errors that describe this machine running out of something, not the
#: proxy being dead.  They are raised instead of becoming ``UNREACHABLE``: a
#: verdict about the proxy would be wrong, and the adaptive limit must see them.
NETWORK_DOWN_ERRNOS = frozenset((errno.ENETDOWN, 10050))  # includes Winsock WSAENETDOWN


def _network_down(exc):
    return exc.errno in NETWORK_DOWN_ERRNOS or getattr(exc, 'winerror', None) == 10050


# Winsock may supply the socket code in either errno or winerror. Some
# Python builds translate it to the equivalent POSIX errno first.
_LOCAL_RESOURCES = {10024: 'handles', 10049: 'address', 10055: 'memory'}
_LOCAL_RESOURCES.update({getattr(errno, symbol): reason for symbol, reason in (
    ('EMFILE', 'handles'), ('ENFILE', 'handles'), ('EADDRNOTAVAIL', 'address'),
    ('ENOMEM', 'memory'), ('ENOBUFS', 'memory')) if hasattr(errno, symbol)})
LOCAL_CONNECT_ERRNOS = frozenset(_LOCAL_RESOURCES)


def local_resource(exc):
    if isinstance(exc, socket.gaierror):
        if exc.errno is not None and exc.errno == getattr(socket, 'EAI_MEMORY', None):
            return 'memory'
        return None
    if isinstance(exc, OSError):
        return _LOCAL_RESOURCES.get(getattr(exc, 'winerror', None)) or _LOCAL_RESOURCES.get(exc.errno)
    return None


def local_os_error(exc):
    """The local-resource ``OSError`` behind ``exc`` (httpx wraps it), or None."""
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, OSError) and (local_resource(exc) is not None
                                       or (not isinstance(exc, socket.gaierror) and _network_down(exc))):
            return exc
        exc = exc.__cause__ or exc.__context__
    return None


class EndpointConcurrency(AdaptiveConcurrency):
    """The scan's adaptive limit: only local trouble counts as overload.

    A proxy that refuses, times out or answers garbage is a verdict about that
    proxy.  Counting it as a failed measurement walked the limit down to one
    in-flight check on any real corpus -- most public addresses are dead -- and
    the run crawled through its timeouts one by one.  Outcomes that carry the
    measurement stage they failed at are verdicts; an outcome without one (a
    runner that raised, e.g. out of descriptors) still shrinks the limit.
    """

    def observe_outcome(self, outcome):
        return self.observe(outcome.ok or bool(outcome.failed_stage), outcome.latency_s)


async def reachable(proxy, timeout):
    """Whether anything accepts a TCP connection at the proxy's address."""
    _, host, port = formats.split(proxy)
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    except (asyncio.TimeoutError, ValueError):
        return False
    except OSError as exc:
        if local_os_error(exc) is not None:
            raise
        return False
    writer.close()
    with contextlib.suppress(OSError):
        await writer.wait_closed()
    return True


def unreachable_result(proxy):
    return dict(proxy=proxy, reliability=0, min_target_reliability=0,
                latency_ms=None, jitter_ms=None, score=0, successes=0, requests=0,
                checked_at=time.time(), samples=[], error='UNREACHABLE')


def blocked_result(proxy, verdict):
    return dict(proxy=proxy, reliability=0, min_target_reliability=0,
                latency_ms=None, jitter_ms=None, score=0, successes=0, requests=0,
                checked_at=time.time(), samples=[], reputation=verdict)


def exit_address_of(row):
    """The exit address a row confirms, or ``''``.

    The judge writes `anonymity.exit_ip`; a top-level `exit_ip` is accepted too,
    because a row imported from elsewhere may carry it there.  A row without a
    confirmed exit confirms nothing, and "no exit IP" is not "exit == proxy IP".
    """
    if not isinstance(row, dict):
        return ''
    anonymity = row.get('anonymity')
    if isinstance(anonymity, dict):
        value = anonymity.get('exit_ip')
        if isinstance(value, str) and value:
            return value
    value = row.get('exit_ip')
    return value if isinstance(value, str) else ''


def measurement_requests(row):
    """How many HTTP requests one measurement spent, for the resource budget.

    A row without samples spent nothing known: a refused verdict and a proxy that
    died before the first request are not charged with a request they never made.
    """
    if not isinstance(row, dict):
        return 0
    try:
        return max(0, int(row.get('requests') or 0))
    except (TypeError, ValueError):
        return 0


def measurement_bytes(row):
    """How many response bytes one measurement read, for the resource budget."""
    if not isinstance(row, dict):
        return 0
    total = 0
    for sample in row.get('samples') or ():
        if isinstance(sample, dict):
            try:
                total += max(0, int(sample.get('bytes') or 0))
            except (TypeError, ValueError):
                continue
    speed = row.get('speed')
    if isinstance(speed, dict):
        try:
            total += max(0, int(speed.get('bytes') or 0))
        except (TypeError, ValueError):
            pass
    return total


#: One page of the candidate source.  The corpus is read page by page instead of
#: with a single ``fetchall``: a half-million addresses is a list of a hundred
#: megabytes the engine would hold for the whole run, and the front half of a
#: scan is supposed to be bounded.  Each page is a fresh statement, so the
#: commit the store path makes every batch cannot invalidate a half-read
#: cursor of the corpus.
CANDIDATE_PAGE = 4096

# Give a waiting pause/cancel and progress readers a turn during a slow
# check without committing every individual result in a busy stream.
SCAN_IDLE_COMMIT_S = 0.15
SCAN_CHECKPOINT_S = 1.0


def _candidate_host(proxy):
    """The host part of ``scheme://host:port``: the unit the per-host limit counts."""
    rest = proxy.partition('://')[2] or proxy
    return rest.rpartition(':')[0] or rest


def _candidate_line_bytes(proxy):
    """UTF-8 length of one canonical address, including its line terminator."""
    return (len(proxy) if proxy.isascii() else len(proxy.encode('utf-8'))) + 1


class HostSpread:
    """First port of every host at once, further ports of a host in later rounds."""

    def __init__(self):
        self._seen: set[str] = set()
        self._later: dict[str, list[str]] = {}

    def admit(self, proxy):
        """True when ``proxy`` may go out now; otherwise it is kept for a round."""
        host = _candidate_host(proxy)
        if host in self._seen:
            self._later.setdefault(host, []).append(proxy)
            return False
        self._seen.add(host)
        return True

    def rounds(self, *, page_size=None):
        """Drain in host rounds, optionally packing that order into bounded pages."""
        if page_size is not None and page_size < 1:
            raise ValueError('page_size must be positive')
        # Walk the first round without copying all host keys. Only hosts
        # with another port need to be kept for the following round.
        active = self._later.values()
        batch, index = [], 0
        while active:
            following = []
            for ports in active:
                batch.append(ports[index])
                if index + 1 < len(ports):
                    following.append(ports)
                if len(batch) == page_size:
                    yield batch
                    batch = []
            self._later.clear()
            active = following
            index += 1
            if page_size is None:
                yield batch
                batch = []
        if batch:
            yield batch

#: One page of the scope, as an ordered range over the address index with
#: membership as a test — see :func:`candidate_pages` for why it is not a join.
_CANDIDATE_PAGE_SQL = (
    'SELECT e.canonical FROM endpoints e WHERE e.canonical > ? '
    'AND EXISTS (SELECT 1 FROM membership m WHERE m.endpoint_id = e.id AND m.collection_id = ?) '
    'ORDER BY e.canonical LIMIT ?')

#: What one in-flight measurement really holds open: the socket, the TLS session
#: and the connection a redirect chain may still open.
FDS_PER_REQUEST = 3

#: Descriptors the process keeps for everything that is not a probe: the
#: database, the report file, the standard streams, the loop's own fd.
RESERVED_FDS = 128

#: The RAM one in-flight measurement may hold, and the ceiling over all of them.
#: The share follows the body's own cap, so a profile that allows a bigger
#: response reserves a bigger share instead of the ceiling being exceeded in
#: silence.
DEFAULT_RAM_PER_INFLIGHT = 256 * 1024
DEFAULT_MAX_RAM_BYTES = 64 * 1024 * 1024
#: Upper bound of the reserved body memory of one scan, whatever --workers says.
MAX_SCAN_RAM_BYTES = 1024 * 1024 * 1024


def scan_ram_budget(workers, ram_per_inflight, *, available_bytes=None):
    """Reserve up to a quarter of available memory for response bodies.

    Leave room for decoding, TLS, SQLite and other processes. Always permit
    one measurement, even when its configured maximum exceeds that share.
    """
    wanted = max(DEFAULT_MAX_RAM_BYTES, ram_per_inflight * max(1, int(workers)))
    ceiling = MAX_SCAN_RAM_BYTES
    if available_bytes is not None:
        ceiling = min(ceiling, available_bytes // 4)
    return min(wanted, max(ceiling, ram_per_inflight))


def _check_workers(workers, pending, targets, max_per_host, min_host_interval_s):
    """Keep enough capacity for independent targets of a single endpoint."""
    width = 1 if min_host_interval_s else max(1, min(max_per_host, len(targets)))
    return max(1, min(workers, pending * width))


def _requests_per_item(config, pending, maximum, *, judge=False):
    """Estimate the requests for one complete check only when the cap can bind."""
    if maximum is None or pending < 2:
        return 1
    rounds = int(config.get('attempts') or 1) + int(bool(config.get('confirm_passed')))
    cost = rounds * len(config.get('targets') or ())
    cost += int(bool(config.get('speedtest'))) + int(judge)
    for spec in config.get('capabilities') or ():
        if isinstance(spec, dict):
            cost += 2 if spec.get('kind') == 'media' else 1
    return cost if 1 < cost <= maximum < cost * pending else 1


def _check_budgets(config, workers, *, source_bytes, max_requests, max_bytes, deadline_s,
                   max_stored_results=4096):
    """Direct tests and database scans share one set of resource limits."""
    from . import pipeline as chain
    from .memory_limits import available_memory_bytes
    workers = max(1, int(workers))
    ram = max(int(config.get('max_bytes') or 0), DEFAULT_RAM_PER_INFLIGHT)
    available = available_memory_bytes() if workers > 1 else None
    budget = scan_ram_budget(workers, ram, available_bytes=available)
    slots = min(workers, budget // ram)
    fds = open_fd_budget(slots)
    return chain.Budgets(
        max_inflight=workers, max_open_fds=fds,
        fds_per_request=FDS_PER_REQUEST, max_ram_bytes=budget,
        ram_per_inflight_bytes=ram, max_queue_items=max(2 * min(slots, fds // FDS_PER_REQUEST), 64),
        max_results_pending=64, max_stored_results=max_stored_results, max_source_bytes=source_bytes,
        max_requests=max_requests, max_bytes=max_bytes, deadline_s=deadline_s)


def _number(value):
    """A finite number, or 0.0 for anything else — for ordering, never for math."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _recency(row):
    """How recent a stored verdict is: its measurement time, then its lifetime.

    Both are part of the order so that two rows stamped alike still have one
    answer, and a row without a time is the oldest rather than a random one.
    """
    return (_number(row.get('checked_at')), _number(row.get('valid_until')))


# Both continuation and bounded exports decide on measurement-level fields.
# Keep the original payload available: SQLite JSON and Python JSON differ
# on embedded NUL suffixes and the maximum length of integer literals.
_MEASUREMENT_SUMMARY = """CASE WHEN length(CAST(r.payload AS BLOB)) >= 1024 AND json_valid(r.payload)
                               THEN CAST(json_remove(r.payload, '$.samples') AS BLOB) END"""


def _long_integer_pattern():
    limit = sys.get_int_max_str_digits()
    return re.compile(r'[0-9]{%d}' % (limit + 1)) if limit else None


def _decode_measurement(raw, short, long_digits):
    payload = raw.decode('utf-8')
    if short is not None and '\0' not in payload and not (long_digits and long_digits.search(payload)):
        return json.loads(short.decode('utf-8')), payload
    row = json.loads(payload)
    return row, row


def _collection_window(conn, collection_id):
    """Use a bounded list of endpoint IDs for sparse profile reads."""
    more = conn.execute('SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?',
                        (collection_id, CANDIDATE_PAGE)).fetchone()
    if not more:
        return 'SELECT endpoint_id FROM membership WHERE collection_id=?', (collection_id,)
    return '', ()


def _job_window(conn, collection_id, job_id, frozen, finished, *, recheck):
    """A short queue or the unfinished tail of a resumed recheck.

    Only explicit rechecks can ignore prior rows of terminal items. A normal
    continuation still needs them to seed the success and uniqueness counts.
    """
    if frozen is None:
        return None
    pending_only = recheck and bool(finished)
    size = len(frozen) - (len(finished) if pending_only else 0)
    if size > CANDIDATE_PAGE:
        # A second sort only pays off when most collection members are
        # outside this job. Probe a bounded range of the membership index.
        if size > 2 * CANDIDATE_PAGE or not conn.execute(
                'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?',
                (collection_id, 2 * size)).fetchone():
            return None
    if pending_only:
        from .jobs import UNFINISHED_ITEM_STATES
        states = ','.join('?' * len(UNFINISHED_ITEM_STATES))
        return (f'SELECT endpoint_id FROM job_item WHERE job_id=? AND state IN ({states})',
                (job_id, *UNFINISHED_ITEM_STATES))
    return 'SELECT endpoint_id FROM job_item WHERE job_id=?', (job_id,)


def _result_restriction(window):
    # The last column of the result key is endpoint_id. A subquery avoids
    # binding a variable per item and keeps the original result ordering.
    sql, params = window
    return (f'AND r.endpoint_id IN ({sql})' if sql else ''), params


def _prior_successes(conn, profile, window, *, first_only=False):
    """Other profiles are a ranking hint, never a current measurement."""
    clause, bindings = _result_restriction(window)
    limit = 'LIMIT 1' if first_only else ''
    # On a single-profile catalogue two index ranges can establish
    # that there are no other profiles without scanning result bodies.
    # A small window already has an index lookup on endpoint_id.
    other = 'r.profile_id<>?1' if clause else '(r.profile_id<?1 OR r.profile_id>?1)'
    return {proxy for (proxy,) in conn.execute(
        f"SELECT DISTINCT r.proxy FROM results r WHERE r.profile<>?1 AND {other} {clause} "
        "AND CASE WHEN json_valid(r.payload) THEN json_extract(r.payload,'$.min_target_reliability')>0 END "
        f"{limit}", (profile, *bindings))}


def _finished_job_measurements(conn, job_id, scope, access, policy):
    """Recover search progress from this job's observations, even if a later
    job has since replaced the current result for the same endpoint.
    """
    sql = f"""SELECT e.canonical, CAST(r.payload AS BLOB), {_MEASUREMENT_SUMMARY}
              FROM job_item j JOIN endpoints e ON e.id=j.endpoint_id
              JOIN (SELECT id, job_id, endpoint_id, profile_id, profile_revision, verdict AS payload
                    FROM observations) r ON r.id=j.observation_id
              WHERE j.job_id=? AND j.state='done' AND r.job_id=j.job_id AND r.endpoint_id=j.endpoint_id
                AND r.profile_id=? AND r.profile_revision=?"""
    long_digits = _long_integer_pattern()
    now = time.time()
    for proxy, raw, short in conn.execute(sql, (job_id, scope.profile_id, scope.profile_revision)):
        try:
            row, _ = _decode_measurement(raw, short, long_digits)
        except (TypeError, ValueError, RecursionError):
            continue
        if (isinstance(row, dict) and row.get('proxy') == proxy and row.get('job_id') == job_id
                and core._identity_reason(row, scope, access, policy) is None
                and core.observation_state(row) != core.OBSERVATION_MISSING
                and core.time_state_of(row, now, policy)['state'] == core.TIME_OK):
            yield proxy, row


# Only a unique, ordinary numeric deadline can rule out a fresh verdict
# before decoding. A stale column alone proves nothing. Escaped or duplicate
# keys can differ between SQLite's first match and Python's last match.
# The one-second margin leaves boundary decisions to core.time_state_of.
_KEEP_POSSIBLY_FRESH = """
    AND CASE WHEN r.valid_until > 0 AND r.valid_until < ? AND json_valid(r.payload)
                  AND instr(r.payload, char(92)) = 0
                  AND instr(substr(r.payload, instr(r.payload, '"valid_until"') + 1), '"valid_until"') = 0
             THEN NOT (json_type(r.payload, '$.valid_until') IN ('integer', 'real')
                       AND json_extract(r.payload, '$.valid_until') IS r.valid_until)
             ELSE 1 END"""


def _scoped_measurements(conn, profile, scope, access, policy, *, frozen=None, compact=False, window=None,
                         fresh_at=None):
    """Stream one matching result per endpoint, including its job references.

    With the first four fields fixed, the results primary key orders records
    by endpoint. Older keys can have several jobs for the same endpoint, so
    keep the newest eligible record in each group before seeding counters.
    """
    # Continuation uses row-level verdicts. Unfinished work never replaces
    # the stored row, so a recheck need not decode the old attempts.
    summary = _MEASUREMENT_SUMMARY if compact else 'NULL'
    clause, bindings = _result_restriction(window or _collection_window(conn, scope.collection_id))
    if fresh_at is not None:
        clause += _KEEP_POSSIBLY_FRESH
        bindings = (*bindings, fresh_at - 1)
    sql = f"""SELECT r.proxy, CAST(r.payload AS BLOB), r.endpoint_id, r.observation_id, {summary}
             FROM results r JOIN endpoints e ON e.id=r.endpoint_id AND e.canonical=r.proxy
             WHERE r.profile=? AND r.profile_id=? AND r.profile_revision=?
               AND r.access_id=? AND r.access_revision=?
               AND EXISTS (SELECT 1 FROM membership m
                           WHERE m.endpoint_id=r.endpoint_id AND m.collection_id=?)
               {clause}
             ORDER BY r.endpoint_id"""
    params = (profile, scope.profile_id, scope.profile_revision, access.access_id,
              access.access_revision, scope.collection_id, *bindings)
    long_digits = _long_integer_pattern()
    latest = None
    for proxy, raw, endpoint, observation, short in conn.execute(sql, params):
        if raw is None or (frozen is not None and proxy not in frozen):
            continue
        try:
            row, _ = _decode_measurement(raw, short, long_digits)
        except (TypeError, ValueError, RecursionError):
            continue
        if (not isinstance(row, dict) or row.get('proxy') != proxy
                or core._identity_reason(row, scope, access, policy) is not None):
            continue
        if latest is not None:
            if latest[0] != proxy:
                yield latest
            elif _recency(latest[1]) >= _recency(row):
                continue
        latest = proxy, row, endpoint, observation
    if latest is not None:
        yield latest


def newest_measurements(conn, profile, *, scope=None, access=None, policy=None):
    """The most recent verdict of every address of one profile.

    ``results`` is keyed by ``(profile_id, profile_revision, access_id,
    access_revision, endpoint_id)``, so one address owns several rows of the same
    profile as soon as the profile revision or the access revision moved.
    Reading them in table order and letting the last row win made the base of the
    next measurement an arbitrary one: the history counters were accumulated on
    top of a verdict that was not the newest, and every field the new verdict did
    not carry was inherited from it.  The newest measurement wins here, so
    ``--recheck`` builds on the verdict the user would see in the list.
    """
    if scope is not None:
        return {proxy: row for proxy, row, _, _ in _scoped_measurements(conn, profile, scope, access, policy)}
    newest = {}
    for proxy, payload in conn.execute('SELECT proxy, payload FROM results WHERE profile=?', (profile,)):
        try:
            row = json.loads(payload)
        except (TypeError, ValueError):
            continue
        if not isinstance(row, dict):
            continue
        known = newest.get(proxy)
        if known is not None and _recency(known) >= _recency(row):
            continue
        newest[proxy] = row
    return newest


def _candidate_batches(conn, collection_id, page, *, job_window=None):
    """Use a membership lookup for a small collection and keyset pages for a large one."""
    if page == 0:
        return
    if job_window:
        # Recheck current membership before sending even a frozen item.
        # Start from the short job queue rather than walking every endpoint.
        sql, params = job_window
        query = (f"SELECT DISTINCT e.canonical FROM ({sql}) j CROSS JOIN endpoints e ON e.id=j.endpoint_id "
                 "WHERE e.canonical>? AND EXISTS (SELECT 1 FROM membership m "
                 "WHERE m.endpoint_id=e.id AND m.collection_id=?) ORDER BY e.canonical LIMIT ?")
    else:
        # A collection just over one page should not have to walk an
        # unrelated catalogue. Limit the membership sort to two pages.
        probe = 'SELECT 1 FROM membership WHERE collection_id=? LIMIT 1 OFFSET ?'
        by_address = page > 0 and conn.execute(probe, (collection_id, page)).fetchone() is not None
        if by_address and not conn.execute(probe, (collection_id, 2 * page)).fetchone():
            # On dense catalogues the canonical index is already ordered.
            by_address = not conn.execute('SELECT 1 FROM endpoints LIMIT 1 OFFSET ?', (4 * page,)).fetchone()
        params = ()
        query = _CANDIDATE_PAGE_SQL if by_address else (
            "SELECT e.canonical FROM membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id "
            "WHERE e.canonical>? AND m.collection_id=? ORDER BY e.canonical LIMIT ?")
    # Sorting every remaining membership again per page is costly on a
    # large list. Save the cursor before the caller can reorder the batch.
    last = ''
    while True:
        rows = [address for (address,) in conn.execute(query, (*params, last, collection_id, page))]
        if not rows:
            return
        last = rows[-1]
        final = len(rows) < page
        yield rows
        if final:
            return


def candidate_pages(conn, collection_id, *, page=CANDIDATE_PAGE):
    """Yield the selected collection in canonical address order."""
    for batch in _candidate_batches(conn, collection_id, page):
        yield from batch


def _raise_open_fds(requested):
    """Ask the kernel for the descriptors ``requested`` probes need and report
    what the process really has."""
    try:
        import resource
        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        desired = requested * FDS_PER_REQUEST + RESERVED_FDS
        if soft < desired:
            try:
                resource.setrlimit(resource.RLIMIT_NOFILE,
                                   (min(desired, hard) if hard != resource.RLIM_INFINITY else desired, hard))
                soft, _ = resource.getrlimit(resource.RLIMIT_NOFILE)
            except (OSError, ValueError):
                pass
        return soft
    except (ImportError, OSError, ValueError):
        return 256


def open_fd_budget(requested):
    """The descriptors this run may spend on probes.

    What the kernel grants, not what the user typed: a worker count nobody can
    open the sockets for is a number the run only discovers at EMFILE.  The
    chain derives its worker count from this (F12, resources not workers).
    """
    return max(FDS_PER_REQUEST * 4, _raise_open_fds(requested) - RESERVED_FDS)


def ip_literal(host):
    """The compressed IP a host really is, or ``None`` for a hostname.

    "N unique IPs" is a number about addresses, so an endpoint named by a
    hostname is not one of them — and the chain's own counters refuse to count
    it, which is what makes the two agree.
    """
    if not host:
        return None
    try:
        return ipaddress.ip_address(host).compressed
    except ValueError:
        return None


def _worked(row):
    """Whether the measurement itself worked, before the run's own policy.

    A proxy that answered is a different fact from a proxy this run is willing
    to publish, and the expensive stage needs the first to decide the second.
    """
    if not isinstance(row, dict) or row.get('error') or row.get('error_code'):
        return False
    return bool(core.reliability_fraction(row.get('min_target_reliability')))


def _finished_probe(row, proxy):
    """A missing or mismatched observation cannot replace a finished check."""
    return (isinstance(row, dict) and row.get('proxy', proxy) == proxy
            and core._number(row.get('checked_at')) is not None
            and (bool(row.get('error') or row.get('error_code'))
                 or core.reliability_fraction(row.get('min_target_reliability')) is not None))


#: The target the expensive stage spends on: somebody else's judge service and a
#: body-sized download.  It has its own limits so one slow or rate-limited
#: third party cannot eat the run (pipeline.TargetPolicy).
EXPENSIVE_TARGET = 'judge'


def _already_canonical(value):
    """The normaliser the chain uses for a candidate from the collection.

    ``collect`` already ran the project's one normaliser, and the collection
    stores what it returned; normalising a second time would be a second
    grammar for the same address.  The chain still refuses
    anything it cannot split into a scheme, a host and a port, so a corrupt
    candidate is rejected and counted rather than measured.
    """
    return value or None


def exit_address_possible(config, probe, expensive_probe):
    """Whether this run can produce a confirmed exit address at all.

    Only the judge reports one.  Without it the unit "N confirmed exit IPs" is
    not a small target, it is an impossible one, and a run that sweeps the whole
    corpus to discover that is a run that spent everything to say nothing.  A
    caller that injects its own probe may put the address there itself, so only
    the product's own probe is asked.
    """
    return bool(config.get('anonymity')) or expensive_probe is not None or probe is not check_proxy



# Keep the actual built-in runner distinct from injected probes. A custom
# runner can have its own attempt counts and timeout contract.
_HTTP_CHECKER = check_proxy


async def scan(db, config, *, workers=128, rate=100, recheck=False, probe=_HTTP_CHECKER, progress=True, on_progress=None, min_success=2/3, screen=None, denylist=None, min_anonymity='any', protocol='all', max_latency=None,
               countries=(), country_exclude=(), country_basis='endpoint', country_unknown='exclude',
               country_of=None, want=0, recheck_passing=False, prefilter=0, prefilter_timeout=3,
               exclude_hosting=False, provider_of=None, run_state=None,
               collection_id=None, profile_revision=1, max_age_seconds=None, profile_id=None,
               access=None, job_id=None, job_store=None, deadline_s=None,
               max_requests=None, max_bytes=None, count_what='endpoint', cancel_on_goal=False,
               max_per_host=1, min_host_interval_s=0.0, target_inflight=2, expensive_probe=None,
               open_job=None, service_limits=None, include_finished=False, on_checkpoint=None,
               _batches=None, _gui_progress=False, _finished_only=False, _after_item_rowid=None,
               _scheduled_quarantine=False, site_guard=None):
    """Check every pending candidate of the profile.

    The run *is* the chain of ``pipeline.py`` — the same ``Pipeline``,
    ``Budgets``, ``ResourceGate``, ``AdaptiveConcurrency``, ``HostLimiter``,
    ``TargetPolicy``, ``Ledger`` and ``FindPolicy`` the module documents, driven
    by ``run``'s own sources and runners.  Nothing here re-implements a rule that
    already has one owner: the worker count is derived from the descriptor and
    RAM budgets rather than taken from ``--workers`` as a constant, the request
    and byte totals are reserved before a measurement and charged with what it
    really spent, per-host and per-target limits hold, and the three units of
    ``--want`` are three different numbers.

    The stages, from cheap to expensive:

    * ``cheap`` — a TCP connect, when ``prefilter`` is on.  Most public
      addresses are dead, and dropping them there is far faster than a full
      request with its own connect timeout.  ``prefilter`` says *whether* the
      stage runs; how many connects it makes at once is a consequence of the
      budgets like everything else.
    * ``basic`` — the reputation screen and then one request through every
      target of the profile.  This is ``probe``, unchanged, so a caller that
      injects its own probe still gets exactly the measurements it injected.
    * ``expensive`` — ``expensive_probe``, when the caller supplies one: the
      judge and the bandwidth download, the two things only a proxy that already
      works may cost.  They are a separate stage so that somebody else's service
      and a body-sized download are bounded by the per-target limits and by the
      run's byte budget instead of sitting outside them.

    ``job_store`` hands the run to the persistent lifecycle of ``jobs.py``: the
    queue, the per-item states and the events come from there, so a cancel, a
    crash or a restart keeps the last completed result and the queue of
    unfinished items.  ``deadline_s``, ``max_requests`` and
    ``max_bytes`` are the resource budgets of ``pipeline.py`` -- one global
    time and one request/byte ceiling instead of ``attempts x targets`` per
    address.

    ``open_job`` registers the job once the scope is known, for a run whose
    queue only this function can name (a ``--watch`` round re-checks the
    addresses that pass): it is called with the addresses the run will measure
    and returns the job id.

    The durable worker saves on_checkpoint counters on this connection
    before the transaction containing the corresponding results commits.
    """
    limiter = _batches.limiter if _batches is not None else None
    if limiter is None:
        limiter = _CheckRun(rate, config, prepare_plan=probe is _HTTP_CHECKER or service_limits is not None,
                            min_success=min_success, service_limits=service_limits)
        if _batches is not None:
            _batches.limiter = limiter
    limiter.max_latency = max_latency
    limiter.site_guard = site_guard
    denylist = denylist or Denylist.empty()
    policy = config.get('reputation', {})
    strict = bool(policy.get('strict', False))
    active_denylist = denylist if policy.get('local_enabled', True) else None
    _require_readable_denylist(active_denylist)
    if active_denylist and active_denylist.rules and policy.get('denylist_digest') != active_denylist.digest:
        # A queued profile can predate an edit to the rule file. Attribute
        # the rejection to the actual rules without changing profile identity.
        policy = make_policy(policy, active_denylist)
    if not config.get('anonymity'):
        min_anonymity = 'any'
    encoded = json.dumps(config, sort_keys=True)
    profile = profile_id or hashlib.sha256(encoded.encode()).hexdigest()[:20]
    db.execute('INSERT OR IGNORE INTO profiles(id, config, digest, created_at) VALUES (?, ?, ?, ?)',
               (profile, encoded, profile, time.time()))
    countries = frozenset(countries or ())
    country_of = country_of or (lambda proxy: None)
    # The scope is fixed here and pinned into every row: the same collection, the
    # same profile revision and the same access revision must be visible to the
    # GUI, the API and the gateway, or a consumer could mix two measurements.
    collection_id = ensure_collection(db, collection_id)
    access = as_access(access)
    network_id = snapshot_network(config)
    # The same criterion the export uses, so a row the check narrows and a row
    # the export drops are the same row for the same reason.
    criterion = country_criterion(countries, country_exclude, country_basis, country_unknown)
    admission_policy = core.Policy(
        max_age_seconds=float(max_age_seconds if max_age_seconds else MIN_FRESHNESS_SECONDS),
        min_success=policy_min_success(min_success), min_anonymity=min_anonymity, strict=strict,
        countries=countries, denied=frozenset(active_denylist.proxies) if active_denylist else frozenset(),
        max_latency_ms=max_latency,
        country_criterion=criterion, exit_country_of=country_of,
        deny_match=active_denylist.match if active_denylist is not None else None,
        protocol_of=proxy_protocol, country_of=country_of,
        hosting_of=(lambda proxy: is_hosting(proxy, provider_of)) if exclude_hosting else None,
        exclude_hosting=bool(exclude_hosting))
    engine = core.AdmissionEngine(admission_policy)
    frozen_candidates = None
    finished_candidates = set()
    if job_id is not None and job_store is not None:
        from .jobs import TERMINAL_ITEM_STATES
        frozen_candidates = set()
        removed = False
        tail, params = '', (collection_id, job_id)
        if _scheduled_quarantine:
            # Deferred calendar rows have no measurement to count as checked.
            tail = " AND NOT (j.state='blocked' AND j.error_code IS 'E_PUBLIC_QUARANTINE')"
        if _after_item_rowid is not None:
            tail, params = tail + ' AND j.rowid>?', (*params, _after_item_rowid)
        for canonical, item_state, member in db.execute(
                'SELECT e.canonical, j.state, m.endpoint_id FROM job_item j '
                'LEFT JOIN endpoints e ON e.id=j.endpoint_id '
                'LEFT JOIN membership m ON m.endpoint_id=j.endpoint_id AND m.collection_id=? '
                'WHERE j.job_id=?' + tail, params):
            if _finished_only and item_state not in TERMINAL_ITEM_STATES:
                continue
            if not canonical or member is None:
                removed |= item_state not in TERMINAL_ITEM_STATES
                continue
            frozen_candidates.add(canonical)
            if item_state in TERMINAL_ITEM_STATES:
                finished_candidates.add(canonical)
        # A removal between submission and execution must not leave a
        # permanent pending item behind a successfully finished job.
        if (removed and hasattr(job_store, 'sync_membership')
                and job_store.job(job_id).scope.collection_id == collection_id):
            members = db.execute(
                'SELECT j.endpoint_id FROM job_item j CROSS JOIN membership m ON m.endpoint_id=j.endpoint_id '
                'WHERE j.job_id=? AND m.collection_id=?', (job_id, collection_id))
            job_store.sync_membership(job_id, (row[0] for row in members))

    def selected(proxy):
        # Protocol and country narrow which candidates are checked; they are not
        # part of the profile, so a later wider run reuses these results.
        # The country half goes through the same criterion the admission
        # contract uses, so `basis=exit` and an exclude set are honoured here
        # too instead of only at export time.
        if frozen_candidates is not None and proxy not in frozen_candidates:
            return False
        if protocol not in (None, 'all') and proxy_protocol(proxy) != protocol:
            return False
        if exclude_hosting and is_hosting(proxy, provider_of):
            return False
        if getattr(criterion, 'active', False):
            # An exit is learned through the probe. Even an endpoint outside
            # the include set can have a matching exit under basis='either'.
            if criterion.basis in ('exit', 'either'):
                return True
            return core._country_criterion_reason({'proxy': proxy}, admission_policy) is None
        return not countries or country_of(proxy) in countries

    def counts_as_passed(row):
        return (result_allowed(row, min_success, denylist=active_denylist, strict=strict, min_anonymity=min_anonymity)
                and matches_selection(row, protocol, max_latency)
                and core._country_criterion_reason(row, admission_policy) is None)

    from . import pipeline as chain

    # ``--want`` counts endpoints unless the user asks for another unit: N
    # endpoints, N IPs and N confirmed exit IPs are different numbers, and the
    # caller names the one it means.  The chain owns the
    # arithmetic of the three units; what this function does is fill the other
    # two so the report can show them beside the one that was asked for.
    find = chain.FindPolicy(n=want, what=count_what)
    unique_ips = set() if _batches is None else _batches.ips
    unique_exits = set() if _batches is None else _batches.exits
    passed = 0
    status_counts = {'clean': 0, 'listed': 0, 'unknown': 0, 'local_denied': 0}

    def counted(row):
        """What the store has already confirmed of ``--want``'s unit.

        Only used to *seed* the chain with what the database already holds; the
        chain counts everything this run measures.  The two never overlap: a row
        that is already confirmed is not measured again, and a row this run
        measures is not in the store yet.

        ``ip`` counts an address that really is one.  A hostname endpoint has an
        address and no IP, so reporting it as an IP — here or in the counter the
        chain keeps — would make "N unique IPs" a number nothing can satisfy.
        """
        host = str(row.get('proxy') or '').partition('://')[2].rpartition(':')[0]
        host = ip_literal(host.strip('[]').lower())
        fresh_ip = bool(host) and host not in unique_ips
        if host:
            unique_ips.add(host)
        exit_ip = exit_address_of(row)
        fresh_exit = bool(exit_ip) and exit_ip not in unique_exits
        if exit_ip:
            unique_exits.add(exit_ip)
        if find.what == 'endpoint':
            return 1
        return int(fresh_ip) if find.what == 'ip' else int(fresh_exit)

    # A re-check keeps each proxy's history and its last usable payload until a
    # replacement is actually written.  A cancellation must never erase data.
    # A verdict that is already trustworthy is not kept: the run will not measure
    # it, so its payload is only needed for the counters below, and holding every
    # stored row of a large profile for the whole sweep is what the front half of
    # a scan must not do.
    previous = {}
    only = None
    seeded = _batches.summary.get('found', 0) if _batches is not None else 0
    done = set()
    now = time.time()
    scope = core.Scope(collection_id, profile, int(profile_revision or 1), network_id)
    # Completed observations and reused results share the same bounded
    # journal path. Never buffer network responses or credentials here.
    from . import jobs
    batch_writer = getattr(job_store, 'finish_scan_batch', None)
    pending_items = []
    journal_failures = 0

    def finish_items(batch):
        try:
            batch_writer(job_id, batch)
            return 0
        except (jobs.ItemNotFound, jobs.Validation, jobs.StateConflict, sqlite3.IntegrityError):
            # The savepoint rolled back. Isolate an invalid item while keeping
            # the event order of every successful sub-batch.
            if len(batch) <= 1:
                return len(batch)
            mid = len(batch) // 2
            return finish_items(batch[:mid]) + finish_items(batch[mid:])
        except (jobs.JobError, sqlite3.Error):
            # Retrying the whole queue individually cannot repair a DB failure.
            return len(batch)

    def flush_items():
        nonlocal journal_failures
        if pending_items:
            batch = tuple(pending_items)
            pending_items.clear()
            journal_failures += finish_items(batch)

    def queue_item(endpoint, row, observation):
        if observation:
            state = 'unreachable' if row.get('error') == 'UNREACHABLE' else 'done'
            pending_items.append((endpoint, state, observation, row.get('error_code')))
        else:
            pending_items.append((endpoint, 'partial', None, None))
        if len(pending_items) >= jobs.SCAN_BATCH_SIZE:
            flush_items()

    job_window = _job_window(db, collection_id, job_id, frozen_candidates, finished_candidates,
                             recheck=recheck and not recheck_passing)
    if _after_item_rowid is not None:
        # This run only appends while its single writer owns the workbench.
        # The cursor is process-local. Recovery always re-reads the full queue.
        job_window = ('SELECT endpoint_id FROM job_item WHERE job_id=? AND rowid>?',
                      (job_id, _after_item_rowid))
    window = job_window or _collection_window(db, collection_id)
    if (find.enabled or include_finished) and recheck and not recheck_passing and finished_candidates:
        # A durable worker reports the whole job even without a search
        # target. Rebuild distinct IPs from this job's live observations.
        for proxy, row in _finished_job_measurements(db, job_id, scope, access, admission_policy):
            if proxy not in finished_candidates or not selected(proxy):
                continue
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            if counts_as_passed(row):
                passed += 1
                seeded += counted(row)
    # Explicit rechecks do not use old verdicts to select or skip items.
    # A short search can start before loading history. An ordinary
    # continuation and a passing-only watch still need existing verdicts.
    short_search = ((find.enabled and find.n - seeded <= CANDIDATE_PAGE)
                    or (max_requests is not None and max_requests <= CANDIDATE_PAGE))
    defer_recheck = recheck and not recheck_passing and short_search
    # A legacy table can hold several jobs per endpoint. Choose its winner
    # before checking age so an expired newer verdict cannot revive an old one.
    defer_expired = (not recheck and not recheck_passing and short_search
                     and tuple(schema.primary_key(db, 'results')) == schema.RESULTS_KEY)
    prior = () if defer_recheck else _scoped_measurements(
        db, profile, scope, access, admission_policy, frozen=frozen_candidates, compact=True, window=window,
        fresh_at=now if defer_expired else None)
    for proxy, row, endpoint_id, prior_observation in prior:
        if recheck_passing:
            if not (selected(proxy) and counts_as_passed(row)):
                continue
            previous[proxy] = core.measurement_context(row)
            continue
        if recheck:
            previous[proxy] = core.measurement_context(row)
            continue
        # A normal continuation may skip a result only while its verdict is still
        # trustworthy.  In particular, UNREACHABLE and expired rows are pending on
        # the next scan; treating every row as done made a dead proxy permanent.
        # "Trustworthy" is the one admission contract, not a local freshness test:
        # a row with no recorded lifetime is never assumed fresh.
        if (core.observation_state(row) != core.OBSERVATION_MISSING and not row.get('error') and not row.get('error_code')
                and core.time_state_of(row, now, admission_policy)['state'] == core.TIME_OK):
            done.add(proxy)
            if not selected(proxy):
                continue
            if job_store is not None and job_id and proxy not in finished_candidates:
                if batch_writer is not None:
                    queue_item(endpoint_id, row, prior_observation)
                elif prior_observation:
                    finish_job_item(job_store, job_id, endpoint_id, row, prior_observation)
                else:
                    item = job_store.claim(job_id, item_id=endpoint_id)
                    if item is not None:
                        job_store.finish_item(job_id, item.item_id, 'partial', verdict={'reused': True})
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            if counts_as_passed(row):
                passed += 1
                seeded += counted(row)
            continue
        if not defer_expired:
            previous[proxy] = core.measurement_context(row)
    flush_items()
    if journal_failures:
        # A stopped or incomplete queue cannot seed another run as complete.
        raise WorkbenchError('Не удалось обновить очередь сохранённых проверок.', 'E_STATE_JOB_TRANSITION')
    done.update(finished_candidates)
    if recheck_passing:
        only = set(previous)
    if _batches is not None and _batches.collect_cost is not None:
        _batches.collect_cost()
    db.commit()

    # The scope, counted without materialising it: the progress of a sweep of a
    # half-million addresses has to have a denominator before the first probe.
    total = 0
    initial = 0
    source_bytes = 0
    queue = [] if open_job is not None and job_id is None else None
    unfiltered = (only is None and queue is None and protocol in (None, 'all')
                  and not exclude_hosting and not countries and not getattr(criterion, 'active', False))
    if unfiltered and frozen_candidates is not None:
        # Both sets have already been restricted to the job's live members.
        total, initial = len(frozen_candidates), len(done)
        source_bytes = sum(_candidate_line_bytes(proxy) for proxy in frozen_candidates if proxy not in done)
    elif (unfiltered and not done and frozen_candidates is None
          and db.execute('PRAGMA encoding').fetchone()[0] == 'UTF-8'):
        # Count unsorted membership once. BLOB length counts exactly the
        # UTF-8 bytes the feeder will emit, including one newline per row.
        total, source_bytes = db.execute(
            "SELECT count(*), coalesce(sum(length(CAST(e.canonical AS BLOB)) + 1), 0) "
            "FROM membership m CROSS JOIN endpoints e ON e.id=m.endpoint_id "
            "WHERE m.collection_id=? AND e.canonical>''", (collection_id,)).fetchone()
    else:
        scope_addresses = frozen_candidates if frozen_candidates is not None else candidate_pages(db, collection_id)
        for proxy in scope_addresses:
            if (only is not None and proxy not in only) or not selected(proxy):
                continue
            total += 1
            if proxy in done:
                initial += 1
                continue
            source_bytes += _candidate_line_bytes(proxy)
            if queue is not None:
                queue.append(proxy)
    if queue is not None:
        job_id = open_job(queue)

    needs_more = not find.enabled or seeded < find.n
    if (find.enabled and needs_more and find.what == 'exit'
            and not exit_address_possible(config, probe, expensive_probe)):
        # Asked for a unit this profile cannot produce at all.  Saying so before
        # the first probe is the difference between a run that costs a minute and
        # a run that costs the whole budget to report `found=0`.
        message = tr(
            'Нельзя набрать подтверждённые выходные IP: в профиле нет judge. '
            'Добавьте --judge-url (он же включает проверку анонимности) или считайте '
            'адреса через --count-what ip.',
            'Cannot reach the requested number of confirmed exit IPs: this profile has no judge. '
            'Add --judge-url (it also turns the anonymity check on) or count addresses with '
            '--count-what ip.')
        if progress:
            print(message, file=sys.stderr, flush=True)
        counts = {'endpoints': passed, 'unique_ips': len(unique_ips), 'exit_ips': len(unique_exits),
                  'local_denied': status_counts['local_denied']}
        if run_state is not None:
            run_state.update(profile=profile, state='partial', stop_reason='want_unreachable_exit',
                             scope_candidates=total, checked=initial, pending=max(0, total - initial),
                             passed=passed, found=seeded, count_what=find.what, workers=0,
                             peak_inflight=0, peak_requests=0, rate=rate, requests=0, concurrency={}, **counts)
        if on_progress:
            on_progress(dict(phase='scanning', profile=profile, checked=initial, candidates=total,
                             passed=passed, pending=max(0, total - initial), state='partial',
                             stop_reason='want_unreachable_exit', scope_candidates=total, speed=0.0,
                             found=seeded, eta_seconds=None, workers=0, peak_inflight=0, peak_requests=0, rate=rate,
                             concurrency={}, reputation=status_counts, unreachable=0, **counts))
        return profile

    # Other profiles only influence the order of pending probes. When
    # stored measurements already meet the goal, never read their payloads.
    proven = set()
    paged_priority = short_search and total > CANDIDATE_PAGE
    if initial < total and needs_more:
        # A small search often stops inside the first page. First establish
        # whether a priority pass is needed at all, preserving shuffle order.
        proven = _prior_successes(db, profile, window, first_only=paged_priority)

    unreachable = 0
    started = last_commit = time.monotonic()

    # The budgets of the run.  ``--workers`` is the ceiling the user asks for, not
    # the number of workers: the chain derives its own from the descriptors the
    # process really has and from the RAM each in-flight measurement may hold,
    # and moves that number with the observed success rate.  ``--max-requests``
    # and ``--run-max-bytes`` are the totals a stage is charged against, and the
    # probes reserve every request and its body allowance before I/O.
    pending_count = total - initial if needs_more else 0
    workers = _check_workers(workers, pending_count, config.get('targets') or (), max_per_host, min_host_interval_s)
    budgets = _check_budgets(config, workers, source_bytes=source_bytes,
                             max_requests=max_requests, max_bytes=max_bytes, deadline_s=deadline_s)
    # One target: the expensive stage's.  The judge is somebody else's service
    # and the bandwidth test reads a body, so the share it may take is bounded
    # separately from the run's own total.
    targets = ()
    if expensive_probe is not None:
        judge_requests = max_requests if max_requests is None else max(1, max_requests // 2)
        if _batches is not None and _batches.request_limit is not None:
            judge_requests = max(0, max(1, _batches.request_limit // 2) - _batches.expensive_requests)
        targets = (chain.TargetPolicy(EXPENSIVE_TARGET, max_inflight=max(1, int(target_inflight)),
                                      max_requests=judge_requests),)
    limits = chain.Limits(max_per_host=max(1, int(max_per_host)),
                          min_host_interval_s=max(0.0, float(min_host_interval_s)),
                          targets=targets)
    access_store = None
    observation_location = None
    # What the scope already holds when the run starts.  ``completed`` counts a
    # row from the moment the scope is satisfied, so "how much of the scope is
    # done" is one number throughout the run and not one that jumps when the
    # first new verdict is written.
    completed = initial
    committed = initial
    dirty_batch = asyncio.Event() if job_store is not None and job_id else None

    def save_check_cost(counters):
        if _batches is not None:
            counters['expensive'] = engine.target_used(EXPENSIVE_TARGET)
        on_checkpoint(counters)

    def commit_results(counters=None):
        nonlocal last_commit, committed
        flush_items()
        if counters is not None:
            save_check_cost(counters)
        if _batches is not None and _batches.collect_cost is not None:
            _batches.collect_cost()
        db.commit()
        committed = completed
        if dirty_batch is not None:
            dirty_batch.clear()
        last_commit = time.monotonic()

    async def commit_when_idle():
        # A durable worker can spend requests before the first result.
        # Record that initial wait promptly, then sample long waits at a
        # bounded rate. Other scans wake only when a batch opens.
        interval = SCAN_IDLE_COMMIT_S if on_checkpoint is not None else None
        while True:
            try:
                async with asyncio.timeout(interval):
                    await dirty_batch.wait()
            except TimeoutError:
                if not dirty_batch.is_set():
                    save_check_cost(run_counters())
            if on_checkpoint is not None:
                interval = SCAN_CHECKPOINT_S
            if not dirty_batch.is_set():
                continue
            # Never keep the SQLite write lock for the next slow reply.
            count = completed
            await asyncio.sleep(SCAN_IDLE_COMMIT_S)
            if dirty_batch.is_set() and count == completed:
                commit_results(run_counters() if on_checkpoint is not None else None)

    result_sql = INSERT_RESULT
    if pending_count and tuple(schema.primary_key(db, 'results')) == schema.RESULTS_KEY:
        result_sql = UPSERT_RESULT
    encode_result = json.JSONEncoder(ensure_ascii=False).encode
    deferred_history = (defer_recheck or defer_expired) and pending_count > 0 and db.execute(
        'SELECT 1 FROM results WHERE profile_id=? AND profile_revision=? '
        'AND access_id=? AND access_revision=? LIMIT 1',
        (profile, scope.profile_revision, access.access_id, access.access_revision)).fetchone() is not None
    # _scoped_measurements binds six fixed values before the endpoint IDs.
    lookup_size = min(500, max(1, db.getlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER) - 6))

    # One queue, the same number parked on busy hosts, plus the active
    # workers. Unfinished attempts must not grow the history cache forever.
    history_capacity = 2 * budgets.max_queue_items + workers
    unread = set()
    ready = {}

    def take_history(proxy):
        if not deferred_history:
            return schema.endpoint_id(proxy), previous.pop(proxy, None)
        if proxy not in ready:
            # A handful of replies can finish a short search. After that,
            # read the outstanding queue together, including addresses
            # fed before the first worker finished. Replies can be out
            # of order, so always key history by the canonical address.
            if completed - initial < 4 or proxy not in unread:
                unread.discard(proxy)
                batch = [proxy]
            else:
                batch = list(unread)
                unread.clear()
            for start in range(0, len(batch), lookup_size):
                endpoints = []
                for name in batch[start:start + lookup_size]:
                    endpoint = schema.endpoint_id(name)
                    endpoints.append(endpoint)
                    ready[name] = endpoint, None
                marks = ','.join('?' * len(endpoints))
                history = _scoped_measurements(db, profile, scope, access, admission_policy,
                                               frozen=frozen_candidates, compact=True, window=(marks, endpoints))
                for name, old, endpoint, _ in history:
                    # apply_measurement filters the old evidence once.
                    ready[name] = endpoint, old
        return ready.pop(proxy)

    def prepare_measurement(proxy, row):
        country = country_of(proxy)
        if country:
            row['country'] = country
        # The collection stream contains existing endpoints. Re-inserting the
        # same endpoint here adds an indexed write and a schema lookup to every
        # measurement without changing the row.
        endpoint, old = take_history(proxy)
        # One measurement folded into the row by the one admission contract:
        # ``valid_until`` is written here, once, from the measurement time and
        # the policy of this profile revision, and is never recomputed at export
        # time.
        measurement = core.Measurement(
            endpoint_id=endpoint, checked_at=row.get('checked_at'), verdict=row,
            error=row.get('error'), job_id=job_id, network_id=network_id,
            ok=result_allowed(row, min_success))
        merged = core.apply_measurement(old, measurement, admission_policy,
                                        access=access, collection_id=collection_id,
                                        profile=(profile, int(profile_revision or 1)))
        merged.setdefault('proxy', proxy)
        return endpoint, merged

    def write_measurement(proxy, endpoint, merged):
        # A deferred write must retain its original job, not the current
        # batch's scope, input set, history cache or transport.
        nonlocal access_store, observation_location
        observation_id = None
        payload = encode_result(merged)
        # The measurement of record is written first and the result row points
        # at it, so no stop can leave a result without an observation behind it.
        # It exists only when the run is a tracked job.
        if job_store is not None and job_id:
            if access_store is None:
                schema.ensure_observation_lookup(db)
                from .observation_geo import Snapshot
                access_store = _observation_access_store(db)
                observation_location = Snapshot(db, country_of)
            observation_id = record_observation(
                db, merged, job_id=job_id, endpoint_id=endpoint, access=access,
                profile=profile, profile_revision=profile_revision, provider_of=provider_of,
                access_store=access_store, _result_json=payload, _location=observation_location)
        db.execute(result_sql, (
            profile, proxy, payload, endpoint,
            access.access_id or '', int(access.access_revision or 0), profile,
            int(profile_revision or 1),
            merged.get('checked_at'), merged.get('valid_until'),
            merged.get('error_code'), merged.get('error_stage'), job_id or '',
            observation_id))
        return observation_id

    def store(proxy, row, passed_ok):
        """Store and count the same verdict that advanced the search goal."""
        nonlocal completed, passed
        if not db.in_transaction:
            db.execute('BEGIN')
            if dirty_batch is not None:
                dirty_batch.set()
        endpoint, merged = prepare_measurement(proxy, row)
        observation_id = write_measurement(proxy, endpoint, merged)
        completed += 1
        status = reputation_status(merged)
        status_counts[status] = status_counts.get(status, 0) + 1
        # The three units of the report beside the one the chain counts: the
        # host of every address that passed and the exit address the judge
        # confirmed.  A proxy nobody measured through a target has no exit IP,
        # and "no exit IP" is not "the exit is the proxy's own address".
        if passed_ok:
            passed += 1
            counted(merged)
        if observation_id is not None:
            if batch_writer is not None:
                queue_item(endpoint, merged, observation_id)
            else:
                finish_job_item(job_store, job_id, endpoint, merged, observation_id)
        # Flush at least once a second while measurements arrive, or every
        # thousand fast results. Tiny batches rewrite the same index pages and
        # stall a large scan on Windows; cancellation still commits in finally.
        if on_checkpoint is None and (completed % 1000 == 0 or time.monotonic() - last_commit >= 1):
            commit_results()

    # -- the chain's own source, stages and result stream --------------------

    def candidate_chunk(batch):
        if deferred_history:
            # Some probes may be deferred without ever writing a row.
            # Dropping old hints is safe: a late reply can read by ID.
            if len(unread) + len(ready) > history_capacity:
                unread.clear()
                ready.clear()
            unread.update(batch)
        return ('\n'.join(batch) + '\n').encode('utf-8')

    async def candidates():
        """The scope as a bounded byte stream, one page at a time.

        This is the source half of the chain: the corpus is read a page at a
        time and handed to the pipeline as a stream, so the first probes start
        while the last addresses are still being read, and a run holds a page of
        the collection instead of all of it.  ``collect`` still fills the
        collection first — the addresses have to be in the database to be a
        scope — but from here the bytes flow into the measurements directly.
        """
        if initial == total:
            return
        # Feed enough input to fill the queue and yield to its workers.
        # Selection and shuffling still see a full database page.
        chunk_size = min(CANDIDATE_PAGE, budgets.max_queue_items + 1)
        # Proven addresses first, so the first results of a run are the ones
        # most likely to work.  With an empty known-good index the order is the
        # address order, which is also the cheapest order to insert into SQLite.
        phases = (True, False) if proven else (None,)
        for phase in phases:
            # Pages come in address order, so the thousands of ports some lists
            # publish for one IP arrive together and every worker queued behind
            # that one host (a 663k corpus ran at 28 checks/s).  The first port
            # of a host goes out at once; further ports of the same host wait and
            # are sent afterwards one per host per round, so hosts stay in
            # parallel and the per-host limit still holds.
            spread = HostSpread()
            for page in _candidate_batches(db, collection_id, CANDIDATE_PAGE, job_window=job_window):
                if phase and paged_priority:
                    # Restrict lookups by the indexed endpoint key. Retain the
                    # matches for the second pass so no address is sent twice.
                    for start in range(0, len(page), lookup_size):
                        part = page[start:start + lookup_size]
                        marks = ','.join('?' * len(part))
                        ids = f'SELECT id FROM endpoints WHERE canonical IN ({marks})'
                        proven.update(_prior_successes(db, profile, (ids, part)))
                if want:
                    # find-N mode shuffles so early results are not all from one
                    # subnet or source.  Per page, so the shuffle is still spread
                    # over the corpus without materialising the corpus to do it.
                    random.shuffle(page)
                body = []
                for proxy in page:
                    if (only is not None and proxy not in only) or not selected(proxy):
                        continue
                    if proxy in done:
                        # Its verdict is still trustworthy, so this run does not
                        # measure it again — the same rule the whole continuation
                        # is built on, applied where the addresses are read.
                        continue
                    if phase is not None and (proxy in proven) is not phase:
                        continue
                    if spread.admit(proxy):
                        body.append(proxy)
                        if len(body) == chunk_size:
                            yield candidate_chunk(body)
                            body.clear()
                if body:
                    yield candidate_chunk(body)
                # With many ports of one host a page may enqueue just one
                # address, or none. Give workers a turn and let the stream
                # reader check its stop flags before fetching another page.
                await asyncio.sleep(0)
                if limiter._interrupted.is_set():
                    return
                yield b''
            for batch in spread.rounds(page_size=chunk_size):
                yield candidate_chunk(batch)

    rows: dict[str, dict] = {}
    store_failures: list[str] = []
    incomplete_probes = 0

    def incomplete_result(proxy, stage, row):
        nonlocal incomplete_probes
        incomplete_probes += 1
        unread.discard(proxy)
        ready.pop(proxy, None)
        rows.pop(proxy, None)
        return chain.StageOutcome(stage, False, code='E_STATE_NO_OBSERVATION',
                                  requests=measurement_requests(row), bytes=measurement_bytes(row))

    def finish(proxy, passed_ok):
        """Write the verdict the chain has just decided, before the next item.

        Durability belongs here, inside the chain, and not in the consumer of
        the result stream: a run interrupted between the decision and the
        hand-off would otherwise lose a measurement it had already paid for and
        re-measure the address next time.  A write that fails is counted rather
        than raised — one unwritable row must not take the run down — and the
        count is reported with the rest of the run.
        """
        row = rows.pop(proxy, None)
        if row is None:
            return
        if job_id and job_store is not None:
            row['check_passed'] = bool(passed_ok)
        limiter.record(proxy, row.get('samples'), passed_ok, row, persist)

    def persist(proxy, row, passed_ok):
        if _batches is not None and proxy in _batches.held:
            _batches.resolved.add(proxy)
            return
        try:
            store(proxy, row, passed_ok)
        except Exception as exc:  # noqa: BLE001 - one row must not end the run
            store_failures.append(type(exc).__name__)

    def reject_local(proxy, stage):
        verdict = local_denial(proxy, policy, active_denylist)
        if not verdict:
            return None
        rows[proxy] = blocked_result(proxy, verdict)
        finish(proxy, False)
        return chain.StageOutcome(stage, False, code='LOCAL_DENIED', failed_stage='reputation')

    async def cheap_stage(item, *, stage, limit):
        """The cheap stage: does anything accept a connection at this address?

        A TCP connect is a fraction of a full request and no HTTP request at all,
        so it is charged no request — only the descriptors it holds.  Most public
        addresses are dead, and dropping them here is what keeps a sweep of a
        large corpus affordable.
        """
        nonlocal unreachable
        proxy = item.endpoint
        limiter.check()
        denied = reject_local(proxy, stage)
        if denied is not None:
            return denied
        try:
            with limit.budget:
                if await reachable(proxy, prefilter_timeout):
                    return chain.StageOutcome(stage, True)
        except OSError as exc:
            if _network_down(exc):
                limiter.network_down()
            raise
        unreachable += 1
        rows[proxy] = unreachable_result(proxy)
        finish(proxy, False)
        return chain.StageOutcome(stage, False, code='UNREACHABLE', failed_stage='tcp')

    def _verdict(stage, row, *, final):
        """One stage's own answer, and the verdict the whole run will record.

        ``final`` is the stage that applies the run's own policy (denylist,
        anonymity level, latency) and therefore the last word; an earlier stage
        only reports whether the measurement itself worked.  The verdict is
        returned as well as the stage outcome, because it is the one number the
        store and the chain's find-N must agree on — decided once, here.
        """
        ok = counts_as_passed(row) if final else _worked(row)
        if ok:
            return chain.StageOutcome(stage, True, exit_ip=exit_address_of(row) or None,
                                      latency_ms=_number(row.get('latency_ms')) or None,
                                      requests=measurement_requests(row), bytes=measurement_bytes(row)), True
        if row.get('error'):
            return chain.StageOutcome(stage, False, code=row.get('error') or 'PROBE_FAILED',
                                      failed_stage=row.get('error_stage') or 'target',
                                      latency_ms=_number(row.get('latency_ms')) or None,
                                      requests=measurement_requests(row), bytes=measurement_bytes(row)), False
        return chain.StageOutcome(stage, False, code='POLICY_REJECTED', failed_stage='policy',
                                  exit_ip=exit_address_of(row) or None,
                                  requests=measurement_requests(row), bytes=measurement_bytes(row)), False

    async def basic_stage(item, *, stage, limit):
        """The basic stage: the reputation screen, then one request per target.

        ``probe`` is the caller's own seam and is called exactly as before, with
        the profile and the rate limiter, so a caller that injects a probe gets
        the measurements it injected and no more.
        """
        proxy = item.endpoint
        limiter.check()
        if not prefilter:
            denied = reject_local(proxy, stage)
            if denied is not None:
                return denied
        limit.budget.before_request = limiter.check
        verdict = None
        if screen is not None:
            try:
                with limit.budget:
                    verdict = await screen(proxy, config)
                    limit.budget.check()
            except (chain.BudgetExhausted, MeasurementDeferred):
                raise
            except Exception:
                verdict = {'status': 'unknown', 'checked_at': time.time(), 'error': 'SCREEN_ERROR',
                           'local_rule': None, 'dnsbl': []}
            if not isinstance(verdict, dict) or not isinstance(verdict.get('status'), str):
                verdict = {'status': 'unknown', 'checked_at': time.time(), 'error': 'SCREEN_ERROR',
                           'local_rule': None, 'dnsbl': []}
            if verdict_blocks(verdict, strict):
                rows[proxy] = blocked_result(proxy, verdict)
                finish(proxy, False)
                return chain.StageOutcome(stage, False,
                                          code=str(verdict.get('status') or 'BLOCKED').upper(),
                                          failed_stage='reputation')
            limiter.check()
        try:
            with limit.budget:
                row = await probe(proxy, config, limiter)
                limit.budget.check()
        except (chain.BudgetExhausted, MeasurementDeferred):
            raise
        except Exception as exc:
            local = local_os_error(exc)
            if local is not None:
                if _network_down(local):
                    limiter.network_down()
                # Not a verdict: the chain records a failed stage, the limit
                # shrinks and the address stays pending for the next run.
                raise
            # One malformed proxy must never stop the whole scan, and the reason
            # it died is recorded with a stage so the funnel can count it.
            row = unreachable_result(proxy)
            row['error'] = type(exc).__name__
            row['error_stage'], row['error_code'] = diagnostics.classification(exc)
        if not _finished_probe(row, proxy):
            return incomplete_result(proxy, stage, row)
        row.setdefault('proxy', proxy)
        if verdict is not None:
            row['reputation'] = verdict
        rows[proxy] = row
        outcome, ok = _verdict(stage, row, final=expensive_probe is None)
        # A failed basic check never reaches the expensive stage.  Persist its
        # verdict here even when judge/speed probes are configured.
        if not outcome.ok or expensive_probe is None:
            finish(proxy, ok)
        return outcome

    async def expensive_stage(item, *, stage, limit):
        """The expensive stage: what only a proxy that already works may cost.

        The judge is somebody else's service and the bandwidth test reads a body:
        this is where the per-target limits and the run's byte budget apply, which
        is exactly what did not happen while both were folded into one call.
        """
        proxy = item.endpoint
        limiter.check()
        limit.budget.before_request = limiter.check
        row = rows.get(proxy)
        if row is None:  # pragma: no cover - the basic stage always stores a row
            return chain.StageOutcome(stage, True)
        try:
            with limit.budget:
                row = await expensive_probe(proxy, config, limiter, row)
                limit.budget.check()
        except (chain.BudgetExhausted, MeasurementDeferred):
            raise
        except Exception as exc:
            # A judge that failed is unknown, never a pass, and it must not throw
            # away a working measurement: the basic verdict stands and the reason
            # is recorded on the row.
            row = dict(row)
            row['expensive_error'] = type(exc).__name__
        if not isinstance(row, dict):
            row = dict(rows.get(proxy) or unreachable_result(proxy))
        if not _finished_probe(row, proxy):
            return incomplete_result(proxy, stage, row)
        row.setdefault('proxy', proxy)
        rows[proxy] = row
        outcome, ok = _verdict(stage, row, final=True)
        finish(proxy, ok)
        return outcome

    planned_requests = 1
    if probe is _HTTP_CHECKER or service_limits is not None or expensive_probe is not None:
        planned_requests = _requests_per_item(
            config, pending_count, max_requests, judge=expensive_probe is not None and bool(config.get('anonymity')))
    config_chain = chain.PipelineConfig(
        sources=(chain.SourceSpec(source_id=f'collection:{collection_id}', fetch=candidates),),
        budgets=budgets, limits=limits, find=find, on_want_reached=limiter.want_reached,
        cancel_on_goal=cancel_on_goal,
        requests_per_item=planned_requests,
        # What the store already proves in the requested unit.  Those verdicts are
        # not measured again, so the chain cannot count them a second time.
        initial_met=seeded,
        initial_ips=frozenset(unique_ips), initial_exit_ips=frozenset(unique_exits),
        runners=chain.Runners(cheap=cheap_stage if prefilter else None,
                               basic=basic_stage,
                               expensive=expensive_stage if expensive_probe is not None else None),
        normalize=_already_canonical, parse=chain.parse_lines,
        run_cheap=bool(prefilter), run_basic=True,
        run_expensive=expensive_probe is not None,
        # Deliberate decision, not a default: every proxy this run is willing to
        # publish pays for the expensive stage.
        #
        # `EXPENSIVE_UNTIL_N` stops paying for the judge and the bandwidth
        # download as soon as the requested N is met.  That is the right policy
        # for a run whose *only* goal is "give me N", and it is wrong for this
        # one: `--min-anonymity` is a filter, not a goal.  A row that skipped the
        # expensive stage has no anonymity verdict at all, so `core.Policy`
        # ranks it `unknown` and drops it from the export -- and a corpus of
        # 4000 addresses measured with `--want 5` would yield 5 elite proxies
        # and 3995 silent rejections, with the filter looking like it had
        # rejected 3995 addresses.  Under `ALL_PASSING` every passing address
        # gets a real level, and the export is "the elite ones" instead of "the
        # first five measured".
        #
        # The price is real -- one judge request and one body-sized download per
        # passing address -- and it is what `--max-requests`, `--deadline`,
        # `--judge-concurrency` and the per-target budgets exist to bound.  A
        # run that stops early leaves the unmeasured rows with no verdict at all,
        # which is the honest state; it does not leave them with a wrong one.
        expensive_policy=chain.EXPENSIVE_ALL_PASSING,
        carry_fresh_prior=False)
    if _batches is not None:
        if _batches.hosts is None:
            _batches.hosts = chain.HostLimiter(max_per_host=limits.max_per_host,
                                              min_interval_s=limits.min_host_interval_s)
        _batches.flush_items = flush_items
    clock = chain.SystemClock()
    deadline_at = None
    if _batches is not None and _batches.deadline is not None and not _finished_only:
        # The coordinator uses monotonic(); the pipeline clock uses
        # perf_counter(). Map the remaining duration, not their epochs.
        deadline_at = clock.monotonic() + (_batches.deadline - time.monotonic())
    engine = chain.Pipeline(config_chain, clock=clock, control=limiter.control,
                            deadline_at=deadline_at,
                            hosts=_batches.hosts if _batches is not None else None,
                            concurrency=EndpointConcurrency(
                                minimum=1, maximum=budgets.worker_ceiling(),
                                target_success=0.8, window=16, increase=2, decrease_factor=0.5))

    cached_pass = passed > 0

    def run_counters():
        """Numerical progress only. Request charges include work still in flight."""
        spent = engine.resources()
        timings = engine.live_metrics()
        return dict(scope_candidates=total, checked=completed, pending=max(0, total - completed),
                    time_to_first_pass_s=0.0 if cached_pass else timings.time_to_first_pass_s,
                    time_to_n_s=timings.time_to_n_s,
                    passed=passed, found=engine.progress().met, endpoints=passed, unique_ips=len(unique_ips),
                    exit_ips=len(unique_exits), local_denied=status_counts['local_denied'],
                    workers=budgets.worker_ceiling(), peak_inflight=spent.peak_inflight,
                    peak_requests=spent.peak_requests, active_requests=spent.active_requests,
                    rate=rate, requests=spent.requests,
                    bytes=spent.bytes, peak_fds=spent.peak_fds)

    if _batches is not None and on_checkpoint is not None:
        # A source commit also drains the check journal, including any
        # request already in flight before the next periodic checkpoint.
        _batches.check_cost = lambda: save_check_cost(run_counters())

    def publish(*, file_only=False):
        elapsed = max(0.001, time.monotonic() - started)
        speed = (completed - initial) / elapsed
        eta = (total - completed) / speed if speed else 0
        incomplete = completed < total
        counts = run_counters()
        found_now = counts['found']
        state, reason, detail = engine.stopped()
        if reason in ('budget_exhausted', 'deadline_exceeded'):
            # The budget ended the run, and the budget's own code is reported in
            # place of the bare reason: "stopped" does not say which ceiling was
            # reached or how much of it was spent.
            snapshot_state = 'partial'
            stop_reason = detail or reason
        elif recheck_passing:
            snapshot_state = 'partial'
            stop_reason = 'recheck_passing'
        elif reason in ('cancelled', 'paused', 'stopped'):
            # A run that did not finish is "stopped" to everything downstream —
            # the job, the export, the report.  The chain's finer reason is kept
            # beside it rather than replacing it.
            snapshot_state = 'partial'
            stop_reason = 'stopped'
        elif reason == 'want_reached':
            snapshot_state = 'partial' if incomplete else 'complete'
            stop_reason = 'want_reached'
        elif reason == 'items_exhausted':
            snapshot_state, stop_reason = 'complete', 'complete'
        elif incomplete and want and found_now >= want:
            snapshot_state = 'partial'
            stop_reason = 'want_reached'
        elif incomplete:
            snapshot_state = 'partial'
            stop_reason = 'stopped'
        else:
            snapshot_state = 'complete'
            stop_reason = 'complete'
        if find.enabled and not incomplete and found_now < find.n:
            # The sweep finished and the requested unit is still short.  Saying
            # `complete` alone left "N unique IPs" indistinguishable from a
            # corpus of nothing; the reason names the unit that was unreachable.
            stop_reason = ('want_unreachable_' + find.what if not found_now
                           else 'want_short_' + find.what)
        if incomplete_probes and reason == 'items_exhausted':
            snapshot_state, stop_reason = 'partial', 'E_STATE_NO_OBSERVATION'
        if limiter.backoff:
            snapshot_state, stop_reason = 'partial', limiter.backoff['stop_reason']
        if journal_failures or store_failures:
            snapshot_state, stop_reason = 'partial', 'E_DATA_WRITE'
        metrics = engine.live_metrics()
        target_info = {k: v for k, v in limiter.backoff.items() if k != 'stop_reason'}
        if run_state is not None and not file_only:
            run_state.update(profile=profile, state=snapshot_state, stop_reason=stop_reason,
                             chain_stop=reason, chain_state=state,
                             expensive_policy=config_chain.expensive_policy,
                             run_expensive=config_chain.expensive_required,
                             count_what=find.what,
                             concurrency=metrics.concurrency, **target_info, **counts)
        if on_progress:
            on_progress(dict(phase='scanning', profile=profile, candidates=total,
                             state=snapshot_state, stop_reason=stop_reason, chain_stop=reason,
                             speed=round(speed, 2), eta_seconds=round(eta) if speed else None,
                             concurrency=metrics.concurrency,
                             reputation=status_counts, unreachable=unreachable, **target_info, **counts))
        if progress and not file_only:
            print(tr(f'Проверено {completed}/{total}; {speed:.1f} прокси/с; осталось ~{eta / 60:.1f} мин', f'Checked {completed}/{total}; {speed:.1f} proxies/s; ~{eta / 60:.1f} min left'), flush=True)

    async def reporter():
        while True:
            # A progress callback may inspect the queue on the same connection.
            flush_items()
            publish()
            if not _gui_progress:
                await asyncio.sleep(2)
                continue
            # The GUI callback only writes the progress file. Sample changing
            # counters between the ordinary console and queue updates without
            # flushing SQLite or rewriting a stalled check on every tick.
            before = progress_mark()
            for _ in range(3):
                await asyncio.sleep(.5)
                current = progress_mark()
                if current != before:
                    publish(file_only=True)
                    before = current
            await asyncio.sleep(.5)

    def progress_mark():
        spent = engine.resources()
        return completed, spent.requests, spent.active_requests, spent.bytes

    def unmeasured(result):
        """Whether a result is a measurement the run must not record as one.

        A spent budget ends the run; it does not make the addresses it did not
        reach dead.  Such an item never reaches a runner at all — the gate
        refuses the stage before the socket is opened — so nothing was written
        for it and nothing has to be taken back.  The check stays as the one place
        that says so, in case a stage ever fails for a budget reason after it
        started.
        """
        codes = {outcome.code for outcome in result.stages if not outcome.ok}
        if codes & {chain.E_LIMIT_BUDGET, chain.DEADLINE_EXCEEDED, chain.E_LIMIT_BODY}:
            rows.pop(result.endpoint, None)
            return True
        return False

    reporter_task = None
    idle_task = None

    try:
        async def consume():
            """Drain the result stream; the verdicts are already written.

            Each item is written the moment the chain decides it, inside the
            stage that decided it, so an interrupted run keeps what it measured
            and never writes it twice.  The stream is still read here, because a
            chain whose results nobody takes blocks once its queue is full.
            """
            try:
                async for result in engine.stream():
                    unmeasured(result)
                    # The stage has now settled its reservation and the
                    # pipeline has credited this result toward the goal.
                    if (on_checkpoint is not None and db.in_transaction
                            and (completed - committed >= 1000 or time.monotonic() - last_commit >= 1)):
                        commit_results(run_counters())
            finally:
                # The chain is over, so the live report is over with it.  Left
                # running it would keep the run alive after the last result.
                if reporter_task is not None:
                    reporter_task.cancel()
                if idle_task is not None:
                    idle_task.cancel()

        async with asyncio.TaskGroup() as group:
            if progress or on_progress:
                reporter_task = group.create_task(reporter())
            if dirty_batch is not None:
                idle_task = group.create_task(commit_when_idle())
            group.create_task(consume())
    finally:
        try:
            if _batches is not None and job_store is not None and job_id:
                _batches.hold(limiter, job_store, job_id, prepare_measurement, write_measurement)
            else:
                limiter.settle_failures(persist)
            commit_results(run_counters() if on_checkpoint is not None else None)
        except BaseException:
            db.rollback()
            raise
        finally:
            rows.clear()
            if _batches is not None:
                _batches.check_cost = None
                _batches.flush_items = None
                _batches.expensive_requests += engine.target_used(EXPENSIVE_TARGET)
            publish()
    if incomplete_probes and run_state is not None:
        run_state['incomplete_probes'] = incomplete_probes
    if journal_failures and run_state is not None:
        run_state['job_item_failures'] = journal_failures
    if store_failures and run_state is not None:
        # A verdict the run decided and could not write is not a verdict the user
        # can rely on, so it is named rather than counted away.
        run_state['store_failures'] = len(store_failures)
        run_state['store_failure_kinds'] = sorted(set(store_failures))
    return profile


def _observation_access_store(db):
    from . import secrets as secretstore
    return secretstore.AccessStore(db, secretstore.vault_for_database(db), commit=False)


def anonymous_access(db, endpoint_id, scheme, *, store=None):
    """The credential-free access identity of one endpoint (``secrets``).

    An address without a login is still measured *as somebody*, and the schema
    says so: ``observations.access_id`` points at a real ``accesses`` row.  The
    identity is created through the secret store, so a credentialed endpoint and
    a public one differ only by the mode recorded there -- not by two parallel
    notions of "who measured this".
    """
    from . import secrets as secretstore
    if store is None:
        store = _observation_access_store(db)
    for access in store.list_for_endpoint(endpoint_id):
        if access.mode == secretstore.MODE_NONE:
            return access
    return store.create(endpoint_id, scheme, mode=secretstore.MODE_NONE)


def record_observation(db, row, *, job_id, endpoint_id, access, profile, profile_revision,
                       provider_of=None, access_store=None, _result_json=None, _location=None):
    """Write one finished measurement as an ``observations`` row and return its id.

    The observation is the measurement of record: the row the item refers to and
    the payload the result keeps are the same instant.  It is
    written before the job item is finished so a stop between "measured" and
    "judged" still leaves the measurement recoverable.

    ``access`` is the *consumer* identity the result row carries (the shared
    public one for the built-in scan).  The observation stores the *credential*
    identity, because that is what the foreign key names; for an address
    without a login the two are the same revision, and a rotation changes only
    the credential identity.
    """
    import uuid
    # Keep historical ASN attribution confined to the observation. Never
    # inherit it from an earlier result or a third-party source record.
    provider = provider_of(row['proxy']) if provider_of is not None else None
    asn = provider.get('asn') if isinstance(provider, dict) else None
    has_asn = type(asn) is int and 0 < asn < 2**32
    if has_asn or 'observed_asn' in row:
        row = dict(row)
        row.pop('observed_asn', None)
        if has_asn:
            row['observed_asn'] = asn
        _result_json = None
    # The tracked writer just encoded this same measurement for results.
    # Only a different observation payload needs a second serialization.
    verdict = _result_json if _result_json is not None else json.dumps(row, ensure_ascii=False)
    scheme = (formats.split(row.get('proxy', ''))[0] if row.get('proxy') else 'http')
    stored = anonymous_access(db, endpoint_id, scheme, store=access_store)
    access = core.Access(stored.id, stored.access_revision)
    observation_id = uuid.uuid4().hex
    if _location is None:
        from .observation_geo import Snapshot
        _location = Snapshot(db)
    values = (observation_id, job_id or None, endpoint_id, access.access_id or '',
              int(access.access_revision or 0), profile, int(profile_revision or 1),
              row.get('checked_at'), time.time(), verdict, row.get('error_code'), row.get('error_stage'))
    sql = ('INSERT OR REPLACE INTO observations(id, job_id, endpoint_id, access_id, access_revision, '
           'profile_id, profile_revision, started_at, finished_at, verdict, error_code, error_stage')
    if _location.supported:
        if has_asn:
            _location.record_basis(endpoint_id, provider)
        db.execute(sql + ', exit_ip, exit_country, exit_country_source, exit_country_at) '
                   'VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', values + _location.exit_fields(row))
    else:
        db.execute(sql + ') VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', values)
    return observation_id


def finish_job_item(store, job_id, endpoint_id, row, observation_id):
    """Claim the item, attach its observation and finish it.

    The order is the contract: the item leaves the queue only when a measurement
    with an explicit time exists, so a cancelled re-check keeps the previous
    payload and the queue of unfinished items survives a crash (defect 6,
    the shared contract).  A lifecycle that refuses the transition must never cost
    the measurement itself -- it is already written -- so the refusal is
    contained here and the job state stays the honest record of what happened.
    """
    from . import jobs
    try:
        item = store.claim(job_id, item_id=endpoint_id)
    except (jobs.JobError, sqlite3.Error):
        return False
    if item is None:
        return False
    try:
        store.record_observation(job_id, item.item_id, observation_id)
        state = 'unreachable' if row.get('error') == 'UNREACHABLE' else 'done'
        store.finish_item(job_id, item.item_id, state, observation_id=observation_id,
                          error_code=row.get('error_code'))
    except (jobs.JobError, sqlite3.Error, KeyError, AttributeError, TypeError):
        return False
    return True


def submit_scan_job(workbench, db, kind, *, profile, profile_revision, collection_id,
                    candidates, filters=None, budgets=None, idempotency_key=None,
                    continue_interrupted=False):
    """Register a scan in the persistent lifecycle and return its job id.

    ``idempotency_key`` makes a repeated request return the same job instead of
    starting a second one.  Every queue item is created here, so
    a restart knows what was still unfinished.

    Pass ``candidates=None`` to queue the collection's selected protocol. An explicit
    iterable (including an empty selection) retains exactly its own scope.

    ``continue_interrupted`` is for a caller that holds ``workbench.lock``, so
    no other process can be measuring: a job of this kind still ``running`` was
    left by a process that died, and it is paused instead of blocking every
    later run with ``E_CONFLICT_BUSY``.  A paused job asked for exactly the same
    work is then resumed rather than started again, so its finished items --
    the dead addresses included -- are not measured a second time.
    """
    from . import jobs
    store = workbench.jobs()
    scope = jobs.Scope(collection_id=collection_id, profile_id=profile,
                      profile_revision=int(profile_revision or 1), profile_digest=profile,
                      filters=filters or {}, budgets=budgets or {})
    if candidates is None:
        items = collection_queue(db, collection_id, protocol=scope.filters.get('protocol') or 'all')
    else:
        items = [value if isinstance(value, jobs.QueueItem) else
                 jobs.QueueItem(endpoint_id=schema.upsert_endpoint(db, value),
                                access_id=PUBLIC_ACCESS_ID, access_revision=1)
                 for value in candidates]
    db.commit()
    if continue_interrupted:
        for stale in store.jobs(state='running'):
            if stale.kind == kind or (stale.kind == 'run' and stale.scope.filters.get('cli_run')):
                store.pause(stale.id, reason_code=jobs.CODE_INTERRUPTED)
        paused_jobs = store.jobs(kind=kind, state='paused', newest_first=True)
        if paused_jobs:
            digest = jobs._input_digest(kind, scope, items)
            for paused in paused_jobs:
                if paused.input_digest == digest:
                    store.resume(paused.id)
                    store.start(paused.id)
                    return paused.id
    job = store.submit(kind, scope, items, idempotency_key=idempotency_key)
    # ``queued`` -> ``running`` before the first claim; refused with
    # E_CONFLICT_BUSY while another job is already measuring.
    try:
        store.start(job.id)
    except jobs.JobError as exc:
        # A queued job nobody runs would be picked up later by the background
        # runner as work the user never asked it to do.
        if job.state == 'queued' and not idempotency_key:
            store.cancel(job.id, reason_code=getattr(exc, 'code', None))
        raise
    return job.id


def pause_scan_job(store, job_id):
    """Leave an interrupted job resumable; a refusal is not an error here."""
    from . import jobs
    if not job_id:
        return None
    try:
        return store.pause(job_id, reason_code=jobs.CODE_INTERRUPTED)
    except (jobs.JobError, sqlite3.Error):
        return None


def finish_scan_job(store, job_id, state, reason_code):
    """Close a job with its honest state; a refusal is not an error here."""
    from . import jobs
    if not job_id:
        return None
    try:
        return store.finish(job_id, state=state, reason_code=reason_code)
    except jobs.JobError:
        return None


def run_pool_recheck(workbench, pool_id, *, job_id, protocol='all', max_seconds=None,
                     deadline_s=None, on_progress=None):
    """Run a queued ``pool_recheck`` job: measure the pool's own collection.

    The route ``POST /v1/pools/{id}/recheck`` used to create this job and
    nothing ever executed it -- no consumer of the kind existed anywhere in the
    tree, so the client got a ``job_id`` for a run that could not start.  This
    is that consumer: the same :func:`scan`, the same profile and revision the
    pool was created with, and the job is the one the observations are written
    into, so progress, recovery and the per-item states all belong to it.

    What the pool asks for travels into the run as ``want``/``count_what`` from
    :meth:`pools.PoolSpec.find_request` -- the unit is the pool's own, not a
    hard-coded one, so a pool capped per exit-IP is measured in exits.
    """
    store = workbench.jobs()
    spec = workbench.pools().require(pool_id)
    collection = str(spec.collection_id)
    profile_row = workbench.conn.execute('SELECT config FROM profiles WHERE id=?',
                                         (spec.profile_id,)).fetchone()
    if profile_row is None:
        raise WorkbenchError(
            tr(f'Профиль пула не найден: {spec.profile_id}', f'pool profile not found: {spec.profile_id}'),
            'E_STATE_PROFILE_UNKNOWN')
    config = json.loads(profile_row[0])
    status = workbench.pools().status(pool_id)
    want = int((getattr(status, 'find', None) or {}).get('n') or 0)
    count_what = str((getattr(status, 'find', None) or {}).get('what') or spec.count_unit)
    store.start(job_id)
    # `scan` answers with the profile id; the run's own state travels in
    # `run_state`, so that is where the numbers are read from.
    state = {}
    try:
        asyncio.run(scan(
            workbench.conn, config, protocol=protocol, recheck=True,
            collection_id=collection, profile_revision=int(spec.profile_revision),
            want=want, count_what=count_what, job_id=job_id, job_store=store,
            provider_of=local_provider_resolver(workbench.data),
            deadline_s=max_seconds or deadline_s, on_progress=on_progress,
            progress=bool(on_progress), run_state=state))
    except Exception as exc:  # noqa: BLE001 - the job must close honestly
        from . import jobs as joblifecycle
        finish_scan_job(store, job_id, 'failed', getattr(exc, 'code', None)
                        or joblifecycle.CODE_INTERRUPTED)
        raise
    terminal = 'succeeded' if (state or {}).get('state') == core.SELECTION_COMPLETE else 'partial'
    finish_scan_job(store, job_id, terminal, (state or {}).get('stop_reason') or 'E_VERDICT_OK')
    return {'job_id': job_id, 'state': state or {}, 'pool_id': pool_id,
            'collection_id': collection, 'profile_id': spec.profile_id,
            'profile_revision': int(spec.profile_revision),
            'want': want, 'count_what': count_what, 'job_state': terminal}


SORTS = ('recommended', 'quality', 'speed', 'stability', 'uptime', 'bandwidth')
EXPORT_ORDERS = {
    'quality': 'e.score DESC, e.latency, e.proxy',
    'speed': 'e.latency, e.reliability DESC, e.proxy',
    'stability': 'e.jitter, e.latency, e.proxy',
    'uptime': 'e.uptime DESC, e.checks DESC, e.score DESC, e.proxy',
    'bandwidth': 'e.bandwidth IS NULL, e.bandwidth DESC, e.score DESC, e.proxy',
    'recommended': 'e.recommended DESC, e.score DESC, e.proxy',
}
# Ready-made formats for other tools, next to the per-protocol host:port lists.
PROXYCHAINS_TYPES = {'http': 'http', 'socks4': 'socks4', 'socks5': 'socks5'}
PROTOCOLS = ('all', 'http', 'https', 'socks4', 'socks5')


def row_country(row, country_of=None):
    return row.get('country') or (country_of(row.get('proxy', '')) if country_of else None)


def country_resolver(db, geo=None, *, job_id=None):
    """Country from source metadata first, then the offline GeoIP database."""
    if job_id is None:
        meta = dict(db.execute('SELECT proxy, country FROM candidate_meta WHERE country IS NOT NULL'))
    else:
        # A late list may add only a handful of addresses. Do not copy
        # every collection's metadata at the start of every such batch.
        meta = dict(db.execute(
            'SELECT c.proxy,c.country FROM job_item j CROSS JOIN endpoints e ON e.id=j.endpoint_id '
            'CROSS JOIN candidate_meta c ON c.proxy=e.canonical WHERE j.job_id=? AND c.country IS NOT NULL',
            (job_id,)))
    cache = {}

    def country_of(proxy):
        if proxy not in cache:
            cache[proxy] = meta.get(proxy) or (geo.country_of(proxy) if geo else None)
        return cache[proxy]
    if isinstance(geo, geoip.CountryDB):
        country_of._exit_lookup = geo.lookup
    return country_of


def exit_country(row, country_of=None):
    """Country of the address the judge saw, which can differ from the proxy's own address."""
    address = (row.get('anonymity') or {}).get('exit_ip')
    if not address or not country_of:
        return None
    return country_of(f'http://[{address}]:1' if ':' in address else f'http://{address}:1')


def listed_counts(db, *, proxies=None):
    """Independent publisher families offering each address; mirrors count once."""
    sql = ("SELECT c.proxy,COUNT(DISTINCT COALESCE(NULLIF(i.family_id,''),c.source)) "
           "FROM candidate_seen c LEFT JOIN source_identity i ON i.source_id=c.source ")
    if proxies is not None:
        addresses = tuple(dict.fromkeys(proxies))
        counts = {}
        for start in range(0, len(addresses), 500):
            page = addresses[start:start + 500]
            where = 'WHERE c.proxy IN (' + ','.join('?' * len(page)) + ') '
            try:
                counts.update(db.execute(sql + where + 'GROUP BY c.proxy', page))
            except sqlite3.Error:
                return {}
        return counts
    try:
        return dict(db.execute(sql + 'GROUP BY c.proxy'))
    except sqlite3.Error:
        return {}


def source_map(db, profile=None, *, proxies=None):
    """Return every source key associated with a candidate.

    ``candidate_meta.source`` is retained as a first-seen compatibility
    field, but it is not authoritative: the many-to-many ``candidate_seen``
    table is what prevents source health and recommendations from depending
    on collection order.

    With ``profile`` only addresses that have a result in that profile are
    mapped.  Pass ``proxies`` alone for a page already scoped to a profile:
    both source tables are indexed by proxy, so no results join is needed.
    """
    result = {}
    if profile is None:
        meta_sql = 'SELECT proxy, source FROM candidate_meta WHERE source IS NOT NULL'
        seen_sql = 'SELECT proxy, source FROM candidate_seen'
        params = ()
    else:
        meta_sql = ('SELECT m.proxy, m.source FROM results r JOIN candidate_meta m ON m.proxy = r.proxy '
                    'WHERE r.profile = ? AND m.source IS NOT NULL')
        seen_sql = ('SELECT s.proxy, s.source FROM results r JOIN candidate_seen s ON s.proxy = r.proxy '
                    'WHERE r.profile = ?')
        params = (profile,)

    def collect(meta, seen, bindings):
        try:
            for proxy, source in db.execute(meta, bindings):
                if source:
                    result.setdefault(proxy, []).append(source)
        except sqlite3.Error:
            pass
        try:
            for proxy, source in db.execute(seen, bindings):
                if not source:
                    continue
                values = result.setdefault(proxy, [])
                if source not in values:
                    values.append(source)
        except sqlite3.Error:
            pass

    if proxies is None:
        collect(meta_sql, seen_sql, params)
    else:
        addresses = tuple(dict.fromkeys(proxies))
        if not addresses:
            return {}
        # Keep each query below SQLite's historical limit of 999 parameters.
        for start in range(0, len(addresses), 500):
            page = addresses[start:start + 500]
            marks = ','.join('?' * len(page))
            if profile is None:
                collect(meta_sql + f' AND proxy IN ({marks})', seen_sql + f' WHERE proxy IN ({marks})', page)
            else:
                clause = f' AND r.proxy IN ({marks})'
                collect(meta_sql + clause, seen_sql + clause, params + page)
    return {proxy: tuple(values) for proxy, values in result.items()}


def recommendation_sources(db, proxies, revisions):
    """Source keys and family counts for one bounded block of matching rows.

    The historical profile join repeats the first source for every result
    revision. Seen sources are unique by (proxy, source), and secondary keys
    follow the primary in source order. Keep that weighting for scoring.
    """
    addresses = tuple(dict.fromkeys(proxies))
    if not addresses:
        return {}, {}
    marks = ','.join('?' * len(addresses))
    try:
        primary = dict(db.execute(f'SELECT proxy, source FROM candidate_meta '
                                  f'WHERE proxy IN ({marks}) AND source IS NOT NULL', addresses))
    except sqlite3.Error:
        primary = {}
    keys = {p: [source] * revisions.get(p, 1) for p, source in primary.items() if source}
    families = {}
    try:
        rows = db.execute(
            "SELECT c.proxy, c.source, COALESCE(NULLIF(i.family_id,''),c.source) "
            "FROM candidate_seen c LEFT JOIN source_identity i ON i.source_id=c.source "
            f"WHERE c.proxy IN ({marks}) ORDER BY c.proxy, c.source", addresses)
    except sqlite3.Error:
        # Older databases may have no source_identity or even no seen table.
        try:
            rows = db.execute(f'SELECT proxy,source,NULL FROM candidate_seen WHERE proxy IN ({marks}) '
                              'ORDER BY proxy,source', addresses)
        except sqlite3.Error:
            rows = ()
    for proxy, source, family in rows:
        if family is not None:
            families.setdefault(proxy, set()).add(family)
        if source and source != primary.get(proxy):
            keys.setdefault(proxy, []).append(source)
    return ({p: tuple(values) for p, values in keys.items()},
            {p: len(values) for p, values in families.items()})


def _source_values(value):
    if isinstance(value, (list, tuple, set)):
        return tuple(item for item in value if isinstance(item, str) and item)
    return (value,) if isinstance(value, str) and value else ()


def recommender(source_quality, listed, sources, min_success=2/3):
    """Recommended score: quality, survival across re-checks, rarity across lists and the source's record.

    A proxy offered by one list is used by fewer people than one in twenty lists; a list whose
    proxies keep working earns trust. Both only reorder proxies that already passed.  A proxy
    present in several lists gets the mean of those lists' records, rather than an order-dependent
    credit to whichever collector happened to finish first.

    Call `score.explain(row)` for the numeric factors. Source rates are fixed at
    construction, but the per-address lookups may be refilled between pages.
    """
    def valid_count(value):
        if type(value) is int:
            return 0 <= value <= sys.maxsize
        return type(value) is float and value >= 0 and math.isfinite(value)

    rates = {}
    for key, stats in source_quality.items() if hasattr(source_quality, 'items') else ():
        if not isinstance(stats, dict):
            continue
        passed, checked = stats.get('passed', 0), stats.get('checked', 0)
        if valid_count(passed) and valid_count(checked) and passed <= checked:
            rates[key] = (passed + 1) / (checked + 10)
    best = max(rates.values(), default=0) or 1
    family_count = getattr(listed, 'get', None)
    source_keys = getattr(sources, 'get', None)
    last_sources = (None, 0, 0.5)

    def calculate(row, explain):
        nonlocal last_sources
        proxy = row.get('proxy')
        if not isinstance(proxy, str):
            proxy = ''
        quality = row.get('score') or 0
        if type(quality) not in (int, float) or not -sys.float_info.max <= quality <= sys.float_info.max:
            quality = 0
        try:
            history = row_history(row, min_success)
            checks, passes = history['checks'], history['passes']
        except (AttributeError, KeyError, TypeError, OverflowError):
            checks = passes = 0
        if not valid_count(checks) or not valid_count(passes) or passes > checks:
            checks = passes = 0
        families = family_count(proxy, 0) if family_count else 0
        if not valid_count(families):
            families = 0
        # Adjacent revisions can share one long immutable tuple. Reuse its
        # weighted rate by identity only, never by address or mutable list.
        keys = source_keys(proxy) if source_keys else None
        cached = last_sources
        if keys is cached[0]:
            _, known_sources, source_relative = cached
        elif keys:
            if not isinstance(keys, tuple):
                keys = _source_values(keys)
            known = [rates[key] for key in keys if isinstance(key, str) and key and key in rates]
            known_sources = len(known)
            source_relative = (sum(known) / known_sources) / best if known else 0.5
            if len(keys) > 1:
                last_sources = (keys, known_sources, source_relative)
        else:
            known_sources, source_relative = 0, 0.5
        uptime_factor = 0.5 + 0.5 * (passes / checks if checks else 0)
        rarity_factor = 0.5 + 0.5 * (1 / math.sqrt(families)) if families > 1 else 1.0
        source_factor = 0.5 + 0.5 * source_relative
        value = round(quality * uptime_factor * rarity_factor * source_factor, 5)
        if not explain:
            return value
        return dict(quality=quality, checks=checks, passes=passes,
                    history_estimated=not row.get('history'), families=families,
                    known_sources=known_sources, source_relative=source_relative,
                    uptime_factor=uptime_factor, rarity_factor=rarity_factor,
                    source_factor=source_factor, score=value)

    def score(row):
        return calculate(row, False)

    def explain(row):
        return calculate(row, True)

    score.explain = explain
    return score


def provider_resolver(asn_db):
    """Provider (AS number, organisation, hosting flag) of a proxy address, or None without a database."""
    if asn_db is None:
        return None
    # A tracked check now records ASN even for failed measurements. Keep
    # repeated lookups cheap without retaining the whole run in memory.
    return lru_cache(maxsize=4096)(asn_db.provider_of)


def local_provider_resolver(data):
    """Use only the optional local database, never a remote lookup."""
    try:
        return provider_resolver(geoip.AsnDB.load_optional(geoip.asn_path(data)))
    except (OSError, EOFError, ValueError, csv.Error, zlib.error):
        return None


def is_hosting(proxy, provider_of):
    return bool(provider_of and (provider_of(proxy) or {}).get('hosting'))


def proxy_protocol(proxy):
    scheme = str(proxy).partition('://')[0]
    return PROTOCOL_ALIASES.get(scheme, scheme)


def country_criterion(countries=(), exclude=(), basis='endpoint', unknown='exclude'):
    """The one country criterion every surface filters with.

    The object is built by :mod:`proxy_workbench.geo` and nowhere else, so a
    country chosen by name, and the explicit "unknown" policy, mean the same
    thing in the CLI, in the GUI and in the API.  ``unknown`` defaults to
    excluding an address whose country is not known, because an unknown country
    is not evidence of the one that was asked for.
    """
    from . import geo
    return geo.CountryCriterion(include=tuple(countries or ()), exclude=tuple(exclude or ()),
                                basis=basis, unknown=unknown)


def filter_by_country(rows, criterion, resolver=None, now=None):
    """One country rule over a set of rows, used by GUI, API and export alike.

    ``geo.filter_rows`` is the implementation; this name is the public one and
    it is what :meth:`Workbench.filter_by_country` and the API's own filters
    call.  It is a pure function of the rows and the criterion: nothing is
    started, no address is dialled, and a row whose country is unknown is
    reported as unknown rather than quietly counted as a country.

    Without a ``resolver`` a bare :meth:`geo.Resolver` is used, which reads the
    country the row itself carries as the claim it is -- the same claim
    ``geo_country_verdict`` reads for the export.  An empty resolver is not
    "no knowledge": it refuses to *add* knowledge, and refusing to add any
    would have made every row unknown, which is why the three surfaces each
    wrote their own copy of the test instead.
    """
    from . import geo
    if resolver is None:
        resolver = geo.Resolver(now=now)
    return geo.filter_rows(rows, criterion, resolver=resolver, now=now)


def criterion_digest(countries=(), exclude=(), basis='endpoint', unknown='exclude'):
    """The identity of the country criterion a snapshot was filtered with.

    It travels in the status so a reader can tell two generations apart by the
    rule that selected them, not only by the rows that survived it.
    """
    return country_criterion(countries, exclude, basis, unknown).digest()


def matches_selection(row, protocol='all', max_latency=None, countries=(), country_of=None,
                      exclude_hosting=False, provider_of=None, criterion=None, exit_country_of=None):
    """Selection by protocol, maximum median latency (ms), country codes and hosting providers.

    ``criterion`` is the whole rule (``geo.CountryCriterion``): an include set,
    an "exclude these" set, which country's country is compared and what an
    unknown one does.  Without it the historical ``countries=`` shortcut is
    used, so every existing caller keeps its behaviour.
    """
    if protocol not in (None, 'all') and proxy_protocol(row.get('proxy', '')) != protocol:
        return False
    if exclude_hosting and is_hosting(row.get('proxy', ''), provider_of):
        return False
    if criterion is not None and getattr(criterion, 'active', False):
        policy = core.Policy(country_criterion=criterion, country_of=country_of,
                             exit_country_of=exit_country_of)
        if core._country_criterion_reason(row, policy) is not None:
            return False
    elif countries:
        # The same criterion object the GUI and the API build; ``unknown``
        # excludes an address whose country was never established.
        verdict = geo_country_verdict(country_criterion(countries), row, country_of)
        if not verdict.matched:
            return False
    if max_latency:
        latency = row.get('latency_ms')
        if latency is None or latency > max_latency:
            return False
    return True


def geo_country_verdict(criterion, row, country_of=None, now=None):
    """Evaluate one row against the country criterion, through ``geo``.

    The row's own country and the database's answer each become a
    ``CountryFact`` with their own source, so the verdict can say which one it
    compared and whether the fact was stale -- a country is never silently
    accepted.

    The facts are read by ``geo.Resolver.from_row``, the same reader the GUI
    list and the read-only API use.  It used to build the endpoint fact here
    and nothing else, so a criterion that compares the *exit* country read
    nothing here and answered "unknown" for a row the list and the export
    agreed about -- one row, two answers, which is exactly what F08 forbids.
    """
    from . import geo
    moment = time.time() if now is None else now
    declared = row.get('country')
    if not declared and country_of is not None:
        # A caller that only has a resolver function and no databases still
        # gets the row's own claim; the resolver below adds nothing else.
        declared = country_of(row.get('proxy', '')) or None
        row = dict(row, country=declared)
    endpoint, exit_fact, _provider = geo.Resolver(now=moment).from_row(row or {})
    return geo.evaluate(criterion, endpoint=endpoint, exit=exit_fact, now=moment)


# Private to the selection pass. JSON data can never supply this key.
_EXPORT_ROWID = object()
_EXPORT_REFERENCE = object()


def _may_have_reference(payload):
    """JSON with no such keys cannot carry attempt-level reference evidence."""
    return ('"reference"' in payload or '"reference_length"' in payload or '"exact_length"' in payload
            or 'HASH_MISMATCH' in payload or 'hash_mismatch' in payload or '\\u' in payload)


class _EncodedSamples:
    """Canonical sample array for this publication only."""

    __slots__ = ('text',)

    def __init__(self, text):
        self.text = text


_MAX_SAMPLE_SPANS = 32768


def _indexed_measurement(raw, previous, current, encode):
    """Reuse only verified offsets, never a cached verdict or a stored secret.

    A worker repeatedly publishes the same profile after individual checks.
    Index a sample span only after decoding the entire row normally and
    confirming that the writer's exact JSON encoding occurs in the payload.
    A change anywhere in the input invalidates the span.
    """
    payload = raw.decode('utf-8')
    key = hashlib.sha256(raw).digest()
    span = previous.get(key)
    if span is not None:
        start, end = span
        row = json.loads(payload[:start] + 'null' + payload[end:])
        if 'samples' in row and row['samples'] is None:
            row['samples'] = _EncodedSamples(payload[start:end])
            current[key] = span
            return row
    row = json.loads(payload)
    if not isinstance(row, dict) or not isinstance(row.get('samples'), list):
        return row
    marker = '"samples": '
    position = payload.find(marker)
    if position >= 0:
        start = position + len(marker)
        samples = encode(row['samples'])
        if len(samples) >= 512 and payload.startswith(samples, start):
            current[key] = (start, start + len(samples))
            row['samples'] = _EncodedSamples(samples)
    return row


def _export_measurements(db, profile, compact, collection_id, sample_spans=None, *, need_attempts=False, reference_filter=None):
    """Read summary rows for a slice, or full rows for a complete export."""
    if compact:
        table = db.execute("SELECT type, sql FROM sqlite_master WHERE name='results'").fetchone()
        compact = table and table[0] == 'table' and not re.search(r'WITHOUT\s+ROWID', table[1], re.I)
    fields = f'r.rowid, {_MEASUREMENT_SUMMARY}' if compact else 'NULL, NULL'
    long_digits = _long_integer_pattern()
    if sample_spans is not None and not compact and not need_attempts and not reference_filter:
        previous_spans = sample_spans.copy()
        sample_spans.clear()
        encode = json.JSONEncoder(ensure_ascii=False).encode
    else:
        sample_spans = None
    for proxy, endpoint, raw, rowid, short, member in db.execute(
            f'SELECT r.proxy, r.endpoint_id, CAST(r.payload AS BLOB), {fields}, '
            'EXISTS (SELECT 1 FROM membership m JOIN endpoints e ON e.id=m.endpoint_id '
            'WHERE m.collection_id=? AND m.endpoint_id=r.endpoint_id AND e.canonical=r.proxy) '
            'FROM results r WHERE r.profile=?', (collection_id, profile)):
        if raw is None:
            continue
        try:
            if sample_spans is not None and len(raw) >= 1024 and len(sample_spans) < _MAX_SAMPLE_SPANS:
                row = previous = _indexed_measurement(raw, previous_spans, sample_spans, encode)
            else:
                row, previous = _decode_measurement(raw, short, long_digits)
                if (reference_filter and isinstance(previous, str) and isinstance(row, dict)
                        and _may_have_reference(previous)):
                    # Do not keep full attempt trees for the entire ranking.
                    # The temporary decision disappears when reloading winners.
                    row[_EXPORT_REFERENCE] = http_outcomes.matches(json.loads(previous), reference_filter)
                if (need_attempts and isinstance(previous, str) and isinstance(row, dict)
                        and not http_outcomes.has_counts(row)):
                    # Preserve evidence when the compact projection dropped
                    # the only copy of a legacy measurement's attempts.
                    row['outcomes'] = http_outcomes.legacy_counts(json.loads(previous))
        except (TypeError, ValueError, RecursionError):
            continue
        if not isinstance(row, dict) or not proxy or row.get('proxy') != proxy:
            continue
        # The column is authoritative, including for rows predating the
        # endpoint_id field in the payload.
        if endpoint:
            row['endpoint_id'] = endpoint
        if isinstance(previous, str):
            row[_EXPORT_ROWID] = rowid
        yield row, member


def _restore_export_details(db, profile, rows):
    """Re-read only the winners within the same SQLite snapshot.

    Read the complete object to preserve field order (including 'samples')
    and use rowid, since several revisions can share one endpoint.
    """
    pending = {row[_EXPORT_ROWID]: row for row in rows if _EXPORT_ROWID in row}
    ids = list(pending)
    for start in range(0, len(ids), 500):
        page = ids[start:start + 500]
        marks = ','.join('?' * len(page))
        for rowid, payload, endpoint in db.execute(
                f'SELECT rowid, payload, endpoint_id FROM results WHERE profile=? AND rowid IN ({marks})',
                (profile, *page)):
            row = pending.pop(rowid)
            row.clear()
            row.update(json.loads(payload))
            if endpoint:
                row['endpoint_id'] = endpoint
    if pending:
        raise ValueError('Не удалось восстановить результаты проверки.')


def _top_export_rows(rows, top, order, min_success, recommended=None):
    """Rank without resolving providers or constructing output for losing rows."""
    key = _row_order(order)

    def rank(row):
        if order == 'recommended':
            return key(dict(row, recommended=recommended(row)))
        if order == 'uptime':
            history = row_history(row, min_success)
            return key(dict(row, checks=history['checks'], passes=history['passes']))
        if order == 'bandwidth':
            speed = row.get('speed')
            return key(dict(row, mbps=speed.get('mbps') if isinstance(speed, dict) else None))
        return key(row)

    return heapq.nsmallest(top, rows, key=rank)


def export(db, profile, directory, *, top=0, sort='quality', min_success=2/3, denylist=None, local_override=None, min_anonymity='any',
           protocol='all', max_latency=None, countries=(), country_exclude=(),
           country_basis='endpoint', country_unknown='exclude',
           country_of=None, exclude_hosting=False, provider_of=None,
           watch_minutes=0, allowed_proxies=None, run_state=None, diagnostic=False, query='', quick='',
           active_profile_path=None, collection_id=None, profile_revision=1, max_age_seconds=None,
           access=None, credentials='redact', client_target=None, client_binary=None,
           secret_grant=None, _sample_spans=None):
    """Write one immutable generation and, for a real run, publish it.

    The files, the status and the pointer are produced by the snapshot service
    (``exportsvc``).  This function only decides *what* goes into the artifact:
    the scope, the policy and the rows the current filters select.  Three kinds
    of artifact exist and only one of them may switch the active pool -- an
    exported selection, a top-N slice and a search result all stay separate
    files until the user publishes them explicitly.

    ``diagnostic=True`` never touches the active pointer; ``allowed_proxies``
    makes the artifact a ``selection``.  A re-export with a different ``--watch``
    cannot change the lifetime of an already measured address, because
    ``valid_until`` was written at measurement time.
    """
    from . import exportsvc

    config = db.execute('SELECT config FROM profiles WHERE id=?', (profile,)).fetchone()
    if not config:
        raise ValueError('Профиль проверки не найден')
    denylist = denylist or Denylist.empty()
    selection_requested = None
    if allowed_proxies is not None:
        try:
            requested = list(allowed_proxies)
        except TypeError:
            raise ValueError('Некорректный список выбранных прокси.') from None
        if not 1 <= len(requested) <= 1000:
            raise ValueError('Выберите от 1 до 1000 прокси.')
        normalized = [normalize(value) for value in requested]
        if any(value is None for value in normalized):
            raise ValueError('Выбранный список содержит неподдерживаемый адрес или credentials.')
        selection_requested = set(normalized)
    if not isinstance(query, str) or len(query) > 100:
        raise ValueError('Некорректный поиск экспорта.')
    query = query.strip().lower()
    quick = quick.strip().lower() if isinstance(quick, str) else quick
    if quick not in http_outcomes.QUICK_FILTERS:
        raise ValueError('Неизвестный быстрый фильтр экспорта.')
    attempt_filter = quick in http_outcomes.ATTEMPT_FILTERS
    reference_filter = quick if quick in http_outcomes.REFERENCE_FILTERS else None
    cfg = json.loads(config[0])
    reputation_policy = cfg.get('reputation', {})
    strict = bool(reputation_policy.get('strict', False))
    # A minimum anonymity level only applies to profiles that asked a judge.
    if not cfg.get('anonymity'):
        min_anonymity = 'any'
    else:
        # Defect 13: a level asked of an export without a judge is not a
        # preference, it is an unprovable claim.  `probes.require_anonymity`
        # owns the rule; the old behaviour silently dropped the requirement and
        # wrote the rows out as if the user had got what they asked for.
        from . import probes
        judge_url = str((cfg.get('anonymity') or {}).get('judge_url') or '').strip()
        probes.require_anonymity(min_anonymity,
                                 probes.validate_judge_spec({'url': judge_url} if judge_url else None))
    if local_override is False:
        active_denylist = None
    elif local_override is True or reputation_policy.get('local_enabled', True):
        active_denylist = denylist
    else:
        active_denylist = None
    if active_denylist is not None and active_denylist.error:
        raise ValueError('Не удалось прочитать локальный denylist; экспорт остановлен.')
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    published_at = time.time()
    collection_id = ensure_collection(db, collection_id)
    access = as_access(access)
    max_age_seconds = float(max_age_seconds if max_age_seconds else MIN_FRESHNESS_SECONDS)
    countries = frozenset(countries or ())
    network_id = snapshot_network(cfg)
    # F08 parity: the export now filters with the *same* criterion object the
    # GUI and the API build, so `basis=exit`, the deliberate "never here" set
    # and the three `unknown` policies mean the same thing on every surface.
    # Before this only `basis=endpoint` with an include list was expressible,
    # and the export dropped a row the table kept (or the other way round).
    criterion = country_criterion(countries, country_exclude, country_basis, country_unknown)
    policy = core.Policy(
        max_age_seconds=max_age_seconds, min_success=policy_min_success(min_success),
        min_anonymity=min_anonymity, strict=strict, protocol=protocol or None,
        countries=countries, max_latency_ms=max_latency,
        country_criterion=criterion, exit_country_of=country_of,
        exclude_hosting=bool(exclude_hosting),
        denied=frozenset(active_denylist.proxies) if active_denylist is not None else frozenset(),
        deny_match=active_denylist.match if active_denylist is not None else None,
        protocol_of=proxy_protocol, country_of=country_of,
        hosting_of=(lambda proxy: is_hosting(proxy, provider_of)) if exclude_hosting else None)
    scope = core.Scope(collection_id, profile, int(profile_revision or 1), network_id)
    export_scope = exportsvc.ExportScope(identity=scope, protocol=protocol or 'all',
                                         countries=tuple(sorted(countries)),
                                         exclude_hosting=bool(exclude_hosting), query=query, quick=quick,
                                         selection=tuple(sorted(selection_requested or ())),
                                         top=int(top or 0))
    kind = 'diagnostic' if diagnostic else ('selection' if selection_requested is not None else 'published')

    local_filtered = 0
    source_checks = []
    source_quality = {}
    status_counts = {'clean': 0, 'listed': 0, 'unknown': 0, 'local_denied': 0}
    anonymity_counts = {}
    breakdown = {'protocols': {}, 'countries': {}}
    if sort not in EXPORT_ORDERS:
        raise ValueError('Неизвестный порядок сортировки экспорта.')
    top = top or 0

    def measurements():
        for row, member in _export_measurements(db, profile, compact, collection_id, _sample_spans,
                                               need_attempts=attempt_filter, reference_filter=reference_filter):
            # Source health includes every valid measurement, independently
            # of the active filters. Keep only the address and this verdict.
            source_checks.append((row['proxy'], int(result_allowed(row, min_success))))
            status = reputation_status(row)
            status_counts[status] = status_counts.get(status, 0) + 1
            level = (row.get('anonymity') or {}).get('level')
            if level:
                anonymity_counts[level] = anonymity_counts.get(level, 0) + 1
            # A saved success is historical evidence, not proof that this
            # address is still in the collection at publication time.
            if member or (legacy_public and not row.get('job_id')):
                yield row

    # Pin row IDs between ranking and restoring attempts. Release the read
    # snapshot before rendering or publishing, preserving a caller transaction.
    db.execute('SAVEPOINT export_selection')
    try:
        scope_candidates = db.execute(
            'SELECT COUNT(*) FROM membership m JOIN endpoints e ON e.id=m.endpoint_id '
            'WHERE m.collection_id=?', (collection_id,)).fetchone()[0]
        compact = bool(query or quick or selection_requested is not None
                       or (top > 0 and (not scope_candidates or top < scope_candidates)))
        candidate_count = db.execute('SELECT COUNT(*) FROM candidates').fetchone()[0]
        # Older result-only stores have no catalogue at all. Never extend
        # that compatibility path to a named collection or a live scan.
        legacy_public = (collection_id == schema.PUBLIC_COLLECTION_ID and not run_state
                         and not candidate_count and not scope_candidates
                         and db.execute('SELECT 1 FROM membership LIMIT 1').fetchone() is None)
        selection = core.select(measurements(), scope, access, policy, published_at, published_at=published_at)
        stored_checked = len(source_checks)
        # A small profile may be backed by a much larger shared catalogue.
        # For dense reads one sequential scan costs less than many lookups.
        addresses = (p for p, _ in source_checks) if stored_checked * 2 < candidate_count else None
        sources = source_map(db, proxies=addresses)
        for proxy, source_passed in source_checks:
            for source in (_source_values(sources.get(proxy)) or ('unknown',)):
                quality = source_quality.setdefault(source, {'checked': 0, 'passed': 0})
                quality['checked'] += 1
                quality['passed'] += source_passed
        source_checks.clear()
        passed = len(selection.admitted)
        eligible = []
        selection_eligible = set()
        for row in selection.admitted:
            proxy = row.get('proxy', '')
            if quick == 'clean' and reputation_status(row) != 'clean':
                continue
            if quick == 'speed':
                speed = row.get('speed')
                mbps = speed.get('mbps', row.get('mbps')) if isinstance(speed, dict) else row.get('mbps')
                if mbps is None or not mbps > 0:
                    continue
            if quick == 'http' and proxy_protocol(proxy) not in ('http', 'https'):
                continue
            if attempt_filter and not http_outcomes.matches(row, quick):
                continue
            if reference_filter:
                included = row.pop(_EXPORT_REFERENCE, None)
                if not (included if included is not None else http_outcomes.matches(row, quick)):
                    continue
            if query and query not in proxy.lower():
                continue
            if selection_requested is not None and proxy not in selection_requested:
                continue
            if active_denylist is not None and active_denylist.match(proxy):
                local_filtered += 1
                continue
            if selection_requested is not None:
                selection_eligible.add(proxy)
            eligible.append(row)

        # Only the recommended order needs family counts before taking a slice.
        limited = 0 < top < len(eligible)
        winners = eligible
        if limited and sort != 'recommended':
            winners = _top_export_rows(eligible, top, sort, min_success)
        proxies = (r['proxy'] for r in winners) if len(winners) * 2 < max(candidate_count, stored_checked) else None
        listed = listed_counts(db, proxies=proxies)
        recommended = recommender(source_quality, listed, sources, min_success)
        if limited and sort == 'recommended':
            winners = _top_export_rows(eligible, top, sort, min_success, recommended)
        if compact:
            _restore_export_details(db, profile, winners)
    finally:
        db.execute('RELEASE export_selection')

    # The breakdown describes every match before the cap. Only exported
    # rows need the remaining derived fields and offline provider lookup.
    selected = []
    for row in winners:
        proxy = row['proxy']
        published_row = dict(row)
        verdict = row.get('reputation') if isinstance(row.get('reputation'), dict) else {}
        dnsbl = verdict.get('dnsbl') if isinstance(verdict.get('dnsbl'), list) else []
        published_row['reputation_status'] = reputation_status(row)
        published_row['reputation_sources'] = ','.join(item.get('zone', '') for item in dnsbl
                                                       if isinstance(item, dict) and item.get('status') == 'listed')
        published_row['country'] = row_country(row, country_of) or ''
        published_row['exit_ip'] = core.exit_address_of_row(row)
        published_row['listed_in'] = listed.get(proxy, 1)
        published_row['source_keys'] = list(_source_values(sources.get(proxy)))
        published_row['recommended'] = recommended(row)
        published_row['exit_country'] = core.row_exit_country(row, policy) or ''
        provider = (provider_of(proxy) if provider_of else None) or {}
        published_row['asn'] = provider.get('asn')
        published_row['provider'] = provider.get('org')
        published_row['hosting'] = provider.get('hosting')
        history = row_history(row, min_success)
        published_row['checks'] = history['checks']
        published_row['passes'] = history['passes']
        published_row['mbps'] = (row.get('speed') or {}).get('mbps') if isinstance(row.get('speed'), dict) else None
        # An access identity is published only when it points at a credential.
        # The credential-free public identity is how the row
        # was *measured*; carrying it as an access reference would make every
        # plain proxy look password-protected and the compatibility report would
        # drop it from PAC, Clash and sing-box.  The stored row keeps it either
        # way, so re-admitting the measurement still matches the scope.
        if not (row.get('access_ref') or row.get('credentials_state') == 'reference'):
            published_row.pop('access_id', None)
            published_row.pop('access_revision', None)
        selected.append(published_row)
    if not limited:
        selected = sort_rows(selected, sort)

    def count_match(proxy, country):
        for group, value in (('protocols', proxy_protocol(proxy)), ('countries', country or '??')):
            breakdown[group][value] = breakdown[group].get(value, 0) + 1

    for row in selected:
        count_match(row['proxy'], row['country'])
    if limited:
        returned = {id(row) for row in winners}
        for row in eligible:
            if id(row) not in returned:
                count_match(row['proxy'], row_country(row, country_of))
    elif top:
        selected = selected[:top]

    run_state = dict(run_state or {})
    if not run_state:
        run_state = dict(state='complete' if stored_checked == scope_candidates else 'partial',
                         stop_reason='complete' if stored_checked == scope_candidates else 'stopped',
                         checked=stored_checked, scope_candidates=scope_candidates, passed=passed)
    if selection.state != core.SELECTION_COMPLETE:
        # The state describes the set, not the sweep: nothing matched is
        # "empty", everything expired is "stale", and a set that lost members
        # is "partial".  Calling all three "complete" is what made one dead
        # address indistinguishable from a finished run.
        run_state['state'] = selection.state
        run_state.setdefault('state_detail', selection.state_detail)
        run_state.setdefault('stop_reason', 'complete')
    run_state.setdefault('checked', stored_checked)
    run_state.setdefault('scope_candidates', scope_candidates)
    run_state.setdefault('passed', passed)
    run_state['candidates'] = candidate_count
    run_state['local_filtered'] = local_filtered

    options = exportsvc.ExportOptions(sort=sort, top=int(top or 0), credentials=credentials,
                                      client_target=client_target, client_binary=client_binary,
                                      keep_generations=EXPORT_GENERATION_RETENTION,
                                      published_at=published_at, set_ttl_seconds=max_age_seconds)
    extra = dict(
        targets=[dict(name=t.get('name', ''), url=public_url(t['url'])) for t in cfg.get('targets', [])],
        request_profile=cfg.get('request_profile', 'workbench'),
        request_profile_digest=cfg.get('request_profile_digest', ''),
        reputation=dict(reputation_policy, counts=status_counts),
        anonymity=dict(enabled=bool(cfg.get('anonymity')), min_level=min_anonymity, counts=anonymity_counts),
        network_id=network_id,
        source_quality=source_quality, source_health_basis='fresh_profile_checks',
        breakdown=breakdown, watch_minutes=float(watch_minutes),
        min_success=min_success, protocol=protocol, max_latency=max_latency,
        countries=list(countries or ()), exclude_hosting=bool(exclude_hosting and provider_of),
        query=query, quick=quick, sort=sort, top=int(top or 0))
    # The reader must be able to recheck this generation offline, using the
    # recorded countries even if the local GeoIP database changes later.
    if criterion.active and (criterion.basis != 'endpoint' or criterion.unknown != 'exclude' or criterion.exclude):
        extra['country_filter'] = dict(basis=criterion.basis, unknown=criterion.unknown,
                                       exclude=list(criterion.exclude))
    artifact = exportsvc.write_snapshot(directory, selected, scope=export_scope, options=options,
                                        kind=kind, policy=policy, selection=selection, now=published_at,
                                        run_state=run_state, extra=extra, grant=secret_grant,
                                        denylist_digest=active_denylist.digest if active_denylist is not None else None)
    report = artifact.status.as_dict()
    report['exported'] = len(selected)
    # ``complete`` answers a different question from ``state``: it says the run
    # covered its whole scope.  A sweep that finished and rejected a few rows is
    # still complete -- conflating the two is what made "everything expired" and
    # "every check finished" look alike.
    report['complete'] = bool(
        run_state.get('state') in (core.SELECTION_COMPLETE, core.SELECTION_PARTIAL)
        and int(run_state.get('checked') or 0) >= int(run_state.get('scope_candidates') or 0)
        and not report.get('stale'))
    report['selection_requested'] = len(selection_requested) if selection_requested is not None else 0
    report['selection_exported'] = len(selected) if selection_requested is not None else 0
    report['selection_missing'] = sorted(selection_requested - selection_eligible) if selection_requested is not None else []
    report['selection_truncated'] = max(0, len(selection_eligible) - len(selected)) if selection_requested is not None else 0
    report['kind'] = kind
    report['directory'] = str(artifact.directory)
    report['files'] = list(artifact.files)
    try:
        exportsvc.record_artifact(db, artifact)
        db.commit()
    except sqlite3.Error:
        # The artifact is already on disk; refusing to publish because the
        # bookkeeping table is unavailable would lose the user's work.
        db.rollback()
    # Only a published run may repoint an already connected client.  A selected
    # slice, a top-N cut and a search result are files the user downloads; they
    # never move the active pool, and they never touch ``last-profile.txt``.
    # ``exportsvc.publish`` refuses a
    # selection outright -- the branch below exists so a published run still
    # gets the legacy compatibility files and the pointer in one rollback-safe
    # step.
    pointer_name = exportsvc.DIAGNOSTIC_POINTER_NAME if diagnostic else exportsvc.POINTER_NAME
    profile_path = Path(active_profile_path) if active_profile_path and not diagnostic else None
    if kind == 'selection':
        pass
    elif not diagnostic:
        _publish_legacy_files(directory, artifact.directory, artifact.files, report,
                              before_commit=lambda: exportsvc.publish(artifact, directory, confirm=True,
                                                                     pointer_name=pointer_name))
    else:
        exportsvc.publish(artifact, directory, confirm=True, pointer_name=pointer_name)

    if profile_path is not None:
        try:
            profile_path.parent.mkdir(parents=True, exist_ok=True)
            atomic(profile_path, profile + '\n')
        except OSError:
            # The pointer already moved; failing the whole export here would hide
            # a published generation behind an error.
            pass
    return report


def sort_rows(rows, order):
    """Order rows exactly as the SQL statement of the same name used to.

    The published order is part of the artifact's contract (``recommended``
    first, quality next), so it is applied here in one place instead of being
    left to a temporary SQLite table.
    """
    return sorted(rows, key=_row_order(order))


def _row_order(order):
    keys = {
        'quality': lambda row: (-(row.get('score') or 0), row.get('latency_ms') if row.get('latency_ms') is not None else math.inf, row.get('proxy') or ''),
        'speed': lambda row: (row.get('latency_ms') if row.get('latency_ms') is not None else math.inf, -(row.get('reliability') or 0), row.get('proxy') or ''),
        'stability': lambda row: (row.get('jitter_ms') if row.get('jitter_ms') is not None else math.inf, row.get('latency_ms') if row.get('latency_ms') is not None else math.inf, row.get('proxy') or ''),
        'uptime': lambda row: (-(uptime_of(row)), -(row.get('checks') or 0), -(row.get('score') or 0), row.get('proxy') or ''),
        # The published order is ``bandwidth IS NULL`` ascending, so an
        # unmeasured speed sorts last -- the same order the SQL statement gave.
        'bandwidth': lambda row: (1 if row.get('mbps') is None else 0, -(row.get('mbps') or 0), -(row.get('score') or 0), row.get('proxy') or ''),
        'recommended': lambda row: (-(row.get('recommended') or 0), -(row.get('score') or 0), row.get('proxy') or ''),
    }
    return keys.get(order, keys['quality'])


def uptime_of(row):
    checks = row.get('checks') or 0
    return (row.get('passes') or 0) / checks if checks else 0.0


class Workbench:
    """The one service layer behind the CLI, the API and the GUI.

    Every module built in this wave -- ``jobs``, ``importer``, ``profiles``,
    ``probes``, ``pools``, ``scheduler``, ``sourcedesk``, ``geo``, ``pipeline``,
    ``secrets``, ``servicecatalog``, ``apikeys`` -- is reached through this
    object.  A module that only its own tests import is dead code, so each
    store below is a named method rather than an import in a test file: the
    command, the route and the GUI all arrive here.

    The layer owns no second engine.  It opens the database through
    :func:`open_db` (one migrator, one writer), hands out the module stores and
    translates their contract errors into :class:`WorkbenchError`, which the
    CLI prints and the API turns into a stable ``E_*`` code.  No public
    exception of a module leaks past this boundary.
    """

    def __init__(self, data, *, db_path=None, clock=None, conn=None):
        self.data = Path(data)
        self.db_path = Path(db_path) if db_path else self.data / 'proxies.sqlite3'
        self.clock = clock or time.time
        # A caller that already holds the migrated connection (the scan) lends
        # it: a second writer on the same file would wait on the scan's open
        # batch for the whole busy timeout, with the event loop blocked.
        self._conn = conn
        self._owns_conn = conn is None
        self._report = None
        self._stores = {}
        self._counter = 0

    # -- database ----------------------------------------------------------

    def connect(self):
        """Open (and migrate) the workbench database, once per object."""
        if self._conn is None:
            self._conn, self._report = open_db_with_report(self.db_path, app_version=PRODUCT_VERSION)
        return self._conn

    @property
    def conn(self):
        return self.connect()

    def clock_ns(self):
        """A value no two calls in one run return twice (an idempotency key)."""
        self._counter += 1
        return f'{int(self.clock() * 1000)}-{self._counter}'

    @property
    def migration_report(self):
        self.connect()
        return self._report

    def close(self):
        conn, self._conn = self._conn, None
        self._stores.clear()
        owned, self._owns_conn = self._owns_conn, True
        if conn is not None and owned:
            try:
                conn.commit()
            finally:
                conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False

    def _store(self, name, factory):
        store = self._stores.get(name)
        if store is None:
            store = factory()
            self._stores[name] = store
        return store

    # -- module stores -----------------------------------------------------

    def jobs(self):
        """Persistent job and item lifecycle (``jobs.JobStore``)."""
        from . import jobs
        return self._store('jobs', lambda: jobs.JobStore(self.conn))

    def pools(self):
        from . import pools
        return self._store('pools', lambda: pools.PoolStore(self.conn))

    def schedules(self):
        """Schedules, quiet hours and budgets (``scheduler.SqliteScheduleStore``)."""
        from . import scheduler
        return self._store('schedules', lambda: scheduler.SqliteScheduleStore(self.conn))

    def keys(self):
        """API keys, permissions and audit (``apikeys.ApiKeyManager``)."""
        from . import apikeys
        apikeys.ensure_schema(self.conn)
        return self._store('keys', lambda: apikeys.ApiKeyManager(self.conn))

    def profiles(self):
        from . import profiles
        # ``open_store`` accepts a path and a live connection; the connection is
        # already migrated by :func:`open_db`, so nothing is migrated twice.
        return self._store('profiles', lambda: profiles.ProfileStore(self.conn, verify=True))

    def accesses(self, vault=None):
        """Secret store and access identities (``secrets.AccessStore``)."""
        from . import secrets as secretstore
        if vault is not None:
            return secretstore.AccessStore(self.conn, vault)
        return self._store('accesses', lambda: secretstore.AccessStore(
            self.conn, secretstore.vault_for_database(self.conn)))

    def sources(self):
        """User sources, subscriptions and feed lifecycle (``sourcedesk``)."""
        from . import sourcedesk
        return self._store('sources', lambda: sourcedesk.SourceDesk(self.conn))

    # -- source comparison -------------------------------------------

    def source_dataset_groups(self, source_ids):
        """``{source_id: dataset group}`` the catalog already records.

        The research pass compared full snapshots and found that some
        publishers serve byte-identical payloads under different ids
        (``hookzof`` and ``proxifly``, 21 036 identical SOCKS5 endpoints).  That verdict is in
        the catalog, so the comparison does not have to rediscover it by
        downloading and comparing two lists again -- and an uncollected pair
        still reads as one dataset rather than as a second opinion.
        """
        from . import source_catalog
        return source_catalog.dataset_groups(sources_catalog(self.data), source_ids)

    def source_cohort(self, sources, *, start=None, end=None, profile_id='',
                      profile_revision=1, collection_id='', min_success=2 / 3,
                      label=''):
        """One comparable unit of observation, built the same way everywhere.

        A comparison is only meaningful inside one cohort, so the window, the
        profile revision and the admission threshold are decided once and the
        three surfaces pass the same numbers in.  With no explicit window the
        span of the observations that actually exist is used -- an honest
        answer to "over what we measured" -- and a database with no
        measurement is refused instead of compared over an invented window.
        """
        from . import sourcedesk
        first, last = self.observation_span(sources)
        low = float(start) if start is not None else first
        high = float(end) if end is not None else last
        if low is None or high is None:
            raise WorkbenchError(
                tr(f'Нет ни одного измерения для {", ".join(sources) or "источников"}: '
                   'сравнивать нечего. Сначала выполните проверку (run/scan).',
                   f'no measurement exists for {", ".join(sources) or "the sources"}: '
                   'there is nothing to compare. Run a check (run/scan) first.'),
                'E_STATE_NO_SNAPSHOT')
        return sourcedesk.Cohort(low, high, profile_id=profile_id,
                                 profile_revision=int(profile_revision),
                                 collection_id=collection_id, min_success=min_success,
                                 label=label)

    def observation_span(self, sources):
        """The first and last observation these sources were part of."""
        ids = tuple(sorted({str(item) for item in (sources or ()) if str(item)}))
        if not ids:
            return None, None
        marks = ','.join('?' * len(ids))
        row = self.conn.execute(
            f'SELECT min(o.started_at), max(o.finished_at) FROM observations o '
            f'JOIN candidate_seen s ON s.endpoint_id = o.endpoint_id '
            f'WHERE s.source IN ({marks})', ids).fetchone()
        if row is None:
            return None, None
        low, high = row[0], row[1]
        if low is None or high is None or float(high) <= float(low):
            return None, None
        return float(low), float(high)

    def source_comparison(self, sources, *, cohort, family_jaccard=None, sample_floor=None,
                          with_survival=False, dataset_groups=None):
        """Publishers compared on observed measurements (F21, ``compare_sources``).

        Overlap, a unique contribution per family, cost per admitted address
        and every named bias come back together, because a pass rate read
        without them is the number this function exists to qualify.
        """
        from . import sourcedesk
        wanted = tuple(str(item) for item in (sources or ()) if str(item))
        kwargs = {'dataset_groups': (dataset_groups if dataset_groups is not None
                                     else self.source_dataset_groups(wanted)),
                  'with_survival': bool(with_survival)}
        if family_jaccard is not None:
            kwargs['family_jaccard'] = family_jaccard
        if sample_floor is not None:
            kwargs['sample_floor'] = sample_floor
        return sourcedesk.compare_sources(self.conn, sources=wanted, cohort=cohort, **kwargs)

    def source_supplier_comparison(self, left, right, *, cohort, **kwargs):
        """Two of the user's own suppliers on identical terms (``compare_suppliers``)."""
        from . import sourcedesk
        return sourcedesk.compare_suppliers(self.conn, left, right, cohort=cohort, **kwargs)

    def source_cohort_comparison(self, sources, cohorts, **kwargs):
        """Several windows side by side, with why they are not one number.

        ``compare_cohorts`` returns the per-cohort breakdowns *and* the reason
        the comparison must not be averaged, so a caller cannot accidentally
        present two different experiments as one number.
        """
        from . import sourcedesk
        breakdowns, warnings = sourcedesk.compare_cohorts(
            self.conn, sources=tuple(str(item) for item in sources), cohorts=tuple(cohorts),
            **kwargs)
        return {'cohorts': [item.as_dict() for item in breakdowns], 'warnings': list(warnings)}

    def catalog(self, path=None):
        """Versioned service presets (``servicecatalog``)."""
        from . import servicecatalog
        return self._store('catalog', lambda: servicecatalog.load_catalog(path))

    def geo_resolver(self, country_db=None, provider_db=None, declared=None):
        from . import geo
        return geo.Resolver(country_db=country_db, provider_db=provider_db,
                            declared=declared, now=self.clock())

    # -- country criterion (geo) -------------------------------------------

    def country_criterion(self, include=(), exclude=(), basis='endpoint',
                          unknown='exclude', max_age_seconds=None):
        """One country criterion for CLI, GUI and API (F08, geo.CountryCriterion).

        The three surfaces build the same object through this method, so a
        country chosen by name and ``unknown`` behave identically everywhere
        and one filter answers for all of them.
        """
        from . import geo
        return geo.CountryCriterion(include=tuple(include or ()), exclude=tuple(exclude or ()),
                                    basis=basis, unknown=unknown,
                                    max_age_seconds=max_age_seconds)

    def filter_by_country(self, rows, criterion, resolver=None, now=None):
        """The GUI list, the read-only API and the export, one country rule.

        This method had no caller: each of the three surfaces had written its
        own include-only ``row['country'] in wanted`` test, so none of them
        could say "not this country", compare the exit country, or report what
        an unknown country did to the row.  They all come here now, and the
        rule is :func:`filter_by_country` below -- the same one the export
        reaches through ``core._country_criterion_reason``.
        """
        return filter_by_country(rows, criterion, resolver=resolver,
                                 now=self.clock() if now is None else now)

    # -- import (importer + sourcedesk) ------------------------------------

    def import_source(self, data, name=None, channel='file'):
        """A named import source for the transactionally committing importer."""
        from . import importer
        if isinstance(data, (str, Path)) and Path(data).is_file():
            return importer.ImportSource.from_path(Path(data), channel=channel)
        return importer.ImportSource.from_text(str(data), name=name or 'clipboard', channel=channel)

    def import_preview(self, source, collection_id, mode='merge', fmt=None, policy=None,
                       idempotency_key=None):
        from . import importer
        return importer.preview(self.conn, source, collection_id=collection_id, mode=mode,
                                fmt=fmt, policy=policy, idempotency_key=idempotency_key,
                                now=self.clock())

    def import_commit(self, plan, *, allow_partial=False, busy=None, should_cancel=None):
        """Commit a preview, deferring while the collection is being checked.

        ``busy`` answers with a reason while a job is still measuring that
        collection: the commit is refused with ``E_CONFLICT_BUSY`` instead of
        writing membership underneath a running scan (defect: R1).
        """
        from . import importer
        return importer.commit(self.conn, plan, allow_partial=allow_partial, busy=busy,
                               should_cancel=should_cancel, now=self.clock())

    def import_client_config(self, document, fmt, *, policy=None, limits=None):
        """Endpoints of a Clash/sing-box/subscription document (``sourcedesk``).

        This is the *format* half of an import: ``importer`` owns plain lists
        (TXT, URI, CSV, JSON) and this path owns proxy-client documents, so the
        two never become a second normalizer for the same input.  Credentials in
        a document are refused here exactly as they are in a flat list.
        """
        from . import sourcedesk
        if fmt == 'clash':
            return sourcedesk.import_clash(document, normalize=normalize_custom, limits=limits)
        if fmt == 'singbox':
            return sourcedesk.import_singbox(document, normalize=normalize_custom, limits=limits)
        raise WorkbenchError(tr(f'Неизвестный формат конфигурации: {fmt}',
                                f'unknown configuration format: {fmt}'))

    def add_members(self, collection_id, canonical_values, origin='import'):
        """Add canonical addresses to a collection through the one membership writer."""
        added = 0
        for value in canonical_values:
            endpoint = upsert_endpoint(self.conn, value)
            schema.add_member(self.conn, collection_id, endpoint, origin=origin, now=self.clock())
            self.conn.execute('INSERT OR IGNORE INTO candidates(proxy, endpoint_id) VALUES (?, ?)',
                              (value, endpoint))
            added += 1
        self.conn.commit()
        return added

    # -- profiles and presets ----------------------------------------------

    def profile_list(self):
        return list(self.profiles().list())

    def presets(self, query='', category=None, capability=None):
        from . import servicecatalog
        return servicecatalog.search_presets(self.catalog(), query, category, capability)

    # -- pools -------------------------------------------------------------

    def pool_status(self, pool_id):
        return self.pools().status(pool_id)

    def pool_refill(self, pool_id, source, budget=None, now=None):
        from . import pools
        return pools.refill(self.pools(), pool_id, source, budget=budget,
                            now=now if now is not None else self.clock())

    # -- schedules ---------------------------------------------------------

    def schedule_plan(self, spec_id, now=None):
        """Next run of one schedule, with its timezone and window."""
        from . import scheduler
        engine = scheduler.Scheduler(self.schedules(), clock=self.clock)
        spec = next((item for item in engine.list() if item.id == spec_id), None)
        if spec is None:
            raise WorkbenchError(tr(f'Расписание не найдено: {spec_id}',
                                    f'schedule not found: {spec_id}'))
        moment = self.clock() if now is None else now
        return engine.plan(spec, engine.state(spec.id), moment)

    # -- probes ------------------------------------------------------------

    def probe_options(self, **fields):
        from . import probes
        return probes.validate_options(fields)

    def probe_one(self, proxy, targets, options, transport):
        """Check one endpoint with the modes-and-evidence probe (``probes``).

        ``transport`` is the caller-owned callable that opens a connection
        through ``proxy``; the engine supplies it, so this module never becomes
        a second network entry point.
        """
        from . import probes
        return probes.check_targets(transport, tuple(targets), options)

    def probe_mode(self, name, base=None, monitoring=False):
        from . import probes
        return probes.resolve_mode(name, base=base, monitoring=monitoring)

    # -- pipeline ----------------------------------------------------------

    def pipeline_priors(self, collection_id, profile_id, max_age_s):
        """Known-good results for the current profile revision and public access."""
        from . import jobrunner, pipeline
        now = self.clock()
        # A named revision can coexist with the unversioned configuration
        # saved by scan. In a tie prefer the named profile's rules.
        record = self.conn.execute(
            "SELECT id, revision, config FROM profiles WHERE id=? OR id=(? || '@' || revision) "
            "ORDER BY revision DESC, id DESC LIMIT 1", (profile_id, profile_id)).fetchone()
        if record is None:
            return pipeline.PriorIndex(now=now, max_age_s=max_age_s)
        config = json.loads(record[2])
        if record[0] != profile_id:
            config, _, _ = jobrunner._scan_config(self, config)
        scope = core.Scope(collection_id, profile_id, record[1], snapshot_network(config))
        reputation = config.get('reputation') or {}
        denylist = load_local_denylist(self.data) if reputation.get('local_enabled', True) else None
        _require_readable_denylist(denylist)
        policy = core.Policy(min_success=policy_min_success(jobrunner._saved_min_success(config)),
                             strict=bool(reputation.get('strict')), backfill_legacy_ttl=False,
                             deny_match=denylist.match if denylist is not None else None)

        def admitted():
            rows = _scoped_measurements(self.conn, profile_id, scope, PUBLIC_ACCESS, policy, compact=True)
            for proxy, row, _, _ in rows:
                decision = core.admit(row, scope, PUBLIC_ACCESS, policy, now)
                if decision.admitted:
                    # Reliability is the ranking signal. The expiration
                    # timestamp only bounds reuse, even across a pause.
                    reliability = row.get('min_target_reliability', row.get('reliability'))
                    yield pipeline.PriorItem(proxy, decision.checked_at, value=core.reliability_fraction(reliability),
                                             exit_ip=exit_address_of(row) or None, valid_until=decision.valid_until)

        return pipeline.PriorIndex(admitted(), now=now, max_age_s=max_age_s)

    # -- keys --------------------------------------------------------------

    def key_bootstrap(self, name='administrator', permissions=None, ttl_s=None):
        """Issue the first administrative key through a local trusted bootstrap.

        This is the only way an administrator comes into existence, and it needs
        a locally trusted caller, not a secret from the network.

        The default permission set is *this machine's* administrator: key
        administration plus every write the control API offers.  Anything less
        would hand the user a key that cannot create a collection, import a
        list, submit a check or export -- the key would exist and still answer
        403 for everything they asked it for.
        """
        return self.keys().bootstrap_admin(local_trusted=True, name=name,
                                           permissions=permissions or local_admin_permissions(),
                                           ttl_s=ttl_s)

    def key_admin(self, secret):
        """The administrative identity a presented secret resolves to, or ``None``."""
        from . import apikeys
        try:
            return self.keys().authenticate(secret, permission='admin.keys')
        except apikeys.ApiKeyError:
            return None

    def key_actor(self, secret):
        return self.keys().authenticate(secret)

    # -- backups and layout (desktop) --------------------------------------

    def layout(self):
        from . import desktop
        return desktop.resolve_layout()

    def backup_create(self, reason='manual', name=None):
        """A technical backup of the database with its manifest and checksum."""
        if not self.db_path.is_file():
            raise WorkbenchError(tr('Нет базы данных для резервной копии.',
                                    'there is no database to back up'))
        return schema.create_backup(self.db_path, self.backup_dir, reason=reason, name=name,
                                    app_version=PRODUCT_VERSION, now=self.clock())

    @property
    def backup_dir(self):
        """Where backups live: inside the data folder the desktop layout names."""
        return self.data / 'backups'

    def backup_list(self):
        """Existing backups with their manifest, newest first."""
        target = self.backup_dir
        if not target.is_dir():
            return []
        found = []
        for path in sorted(target.iterdir(), reverse=True):
            if not path.is_file() or path.name.endswith(schema.MANIFEST_SUFFIX):
                continue
            manifest = path.with_name(path.name + schema.MANIFEST_SUFFIX)
            info = {'name': path.name, 'path': str(path), 'manifest': str(manifest),
                    'present': path.is_file(), 'size': path.stat().st_size}
            if manifest.is_file():
                try:
                    info['manifest_data'] = schema.as_manifest(manifest)
                except (OSError, UnicodeError, ValueError, schema.DbError):
                    info['manifest_data'] = None
            found.append(info)
        return found


def local_admin_permissions():
    """What an administrator of *this* installation may do.

    Key administration on its own is not administration: a key that may only
    read keys cannot create a collection, import a list, submit a check or
    export, and the user would see 403 for every action they took it for.
    """
    from . import apikeys
    return tuple(sorted(set(apikeys.ADMIN_PERMISSIONS) | set(apikeys.WRITE_PERMISSIONS)
                        | set(apikeys.READ_PERMISSIONS)))


class WorkbenchError(RuntimeError):
    """A management operation refused; the CLI prints it, the API codes it.

    Module exceptions stay inside :class:`Workbench`; this is the single
    boundary both surfaces share, so a refusal reads the same in a terminal and
    in a JSON body.
    """

    def __init__(self, message, code='E_STATE_SNAPSHOT_STATIC'):
        super().__init__(message)
        self.code = code


class _PublicRefusal(WorkbenchError):
    """A fixed localized instruction containing no input, paths or exception text."""


def _cli_failure(exc, stage):
    message = str(exc) if isinstance(exc, _PublicRefusal) else cli_messages.explain(exc, stage)
    print(message, file=sys.stderr)
    return 2


EPILOG_EN = """examples:
  run --want 20 --country DE,NL --protocol socks5   20 working German/Dutch SOCKS5 proxies, fast
  run --url https://example.org/health              check against your own service
  run --check-as-collected --want 5 --confirm-passed   confirm five matches while collecting
  run --want 50 --watch 30                          find 50 and re-check them every 30 minutes
  get --protocol socks5 --country DE --top 5        print 5 working German SOCKS5 proxies
  test --input my-list.txt --url https://example.org/   check your own proxies
  serve                                             API on http://127.0.0.1:8765
  gateway --protocol socks5 --country DE            rotating proxy on 127.0.0.1:8899 (HTTP and SOCKS5)

Additional commands (use COMMAND --help)
  doctor, explain-check, source-assessment       installation and saved evidence
  web-bot-auth                                  sign and verify requests for your HTTPS service
  group-metrics, dev-clients                     group usage and developer tools
  node-port                                     check personal TLS nodes and open a port for one HTTPS service
  wireguard-port                                run a private WireGuard port without changing system routes
  provider-replacement                         review replacement candidates without changing a provider account
  wireguard-profile, trusted-networks            review profiles, temporary connections and networks
  allowlist-from-usage                           review group rules or run a trusted CI command
  quick-find                                    find matches or use --cached-only to skip new checks
  service-evidence, vpn-platform-evidence        diagnose saved service and platform checks
  integrity, network-lab                         check saved responses and reproduce local faults
  integrity-pair                                compare your site's saved text and JavaScript samples
  ipv6-pair                                     check your HTTPS site over IPv4 and IPv6 together
  provider-invoice                              compare saved provider traffic with local usage
  asset-catalog                                 sign, verify or fetch data files without activating them
  update-preflight                              check a signed update and manage recovery files
  mcp-status                                    run an MCP monitor or create a shared budget
  owner-har                                    record an approved signed GET and compare a private HAR
  redirect-report, har-export, har-compare      inspect, export and compare HAR files offline
  whatsapp-proxy                               manage an official chat proxy on a private Linux host
  proxybroker                                  read saved results or serve one private account
  source-sample                                resume a saved sample
  provider-allowlist                            monitor your own provider plan
  oci-cache                                     transfer verified images between local caches
  integrity-batch, template-transfer             compare samples and transfer export patterns
  export-events, vpn-grants activity             inspect delivery and subscription history
  completion, group-plan, profile-gallery        terminal tools and saved settings
  gallery-bundle                                 review and install local profile batches
  source-bundle, check-bundle                    inspect and convert local declarations
  dashboard-widgets                             prepare local group summaries and widgets
  run-eta                                        estimate time to goal and queue completion
  history-snapshots                              verify recovery points and estimate retained storage
  workspace-plan, workspace-transfer            set up or securely move a local workspace
  browser-check, region-run, region-report     test your site and compare regional results
  explain-local, evidence-self-check            local model and diagnostic evidence
  browser-groups, group-network-lab             export group ports or reproduce TCP faults
  route-policy, pac-review                      preview PAC decisions and import destination rules
  workload-proxy, change-monitor                configure local integrations
  team-access                                   read-only guest access to shared lists and pools
  device-usage, provider-cost                   device limits and provider bills
  audit-compare                                 compare two offline audit periods
  pool-report                                  standalone HTML of the active pool
  launch-local                                  start a browser or program with a local gateway
  exit-sample                                   measure one private port using your HTTPS echo
  provider-audit, exit-audit, research-report    private reports and aggregate studies
  pool-alerts, home-metrics                      monitor saved publications
  orphans                                        review or restore offline memberships
  corporate-ca, corporate-chain, corporate-check inspect certificates or check one HTTPS origin
  settings-transfer                             encrypt, decrypt or merge saved views
  vpn, offline-kit                              verify or stage the separate core
  vpn-port-windows                              check local core port ownership on Windows
  vpn-policy, vpn-conflicts, vpn-readiness       review policies and prerequisites
  vpn-leaks, dns-lab, domain-blocklist           local evidence and DNS tests
  vpn-grants                                    review or revoke local device grants
  Device VPN is not enabled by these commands.

set PROXY_WORKBENCH_LANG=ru for Russian messages."""
EPILOG_RU = """примеры:
  run --want 20 --country DE,NL --protocol socks5   быстро найти 20 рабочих SOCKS5 из Германии/Нидерландов
  run --url https://example.org/health              проверить на своём сервисе
  run --check-as-collected --want 5 --confirm-passed   подтвердить пять адресов во время сбора
  run --want 50 --watch 30                          найти 50 и перепроверять их каждые 30 минут
  get --protocol socks5 --country DE --top 5        вывести 5 рабочих SOCKS5 из Германии
  test --input my-list.txt --url https://example.org/   проверить свои прокси
  serve                                             API на http://127.0.0.1:8765
  gateway --protocol socks5 --country DE            ротирующий прокси на 127.0.0.1:8899 (HTTP и SOCKS5)

Дополнительные команды (справка по КОМАНДА --help)
  doctor, explain-check, source-assessment       установка и сохранённые результаты
  web-bot-auth                                  подпись и проверка запросов своего HTTPS-клиента
  group-metrics, dev-clients                     трафик групп и инструменты разработчика
  node-port                                     проверка своих узлов TLS и порт для одного HTTPS-сервиса
  wireguard-port                                личный порт WireGuard без изменения системных маршрутов
  provider-replacement                         кандидаты на замену без изменения настроек у провайдера
  wireguard-profile, trusted-networks            профили, временные подключения и доверенные сети
  allowlist-from-usage                           правила группы и запуск доверенной команды CI
  quick-find                                    поиск адресов, с --cached-only без новых проверок
  service-evidence, vpn-platform-evidence        разбор сохранённых проверок сервисов и ОС
  integrity, network-lab                         целостность ответов и локальная имитация сбоев
  integrity-pair                                сверка текста и JavaScript своего сайта
  ipv6-pair                                     парная проверка своего HTTPS-сайта по IPv4 и IPv6
  provider-invoice                              сверка показаний провайдера с локальным расходом
  asset-catalog                                 подпись, проверка и загрузка данных без активации
  update-preflight                              проверка обновления и работа с резервными копиями
  mcp-status                                    запуск MCP и общий лимит для процессов агента
  owner-har                                    запись согласованного подписанного GET и сравнение с HAR
  redirect-report, har-export, har-compare      анализ, экспорт и сравнение локальных файлов HAR
  whatsapp-proxy                               официальный прокси WhatsApp на своём сервере Linux
  proxybroker                                  сохранённые результаты или порт личной записи
  source-sample                                продолжение сохранённой выборки
  provider-allowlist                            наблюдение за своим планом провайдера
  oci-cache                                     перенос проверенных образов между локальными кэшами
  integrity-batch, template-transfer             сверка образцов и перенос шаблонов экспорта
  export-events, vpn-grants activity             история доставки и выдачи подписок
  completion, group-plan, profile-gallery        автодополнение, группы и профили
  gallery-bundle                                 сверка и установка локальных профилей
  source-bundle, check-bundle                    проверка пакетов источников и проверок
  dashboard-widgets                             сводки и виджеты для локальных групп
  run-eta                                        прогноз до цели и завершения очереди
  history-snapshots                              сверка точек восстановления и оценка объёма копий
  workspace-plan, workspace-transfer            создание и перенос рабочей папки
  browser-check, region-run, region-report     проверка сайта и сравнение по странам
  explain-local, evidence-self-check            локальная модель и данные для диагностики
  browser-groups, group-network-lab             экспорт портов и имитация сбоев TCP
  route-policy, pac-review                      проверка PAC и импорт правил назначения
  workload-proxy, change-monitor                настройка локальных интеграций
  team-access                                   доступ гостя к общим спискам и пулам
  device-usage, provider-cost                   лимиты устройства и счета провайдеров
  audit-compare                                 сравнение двух периодов
  pool-report                                  сводка текущего пула в одном HTML-файле
  launch-local                                  запуск браузера или программы через локальный шлюз
  exit-sample                                   проверка стабильности выхода на своём HTTPS-сервисе
  provider-audit, exit-audit, research-report    стоимость и статистика проверок
  pool-alerts, home-metrics                      мониторинг сохранённых публикаций
  orphans                                        архив и возврат адресов на отдельной копии
  corporate-ca, corporate-chain, corporate-check сертификаты и проверка одного HTTPS-адреса
  settings-transfer                             шифрование, расшифровка и объединение представлений
  vpn, offline-kit                              проверка и установка отдельного ядра
  vpn-port-windows                              проверка владельца локальных портов ядра в Windows
  vpn-policy, vpn-conflicts, vpn-readiness       правила, конфликты и готовность
  vpn-leaks, dns-lab, domain-blocklist           данные об утечках и тесты DNS
  vpn-grants                                    просмотр и отзыв прав устройств
  Эти команды не включают системный VPN.

PROXY_WORKBENCH_LANG=en — сообщения на английском."""


class _SourcesFile(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, values)
        namespace._sources_explicit = True


def parser(*, defaults=True):
    """Build the CLI grammar without resolving local settings for completion."""
    environ = os.environ if defaults else {}
    # Installed and `python -m` runs show the command people actually type.
    prog = None if Path(sys.argv[0]).name == 'proxytool.py' else 'proxy-workbench'
    p = cli_messages.Parser(prog=prog, formatter_class=argparse.RawDescriptionHelpFormatter, epilog=tr(EPILOG_RU, EPILOG_EN),
                                description=tr(f'{PRODUCT_NAME}: сбор и полная проверка публичных прокси под HTTP-сервис', f'{PRODUCT_NAME}: collect public proxies and fully check them against your HTTP services'))
    p.add_argument('--version', action='version', version=f'{PRODUCT_NAME} {PRODUCT_VERSION}')
    p.add_argument('command', type=lambda value: 'source' if value == 'sources' else value,
                   choices=['collect', 'scan', 'run', 'export', 'get', 'test', 'serve', 'gateway', 'clear-data', 'update-geoip',
                                      'import', 'source', 'api-key', 'pool', 'schedule', 'profile',
                                      'preset', 'backup', 'geo', 'diagnose', 'doctor', 'bench'],
                   help=tr('run — собрать и проверить; collect — только собрать; scan — только проверить; '
                           'export — пересобрать файлы; get — вывести готовые прокси; test — проверить свои прокси; '
                           'serve — локальное API; gateway — ротирующий прокси; '
                           'update-geoip — база стран; bench — замер конвейера на локальной фикстуре; '
                           'import/source — свои списки и подписки; api-key — ключи локального API; '
                           'pool/schedule — постоянные пулы и расписания; profile/preset — профили и наборы сервисов; '
                           'backup — резервные копии; geo — состояние базы стран; doctor — проверка установки; '
                           'clear-data — удалить результаты',
                           'run: collect and check; collect: only collect; scan: only check; '
                           'export: rebuild the files; get: print working proxies; test: check given proxies; '
                           'serve: local API; gateway: rotating proxy; '
                           'update-geoip: country database; bench: pipeline benchmark on a local fixture; '
                           'import/source: your own lists and subscriptions; api-key: local API keys; '
                           'pool/schedule: steady pools and schedules; profile/preset: profiles and service sets; '
                           'backup: database backups; geo: country database state; doctor: offline installation check; '
                           'clear-data: delete results'))
    p.add_argument('items', nargs='*', metavar='PROXY',
                   help=tr('test — адреса для проверки в формате схема://хост:порт', 'test — addresses to check in scheme://host:port format'))
    p.add_argument('--format', choices=['txt', 'hostport', 'json'], default='txt',
                   help=tr('формат get и test, hostport для test требует --passed-only',
                           'get and test format, use hostport with test --passed-only'))
    p.add_argument('--passed-only', action='store_true',
                   help=tr('test: вывести только прошедшие проверку адреса, сохранив общие счётчики JSON',
                           'test: print only passing addresses and keep overall JSON counts'))
    p.add_argument('--random', action='store_true', help=tr('get: в случайном порядке', 'get: in random order'))
    p.add_argument('--yes', action='store_true', help=tr('подтвердить удаление локальных результатов', 'confirm deleting local results'))
    p.add_argument('--progress-file', type=Path, help=argparse.SUPPRESS)
    p.add_argument('--stop-file', type=Path, help=argparse.SUPPRESS)
    p.add_argument('--selection-file', type=Path, help=argparse.SUPPRESS)
    p.add_argument('--export-query', default='', help=argparse.SUPPRESS)
    p.add_argument('--export-hosting', choices=('', 'hide'), default='', help=argparse.SUPPRESS)
    p.add_argument('--export-quick', choices=http_outcomes.QUICK_FILTERS, default='', help=argparse.SUPPRESS)
    p.add_argument('--data', type=Path, default=paths.default_data() if defaults else None,
                   help=tr('папка для базы, настроек и экспорта', 'folder for the database, settings and exports'))
    p.add_argument('--input', action='append', default=[], help=tr('локальный список прокси; можно повторять', 'local proxy list file; can be repeated'))
    # Omitted bundle options must not change the digest of a resumable
    # run started before these two arguments existed.
    source_input = p.add_mutually_exclusive_group()
    source_input.add_argument('--source-bundle', metavar='FILE|@signed', default=argparse.SUPPRESS,
                              help=tr('локальный пакет источников версии 1', 'local version 1 source bundle'))
    source_input.add_argument('--sources', type=Path, action=_SourcesFile, default=bundled_sources_path(),
                              help=tr('JSON-массив URL текстовых списков', 'JSON array of source list URLs'))
    p.add_argument('--detect-protocols', action='store_true',
                   help=tr('адреса без протокола из --input пробовать как HTTP, SOCKS4 и SOCKS5',
                           'try addresses without a protocol from --input as HTTP, SOCKS4 and SOCKS5'))
    p.add_argument('--no-sources', action='store_true', help=tr('не загружать публичные списки', 'do not download public lists'))
    p.add_argument('--source-timeout', type=float, default=60, help=tr('таймаут загрузки списка, секунд', 'list download timeout, seconds'))
    p.add_argument('--allow-private-sources', action='store_true',
                   help=tr('разрешить loopback/private/link-local/reserved/metadata источники (только для локальных mock-сервисов)', 'allow loopback/private/link-local/reserved/metadata sources (local mock services only)'))
    p.add_argument('--source-max-bytes', '--max-source-bytes', dest='source_max_bytes', type=int,
                   default=DEFAULT_SOURCE_MAX_BYTES, help=tr('максимум байт одного удалённого источника', 'maximum bytes per remote source'))
    p.add_argument('--source-max-line-bytes', '--max-source-line-bytes', dest='source_max_line_bytes', type=int,
                   default=DEFAULT_SOURCE_MAX_LINE_BYTES, help=tr('максимум байт строки списка', 'maximum bytes per list line'))
    p.add_argument('--source-max-candidates', '--max-source-candidates', dest='source_max_candidates', type=int,
                   default=DEFAULT_SOURCE_MAX_CANDIDATES, help=tr('максимум кандидатов одного источника', 'maximum candidates per source'))
    p.add_argument('--source-max-redirects', '--max-source-redirects', dest='source_max_redirects', type=int,
                   default=DEFAULT_SOURCE_MAX_REDIRECTS, help=tr('максимум redirect hops одного запроса', 'maximum redirect hops per request'))
    target = p.add_mutually_exclusive_group()
    target.add_argument('--url', help=tr('свой URL проверки; по умолчанию https://example.com/', 'your URL to check against; default https://example.com/'))
    target.add_argument('--check-bundle', metavar='FILE|@signed', default=argparse.SUPPRESS,
                        help=tr('локальный пакет проверок версии 1', 'local version 1 check bundle'))
    target.add_argument('--config', type=Path, help=tr('JSON с targets, HTTP-кодами и проверкой содержимого', 'JSON with targets, status codes and content checks'))
    # Leave absent options out of the durable resume identity.
    p.add_argument('--region-preset', metavar='CC', default=argparse.SUPPRESS,
                   help=tr('страна установленного подписанного набора', 'country in the installed signed presets'))
    p.add_argument('--region-key', metavar='HEX', default=argparse.SUPPRESS,
                   help=tr('доверенный открытый ключ Ed25519', 'trusted Ed25519 public key'))
    p.add_argument('--region-revision', type=int, default=argparse.SUPPRESS,
                   help=tr('проверенная ревизия набора', 'reviewed preset revision'))
    p.add_argument('--confirm-region', action='store_true', default=argparse.SUPPRESS,
                   help=tr('применить выбранные настройки проверки', 'apply the reviewed check settings'))
    p.add_argument('--request-profile', choices=sorted(REQUEST_PROFILES), default=None,
                   help=tr('нейтральный HTTP request-профиль', 'neutral HTTP request profile'))
    p.add_argument('--attempts', type=int, default=3, help=tr('попыток на каждый сервис', 'attempts per service'))
    p.add_argument('--timeout', type=float, default=8, help=tr('полный deadline одного запроса, секунд', 'full deadline of one request, seconds'))
    p.add_argument('--connect-timeout', type=float, default=4,
                   help=tr('лимит на подключение к прокси, секунд; мёртвые адреса отсеиваются быстрее', 'limit for connecting to a proxy, seconds; dead addresses are dropped sooner'))
    p.add_argument('--fail-fast', dest='fail_fast', action='store_true', default=True,
                   help=tr('прекращать попытки, когда прокси уже не может пройти порог (по умолчанию)', 'stop the attempts once a proxy can no longer pass (default)'))
    p.add_argument('--no-fail-fast', dest='fail_fast', action='store_false',
                   help=tr('всегда выполнять все попытки', 'always run every attempt'))
    p.add_argument('--workers', type=int, default=128, help=tr('одновременных проверок', 'parallel checks'))
    p.add_argument('--prefilter', type=int, default=512,
                   help=tr('сколько адресов одновременно проверять быстрым TCP-подключением до полной проверки; 0 — выключено',
                           'parallel quick TCP connects that drop dead addresses before the full check; 0 = off'))
    p.add_argument('--prefilter-timeout', type=float, default=3,
                   help=tr('таймаут быстрого TCP-подключения, секунд', 'timeout of the quick TCP connect, seconds'))
    p.add_argument('--rate', type=float, default=100, help=tr('максимум стартов запросов/с, 0 — без лимита', 'maximum request starts per second, 0 = unlimited'))
    p.add_argument('--max-bytes', type=int, default=1048576, help=tr('максимум байт ответа', 'maximum response bytes'))
    p.add_argument('--denylist-file', type=Path, default=None, help=tr('локальный IP/CIDR/proxy denylist', 'local IP/CIDR/proxy denylist file'))
    p.add_argument('--local-denylist', dest='local_denylist', action='store_true', default=None,
                   help=tr('применять локальный denylist', 'apply the local denylist'))
    p.add_argument('--no-local-denylist', dest='local_denylist', action='store_false', default=None,
                   help=tr('не применять локальный denylist', 'do not apply the local denylist'))
    p.add_argument('--dnsbl', dest='dnsbl', action='store_true', default=None,
                   help=tr('включить публичные DNSBL-проверки', 'enable public DNSBL checks'))
    p.add_argument('--dnsbl-zone', dest='dnsbl_zones', action='append', default=[],
                   help=tr('DNSBL-зона; можно указать несколько раз', 'DNSBL zone; can be repeated'))
    p.add_argument('--reputation-timeout', type=float, default=None, help=tr('таймаут одной DNSBL-зоны, секунд', 'timeout per DNSBL zone, seconds'))
    p.add_argument('--strict-clean', dest='strict_clean', action='store_true', default=None,
                   help=tr('не разрешать прокси с неопределённым DNSBL-результатом', 'reject proxies with an unknown DNSBL result'))
    p.add_argument('--speedtest-url',
                   help=tr('файл для замера скорости через каждый рабочий прокси (Мбит/с), например '
                           'https://speed.cloudflare.com/__down?bytes=5000000',
                           'file downloaded through every working proxy to measure Mbit/s, e.g. '
                           'https://speed.cloudflare.com/__down?bytes=5000000'))
    p.add_argument('--speedtest-bytes', type=int, default=SPEEDTEST_BYTES,
                   help=tr('сколько байт скачивать при замере скорости', 'bytes to download for the speed test'))
    p.add_argument('--speedtest-timeout', type=float, metavar='SECONDS',
                   help=tr('общий таймаут одной загрузки для замера скорости (0.1–600 с)',
                           'total timeout for each speed test download (0.1–600 seconds)'))
    p.add_argument('--judge-url', help=tr('echo-endpoint для проверки анонимности (transparent/anonymous/elite)', 'echo endpoint for the anonymity check (transparent/anonymous/elite)'))
    p.add_argument('--min-anonymity', choices=anonymity.MIN_LEVELS, default='any',
                   help=tr('минимальный уровень анонимности для экспорта; нужен --judge-url', 'minimum anonymity level for the export; needs --judge-url'))
    p.add_argument('--recheck', action='store_true', help=tr('заново проверить все адреса текущего профиля', 'check every address of the current profile again'))
    p.add_argument('--recheck-passing', action='store_true',
                   help=tr('заново проверить только прокси, которые сейчас проходят отбор (быстро освежить список)', 're-check only the proxies that currently pass (quick refresh)'))
    p.add_argument('--watch', type=float, default=0,
                   help=tr('после проверки перепроверять рабочие прокси каждые N минут и обновлять экспорт; 0 — выключено', 'after the scan, re-check working proxies every N minutes and refresh the export; 0 = off'))
    p.add_argument('--top', type=int, default=0, help=tr('сколько сохранить; 0 — все прошедшие', 'how many to save; 0 = all that pass'))
    # `exportsvc` imports constants from this module, so it is imported inside a
    # function -- at parse time the module is fully loaded and the cycle is closed.
    from . import exportsvc as _exportsvc
    p.add_argument('--credentials', choices=list(_exportsvc.CREDENTIALS_MODES), default='redact',
                   help=tr('что писать для адресов, измеренных через учётные данные: redact — без доступа, '
                           'reference — ссылка на запись хранилища (само значение секрета в артефакт не попадает)',
                           'what to write for addresses measured with credentials: redact writes nothing, '
                           'reference writes a reference to the vault entry (never the secret value)'))
    # F20/area-export §2: the sing-box file has two shapes depending on the
    # client version (rule actions from 1.11, the deprecated `block` outbound
    # before it).  Without a target the versioned compatibility check cannot
    # run and the user receives an unverified file that exportsvc itself
    # refuses for a pinned client.
    p.add_argument('--client-target', default=environ.get('PROXY_WORKBENCH_SINGBOX_TARGET') or None,
                   help=tr('версия клиента sing-box, под которую проверяется файл: 1.11.0, latest, legacy-block',
                           'sing-box client version the export is checked against: 1.11.0, latest, legacy-block'))
    p.add_argument('--client-binary', default=environ.get('PROXY_WORKBENCH_SINGBOX_BIN') or None,
                   help=tr('путь к sing-box, которым проверяется сгенерированный файл',
                           'path to the sing-box binary used to check the generated file'))
    p.add_argument('--sort', choices=list(SORTS), default='recommended',
                   help=tr('quality: стабильность + скорость; speed: задержка; stability: разброс; uptime: живучесть; '
                           'bandwidth: Мбит/с (нужен --speedtest-url); recommended: качество + живучесть + '
                           'редкость в списках + надёжность источника',
                           'quality: reliability + speed; speed: latency; stability: jitter; uptime: survived re-checks; '
                           'bandwidth: Mbit/s (needs --speedtest-url); recommended: quality + survival + '
                           'rarity across lists + source track record'))
    p.add_argument('--protocol', choices=list(PROTOCOLS), default='all', help=tr('экспортировать только этот протокол', 'check and export only this protocol'))
    p.add_argument('--max-latency', type=float, default=0, help=tr('максимальная медианная задержка, мс; 0 — без ограничения', 'maximum median latency, ms; 0 = no limit'))
    p.add_argument('--country', default='', help=tr('только эти страны (ISO-коды через запятую, например DE,NL); '
                   'другие адреса не проверяются', 'only these countries (ISO codes, e.g. DE,NL); '
                   'other addresses are not checked'))
    p.add_argument('--no-hosting', action='store_true',
                   help=tr('пропускать адреса хостинг-провайдеров и дата-центров (нужна база провайдеров: update-geoip)',
                           'skip addresses of hosting providers and data centres (needs the provider database: update-geoip)'))
    # F08 parity: the same rule the GUI and the API express, now expressible
    # from the command line too -- an exit country, a "never here" set, and
    # what an unknown country does.
    p.add_argument('--country-basis', choices=('endpoint', 'exit', 'either'), default='endpoint',
                   help=tr('чью страну сравнивать: адреса, выхода или любую из двух',
                           'which country to compare: the endpoint, the exit, or either'))
    p.add_argument('--country-exclude', default='',
                   help=tr('страны, которых быть не должно ни при каком основании (ISO-коды через запятую)',
                           'countries that must never appear, whatever the basis (ISO codes, comma separated)'))
    p.add_argument('--country-unknown', choices=('exclude', 'include_unverified', 'require_measurement'),
                   default='exclude',
                   help=tr('что делать с адресом, чья страна неизвестна',
                           'what to do with an address whose country is unknown'))
    p.add_argument('--want', type=int, default=0,
                   help=tr('collect: пополнить коллекцию до N адресов. При проверке найти N подходящих прокси. 0 — без ограничения',
                           'collect: fill the collection to N addresses. During checks find N matches. 0 means no limit'))
    p.add_argument('--cancel-on-goal', action='store_true',
                   help=tr('test, scan, run — отменить незавершённые проверки при достижении --want',
                           'test, scan, run — cancel unfinished checks once --want is reached'))
    p.add_argument('--adaptive-timeout', action='store_true',
                   help=tr('подбирать таймаут по задержкам каждой цели в пределах --timeout',
                           'adjust each target timeout within --timeout using recent successful replies'))
    p.add_argument('--confirm-passed', action='store_true',
                   help=tr('подтвердить проход ещё одним успешным HTTP-ответом каждой цели',
                           'confirm a passing result with another successful HTTP response per target'))
    p.add_argument('--prioritize-sources', action='store_true',
                   help=tr('run — сначала источники с большим числом уникальных совпадений за секунду',
                           'run — prefer sources with more unique matches per second'))
    p.add_argument('--check-as-collected', action='store_true',
                   help=tr('run — проверять сохранённые адреса, пока загружаются следующие списки',
                           'run — check committed addresses while the next lists are loading'))
    p.add_argument('--max-items', '--collect-max-items', dest='collect_max_items', type=int,
                   help=tr('collect/run: сколько новых адресов добавить в выбранную коллекцию',
                           'collect/run: maximum new members to add to the selected collection'))
    p.add_argument('--collect-max-requests', type=int,
                   help=tr('collect/run: общий лимит запросов к источникам',
                           'collect/run: total request limit for source collection'))
    p.add_argument('--collect-max-bytes', type=int,
                   help=tr('collect/run: общий лимит байтов из файлов и источников',
                           'collect/run: total bytes from files and sources'))
    p.add_argument('--geoip-db', type=Path, default=None,
                   help=tr('CSV-база DB-IP Country Lite; по умолчанию data/geoip/' + geoip.DB_NAME, 'DB-IP Country Lite CSV; default data/geoip/' + geoip.DB_NAME))
    p.add_argument('--min-success', type=float, default=2/3, help=tr('минимальная доля успехов КАЖДОГО target, 0..1', 'minimum success share for EACH target, 0..1'))
    p.add_argument('--host', default='127.0.0.1', help=tr('serve: адрес локального API; по умолчанию только этот компьютер', 'serve: API address; default is this computer only'))
    p.add_argument('--lan', action='store_true',
                   help=tr('gateway: явно разрешить прослушивание сетевого адреса',
                           'gateway: explicitly allow listening on a network address'))
    p.add_argument('--port', type=int, default=None,
                   help=tr('serve/gateway: порт; по умолчанию 8765 для API и 8899 для шлюза',
                           'serve/gateway: port; default 8765 for the API and 8899 for the gateway'))
    p.add_argument('--rotate', choices=['round-robin', 'random'], default='round-robin',
                   help=tr('gateway: порядок выбора прокси', 'gateway: how the next proxy is chosen'))
    p.add_argument('--max-per-proxy', type=int, default=0,
                   help=tr('gateway: максимум одновременных соединений через один прокси; 0 — без лимита',
                           'gateway: most simultaneous connections through one proxy; 0 = no limit'))
    p.add_argument('--session-ttl', type=float, default=10,
                   help=tr('gateway: сколько минут сессия (session-… в имени пользователя) держит один прокси',
                           'gateway: minutes a session (session-… in the user name) keeps one proxy'))
    p.add_argument('--api-token', default=environ.get('PROXY_WORKBENCH_API_TOKEN') or None,
                   help=tr('serve: токен доступа к API (или переменная PROXY_WORKBENCH_API_TOKEN); '
                        'обязателен, если API слушает не loopback-адрес', 'serve: API access token (or PROXY_WORKBENCH_API_TOKEN); '
                        'required when the API listens on a non-loopback address'))
    # The gateway password is a different identity from the API token.
    # `gateway` used to read `--api-token`, so one value was
    # both the rotating-proxy password and the read-only bearer token: whoever
    # knew the password from a phone in the LAN could read the whole published
    # snapshot, and a leaked API token was a working proxy.
    p.add_argument('--gateway-token', default=environ.get('PROXY_WORKBENCH_GATEWAY_TOKEN') or None,
                   help=tr('gateway: пароль клиентов шлюза (или переменная PROXY_WORKBENCH_GATEWAY_TOKEN); '
                           'не связан с --api-token; на сетевом bind генерируется, если не задан',
                           'gateway: client password for the gateway (or PROXY_WORKBENCH_GATEWAY_TOKEN); '
                           'unrelated to --api-token; generated on a network bind when not given'))
    # F24: the second half of the requirement was a library nothing could reach.
    # Every action that changes data is a two-call contract: it prints what would
    # happen, and only `--apply` performs it.
    p.add_argument('--apply', action='store_true',
                   help=tr('backup: выполнить предпросмотренное действие (восстановление, откат, '
                           'retention, очистка, перепривязка секретов)',
                           'backup: run the previewed action (restore, rollback, retention, cleanup, '
                           'secret rebind)'))
    p.add_argument('--to-data', type=Path, default=None,
                   help=tr('backup: папка назначения для восстановления или отката',
                           'backup: target folder for a restore or a rollback'))
    p.add_argument('--target', default='',
                   help=tr('backup retention: через запятую observations,results',
                           'backup retention: observations,results, comma separated'))
    p.add_argument('--retention-hours', dest='retention_hours', type=float, default=0,
                   help=tr('backup retention: удалять строки старше N часов',
                           'backup retention: delete rows older than N hours'))
    p.add_argument('--include-fresh', action='store_true',
                   help=tr('backup retention: удалять и ещё не истёкшие строки по возрасту',
                           'backup retention: delete rows that have not expired yet, by age'))
    p.add_argument('--protect-history', action='store_true',
                   help=tr('backup retention: только старые самостоятельные измерения в архиве, без связей',
                           'backup retention: only unreferenced measurements in the public archive'))
    p.add_argument('--keep-newest', type=int, default=0,
                   help=tr('backup retention: сохранить N самых свежих строк',
                           'backup retention: keep the N newest rows'))
    p.add_argument('--vacuum', action='store_true',
                   help=tr('backup retention: выполнить VACUUM после удаления',
                           'backup retention: run VACUUM after deleting'))
    p.add_argument('--keep-lock', action='store_true',
                   help=tr('backup cleanup: не удалять файл блокировки', 'backup cleanup: keep the lock file'))
    p.add_argument('--mapping', type=Path, default=None,
                   help=tr('backup rebind: JSON-файл соответствия access_id -> secret_ref',
                           'backup rebind: JSON file mapping access_id -> secret_ref'))

    # Management commands.  These are the user path to the modules the engine is
    # built on: an import, a source, a key, a pool, a schedule, a profile, a
    # preset, a backup, the country database state.  Without them those modules
    # would be reachable only from their own tests.
    p.add_argument('--collection', default='', help=tr('имя или id коллекции для сбора и проверки. По умолчанию публичная база',
                                                       'collection name or ID for collection and checks. Defaults to the public base'))
    p.add_argument('--name', default='', help=tr('своё имя объекта: коллекции, ключа, пула, расписания, профиля',
                                                 'your name for a collection, key, pool, schedule or profile'))
    p.add_argument('--permission', action='append', default=[],
                   help=tr('api-key create: право ключа; можно повторять (см. proxy-workbench api-key create --help)',
                           'api-key create: one permission of the key; may be repeated'))
    p.add_argument('--scope-collection', action='append', default=[],
                   help=tr('api-key create: коллекция в области видимости ключа',
                           'api-key create: a collection in the key scope'))
    p.add_argument('--key-id', default='', help=tr('api-key rotate/revoke/disable/enable/delete: id ключа',
                                                   'api-key rotate/revoke/disable/enable/delete: the key id'))
    p.add_argument('--admin-token', default=environ.get(ADMIN_KEY_ENV) or None,
                   help=tr('административный ключ для команд api-key/pool/schedule; '
                        'или переменная ' + ADMIN_KEY_ENV,
                        'administrator key for the api-key/pool/schedule commands; '
                        'or the ' + ADMIN_KEY_ENV + ' variable'))
    p.add_argument('--grace', type=float, default=0.0,
                   help=tr('api-key rotate: секунд, когда старый секрет ещё работает', 'api-key rotate: seconds the old secret still works'))
    p.add_argument('--ttl-days', dest='ttl_days', type=float, default=None,
                   help=tr('api-key create: срок жизни ключа, дней; 0 — без срока', 'api-key create: key lifetime in days; 0 = no expiry'))
    p.add_argument('--profile-id', dest='profile_id', default='',
                   help=tr('pool/profile: профиль проверки; по умолчанию активный', 'pool/profile: check profile; default is the active one'))
    p.add_argument('--profile-revision', dest='profile_revision', type=int, default=1,
                   help=tr('pool: ревизия профиля проверки', 'pool: check profile revision'))
    p.add_argument('--desired', type=int, default=0, help=tr('pool create: сколько прокси держать', 'pool create: how many proxies to keep'))
    p.add_argument('--reserve', type=int, default=0, help=tr('pool create: сколько держать в резерве', 'pool create: how many to keep in reserve'))
    p.add_argument('--minimum', type=int, default=0, help=tr('pool create: минимум, ниже которого пул пуст', 'pool create: the minimum below which the pool is empty'))
    p.add_argument('--interval', type=float, default=60.0, help=tr('schedule add: интервал запуска, минут', 'schedule add: interval in minutes'))
    p.add_argument('--timezone', default='UTC', help=tr('schedule add: часовой пояс окна', 'schedule add: timezone of the window'))
    p.add_argument('--window', default='', help=tr('schedule add: окно запуска ЧЧ:ММ-ЧЧ:ММ в --timezone', 'schedule add: run window HH:MM-HH:MM in --timezone'))
    p.add_argument('--budget-requests', type=int, default=None, help=tr('schedule add: потолок запросов в период', 'schedule add: request ceiling per period'))
    p.add_argument('--budget-bytes', type=int, default=None, help=tr('schedule add: потолок байтов в период', 'schedule add: byte ceiling per period'))
    p.add_argument('--json', action='store_true', help=tr('вывести результат как JSON', 'print the result as JSON'))
    p.add_argument('--limit', type=int, default=0, help=tr('сколько строк показать; 0 — все', 'how many rows to show; 0 = all'))
    p.add_argument('--import-format', default='', choices=('', 'auto', 'txt', 'uri', 'csv', 'json', 'clash', 'singbox'),
                   help=tr('import: формат; clash и singbox читаются через адаптер подписки',
                           'import: format; clash and singbox are read through the subscription adapter'))
    p.add_argument('--merge', choices=['merge', 'replace'], default='merge',
                   help=tr('import: как применить список к выбранной коллекции', 'import: how to apply the list to the chosen collection'))
    p.add_argument('--allow-partial', action='store_true',
                   help=tr('import: принять список, часть строк которого отклонена', 'import: accept a list where some rows were rejected'))
    p.add_argument('--allow-private-endpoints', action='store_true',
                   help=tr('collect/import/test: ваш локальный список может называть имя хоста или непубличный адрес; '
                        'удалённые источники остаются строго публичными, а логин и пароль в URL не принимаются никогда',
                           'collect/import/test: your local list may name a hostname or a non-public address; remote '
                        'sources stay public-only, and credentials in a URL are never accepted'))
    p.add_argument('--commit', action='store_true', help=tr('import: применить предпросмотр', 'import: commit the preview'))
    p.add_argument('--count-what', choices=['endpoint', 'ip', 'exit'], default='endpoint',
                   help=tr('что считает --want: адреса, IP или подтверждённые выходные IP',
                           'what --want counts: endpoints, IPs or confirmed exit IPs'))
    p.add_argument('--deadline', type=float, default=None,
                   help=tr('общий срок задания, секунд; 0 — без общего срока', 'whole-run deadline in seconds; 0 = no global deadline'))
    p.add_argument('--max-requests', type=int, default=None,
                   help=tr('бюджет запросов на задание; 0 — без потолка', 'request budget for the run; 0 = no ceiling'))
    p.add_argument('--run-max-bytes', dest='run_max_bytes', type=int, default=None,
                   help=tr('бюджет байтов на задание; 0 — без потолка', 'byte budget for the run; 0 = no ceiling'))
    p.add_argument('--max-per-host', dest='max_per_host', type=int, default=1,
                   help=tr('лимит одновременных проверок одного узла, включая разные цели одного прокси (по умолчанию 1)',
                           'maximum simultaneous checks per host, including independent targets of one proxy (default 1)'))
    p.add_argument('--min-host-interval', dest='min_host_interval', type=float, default=0.0,
                   help=tr('минимальная пауза между двумя проверками одного узла, секунд',
                           'minimum pause between two measurements of one host, seconds'))
    p.add_argument('--judge-concurrency', dest='judge_concurrency', type=int, default=2,
                   help=tr('одновременных обращений к judge и замеров скорости; это чужая служба',
                           'simultaneous judge requests and speed tests; it is somebody else’s service'))
    p.add_argument('--bench-items', type=int, default=2000,
                   help=tr('bench: адресов в синтетической фикстуре', 'bench: addresses in the synthetic fixture'))
    p.add_argument('--bench-n', dest='bench_n', type=int, default=20,
                   help=tr('bench: какого N достигать в замере', 'bench: which N to reach in the benchmark'))
    p.add_argument('--text', action='append', default=[],
                   help=tr('значение для проверки, например source redact URL; можно повторять',
                           'value to inspect, e.g. source redact URL; may be repeated'))
    p.add_argument('--include-secret', action='store_true',
                   help=tr('source redact: показать искомую строку, если она утёкла; по умолчанию только факт',
                           'source redact: show the searched string if it leaked; by default only the fact'))
    # source catalog.  `--sources` stays the flat URL list and still wins;
    # these are for the catalog half, which addresses a source by its stable id.
    p.add_argument('--id', default='', dest='id',
                   help=tr('source: идентификатор источника в каталоге', 'source: catalog source id'))
    p.add_argument('--set-id', dest='set_id', default='',
                   help=tr('source set: набор каталога', 'source set: catalog set id'))
    p.add_argument('--source-url', dest='source_url', default='',
                   help=tr('source add: URL своего списка', 'source add: URL of your own list'))
    p.add_argument('--source-name', default='',
                   help=tr('source add: своё имя списка', 'source add: name of your own list'))
    from . import source_catalog, source_management
    p.add_argument('--source-format', default='http', choices=list(source_catalog.USER_SOURCE_FORMATS),
                   help=tr('source add: формат списка', 'source add: list format'))
    p.add_argument('--source-query', default='', help=tr('source list: поиск', 'source list: search'))
    p.add_argument('--source-set', default='', help=tr('source list: набор', 'source list: set'))
    p.add_argument('--source-category', default='', help=tr('source list: категория', 'source list: category'))
    p.add_argument('--source-protocol', default='', help=tr('source list: протокол', 'source list: protocol'))
    p.add_argument('--source-format-filter', default='', help=tr('source list: формат', 'source list: format'))
    p.add_argument('--source-access', default='', help=tr('source list: доступ', 'source list: access'))
    p.add_argument('--source-state', default='', choices=('', *source_management.FILTER_STATES),
                   help=tr('source list: состояние', 'source list: state'))
    p.add_argument('--source-limit', type=int, default=None,
                   help=tr('source list: максимум строк', 'source list: maximum rows'))
    p.add_argument('--source-offset', type=int, default=0,
                   help=tr('source list: смещение', 'source list: offset'))
    p.add_argument('--path', type=Path, default=None,
                   help=tr('source update: файл нового каталога', 'source update: file of the new catalog'))
    p.add_argument('--shared', action='store_true',
                   help=tr('source exclude-scope: исключить и общие адреса, а не только уникальные',
                           'source exclude-scope: exclude shared addresses too, not only exclusive ones'))
    p.add_argument('--query', dest='query', default='',
                   help=tr('source list: фильтр каталога (имя, набор, категория, формат, состояние)',
                           'source list: catalog filter (name, set, category, format, state)'))
    # F21: the comparison.  Without a window a comparison is not a comparison,
    # so the window and the admission threshold are named here rather than
    # defaulted to something that would silently widen the question.
    p.add_argument('--suppliers', default='',
                   help=tr('source compare: два своих поставщика через запятую — сравнение на одинаковых условиях',
                           'source compare: two of your own suppliers, comma separated — one comparison, identical terms'))
    p.add_argument('--cohorts', default='',
                   help=tr('source compare: окна "start:end,start:end" (unix seconds) для сравнения когорт',
                           'source compare: "start:end,start:end" windows (unix seconds) to compare cohorts'))
    p.add_argument('--since', default='',
                   help=tr('source compare: начало окна измерений (unix seconds); по умолчанию — все наблюдения',
                           'source compare: start of the measurement window (unix seconds); all observations by default'))
    p.add_argument('--until', default='',
                   help=tr('source compare: конец окна измерений (unix seconds)', 'source compare: end of the measurement window (unix seconds)'))
    p.add_argument('--family-jaccard', dest='family_jaccard', default='',
                   help=tr('source compare: порог jaccard, по которому два источника считаются одним семейством',
                           'source compare: the jaccard threshold at which two sources are one family'))
    p.add_argument('--sample-floor', dest='sample_floor', default='',
                   help=tr('source compare: сколько conclusive измерений нужно, чтобы выборка считалась достаточной',
                           'source compare: conclusive measurements a sample needs before it is called sufficient'))
    p.add_argument('--survival', action='store_true',
                   help=tr('source compare: кривая выживания по окнам, с отметкой «не проверено»',
                           'source compare: the survival curve across windows, with censoring kept visible'))
    p.add_argument('--survival-windows', dest='survival_windows', type=int, default=0,
                   help=tr('source compare: на сколько окон делить период для кривой выживания; 0 — три',
                           'source compare: how many windows to split the survival period into; 0 = three'))
    return p


async def stoppable(coro, stop_file):
    task = asyncio.create_task(coro)
    try:
        while not task.done():
            if stop_file and stop_file.exists():
                task.cancel()
                break
            await asyncio.wait({task}, timeout=0.25)
        return await task
    finally:
        if not task.done():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)


async def download_geoip(path, timeout=60, url=None, validate=None):
    """Fetch the latest DB-IP Lite CSV (country by default); returns the month downloaded."""
    error = None
    url = url or geoip.DOWNLOAD_URL
    validate = validate or geoip.validate_download
    async with httpx.AsyncClient(trust_env=False, verify=TLS, timeout=timeout, follow_redirects=True) as client:
        for month in geoip.candidate_months():
            async with client.stream('GET', url.format(month=month)) as response:
                if response.status_code == 404:
                    error = 'HTTP_404'
                    continue
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > geoip.MAX_DOWNLOAD_BYTES:
                        raise ValueError('GEOIP_TOO_LARGE')
            validate(bytes(body))
            path = Path(path)
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name + '.tmp')
            temp.write_bytes(body)
            temp.replace(path)
            return month
    raise ValueError(error or 'GEOIP_UNAVAILABLE')


def serve(args):
    """Read-only HTTP API over the latest export; runs next to scans without the data lock."""
    from . import api
    port = api.DEFAULT_PORT if args.port is None else args.port
    if not 0 <= port <= 65535:
        print(tr('Неверный порт API', 'Invalid API port'), file=sys.stderr)
        return 2
    try:
        server = api.make_api_server(args.data, args.host, port, args.api_token, execute_jobs=True)
    except (ValueError, OSError) as exc:
        print(tr(f'API не запущено: {exc}', f'API not started: {exc}'), file=sys.stderr)
        return 2
    shown = f'[{args.host}]' if ':' in args.host else args.host
    base = f'http://{shown}:{server.server_port}'
    print(tr(f'API: {base}  (Ctrl+C — остановить)', f'API: {base}  (Ctrl+C to stop)'), flush=True)
    print(f'  {base}/proxies?protocol=socks5&country=DE&limit=10&format=txt', flush=True)
    print(f'  {base}/random?max_latency=1500', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def run_gateway(args, countries):
    """Rotating local proxy over the latest export; like serve, it never takes the data lock."""
    from . import gateway
    port = gateway.DEFAULT_PORT if args.port is None else args.port
    if not 0 <= port <= 65535:
        print(tr('Неверный порт шлюза', 'Invalid gateway port'), file=sys.stderr)
        return 2
    filters = dict(protocol=args.protocol, countries=countries, anonymity=args.min_anonymity,
                   max_latency=args.max_latency)
    # `args.api_token` is deliberately not read for the gateway: the password is a
    # separate identity.  On a LAN bind the gateway makes
    # its own and prints it, so a password a phone was given is never a control
    # secret and a leaked API token is never a working proxy.
    gateway_token = getattr(args, 'gateway_token', None)
    if gateway_token and args.api_token and gateway_token == args.api_token:
        print(tr('Пароль шлюза не должен совпадать с токеном API: задайте --gateway-token.',
                 'the gateway password must not equal the API token: set --gateway-token'),
              file=sys.stderr)
        return 2

    async def run():
        server = await gateway.start(args.data, args.host, port, gateway_token, filters, args.rotate,
                                     max(0, args.max_per_proxy), max(0.0, args.session_ttl) * 60,
                                     lan=args.lan)
        pool = server.gateway.pool
        shown_host = server.bind.published_host if args.lan and gateway.is_loopback(args.host) else args.host
        shown = f'[{shown_host}]' if ':' in shown_host else shown_host
        address = f'{shown}:{server.sockets[0].getsockname()[1]}'
        available = len(pool.matching(binding=pool.default_binding))
        print(tr(f'Ротирующий прокси: {address} (HTTP и SOCKS5 TCP), в пуле {available} прокси. Ctrl+C — остановить.',
                 f'Rotating proxy: {address} (HTTP and SOCKS5 TCP), {available} proxies in the pool. Ctrl+C to stop.'),
              flush=True)
        if server.gateway.token_origin == 'generated':
            print(tr(f'Пароль шлюза (сохраните): {server.gateway.token}',
                     f'Gateway password (save it): {server.gateway.token}'), flush=True)
        if server.gateway.token:
            print(f'  curl -x http://workbench:PASSWORD@{address} https://example.org/  # replace PASSWORD',
                  flush=True)
            print(f'  curl -x http://country-de-session-1:PASSWORD@{address} https://example.org/',
                  flush=True)
        else:
            print(f'  curl -x http://{address} https://example.org/', flush=True)
            print(f'  curl http://{address}/status', flush=True)
        async with server:
            await server.serve_forever()
    try:
        asyncio.run(run())
    except (ValueError, OSError) as exc:
        print(tr(f'Шлюз не запущен: {exc}', f'Gateway not started: {exc}'), file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        pass
    return 0


def print_proxies(args, countries):
    """Working proxies from the latest export for shell scripts; like serve, no data lock."""
    from . import api
    rows, _ = api.Exports(args.data / 'exports').load()
    query = dict(protocol=args.protocol, countries=countries, anonymity=args.min_anonymity,
                 max_latency=args.max_latency, min_mbps=0, hosting='0' if args.no_hosting else '')
    selected = api.select(rows, query)
    if args.random:
        random.shuffle(selected)
    if args.top:
        selected = selected[:args.top]
    if not selected:
        print(tr('Нет подходящих прокси: запустите проверку или ослабьте фильтры.',
                 'No matching proxies: run a check or relax the filters.'), file=sys.stderr)
        return 1
    if args.format == 'json':
        print(json.dumps(selected, ensure_ascii=False, indent=1))
    else:
        for row in selected:
            print(row['proxy'] if args.format == 'txt' else row['proxy'].partition('://')[2])
    return 0


def _direct_inputs(args):
    """Read only explicitly named inputs. Never echo a rejected line."""
    yield from args.items
    for filename in args.input:
        remaining = args.source_max_bytes
        line_limit = args.source_max_line_bytes
        count = 0
        with Path(filename).open('rb') as stream:
            while raw := stream.readline((line_limit if remaining > line_limit else remaining) + 1):
                size = len(raw)
                if size > remaining or size > line_limit:
                    raise ValueError('input size')
                line = raw.decode('utf-8-sig') if remaining == args.source_max_bytes else raw.decode()
                remaining -= size
                value = _local_address(line)
                if not value:
                    continue
                count += 1
                if count > args.source_max_candidates:
                    raise ValueError('input count')
                yield value


def _direct_counters(row):
    fields = ('http_responses', 'outcomes', 'reference_checks', 'reference_length_checks')
    counts = {key: row[key] for key in fields if key in row}
    if 'reference_checks' in counts:
        counts['reference_state'] = http_outcomes.reference_state(counts)
    return counts


def _direct_result(proxy, row, args, *, addresses_only=False):
    """Keep only measurement fields. Target URLs, headers and response bodies stay private."""
    ok = result_allowed(row, args.min_success)
    too_slow = ok and not matches_selection(row, max_latency=args.max_latency or None)
    if addresses_only:
        # A plain list only needs the address and the stage's accounting.
        return dict(proxy=proxy, ok=ok and not too_slow, requests=measurement_requests(row),
                    outcomes=row.get('outcomes', {}), http_responses=row.get('http_responses', 0),
                    bytes=measurement_bytes(row), latency_ms=row.get('latency_ms'))
    errors = {sample['error'] for sample in row.get('samples', ()) if sample.get('error')}
    if 'confirmed' in row and row.get('error'):
        errors.add(row['error'])
    if too_slow:
        ok = False
        errors.add('E_STATE_LATENCY')
    targets = []
    speed = row.get('speed') or {}
    speed_fields = ('state', 'code', 'bytes', 'max_bytes', 'mbps', 'partial', 'partial_mbps')
    tunnels = http_outcomes.tunnel_fields(row.get('samples', ()))
    for index, target in enumerate(row.get('probe_targets', ())):
        fields = {name: target.get(name) for name in (
            'ok', 'code', 'stage', 'status', 'attempts', 'successes', 'reliability', 'skipped', 'bytes', 'total_ms')}
        if target.get('attempts') == 1:
            fields.update(tunnels.get(index, {}))
        targets.append(dict(index=index, **fields, **_direct_counters(target)))
    extra = {}
    if ((getattr(args, 'json', False) or getattr(args, 'format', None) == 'json')
            and any((t['attempts'] or 0) > 1 for t in targets)):
        extra['attempt_details'] = http_outcomes.direct_attempt_details(row.get('samples', ()))
    return dict(proxy=proxy, state='passed' if ok else 'failed', ok=ok, **extra,
                successes=row.get('successes', 0), requests=measurement_requests(row),
                bytes=measurement_bytes(row), latency_ms=row.get('latency_ms'),
                jitter_ms=row.get('jitter_ms'), min_target_reliability=row.get('min_target_reliability'),
                mbps=speed.get('mbps'), aborted=bool(row.get('aborted')),
                **({'speed': {k: speed[k] for k in speed_fields if k in speed}} if speed else {}),
                errors=sorted(errors), targets=targets,
                **_direct_counters(row),
                **({'confirmed': row['confirmed']} if 'confirmed' in row else {}))


async def _direct_checks(proxies, config, args, *, denylist=None, stream_items=False):
    """Use the scan pipeline without opening a database or creating jobs."""
    from . import pipeline as chain
    workers = fit_workers(_check_workers(args.workers, len(proxies), config['targets'],
                                         args.max_per_host, args.min_host_interval))
    rate = _CheckRun(args.rate, config, min_success=args.min_success)
    rate.max_latency = args.max_latency or None
    policy = config.get('reputation') or {}
    if policy.get('local_enabled', True):
        _require_readable_denylist(denylist)
    results = {}
    interrupted = {}
    checked = passed = blocked = 0
    passed_only = getattr(args, 'passed_only', False)
    addresses_only = stream_items and passed_only and not args.json and args.format != 'json'
    outcomes = {}
    http_responses = 0

    def remember(proxy, report, ok):
        nonlocal checked, passed, http_responses
        checked += 1
        passed += int(ok)
        # Count only settled checks, including rows hidden by --passed-only.
        http_responses += report.get('http_responses', 0)
        for outcome, count in report.get('outcomes', {}).items():
            outcomes[outcome] = outcomes.get(outcome, 0) + count
        if ok or not passed_only:
            if addresses_only:
                report.pop('outcomes')
                report.pop('http_responses')
            results[proxy] = report

    async def source():
        addresses = iter(proxies)
        size = min(CANDIDATE_PAGE, budgets.max_queue_items + 1)
        while batch := list(islice(addresses, size)):
            yield ('\n'.join(batch) + '\n').encode('utf-8')

    async def measure(item, *, stage, limit):
        nonlocal checked, blocked
        denied = local_denial(item.endpoint, policy, denylist)
        if denied:
            if not passed_only:
                report = _direct_result(item.endpoint, blocked_result(item.endpoint, denied), args)
                report.update(errors=['E_SCOPE_DENYLIST'], local_rule=denied['local_rule'])
                results[item.endpoint] = report
            checked += 1
            blocked += 1
            return chain.StageOutcome(stage, False, code='LOCAL_DENIED', failed_stage='reputation')
        limit.budget.before_request = rate.check
        with limit.budget:
            row = await check_proxy(item.endpoint, config, rate)
            limit.budget.check()
        report = _direct_result(item.endpoint, row, args, addresses_only=addresses_only)
        rate.record(item.endpoint, row.get('samples'), report['ok'], report, remember)
        return chain.StageOutcome(stage, report['ok'], requests=report['requests'], bytes=report['bytes'],
                                  latency_ms=report['latency_ms'], exit_ip=exit_address_of(row) or None,
                                  failed_stage=None if report['ok'] else 'target')

    def observe(result):
        if result.endpoint not in results and not rate.awaiting_evidence(result.endpoint):
            interrupted[result.endpoint] = result.reason_code or 'INCOMPLETE'

    budgets = _check_budgets(config, workers, source_bytes=sum(map(_candidate_line_bytes, proxies)),
                             max_requests=args.max_requests or None, max_bytes=args.run_max_bytes or None,
                             deadline_s=args.deadline or None, max_stored_results=1)
    plan = chain.PipelineConfig(
        sources=(chain.SourceSpec(source_id='direct', fetch=source),),
        requests_per_item=_requests_per_item(config, len(proxies), budgets.max_requests),
        budgets=budgets, limits=chain.Limits(max_per_host=args.max_per_host,
                                            min_host_interval_s=args.min_host_interval),
        find=chain.FindPolicy(n=args.want, what=args.count_what),
        cancel_on_goal=args.cancel_on_goal,
        runners=chain.Runners(basic=measure), normalize=_already_canonical,
        run_cheap=False, run_expensive=False, on_result=None if passed_only else observe,
        on_want_reached=rate.want_reached)
    concurrency = EndpointConcurrency(minimum=1, maximum=budgets.worker_ceiling(),
                                      target_success=0.8, window=16, increase=2, decrease_factor=0.5)
    run = await chain.Pipeline(plan, concurrency=concurrency, control=rate.control).run()
    rate.settle_failures(remember)
    reason = rate.backoff.get('stop_reason', run.reason)
    pending_reason = reason if reason != 'items_exhausted' else 'INCOMPLETE'

    def ordered_items():
        # Completion order can differ from input order. Build pending
        # records only as they are printed, never for a filtered report.
        for proxy in proxies:
            if passed_only and not results:
                break
            item = results.pop(proxy, None)
            if item is not None:
                yield item
            elif not passed_only:
                code = interrupted.get(proxy) or pending_reason
                yield dict(proxy=proxy, state='pending', ok=None, errors=[code])

    if args.want and not run.find.satisfied and reason == 'items_exhausted':
        reason = 'want_short_' + args.count_what
    report = dict(state=run.state, stop_reason=reason, unique=len(proxies), checked=checked,
                time_to_first_pass_s=run.metrics.time_to_first_pass_s, time_to_n_s=run.metrics.time_to_n_s,
                passed=passed, failed=checked - passed, pending=len(proxies) - checked,
                blocked=blocked, http_responses=http_responses, outcomes=outcomes,
                requests=run.counters.requests, bytes=run.counters.bytes,
                peak_inflight=run.metrics.peak_inflight, peak_requests=run.resources.peak_requests,
                found=run.find.met if args.want else passed,
                requested=args.want, goal_met=run.find.satisfied if args.want else None,
                count_what=args.count_what if args.want else 'endpoint',
                items=ordered_items() if stream_items else list(ordered_items()))
    if passed_only:
        report['passed_only'] = True
    if rate.backoff:
        report.update(rate.backoff, state='partial')
    return report


def _print_direct_json(result):
    """Write one JSON document without materializing every pending row or the whole output string."""
    items = iter(result.pop('items'))
    encode = json.JSONEncoder(ensure_ascii=False).encode
    write = sys.stdout.write
    write(encode(result)[:-1] + ', "items": [')
    separator = ''
    while batch := list(islice(items, 256)):
        write(separator + encode(batch)[1:-1])
        separator = ', '
    write(']}\n')


def test_proxies(args):
    """Check user-supplied addresses, preserving first-seen order and storing nothing."""
    from . import pipeline as chain
    json_output = args.json or args.format == 'json'

    def invalid(code, ru, en=None):
        if json_output:
            print(json.dumps(dict(state='error', error=code, items=[])))
        print(tr(ru, en) if en else ru, file=sys.stderr)
        return 2

    addresses = {}
    bad = duplicates = 0
    # The ordered keys already contain every validated canonical URL.
    # Reserve the small parser cache for aliases such as bare host:port.
    normalizer = _local_normalizer(args.allow_private_endpoints, cache_canonical=False)
    try:
        for value in _direct_inputs(args):
            if value in addresses:
                duplicates += 1
                continue
            proxy = normalizer(value)
            if not proxy:
                bad += 1
            elif proxy in addresses:
                duplicates += 1
            else:
                addresses[proxy] = None
    except (OSError, ValueError) as exc:
        return invalid('INVALID_INPUT', cli_messages.explain(exc, 'input'))
    if bad:
        print(tr(f'Пропущено недопустимых адресов: {bad}', f'Invalid addresses skipped: {bad}'), file=sys.stderr)
    if not addresses:
        return invalid('NO_VALID_ADDRESSES', 'Укажите адреса прокси или файл через --input.',
                       'Supply proxy addresses or a list with --input.')
    if args.want and args.count_what == 'exit':
        return invalid('JUDGE_REQUIRED', 'Для подтверждения выходных IP используйте scan с --judge-url.',
                       'Use scan with --judge-url to confirm exit IPs.')
    stage = 'config'
    try:
        denylist = load_local_denylist(args.data, args.denylist_file)
        config = target_config(args, denylist=denylist)
        if denylist.error and config['reputation'].get('local_enabled', True):
            return invalid('DENYLIST_UNAVAILABLE', 'Проверьте --denylist-file, его формат и права чтения.',
                           'Check --denylist-file, its format and read permissions.')
        stage = 'test'
        result = asyncio.run(_direct_checks(addresses, config, args, denylist=denylist, stream_items=True))
    except (ValueError, OSError, chain.ValidationError, WorkbenchError, httpx.HTTPError, ExceptionGroup) as exc:
        return invalid('INVALID_CHECK', cli_messages.explain(exc, stage))
    result.update(invalid=bad, duplicates=duplicates)
    if json_output:
        _print_direct_json(result)
    else:
        from . import check_explanation

        known = check_explanation._known_codes()
        shown = set()

        def display_code(value):
            name = check_explanation._safe_code(value, known) or 'CHECK_FAILED'
            if len(shown) < 5 and name not in shown:
                info = diagnostics.explain_error(name)
                if info.known and info.code != 'UNKNOWN_FAILURE':
                    print(f'{name}. {info.action}', file=sys.stderr)
                shown.add(name)
            return name

        if result.get('target_status') or result.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE':
            print(_target_pause_message(result), file=sys.stderr)
        for row in result['items']:
            if getattr(args, 'passed_only', False):
                print(row['proxy'].partition('://')[2] if args.format == 'hostport' else row['proxy'])
                continue
            if row['state'] == 'pending':
                print(f"PENDING {row['proxy']}  {display_code(row['errors'][0])}")
                continue
            if row.get('local_rule'):
                print(f"BLOCKED {row['proxy']}  E_SCOPE_DENYLIST ({row['local_rule']})")
                continue
            latency = f"{row['latency_ms']:.0f} ms" if row['latency_ms'] is not None else '—'
            speed = f"; {row['mbps']} Mbit/s" if row['mbps'] else ''
            if (sample := row.get('speed')) and sample.get('partial'):
                speed = tr(f" · частично, {sample['bytes']} байт", f" · partial, {sample['bytes']} bytes")
                if sample.get('partial_mbps') is not None:
                    speed += f" · ~{sample['partial_mbps']} Mbit/s"
            errors = ', '.join(display_code(value) for value in row['errors'])
            reference = ''
            if state := row.get('reference_state'):
                reference = ' · ' + {
                    'matched': tr('совпадает с эталоном', 'matches reference'),
                    'changed': tr('отличается от эталона', 'differs from reference'),
                    'unverified': tr('сверка не подтверждена', 'reference unverified'),
                }[state]
            print(f"{'OK  ' if row['ok'] else 'FAIL'} {row['proxy']}  {row['successes']}/{row['requests']}  "
                  f"{latency}{speed}{reference}" + (f"  {errors}" if errors else ''))
    success = result['goal_met'] if args.want else result['passed'] == result['unique']
    return 0 if success else 1


#: Commands that talk to the modules through :class:`Workbench` instead of
#: driving a scan.  They run under the same data lock, on the same database.
MANAGEMENT_COMMANDS = ('import', 'source', 'api-key', 'pool', 'schedule', 'profile',
                       'preset', 'backup', 'geo', 'diagnose')


def bench_chain(args):
    """Measure the chain on its own fixture and print what it measured.

    This is the only place a user can see the chain's own numbers, and it is a
    local synthetic run: documentation addresses, a stub measurement, no socket
    and no DNS.  The notice travels with every number, because a throughput
    figure without it reads as a claim about live public proxies.
    """
    from . import pipeline as chain
    try:
        report = chain.benchmark(items=max(1, int(args.bench_items)), find_n=max(0, int(args.bench_n)),
                                 what=args.count_what).to_public()
    except chain.PipelineError as exc:
        print(tr(f'Ошибка замера: {exc}', f'Benchmark failed: {exc}'), file=sys.stderr)
        return 2
    emit(args, report)
    if not args.json:
        print(tr(f'Фикстура {report["fixture"]} (digest {report["digest"]}), адресов {report["items"]}, '
                 f'состояние {report["state"]}, {report["measured"]} измерений, '
                 f'{report["items_per_s"]:.1f} в секунду, первый результат {report["time_to_first_s"]:.3f} с, '
                 f'до N {report["time_to_n_s"] if report["time_to_n_s"] is not None else "—"} с.',
                 f'Fixture {report["fixture"]} (digest {report["digest"]}), {report["items"]} addresses, '
                 f'state {report["state"]}, {report["measured"]} measured, {report["items_per_s"]:.1f}/s, '
                 f'first result {report["time_to_first_s"]:.3f}s, '
                 f'to N {report["time_to_n_s"] if report["time_to_n_s"] is not None else "—"}s.'), flush=True)
        print(report['notice'], file=sys.stderr)
    return 0


def management_command(args):
    """Run one management command and return the process exit code.

    Every branch here is the *user path* to a module: an import, a source, a
    key, a pool, a schedule, a profile, a preset, a backup, the country
    database.  They are grouped here so a command that has no route in the API
    and no button in the GUI still has one honest way in.
    """
    from . import apikeys
    action = (args.items or [''])[0]
    source_check = args.command == 'source' and action == 'check'
    try:
        with Workbench(args.data) as workbench:
            handler = {
                'import': _cmd_import, 'source': _cmd_source, 'api-key': _cmd_api_key,
                'pool': _cmd_pool, 'schedule': _cmd_schedule, 'profile': _cmd_profile,
                'preset': _cmd_preset, 'backup': _cmd_backup, 'geo': _cmd_geo,
                'diagnose': _cmd_diagnose,
            }[args.command]
            return handler(workbench, args, action)
    except WorkbenchError as exc:
        if args.command == 'import' or source_check:
            _cli_failure(exc, 'source check' if source_check else 'import')
            _print_code(exc.code)
            return 2
        print(tr(f'Ошибка: {exc}', f'Error: {exc}'), file=sys.stderr)
        _print_code(exc.code)
        return 2
    except apikeys.ApiKeyError as exc:
        print(tr(f'Ошибка ключа: {exc}', f'Key error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2
    except (schema.DbError, scheduler_error(), secrets_error()) as exc:
        if args.command == 'import' or source_check:
            _cli_failure(exc, 'storage')
        else:
            print(tr(f'Ошибка базы данных: {exc}', f'Database error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2
    except importer_error() as exc:
        # Every refusal of the importer is a subclass of ``ImportProblem``, and
        # each one names its own ``E_*`` code.  Enumerating a
        # few of them here is how a ``ImportPartialBlocked`` or a
        # ``ImportBusy`` escaped as a traceback instead of a message.
        _cli_failure(exc, 'import')
        _print_code(getattr(exc, 'code', None))
        return 2
    except profiles_error() as exc:
        print(tr(f'Ошибка профиля: {exc}', f'Profile error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2
    except pools_error() as exc:
        print(tr(f'Ошибка пула: {exc}', f'Pool error: {exc}'), file=sys.stderr)
        _print_code(getattr(exc, 'code', None))
        return 2


def _print_code(code):
    """Print the stable ``E_*`` code of a refusal under its message.

    The code is machine-readable and the sentence is localizable, so a script
    can branch on the first line and a person reads the second.
    """
    if isinstance(code, str) and code:
        print(code, file=sys.stderr)


def scheduler_error():
    from . import scheduler
    return scheduler.ScheduleError


def secrets_error():
    from . import secrets as secretstore
    return secretstore.SecretError


def importer_error():
    from . import importer
    return importer.ImportProblem


def profiles_error():
    from . import profiles
    return profiles.ProfileError


def pools_error():
    from . import pools
    return pools.PoolError


def emit(args, value, text=None):
    """Print a management result as JSON or as a human line."""
    if args.json or text is None:
        print(json.dumps(value, ensure_ascii=False, indent=1, default=str))
    else:
        print(text)
    return 0


def _resolve_collection(workbench, name, create=False):
    """A collection by id or by name; the public base when nothing was asked.

    With ``create`` a name that does not exist yet becomes a *private*
    collection, created empty.  It stays empty on purpose: the public base is
    not copied into it, because a personal list that silently starts as the
    public list is defect 11.
    """
    return _cli_collection_id(workbench.conn, name, create=create)


def _cli_collection_id(conn, name, *, create=False):
    if not name:
        return ensure_public_collection(conn)
    # Exact IDs take precedence over a display name, including for archived IDs.
    row = conn.execute('SELECT id, archived_at FROM collections WHERE id=?', (name,)).fetchone()
    if row is not None:
        if row[1] is not None:
            raise _PublicRefusal(tr('Коллекция в архиве. Выберите действующую через --collection.',
                                    'The collection is archived. Select an active one with --collection.'))
        return row[0]
    matches = conn.execute('SELECT id FROM collections WHERE name=? AND archived_at IS NULL LIMIT 2',
                           (name,)).fetchall()
    if len(matches) > 1:
        raise _PublicRefusal(tr('Найдено несколько коллекций. Укажите ID в --collection.',
                                'Ambiguous collection name. Use its ID with --collection.'))
    if matches:
        return matches[0][0]
    if not create:
        raise _PublicRefusal(tr('Коллекция не найдена. Проверьте --collection и --data.',
                                'Collection not found. Check --collection and --data.'))
    from . import importer
    return importer.create_collection(conn, name, kind='private')


def _import_policy(args):
    """The endpoint policy of an import, from the command line.

    The public base takes globally routable addresses only.  A private
    collection may name a hostname or a private address, but only because the
    user said so with ``--allow-private-endpoints`` -- an explicit, recorded
    choice rather than a form that accepts what the collector later drops.
   Credentials are refused either way: the importer refuses
    them structurally, and no flag turns that off.
    """
    from . import importer
    if not getattr(args, 'allow_private_endpoints', False):
        return importer.DEFAULT_POLICY
    return importer.EndpointPolicy(public_only=False)


def _cmd_import(workbench, args, action):
    """``import preview|commit|list`` -- the transactional importer."""
    if action == 'list':
        rows = workbench.conn.execute(
            'SELECT id, collection_id, state, revision, created_at FROM import_batch '
            'ORDER BY created_at DESC LIMIT ?', (args.limit or 20,)).fetchall()
        return emit(args, [dict(row) for row in rows],
                    '\n'.join(f"{row['id']} {row['state']} {row['collection_id']} rev={row['revision']}"
                              for row in rows) or tr('Импортов пока нет.', 'no imports yet'))
    if not args.input:
        raise _PublicRefusal(tr('Укажите файл через --input.', 'Supply a file with --input.'))
    path = Path(args.input[0])
    if not path.is_file():
        raise _PublicRefusal(tr('Файл не найден. Проверьте --input и права чтения.',
                                'File not found. Check --input and read permissions.'))
    # ``--collection NAME`` is how a user names their own list, so a name that
    # does not exist yet becomes an empty private collection instead of a
    # refusal that leaves them with no CLI way to start one.
    policy = _import_policy(args)
    collection_id = _resolve_collection(workbench, args.collection,
                                        create=bool(args.collection) and not policy.public_only)
    fmt = args.import_format or None
    if fmt in ('clash', 'singbox'):
        # A proxy-client document is parsed by the subscription adapter, and
        # its endpoints go into the same membership table as a flat list.
        document = path.read_text(encoding='utf-8', errors='strict')
        result = workbench.import_client_config(document, fmt)
        added = workbench.add_members(collection_id, [item.endpoint for item in result.endpoints])
        return emit(args, {'outcome': result.outcome, 'collection_id': collection_id,
                           'added': added, 'rejected': [str(item) for item in result.rejected],
                           'ignored': list(result.ignored)},
                    tr(f'Формат {fmt}: принято {added}, отклонено {len(result.rejected)}; коллекция {collection_id}',
                       f'format {fmt}: {added} accepted, {len(result.rejected)} rejected; collection {collection_id}'))
    source = workbench.import_source(path)
    plan = workbench.import_preview(source, collection_id, mode=args.merge, fmt=fmt, policy=policy)
    if action == 'preview':
        return emit(args, plan.to_dict(),
                    tr(f'Предпросмотр: принято {len(plan.valid)}, дубликатов {len(plan.duplicates)}, '
                       f'отклонено {len(plan.rejected)}; ничего не записано',
                       f'preview: {len(plan.valid)} valid, {len(plan.duplicates)} duplicates, '
                       f'{len(plan.rejected)} rejected; nothing was written'))
    if plan.needs_mapping:
        raise WorkbenchError(tr('Файл требует сопоставления колонок; сначала preview.',
                                'the file needs a column mapping; run preview first'),
                             'E_VALIDATION_SCHEMA')
    report = workbench.import_commit(plan, allow_partial=args.allow_partial,
                                     busy=_busy_collection(workbench, collection_id))
    return emit(args, report.to_dict(),
                tr(f'Импорт {report.state}: добавлено {report.counts.get("added", 0)}, '
                   f'удалено {report.counts.get("removed", 0)}; коллекция {collection_id}',
                   f'import {report.state}: {report.counts.get("added", 0)} added, '
                   f'{report.counts.get("removed", 0)} removed; collection {collection_id}'))


def _busy_collection(workbench, collection_id):
    """Why a collection cannot take new members right now, or ``None``."""
    store = workbench.jobs()
    running = [job for job in store.jobs()
               if job.state in ('queued', 'running', 'paused')
               and getattr(job.scope, 'collection_id', '') == collection_id]
    if not running:
        return None
    return f'collection {collection_id} is being checked by job {running[0].id}'


#: Everything ``source`` can do.  The catalog half, the redaction half
#: and the comparison half answer different questions about the
#: same objects, so they share one command instead of two that disagree about
#: what a source is.
SOURCE_SUBCOMMANDS = ('list', 'show', 'sets', 'set', 'enable', 'disable', 'add', 'remove',
                      'check', 'update', 'recover', 'status', 'exclude-scope',
                      'health', 'redact', 'compare')


def _source_flag(args, *names, default=None):
    for name in names:
        value = getattr(args, name, None)
        if value:
            return value
    return default


def _source_text(args, index=1):
    items = list(getattr(args, 'items', None) or ())
    if len(items) > index:
        return items[index]
    text = list(getattr(args, 'text', None) or ())
    return text[0] if text else None


def _cmd_source(workbench, args, action):
    if getattr(args, 'format', 'txt') == 'hostport':
        raise WorkbenchError(tr('source: формат вывода txt или json.',
                                'source: output format must be txt or json.'), 'E_VALIDATION_FIELD')
    if getattr(args, 'format', None) == 'json':
        args.json = True
    try:
        return _source_command(workbench, args, action or 'list')
    except (ValueError, OSError) as exc:
        raise WorkbenchError(str(exc), 'E_VALIDATION_FIELD') from None


def _source_command(workbench, args, action):
    """``source <subcommand>`` -- the source catalog and the subscriptions.

    The catalog half reads and writes the *selection* (``source_catalog``), the
    runtime half reports what the last collection actually did
    (``source_management`` over the tables ``collect`` wrote), and the
    redaction half is F27's.  All three are the same object seen from
    different sides, so they live behind one command.
    """
    from . import source_catalog, source_management, sourcedesk
    if action not in SOURCE_SUBCOMMANDS:
        raise WorkbenchError(tr(f'Неизвестное действие source: {action}. Возможны: '
                                + ', '.join(SOURCE_SUBCOMMANDS),
                                f'unknown source action: {action}. Available: '
                                + ', '.join(SOURCE_SUBCOMMANDS)), 'E_VALIDATION_FIELD')
    data = workbench.data
    catalog = sources_catalog(data)
    settings = source_catalog_for(data)

    if action == 'redact':
        # ``--text`` is the option form because argparse keeps a positional run
        # only while the options do not interrupt it; both forms are accepted.
        values = list(args.text) + list(args.items[1:])
        redacted = [sourcedesk.redact_url(value) for value in values if value]
        leaks = sourcedesk.find_secret_leaks(redacted, values) if redacted else []
        return emit(args, {'redacted': redacted, 'leaks': list(leaks)},
                    '\n'.join(redacted) or tr('Нечего редактировать.', 'nothing to redact'))

    if action == 'list':
        query = source_management.parse_query(args.query or '')
        for field in ('set', 'category', 'protocol', 'format', 'access', 'state'):
            value = getattr(args, 'source_' + ('format_filter' if field == 'format' else field), '')
            if value:
                query[field] = value
        if getattr(args, 'source_query', ''):
            query['q'] = args.source_query
        limit = getattr(args, 'source_limit', None)
        if limit is not None or args.limit:
            query['limit'] = limit if limit is not None else args.limit
        if getattr(args, 'source_offset', 0):
            query['offset'] = args.source_offset
        view = source_selection_view(data, catalog, query=query,
                                     db=workbench.conn, now=workbench.clock())
        rows = view.get('sources') or []
        view = dict(view, shown=len(rows))
        emit(args, view, '\n'.join(
            f"{item['id']:<12} {item.get('support', '?'):<14} {item.get('state', '?'):<14}"
            f" {item.get('name', '')}"
            + (tr(' — не список прокси-адресов', ' — not a list of proxy addresses')
               if item.get('not_proxy_source') else '') for item in rows)
            or tr('Каталог пуст.', 'the catalog is empty'))
        return 0 if rows else 1

    if action == 'show':
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source show ИД', 'name a source: source show ID'))
        detail = source_management.detail_view(catalog, settings, source_id,
                                               runtime=source_management.runtime_snapshot(
                                                   workbench.conn, now=workbench.clock(),
                                                   source_ids=[source_id]),
                                               db=workbench.conn, now=workbench.clock())
        if detail is None:
            raise WorkbenchError(tr(f'Источник не найден: {source_id}', f'source not found: {source_id}'),
                                 'E_STATE_NOT_FOUND')
        summary = '\n'.join(f"{key}: {_as_json(detail.get(key))}"
                            for key in ('id', 'name', 'support', 'dataset_group', 'access',
                                        'format', 'state', 'runtime')
                            if detail.get(key) is not None)
        summary += '\n' + tr('прокси проверены: нет', 'proxies verified: no')
        summary += '\n' + '\n'.join(f'{key}: {value.get("state", "not_run")}'
                                     for key, value in detail.get('evidence', {}).items())
        summary += '\n' + tr('первоисточник условий: ', 'terms: ') + (detail.get('terms_url') or '—')
        return emit(args, detail, summary)

    if action == 'sets':
        settings = source_catalog.migrate_settings(settings, catalog)
        sets = source_management.sets_view(catalog, settings)
        return emit(args, sets, '\n'.join(
            f"{item['id']:<16} {item['members']:>4} {item.get('name', '')}" for item in sets))

    if action in ('set', 'enable', 'disable', 'add', 'remove'):
        settings = source_catalog.migrate_settings(settings, catalog)
        changed = {}
        if action == 'set':
            set_id = _source_flag(args, 'set_id', 'name') or _source_text(args)
            if not set_id:
                raise WorkbenchError(tr('Укажите набор: source set ИМЯ',
                                        'name a set: source set NAME'), 'E_VALIDATION_FIELD')
            try:
                changed = source_management.apply_set(settings, set_id, catalog)
            except ValueError as exc:
                raise WorkbenchError(str(exc), 'E_VALIDATION_FIELD') from None
        elif action in ('enable', 'disable'):
            ids = _source_ids_argument(args)
            if not ids:
                raise WorkbenchError(tr('Укажите источник: source enable|disable ИД',
                                        'name sources: source enable|disable ID'), 'E_VALIDATION_FIELD')
            selection = settings.get('source_selection') or {}
            for source_id in ids:
                if source_catalog.source_by_id(catalog, source_id, selection.get('custom_sources')) is None \
                        and source_id not in selection.get('selected_ids', []):
                    raise WorkbenchError(tr(f'Источник не найден: {source_id}',
                                            f'source not found: {source_id}'), 'E_STATE_NOT_FOUND')
            changed = source_management.set_downloads(settings, ids, action == 'disable', catalog)
        elif action == 'add':
            url = _source_flag(args, 'source_url', 'url') or _source_text(args)
            if not url:
                raise WorkbenchError(tr('Укажите URL: source add URL', 'give a URL: source add URL'),
                                     'E_VALIDATION_FIELD')
            try:
                custom = source_catalog.custom_source(
                    url, getattr(args, 'source_format', 'http'),
                    allow_unsafe=bool(getattr(args, 'allow_private_sources', False)))
                custom['name'] = _source_flag(args, 'source_name', 'name') or custom['name']
                selection = settings.setdefault('source_selection', {})
                own = {item['id']: item for item in selection.get('custom_sources', [])}
                own[custom['id']] = source_catalog.normalize_custom(custom)
                selection['custom_sources'] = list(own.values())
                selection.setdefault('selected_ids', []).append(custom['id'])
                changed = source_management.select_ids(settings, [custom['id']], catalog)
            except ValueError as exc:
                raise WorkbenchError(str(exc), 'E_VALIDATION_FIELD') from None
        else:
            ids = _source_ids_argument(args)
            if not ids:
                raise WorkbenchError(tr('Укажите источник: source remove ИД',
                                        'name sources: source remove ID'), 'E_VALIDATION_FIELD')
            changed = source_management.remove_sources(settings, ids, catalog)
        changed = write_source_settings(data, changed)
        selection = changed.get('source_selection', {}) if isinstance(changed, dict) else {}
        detail = {
            'set': tr('Набор применён. Новые источники автоматически не добавляются.',
                      'Set applied. Nothing was added implicitly.'),
            'enable': tr('Загрузка включена.', 'Download enabled.'),
            'disable': tr('Загрузка выключена.', 'Download disabled.'),
            'add': tr('Источник добавлен.', 'Source added.'),
            'remove': tr('Удалён из набора.', 'Removed from the set.'),
        }[action]
        payload = {'selected': list(selection.get('selected_ids', ())),
                           'disabled': list(selection.get('download_disabled_ids', ())),
                           'custom': [item.get('id') for item in selection.get('custom_sources', ())]}
        if action == 'add':
            payload.update(id=custom['id'], adapter=custom['adapter']['kind'], added=True)
        return emit(args, payload, detail + '\n' +
                    tr(f'Выбрано {len(selection.get("selected_ids", ()))} источников, '
                       f'выключено {len(selection.get("download_disabled_ids", ()))}',
                       f'{len(selection.get("selected_ids", ()))} sources selected, '
                       f'{len(selection.get("download_disabled_ids", ()))} disabled'))

    if action == 'check':
        source_id = _source_flag(args, 'id', 'name', 'source_url') or _source_text(args)
        if not source_id:
            raise _PublicRefusal(tr('Укажите источник через source check ИД.', 'Supply a source with source check ID.'),
                                 'E_VALIDATION_FIELD')
        if '://' in source_id:
            descriptor = source_catalog.custom_source(
                source_id, getattr(args, 'source_format', 'http'),
                allow_unsafe=bool(getattr(args, 'allow_private_sources', False)))
            source_id, record = descriptor['id'], descriptor['record']
        else:
            selection = settings.get('source_selection') or {}
            record = source_catalog.source_by_id(catalog, source_id, selection.get('custom_sources'))
            if record and not record.get('endpoints'):
                record = source_catalog._custom_plan(source_id, record, [])
            spec = (selection.get('specs') or {}).get(source_id)
            if record and spec:
                record = source_catalog._plan_with_spec(source_id, record, spec) or record
        if record is None:
            raise _PublicRefusal(tr('Источник не найден. Уточните ID через source list.',
                                    'Source not found. Check the ID with source list.'),
                                 'E_STATE_NOT_FOUND')
        if not source_catalog.collectable_source(record):
            emit(args, {'source_id': source_id, 'collectable': False, 'proxies_checked': 0},
                 tr('Это не список прокси-адресов, доступный сборщику.',
                    'This is not a list of proxy addresses available to the collector.'))
            return 1
        report = asyncio.run(preview_collect(
            workbench.conn, [record], timeout=8,
            allow_private_sources=bool(getattr(args, 'allow_private_sources', False)),
            max_source_candidates=PREVIEW_CHECK_CANDIDATES))
        view = source_management.preview_view(report, source_id, record.get('name'))
        reason = ''
        if view.get('error'):
            name, hint = cli_messages.source_failure(view['error'])
            reason = f'\n{name}. {hint}'
        reasons = ', '.join(f'{key}={value}' for key, value in view['reject_reasons'].items())
        emit(args, view, tr(
            f'Распознано {view["recognized"]}, принято {view["accepted"]}, отклонено {view["rejected"]}; '
            'прокси не проверялись.',
            f'recognized {view["recognized"]}, accepted {view["accepted"]}, rejected {view["rejected"]}; '
            'no proxy was checked.') + (f'\n{reasons}' if reasons else '')
            + reason)
        return 0 if view['accepted'] else 1

    if action == 'update':
        incoming = Path(args.path or _source_text(args)) if args.path or _source_text(args) else None
        if incoming is None:
            raise WorkbenchError(tr('Укажите файл каталога: source update ФАЙЛ',
                                    'give a catalog file: source update FILE'), 'E_VALIDATION_FIELD')
        body = incoming.read_bytes()
        accepted = source_catalog.decode_catalog_bytes(body, current=catalog)
        verdict = source_catalog.catalog_diff(catalog, accepted)
        verdict.update(accepted=True, revision=accepted['revision'])
        target = Path(data) / 'source-catalog.json'
        atomic(target, json.dumps(accepted, ensure_ascii=False, indent=2) + '\n')
        return emit(args, dict(verdict, path=str(target)),
                    tr(f'Каталог обновлён: ревизия {verdict.get("revision", "?")}',
                       f'catalog updated: revision {verdict.get("revision", "?")}'))

    if action == 'recover':
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source recover ИД',
                                    'name a source: source recover ID'), 'E_VALIDATION_FIELD')
        selection = settings.get('source_selection') or {}
        record = source_catalog.source_by_id(catalog, source_id, selection.get('custom_sources'))
        if record is None:
            return emit(args, {'source_id': source_id, 'known': False, 'recovered': False, 'cleared': 0,
                               'reason': 'источник не в каталоге или недоступен для сбора'},
                        tr(f'Восстанавливать нечего: {source_id}', f'nothing to recover: {source_id}'))
        keys = {source_id, *(source_key(spec) for spec in record.get('legacy_specs', []))}
        if record.get('url'):
            keys.add(source_key(record['url']))
            keys.add(source_key(source_catalog.custom_spec(record['url'], record.get('adapter'))))
        marks = ','.join('?' for _ in keys)
        cleared = workbench.conn.execute(
            'UPDATE source_state SET consecutive_failures=0, backoff_until=NULL,'
            ' quarantine_until=NULL, retry_after=NULL, last_error=NULL'
            f' WHERE source_id IN ({marks}) AND (consecutive_failures>0 OR backoff_until IS NOT NULL'
            ' OR quarantine_until IS NOT NULL OR retry_after IS NOT NULL OR last_error IS NOT NULL)',
            tuple(keys)).rowcount
        workbench.conn.commit()
        return emit(args, {'source_id': source_id, 'known': True, 'recovered': True, 'cleared': cleared},
                    tr(f'Карантин снят: {source_id}', f'quarantine cleared: {source_id}'))

    if action == 'status':
        from . import source_management as sm
        snapshot = sm.runtime_snapshot(workbench.conn, now=workbench.clock())
        try:
            sm.attach_contributions(snapshot, workbench.conn,
                                    [key for key in snapshot if key])
        except Exception:  # noqa: BLE001 - contributions are a nicety, not the state
            pass
        rows = [{'source_id': key, **_as_json(value)} for key, value in sorted(snapshot.items())]
        return emit(args, {'sources': rows, 'count': len(rows)},
                    '\n'.join(f"{item['source_id']}: {_as_json(item.get('http_state'))} "
                              f"принято {item.get('accepted', 0)}" for item in rows)
                    or tr('Источники ещё не собирались.', 'no sources collected yet'))

    if action == 'exclude-scope':
        from . import db as store
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source exclude-scope ИД',
                                    'name a source: source exclude-scope ID'), 'E_VALIDATION_FIELD')
        include_shared = bool(_source_flag(args, 'shared', default=False))
        candidates = source_management.source_addresses(
            workbench.conn, source_id, exclusive=not include_shared)
        rows = store.scope_exclusions(workbench.conn, now=workbench.clock())
        already = {item['proxy'] for item in rows}
        added = 0
        for value in candidates:
            if value in already:
                continue
            store.add_scope_exclusion(workbench.conn, value, source_id=source_id,
                                      now=workbench.clock(),
                                      reason='source_scope', shared=include_shared)
            added += 1
        workbench.conn.commit()
        return emit(args, {'source_id': source_id, 'delivered': len(candidates),
                           'excluded': added, 'already_excluded': len(candidates) - added,
                           'shared': include_shared},
                    tr(f'Исключено {added} адресов источника {source_id}',
                       f'excluded {added} addresses of source {source_id}'))

    if action == 'health':
        source_id = _source_flag(args, 'id', 'name') or _source_text(args)
        if not source_id:
            raise WorkbenchError(tr('Укажите источник: source health ИД', 'name a source: source health ID'))
        rows = workbench.conn.execute(
            'SELECT count(*) FROM candidate_seen WHERE source=?', (source_id,)).fetchone()[0]
        state = sourcedesk.FeedState(source_id=source_id, collection_id=ensure_public_collection(workbench.conn),
                                     active=(), last_attempt_at=rows and workbench.clock() or None)
        diagnostics = sourcedesk.feed_diagnostics(state, now=workbench.clock())
        return emit(args, [{'code': item.code, 'detail': item.detail} for item in diagnostics],
                    '\n'.join(f"{item.code}: {item.detail}" for item in diagnostics)
                    or tr('Диагностик нет.', 'no diagnostics'))

    if action == 'compare':
        return _cmd_source_compare(workbench, args)
    raise WorkbenchError(tr(f'Неизвестное действие source: {action}',
                            f'unknown source action: {action}'), 'E_VALIDATION_FIELD')


def _source_comparison_args(args):
    """The comparison knobs, validated once, in the shape every surface uses."""
    cohort_spec = {}
    for name, kind in (('since', 'number'), ('until', 'number'), ('profile_revision', 'int'),
                       ('min_success', 'number')):
        value = getattr(args, name, None)
        if value in (None, ''):
            continue
        try:
            field = {'since': 'start', 'until': 'end'}.get(name, name)
            cohort_spec[field] = float(value) if kind == 'number' else int(value)
        except (TypeError, ValueError):
            raise WorkbenchError(tr(f'Неверное значение {name}: {value!r}',
                                    f'invalid {name}: {value!r}'), 'E_VALIDATION_FIELD') from None
    criterion = {}
    for name, kind in (('family_jaccard', 'number'), ('sample_floor', 'int')):
        value = getattr(args, name, None)
        if value in (None, ''):
            continue
        try:
            criterion[name] = float(value) if kind == 'number' else int(value)
        except (TypeError, ValueError):
            raise WorkbenchError(tr(f'Неверное значение {name}: {value!r}',
                                    f'invalid {name}: {value!r}'), 'E_VALIDATION_FIELD') from None
    return cohort_spec, criterion


def _source_comparison_windows(args):
    """``--cohorts "s:e,s:e"`` as a list of ``(start, end)`` pairs."""
    raw = _source_flag(args, 'cohorts') or ''
    spans = []
    for chunk in str(raw).replace(';', ',').split(','):
        text = chunk.strip()
        if not text:
            continue
        low, sep, high = text.partition(':')
        if not sep:
            raise WorkbenchError(
                tr(f'Окно {text!r} должно быть парой start:end (unix seconds).',
                   f'window {text!r} must be a start:end pair (unix seconds).'),
                'E_VALIDATION_FIELD')
        try:
            spans.append((float(low), float(high)))
        except ValueError:
            raise WorkbenchError(tr(f'Окно {text!r}: границы должны быть числами.',
                                    f'window {text!r}: both bounds must be numbers.'),
                                 'E_VALIDATION_FIELD') from None
    if len(spans) < 2:
        raise WorkbenchError(
            tr('Для сравнения когорт нужно минимум два окна: --cohorts start:end,start:end',
               'comparing cohorts needs at least two windows: --cohorts start:end,start:end'),
            'E_VALIDATION_FIELD')
    return spans


def _cmd_source_compare(workbench, args):
    """``source compare`` -- F21, the comparison a user can actually run.

    Three questions, one command, because they are three readings of the same
    rows: how do these publishers compare inside one window, do my two
    suppliers look the same under identical terms, and what happened across
    the windows in between.  Every one of them prints the overlap, the unique
    contribution and the named biases next to the pass rate, so the copy case
    the research found is visible instead of averaged away.
    """
    from . import sourcedesk
    cohort_spec, criterion = _source_comparison_args(args)
    profile_id = _source_flag(args, 'profile_id', default='') or ''
    collection_id = _source_flag(args, 'collection', 'collection_id', default='') or ''

    if _source_flag(args, 'suppliers'):
        pair = _source_ids_argument(args)
        if len(pair) != 2:
            raise WorkbenchError(
                tr('Сравнение поставщиков — это ровно два источника: '
                   'source compare --suppliers "ИД1,ИД2"',
                   'a supplier comparison is exactly two sources: '
                   'source compare --suppliers "ID1,ID2"'), 'E_VALIDATION_FIELD')
        cohort = workbench.source_cohort(pair, profile_id=profile_id, collection_id=collection_id,
                                         label='suppliers', **cohort_spec)
        report = workbench.source_supplier_comparison(pair[0], pair[1], cohort=cohort, **criterion)
        return emit(args, report.as_dict(), _supplier_text(report.as_dict()))

    if getattr(args, 'cohorts', None):
        sources = _source_ids_argument(args)
        if not sources:
            raise WorkbenchError(
                tr('Укажите источники: source compare --cohorts ... ИД1 ИД2',
                   'name the sources: source compare --cohorts ... ID1 ID2'),
                'E_VALIDATION_FIELD')
        cohorts = tuple(
            workbench.source_cohort(sources, profile_id=profile_id,
                                    collection_id=collection_id,
                                    label=f'window-{index + 1}', start=low, end=high)
            for index, (low, high) in enumerate(_source_comparison_windows(args)))
        body = workbench.source_cohort_comparison(sources, cohorts, **criterion)
        return emit(args, body, _cohorts_text(body))

    sources = _source_ids_argument(args)
    if not sources:
        raise WorkbenchError(
            tr('Укажите источники: source compare ИД1 ИД2',
               'name the sources: source compare ID1 ID2'), 'E_VALIDATION_FIELD')
    if collection_id:
        collection_id = _cli_collection_id(workbench.conn, collection_id)
    cohort = workbench.source_cohort(sources, profile_id=profile_id, collection_id=collection_id,
                                     label='window-1', **cohort_spec)
    windows = max(0, int(getattr(args, 'survival_windows', 0) or 0))
    with_survival = bool(getattr(args, 'survival', False)) or bool(windows)
    # The curve is requested here rather than through ``compare_sources`` so the
    # number of windows is the user's; ``compare_sources`` would always split
    # into three, which is a detail of its default, not of the question.
    report = workbench.source_comparison(sources, cohort=cohort, **criterion)
    body = report.as_dict()
    floor = criterion.get('sample_floor', sourcedesk.SAMPLE_FLOOR)
    if profile_id:
        selected = collection_id or schema.PUBLIC_COLLECTION_ID
        body['efficiency_collection'] = selected
        body['sample_floor'] = max(1, floor)
        body['efficiency'] = sourcedesk.source_efficiency(
            workbench.conn, sources, collection_id=selected, profile_id=profile_id,
            profile_revision=cohort.profile_revision, min_success=cohort.min_success, sample_floor=floor)
        if with_survival:
            from dataclasses import replace
            body['survival_minutes'] = sourcedesk.survival_at_minutes(
                workbench.conn, sources=sources, cohort=replace(cohort, collection_id=selected), sample_floor=floor)
    else:
        body['warnings'].append(tr('Для оценки загрузок и выживаемости по минутам укажите --profile-id.',
                                   'Set --profile-id for download efficiency and survival by minute.'))
    if with_survival:
        body['survival'] = [step.as_dict() for step in sourcedesk.survival_across_windows(
            workbench.conn, sources=tuple(sorted(sources)),
            profile_id=cohort.profile_id, profile_revision=cohort.profile_revision,
            collection_id=cohort.collection_id, min_success=cohort.min_success,
            start=cohort.start, end=cohort.end, count=max(2, windows or 3))]
    return emit(args, body, _comparison_text(body))


def _percent(value):
    return '—' if value is None else f'{value * 100:.1f}%'


def _comparison_text(body):
    """One screen a person reads: the rate, then everything that qualifies it."""
    cohort = body.get('cohort') or {}
    lines = [f'Окно {cohort.get("start", 0):.0f}..{cohort.get("end", 0):.0f}, '
             f'профиль {cohort.get("profile_id") or "—"}/r{cohort.get("profile_revision", 1)}, '
             f'порог {_percent(cohort.get("min_success"))}']
    for note in body.get('warnings') or ():
        lines.append(f'! {note}')
    for row in body.get('rows') or ():
        lines.append(
            f'{row["source_id"]:<14} {row.get("status", "?"):<13} отдал {row.get("offered", 0):>6}  '
            f'измерено {row.get("measured", 0):>6}  прошло {row.get("passed", 0):>6}  '
            f'неизвестно {row.get("unknown", 0):>6}  пригодно {row.get("admitted", 0):>5}  '
            f'доля {_percent(row.get("reliability")):>6}  '
            f'[{_percent(row.get("reliability_low"))}, {_percent(row.get("reliability_high"))}]  '
            f'своих {row.get("unique_offered", 0):>6} (пригодных {row.get("unique_admitted", 0):>5})  '
            f'семейство {row.get("family_id") or "—"}')
        for note in row.get('notes') or ():
            lines.append(f'    · {note}')
    for family in body.get('families') or ():
        if len(family.get('members') or ()) > 1:
            lines.append(f'семейство {family["family_id"]}: '
                         f'{" ".join(family["members"])} — адресов {family.get("endpoints", 0)}, '
                         f'своих {family.get("unique_endpoints", 0)}'
                         + (' (наборы идентичны)' if family.get('identical_group') else ''))
    for pair in body.get('overlaps') or ():
        lines.append(f'пересечение {pair["left"]} / {pair["right"]}: общих {pair.get("shared", 0)}, '
                     f'jaccard {_percent(pair.get("jaccard"))}, '
                     f'только в первом {pair.get("left_only", 0)}, '
                     f'только во втором {pair.get("right_only", 0)}'
                     + (' — ОДИНАКОВЫЕ НАБОРЫ' if pair.get('identical') else ''))
    for cost, row in zip(body.get('cost') or (), body.get('rows') or ()):
        lines.append(f'цена пригодного {row["source_id"]}: секунд {cost.get("seconds")}, '
                     f'байт {cost.get("bytes")}, попыток {cost.get("attempts")}'
                     + (f' — {cost["reason"]}' if cost.get('reason') else ''))
    if body.get('efficiency'):
        lines.append(f'Сейчас в коллекции {body["efficiency_collection"]}, минимум измерений {body["sample_floor"]}')
        for row in body['efficiency']:
            rate = row['per_second']
            value = f'{rate:.3g}/с' if rate is not None else 'нет оценки'
            duration = row['download_seconds']
            elapsed = f'{duration:.3g} с' if duration is not None else 'нет свежей загрузки'
            lines.append(f'{row["source_id"]}  загрузка {elapsed}, проверено {row["measured"]}, '
                         f'уникальных пригодных {row["unique_admitted"]}, {value}')
    for step in body.get('survival_minutes') or ():
        value = _percent(step['rate']) if step['rate'] is not None else 'нет оценки'
        lines.append(f'Через {step["minutes"]} мин (проверка в течение минуты) выжило '
                     f'{step["alive"]} из {step["sample_size"]}, {value}, без проверки {step["censored"]}')
    for step in body.get('survival') or ():
        lines.append(f'окно {step["index"] + 1} [{step["start"]:.0f}..{step["end"]:.0f}]: '
                     f'вошло {step["entered"]}, выжило {step["alive"]}, умерло {step["dead"]}, '
                     f'не проверено {step["censored"]}, доля {_percent(step.get("rate"))}')
    for note in body.get('biases') or ():
        lines.append(f'СМЕЩЕНИЕ {note["code"]}: {note["detail"]}')
    return '\n'.join(lines)


def _supplier_text(body):
    lines = [f'Поставщики {body["left"]["source_id"]} / {body["right"]["source_id"]}: '
             f'одинаковые условия: {"да" if body.get("equal_terms") else "нет"}']
    lines.extend(_comparison_text(body.get('comparison') or {}).splitlines()[1:])
    overlap = body.get('overlap')
    if overlap is not None:
        lines.append(f'пересечение: общих {overlap.get("shared", 0)}, '
                     f'jaccard {_percent(overlap.get("jaccard"))}'
                     + (' — ОДИНАКОВЫЕ НАБОРЫ, уникальный вклад второго равен нулю'
                        if overlap.get('identical') else ''))
    for note in body.get('warnings') or ():
        lines.append(f'! {note}')
    return '\n'.join(lines)


def _cohorts_text(body):
    lines = []
    for index, comparison in enumerate(body.get('cohorts') or ()):
        lines.append(f'--- когорта {index + 1} ---')
        lines.extend(_comparison_text(comparison).splitlines())
    for note in body.get('warnings') or ():
        lines.append(f'! {note}')
    return '\n'.join(lines)



def _pool_budget(args):
    """``--max-requests`` as the number ``pools.refill`` counts.

    It used to be wrapped in ``{'max_requests': n}``, which is the shape the
    ``/v1`` route body carries, and handed to a function whose ``budget`` is an
    ``int``: ``pool refill --max-requests 2`` died with a ``TypeError`` and a
    traceback instead of doing a smaller refill.  The limit is applied or the
    command is refused -- there is no third outcome in which the flag is
    accepted, silently ignored, and the whole budget is spent.
    """
    value = getattr(args, 'max_requests', 0)
    if not value:
        return None          # the flag was not given: the pool's own budget applies
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise WorkbenchError(tr(f'--max-requests должен быть целым: {value!r}',
                                f'--max-requests must be a whole number: {value!r}'),
                             'E_VALIDATION_FIELD') from None
    if limit <= 0:
        raise WorkbenchError(tr('--max-requests должен быть больше нуля',
                                '--max-requests must be greater than zero'),
                             'E_VALIDATION_FIELD')
    return limit


def _pool_watch_text(status):
    """Which pools are being kept filled right now, and for how long."""
    watching = status.get('watching') or {}
    if not watching:
        return tr('Ни один пул не наблюдается.', 'no pool is being watched')
    return '\n'.join(
        f"{pool_id}: тактов {item.get('ticks', 0)}"
        + (f" — ошибка {item['error']}" if item.get('error') else '')
        for pool_id, item in watching.items())


def _source_ids_argument(args):
    """The source ids of one subcommand, in every form the parser accepts."""
    values = []
    raw = _source_flag(args, 'id', 'name', 'ids', 'set_id', 'suppliers')
    if raw:
        values.extend(part.strip() for part in str(raw).replace(',', ' ').split() if part.strip())
    for extra in (getattr(args, 'items', None) or ())[1:]:
        values.extend(part.strip() for part in str(extra).replace(',', ' ').split() if part.strip())
    return list(dict.fromkeys(values))


def _cmd_api_key(workbench, args, action):
    """``api-key bootstrap|list|create|rotate|revoke|...`` -- F29, the user path.

    ``bootstrap`` is the only way an administrator comes into existence and it
    needs a locally trusted caller, so it prints the secret exactly once and
    never stores it.
    """
    from . import apikeys
    manager = workbench.keys()
    if action in ('bootstrap', 'init'):
        # This is the one branch that needs no key: the caller is the local,
        # file-locked process the user started.  It is therefore also the only
        # branch that must not be able to run twice by accident.
        admins = existing_admin_keys(workbench)
        if admins and not args.yes:
            return emit(args, {'already': [item['name'] for item in admins]},
                        tr(f'Административный ключ уже есть: {admins[0]["name"]}. '
                           'Новый выдаст --yes.', f'an administrator key already exists: {admins[0]["name"]}. '
                           'Use --yes for another one.'))
        issued = manager.bootstrap_admin(local_trusted=True, name=args.name or 'administrator',
                                         permissions=local_admin_permissions(),
                                         ttl_s=(args.ttl_days * 86400) if args.ttl_days else None)
        return emit(args, {'id': issued.info.id, 'prefix': issued.info.prefix, 'secret': issued.secret},
                    tr(f'Ключ {issued.info.id} ({issued.info.prefix}). СЕКРЕТ ПОКАЗЫВАЕТСЯ ОДИН РАЗ:\n{issued.secret}',
                       f'key {issued.info.id} ({issued.info.prefix}). THE SECRET IS SHOWN ONCE:\n{issued.secret}'))
    if action in ('', 'list'):
        rows = [item.as_dict() for item in manager.list_keys(actor=_admin_actor(workbench, args),
                                                             limit=args.limit or 500)]
        return emit(args, rows, '\n'.join(
            f"{item['id']} {item['name']} {item['state']} {','.join(sorted(item.get('permissions') or ()))[:60]}"
            for item in rows) or tr('Ключей нет.', 'no keys'))
    if action == 'create':
        permissions = tuple(args.permission) or apikeys.READ_PERMISSIONS
        unknown = sorted(set(permissions) - set(apikeys.PERMISSIONS))
        if unknown:
            raise WorkbenchError(tr(f'Неизвестные права: {", ".join(unknown)}',
                                    f'unknown permissions: {", ".join(unknown)}'), 'E_VALIDATION_FIELD')
        scope = {'collections': list(args.scope_collection)} if args.scope_collection else None
        issued = manager.create(actor=_admin_actor(workbench, args), name=args.name or 'key',
                                permissions=permissions, scope=scope,
                                ttl_s=(args.ttl_days * 86400) if args.ttl_days else None)
        return emit(args, {'id': issued.info.id, 'prefix': issued.info.prefix, 'secret': issued.secret},
                    tr(f'Ключ {issued.info.id} ({issued.info.prefix}). СЕКРЕТ ПОКАЗЫВАЕТСЯ ОДИН РАЗ:\n{issued.secret}',
                       f'key {issued.info.id} ({issued.info.prefix}). THE SECRET IS SHOWN ONCE:\n{issued.secret}'))
    key_id = args.key_id or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    if not key_id:
        raise WorkbenchError(tr('Укажите ключ: --key-id ИД', 'name the key: --key-id ID'))
    actor = _admin_actor(workbench, args)
    if action == 'rotate':
        issued = manager.rotate(key_id, actor=actor, grace_s=max(0.0, args.grace))
        return emit(args, {'id': issued.info.id, 'prefix': issued.info.prefix, 'secret': issued.secret},
                    tr(f'Новый секрет ключа {key_id} (старый живёт {args.grace:g} с):\n{issued.secret}',
                       f'new secret of key {key_id} (old one lives {args.grace:g} s):\n{issued.secret}'))
    simple = {'revoke': manager.revoke, 'disable': manager.disable,
              'enable': manager.enable, 'delete': manager.delete}
    if action in simple:
        info = simple[action](key_id, actor=actor)
        return emit(args, info.as_dict() if hasattr(info, 'as_dict') else {'id': key_id, 'state': action})
    raise WorkbenchError(tr(f'Неизвестное действие api-key: {action}',
                            f'unknown api-key action: {action}'))


def existing_admin_keys(workbench):
    """Active keys that already hold ``admin.keys``, read without a key.

    The bootstrap branch is the only command that acts without a credential,
    so it has to be able to see whether one already exists -- otherwise every
    invocation would mint another administrator.
    """
    found = []
    for row in workbench.conn.execute(
            'SELECT id, name, permissions_json, revoked_at, disabled_at, expires_at FROM api_keys').fetchall():
        if row['revoked_at'] is not None or row['disabled_at'] is not None:
            continue
        if row['expires_at'] is not None and row['expires_at'] <= workbench.clock():
            continue
        try:
            permissions = set(json.loads(row['permissions_json'] or '[]'))
        except (TypeError, ValueError):
            continue
        if 'admin.keys' in permissions:
            found.append({'id': row['id'], 'name': row['name']})
    return found


#: Where the management commands read the administrator secret from.  An
#: environment variable and not ``argv``: a secret in the command line is visible
#: to every process on the machine and lands in the shell history.
ADMIN_KEY_ENV = 'PROXY_WORKBENCH_ADMIN_KEY'


def _admin_actor(workbench, args):
    """The administrator identity the management commands act as.

    Every privileged branch needs a *real* key: ``apikeys`` issues keys, and a
    command that could act without one would be a second way around the
    permission checks.  ``api-key bootstrap`` is the only branch that mints one
    without a key, and it does so because it is locally trusted.
    """
    from . import apikeys
    secret = os.environ.get(ADMIN_KEY_ENV) or args.admin_token or ''
    if not secret:
        raise WorkbenchError(tr(
            f'Нужен административный ключ: задайте {ADMIN_KEY_ENV} или выполните api-key bootstrap',
            f'an administrator key is required: set {ADMIN_KEY_ENV} or run api-key bootstrap'),
            'E_AUTH_PERMISSION')
    try:
        return workbench.keys().authenticate(secret, permission='admin.keys')
    except apikeys.ApiKeyError as exc:
        raise WorkbenchError(tr(f'Административный ключ не принят: {exc}',
                                f'the administrator key was refused: {exc}'), 'E_AUTH_PERMISSION') from None


def active_profile_id(workbench):
    """The profile of the published snapshot, or ``None`` if nothing was run."""
    try:
        text = (workbench.data / 'last-profile.txt').read_text(encoding='utf-8').strip()
    except (OSError, UnicodeError):
        return None
    if not text:
        return None
    row = workbench.conn.execute('SELECT 1 FROM profiles WHERE id=?', (text,)).fetchone()
    return text if row else None


#: Every ``pool`` subcommand.  ``refill`` and ``recheck`` were reachable from
#: ``/v1`` and the GUI while the CLI could only look at a pool, which is the
#: same CLI/API gap F18 asks to close.  ``start``/``pause`` are the pair that
#: owns the watch: a pool started here is watched, a pool paused here is not.
POOL_SUBCOMMANDS = ('list', 'create', 'status', 'members', 'refill', 'recheck',
                    'start', 'pause', 'watch')


def _cmd_pool(workbench, args, action):
    """``pool list|create|status|members|refill|recheck`` -- a steady pool of proxies.

    ``refill`` and ``recheck`` are the two halves of keeping a pool up: the
    first re-admits from what is already measured, the second measures the
    pool's own collection again.  Both were reachable from ``/v1`` and from the
    GUI while the CLI could only look at the pool, which is the same CLI/API gap
    F18 asks to close.
    """
    from . import pools
    if action not in POOL_SUBCOMMANDS:
        raise WorkbenchError(
            tr(f'Неизвестное действие pool: {action}. Возможны: ' + ', '.join(POOL_SUBCOMMANDS),
               f'unknown pool action: {action}. Available: ' + ', '.join(POOL_SUBCOMMANDS)),
            'E_VALIDATION_FIELD')
    store = workbench.pools()
    if action in ('', 'list'):
        rows = []
        for spec in store.list():
            status = store.status(spec.id)
            rows.append({'id': spec.id, 'collection_id': spec.collection_id,
                         'profile_id': spec.profile_id, 'desired': spec.desired,
                         'state': status.state, 'served': status.served,
                         'count_unit': status.count_unit,
                         'ready_for_clients': status.ready_for_clients,
                         'deficit_reason': status.deficit_reason})
        return emit(args, rows, '\n'.join(
            f"{row['id']} {row['state']} {row['served']}/{row['desired']} {row['count_unit']}"
            f" {row['deficit_reason'] or ''}" for row in rows) or tr('Пулов нет.', 'no pools'))
    pool_id = args.name or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    if action == 'create':
        if not pool_id:
            raise WorkbenchError(tr('Укажите имя пула: --name ИМЯ', 'name the pool: --name NAME'))
        # A pool is bound to one scope: a collection *and* a profile revision.
        # Both are required, because a pool that could drift to another profile
        # would serve rows the user never asked for.
        profile_id = args.profile_id or active_profile_id(workbench)
        if not profile_id:
            raise WorkbenchError(tr('Пул привязан к профилю проверки: укажите --profile-id '
                                    'или сначала выполните run',
                                    'a pool is bound to a check profile: give --profile-id '
                                    'or run a check first'), 'E_VALIDATION_FIELD')
        spec = store.create(pool_id, collection_id=_resolve_collection(workbench, args.collection),
                            profile_id=profile_id, profile_revision=args.profile_revision or 1,
                            desired=max(1, args.desired),
                            minimum=max(0, args.minimum), reserve=max(0, args.reserve))
        return emit(args, {'id': spec.id, 'desired': spec.desired},
                    tr(f'Пул {spec.id}: держать {spec.desired}, резерв {spec.reserve}',
                       f'pool {spec.id}: keep {spec.desired}, reserve {spec.reserve}'))
    if action == 'watch':
        # A report about every watched pool, so it needs no pool of its own and
        # changes nothing: it is how a person asks "is it still maintained?".
        return emit(args, pools.watch_registry(workbench.data).status(),
                    _pool_watch_text(pools.watch_registry(workbench.data).status()))
    if not pool_id:
        raise WorkbenchError(tr('Укажите пул: --name ИД', 'name the pool: --name ID'))
    if action == 'status':
        status = store.status(pool_id)
        body = {'id': status.pool_id, 'state': status.state,
                'deficit_reason': status.deficit_reason,
                'deficit_reasons': list(status.deficit_reasons or ()),
                'counts': dict(status.counts or {}), 'desired': status.desired,
                'served': status.served, 'count_unit': status.count_unit,
                'find': dict(status.find or {}),
                'minimum': status.minimum, 'reserve': status.reserve,
                'ready_for_clients': status.ready_for_clients,
                'next_attempt_at': status.next_attempt_at}
        return emit(args, body,
                    tr(f'Пул {status.pool_id}: {status.state} {status.deficit_reason or ""}',
                       f'pool {status.pool_id}: {status.state} {status.deficit_reason or ""}'))
    if action == 'members':
        members = [{'endpoint_id': item.endpoint_id, 'state': item.state,
                    'admitted_at': item.admitted_at} for item in store.members(pool_id)]
        return emit(args, members, '\n'.join(
            f"{item['endpoint_id']} {item['state']}" for item in members)
            or tr('В пуле нет участников.', 'the pool has no members'))
    if action == 'refill':
        # The same call `/v1/pools/{id}/refill` makes, with the same budget
        # semantics: a spent budget is an honest "nothing was admitted", not a
        # second implementation with its own rules.
        from . import api as apisvc
        report = pools.refill(store, pool_id, apisvc.pool_candidate_source(workbench.conn),
                              budget=_pool_budget(args), now=workbench.clock())
        return emit(args, _as_json(report),
                    tr(f'Пул {pool_id}: обслуживает {report.served}'
                       f' из {report.desired} ({report.state})'
                       + (f' — {report.deficit_reason}' if report.deficit_reason else ''),
                       f'pool {pool_id}: serving {report.served}'
                       f' of {report.desired} ({report.state})'
                       + (f' — {report.deficit_reason}' if report.deficit_reason else '')))
    if action in ('start', 'pause', 'watch'):
        # Start, pause and the watch are one thing: the loop belongs to the
        # pool, so the same command that fills it starts watching it and the
        # same command that pauses it stops the loop.  `watch` on its own only
        # reports, so a person can ask "is it still being maintained?" without
        # changing anything.
        from . import api as apisvc
        registry = pools.watch_registry(workbench.data)
        budget = _pool_budget(args)
        if action == 'pause':
            moved = apisvc.pools_state_for('pause', store.status(pool_id))
            store.save_status(pool_id, moved.state, deficit_reason=moved.deficit_reason,
                              next_attempt_at=moved.next_attempt_at)
            watch = registry.stop(pool_id)
            return emit(args, dict(apisvc._status_dict(store.status(pool_id)), watch=watch),
                        tr(f'Пул {pool_id}: на паузе, наблюдение остановлено '
                           f'({watch["ticks"]} тактов)',
                           f'pool {pool_id}: paused, the watch is stopped '
                           f'({watch["ticks"]} ticks)'))
        started = apisvc.pools_state_for('start', store.status(pool_id))
        store.save_status(pool_id, started.state, deficit_reason=started.deficit_reason,
                          next_attempt_at=started.next_attempt_at)
        report = pools.refill(store, pool_id, apisvc.pool_candidate_source(workbench.conn),
                              budget=budget, now=workbench.clock())
        # A CLI process exits, and a daemon thread dies with it, so this
        # command starts the loop to prove the path works and then stops it
        # rather than leaving a thread that will be killed mid-tick.  The watch
        # that lasts is the one a long-running process owns -- the interface or
        # the API server -- and it is started by the same start and stopped by
        # the same pause.  Saying so is better than a command that looks like
        # it maintains a pool after the shell has exited.
        watch = registry.start(pool_id, source_factory=apisvc.pool_candidate_source,
                               budget=budget)
        registry.stop(pool_id)
        return emit(args, dict(apisvc._status_dict(report), watch=watch),
                    tr(f'Пул {pool_id}: обслуживает {report.served} из {report.desired} '
                       f'({report.state}); наблюдение включается вместе с пулом в постоянном '
                       f'процессе (интерфейс или API) и выключается вместе с ним',
                       f'pool {pool_id}: serving {report.served} of {report.desired} '
                       f'({report.state}); the watch is started with the pool in a long-running '
                       f'process (the interface or the API) and stopped with it'))
    if action == 'recheck':
        spec = store.require(pool_id)
        job_id = submit_scan_job(
            workbench, workbench.conn, 'pool_recheck', profile=spec.profile_id,
            profile_revision=int(spec.profile_revision), collection_id=spec.collection_id,
            candidates=None,
            filters={'protocol': args.protocol or 'all'},
            budgets={'max_seconds': args.deadline or None},
            idempotency_key=_source_flag(args, 'id') or None)
        report = run_pool_recheck(workbench, pool_id, job_id=job_id,
                                  protocol=args.protocol or 'all',
                                  max_seconds=args.deadline or None)
        state = report.get('state') or {}
        return emit(args, _as_json(report),
                    tr(f'Пул {pool_id}: задание {job_id}, проверено {state.get("checked", 0)}, '
                       f'прошло {state.get("passed", 0)} ({report.get("job_state")})',
                       f'pool {pool_id}: job {job_id}, checked {state.get("checked", 0)}, '
                       f'passed {state.get("passed", 0)} ({report.get("job_state")})'))
    raise WorkbenchError(tr(f'Неизвестное действие pool: {action}',
                            f'unknown pool action: {action}'), 'E_VALIDATION_FIELD')


def parse_window(value):
    """``HH:MM-HH:MM`` as local wall-clock minutes; the module owns the bounds."""
    from . import scheduler
    start, _, end = str(value).partition('-')
    return scheduler.Window(_hhmm(start, 'start'), _hhmm(end, 'end'))


def _hhmm(value, label):
    text = str(value).strip()
    hours, _, minutes = text.partition(':')
    if not hours.isdigit() or not minutes.isdigit():
        raise ValueError(f'{label}: ожидается ЧЧ:ММ, получено {text!r}')
    return int(hours) * 60 + int(minutes)


def _cmd_schedule(workbench, args, action):
    """``schedule list|add|remove|enable|disable|next`` -- F15."""
    from . import scheduler
    engine = scheduler.Scheduler(workbench.schedules(), clock=workbench.clock)
    if action in ('', 'list'):
        rows = [{'id': item.id, 'kind': item.kind, 'enabled': item.enabled,
                 'interval_minutes': item.interval_minutes, 'timezone': item.timezone}
                for item in engine.list()]
        return emit(args, rows, '\n'.join(
            f"{row['id']} {row['kind']} каждые {row['interval_minutes']} мин {'вкл' if row['enabled'] else 'выкл'}"
            for row in rows) or tr('Расписаний нет.', 'no schedules'))
    schedule_id = args.name or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    if action == 'add':
        if not schedule_id:
            raise WorkbenchError(tr('Укажите имя расписания: --name ИМЯ', 'name the schedule: --name NAME'))
        windows = ()
        if args.window:
            try:
                windows = (parse_window(args.window),)
            except (ValueError, scheduler.ScheduleError) as exc:
                raise WorkbenchError(tr(f'Окно запуска неверно: {exc}',
                                        f'the run window is invalid: {exc}'), 'E_VALIDATION_FIELD') from None
        # The store owns the serialisation: the schedule is given as the plain
        # mapping its schema defines, never as a runtime object.
        payload = {'id': schedule_id, 'kind': 'interval', 'interval_minutes': args.interval,
                   'timezone': args.timezone,
                   'budgets': {'requests': args.budget_requests, 'bytes': args.budget_bytes}}
        if windows:
            payload['windows'] = [window.to_dict() for window in windows]
        spec = engine.add(payload)
        plan = engine.plan(spec, engine.state(spec.id), workbench.clock())
        return emit(args, {'id': spec.id, 'next_at': plan.next_at, 'timezone': spec.timezone},
                    tr(f'Расписание {spec.id}: следующий запуск в {spec.timezone}',
                       f'schedule {spec.id}: next run in {spec.timezone}'))
    if not schedule_id:
        raise WorkbenchError(tr('Укажите расписание: --name ИД', 'name the schedule: --name ID'))
    if action in ('remove', 'delete'):
        engine.remove(schedule_id)
        return emit(args, {'id': schedule_id, 'removed': True}, tr(f'Расписание {schedule_id} удалено.',
                                                                    f'schedule {schedule_id} removed.'))
    if action in ('enable', 'disable'):
        # ``enabled`` is the stored setting; ``pause``/``resume`` are the runtime
        # state.  Disabling a schedule must survive a restart, so it is written
        # to the spec, not only to the in-memory state.
        import dataclasses
        spec = next((item for item in engine.list() if item.id == schedule_id), None)
        if spec is None:
            raise WorkbenchError(tr(f'Расписание не найдено: {schedule_id}',
                                    f'schedule not found: {schedule_id}'))
        enabled = action == 'enable'
        workbench.schedules().save_spec(dataclasses.replace(spec, enabled=enabled))
        if enabled:
            engine.resume(schedule_id)
        else:
            engine.pause(schedule_id)
    elif action == 'next':
        spec = next((item for item in engine.list() if item.id == schedule_id), None)
        if spec is None:
            raise WorkbenchError(tr(f'Расписание не найдено: {schedule_id}',
                                    f'schedule not found: {schedule_id}'))
        plan = engine.plan(spec, engine.state(schedule_id), workbench.clock())
        return emit(args, {'id': schedule_id, 'next_at': plan.next_at, 'reason': plan.reason,
                           'timezone': spec.timezone},
                    tr(f'Следующий запуск: {plan.next_at} ({plan.reason})',
                       f'next run: {plan.next_at} ({plan.reason})'))
    else:
        raise WorkbenchError(tr(f'Неизвестное действие schedule: {action}',
                                f'unknown schedule action: {action}'))
    return emit(args, {'id': schedule_id, 'action': action}, tr(f'Расписание {schedule_id}: {action}',
                                                                  f'schedule {schedule_id}: {action}'))


def _cmd_profile(workbench, args, action):
    """``profile list|show`` -- named check profiles."""
    store = workbench.profiles()
    if action in ('', 'list'):
        rows = [item.as_dict() if hasattr(item, 'as_dict') else str(item) for item in store.list()]
        return emit(args, rows, '\n'.join(str(item) for item in rows)
                    or tr('Именованных профилей нет; используйте targets из run.', 'no named profiles yet; use the run targets.'))
    profile_id = args.name or ((args.items or ['', ''])[1] if len(args.items) > 1 else '')
    from . import profiles
    # Keep positional IDs unambiguous. --name can also disambiguate a live
    # profile whose name happens to equal another profile's ID.
    record = store.find(profile_id) if args.name else None
    if record is None:
        try:
            record = store.get(profile_id)
        except profiles.ProfileError as exc:
            if args.name or exc.code not in (profiles.E_STATE_PROFILE_UNKNOWN, profiles.E_VALIDATION_FIELD):
                raise
            record = store.find(profile_id)
            if record is None:
                raise
    return emit(args, record.as_dict() if hasattr(record, 'as_dict') else str(record),
                str(record))


def _cmd_preset(workbench, args, action):
    """``preset [поиск]`` -- versioned service sets and their probes.

    The list is deliberately one line per preset with its verification state:
    a preset whose definition was never checked against a live response says so
    here instead of looking as good as a documented one.
    """
    query = (args.items or [''])[1] if len(args.items) > 1 else args.name
    found = workbench.presets(query or '')
    rows = [{'id': preset.preset_id, 'version': preset.version, 'capability': preset.capability,
             'title': preset.title_ru, 'verification': preset.verification,
             'live_checked_on': preset.live_checked_on,
             'probes': [probe.url for probe in preset.probes]} for preset in found]
    return emit(args, rows, '\n'.join(
        f"{row['id']} v{row['version']} {row['capability']} {row['verification']} "
        f"{'live=' + str(row['live_checked_on']) if row['live_checked_on'] else 'live=never'} "
        f"{len(row['probes'])} проб" for row in rows) or tr('Наборы не найдены.', 'no sets found'))


def _cmd_backup(workbench, args, action):
    """``backup create|list|verify|preview|restore|rollback|retention|cleanup|rebind``.

    Only `create` and `list` existed, so the rest of F24 -- the restore preview
    into a new data path, retention/cleanup with a preview, the rollback of a
    migration and the secret rebind after a restore -- was a library nothing
    could reach: `grep` over the product found no caller of `db.restore`,
    `db.retention_preview`, `db.apply_retention`, `db.cleanup`, `db.rollback` or
    `db.rebind_secrets`.  A `backup create` nobody could use is not a backup.
    Every destructive step is a two-call contract: the first prints what *would*
    happen, the second applies it only with ``--apply``.
    """
    from . import db as store
    if getattr(args, 'protect_history', False) and action != 'retention':
        raise WorkbenchError(tr('Для --protect-history выберите backup retention.',
                                'Use --protect-history with backup retention.'), 'E_VALIDATION_FIELD')
    backup_dir = workbench.backup_dir
    if action in ('create', 'now'):
        manifest = workbench.backup_create(reason='manual')
        return emit(args, manifest.to_dict() if hasattr(manifest, 'to_dict') else str(manifest),
                    tr(f'Резервная копия: {manifest.path} (sha256 {manifest.sha256[:16]}…)',
                       f'backup: {manifest.path} (sha256 {manifest.sha256[:16]}…)'))
    if action in ('list', ''):
        rows = workbench.backup_list()
        return emit(args, rows, '\n'.join(f"{row['name']} {row['size']} байт" for row in rows)
                    or tr('Резервных копий нет.', 'no backups yet'))
    if action == 'verify':
        found = store.list_backups(backup_dir)
        if not found:
            return emit(args, {'checked': 0}, tr('Резервных копий нет.', 'no backups yet'))
        checked = [{'path': item.path, 'ok': store.verify_backup(item)} for item in found]
        broken = [item['path'] for item in checked if not item['ok']]
        if broken:
            raise WorkbenchError(tr('Копия повреждена или не совпадает: ' + ', '.join(broken),
                                    'a backup is corrupt or does not match: ' + ', '.join(broken)),
                                 'E_DATA_BACKUP_FAILED')
        return emit(args, {'checked': len(checked), 'ok': True},
                    tr(f'Проверено копий: {len(checked)}', f'backups checked: {len(checked)}'))
    if action in ('preview', 'restore', 'rollback'):
        return _cmd_backup_restore(workbench, args, action)
    if action in ('retention', 'cleanup'):
        return _cmd_backup_cleanup(workbench, args, action)
    if action == 'rebind':
        return _cmd_backup_rebind(workbench, args)
    raise WorkbenchError(tr(f'Неизвестное действие backup: {action}', f'unknown backup action: {action}'),
                         'E_VALIDATION_FIELD')


def _backup_target(args, workbench):
    """Where a restore would put its files.  Always explicit: a restore never
    guesses the folder it overwrites."""
    target = getattr(args, 'to_data', None)
    if not target:
        raise WorkbenchError(tr('Укажите папку назначения: --to-data ПАПКА',
                                'name the target folder: --to-data PATH'), 'E_VALIDATION_FIELD')
    return Path(target)


def _cmd_backup_restore(workbench, args, action):
    from . import db as store
    target = _backup_target(args, workbench)
    if action == 'rollback':
        # Rollback restores the file a pre-migration backup recorded, so it takes
        # that backup by name (or the newest one) and the target folder.
        # `args.items[0]` is the action itself; a named backup is the first
        # positional after it.
        wanted = next((item for item in (args.items or [])[1:] if item), '')
        if not wanted:
            found = store.list_backups(workbench.backup_dir)
            if not found:
                raise WorkbenchError(tr('Нет резервной копии для отката.',
                                        'no backup to roll back to.'), 'E_STATE_NOT_FOUND')
            wanted = found[0]
        report = store.rollback(wanted, target, apply=bool(args.apply))
    elif action == 'restore':
        report = store.restore(workbench.data, target, apply=bool(args.apply),
                               reason='restore')
    else:
        preview = store.restore_preview(workbench.data, target, reason='restore')
        return emit(args, preview.to_dict(),
                    tr('Предпросмотр восстановления; добавьте --apply, чтобы выполнить.',
                       'restore preview; add --apply to run it.'))
    if not args.apply:
        return emit(args, report.preview.to_dict(),
                    tr('Предпросмотр отката; добавьте --apply, чтобы выполнить.',
                       'rollback preview; add --apply to run it.'))
    if report.preview.conflicts and not report.verified:
        raise WorkbenchError(
            tr('В папке назначения есть файлы с теми же именами: '
               + ', '.join(report.preview.conflicts),
               'the target folder already holds files with these names: '
               + ', '.join(report.preview.conflicts)), 'E_PATH_CONFLICT')
    return emit(args, report.to_dict(), report.note or tr('Восстановлено.', 'restored.'))


def _retention_policy(args):
    from . import db as store
    include = tuple(name.strip() for name in (getattr(args, 'target', '') or '').split(',')
                    if name.strip()) or ('observations', 'results')
    hours = getattr(args, 'retention_hours', 0) or 0
    protect = bool(getattr(args, 'protect_history', False))
    if protect:
        if (getattr(args, 'target', '') and include != ('observations',)) or getattr(args, 'include_fresh', False):
            raise WorkbenchError(tr('В этом режиме можно удалять только архивные измерения.',
                                    'Protected cleanup accepts only archived observations.'), 'E_VALIDATION_FIELD')
        include = ('observations',)
    return store.RetentionPolicy(
        protect_history=protect,
        max_age_seconds=(hours * 3600 if hours > 0 else None),
        expired_only=not bool(getattr(args, 'include_fresh', False)),
        include=include,
        keep_newest=int(getattr(args, 'keep_newest', 0) or 0))


def _cmd_backup_cleanup(workbench, args, action):
    from . import db as store
    if action == 'cleanup':
        if not args.apply:
            return emit(args, store.cleanup_preview(workbench.data).to_dict(),
                        tr('Предпросмотр очистки данных; добавьте --apply, чтобы удалить.',
                           'data cleanup preview; add --apply to delete.'))
        report = store.cleanup(workbench.data, apply=True,
                               keep_lock=bool(getattr(args, 'keep_lock', False)))
        return emit(args, report.to_dict(), tr('Очистка данных выполнена.', 'data cleanup applied.'))
    policy = _retention_policy(args)
    # The connection is the workbench's own: it closes it on exit, and closing it
    # here made `Workbench.close()` fail on an already closed handle.
    conn = workbench.conn
    if not args.apply:
        return emit(args, store.retention_preview(conn, policy).to_dict(),
                    tr('Предпросмотр retention; добавьте --apply, чтобы удалить.',
                       'retention preview; add --apply to delete.'))
    report = store.apply_retention(conn, policy, vacuum=bool(getattr(args, 'vacuum', False)))
    return emit(args, report.to_dict(), tr('Retention применена.', 'retention applied.'))


def _cmd_backup_rebind(workbench, args):
    """Re-point the vault after a restore into a new data path."""
    from . import db as store
    mapping = json.loads(Path(args.mapping).read_text(encoding='utf-8')) \
        if getattr(args, 'mapping', None) else {}
    report = store.rebind_secrets(workbench.data, mapping, dry_run=not args.apply)
    body = report.to_dict() if hasattr(report, 'to_dict') else {'report': str(report)}
    if not args.apply:
        return emit(args, body, tr('Предпросмотр перепривязки секретов.',
                                   'secret rebind preview.'))
    return emit(args, body, tr('Секреты перепривязаны.', 'secrets rebound.'))


def _diagnose_inputs(workbench, args):
    """The pieces every diagnostic reads: stored rows, export status, source reports."""
    from . import diagnostic_read

    status = _diagnose_status(workbench)
    conn = workbench.conn
    profile = diagnostic_read.select_profile(conn, workbench.data, status)
    latest = diagnostic_read.iter_latest(conn, profile) if profile else ()
    rows = (row for row in latest if row is not None)
    sources = []
    report = Path(args.data) / 'sources-report.json'
    if report.is_file():
        try:
            sources.append(json.loads(report.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            sources = []
    return profile, rows, status or {}, sources


def _diagnose_status(workbench):
    """Return {} before publication and None when the publication is broken."""
    exports = Path(workbench.data) / 'exports'
    try:
        manifest = export_manifest(exports)
        if manifest:
            target = export_file(exports, 'status.json', generation=manifest['generation'])
        else:
            # A compatibility copy can belong to a different generation.
            if (exports / 'current.json').exists() or (exports / 'generations').is_dir():
                return None
            target = exports / 'status.json'
            if not target.is_file():
                return {}
        status = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(status, dict):
        return None
    if manifest:
        profile = status.get('profile')
        if (not isinstance(profile, str) or not profile.strip()
                or status.get('generation') not in (None, manifest['generation'])
                or status.get('profile_id') not in (None, profile)
                or manifest.get('profile') not in (None, profile)
                or manifest.get('profile_id') not in (None, profile)):
            return None
    return status


def _cmd_diagnose(workbench, args, action):
    """``diagnose funnel|zero|control|health|bundle`` -- F10, F25.

    The diagnostic layer was written and tested, and the product never called it:
    `build_bundle`, `health_report`, `build_funnel`, `explain_zero`, `check_control`
    and `fixture_recipe` appeared in `tests/` and nowhere else, and the module's
    only use in the product was `diagnostics.classification(exc)`.  So a user
    asking "why did I get zero proxies" had a traceback and nothing else.  Every
    report reads local data. Only an explicit control runs network checks.
    """
    from . import diagnostics
    if action in ('', 'funnel', 'zero', 'bundle'):
        # Pin profile selection, ranking and all payload batches to one snapshot.
        with workbench.conn as conn:
            conn.execute('BEGIN')
            profile, rows, status, sources = _diagnose_inputs(workbench, args)
            sample = []

            def measurements():
                for row in rows:
                    if action == 'bundle' and len(sample) < diagnostics.DEFAULT_BUNDLE_SAMPLE:
                        sample.append(row)
                    yield row

            funnel = diagnostics.build_funnel(measurements(), status=status, sources=sources)
    if action in ('', 'funnel'):
        body = funnel.to_dict()
        text = '\n'.join(
            [tr(f'Профиль: {profile or "—"}; состояние: {body.get("set_state") or "—"}; '
                f'остановка: {body.get("stop_reason") or "—"}',
                f'profile: {profile or "—"}; state: {body.get("set_state") or "—"}; '
                f'stop: {body.get("stop_reason") or "—"}')]
            + [f'  {stage}: {json.dumps(value, ensure_ascii=False, default=str)}'
               for stage, value in (body.get('stages') or {}).items()])
        return emit(args, body, text)
    if action == 'zero':
        zero = diagnostics.explain_zero(funnel)
        # One shape either way: `zero` is the explanation or null, never a body
        # that changes type depending on the outcome.
        if zero is None:
            return emit(args, {'zero': None},
                        tr('Нулевой результат не объясняется: в воронке есть прошедшие строки.',
                           'the empty result is not explained: some rows passed the funnel'))
        return emit(args, {'zero': zero.to_dict()}, zero.render())
    if action == 'control':
        config = target_config(args, denylist=Denylist.empty()) if (args.url or args.config) else None
        targets = (config or {}).get('targets') or ()
        limits = diagnostics.ControlLimits(max_redirects=0, request_profile=(config or {}).get('request_profile'))
        started = workbench.clock()
        verdict = diagnostics.check_control(targets=targets, limits=limits)
        finished = workbench.clock()
        body = verdict.to_dict()
        if config:
            from . import target_health_history
            target_health_history.save_control(workbench.conn, config, args.profile_id, args.profile_revision,
                                               body, started, finished)
        return emit(args, body, tr(
            f'Контроль: {body.get("state")} ({body.get("checked")} проверок, {body.get("code")})',
            f'control: {body.get("state")} ({body.get("checked")} checks, {body.get("code")})'))
    if action == 'health':
        body = diagnostics.health_report(version=PRODUCT_VERSION,
                                         schema_version=schema.SCHEMA_VERSION,
                                         max_age_seconds=MIN_FRESHNESS_SECONDS).to_dict()
        # `HealthCheck.to_dict()` answers with the boolean `ok`; there is no
        # `state` field, so asking for it made every check look like a problem
        # and a healthy database reported "5 checks, 5 problems".  `state` is
        # accepted as an alias so a check that grows one keeps working.
        problems = [item for item in body.get('checks', [])
                    if not (item.get('ok', item.get('state') == 'ok'))]
        return emit(args, body, tr(
            f'Здоровье: проверок {len(body.get("checks", []))}, проблем {len(problems)}',
            f'health: {len(body.get("checks", []))} checks, {len(problems)} problems'))
    if action == 'bundle':
        bundle = diagnostics.build_bundle(
            environment={'product': PRODUCT_NAME, 'version': PRODUCT_VERSION},
            status=status, rows=sample, row_total=funnel.entry(), sources=sources, funnel=funnel,
            zero=diagnostics.explain_zero(funnel))
        target = Path(args.data) / 'diagnostics' / 'bundle.json'
        atomic(target, bundle.to_json())
        return emit(args, {'path': str(target), 'redactions': bundle.redactions,
                           'schema_version': bundle.schema_version,
                           'sample_size': bundle.sample_size,
                           'total_size': bundle.total_size,
                           'truncated': bundle.truncated},
                    tr(f'Диагностический пакет: {target} (выводов {len(bundle.redactions)})',
                       f'diagnostic bundle: {target} ({len(bundle.redactions)} redactions)'))
    raise WorkbenchError(tr(f'Неизвестное действие diagnose: {action}',
                            f'unknown diagnose action: {action}'), 'E_VALIDATION_FIELD')


def _cmd_geo(workbench, args, action):
    """``geo status`` -- the country and provider databases, honestly."""
    from . import geo
    layout = workbench.layout()
    country = geo.database_status(geoip.default_path(workbench.data), 'country', now=workbench.clock())
    provider = geo.database_status(geoip.asn_path(workbench.data), 'asn', now=workbench.clock())
    return emit(args, {'country': _as_json(country), 'provider': _as_json(provider),
                       'data': str(layout.data)},
                tr(f'База стран: {_database_phrase(country)}; база провайдеров: {_database_phrase(provider)}',
                   f'country database: {_database_phrase(country)}; provider database: {_database_phrase(provider)}'))


def _database_phrase(status):
    """One honest sentence about a country/provider database.

    A missing or stale database is never reported as a ready one: the age and
    the error, if any, travel with the state.
    """
    if not status.present:
        return tr('не установлена', 'not installed')
    if status.error:
        return f'{status.kind}: {status.error}'
    if status.stale:
        return tr(f'устарела ({status.version}, {int(status.age_seconds or 0)} с)',
                  f'stale ({status.version}, {int(status.age_seconds or 0)} s)')
    return tr(f'готова ({status.version})', f'ready ({status.version})')


def _as_json(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {key: _as_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_as_json(item) for item in value]
    return str(value)


class _SelectionError(ValueError):
    """Public guidance for selecting rows again. The selection is single-use."""


def read_selection_file(path):
    """Read and remove the short-lived GUI allowlist passed to an export worker."""
    path = Path(path)
    try:
        if path.stat().st_size > 1_000_000:
            raise _SelectionError(tr('Список выбранных прокси превышает 1 000 000 байт. Уменьшите выборку.',
                                'The selection exceeds 1,000,000 bytes. Reduce the selection.'))
        values = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise _SelectionError(tr('Файл выбранных прокси не найден. Повторите выбор.',
                            'Selection file not found. Make a new selection.')) from None
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise _SelectionError(tr('Не удалось прочитать список выбранных прокси. Повторите выбор.',
                            'Could not read the selection. Make a new selection.')) from None
    finally:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
    if not isinstance(values, list) or not 1 <= len(values) <= 1000:
        raise _SelectionError(tr('Выберите от 1 до 1000 прокси.', 'Select between 1 and 1000 proxies.'))
    normalized = [normalize(value) for value in values]
    if any(value is None for value in normalized):
        raise _SelectionError(tr('Выберите поддерживаемые адреса без данных входа.',
                            'Select supported addresses without credentials.'))
    return list(dict.fromkeys(normalized))


def _check_arguments(p, argv):
    # Pre-populate these options so even an explicit value equal to a default
    # is distinguishable from the absence of an override.
    fields = ('timeout', 'workers', 'max_bytes', 'rate', 'request_profile')
    args = p.parse_intermixed_args(argv, argparse.Namespace(**dict.fromkeys(fields)))
    flags = ('region_preset', 'region_key', 'region_revision', 'confirm_region')
    if not any(hasattr(args, name) for name in flags):
        for name in fields:
            if getattr(args, name) is None:
                setattr(args, name, p.get_default(name))
        return args
    if args.command not in ('scan', 'test', 'run') or not all(hasattr(args, name) for name in flags):
        p.reject(tr('Для test, scan или run укажите все параметры', 'For test, scan or run supply all of')
                + ' --region-preset CC --region-key HEX --region-revision N --confirm-region')
    if any(getattr(args, name) is not None for name in fields):
        p.reject(tr('Нельзя совмещать набор с явными параметрами проверки.',
                   'A region preset cannot be combined with explicit check settings.')
                + ' (--workers, --timeout, --rate, --max-bytes, --request-profile)')
    from . import i18n, region_presets
    try:
        selected = region_presets.select(args.data, args.region_preset, args.region_key,
                                         confirmed=args.confirm_region, language=i18n.LANG)
    except region_presets.PresetError as exc:
        p.reject(tr('Проверьте подпись и срок действия набора.', 'Check the preset signature and expiration.')
                + ' (' + exc.code + ')')
    if args.region_revision != selected['revision']:
        p.reject(tr('Ревизия изменилась. Сначала просмотрите новый набор.',
                   'Revision changed. Review the new preset first.'))
    for name in fields:
        setattr(args, name, selected['options'][name])
    return args


def main(argv=None):
    utf8_output()
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ['doctor']:
        from . import doctor
        return doctor.main(argv[1:])
    try:
        p = parser()
        args = _check_arguments(p, argv)
    except (OSError, sqlite3.Error, schema.DbError, ValueError) as exc:
        return _cli_failure(exc, 'storage')
    source_check = args.command == 'source' and (args.items or [])[:1] == ['check']
    if not source_check and args.command not in ('run', 'scan', 'test', 'collect', 'export', 'import', 'get'):
        return _dispatch(p, args)
    # Include startup (data folder, locks, database) and final progress writes.
    # Parser errors still exit via SystemExit(2), outside this boundary.
    try:
        with contextlib.ExitStack() as resources:
            return _dispatch(p, args, resources)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print(tr('Остановлено. Проверьте состояние задания перед повтором.',
                 'Stopped. Check the job state before retrying.'), file=sys.stderr)
        return 130
    except Exception as exc:
        return _cli_failure(exc, 'source check' if source_check else args.command)


def _dispatch(p, args, resources=None):
    if args.command == 'doctor':
        from . import doctor
        if args.items:
            p.reject(tr('Уберите позиционные аргументы doctor.', 'doctor takes no positional arguments.'))
        return doctor.run(data=args.data, port=args.port or 0, as_json=args.json)
    if getattr(args, 'check_bundle', None) is not None and args.command not in ('test', 'scan', 'run'):
        p.reject(tr('--check-bundle доступен в test, scan и run.', '--check-bundle requires test, scan or run.'))
    if getattr(args, 'source_bundle', None) is not None and (args.command not in ('collect', 'run') or args.no_sources):
        p.reject(tr('--source-bundle требует collect или run без --no-sources.',
                   '--source-bundle requires collect or run without --no-sources.'))
    if '@signed' in (getattr(args, 'source_bundle', None), getattr(args, 'check_bundle', None)):
        from . import asset_catalog_bundles
        asset_catalog_bundles.pin(args)
    if args.lan and args.command != 'gateway':
        p.reject(tr('--lan доступен только для gateway.', '--lan is available only for gateway.'))
    if args.passed_only and args.command != 'test':
        p.reject(tr('--passed-only доступен только для test.', '--passed-only is only available for test.'))
    if args.cancel_on_goal and (args.command not in ('test', 'scan', 'run') or args.want <= 0):
        p.reject(tr('--cancel-on-goal требует --want больше нуля в test, scan или run.',
                   '--cancel-on-goal requires a positive --want in test, scan or run.'))
    if args.check_as_collected and args.command != 'run':
        p.reject(tr('--check-as-collected доступен только для run.', '--check-as-collected requires run.'))
    if args.prioritize_sources and args.command != 'run':
        p.reject(tr('--prioritize-sources доступен только для run.', '--prioritize-sources requires run.'))
    if (args.adaptive_timeout or args.confirm_passed) and args.command not in ('test', 'scan', 'run'):
        p.reject(tr('--adaptive-timeout и --confirm-passed доступны в test, scan и run.',
                    '--adaptive-timeout and --confirm-passed require test, scan or run.'))
    collect_limits = (args.collect_max_items, args.collect_max_requests, args.collect_max_bytes)
    if any(n is not None for n in collect_limits) and args.command not in ('collect', 'run'):
        p.reject(tr('Лимиты сбора доступны в collect и run.', 'Collection limits apply to collect and run.'))
    if args.command == 'collect' and args.want and args.count_what != 'endpoint':
        p.reject(tr('collect считает адреса. Для IP используйте scan или run.',
                   'collect counts endpoints. Use scan or run for IP-based goals.'))
    cli_messages.numeric_options(p, args, {
        'source_max_bytes': (1, MAX_SOURCE_BYTES),
        'source_max_line_bytes': (1, MAX_SOURCE_LINE_BYTES),
        'source_max_candidates': (1, MAX_SOURCE_CANDIDATES),
        'source_max_redirects': (0, MAX_SOURCE_REDIRECTS),
        'min_success': (0, 1),
    })
    if getattr(args, 'speedtest_url', None) and getattr(args, 'speedtest_bytes', None) is not None:
        from . import probes
        # Below the smallest honest sample every speed test ends "insufficient":
        # the run would pay for a download on every proxy and never get a number.
        if args.speedtest_bytes < probes.SPEED_LIMITS.min_bytes:
            p.reject(tr(f'--speedtest-bytes должен быть не меньше {probes.SPEED_LIMITS.min_bytes}',
                       f'--speedtest-bytes must be at least {probes.SPEED_LIMITS.min_bytes}'))
    try:
        countries = geoip.parse_countries(args.country)
        country_exclude = geoip.parse_countries(getattr(args, 'country_exclude', '') or '')
    except ValueError:
        p.reject(tr('Для --country и --country-exclude укажите двухбуквенные коды ISO через запятую, например DE,NL.',
                    'Use comma-separated two-letter ISO codes for --country and --country-exclude, for example DE,NL.'))
    country_basis = getattr(args, 'country_basis', 'endpoint') or 'endpoint'
    country_unknown = getattr(args, 'country_unknown', 'exclude') or 'exclude'
    if args.command != 'export' and (args.selection_file is not None or args.export_query or args.export_hosting or args.export_quick):
        p.reject('--selection-file/--export-query/--export-hosting/--export-quick ' +
                 tr('доступны только для export.', 'require export.'))
    if len(args.export_query) > 100:
        p.reject(tr('Сократите --export-query до 100 символов.', 'Shorten --export-query to 100 characters.'))
    export_query = args.export_query.strip().lower()
    export_quick = args.export_quick.strip().lower()
    allowed_proxies = None
    if args.selection_file is not None:
        try:
            allowed_proxies = read_selection_file(args.selection_file)
        except _SelectionError as exc:
            p.reject(str(exc))
        except (ValueError, RecursionError):
            p.reject(tr('Проверьте --selection-file и повторите выбор.', 'Check --selection-file and make a new selection.'))
    if args.command == 'test':
        return test_proxies(args)
    os.umask(0o077)
    args.data.mkdir(parents=True, exist_ok=True)
    if args.command == 'serve':
        return serve(args)
    if args.command == 'gateway':
        return run_gateway(args, countries)
    if args.command == 'get':
        return print_proxies(args, countries)
    if args.command == 'bench':
        return bench_chain(args)
    denylist = load_local_denylist(args.data, args.denylist_file)
    collect_denylist = Denylist.empty() if args.local_denylist is False else denylist
    # Exclusive OS lock is released even after a crash; read-only exports also lock.
    # The desktop app's job runner and scheduler hold it for a moment every
    # second, so a worker started from the interface waits for that instead of
    # failing on the first try; only a run that keeps the folder busy is refused.
    lock = (args.data / 'workbench.lock').open('a+b')
    if resources is not None:
        resources.callback(lock.close)
    deadline = time.monotonic() + DATA_LOCK_WAIT_S
    while True:
        try:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0); lock.write(b'0'); lock.flush(); lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.monotonic() >= deadline:
                print(cli_messages.busy(), file=sys.stderr)
                if resources is None:
                    lock.close()
                return 2
            time.sleep(0.1)
    if args.command == 'clear-data':
        if not args.yes:
            p.reject(tr('clear-data требует явного --yes', 'clear-data needs an explicit --yes'))
        try:
            with exclusive_lock(args.data/'gui-instance.lock'):
                removed = clear_runtime(args.data, keep_lock=True)
        except RuntimeError as exc:
            print(str(exc), file=sys.stderr)
            lock.close()
            return 2
        print(tr('Удалено: ', 'Deleted: ') + (', '.join(removed) if removed else tr('ничего', 'nothing')), flush=True)
        lock.close()
        return 0
    if args.command in MANAGEMENT_COMMANDS:
        # Management commands run under the same data lock as a scan, on the
        # same migrated database, and reach the modules through Workbench.
        try:
            return management_command(args)
        finally:
            if resources is None:
                lock.close()
    geo_path = args.geoip_db or geoip.default_path(args.data)
    if args.command == 'update-geoip':
        try:
            month = asyncio.run(download_geoip(geo_path, args.source_timeout))
        except (httpx.HTTPError, TimeoutError, OSError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            print(tr(f'Не удалось скачать базу стран: {reason}', f'Could not download the country database: {reason}'), file=sys.stderr)
            lock.close()
            return 2
        print(tr(f'База стран обновлена: DB-IP {month}. {geoip.ATTRIBUTION}', f'Country database updated: DB-IP {month}. {geoip.ATTRIBUTION}'), flush=True)
        try:
            month = asyncio.run(download_geoip(geoip.asn_path(args.data), args.source_timeout, geoip.ASN_URL,
                                               geoip.validate_asn_download))
        except (httpx.HTTPError, TimeoutError, OSError, ValueError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
            # Countries already work; providers are an extra and must not fail the update.
            print(tr(f'Не удалось скачать базу провайдеров: {reason}', f'Could not download the provider database: {reason}'),
                  file=sys.stderr)
        else:
            print(tr(f'База провайдеров обновлена: DB-IP {month}.', f'Provider database updated: DB-IP {month}.'), flush=True)
        lock.close()
        return 0
    try:
        geo = geoip.CountryDB.load_optional(geo_path)
    except (OSError, EOFError, UnicodeError, csv.Error):
        print(tr('База стран повреждена; выполните update-geoip.', 'The country database is damaged; run update-geoip.'), file=sys.stderr)
        geo = None
    if countries and geo is None:
        print(tr('База стран не найдена: страна известна только для адресов из Geonode. '
              'Скачайте базу командой update-geoip.', 'No country database: countries are known only for Geonode addresses. '
              'Download it with the update-geoip command.'), file=sys.stderr)
    provider_of = local_provider_resolver(args.data)
    if args.no_hosting and provider_of is None:
        print(tr('База провайдеров не найдена: --no-hosting не действует. Скачайте её командой update-geoip.',
                 'No provider database: --no-hosting has no effect. Download it with the update-geoip command.'),
              file=sys.stderr)
    db = open_db(args.data / 'proxies.sqlite3')
    if resources is not None:
        resources.callback(db.close)
    country_of = None
    config = None
    profile = None
    code = 0
    latest = {}
    last_report = None
    last_scan_state = None
    scan_in_progress = False
    current_published = False
    scan_interrupted = False
    # The run is one job in the persistent lifecycle: a cancel, a crash or a
    # restart keeps the last completed result and the queue of unfinished items.
    # It is optional, so a read-only run still works.
    scan_workbench = None
    collection_run = None
    current_job_id = ['']
    try:
        scan_workbench = Workbench(args.data, db_path=args.data / 'proxies.sqlite3', conn=db)
    except (schema.DbError, sqlite3.Error, OSError):
        scan_workbench = None

    def update_progress(values):
        latest.update(values, updated_at=time.time())
        if args.progress_file:
            atomic(args.progress_file, json.dumps(latest))

    update_progress(dict(phase='starting', checked=0, candidates=0))

    def export_now(*, run_state=None, diagnostic=False, selected=None):
        # The published generation is a statement about one scope: a row
        # measured in another collection is not part of it.  Without
        # ``--collection`` the scope is the public base, exactly as before.
        from . import exportsvc  # imported here: it imports constants from this module
        credentials = getattr(args, 'credentials', exportsvc.CREDENTIALS_REDACT) \
            or exportsvc.CREDENTIALS_REDACT
        return export(db, profile, args.data / 'exports', top=args.top,
                      sort=args.sort, min_success=args.min_success, denylist=denylist,
                      local_override=args.local_denylist, min_anonymity=args.min_anonymity,
                      protocol=args.protocol, max_latency=args.max_latency or None,
                      countries=countries, country_exclude=country_exclude,
                      country_basis=country_basis, country_unknown=country_unknown,
                      country_of=country_of,
                      exclude_hosting=args.no_hosting or args.export_hosting == 'hide',
                      provider_of=provider_of, watch_minutes=args.watch, query=export_query, quick=export_quick,
                      allowed_proxies=selected, run_state=run_state, diagnostic=diagnostic,
                      collection_id=args.collection or None,
                      credentials=credentials,
                      client_target=getattr(args, 'client_target', None),
                      client_binary=getattr(args, 'client_binary', None),
                      secret_grant=(exportsvc.SecretGrant(allowed=True, issued_by='local-cli')
                                    if credentials == exportsvc.CREDENTIALS_REFERENCE else None),
                      active_profile_path=None if diagnostic else args.data / 'last-profile.txt')

    stage = 'storage'
    try:
        # Normalize the scope before resolving any inputs. The same ID must
        # reach collection, queue construction, checking and publication.
        args.collection = _cli_collection_id(db, args.collection)
        if args.command in ('scan', 'run'):
            stage = 'config'
            config = target_config(args, denylist=denylist)
            # Reject an unsupported HTTP plan before the combined command
            # starts collection, opens a job or contacts a judge.
            probe_plan(config)
            if not config['reputation'].get('local_enabled', True):
                collect_denylist = Denylist.empty()
            profile = hashlib.sha256(json.dumps(config, sort_keys=True).encode()).hexdigest()[:20]
        if args.command in ('run', 'scan'):
            _require_readable_denylist(collect_denylist)
            job_filters = dict(protocol=args.protocol, countries=sorted(countries),
                               min_anonymity=args.min_anonymity, want=args.want,
                               count_what=args.count_what)
            if args.cancel_on_goal:
                job_filters['cancel_on_goal'] = True
            job_budgets = dict(deadline_s=args.deadline or None,
                               max_requests=args.max_requests or None,
                               max_bytes=args.run_max_bytes or None)

            if args.command == 'run' and scan_workbench is not None:
                from .cli_resume import CollectionRun
                from .overlap import CheckBatches
                stage = 'resume'
                collection_run = CollectionRun(scan_workbench, args, profile, job_filters, job_budgets)
                batches = CheckBatches(**job_budgets)
                collection_run.restore_checks(batches)
        if args.command in ('collect', 'run'):
            stage = 'collect'
            # F13: without an explicit `--sources` the collection follows the
            # user's *selection* in the source catalog, not the bundled flat
            # list of 55 URLs.  Before this, a run always asked for a list file
            # and a source the user had switched on in the catalog was never
            # downloaded at all.
            def source_limit(explicit, check_limit):
                # In a combined run the check's global budgets stay independent.
                if args.command == 'collect' and check_limit:
                    return min(explicit, check_limit) if explicit is not None else check_limit
                return explicit

            def selected_sources():
                sources = resolve_collect_sources(args, data=args.data)
                if args.prioritize_sources:
                    from . import sourcedesk
                    return sourcedesk.prioritize_sources(db, sources, collection_id=args.collection,
                                                         profile_id=profile, min_success=args.min_success)
                return sources

            def collect_inputs(batches=None):
                options = {}
                limits = dict(max_items=args.collect_max_items,
                              max_requests=source_limit(args.collect_max_requests, args.max_requests),
                              max_bytes=source_limit(args.collect_max_bytes, args.run_max_bytes))
                if collection_run is not None:
                    options.update(_completed_feeds=collection_run.completed,
                                   _completed_inputs=collection_run.completed_inputs,
                                   on_checkpoint=collection_run.checkpoint, _keep_completed_page=True)
                    for key, counter in (('max_requests', 'requests'), ('max_bytes', 'bytes'), ('max_items', 'added')):
                        limits[key] = collection_run.remaining(counter, limits[key])
                return collect_to_size(
                    db, args.collection, selected_sources, args.input,
                    want=args.want if args.command == 'collect' else 0,
                    **limits, **options,
                    timeout=args.source_timeout, on_progress=update_progress, denylist=collect_denylist,
                    quiet=args.json and args.command == 'collect',
                    allow_private_sources=args.allow_private_sources, detect_protocols=args.detect_protocols,
                    max_source_bytes=args.source_max_bytes,
                    max_source_line_bytes=args.source_max_line_bytes,
                    max_source_candidates=args.source_max_candidates,
                    max_source_redirects=args.source_max_redirects,
                    allow_private_endpoints=args.allow_private_endpoints, _batches=batches)

            def save_collection(report):
                atomic(args.data / 'sources-report.json', json.dumps(report, indent=2) + '\n')
                summary = {k: report[k] for k in ('collection_id', 'collection_before', 'collection_size',
                           'added', 'raw_rows', 'blocked', 'sources_total', 'budget', 'budget_exhausted',
                           'requested', 'goal_met', 'stop_reason') if k in report}
                update_progress(dict(summary, candidates=report['collection_size'], phase='collecting'))
                if args.json and args.command == 'collect':
                    print(json.dumps(summary, ensure_ascii=False))
                else:
                    print(tr(f'В выбранной коллекции {report["collection_size"]} адресов, добавлено {report["added"]}.',
                             f'Selected collection has {report["collection_size"]} addresses, {report["added"]} added.'),
                          flush=True)

            if not args.check_as_collected or scan_workbench is None:
                async def collect_first():
                    if collection_run is None or batches.deadline is None:
                        return await collect_inputs()
                    # The normal sequential path has no concurrent checker
                    # to wake and cancel the outstanding source readers.
                    remaining = batches.deadline - time.monotonic()
                    if remaining <= 0:
                        batches.stop_readers('DEADLINE_EXCEEDED')
                    timer = asyncio.get_running_loop().call_later(
                        max(0, remaining), batches.stop_readers, 'DEADLINE_EXCEEDED')
                    try:
                        report = await collect_inputs(batches)
                        if batches.stopped:
                            report.update(stop_reason=batches.stopped, stopped_early=True)
                        return report
                    finally:
                        timer.cancel()
                        batches.collect_cost = None

                collected = asyncio.run(stoppable(collect_first(), args.stop_file))
                save_collection(collected)
        if args.command in ('scan', 'run', 'export') and (not args.check_as_collected or scan_workbench is None):
            # Include country metadata just received during this very run.
            country_of = country_resolver(db, geo)
        if args.command in ('scan', 'run'):
            stage = 'scan'
            workers = fit_workers(args.workers)
            print(tr(f'Воркеров: {workers}; полный обход; профиль {profile}', f'Workers: {workers}; full pass; profile {profile}'), flush=True)

            dnsbl_gate = asyncio.Semaphore(8)
            async def reputation_check(proxy, scan_config):
                policy = scan_config.get('reputation', {})
                if policy.get('dnsbl_enabled'):
                    async with dnsbl_gate:
                        return await screen_proxy(proxy, policy, denylist)
                return await screen_proxy(proxy, policy, denylist)

            # The judge and the bandwidth download are the expensive half of one
            # measurement, and they are the half that may only be paid for by a
            # proxy that already works.  They are wired here as the chain's
            # expensive stage instead of being folded into the request stage, so
            # that somebody else's service and a body-sized download are bounded
            # by the per-target limits and by the run's byte budget — which is
            # exactly what did not happen while both were one call.
            probe = check_proxy
            expensive_probe = None
            basic_config = config
            own_ips = ()
            if config.get('anonymity') or config.get('speedtest'):
                if config.get('anonymity'):
                    stage = 'judge'
                    try:
                        if collection_run is not None and batches.deadline is not None:
                            async def detect_before_deadline():
                                remaining = batches.deadline - time.monotonic()
                                if remaining <= 0:
                                    return ()
                                timeout = asyncio.timeout(remaining)
                                try:
                                    async with timeout:
                                        return await detect_own_ips(config)
                                except TimeoutError:
                                    if not timeout.expired():
                                        raise
                                    return ()
                            own_ips = asyncio.run(stoppable(detect_before_deadline(), args.stop_file))
                        else:
                            own_ips = asyncio.run(detect_own_ips(config))
                    except (httpx.HTTPError, TimeoutError, OSError, ValueError) as exc:
                        raise _PublicRefusal(tr('Не удалось определить внешний IP через --judge-url. ',
                                                'Could not determine the external IP via --judge-url. ') +
                                             (tr('Проверьте формат ответа сервиса.', 'Check the response format.')
                                              if isinstance(exc, ValueError) else cli_messages.explain(exc, stage))) from None
                    stage = 'scan'
                    print(tr(f'Проверка анонимности: judge {public_url(config["anonymity"]["judge_url"])}', f'Anonymity check: judge {public_url(config["anonymity"]["judge_url"])}'), flush=True)
                # The profile hash covers the whole profile, judge and speedtest
                # included, so only the copy the request stage reads is trimmed.
                basic_config = {key: value for key, value in config.items()
                                if key not in ('anonymity', 'speedtest')}

                async def probe(proxy, scan_config, limiter):
                    return await check_proxy(proxy, basic_config, limiter)

                async def expensive_probe(proxy, scan_config, limiter, row):
                    """Judge and bandwidth for a proxy that already works.

                    The same two conditions the single call used to apply: the
                    judge is asked only of a proxy that reached a target, and the
                    bandwidth only of a proxy that reached every one of them.
                    """
                    if scan_config.get('anonymity') and own_ips and row.get('successes'):
                        row['anonymity'] = await judge_proxy(proxy, scan_config, limiter, own_ips)
                    if scan_config.get('speedtest') and (row.get('min_target_reliability') or 0) > 0:
                        row['speed'] = await measure_speed(proxy, scan_config, limiter)
                    return row

            # Whether the cheap stage runs at all.  Its size used to be this
            # number of connections; it is now the chain's derived worker count,
            # like everything else (F12, resources not workers).
            prefilter = fit_prefilter(workers, args.prefilter)

            async def run_scan(*, batches=None, limits=None, **options):
                nonlocal last_scan_state, scan_in_progress, scan_interrupted
                state = {}
                limits = job_budgets if limits is None else limits
                report_progress = update_progress
                # These private files are passed as a pair by gui.App.start.
                if (args.progress_file == args.data / 'gui-progress.json'
                        and args.stop_file == args.data / 'gui-stop'):
                    options['_gui_progress'] = True
                if batches is not None:
                    def report_progress(values):
                        update_progress(batches.combined(values))
                    options['_batches'] = batches
                scan_interrupted = False
                scan_in_progress = True
                try:
                    await scan(db, config, workers=workers, rate=args.rate,
                               probe=probe, on_progress=report_progress, min_success=args.min_success,
                               screen=reputation_check, denylist=denylist,
                               min_anonymity=args.min_anonymity, protocol=args.protocol,
                               max_latency=args.max_latency or None, countries=countries,
                               country_exclude=country_exclude,
                               country_basis=country_basis,
                               country_unknown=country_unknown,
                               country_of=country_of, prefilter=prefilter,
                               exclude_hosting=args.no_hosting, provider_of=provider_of,
                               prefilter_timeout=min(args.prefilter_timeout, args.connect_timeout),
                               collection_id=args.collection or None,
                               deadline_s=limits.get('deadline_s'),
                               max_requests=limits.get('max_requests'),
                               max_bytes=limits.get('max_bytes'),
                               count_what=args.count_what,
                               max_per_host=args.max_per_host,
                               min_host_interval_s=args.min_host_interval,
                               target_inflight=args.judge_concurrency,
                               expensive_probe=expensive_probe,
                               job_store=scan_workbench.jobs() if scan_workbench else None,
                               job_id=current_job_id[0] or None,
                               run_state=state, **options)
                except (KeyboardInterrupt, asyncio.CancelledError):
                    scan_interrupted = True
                    state.update(state='partial', stop_reason='stopped')
                    # The diagnostic export replaces the live CLI counters.
                    # Keep the earlier batches just as the live view does.
                    last_scan_state = batches.combined(state) if batches is not None else state
                    # Paused, not left ``running``: a job that still looks live
                    # refused every later run with E_CONFLICT_BUSY, and the same
                    # command could not continue where this one stopped.
                    if scan_workbench is not None:
                        pause_scan_job(scan_workbench.jobs(), current_job_id[0])
                    raise
                except Exception:
                    scan_interrupted = True
                    state.update(state='error', stop_reason='error')
                    last_scan_state = batches.combined(state) if batches is not None else state
                    if scan_workbench is not None:
                        pause_scan_job(scan_workbench.jobs(), current_job_id[0])
                    raise
                finally:
                    scan_in_progress = False
                last_scan_state = state
                return state

            def open_job(candidates, *, limits=None, **extra):
                current_job_id[0] = submit_scan_job(
                    scan_workbench, db, 'check', profile=profile, profile_revision=1,
                    collection_id=ensure_collection(db, args.collection or None),
                    candidates=candidates, filters=dict(job_filters, **extra),
                    budgets=job_budgets if limits is None else limits,
                    continue_interrupted=not extra.get('watch_round'))
                print(tr(f'Задание: {current_job_id[0]}', f'job: {current_job_id[0]}'), flush=True)
                return current_job_id[0]

            def close_job():
                if scan_workbench is None or not current_job_id[0]:
                    return
                from . import jobs as joblifecycle
                state_now = last_scan_state or {}
                reason = state_now.get('stop_reason') or joblifecycle.CODE_OK
                if state_now.get('state') == 'complete':
                    terminal = 'succeeded'
                elif reason == 'recheck_passing':
                    # A re-check of the passing addresses is complete when its
                    # own queue is; the items decide.
                    terminal = None
                else:
                    terminal = 'partial'
                finish_scan_job(scan_workbench.jobs(), current_job_id[0], terminal, reason)
                if state_now.get('target_status') or reason == 'LOCAL_NETWORK_UNAVAILABLE':
                    scan_workbench.jobs().save_checkpoint(current_job_id[0], 'execution', state_now)

            async def check_as_collected():
                nonlocal country_of
                from . import jobs

                async def check_batch(queue, limits, *, exhausted=None):
                    nonlocal country_of
                    finished = isinstance(queue, jobs.Job) and queue.terminal
                    current_job_id[0] = collection_run.open(queue, limits)
                    print(tr(f'Задание: {current_job_id[0]}', f'job: {current_job_id[0]}'), flush=True)
                    country_of = country_resolver(db, geo, job_id=current_job_id[0]
                                                  if country_basis == 'endpoint' else None)

                    state = await run_scan(batches=batches, limits={} if exhausted else limits, recheck=args.recheck,
                                           recheck_passing=args.recheck_passing, want=args.want,
                                           cancel_on_goal=args.cancel_on_goal, include_finished=True,
                                           on_checkpoint=collection_run.save_checks,
                                           _finished_only=finished or bool(exhausted))
                    if exhausted and not finished:
                        count = collection_run.store.unfinished(current_job_id[0])
                        state.update(state='partial', stop_reason=exhausted, pending=count,
                                     scope_candidates=state['scope_candidates'] + count)
                    if finished:
                        current_job_id[0] = ''
                        return state
                    if current_job_id[0] in batches.journals:
                        scan_workbench.jobs().pause(current_job_id[0], reason_code='awaiting_target_evidence')
                    else:
                        close_job()
                    current_job_id[0] = ''
                    return state

                async def produce(active):
                    if args.check_as_collected:
                        try:
                            report = await collect_inputs(active)
                        finally:
                            active.collect_cost = None
                    else:
                        report = collected
                    collection_run.collection_done = True
                    return report

                report, summary = await batches.run(produce, collection_run.take_queue, check_batch, args.want)
                if args.check_as_collected:
                    # Keep the durable cursor until the atomic rename succeeds.
                    # A process killed here cannot rely on finally/interrupt().
                    save_collection(report)
                collection_run.finish(summary)
                country_of = country_resolver(db, geo)
                update_progress(dict(summary, candidates=summary['scope_candidates'], phase='scanning'))
                return summary

            first_pass = True
            while True:
                # A watch round rechecks only the passing set after the initial sweep.
                stage = 'scan'
                current_job_id[0] = ''
                if first_pass and collection_run is not None:
                    if args.check_as_collected:
                        stage = 'collect'
                    last_scan_state = asyncio.run(stoppable(check_as_collected(), args.stop_file))
                    collection_run = None
                else:
                    if first_pass:
                        if scan_workbench is not None:
                            stage = 'resume'
                            open_job(None)
                            stage = 'scan'
                        request = run_scan(recheck=args.recheck, recheck_passing=args.recheck_passing,
                                           want=args.want, cancel_on_goal=args.cancel_on_goal)
                    else:
                        request = run_scan(
                            recheck_passing=True,
                            open_job=(lambda queue: open_job(queue, watch_round=True))
                            if scan_workbench is not None else None)
                    last_scan_state = asyncio.run(stoppable(request, args.stop_file))
                    close_job()
                deferred = (bool(last_scan_state.get('target_status')) or
                            last_scan_state.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE')
                stage = 'export'
                last_report = export_now(run_state=last_scan_state, diagnostic=deferred)
                current_published = not deferred
                if deferred:
                    print(_target_pause_message(last_scan_state), file=sys.stderr, flush=True)
                    last_report.update(state='partial', **{key: last_scan_state.get(key) for key in
                                       ('target_status', 'target_index', 'next_attempt_at', 'stop_reason')})
                else:
                    first_pass = False
                    for key in ('target_status', 'target_index'):
                        latest.pop(key, None)
                update_progress(last_report)
                if not args.watch:
                    if deferred:
                        code = 1
                    break
                now = time.time()
                next_check = max(now + args.watch * 60, last_scan_state.get('next_attempt_at') or 0)
                update_progress(dict(phase='waiting', next_check_at=next_check))
                if not deferred:
                    print(tr(f'Сохранено {last_report["exported"]}. Следующая перепроверка рабочих прокси через {args.watch:g} мин.', f'Saved {last_report["exported"]}. Next re-check of working proxies in {args.watch:g} min.'),
                          flush=True)
                asyncio.run(stoppable(asyncio.sleep(next_check - now), args.stop_file))
        elif args.command == 'export':
            stage = 'profile'
            profile = (args.data / 'last-profile.txt').read_text(encoding='utf-8').strip()
            stage = 'export'
            # A selected slice is its own artifact and leaves the published
            # pointer alone, so the report is the only place the GUI
            # learns where that artifact is.
            last_report = export_now(selected=allowed_proxies)
            update_progress(last_report)
            current_published = last_report.get('kind') == 'published'
    except (KeyboardInterrupt, asyncio.CancelledError):
        if args.command == 'run':
            print(tr('Остановлено. Для продолжения повторите ту же команду run.',
                     'Stopped. Repeat the same run command to continue.'), flush=True)
        elif args.command == 'scan':
            print(tr('Остановлено. Для продолжения повторите scan с теми же параметрами и --data.',
                     'Stopped. Repeat scan with the same options and --data to continue.'), flush=True)
        else:
            print(tr('Остановлено. Проверьте уже сохранённые результаты перед повтором.',
                     'Stopped. Review saved results before retrying.'), file=sys.stderr)
        code = 130
    except Exception as exc:
        if collection_run is not None and collection_run.failed_cost is not None:
            print(tr('E_DATA_WRITE. Не удалось сохранить сбор. Проверьте доступ к базе и повторите команду run.',
                     'E_DATA_WRITE. Could not save collection progress. Check database access and repeat run.'),
                  file=sys.stderr)
        else:
            _cli_failure(exc, stage)
        code = 2
    finally:
        try:
            if collection_run is None or collection_run.failed_cost is None:
                db.commit()
            if collection_run is not None:
                collection_run.interrupt()
            if code and scan_interrupted and last_scan_state and profile \
                    and db.execute('SELECT 1 FROM profiles WHERE id=?', (profile,)).fetchone():
                update_progress(dict(phase='exporting_diagnostic'))
                try:
                    last_report = export_now(run_state=last_scan_state, diagnostic=True)
                except Exception:
                    print(tr('Не удалось сохранить диагностический снимок. Проверьте свободное место и права записи.',
                             'Could not save the diagnostic snapshot. Check free space and write permissions.'), file=sys.stderr)
                else:
                    update_progress(last_report)
            if current_published and last_report:
                print(tr(f'Проверено {last_report["checked"]}/{last_report["scope_candidates"]}; подходят {last_report["passed"]}; сохранено {last_report["exported"]}',
                         f'Checked {last_report["checked"]}/{last_report["scope_candidates"]}; matching {last_report["passed"]}; saved {last_report["exported"]}'), flush=True)
        finally:
            phase = 'stopped' if code == 130 else 'error' if code else 'complete'
            if code == 1 and last_scan_state and (last_scan_state.get('target_status') or
                                                  last_scan_state.get('stop_reason') == 'LOCAL_NETWORK_UNAVAILABLE'):
                phase = 'partial'
            update_progress(dict(phase=phase, exit_code=code))
            if resources is None:
                db.close()
                lock.close()
    return code


if __name__ == '__main__':
    raise SystemExit(main())
