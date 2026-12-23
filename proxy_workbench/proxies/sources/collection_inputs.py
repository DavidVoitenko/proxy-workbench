"""Parse public and local addresses and verify local file checkpoints."""
from __future__ import annotations

import hashlib
import ipaddress
import json
from pathlib import Path
import re
from urllib.parse import urlsplit, urlunsplit

from proxy_workbench.base.i18n import tr
from ..checks.reputation import Denylist


SCHEMES = {'http', 'https', 'socks4', 'socks5', 'socks5h'}


# Only successful, short, credential-free parses live in this per-import cache.
LOCAL_PARSE_CACHE = 4096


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
    from ..checks.engine import SCHEMES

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
    from ..checks.engine import normalize_custom

    return Denylist.from_file(path or Path(data) / 'denylist.txt', normalizer=normalize_custom)


def _require_readable_denylist(denylist):
    from ..checks.engine import _PublicRefusal

    if denylist is not None and denylist.error:
        raise _PublicRefusal(tr('Не удалось прочитать локальный список запретов. Проверьте --denylist-file и права чтения.',
                                'Could not read the local denylist. Check --denylist-file and read permissions.'), 'E_VALIDATION_FIELD')


def _local_normalizer(allow_private, *, cache_canonical=True, batch=None):
    """Reuse successful parses within one input set. Always reapply the denylist
    and account for each row, even across files and database commits.
    """
    from ..checks.engine import LOCAL_PARSE_CACHE, normalize, normalize_custom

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
    from ..checks.engine import normalize_custom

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
                           r'(?::|(?=[\s,;|<])\s*+(?:</t[dh]>\s*<t[dh][^>]*>\s*+|[,;|]\s*+)?)(\d{2,5})(?!\d)', re.I)


def loose_addresses(line):
    """Every proxy-looking address in a line of arbitrary text."""
    return [f'{(scheme or "http").lower()}://{host}:{port}' for scheme, host, port in LOOSE_ADDRESS.findall(line)]


def _input_fingerprint(index, denylist, allow_private, detect, line_limit, max_candidates):
    rules = ['local-v1', index, denylist.digest, allow_private, detect, line_limit, max_candidates]
    return hashlib.sha256(json.dumps(rules).encode())


async def _read_input_proof(handle, fingerprint, size, expired):
    """Hash a bounded number of bytes, yielding between blocks for a stop signal."""
    from ..checks.engine import asyncio

    proof = fingerprint.copy()
    remaining = size
    last = b''
    while remaining:
        chunk = handle.buffer.read(min(remaining, 256 * 1024))
        if not chunk:
            return None, last
        proof.update(chunk)
        last = chunk[-1:]
        remaining -= len(chunk)
        if remaining:
            await asyncio.sleep(0)
            if expired():
                return None, last
    return proof, last


async def _matches_local_input(handle, fingerprint, size, expected, expired):
    """Verify on the same descriptor used for parsing if the proof fails."""
    from ..checks.engine import _read_input_proof

    proof, _ = await _read_input_proof(handle, fingerprint, size, expired)
    if proof is not None and not handle.buffer.read(1) and proof.hexdigest() == expected:
        return True
    handle.seek(0)
    return False


async def _resume_cli_input(handle, fingerprint, cursor, index, size, expired):
    """Resume only complete lines. A new suffix can be read under the original limits."""
    from ..checks.engine import _read_input_proof

    offset = cursor['offset']
    if cursor['index'] != index or offset > size:
        return 0, fingerprint
    proof, last = await _read_input_proof(handle, fingerprint, offset, expired)
    # A formerly bare CR may have become the first byte of a CRLF pair.
    boundary = last == b'\n' or (last == b'\r' and handle.buffer.read(1) != b'\n')
    if proof is not None and boundary and proof.hexdigest() == cursor['digest']:
        handle.seek(offset)
        return offset, proof
    handle.seek(0)
    return 0, fingerprint
