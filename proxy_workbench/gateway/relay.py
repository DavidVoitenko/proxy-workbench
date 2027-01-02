"""Stream framing, HTTP field filtering and bidirectional gateway relays."""
from __future__ import annotations

import asyncio
import codecs
import contextlib
from datetime import timezone
from email.utils import parsedate_to_datetime
import ipaddress
import logging
import math
import re
import secrets
import socket
import time
import zlib

from proxy_workbench.base import route_policy
from .pool import HEALTH_GOOD, SUPPORTED
from .stats import CountedWriter, classify_target_host
from proxy_workbench.base.i18n import tr
from proxy_workbench.base.traffic_budget import TrafficLimit

MAX_HEAD = 64 * 1024
HOP_HEADERS = {b'proxy-authorization', b'proxy-connection', b'connection', b'keep-alive'}
SENSITIVE_HEADERS = {b'cookie', b'authorization'}
BODY_HEADERS = {b'content-length', b'transfer-encoding'}
#: How much of a page a rotation policy searches for the marks of a refusal, and for how long.
TEXT_BYTES = 64 * 1024
TEXT_SECONDS = 5.0
MAX_HELLO = 64 * 1024
MAX_RETRY_AFTER = 86400


class UpstreamError(Exception):
    pass


class ProxyRejected(UpstreamError):
    """Explicit refusal at the proxy TCP or authentication stage."""


class TargetRefused(UpstreamError):
    """The proxy reported connection refused for the requested destination."""


class TargetUnresolved(socket.gaierror):
    """This computer has no address for the requested name. That says nothing about the proxy."""


class DestinationDenied(UpstreamError):
    """A destination policy rejected this request before an upstream was selected."""


class RetryLater(UpstreamError):
    """The site asked every exit to wait, and the rotation policy respects that."""

    def __init__(self, seconds):
        super().__init__('RETRY_LATER')
        self.seconds = seconds


class SilentExit(ConnectionError):
    """A tunnel closed without a single byte of an answer."""


class PrefixedReader:
    """A stream whose first bytes were already read to judge the answer."""

    def __init__(self, reader, data):
        self.reader = reader
        self.data = data

    async def read(self, size=-1):
        if self.data:
            data, self.data = self.data, b''
            return data
        return await self.reader.read(size)


class ReplayGuard:
    """One attempt writes a client request to at most one upstream.

    A gateway may try several upstreams while nothing of the request has been
    sent.  The moment the first byte of the request goes out, the request
    belongs to that upstream: a non-idempotent request is never repeated on
    another one.  The guard makes that structural for one relay.  Only an
    enabled rotation policy starts a second relay for the same client, and only
    for a body-free GET, HEAD or OPTIONS or for a lone TLS hello.
    """

    __slots__ = ('sent_to', 'bytes_written')

    def __init__(self):
        self.sent_to = None
        self.bytes_written = 0

    def write_once(self, lease, writer, payload):
        if self.sent_to is not None:
            raise UpstreamError('REPLAY_REFUSED')
        self.sent_to = lease.proxy
        self.bytes_written = len(payload)
        writer.write(payload)


async def read_exactly(reader, size):
    try:
        return await reader.readexactly(size)
    except asyncio.IncompleteReadError:
        raise UpstreamError('CLOSED') from None


async def read_head(reader):
    try:
        return await reader.readuntil(b'\r\n\r\n')
    except asyncio.LimitOverrunError:
        raise UpstreamError('HEAD_TOO_LARGE') from None
    except asyncio.IncompleteReadError:
        raise UpstreamError('CLOSED') from None


def http_status(head):
    """Status code of an HTTP response head, or None when this is not HTTP."""
    if not head:
        return None
    line = head.split(b'\r\n', 1)[0].split()
    if len(line) < 2 or not line[0].upper().startswith(b'HTTP/'):
        return None
    try:
        return int(line[1])
    except ValueError:
        return None


def _auth_challenge(head):
    # A truncated reply or a loosely parsed numeric token cannot establish
    # a login refusal. The generic HTTP status parser is more permissive.
    return head.endswith(b'\r\n\r\n') and re.match(rb'HTTP/1\.[01] 407(?: |\r\n)', head) is not None


def authorization_header(credentials):
    """The ``Proxy-Authorization`` line for a resolved access, or ``''``.

    An open proxy is the common case and it gets no header at all, which
    :func:`proxy_workbench.base.secrets.proxy_authorization` expresses by returning
    an empty string.
    """
    value = getattr(credentials, 'proxy_authorization', '') or ''
    return 'Proxy-Authorization: %s' % value if value else ''


async def response_head(reader, timeout):
    """Read one HTTP response head and classify the answer.

    Returns ``(status, head, reason)``.  A truncated answer is returned as-is
    instead of being swallowed, so the client still sees whatever the upstream
    managed to send.  ``status`` is None when the answer is not HTTP at all,
    and ``reason`` separates "the upstream answered" from "it hung" and from
    "it closed the connection" - three different verdicts for the same silence.
    """
    data = b''
    try:
        data = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), timeout)
    except asyncio.TimeoutError:
        return None, b'', 'timeout'
    except asyncio.LimitOverrunError:
        return None, b'', 'oversized'
    except asyncio.IncompleteReadError as exc:
        data = exc.partial
    except (OSError, UpstreamError):
        return None, b'', 'closed'
    if not data:
        return None, b'', 'closed'
    return http_status(data), data, 'head'


# --- what a rotation policy may read ---

def head_fields(head):
    fields = {}
    for line in head.split(b'\r\n')[1:]:
        name, separator, value = line.partition(b':')
        if separator:
            fields.setdefault(name.strip().lower().decode('latin-1'), value.strip().decode('latin-1'))
    return fields


def retry_after(value, now=None):
    """Seconds from a Retry-After value, which is a number or an HTTP date. Zero without one."""
    if not value:
        return 0
    if value.isascii() and value.isdigit():
        return min(int(value[:9]), MAX_RETRY_AFTER)
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return min(max(0, math.ceil(moment.timestamp() - (time.time() if now is None else now))), MAX_RETRY_AFTER)


def _unchunk(data):
    parts, at = [], 0
    while (end := data.find(b'\r\n', at)) >= 0:
        size = re.fullmatch(rb'([0-9a-fA-F]{1,8})(?:;.*)?', data[at:end])
        count = int(size[1], 16) if size else 0
        if not count:
            break
        parts.append(data[end + 2:end + 2 + count])
        at = end + 4 + count
    return b''.join(parts)


def _decoded(data, charset):
    # These three are names, not page encodings. Decoding a page as punycode takes quadratic time.
    if codecs.lookup(charset).name in ('idna', 'punycode', 'undefined'):
        raise LookupError
    return data.decode(charset, 'replace')


def page_text(fields, data):
    """Every plausible reading of the start of a page. Refusal pages often declare no charset."""
    if 'chunked' in fields.get('transfer-encoding', '').lower():
        data = _unchunk(data)
    coding = fields.get('content-encoding', 'identity').lower()
    if coding in ('gzip', 'x-gzip', 'deflate'):
        for bits in (47, -15) if coding == 'deflate' else (47,):
            with contextlib.suppress(zlib.error):
                data = zlib.decompressobj(bits).decompress(data, 4 * TEXT_BYTES)
                break
        else:
            return ()
    elif coding not in ('', 'identity'):
        return ()  # br and zstd have no reader in the standard library
    declared = re.search(r'charset\s*=\s*"?([A-Za-z0-9._-]{1,40})', fields.get('content-type', ''))
    readings = []
    for charset in dict.fromkeys((declared.group(1).lower() if declared else 'utf-8', 'utf-8', 'cp1251')):
        with contextlib.suppress(LookupError, ValueError):
            readings.append(_decoded(data, charset).casefold())
    return readings


def readable(fields):
    kind = fields.get('content-type', 'text/html').partition(';')[0].strip().lower()
    return kind != 'text/event-stream' and (kind.startswith('text/') or 'json' in kind or 'xml' in kind)


async def body_start(reader, fields, timeout):
    """At most the first 64 KiB. A slow page is delivered as it is after a short wait."""
    size = fields.get('content-length', '')
    limit = min(TEXT_BYTES, int(size)) if re.fullmatch('[0-9]{1,18}', size) else TEXT_BYTES
    chunked = 'chunked' in fields.get('transfer-encoding', '').lower()
    data = b''
    # An interrupted body repeats its error on the next read, in the relay.
    with contextlib.suppress(OSError):
        async with asyncio.timeout(min(timeout, TEXT_SECONDS)):
            while len(data) < limit and not (chunked and data.endswith(b'0\r\n\r\n')):
                part = await reader.read(limit - len(data))
                if not part:
                    break
                data += part
    return data


def _early_data(message):
    """Whether a ClientHello announces 0-RTT data. A malformed one counts as yes."""
    try:
        at = 4 + 2 + 32
        at += 1 + message[at]
        at += 2 + int.from_bytes(message[at:at + 2], 'big')
        at += 1 + message[at]
        end = at + 2 + int.from_bytes(message[at:at + 2], 'big')
        at += 2
        if end != len(message):
            return at < len(message)
        while at < end:
            if message[at:at + 2] == b'\x00\x2a':
                return True
            at += 4 + int.from_bytes(message[at + 2:at + 4], 'big')
        return at != end
    except IndexError:
        return True


def lone_hello(data):
    """True for exactly one complete TLS ClientHello, None while it is incomplete, else False.

    Such a flight carries no request, so another exit may repeat it.
    """
    message, at = b'', 0
    while True:
        if len(data) > MAX_HELLO or data[at:at + 1] not in (b'', b'\x16') or data[at + 1:at + 2] not in (b'', b'\x03'):
            return False
        size = int.from_bytes(data[at + 3:at + 5], 'big')
        if len(data) - at < 5 or len(data) - at - 5 < size:
            return None
        if not size:
            return False
        message += data[at + 5:at + 5 + size]
        at += 5 + size
        if message[0] != 1:
            return False
        need = 4 + int.from_bytes(message[1:4], 'big')
        if need > MAX_HELLO:
            return False
        if len(message) >= max(4, need):
            return at == len(data) and len(message) == need and not _early_data(message)


def _abort_writer(writer):
    transport = getattr(writer, 'transport', None)
    if transport is not None:
        transport.abort()
    else:
        writer.close()


async def _drain_relay(writer, idle):
    """Bound backpressure on both directions just like a stalled read."""
    try:
        async with asyncio.timeout(idle):
            await writer.drain()
    except asyncio.TimeoutError:
        _abort_writer(writer)
        # Keep relay write failures separate from the max-session deadline.
        raise ConnectionError('relay write stalled') from None


async def _close_client(writer, timeout):
    with contextlib.suppress(OSError, RuntimeError):
        writer.close()
        try:
            async with asyncio.timeout(timeout):
                await writer.wait_closed()
        except asyncio.TimeoutError:
            _abort_writer(writer)
        except asyncio.CancelledError:
            _abort_writer(writer)
            raise


async def pipe(reader, writer, idle, on_bytes=None, state=None, on_chunk=None, *, half_close_if=None):
    """Copy one direction until EOF, idle timeout or cancel.

    ``on_bytes`` is called with the running byte count after every chunk, so the
    relay can tell "the tunnel carried traffic" from "the client opened a socket
    and left" - the gateway only has evidence for the first.
    A relay supplies shared state and handles failures in both directions.
    Standalone pipes close their own writer on failure.
    """
    total, wait, loop = 0, idle, asyncio.get_running_loop()
    try:
        while True:
            limit = asyncio.timeout(wait)
            try:
                async with limit:
                    data = await reader.read(65536)
            except asyncio.TimeoutError:
                # The client of a long download is silent. Only a connection that is quiet both ways is idle.
                wait = idle - (loop.time() - state['moved']) if state and 'moved' in state else 0
                if wait <= 0 or not limit.expired():    # Or the system has given the connection up.
                    raise
                continue
            wait = idle
            if state is not None:
                state['moved'] = loop.time()
            if not data:
                if state is not None:
                    state['eof'] = True
                break
            total += len(data)
            if on_bytes is not None:
                on_bytes(total)
            if on_chunk is not None:
                on_chunk(data)
            writer.write(data)
            await _drain_relay(writer, idle)
        if (half_close_if is None or half_close_if()) and writer.can_write_eof():
            writer.write_eof()
    except (OSError, asyncio.TimeoutError):
        if state is not None:
            # The relay owns both directions. An error (unlike a FIN) must
            # unwind both, even if the other peer never sends another byte.
            raise ConnectionError('relay interrupted') from None
        writer.close()
    return total


def _http_field(line):
    """Reject ambiguous boundaries, including folded fields and bare newlines."""
    name, separator, value = line.partition(b':')
    if (not separator or not re.fullmatch(rb"[!#$%&'*+.^_\x60|~0-9A-Za-z-]+", name)
            or re.search(rb'[\x00-\x08\x0a-\x1f\x7f]', value)):
        raise ValueError('invalid HTTP field')
    return name.lower(), value.strip(b' \t')


def _forward_fields(fields, credentials, exchange):
    protected = not getattr(credentials, 'authenticated', False)
    for name, line in fields:
        if name in HOP_HEADERS:
            continue
        if protected and name in SENSITIVE_HEADERS:
            if exchange.mark_http_filtered():
                logging.getLogger('proxy_workbench.gateway').warning(tr(
                    'Шлюз удалил cookie или заголовок авторизации, поскольку прокси мог прочитать их '
                    'в открытом HTTP-трафике. Для входа используйте HTTPS.',
                    'The gateway removed cookies or authorization headers because the proxy could read '
                    'them over plain HTTP. Use HTTPS for sign-in.'))
            continue
        yield line


async def _forward_body(reader, writer, idle, size, credentials):
    """Stream exactly one HTTP request body. A second request needs a new connection."""
    async def copy(count):
        while count:
            data = await asyncio.wait_for(reader.read(min(count, 65536)), idle)
            if not data:
                raise ValueError('incomplete HTTP body')
            writer.write(data)
            await _drain_relay(writer, idle)
            count -= len(data)

    async def line():
        return await asyncio.wait_for(reader.readuntil(b'\r\n'), idle)

    try:
        if size is not None:
            await copy(size)
            return
        # Chunk boundaries must be validated before forwarding. In particular
        # the trailer block gets the same credential policy as the first head.
        while True:
            header = await line()
            if not re.fullmatch(rb'[0-9a-fA-F]{1,16}(?:;[^\r\n\x00]*)?\r\n', header):
                raise ValueError('invalid chunk size')
            count = int(header.partition(b';')[0], 16)
            writer.write(header)
            await _drain_relay(writer, idle)
            if not count:
                break
            await copy(count)
            if await asyncio.wait_for(reader.readexactly(2), idle) != b'\r\n':
                raise ValueError('invalid chunk terminator')
            writer.write(b'\r\n')
        trailers = []
        remaining = MAX_HEAD
        while (field := await line()) != b'\r\n':
            remaining -= len(field)
            name, _ = _http_field(field[:-2])
            if remaining < 0 or name in BODY_HEADERS or name == b'host':
                raise ValueError('invalid trailer')
            trailers.append((name, field))
        for field in _forward_fields(trailers, credentials, writer.exchange):
            writer.write(field)
        writer.write(b'\r\n')
        await _drain_relay(writer, idle)
    except (OSError, ValueError, asyncio.TimeoutError, asyncio.LimitOverrunError, asyncio.IncompleteReadError):
        writer.close()


def _relay_exit(proxy):
    """Rebuild the endpoint from a strict authority, rejecting any userinfo."""
    scheme, _, authority = proxy.partition('://')
    if scheme not in SUPPORTED:
        return None
    try:
        host, port = route_policy._authority(authority, 0)
    except ValueError:
        return None
    if isinstance(host, ipaddress.IPv6Address):
        host = f'[{host}]'
    return f'{scheme}://{host}:{port}'


class GatewayRelayMixin:
    """Carry one admitted request over its reserved upstream and release the lease."""

    @staticmethod
    def _discard(lease, upstream):
        """Give back a slot and close a tunnel that nobody will ever relay.

        Used on the path between a successful :meth:`connect` and the relay
        taking the lease.  Every exit from that window must end here, because
        the slot was already reserved and nobody else will release it.
        """
        with contextlib.suppress(OSError, RuntimeError):
            upstream[1].close()
        if lease.exchange is not None:
            lease.exchange.finish('error')
        lease.release()

    def _relay_health(self, exchange, proxy, kind, status):
        self.pool.outcome(proxy, kind)

    def _shared(self, lease):
        """Whether an exit belongs to this listener's own pool and may be shown."""
        return lease.attempt is None or lease.pool is self.pool

    async def _replace_exit(self, lease, cause, client_reader, client_writer):
        """Secure another exit for the same client request. False keeps the answer that came."""
        attempt, loop = lease.attempt, asyncio.get_running_loop()
        rotation = attempt.rotation
        if attempt.method is None and (not (attempt.sent or attempt.unused) or client_reader.at_eof()
                                       or not rotation.policy.on_connect_error):
            return False  # The client left, or it never spoke to an exit that was ready.
        if client_writer.is_closing() or client_reader.exception() is not None:
            return False
        rotation.refused(attempt, lease.proxy, cause)
        left = attempt.deadline - loop.time()
        if self.shutting_down or left <= 0 or not attempt.can_switch():
            return False
        attempt.tried.add(lease.proxy)
        attempt.advance()
        try:
            async with asyncio.timeout(left):
                replacement, stream = await self._connect_rotating(
                    attempt.host, attempt.port, attempt=attempt, **attempt.options)
        except (OSError, UpstreamError, ValueError, TrafficLimit):
            return False
        exchange = lease.exchange
        with exchange.stats._lock:
            # The client's request goes on, but the exit it leaves has one error more.
            if exchange.row is not None:
                exchange.row['errors'] += 1
            exchange.stats._count_quality('failed_attempts')
        exchange.select(replacement.proxy if self._shared(replacement) else None)
        replacement.exchange = exchange
        rotation.switched(cause)
        attempt.replacement = replacement, stream
        return True

    async def _relay_plan(self, reader, writer, plan):
        attempt = getattr(plan[0], 'attempt', None)
        if attempt is None:
            return await self.relay(reader, writer, *plan)
        destination = plan[5]
        try:
            while plan is not None:
                await self.relay(reader, writer, *plan)
                plan = attempt.next_plan(destination)
        finally:
            attempt.abandon()

    async def relay(self, client_reader, client_writer, lease, upstream, first=b'', kind='tunnel', body_size=0,
                    destination=None, cache_capture=None, cache_stamp=None):
        """Carry one client exchange over one upstream, and report what it proved.

        ``first`` is the client's own request for the plain-HTTP path.  It is
        written once, to the lease it belongs to, after the tunnel is up: a
        request that reached an upstream is never sent to another one.
        """
        upstream_reader, upstream_writer = upstream
        proxy = lease.proxy
        exchange = lease.exchange or self._traffic.begin(kind, proxy)
        attempt = lease.attempt
        budget = None
        outcome = 'error'
        state = {'scored': False, 'eof': False}
        transfers = []
        received = []
        task = asyncio.current_task()
        connection_id = None
        if task is not None:
            self.streams[task] = lease

        def score(kind, status=None):
            nonlocal outcome
            # One relayed exchange is scored once: the response head is the
            # verdict, and bytes that arrive later confirm it rather than
            # counting the same connection twice.
            if state['scored']:
                return
            state['scored'] = True
            outcome = 'ok' if kind in HEALTH_GOOD else 'error'
            if self._shared(lease):
                self._relay_health(exchange, proxy, kind, status)
            else:
                lease.pool.outcome(proxy, kind)

        def saw_bytes(total):
            if not received:
                received.append(total)
                if attempt is not None:
                    attempt.seal()
                score('tunnel_bytes')

        def sent_bytes(total):
            state['sent'] = True

        async def answer():
            # The answer comes after the body, and a large upload may take longer than the wait for one.
            while True:
                sent = exchange.bytes['bytes_up']
                reply = await response_head(upstream_reader, self.response_timeout)
                if reply[2] != 'timeout' or exchange.bytes['bytes_up'] == sent:
                    return reply

        async def download_from(reader):
            if attempt is not None and not first:
                reader = await attempt.opening(reader, client_reader, proxy, self.response_timeout, self.idle_timeout)
            await pipe(reader, downstream, self.idle_timeout,
                       on_bytes=saw_bytes, state=state,
                       half_close_if=lambda: not first and not upload.done(),
                       on_chunk=(cache_capture.feed if cache_capture is not None else None))

        try:
            if self.traffic_budget is not None:
                budget = self.traffic_budget.attach()
            if budget and budget.stopped:
                raise TrafficLimit
            upstream_writer = CountedWriter(upstream_writer, exchange, 'bytes_up', budget)
            downstream = CountedWriter(client_writer, exchange, 'bytes_down', budget)
            if task is not None and destination is not None:
                connection_id = secrets.token_hex(16)
                hidden = self._traffic.private or not self._shared(lease)
                fields = dict(destination, exit=None if hidden else _relay_exit(proxy))
                self._live[connection_id] = (task, time.monotonic(), fields, exchange)
            if first:
                guard = ReplayGuard()
                if cache_capture is not None:
                    cache_capture.mark_request_sent()
                try:
                    guard.write_once(lease, upstream_writer, first)
                except UpstreamError:
                    self.pool.stats['replay_refused'] += 1
                    raise
                await _drain_relay(upstream_writer, self.idle_timeout)
                # An upstream may wait for the body before producing any
                # response.  Upload concurrently, including when the client
                # waits for 100 Continue before sending its first body byte.
                transfers.append(asyncio.create_task(
                    _forward_body(client_reader, upstream_writer, self.idle_timeout, body_size, lease.credentials)))
                status, head, reason = await answer()
                while status is not None and 100 <= status < 200 and status != 101:
                    if cache_capture is not None:
                        cache_capture.abort()
                        cache_capture = None
                    if attempt is not None:
                        attempt.seal()
                    downstream.write(head)
                    await _drain_relay(client_writer, self.idle_timeout)
                    # Only the final response supplies the health verdict.
                    status, head, reason = await answer()
                if reason == 'head' and status is None:
                    # Bytes arrived, but not an HTTP answer: whatever is at the
                    # other end of this proxy is not an HTTP proxy for us.
                    score('upstream_refused')
                elif reason == 'closed':
                    # The upstream took the request and closed without an
                    # answer.  That is a fault of the upstream, not of the
                    # target, and it is what the old TCP-open health missed.
                    score('upstream_refused')
                elif reason in ('timeout', 'oversized'):
                    # It hung.  Nothing is proven either way, so it is recorded
                    # as unknown instead of being blamed on the target.
                    score('no_response')
                elif status == 407:
                    # The upstream wants its own credentials.  Through this
                    # gateway it is unusable, and resting it is correct.
                    #
                    # The answer is relayed as the upstream sent it, which is
                    # this module's existing contract, and it leaks nothing about
                    # *our* secret: "no credential for this address" and "the
                    # credential we sent was rejected" produce the same bytes and
                    # the same pool verdict (see ``UNUSABLE``).  The one
                    # difference a client can see is against a proxy that is
                    # simply not reachable, and that is a property of the
                    # upstream address itself, which any observer could establish
                    # without asking this listener.
                    score('upstream_refused', status if _auth_challenge(head) else None)
                elif status >= 500:
                    # The upstream answered and the target did not.  Resting the
                    # proxy would punish it for somebody else's outage.
                    score('upstream_unavailable', status)
                    self.pool.stats['upstream_5xx'] += 1
                else:
                    score('response', status)
                if attempt is not None:
                    # Nothing of the final answer has reached the client yet.
                    cause, body = await attempt.inspect(status, head, reason, upstream_reader, self.response_timeout)
                    if cause and await self._replace_exit(lease, cause, client_reader, client_writer):
                        return
                    upstream_reader = PrefixedReader(upstream_reader, body)
                if head and status is not None:
                    if self._broker_quality is not None and not self._broker_quality.accepts(status):
                        # A single final reply. Do not send the refused head or body,
                        # replay the request, or confuse this with upstream downtime.
                        outcome = 'error'
                        await self._refuse(client_writer, b'HTTP/1.1 502 Bad Gateway\r\n',
                                           b'HTTP status outside the approved list.')
                        return
                    if status >= 400:
                        outcome = 'error'
                    if cache_capture is not None and not cache_capture.inspect_head(status, head, proxy):
                        cache_capture = None
                    downstream.write(head)
                    await _drain_relay(client_writer, self.idle_timeout)
                elif reason in ('head', 'closed', 'timeout', 'oversized'):
                    if cache_capture is not None:
                        cache_capture.abort()
                        cache_capture = None
                    # The client asked for an HTTP request and got no usable
                    # answer.  Forwarding whatever arrived, or a bare disconnect,
                    # would look like a network glitch, so the gateway says what
                    # happened instead.
                    status_line = b'HTTP/1.1 504 Gateway Timeout\r\n' if reason == 'timeout' \
                        else b'HTTP/1.1 502 Bad Gateway\r\n'
                    body = tr('Выбранный прокси не ответил на запрос.',
                              'The chosen proxy did not answer the request.').encode()
                    with contextlib.suppress(OSError):
                        await self._refuse(client_writer, status_line, body)
                    # A generated 502/504 ends this exchange.  Never append a
                    # late upstream reply or keep uploading after that error.
                    return
            if not transfers:
                if attempt is not None and attempt.flight:
                    # The previous exit took this TLS hello and never answered it.
                    state['sent'] = True
                    upstream_writer.write(attempt.flight)
                    await _drain_relay(upstream_writer, self.idle_timeout)
                transfers.append(asyncio.create_task(
                    pipe(client_reader, upstream_writer, self.idle_timeout,
                         on_bytes=sent_bytes, state=state,
                         on_chunk=attempt.uploaded if attempt is not None else None)))
            # Only a tunnel with an ongoing upload needs a client half-close.
            # For the final EOF let handle() close the client after the relay
            # has released its slot and finished accounting.
            upload = transfers[0]
            download = asyncio.create_task(download_from(upstream_reader))
            transfers.append(download)
            # Forward requests ask the upstream to close after its response.
            # Its EOF therefore ends the exchange even if an upload is still
            # pending (for example after an early 413).  Tunnels retain their
            # independent half-close semantics in both directions.
            # Await the gather directly. On Python 3.11 cancelling wait_for
            # can leave its exception unobserved when a budget stops the relay.
            async with asyncio.timeout(self.max_session or None):
                await (download if first else asyncio.gather(*transfers))
            if (cache_capture is not None and cache_stamp is not None
                    and state['eof']
                    and outcome == 'ok' and not (budget and budget.stopped)
                    and not self.shutting_down):
                cache_capture.finish(cache_stamp)
                cache_capture = None
            if not received and not first:
                # Nothing came back.  A client that opened a socket and left is
                # not evidence against the proxy, so only a client that really
                # sent something and got silence counts as a fault.
                if state.get('sent'):
                    score('closed_empty')
                else:
                    outcome = 'empty'
        except TrafficLimit:
            outcome = 'stopped'
        except asyncio.CancelledError:
            outcome = 'stopped'
            if not budget or not budget.stopped:
                raise
        except asyncio.TimeoutError:
            # Only the session cap can raise it here: pipe() translates its own
            # idle timeouts, and response_head() classifies its own.  A capped
            # long connection is a policy decision, not a sign of idleness, so
            # the two are counted apart and visible in the snapshot.
            self.pool.stats['capped'] += 1
            outcome = 'stopped'
        except OSError as exc:
            outcome = 'error'
            if attempt is not None and not first and not received:
                # Stop reading the client before its hello may go elsewhere.
                with contextlib.suppress(OSError, RuntimeError):
                    upstream_writer.close()
                for transfer in transfers:
                    transfer.cancel()
                await asyncio.gather(*transfers, return_exceptions=True)
                if isinstance(exc, SilentExit) and attempt.sent:
                    score('closed_empty')
                if await self._replace_exit(lease, 'tls_error', client_reader, client_writer):
                    return
            self.pool.stats['closed_idle'] += 1
        finally:
            if cache_capture is not None:
                cache_capture.abort()
            if budget:
                if budget.stopped:
                    outcome = 'stopped'
                budget.close()
            for transfer in transfers:
                transfer.cancel()
            if task is not None:
                self.streams.pop(task, None)
            if connection_id is not None:
                self._live.pop(connection_id, None)
            with contextlib.suppress(OSError, RuntimeError):
                upstream_writer.close()
            # The credential has been on the wire or was never needed; either
            # way it leaves with the slot.
            lease.credentials = None
            lease.release()
            replaced = attempt is not None and attempt.replacement is not None
            self.closed_sessions += not replaced
            # Release synchronously before another cancellation can interrupt
            # waiting for the child tasks to finish unwinding.
            try:
                await asyncio.gather(*transfers, return_exceptions=True)
            finally:
                # Use the validated client target, never the selected exit or a Host header.
                if replaced:
                    pass  # The same client exchange goes on over the next exit.
                elif destination and destination['host'] is not None:
                    exchange.finish(outcome, protocol=destination['transport'],
                                    target_kind=classify_target_host(destination['host']))
                else:
                    exchange.finish(outcome)
