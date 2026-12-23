"""How the first bytes of a connection are cut and sent.

A strategy never changes what the server application reads. It changes TCP
segment borders, TLS record borders, segment order or adds one urgent byte that
the receiving TCP stack takes out of the stream. The only visible change is the
letter case of the `Host` header name in plain HTTP, which is case-insensitive.

`plan` is pure and returns the steps. `transmit` performs them on a socket that
`connect` opened.
"""
from __future__ import annotations

import asyncio
from contextlib import contextmanager
from dataclasses import dataclass, field, fields
from functools import lru_cache, partial
import ipaddress
import re
import socket
import ssl
import sys

import h11

from proxy_workbench.base.socket_address import socket_address
from . import tls_hello
from ..nodes.model import UnblockError


POSITIONS = ('sni', 'sni_middle', 'host_end')
MAX_DELAY = 50
MAX_CUTS = 16
MAX_HEAD = 64 * 1024
SAMPLE = 32 * 1024              # some networks cut a connection after 16-20 KiB
_RAGGED = 12 * 1024
_CHUNK = 64 * 1024
_QUEUE_TIME = 50                # ms, how long a segment may wait inside the system
_URGENT = b'a'
_URGENT_LIMIT = 8 * 1024
_METHODS = (b'GET ', b'HEAD ', b'POST ', b'PUT ', b'DELETE ', b'OPTIONS ', b'PATCH ', b'TRACE ')
_HOST = re.compile(rb'\r\n(host)(:[ \t]*)(\[[^\]\r\n]*\]|[^\s:]+)', re.IGNORECASE)
# Registries below a country domain: in `site.co.uk` the owner's label is `site`.
_REGISTRY = frozenset((b'ac', b'co', b'com', b'edu', b'gob', b'gov', b'msk', b'ne', b'net', b'or', b'org', b'spb'))


def _positions(value):
    items = (value,) if type(value) in (str, int) else value
    if type(items) not in (tuple, list) or len(items) > MAX_CUTS:
        raise UnblockError('invalid_strategy')
    for item in items:
        if not (item in POSITIONS if type(item) is str else type(item) is int and 0 < item <= 65535):
            raise UnblockError('invalid_strategy')
    return tuple(dict.fromkeys(items))


@dataclass(frozen=True)
class Strategy:
    """One way to send the first flight. Invalid values raise UnblockError('invalid_strategy').

    split_at: TCP segment borders. 'sni' is the first byte of the host name,
        'sni_middle' is inside the owner's label, 'host_end' follows the name,
        a number counts bytes from the start of the flight.
    tls_records: True cuts one TLS record in the middle of the name. A tuple
        lists positions, where a number counts bytes of the handshake message.
    segments: cut the owner's part of the name into this many TCP segments.
    disorder: every second segment leaves with TTL 1 and is lost on the way, and
        the system sends it again after the later ones.
    oob: the first segment of a TLS flight ends with one urgent byte (MSG_OOB). Plain HTTP
        is only cut: some large sites read that byte as a part of the `Host` header.
    """

    name: str = ''
    split_at: tuple = ()
    tls_records: bool | tuple = False
    segments: int = 0
    delay_ms: int = 0
    disorder: bool = False
    oob: bool = False
    http_host_case: bool = False
    http_split_host: bool = False

    def __post_init__(self):
        records = self.tls_records
        object.__setattr__(self, 'split_at', _positions(self.split_at))
        object.__setattr__(self, 'tls_records', records if type(records) is bool else _positions(records) or False)
        flags = (self.disorder, self.oob, self.http_host_case, self.http_split_host)
        if (type(self.name) is not str or len(self.name) > 64 or not self.name.isprintable()
                or type(self.segments) is not int or not 0 <= self.segments <= MAX_CUTS
                or type(self.delay_ms) is not int or not 0 <= self.delay_ms <= MAX_DELAY
                or any(type(flag) is not bool for flag in flags)):
            raise UnblockError('invalid_strategy')

    def to_dict(self):
        """JSON data with the changed fields only."""
        result = {}
        for item in fields(self):
            value = getattr(self, item.name)
            if value != item.default:
                result[item.name] = list(value) if type(value) is tuple else value
        return result

    @classmethod
    def from_dict(cls, value):
        if type(value) is not dict or value.keys() - {item.name for item in fields(cls)}:
            raise UnblockError('invalid_strategy')
        return cls(**value)


#: From the least intrusive to the strongest. Disorder uses three segments with the
#: middle one lost: Linux and macOS resend exactly the lost segment, Windows resends
#: everything after the last confirmed byte, and even that never holds the whole name.
#: Record variants come late because some CDN front ends reject them. The urgent byte is
#: the last resort: about one handshake in twenty with large CDNs fails with it, so a
#: search can accept it and later connections still break now and then.
DEFAULTS = (
    Strategy('split', split_at=('sni_middle',), http_split_host=True),
    Strategy('split-first', split_at=(1, 'sni_middle'), delay_ms=5, http_host_case=True, http_split_host=True),
    Strategy('segments', segments=5, delay_ms=10, http_host_case=True),
    Strategy('disorder', split_at=('sni_middle', 'host_end'), disorder=True, http_host_case=True),
    Strategy('records', tls_records=True, http_host_case=True, http_split_host=True),
    Strategy('records-split', split_at=(1, 'sni_middle'), tls_records=('sni', 'sni_middle'), delay_ms=5,
             http_host_case=True),
    Strategy('records-disorder', split_at=('sni_middle', 'host_end'), tls_records=True, disorder=True,
             http_host_case=True),
    Strategy('records-segments', segments=6, tls_records=('sni', 'sni_middle', 'host_end'), delay_ms=20,
             http_host_case=True),
    Strategy('oob', split_at=('sni_middle',), oob=True, http_host_case=True),
    Strategy('records-oob', split_at=('sni_middle',), tls_records=('sni', 'sni_middle'), oob=True, delay_ms=5,
             http_host_case=True),
)


@dataclass(frozen=True)
class Step:
    """One send call. `lost` leaves with TTL 1, `urgent` carries one extra out-of-band byte."""

    data: bytes = field(repr=False)
    lost: bool = False
    urgent: bool = False
    wait: int = 0


def needs_more(data):
    """True while the first flight of a client is recognizable but not complete."""
    if len(data) >= MAX_HEAD:
        return False
    if any(data.startswith(method) or method.startswith(data) for method in _METHODS):
        return b'\r\n\r\n' not in data
    return tls_hello.missing(data)


def _owner(name):
    """Start of the owner's label and a cut inside it, so neither part holds the domain."""
    labels = name.rstrip(b'.').split(b'.')
    index = len(labels) - 2
    if index > 0 and len(labels[-1]) == 2 and labels[index].lower() in _REGISTRY:
        index -= 1
    index = max(index, 0)
    start = sum(len(label) + 1 for label in labels[:index])
    return start, start + max(1, len(labels[index]) // 2)


def _resolve(positions, name, at):
    """Turn named positions into offsets. `at` maps an index of the name to an offset."""
    result = {item for item in positions if type(item) is int}
    if name:
        named = {'sni': 0, 'sni_middle': _owner(name)[1], 'host_end': len(name)}
        result |= {at(named[item]) for item in positions if type(item) is str}
    return result


def _tls(data, hello, strategy):
    """The flight after record cutting, the name and its map to raw offsets."""
    name = hello.sni.encode() if hello.sni else b''
    if strategy.tls_records:
        places = ('sni_middle',) if strategy.tls_records is True else strategy.tls_records
        cuts = _resolve(places, name, lambda index: hello.sni_at + index)
        data = tls_hello.fragment(data, cuts)
        hello = tls_hello.parse(data)
    return data, name, lambda index: hello.raw(hello.sni_at + index)


def _http(data, strategy):
    end = data.find(b'\r\n\r\n')
    found = _HOST.search(data, 0, len(data) if end < 0 else end) if data.startswith(_METHODS) else None
    if not found:
        return data, b'', None
    if strategy.http_host_case:
        data = data[:found.start(1)] + b'hoSt' + data[found.end(1):]
    return data, found[3], lambda index: found.start(3) + index


def _cuts(strategy, name, at, http):
    cuts = _resolve(strategy.split_at, name, at)
    if not name:
        return cuts
    start, middle = _owner(name)
    if strategy.segments:
        size = len(name) - start
        cuts |= {at(start + size * index // strategy.segments) for index in range(1, strategy.segments)}
    if (http and strategy.http_split_host) or (strategy.oob and not cuts):
        cuts.add(at(middle))
    if strategy.disorder and len(cuts) < 2:
        cuts |= {at(middle), at(len(name))}
    return cuts


def plan(data, strategy):
    """Steps that send `data`. Bytes that are neither TLS nor HTTP go out in one piece."""
    data = bytes(data)
    if strategy is None:
        return (Step(data),)
    try:
        hello = tls_hello.parse(data)
    except tls_hello.NotHello:
        data, name, at = _http(data, strategy)
        http = True
        if not name:
            return (Step(data),)
    else:
        data, name, at = _tls(data, hello, strategy)
        http = False
    cuts = _cuts(strategy, name, at, http)
    edges = [0, *sorted(cut for cut in cuts if 0 < cut < len(data)), len(data)]
    last = len(edges) - 2
    steps = []
    for index, (start, stop) in enumerate(zip(edges, edges[1:])):
        # Adjacent lost segments could be merged into one when they are sent again.
        lost = strategy.disorder and index < last and index % 2 == (last > 1)
        steps.append(Step(data[start:stop], lost, strategy.oob and not http and index == 0 < last and not lost,
                          strategy.delay_ms if index else 0))
    return tuple(steps)


async def race(attempts, delay, discard=lambda result: None):
    """Start attempts one by one. A failure starts the next one at once, the first success wins."""
    waiting, running, winner, error = list(attempts), set(), None, OSError('no attempts')
    try:
        while waiting or running:
            if waiting:
                running.add(asyncio.ensure_future(waiting.pop(0)()))
            done, _ = await asyncio.wait(running, timeout=delay if waiting else None,
                                         return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                if task.exception() is None:
                    winner = task
                    return task.result()
                running.discard(task)
                error = task.exception()
        raise error
    finally:
        running.discard(winner)
        for task in running:
            task.cancel()
        for result in await asyncio.gather(*running, return_exceptions=True):
            if not isinstance(result, BaseException):
                discard(result)


#: Set while a virtual network card takes the traffic of the whole computer. It leads a socket past that card.
outside = None


async def _dial(address, port):
    sock = socket.socket(socket.AF_INET6 if ':' in address else socket.AF_INET, socket.SOCK_STREAM)
    try:
        if outside is not None and ipaddress.ip_address(address).is_global:
            outside(sock)
        sock.setblocking(False)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        await asyncio.get_running_loop().sock_connect(sock, socket_address(address, port))
    except BaseException:
        sock.close()
        raise
    return sock


async def connect(addresses, port, timeout):
    """A connected non-blocking socket. IPv4 first, the next address joins after 0.3 s."""
    order = [item for item in addresses if ':' not in item][:4] + [item for item in addresses if ':' in item][:2]
    async with asyncio.timeout(timeout):
        return await race([partial(_dial, item, port) for item in order], .3, socket.socket.close)


def network_key():
    """A label of the current network: the source addresses the system would use. Sends nothing."""
    parts = []
    for family, address in ((socket.AF_INET, '192.0.2.1'), (socket.AF_INET6, '2001:db8::1')):
        try:
            with socket.socket(family, socket.SOCK_DGRAM) as sock:
                sock.connect((address, 9))
                text = sock.getsockname()[0].partition('%')[0]
        except OSError:
            continue
        # The host part of an IPv6 address rotates, the network part stays.
        parts.append(text if family == socket.AF_INET else str(ipaddress.ip_network(f'{text}/64', strict=False)))
    return ' '.join(parts)


async def _gap(delay_ms):
    await asyncio.sleep(delay_ms / 1000)


def _send_now(sock, data, flags=0):
    try:
        return sock.send(data, flags)
    except (BlockingIOError, InterruptedError):
        return 0


@contextmanager
def _one_hop(sock):
    """TTL 1 for the segments sent inside the block. Later retransmissions use the restored value."""
    option = ((socket.IPPROTO_IPV6, socket.IPV6_UNICAST_HOPS) if sock.family == socket.AF_INET6
              else (socket.IPPROTO_IP, socket.IP_TTL))
    normal = sock.getsockopt(*option)
    sock.setsockopt(*option, 1)
    try:
        yield
    finally:
        sock.setsockopt(*option, normal)


def _queued(sock):
    """Bytes written on Linux that have not left yet: tcpi_notsent_bytes. Other systems send at once."""
    if not sys.platform.startswith('linux'):
        return 0
    return int.from_bytes(sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 148)[144:], sys.byteorder)


async def _departed(sock):
    """Wait until every written byte has left. Returns False when some stay in the queue.

    Linux holds a small segment back while the previous one is still inside the
    network card (tcp_autocorking, which TCP_NODELAY does not turn off). The next
    write would join the held segment, and it would leave with the TTL of that time.
    """
    for _ in range(_QUEUE_TIME):
        if not _queued(sock):
            return True
        await asyncio.sleep(.001)
    return not _queued(sock)


async def _lose(sock, step):
    """Send a segment that dies at the first router. Returns the accepted bytes and whether it was alone."""
    sent, alone = 0, False
    try:
        with _one_hop(sock):
            sent = _send_now(sock, step.data)
            alone = await _departed(sock)
    except OSError:
        if sent:                # the normal TTL could not be restored
            raise
    return sent, alone and sent == len(step.data)


def _urge(sock, step):
    """Send a segment with an urgent byte behind it. Returns how many bytes of the step were accepted."""
    if len(step.data) > _URGENT_LIMIT:
        return 0
    sent = _send_now(sock, step.data + _URGENT, socket.MSG_OOB)
    if 0 < sent <= len(step.data):
        # The mark would now point at a byte of the application.
        raise ConnectionAbortedError('partial urgent write')
    return min(sent, len(step.data))


async def transmit(sock, steps):
    """Send the steps on a connected non-blocking socket with TCP_NODELAY.

    Returns False when a trick was not possible and its bytes went out plainly.
    """
    loop, applied, last = asyncio.get_running_loop(), True, len(steps) - 1
    for index, step in enumerate(steps):
        if index:
            await _gap(step.wait)
        if step.lost:
            sent, done = await _lose(sock, step)
        elif step.urgent:
            sent = _urge(sock, step)
            done = sent == len(step.data)
        else:
            sent, done = _send_now(sock, step.data), True
        if sent < len(step.data):
            await loop.sock_sendall(sock, step.data[sent:])
        if index < last:
            done = await _departed(sock) and done
        applied = applied and done
    return applied


class TlsLink:
    """A TLS client over a raw socket, so the ClientHello can go through a strategy."""

    def __init__(self, sock, context, name, strategy):
        self._sock, self._strategy = sock, strategy
        self._in, self._out, self.received = ssl.MemoryBIO(), ssl.MemoryBIO(), 0
        self._tls = context.wrap_bio(self._in, self._out, server_hostname=name)

    async def _flush(self):
        if data := self._out.read():
            await transmit(self._sock, plan(data, self._strategy))

    async def _pump(self):
        await self._flush()
        data = await asyncio.get_running_loop().sock_recv(self._sock, _CHUNK)
        if not data:
            raise EOFError
        self.received += len(data)
        self._in.write(data)

    async def handshake(self):
        while True:
            try:
                self._tls.do_handshake()
                return await self._flush()
            except ssl.SSLWantReadError:
                await self._pump()

    async def write(self, data):
        self._tls.write(data)
        await self._flush()

    async def read(self):
        """Decrypted bytes, b'' after a proper end. EOFError when the peer only closed TCP."""
        while True:
            try:
                return self._tls.read(_CHUNK)
            except ssl.SSLZeroReturnError:
                return b''
            except ssl.SSLWantReadError:
                await self._pump()


async def sample(link, host, timeout, progress):
    """GET / and up to 32 KiB of the body. Raises h11.RemoteProtocolError on a broken response."""
    parser = h11.Connection(h11.CLIENT, max_incomplete_event_size=_CHUNK)
    headers = [('Host', host), ('User-Agent', 'Mozilla/5.0'), ('Accept', '*/*'),
               ('Accept-Encoding', 'identity'), ('Connection', 'close')]
    await link.write(parser.send(h11.Request(method='GET', target='/', headers=headers))
                     + parser.send(h11.EndOfMessage()))
    ragged = False
    while progress['bytes'] < SAMPLE:
        event = parser.next_event()
        if event is h11.NEED_DATA:
            try:
                async with asyncio.timeout(timeout):
                    data = await link.read()
            except EOFError:
                data, ragged = b'', True
                if progress['stage'] == 'http':
                    raise
            parser.receive_data(data)
        elif isinstance(event, h11.Response):
            progress['stage'] = 'body'
        elif isinstance(event, h11.Data):
            progress['bytes'] += len(event.data)
        elif isinstance(event, (h11.EndOfMessage, h11.ConnectionClosed)):
            # Without a length, only close_notify proves the end. A forged FIN looks like this too.
            return not ragged or progress['bytes'] < _RAGGED
    return True


def failure(error, stage):
    if isinstance(error, TimeoutError):
        return 'timeout'
    if isinstance(error, ssl.SSLCertVerificationError):
        return 'certificate'
    if isinstance(error, ssl.SSLError):
        return 'tls'
    if isinstance(error, h11.RemoteProtocolError):
        return 'truncated' if stage == 'body' else 'invalid_http'
    if isinstance(error, EOFError):
        return 'closed'
    if isinstance(error, ConnectionRefusedError):
        return 'refused'
    return 'reset' if isinstance(error, ConnectionError) else 'network'


def _pair():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.bind(('127.0.0.1', 0))
        server.listen(1)
        server.settimeout(2)
        left = socket.create_connection(server.getsockname(), 2)
        try:
            right = server.accept()[0]
        except BaseException:
            left.close()
            raise
    right.settimeout(2)
    return left, right


def _keeps_stream(left, right):
    """The peer application must not see the urgent byte."""
    if left.send(b'1' + _URGENT, socket.MSG_OOB) != 2:
        return False
    left.sendall(b'2')
    received = b''
    while len(received) < 2:
        chunk = right.recv(8)
        if not chunk:
            break
        received += chunk
    return received == b'12'


def _hop_limit_works(left):
    with _one_hop(left):
        changed = left.getsockopt(socket.IPPROTO_IP, socket.IP_TTL) == 1
    return changed and left.getsockopt(socket.IPPROTO_IP, socket.IP_TTL) > 1


@lru_cache(maxsize=1)
def _measure():
    result = set()
    left, right = _pair()
    with left, right:
        for name, check in (('disorder', lambda: _hop_limit_works(left)), ('oob', lambda: _keeps_stream(left, right))):
            try:
                if check():
                    result.add(name)
            except (AttributeError, OSError):
                pass
    # Loopback has no hop that drops TTL 1, so the resend of an urgent segment cannot be measured.
    # Only the Linux stack is documented to keep the mark right when both are combined.
    if result == {'disorder', 'oob'} and sys.platform.startswith('linux'):
        result.add('disorder_oob')
    return frozenset(result)


def capabilities():
    """Tricks this system can perform, measured once on a loopback connection. Blocks for a moment."""
    try:
        return _measure()
    except OSError:             # no free sockets right now: measured again next time
        return frozenset()


def supported(strategy, able=None):
    able = capabilities() if able is None else able
    if strategy.disorder and strategy.oob:
        return 'disorder_oob' in able
    return (not strategy.disorder or 'disorder' in able) and (not strategy.oob or 'oob' in able)


def usable(strategies=DEFAULTS):
    """The strategies this system can perform, in the same order."""
    return tuple(item for item in strategies if supported(item))
