"""Find a working CDN address for a node that already sits behind that CDN.

A CDN serves a domain from every address it owns, so when one is blocked another
still leads to the same server. `sample` takes addresses from the published ranges,
`scan` proves that they serve the node's domain, `apply` puts one into the node.

The probe copies what Mihomo v1.19.35 sends for the same node: its TLS name, ALPN,
Host, path and User-Agent. It never sends the account. A plain Python handshake has
no ECH and no browser fingerprint, so a network that filters by those can answer the
probe and the core differently, and a domain hidden by ECH is shown (`reveals_name`).
The probe goes where the system routes it: with a TUN on it would test the tunnel.
"""
from __future__ import annotations

import asyncio
import base64
from dataclasses import asdict, dataclass, field
import datetime
from functools import lru_cache
import hashlib
import ipaddress
import json
import os
import random
import re
import socket
import ssl
import statistics
import time
from urllib.parse import parse_qsl, quote, unquote, urlencode

import httpx

from .. import pace
from .model import UnblockError, host as _host


MAX_ADDRESSES = 1000
MAX_CONCURRENCY = 32
MAX_RATE = 50
MAX_ATTEMPTS = 10
MAX_TIMEOUT = 30
MAX_RANGES = 5000
#: An address that loses this share of its attempts, or more, is not `ok`.
MAX_LOSS = 0.5

_LIST_BYTES = 1 << 20
_HEAD_BYTES = 1 << 16
#: One address per block first. Providers announce and networks filter whole blocks.
_BLOCK = {4: 24, 6: 48}
#: A shorter prefix is not a CDN range, and sampling it would scan strangers.
_SHORTEST = {4: 8, 6: 16}
#: How long a gRPC answer without trailers may delay the verdict.
_TRAILERS = 1.0
#: HTTP/2 frames per connection: more than an answer needs, few enough for a flood of pings.
_FRAMES = 500


# --- published ranges and sampling --------------------------------------------------------------

def parse_ranges(values):
    """CIDR blocks or single addresses, from a list or from text a person pasted."""
    if isinstance(values, str):
        lines = (line.partition('#')[0] for line in values.splitlines())
        values = [item for line in lines for item in re.split(r'[\s,;]+', line) if item]
    result = {}
    for value in values:
        try:
            network = ipaddress.ip_network(str(value).strip(), strict=False)
        except ValueError:
            raise UnblockError('cdn_invalid_range') from None
        if (network.prefixlen < _SHORTEST[network.version] or network.is_multicast
                or network.is_unspecified or network.is_reserved):
            raise UnblockError('cdn_invalid_range')
        result[str(network)] = None
        if len(result) > MAX_RANGES:
            raise UnblockError('cdn_too_many_ranges')
    if not result:
        raise UnblockError('cdn_no_ranges')
    return tuple(result)


@dataclass(frozen=True)
class Ranges:
    """A dated copy of a provider's own list."""

    provider: str
    checked: str                        # ISO date on which the official list was read
    networks: tuple = field(repr=False)

    def family(self, version):
        return tuple(item for item in self.networks if (':' in item) == (version == 6))

    @property
    def v4(self):
        return self.family(4)

    @property
    def v6(self):
        return self.family(6)

    def record(self):
        return dict(asdict(self), networks=list(self.networks))

    @classmethod
    def restore(cls, record):
        """The reverse of `record`, for a refreshed list the application stored."""
        try:
            provider, checked, networks = record['provider'], record['checked'], record['networks']
            datetime.date.fromisoformat(checked)
        except (KeyError, TypeError, ValueError):
            raise UnblockError('cdn_list_invalid') from None
        if type(provider) is not str or provider not in LISTS or type(networks) is not list:
            raise UnblockError('cdn_list_invalid')
        return cls(provider, checked, _official(networks))


#: Official lists. Gcore's 1800 single addresses change often: they are only used fresh.
LISTS = {
    'cloudflare': ('https://www.cloudflare.com/ips-v4', 'https://www.cloudflare.com/ips-v6'),
    'fastly': ('https://api.fastly.com/public-ip-list',),
    'gcore': ('https://api.gcore.com/cdn/public-ip-list',),
}

BUILTIN = {
    'cloudflare': Ranges('cloudflare', '2026-12-22', tuple(
        '173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18 108.162.192.0/18 '
        '190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15 104.16.0.0/13 '
        '104.24.0.0/14 172.64.0.0/13 131.0.72.0/22 2400:cb00::/32 2606:4700::/32 2803:f800::/32 '
        '2405:b500::/32 2405:8100::/32 2a06:98c0::/29 2c0f:f248::/32'.split())),
    'fastly': Ranges('fastly', '2026-12-22', tuple(
        '23.235.32.0/20 43.249.72.0/22 90.98.0.0/17 90.98.128.0/18 103.244.50.0/24 103.245.222.0/23 '
        '103.245.224.0/24 104.156.80.0/20 140.248.64.0/18 140.248.128.0/17 146.75.0.0/17 151.101.0.0/16 '
        '157.52.64.0/18 167.82.0.0/17 167.82.128.0/20 167.82.160.0/20 167.82.224.0/20 172.111.64.0/18 '
        '185.31.16.0/22 199.27.72.0/21 199.232.0.0/16 2a04:4e40::/32 2a04:4e42::/31 2a04:4e44::/32'.split())),
}


#: Names that delivery networks give to their customers. Whoever has such a name stands at an address of the network.
_THEIR_NAMES = ('trycloudflare.com', 'workers.dev', 'pages.dev', 'cloudfront.net', 'fastly.net', 'gcdn.co')
_THEIR_NETWORKS = tuple(ipaddress.ip_network(item) for ranges in BUILTIN.values() for item in ranges.networks)


@lru_cache(4096)
def delivers(server):
    """Whether this address or name belongs to a delivery network. Nobody is asked: another name says nothing here."""
    try:
        address = ipaddress.ip_address(server)
    except ValueError:
        return server.lower().rstrip('.').endswith(tuple('.' + name for name in _THEIR_NAMES))
    return any(address in network for network in _THEIR_NETWORKS)


def _official(values):
    try:
        networks = parse_ranges(values)
    except UnblockError:
        raise UnblockError('cdn_list_invalid') from None
    # A captive portal or a broken copy must not redirect the scan into a private network.
    if not (all(ipaddress.ip_network(item).is_global for item in networks)
            and len({':' in item for item in networks}) == 2):
        raise UnblockError('cdn_list_invalid')
    return networks


def _list_items(provider, body):
    body = body.decode() if type(body) is bytes else body
    if type(body) is not str or len(body) > _LIST_BYTES:
        raise ValueError
    if provider == 'cloudflare':
        return body.split()
    data = json.loads(body)
    return [*data['addresses'], *data['ipv6_addresses' if provider == 'fastly' else 'addresses_v6']]


async def refresh(fetch, provider='cloudflare'):
    """The provider's current list as `Ranges`. `fetch` is `async (url) -> bytes | str`.

    The caller stores `Ranges.record()` and falls back to BUILTIN when this fails.
    """
    if provider not in LISTS:
        raise UnblockError('cdn_unknown_provider')
    items = []
    for url in LISTS[provider]:
        try:
            body = await fetch(url)
        except UnblockError:
            raise
        except Exception:
            raise UnblockError('cdn_list_unavailable') from None
        try:
            items += _list_items(provider, body)
        except (KeyError, RecursionError, TypeError, ValueError):
            raise UnblockError('cdn_list_invalid') from None
    return Ranges(provider, datetime.datetime.now(datetime.timezone.utc).date().isoformat(), _official(items))


class _Blocks:
    """Equal blocks (/24 or /48) covering the networks, addressable by index."""

    def __init__(self, networks, version):
        prefix, bits = _BLOCK[version], 32 if version == 4 else 128
        self.size, self.whole, partial = 1 << (bits - prefix), [], {}
        for network in networks:
            start = int(network.network_address)
            if network.prefixlen <= prefix:
                self.whole.append((start, 1 << (prefix - network.prefixlen)))
            else:
                partial.setdefault(start // self.size, []).append((start, network.num_addresses))
        self.partial = list(partial.values())
        self.count = sum(count for _, count in self.whole) + len(self.partial)
        self.make = ipaddress.IPv4Address if version == 4 else ipaddress.IPv6Address

    def spans(self, index):
        for start, count in self.whole:
            if index < count:
                # Without the network and broadcast addresses of the block.
                return [(start + index * self.size + 1, self.size - 2)]
            index -= count
        return self.partial[index]

    @property
    def capacity(self):
        return (sum(count for _, count in self.whole) * (self.size - 2)
                + sum(size for spans in self.partial for _, size in spans))


def _draw(rng, blocks, count):
    order = rng.sample(range(blocks.count), min(count, blocks.count))
    taken, used = {}, dict.fromkeys(order, 0)
    while len(taken) < count:
        for index in order:
            spans = blocks.spans(index)
            total = sum(size for _, size in spans)
            if used[index] == total or len(taken) == count:
                continue
            while True:
                offset = rng.randrange(total)
                for start, size in spans:
                    if offset < size:
                        break
                    offset -= size
                if start + offset not in taken:
                    break
            taken[start + offset] = None
            used[index] += 1
    return [str(blocks.make(value)) for value in taken]


def sample(ranges, count, seed=None):
    """`count` different addresses, each from its own /24 (IPv6: /48) while blocks last.

    Blocks are chosen uniformly, IPv4 and IPv6 in equal shares; small ranges return
    what they hold. Pass `Ranges.v4` unless the network and the core's `ipv6` option
    both allow IPv6. The IPv6 lists are mostly empty (BGP had 15% of Cloudflare's
    blocks on 2026-12-22), so blocks around a known working address do better.
    """
    if type(count) is not int or not 1 <= count <= MAX_ADDRESSES:
        raise UnblockError('cdn_invalid_limits')
    networks = [ipaddress.ip_network(item) for item in parse_ranges(getattr(ranges, 'networks', ranges))]
    four, six = (_Blocks(list(ipaddress.collapse_addresses(n for n in networks if n.version == version)), version)
                 for version in (4, 6))
    second = min(six.capacity, max(count // 2, count - four.capacity))
    rng = random.Random(seed)
    result = _draw(rng, four, min(four.capacity, count - second)) + _draw(rng, six, second)
    rng.shuffle(result)
    return result


# --- the node's request and its answer ----------------------------------------------------------

_TOKEN = re.compile(r"[A-Za-z0-9!#$%&'*+.^_`|~-]+")
_CONTROL = re.compile(r'[\x00-\x1f\x7f]')
_BROWSER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
            'Chrome/151.0.0.0 Safari/537.36')
#: Short names that the core replaces in XHTTP headers. Any browser will do for the probe.
_AGENTS = {**dict.fromkeys(('chrome', 'edge', 'firefox', 'safari'), _BROWSER), 'curl': 'curl/8.22.0'}
_GRPC_AGENT = 'grpc-go/1.36.0'
#: Set by the probe itself, or meaningless in a request without a body.
_OWN_HEADERS = frozenset(
    'host connection upgrade sec-websocket-key sec-websocket-version content-length transfer-encoding te '
    'content-type trailer access-control-request-method keep-alive proxy-connection'.split())


@dataclass(frozen=True, repr=False)
class _Target:
    """What one node's core would ask the CDN for. Paths can be private, hence no repr."""

    transport: str                      # 'ws', 'httpupgrade', 'grpc' or 'xhttp'
    port: int
    sni: str
    host: str                           # the Host header or :authority
    path: str
    headers: tuple
    http2: bool
    alpn: tuple                         # what to offer in TLS


def _domain(value):
    """The DNS name in `name` or `name:port`; None for an address or a bad name."""
    if type(value) is not str:
        return None
    try:
        name = _host(re.sub(r':\d{1,5}$', '', value) if value.count(':') == 1 else value).rstrip('.')
        ipaddress.ip_address(name)
    except ValueError:
        return name if '.' in name else None
    except UnblockError:
        pass
    return None


def _dict(value):
    if value is not None and type(value) is not dict:
        raise UnblockError('invalid_field')
    return value or {}


def _text(value):
    text = '' if value is None else str(value)
    if type(value) not in (str, int, type(None)) or _CONTROL.search(text):
        raise UnblockError('invalid_field')
    return text


def _name_field(node):
    return 'sni' if node.kind == 'trojan' else 'servername'


def _names(node):
    """(TLS name, Host) as the core derives them, both from the domain the node was made for."""
    server, sni, host = node.server, node.options.get(_name_field(node)), None
    if node.transport == 'ws':
        headers = _dict(_dict(node.options.get('ws-opts')).get('headers'))
        host = next((value for key, value in headers.items() if key.lower() == 'host' and value), None)
        sni = sni or (host if node.kind != 'trojan' else None) or server
        # Without a header VLESS and VMess send the server field, Trojan sends its TLS name.
        host = host or (sni if node.kind == 'trojan' or not _domain(server) else server)
    else:
        sni = sni or server
        if node.transport == 'xhttp':
            host = _dict(node.options.get('xhttp-opts')).get('host')
        host = host or sni
    return sni, host


def _ws_path(raw):
    """Path and query of the upgrade. `ed` is a client setting that the core removes."""
    raw = raw.partition('#')[0]
    path, _, query = raw.partition('?')
    pairs = parse_qsl(query, keep_blank_values=True)
    if any(key == 'ed' and value.isdigit() for key, value in pairs):
        query = urlencode(sorted((pair for pair in pairs if pair[0] != 'ed'), key=lambda pair: pair[0]))
    return _escaped(unquote(path)) + (f'?{quote(query, safe="%=&/:;,@+$!*()~?")}' if query else '')


def _escaped(path):
    return quote(path if path.startswith('/') else '/' + path, safe='/:@&=+$,;~')


def _xhttp_path(options):
    path = _text(options.get('path')) or '/'
    in_path = any((options.get(key) or 'path') == 'path' for key in ('session-placement', 'seq-placement'))
    return _escaped(path + '/' if in_path and not path.endswith('/') else path)


def _offer(node, http2):
    """ALPN as the core offers it: fixed, except for Trojan over WebSocket without a browser fingerprint."""
    names = node.options.get('alpn')
    if (http2 or node.kind != 'trojan' or names is None
            or node.options.get('client-fingerprint') not in (None, '', 'none')):
        return ('h2',) if http2 else ('http/1.1',)
    if type(names) is list and all(type(n) is str and n.isascii() and 0 < len(n) < 256 for n in names):
        return tuple(names)
    raise UnblockError('invalid_field')


def _target(node):
    """The probe for this node, or UnblockError when a CDN address cannot be chosen for it."""
    transport, options = node.transport, node.options
    if (node.kind not in ('vless', 'vmess', 'trojan') or node.security != 'tls'
            or transport not in ('ws', 'grpc', 'xhttp') or (transport == 'xhttp' and node.kind != 'vless')):
        raise UnblockError('cdn_not_eligible')
    settings = _dict(options.get(f'{transport}-opts'))
    sni, host = _names(node)
    if not _domain(sni) or not _domain(host):
        raise UnblockError('cdn_not_eligible')
    alpn, extra, http2 = options.get('alpn'), {}, transport != 'ws'
    if transport == 'xhttp':
        if alpn == ['h3']:              # QUIC: a TCP answer says nothing about UDP
            raise UnblockError('cdn_not_eligible')
        path, http2, extra = _xhttp_path(settings), alpn != ['http/1.1'], _dict(settings.get('headers'))
    elif transport == 'ws':
        path, extra = _ws_path(_text(settings.get('path'))), _dict(settings.get('headers'))
        if settings.get('v2ray-http-upgrade'):
            transport = 'httpupgrade'
    else:
        service = _text(settings.get('grpc-service-name')) or 'GunService'
        path = service if service.startswith('/') else f'/{service}/Tun'
        extra = {'User-Agent': _text(settings.get('grpc-user-agent')) or _GRPC_AGENT}
    headers = {}
    for key, value in extra.items():
        if not _TOKEN.fullmatch(key):
            raise UnblockError('invalid_field')
        if key.lower() not in _OWN_HEADERS:
            headers[key.lower()] = _text(value)
    go = f'Go-http-client/{2.0 if http2 else 1.1}'
    if transport == 'xhttp':
        agent = headers.get('user-agent', 'chrome')
        headers['user-agent'] = dict(_AGENTS, golang=go).get(agent, agent)
    headers.setdefault('user-agent', go)
    if len(path) + sum(len(k) + len(v) for k, v in headers.items()) > 12000:
        raise UnblockError('invalid_field')
    host = _text(host) if host.isascii() else _domain(host)
    return _Target(transport, node.port, _domain(sni), host, path, tuple(headers.items()), http2,
                   _offer(node, http2))


def eligible(node):
    """Can another CDN address serve this node: TLS, a CDN transport and a domain."""
    try:
        return bool(_target(node))
    except UnblockError:
        return False


def reveals_name(node):
    """The node hides its domain with ECH and the probe cannot: ask the user before a scan."""
    return bool(_dict(node.options.get('ech-opts')).get('enable'))


def _fields(target):
    """Method and headers of the request that proves the node's server is behind the edge."""
    if target.transport == 'grpc':
        return 'POST', [('content-type', 'application/grpc'), ('te', 'trailers')]
    # Xray and Mihomo answer a preflight after checking Host and path, before a session exists.
    origin = [] if 'origin' in dict(target.headers) else [('origin', f'https://{target.host}')]
    return 'OPTIONS', [*origin, ('access-control-request-method', 'POST')]


def _http1_request(target, key):
    if target.transport in ('ws', 'httpupgrade'):
        method, fields = 'GET', [('Connection', 'Upgrade'), ('Upgrade', 'websocket')]
        if target.transport == 'ws':
            fields += [('Sec-WebSocket-Version', '13'), ('Sec-WebSocket-Key', key)]
    else:
        method, fields = _fields(target)
    lines = [f'{method} {target.path} HTTP/1.1', f'Host: {target.host}']
    lines += [f'{name}: {value}' for name, value in (*target.headers, *fields)]
    return ('\r\n'.join(lines) + '\r\n\r\n').encode()


async def _http1(reader, writer, target, key, _limit):
    writer.write(_http1_request(target, key))
    await writer.drain()
    while True:
        lines = (await reader.readuntil(b'\r\n\r\n')).decode('latin-1').split('\r\n')
        match = re.match(r'HTTP/1\.[01] (\d{3})(?: |$)', lines[0])
        if not match:
            raise ValueError
        headers = {}
        for line in lines[1:]:
            name, _, value = line.partition(':')
            headers.setdefault(name.strip().lower(), value.strip())
        status = int(match[1])
        if status == 101 or status >= 200:      # skip 100 Continue and 103 Early Hints
            return status, headers, time.perf_counter()


#: RFC 7541, appendix B: a canonical code, defined by symbols per length. No header read here needs more.
_HUFFMAN_LENGTHS = {
    5: b'012aceiost', 6: b' %-./3456789=A_bdfghlmnpru', 7: b':BCDEFGHIJKLMNOPQRSTUVWYjkqvwxyz',
    8: b'&*,;XZ', 10: b'!"()?', 11: b"'+|", 12: b'#>', 13: b'\x00$@[]~', 14: b'^}', 15: b'<`{',
    19: b'\\\xc3\xd0'}


def _huffman_table():
    table, code, previous = {}, 0, 5
    for length, symbols in _HUFFMAN_LENGTHS.items():
        code, previous = code << length - previous, length
        for symbol in symbols:
            table[length, code] = symbol
            code += 1
    return table


_HUFFMAN = _huffman_table()
#: The rows of RFC 7541, appendix A, that a response uses and the verdict reads.
_STATIC = {8: (':status', '200'), 9: (':status', '204'), 10: (':status', '206'), 11: (':status', '304'),
           12: (':status', '400'), 13: (':status', '404'), 14: (':status', '500'),
           20: ('access-control-allow-origin', ''), 31: ('content-type', ''), 54: ('server', '')}


class _Hpack:
    """Header decoder for one connection. Unknown static names and rare symbols become ''."""

    def __init__(self):
        self.dynamic = []

    def _entry(self, index):
        if not index:
            raise ValueError
        return self.dynamic[index - 62] if index > 61 else _STATIC.get(index, ('', ''))

    def decode(self, block):
        position, result = 0, []

        def number(bits):
            nonlocal position
            limit = (1 << bits) - 1
            value = block[position] & limit
            position += 1
            if value < limit:
                return value
            for shift in range(0, 29, 7):
                byte = block[position]
                position += 1
                value += (byte & 127) << shift
                if byte < 128:
                    return value
            raise ValueError

        def string():
            nonlocal position
            coded = block[position] & 128
            size = number(7)
            raw = block[position:position + size]
            position += size
            if len(raw) != size:
                raise ValueError
            return _unhuffman(raw) if coded else raw.decode('latin-1')

        while position < len(block):
            first = block[position]
            if first & 128:
                result.append(self._entry(number(7)))
            elif first & 0xe0 == 0x20:
                number(5)               # a smaller table only drops entries that are not referenced
            else:
                index = number(6 if first & 64 else 4)
                name = self._entry(index)[0] if index else string()
                result.append((name, string()))
                if first & 64:
                    # The default table of 4096 bytes holds 128 entries of 32 bytes at most.
                    self.dynamic = [result[-1], *self.dynamic[:127]]
        return result


def _unhuffman(raw):
    result, code, length = bytearray(), 0, 0
    for byte in raw:
        for shift in range(7, -1, -1):
            code, length = code << 1 | byte >> shift & 1, length + 1
            symbol = _HUFFMAN.get((length, code))
            if symbol is not None:
                result.append(symbol)
                code = length = 0
            elif length > 19:
                return ''
    return result.decode('latin-1')


_DATA, _HEADERS, _RESET, _SETTINGS, _PING, _GOAWAY, _CONTINUATION = 0, 1, 3, 4, 6, 7, 9
_END_STREAM = _ACK = 1
_END_HEADERS, _PADDED, _PRIORITY = 4, 8, 32


def _frame(kind, flags, stream, body=b''):
    return len(body).to_bytes(3, 'big') + bytes((kind, flags)) + stream.to_bytes(4, 'big') + body


def _literal(value):
    raw = value.encode()
    if len(raw) < 127:
        return bytes((len(raw),)) + raw
    rest, size = len(raw) - 127, bytearray(b'\x7f')
    while rest > 127:
        size.append(rest & 127 | 128)
        rest >>= 7
    return bytes((*size, rest)) + raw


def _http2_request(target):
    method, fields = _fields(target)
    fields = [(':method', method), (':scheme', 'https'), (':authority', target.host), (':path', target.path),
              *target.headers, *fields]
    block = b''.join(b'\0' + _literal(name) + _literal(value) for name, value in fields)
    # No header table and no push: a request with a finished body, one stream.
    settings = b'\x00\x01\x00\x00\x00\x00' + b'\x00\x02\x00\x00\x00\x00'
    return (b'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n' + _frame(_SETTINGS, 0, 0, settings)
            + _frame(_HEADERS, _END_HEADERS | _END_STREAM, 1, block))


class _Stream:
    """Reads the header blocks of stream 1 and keeps the connection answered."""

    def __init__(self, reader, writer):
        self.reader, self.writer, self.hpack, self.left = reader, writer, _Hpack(), _FRAMES

    async def _next(self):
        self.left -= 1
        head = await self.reader.readexactly(9)
        size = int.from_bytes(head[:3], 'big')
        if size > 16384 or self.left < 0:
            raise ValueError
        body = await self.reader.readexactly(size)
        return head[3], head[4], int.from_bytes(head[5:], 'big') & 0x7fffffff, body

    async def headers(self):
        """(headers, stream ended) of the next block; an empty block for data that ends it."""
        block, ended = None, False
        while True:
            kind, flags, stream, body = await self._next()
            if kind == _SETTINGS and not flags & _ACK:
                self.writer.write(_frame(_SETTINGS, _ACK, 0))
            elif kind == _PING and not flags & _ACK:
                self.writer.write(_frame(_PING, _ACK, 0, body))
            elif kind == _GOAWAY and int.from_bytes(body[:4], 'big') & 0x7fffffff < 1:
                raise ConnectionResetError
            elif stream != 1:
                continue
            elif kind == _RESET:
                raise ConnectionResetError
            elif kind == _DATA and flags & _END_STREAM:
                return {}, True
            elif kind == _HEADERS:
                padding = body[0] if flags & _PADDED else 0
                start = (1 if flags & _PADDED else 0) + (5 if flags & _PRIORITY else 0)
                block, ended = body[start:len(body) - padding], bool(flags & _END_STREAM)
            elif kind == _CONTINUATION and block is not None:
                block += body
            if kind in (_HEADERS, _CONTINUATION) and block is not None:
                if len(block) > _HEAD_BYTES:
                    raise ValueError
                if flags & _END_HEADERS:
                    return dict(self.hpack.decode(block)), ended


async def _http2(reader, writer, target, _key, limit):
    writer.write(_http2_request(target))
    await writer.drain()
    stream = _Stream(reader, writer)
    while True:
        headers, ended = await stream.headers()
        status = headers.get(':status', '')
        if not re.fullmatch(r'[1-5]\d\d', status):
            raise ValueError
        if status[0] != '1':
            break
    answered = time.perf_counter()
    if target.transport == 'grpc' and status == '200' and not ended:
        # The gRPC result can come in trailers. A server without them has said enough, so the limit
        # of the attempt ends only this wait. Two timers close together may fire at once.
        until = min(asyncio.get_running_loop().time() + _TRAILERS, limit.when())
        limit.reschedule(None)
        try:
            async with asyncio.timeout_at(until):
                while not ended:
                    more, ended = await stream.headers()
                    headers = {**more, **headers}
        except (TimeoutError, asyncio.IncompleteReadError, ConnectionError):
            pass
    return int(status), headers, answered


#: What Xray, Mihomo, grpc-go and nginx return when the domain's server got the
#: request but has no node at this path. 403 is left out: that is how a CDN itself refuses.
REFUSALS = frozenset({400, 404, 405, 415, 426})


def _verdict(target, status, headers, key):
    if target.transport in ('ws', 'httpupgrade'):
        # The core compares both values as a whole, so a list in Connection fails there too.
        upgraded = (status == 101 and headers.get('upgrade', '').lower() == 'websocket'
                    and headers.get('connection', '').lower() == 'upgrade')
        accept = hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode(),
                              usedforsecurity=False).digest()
        if upgraded and (target.transport == 'httpupgrade'
                         or headers.get('sec-websocket-accept') == base64.b64encode(accept).decode()):
            return 'ok'
    elif target.transport == 'grpc':
        if status == 200 and headers.get('content-type', '').startswith('application/grpc'):
            result = headers.get('grpc-status', '0')
            # 4 and 14 are how a CDN reports an origin it cannot reach.
            return 'ok' if result == '0' else 'answer' if result in ('4', '14') else 'refused'
    elif status == 200 and ('access-control-allow-methods' in headers or 'x-padding' in headers):
        return 'ok'
    return 'refused' if status in REFUSALS and 'cf-mitigated' not in headers else 'answer'


# --- scanning -----------------------------------------------------------------------------------

@dataclass(frozen=True)
class Edge:
    """One checked address.

    `latency_ms` is the median time from opening the connection to the answer of
    the node's own server, so it includes the way from the CDN to that server.
    `code`: `ok` the node's transport answered; `refused` the domain answers here
    but has no node at the path (still `ok=True`: the address is right, the path or
    the server is not); `unreachable` no TCP connection; `tls` the handshake was cut,
    typical for filtering by name; `certificate` not a certificate of the domain;
    `alpn` not the HTTP version that the transport needs; `silent` no answer after
    TLS; `answer` some other answer, given in `status`.
    """

    address: str
    latency_ms: float | None
    loss: float
    ok: bool
    code: str = 'ok'
    status: int | None = None

    def record(self):
        return asdict(self)


def _rank(edge):
    return not edge.ok, edge.code != 'ok', edge.loss, edge.latency_ms or 0


class _Pace:
    """Spaces connection starts evenly, over all workers."""

    def __init__(self, rate):
        self.gap, self.due = 1 / rate, 0.0

    async def turn(self):
        now = asyncio.get_running_loop().time()
        start = max(now, self.due)
        self.due = start + self.gap
        if start > now:
            await asyncio.sleep(start - now)


async def _attempt(target, address, context, timeout):
    """(code, HTTP status, milliseconds) of one connection, which is closed on every way out."""
    loop, key = asyncio.get_running_loop(), base64.b64encode(os.urandom(16)).decode()
    if pace.outside(address):
        await pace.CURRENT.turn(urgent=True)
    # The clock of the loop has steps of 16 ms on Windows before Python 3.13.
    began, stage, sock, writer = time.perf_counter(), 'unreachable', None, None
    # The Windows loop takes an IPv6 address only with its flow and scope.
    family, more = (socket.AF_INET6, (0, 0)) if ':' in address else (socket.AF_INET, ())
    try:
        sock = socket.socket(family, socket.SOCK_STREAM)
        sock.setblocking(False)
        async with asyncio.timeout(timeout) as limit:
            async with pace.dialing(address):
                await loop.sock_connect(sock, (address, target.port, *more))
            stage = 'tls'
            reader, writer = await asyncio.open_connection(
                sock=sock, ssl=context, server_hostname=target.sni, limit=_HEAD_BYTES)
            chosen = writer.get_extra_info('ssl_object').selected_alpn_protocol()
            if (chosen == 'h2') != target.http2:
                return 'alpn', None, None
            stage = 'silent'
            speak = _http2 if target.http2 else _http1
            status, headers, answered = await speak(reader, writer, target, key, limit)
        return _verdict(target, status, headers, key), status, (answered - began) * 1000
    except ssl.SSLCertVerificationError:
        return 'certificate', None, None
    except (OSError, asyncio.IncompleteReadError):      # OSError covers timeouts and TLS alerts
        return stage, None, None
    except (ValueError, IndexError, asyncio.LimitOverrunError):
        return 'answer', None, None
    finally:
        if writer is not None:
            writer.transport.abort()
        if sock is not None:
            sock.close()


async def _measure(target, address, context, attempts, timeout, pace, patient):
    times, good, bad = [], (None, None), (None, None)       # (code, status)
    for made in range(1, attempts + 1):
        await pace.turn()
        code, answer, spent = await _attempt(target, address, context, timeout)
        if code in ('ok', 'refused'):
            times.append(spent)
            if good[0] != 'ok':
                good = code, answer
        else:
            bad = code, answer
            # A blocked address must not cost all attempts, and a wrong answer will not change.
            if not times and (not patient or code in ('certificate', 'alpn', 'answer')):
                break
    loss = (made - len(times)) / made
    ok = loss < MAX_LOSS
    return Edge(address, round(statistics.median(times), 1) if times else None, round(loss, 3), ok,
                *(good if ok else bad))


def _number(value, low, high, kinds=(int,)):
    if type(value) not in kinds or not low <= value <= high:
        raise UnblockError('cdn_invalid_limits')


def _addresses(values):
    result = {}
    for value in values:
        try:
            address = ipaddress.ip_address(value.address if isinstance(value, Edge) else value)
        except ValueError:
            raise UnblockError('cdn_invalid_address') from None
        if address.is_multicast or address.is_unspecified or '%' in str(address):
            raise UnblockError('cdn_invalid_address')
        result[str(address)] = None
        if len(result) > MAX_ADDRESSES:
            raise UnblockError('cdn_too_many_addresses')
    return list(result)


def _trust(context, target):
    context = context or httpx.create_ssl_context()
    if context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname:
        raise ValueError('the scan needs a context that verifies certificates')
    context.set_alpn_protocols(list(target.alpn))
    return context


async def _run(node, addresses, concurrency, rate, attempts, timeout, want, on_progress, context, patient):
    target = _target(node)
    _number(concurrency, 1, MAX_CONCURRENCY)
    _number(attempts, 1, MAX_ATTEMPTS)
    _number(want, 1, MAX_ADDRESSES)
    _number(rate, 0.1, MAX_RATE, (int, float))
    _number(timeout, 0.05, MAX_TIMEOUT, (int, float))
    addresses = _addresses(addresses)
    if not addresses:
        return []
    context, pace, queue = _trust(context, target), _Pace(rate), iter(addresses)
    edges, found = [], 0

    async def worker():
        nonlocal found
        for address in queue:
            edge = await _measure(target, address, context, attempts, timeout, pace, patient)
            edges.append(edge)
            found += edge.ok
            if on_progress is not None:
                on_progress(len(edges), len(addresses), found)
            if found >= want:
                return

    tasks = {asyncio.create_task(worker()) for _ in range(min(concurrency, len(addresses)))}
    pending = tasks
    try:
        while pending and found < want:
            done, pending = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    return sorted(edges, key=_rank)


async def scan(node, addresses, *, concurrency=16, rate=30, attempts=3, timeout=3, want=10,
               on_progress=None, context=None):
    """Check addresses of the node's CDN and return every checked one, best first.

    Each attempt opens a connection, verifies the certificate of the node's domain
    (also for a node with `skip-cert-verify`: a CDN has a public certificate) and
    asks for the node's own path. An address that fails at once is not retried. The
    scan ends when `want` addresses are `ok`; cancelling it closes all connections.
    `on_progress(checked, total, found)` is called after each address. `context` is
    an SSLContext with extra trust for this scan alone; its ALPN list is set here.
    """
    return await _run(node, addresses, concurrency, rate, attempts, timeout, want, on_progress, context, False)


async def keep_best(node, saved, addresses=(), *, want=10, enough=3, concurrency=16, rate=30, attempts=3,
                    timeout=3, on_progress=None, context=None):
    """The working addresses, saved ones first: a new search runs only when it is needed.

    `saved` holds addresses or `Edge`s of earlier scans; each gets all its attempts.
    When fewer than `enough` still work, `addresses` (a list, or a function that makes
    one) is scanned for the rest. Returns up to `want` edges, all `ok`.
    """
    _number(want, 1, MAX_ADDRESSES)
    _number(enough, 1, MAX_ADDRESSES)
    limits = dict(concurrency=concurrency, rate=rate, attempts=attempts, timeout=timeout,
                  on_progress=on_progress, context=context)
    saved = _addresses(saved)
    good = [edge for edge in await _run(node, saved, want=want, patient=True, **limits) if edge.ok]
    if len(good) < min(enough, want):
        fresh = [item for item in _addresses(addresses() if callable(addresses) else addresses)
                 if item not in saved]
        good += [edge for edge in await scan(node, fresh, want=want - len(good), **limits) if edge.ok]
    return sorted(good, key=_rank)[:want]


def apply(node, edge):
    """The same node through `edge`. Only `server` changes.

    The core derives a missing TLS name and Host from `server`, so the original
    domain is written into those fields first; values the node has stay as they are,
    but an `ip-version` that forbids the family of the new address is removed.
    """
    _target(node)
    address, = _addresses([edge])
    if not edge.ok:
        raise UnblockError('cdn_edge_not_verified')
    sni, host = _names(node)
    other_family = node.options.get('ip-version') == ('ipv4' if ':' in address else 'ipv6')
    name, changes = _name_field(node), {'ip-version': None} if other_family else {}
    implicit = not node.options.get(name)
    if implicit:
        changes[name] = _domain(sni)
    if node.transport == 'ws':
        options = dict(_dict(node.options.get('ws-opts')))
        headers = dict(_dict(options.get('headers')))
        if not any(key.lower() == 'host' and value for key, value in headers.items()):
            options['headers'] = {**{k: v for k, v in headers.items() if k.lower() != 'host'}, 'Host': host}
            changes['ws-opts'] = options
    elif node.transport == 'xhttp':
        options = dict(_dict(node.options.get('xhttp-opts')))
        download = dict(_dict(options.get('download-settings')))
        if download.get('server'):
            if str(download['server']).lower() == node.server and not download.get('reality-opts'):
                download['server'] = address    # the same blocked address
            elif implicit and not download.get('servername'):
                download['servername'] = download['server']     # or it would inherit ours
            changes['xhttp-opts'] = dict(options, **{'download-settings': download})
    return node.replace(server=address, **changes)
