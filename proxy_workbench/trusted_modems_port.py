"""One short-lived, authenticated CONNECT listener per approved Linux USB modem."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import re
import secrets
import socket
import time

from . import gateway, route_listener, trusted_networks_linux as linux
from .browser_check import normalize_domain
from .browser_origin import public_ipv4
from .route_policy import unique_fields
from .traffic_budget import TrafficBudget, TrafficLimit
from .vpn_exits import VpnError


_LOCAL = '127.0.0.1'
_AUTH = (b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic realm="proxy-workbench"\r\n'
         b'Connection: close\r\nContent-Length: 0\r\n\r\n')


def _service(stream, args):
    checking = args.preflight is not None
    limit = 16384 if checking else 1024
    try:
        if stream is None or stream.isatty():
            raise ValueError
        raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        data = json.loads(raw, object_pairs_hook=unique_fields)
        if type(data) is not dict or not {'host', 'address'} <= data.keys():
            raise ValueError
        if normalize_domain(data['host']) != data['host']:
            raise ValueError
        public_ipv4(data['address'])
        fields = data.keys() - {'host', 'address'}
        if checking:
            if not fields and not args.require_review:
                return data
            if (fields != {'reviews'} or type(data['reviews']) is not dict
                    or not data['reviews'].keys() <= set(map(str, args.preflight))):
                raise ValueError
            return data
        if fields != ({'token', 'review'} if args.require_review else {'token'}):
            raise ValueError
        token = data['token']
        if not re.fullmatch('[a-zA-Z0-9_-]{43}', token) or len(set(token)) < 12:
            raise ValueError
        return data
    except (ValueError, TypeError, OSError, RecursionError):
        raise VpnError('invalid_mobile_service') from None


def _route(slot, address, previous=None):
    try:
        return linux._Reader().modem_route(slot, address, previous)
    except VpnError:
        raise
    except (OSError, ValueError, TypeError, LookupError, OverflowError, RecursionError):
        raise VpnError('mobile_path_unavailable') from None


def _verify(sock, route):
    try:
        name = sock.getsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, 16).rstrip(b'\0')
        if (name != route.interface.encode() or socket.if_nametoindex(route.interface) != route.index
                or sock.getsockname()[0] != route.source):
            raise VpnError('mobile_path_mismatch')
    except OSError:
        raise VpnError('mobile_bind_unavailable') from None


def _bound(route):
    # Binding a source address alone does not constrain the outgoing NIC.
    # Never retry without the device option or ask for extra capabilities.
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.setblocking(False)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, route.interface.encode() + b'\0')
        sock.bind((route.source, 0))
        _verify(sock, route)
        return sock
    except (OSError, AttributeError, VpnError):
        sock.close()
        raise VpnError('mobile_bind_unavailable') from None


def _review(slot, host, route, salt):
    # The existing private fingerprint includes the activation, operator,
    # destination and route. Add the USB path, kernel index and approved name.
    evidence = json.dumps([salt, slot, host, route.physical, route.index]).encode()
    return salt + hashlib.sha256(evidence + route.fingerprint).hexdigest()


def _match(review, slot, host, route):
    if type(review) is not str or not re.fullmatch('[0-9a-f]{96}', review):
        raise VpnError('invalid_mobile_review')
    if not hmac.compare_digest(review, _review(slot, host, route, review[:32])):
        raise VpnError('mobile_path_mismatch')


def _preflight(args, stream, report):
    slots = args.preflight
    if (any(value is not None for value in (args.select, args.gateway, args.diagnostic_port,
                                           args.seconds, args.max_bytes))
            or len(set(slots)) != len(slots) or not all(1 <= slot <= 64 for slot in slots)):
        raise VpnError('invalid_arguments')
    if not args.confirm_owned_service:
        raise VpnError('confirmation_required')
    data = _service(stream, args)
    host, address, reviews = data['host'], data['address'], data.get('reviews')
    rows = []
    observed = {}
    for slot in slots:
        row = dict(slot=slot, ready=False, route=False, binding=None, matched=None)
        rows.append(row)
        try:
            route = _route(slot, address)
            row['route'] = True
            if reviews is not None:
                row['matched'] = False
                _match(reviews.get(str(slot)), slot, host, route)
                row['matched'] = True
            # A hotplug between two independent checks can move an already
            # checked device to the next slot. Never count the same link twice.
            for key in (route.physical, route.interface, route.index):
                observed.setdefault(key, []).append(row)
            row['binding'] = False
            with _bound(route):
                pass
            row.update(binding=True, ready=True)
            if reviews is None:
                row['review'] = _review(slot, host, route, secrets.token_hex(16))
        except VpnError as exc:
            row['reason'] = exc.code
        except OSError:
            row.update(ready=False, reason='mobile_bind_unavailable')
    for group in observed.values():
        if len(group) > 1:
            for row in group:
                row['ready'] = False
                row.setdefault('reason', 'network_ambiguous')
                row.pop('review', None)
    ready = all(row['ready'] for row in rows)
    report(state='preflight', ready=ready, slots=rows)
    return 0 if ready else 3


async def _connect(route, address):
    sock = _bound(route)
    try:
        await asyncio.get_running_loop().sock_connect(sock, (address, 443))
        _verify(sock, route)
        if sock.getpeername() != (address, 443):
            raise VpnError('mobile_path_mismatch')
        return await asyncio.open_connection(sock=sock, limit=16384)
    except BaseException:
        sock.close()
        raise


def _refusal(head, host, token):
    try:
        target = route_listener._destination(head)
        fields = {}
        for line in head[:-4].split(b'\r\n')[1:]:
            name, value = gateway._http_field(line)
            if name in fields:
                raise ValueError
            fields[name] = value
        user, password = gateway.Gateway.basic_credentials(fields)
        if user != b'workbench' or not hmac.compare_digest(password, token):
            return _AUTH
        if target == (host, 443):
            return None
    except ValueError:
        pass
    return route_listener._FAILURE % b'403 Forbidden'


async def _hello(reader, host):
    """Require one complete TLS ClientHello with exactly the approved SNI.

    A shared address alone cannot distinguish virtual hosts. Decline
    fragmented or encrypted hellos instead of forwarding unverified data.
    """
    header = await reader.readexactly(5)
    size = int.from_bytes(header[3:], 'big')
    if header[:3] not in (b'\x16\x03\x01', b'\x16\x03\x03') or not 42 <= size <= 16384:
        raise ValueError
    raw = await reader.readexactly(size)
    body = io.BytesIO(raw)

    def take(n):
        value = body.read(n)
        if len(value) != n:
            raise ValueError
        return value

    def vector(width):
        return take(int.from_bytes(take(width), 'big'))

    if take(1) != b'\x01' or int.from_bytes(take(3), 'big') != size - 4 or take(2) != b'\x03\x03':
        raise ValueError
    take(32)
    vector(1)  # legacy session ID
    vector(2)  # cipher suites
    vector(1)  # compression
    if int.from_bytes(take(2), 'big') != size - body.tell():
        raise ValueError
    extensions = {}
    while body.tell() < size:
        kind = take(2)
        if kind in extensions or kind == b'\xfe\x0d':  # encrypted_client_hello
            raise ValueError
        extensions[kind] = vector(2)
    name = host.encode('ascii')
    expected = (len(name) + 3).to_bytes(2, 'big') + b'\0' + len(name).to_bytes(2, 'big') + name
    if extensions.get(b'\0\0') != expected:
        raise ValueError
    return header + raw


class _Port:
    def __init__(self, args, stream):
        self.slot = args.select
        data = _service(stream, args)
        self.host, self.address = data['host'], data['address']
        self.token = data['token'].encode('ascii')
        self.route = _route(self.slot, self.address)
        if args.require_review:
            _match(data['review'], self.slot, self.host, self.route)
        self.budget = TrafficBudget(args.max_bytes)
        self.stop = asyncio.Event()
        self.failure = None
        self.clients = set()

    def remaining(self):
        return min(self.deadline - time.monotonic(), self.wall - time.time())

    def check(self, *, fresh=False):
        if self.stop.is_set() or self.remaining() <= 0 or self.budget.exhausted:
            raise TrafficLimit
        # Deliberately pause forwarding during each bounded observation.
        if fresh or time.monotonic() >= self.next_read:
            try:
                _route(self.slot, self.address, self.route)
            except VpnError as exc:
                # Block sibling relay tasks before yielding to the event loop.
                self.failure = exc
                self.stop.set()
                raise
            self.next_read = time.monotonic() + 2
            if self.remaining() <= 0:
                raise TrafficLimit

    async def copy(self, reader, writer, transfer):
        while data := await asyncio.wait_for(reader.read(16384), 30):
            self.check()
            transfer.write(writer, data)
            await writer.drain()
        writer.write_eof()

    async def client(self, reader, writer):
        remote = None
        transfer = self.budget.attach()
        try:
            async with asyncio.timeout(5):
                refusal = _refusal(await gateway.read_head(reader), self.host, self.token)
                if refusal:
                    writer.write(refusal)
                    await writer.drain()
                    return
            self.check(fresh=True)
            async with asyncio.timeout(8):
                upstream, remote = await _connect(self.route, self.address)
            self.check(fresh=True)
            writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            async with asyncio.timeout(5):
                await writer.drain()
                hello = await _hello(reader, self.host)
            self.check()
            transfer.write(remote, hello)
            await remote.drain()
            tasks = (asyncio.create_task(self.copy(reader, remote, transfer)),
                     asyncio.create_task(self.copy(upstream, writer, transfer)))
            try:
                await asyncio.gather(*tasks)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        except VpnError as exc:
            self.failure = exc
            self.stop.set()
        except TrafficLimit:
            self.stop.set()
        except (OSError, EOFError, ValueError, gateway.UpstreamError):
            if remote is None:
                writer.write(route_listener._FAILURE % b'502 Bad Gateway')
        finally:
            transfer.close()
            if self.budget.exhausted:
                self.stop.set()
            for channel in (remote, writer):
                if channel is not None:
                    if self.stop.is_set() or self.remaining() <= 0:
                        channel.transport.abort()
                    else:
                        channel.close()

    def accept(self, reader, writer):
        if (len(self.clients) >= 4 or self.stop.is_set() or self.remaining() <= 0
                or (writer.get_extra_info('peername') or ('',))[0] != _LOCAL):
            writer.close()
            return
        task = asyncio.create_task(self.client(reader, writer))
        self.clients.add(task)
        task.add_done_callback(self.finished)

    def finished(self, task):
        self.clients.discard(task)
        if not task.cancelled() and task.exception() is not None:
            self.failure = VpnError('mobile_port_unavailable')
            self.stop.set()

    async def serve(self, args, report):
        with _bound(self.route):  # detect unsupported/denied device binding before advertising readiness
            pass
        self.deadline = time.monotonic() + args.seconds
        self.wall = time.time() + args.seconds
        self.next_read = time.monotonic() + 2
        server = await asyncio.start_server(self.accept, _LOCAL, args.diagnostic_port, limit=16384, reuse_address=False)
        try:
            report(state='listening', selected=self.slot, host=_LOCAL, port=server.sockets[0].getsockname()[1],
                   username='workbench', seconds=args.seconds, max_bytes=args.max_bytes)
            while not self.stop.is_set() and self.remaining() > 0 and not self.budget.exhausted:
                try:
                    await asyncio.wait_for(self.stop.wait(), min(self.remaining(), 2))
                except TimeoutError:
                    self.check()
        except TrafficLimit:
            pass
        finally:
            self.stop.set()
            server.close()
            for task in self.clients:
                task.cancel()
            await asyncio.gather(*self.clients, return_exceptions=True)
            await server.wait_closed()
        if self.failure:
            raise self.failure
        report(state='stopped', selected=self.slot, used_bytes=self.budget.snapshot()['used_bytes'],
               reason='traffic_limit' if self.budget.exhausted else 'expired')


def run(args, stream, report):
    if args.preflight is not None:
        return _preflight(args, stream, report)
    if (args.select is None or not 1 <= args.select <= 64 or args.gateway is not None
            or args.diagnostic_port is None or not (args.diagnostic_port == 0 or 1024 <= args.diagnostic_port <= 65535)
            or args.seconds is None or not 1 <= args.seconds <= 900
            or args.max_bytes is None or not 1 <= args.max_bytes <= 64 * 1024 ** 2):
        raise VpnError('invalid_arguments')
    if not args.confirm_owned_service:
        raise VpnError('confirmation_required')
    try:
        asyncio.run(_Port(args, stream).serve(args, report))
    except OSError:
        raise VpnError('mobile_port_unavailable') from None
    except KeyboardInterrupt:
        return 130
    return 0
