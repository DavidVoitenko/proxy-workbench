"""Client construction, protocol transports and local connection failure classification."""
from __future__ import annotations

import contextlib
import errno
import hashlib
import random
import re
import socket
import ssl
from urllib.parse import urlsplit

import httpx

from proxy_workbench.base import diagnostics, local_network
from ..export import formats
from proxy_workbench.network import pace
from . import socks4
from proxy_workbench.base.branding import DEFAULT_REQUEST_PROFILE


def proxy_client(proxy, config):
    """A fresh client for one request through `proxy`; SOCKS4 needs its own transport."""
    from .engine import TLS, request_timeout

    options = dict(trust_env=False, timeout=request_timeout(config), follow_redirects=False)
    if proxy.startswith('socks4://'):
        return pace.paced(httpx.AsyncClient(transport=socks4.transport(proxy, verify=TLS), **options))
    return pace.paced(httpx.AsyncClient(proxy=proxy, verify=TLS, **options))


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
    """The network seam ``proxies/checks/probes.py`` measures through.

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
        from .engine import TLS

        options = dict(trust_env=False, verify=TLS, follow_redirects=False,
                       timeout=httpx.Timeout(timeout, connect=connect or timeout))
        if self.proxy and self.proxy.startswith('socks4://'):
            return pace.paced(httpx.AsyncClient(transport=socks4.transport(self.proxy, verify=TLS), **options))
        if self.proxy:
            options['proxy'] = self.proxy
        return pace.paced(httpx.AsyncClient(**options))

    # -- 1. a single bounded request -------------------------------------

    async def send(self, request, *, options):
        from .engine import _probe_stage_of, time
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
        from .engine import merge_headers, time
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
        from .engine import TLS, _tunnel_host_port, asyncio

        host, port = _tunnel_host_port(url)
        writer = None
        try:
            # The same protocol handshake as the gateway, under one deadline.
            # Sending CONNECT to a SOCKS listener can never establish a tunnel.
            async with asyncio.timeout(timeout):
                if self.proxy:
                    from proxy_workbench.gateway.server import open_tunnel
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
        from .engine import _ws_frame, _ws_frames, asyncio, time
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
        from .engine import asyncio, time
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


#: Connect errors that describe this machine running out of something, not the
#: proxy being dead.  They are raised instead of becoming ``UNREACHABLE``: a
#: verdict about the proxy would be wrong, and the adaptive limit must see them.
NETWORK_DOWN_ERRNOS = frozenset((errno.ENETDOWN, 10050))  # includes Winsock WSAENETDOWN


#: No route to one address. On a switched-off Wi-Fi this is the answer for every address.
NETWORK_UNREACHABLE_ERRNOS = frozenset((errno.ENETUNREACH, 10051))  # includes Winsock WSAENETUNREACH


def _network_down(exc):
    if exc.errno in NETWORK_DOWN_ERRNOS or getattr(exc, 'winerror', None) == 10050:
        return True
    # An IPv6 proxy on a network with IPv4 only is unreachable too. Ask whether
    # this computer has any way out. Nothing is sent for that.
    return ((exc.errno in NETWORK_UNREACHABLE_ERRNOS or getattr(exc, 'winerror', None) == 10051)
            and not local_network.route_addresses())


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
    from .engine import _network_down, local_resource

    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if isinstance(exc, OSError) and (local_resource(exc) is not None
                                       or (not isinstance(exc, socket.gaierror) and _network_down(exc))):
            return exc
        exc = exc.__cause__ or exc.__context__
    return None


async def reachable(proxy, timeout):
    """Whether anything accepts a TCP connection at the proxy's address, in the pace of this network. None if refused.

    A stage that is over ends the wait for a turn. A router without room is no verdict.
    """
    from .pipeline import CURRENT_REQUEST_BUDGET, MeasurementDeferred
    from .engine import local_os_error

    _, host, port = formats.split(proxy)
    try:
        return await pace.reach(host, port, timeout,
                                check=getattr(CURRENT_REQUEST_BUDGET.get(), 'before_request', None))
    except ValueError:
        return False
    except pace.RouterFull:
        raise MeasurementDeferred('LOCAL_NETWORK_BUSY', 'The router had no room.') from None
    except OSError as exc:
        if local_os_error(exc) is not None:
            raise
        return False


CERT_FORGERY_HOSTS = (
    'www.wikipedia.org',
    'www.mozilla.org',
    'github.com',
    'store.steampowered.com',
)
CERT_WITNESS_MAX_BYTES = 16384
# OpenSSL X509_V_ERR_* codes for unknown issuer / untrusted chain / wrong hostname.
# Includes 66 (EE key too weak, reported by OpenSSL before checking the issuer).
# Deliberately excludes 9 (not yet valid) and 10 (expired) so clock skew or expiry
# alone never condemns a proxy.
_FORGED_CERT_VERIFY_CODES = frozenset({2, 7, 18, 19, 20, 21, 24, 27, 28, 62, 64, 66})


def _is_forged_cert_error(exc: BaseException) -> bool:
    """True only when OpenSSL reports an untrusted issuer, invalid chain or wrong name."""
    seen = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, ssl.SSLCertVerificationError):
            return getattr(cur, 'verify_code', None) in _FORGED_CERT_VERIFY_CODES
        if cur.__cause__ is not None:
            cur = cur.__cause__
        elif not getattr(cur, '__suppress_context__', False):
            cur = cur.__context__
        else:
            break
    return False


def _estimate_cert_bytes(writer, *, tls_ok, tls_error, tunnel_open) -> int:
    if tls_ok and writer is not None:
        ssl_obj = writer.get_extra_info('ssl_object')
        cert_bytes = 0
        if ssl_obj is not None:
            chain_certs = None
            getter = getattr(ssl_obj, 'get_verified_chain', None)
            if callable(getter):
                with contextlib.suppress(Exception):
                    chain_certs = getter()
            if chain_certs:
                cert_bytes = sum(len(item) for item in chain_certs if isinstance(item, (bytes, bytearray)))
            else:
                with contextlib.suppress(Exception):
                    peer = ssl_obj.getpeercert(binary_form=True)
                    cert_bytes = len(peer or b'')
        return max(1024, cert_bytes + 512)
    if tls_error:
        return 2048
    if tunnel_open:
        return 256
    return 0


def _dial_host_of(proxy, connect_address):
    if connect_address is not None:
        return str(connect_address.address) if hasattr(connect_address, 'address') else str(connect_address)
    if isinstance(proxy, str):
        try:
            return formats.split(proxy)[1]
        except ValueError:
            return None
    return None


async def _wait_host_interval(budget, rate):
    from .engine import asyncio
    from .probe_runtime import Rate

    if budget is None or budget.hosts is None or budget.hosts.min_interval_s <= 0:
        return
    delay = budget.hosts.min_interval_s
    if isinstance(rate, Rate) and rate.control is not None:
        await rate.control.wait_interval(delay, rate._interrupted)
    else:
        await asyncio.sleep(delay)
    if rate is not None and hasattr(rate, 'check'):
        rate.check()
    budget.check_available()


async def _witness_cert(proxy, host, timeout, *, connect_timeout=None, ssl_context=None,
                        credentials=None, connect_address=None, usage=None) -> str:
    """Open a tunnel and perform a TLS handshake only (no HTTP request).

    Returns ``'forged'``, ``'ok'``, ``'socks4_refused'`` or ``'silent'``. SOCKS
    proxies keep remote name resolution (``socks5h`` / ``socks4a``) so the extra
    hostnames are never resolved through this device's DNS.
    """
    from .engine import TLS, asyncio, local_os_error
    from . import pipeline as chain
    from proxy_workbench.gateway.relay import UpstreamError
    from proxy_workbench.gateway.server import open_tunnel

    is_socks4 = isinstance(proxy, str) and proxy.startswith('socks4://')
    tunnel_proxy = proxy
    if isinstance(proxy, str):
        if proxy.startswith('socks5://'):
            tunnel_proxy = 'socks5h://' + proxy[len('socks5://'):]
        elif is_socks4:
            tunnel_proxy = 'socks4a://' + proxy[len('socks4://'):]
    ctx = ssl_context or TLS
    writer = None
    tunnel_open = False
    try:
        async with asyncio.timeout(timeout):
            _, writer = await open_tunnel(tunnel_proxy, host, 443, ssl_context=ctx,
                                          credentials=credentials, connect_address=connect_address,
                                          own=False, connect_timeout=connect_timeout)
            tunnel_open = True
            await writer.start_tls(ctx, server_hostname=host)
        if usage is not None:
            usage['bytes'] = _estimate_cert_bytes(writer, tls_ok=True, tls_error=False, tunnel_open=True)
        return 'ok'
    except (asyncio.CancelledError, chain.BudgetExhausted, chain.MeasurementDeferred):
        raise
    except Exception as exc:
        if local_os_error(exc) is not None:
            raise
        if usage is not None:
            usage['bytes'] = _estimate_cert_bytes(
                writer, tls_ok=False,
                tls_error=isinstance(exc, ssl.SSLError) or _is_forged_cert_error(exc),
                tunnel_open=tunnel_open)
        if _is_forged_cert_error(exc):
            return 'forged'
        if (is_socks4 and not tunnel_open and isinstance(exc, UpstreamError)
                and (str(exc).startswith('SOCKS4_') or str(exc) == 'CLOSED')):
            return 'socks4_refused'
        return 'silent'
    finally:
        # Nothing more is read after the handshake; abort avoids waiting on close_notify.
        if writer is not None:
            if writer.transport is not None:
                writer.transport.abort()
            else:
                writer.close()


async def check_cert_forgery_status(proxy, config, rate=None, *, sites=None,
                                    ssl_context=None, credentials=None, connect_address=None,
                                    latency_ms=None) -> str:
    """Check two witness sites sequentially and classify the certificate check."""
    from . import pipeline as chain
    from .probe_runtime import Rate

    check_fn = rate.check if rate is not None and hasattr(rate, 'check') else None
    req_timeout = max(0.1, float((config or {}).get('timeout') or 8.0))
    conn_timeout = min(req_timeout, max(0.1, float((config or {}).get('connect_timeout') or req_timeout)))
    if isinstance(latency_ms, (int, float)) and not isinstance(latency_ms, bool) and latency_ms > 0:
        step_timeout = min(req_timeout, max(conn_timeout, 2.5 * (latency_ms / 1000.0)))
    else:
        step_timeout = req_timeout
    pool = tuple(sites or CERT_FORGERY_HOSTS)
    if not pool:
        return 'skipped'
    chosen = random.sample(pool, min(2, len(pool)))
    budget = chain.CURRENT_REQUEST_BUDGET.get()
    dial_host = _dial_host_of(proxy, connect_address)

    async def run_one(site: str) -> str | None:
        if check_fn is not None:
            check_fn()
        if isinstance(budget, chain.RequestBudget):
            budget.check_available()
        await _wait_host_interval(budget, rate)
        if dial_host and pace.outside(dial_host):
            await pace.CURRENT.turn(first=True, check=check_fn)
        try:
            if isinstance(rate, Rate) and budget is not None:
                reservation = await rate.wait(budget=budget, max_bytes=CERT_WITNESS_MAX_BYTES)
            else:
                if rate is not None and hasattr(rate, 'wait'):
                    await rate.wait()
                elif check_fn is not None:
                    check_fn()
                reservation = await budget.reserve(CERT_WITNESS_MAX_BYTES) if budget is not None else None
        except chain.MeasurementDeferred as exc:
            if budget is not None:
                budget.exhausted = exc
            raise
        usage = {'max_bytes': reservation.bytes if reservation is not None else CERT_WITNESS_MAX_BYTES, 'bytes': 0}
        try:
            handshake_timeout = step_timeout
            if budget is not None:
                remaining = budget.gate.remaining_s()
                if remaining is not None:
                    if remaining <= 0:
                        if isinstance(budget, chain.RequestBudget):
                            budget.check_available()
                        return None
                    handshake_timeout = min(handshake_timeout, remaining)
            dial_timeout = min(conn_timeout, handshake_timeout)
            return await _witness_cert(proxy, site, handshake_timeout, connect_timeout=dial_timeout,
                                       ssl_context=ssl_context, credentials=credentials,
                                       connect_address=connect_address, usage=usage)
        finally:
            if reservation is not None:
                await budget.settle(reservation, usage['bytes'])
                if usage['bytes'] > usage['max_bytes'] and isinstance(budget, chain.RequestBudget):
                    budget.check_available()

    outcomes = []
    for site in chosen:
        first = await run_one(site)
        if first is None:
            break
        outcomes.append(first)
        if first == 'forged':
            second = await run_one(site)
            if second is None:
                break
            outcomes.append(second)
            if second == 'forged':
                return 'forged'
    if not outcomes:
        return 'skipped'
    if all(item == 'socks4_refused' for item in outcomes):
        return 'not_compared'
    return 'checked'


async def check_cert_forgery(proxy, config, rate=None, *, sites=None,
                             ssl_context=None, credentials=None, connect_address=None,
                             latency_ms=None) -> bool:
    """Return True if ``proxy`` presents a forged cert twice in a row for a site."""
    return (await check_cert_forgery_status(
        proxy, config, rate, sites=sites, ssl_context=ssl_context,
        credentials=credentials, connect_address=connect_address, latency_ms=latency_ms)) == 'forged'
