"""One short-lived, authenticated CONNECT listener per approved Linux USB modem."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
import hashlib
import hmac
import io
import json
import re
import secrets
import signal
import socket
import threading
import time

from proxy_workbench.gateway import server as gateway
from . import route_listener, trusted_networks_linux as linux
from proxy_workbench.sites.browser_check import normalize_domain
from proxy_workbench.base.browser_origin import public_ipv4
from proxy_workbench.base.route_policy import unique_fields
from proxy_workbench.base.traffic_budget import TrafficBudget, TrafficLimit
from .trusted_modems_watch import ProfileReader
from proxy_workbench.vpn.exits import VpnError


_LOCAL = '127.0.0.1'
_PATH_LOSS = {'mobile_path_mismatch', 'mobile_path_unavailable', 'network_ambiguous', 'manager_unavailable'}
_WATCH_LOSS = {'mobile_activation_changed', 'mobile_sim_unavailable', 'state_changed'}
_AUTH = (b'HTTP/1.1 407 Proxy Authentication Required\r\nProxy-Authenticate: Basic realm="proxy-workbench"\r\n'
         b'Connection: close\r\nContent-Length: 0\r\n\r\n')


def _limits(port, seconds, max_bytes):
    return (type(port) is int and (port == 0 or 1024 <= port <= 65535)
            and type(seconds) is int and 1 <= seconds <= 900
            and type(max_bytes) is int and 1 <= max_bytes <= 64 * 1024 ** 2)


def _token(value):
    return type(value) is str and re.fullmatch('[a-zA-Z0-9_-]{43}', value) and len(set(value)) >= 12


def _ports(ports, slots):
    if type(ports) is not dict or ports.keys() != set(map(str, slots)):
        raise ValueError
    tokens, numbers = set(), set()
    required = {'token', 'review', 'port', 'seconds', 'max_bytes'}
    for spec in ports.values():
        if (type(spec) is not dict or spec.keys() - {'resume_seconds'} != required
                or not _limits(spec['port'], spec['seconds'], spec['max_bytes'])
                or not _token(spec['token']) or spec['token'] in tokens or spec['port'] in numbers):
            raise ValueError
        if 'resume_seconds' in spec:
            window = spec['resume_seconds']
            if type(window) is not int or not 1 <= window <= spec['seconds']:
                raise ValueError
        _validate_review(spec['review'])
        tokens.add(spec['token'])
        if spec['port']:
            numbers.add(spec['port'])


def _service(stream, args):
    checking = args.preflight is not None
    limit = 32768 if args.start_ports else 16384 if checking else 1024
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
        if args.start_ports:
            if fields - {'group_max_bytes'} != {'ports'}:
                raise ValueError
            _ports(data['ports'], args.start_ports)
            if 'group_max_bytes' in data:
                cap = data['group_max_bytes']
                if type(cap) is not int or not 1 <= cap <= sum(row['max_bytes'] for row in data['ports'].values()):
                    raise ValueError
            return data
        if checking:
            if not fields and not args.require_review:
                return data
            if (fields != {'reviews'} or type(data['reviews']) is not dict
                    or not data['reviews'].keys() <= set(map(str, args.preflight))):
                raise ValueError
            return data
        if fields != ({'token', 'review'} if args.require_review else {'token'}):
            raise ValueError
        if not _token(data['token']):
            raise ValueError
        return data
    except VpnError:
        raise
    except (ValueError, TypeError, OSError, RecursionError):
        raise VpnError('invalid_mobile_service') from None


def _route(slot, address, previous=None, *, watch=False, recovering=False):
    try:
        if watch:
            return ProfileReader().read_route(slot, address, previous, recovering=recovering)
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


def _validate_review(review):
    if type(review) is not str or not re.fullmatch('[0-9a-f]{96}', review):
        raise VpnError('invalid_mobile_review')


def _match(review, slot, host, route):
    _validate_review(review)
    if not hmac.compare_digest(review, _review(slot, host, route, review[:32])):
        raise VpnError('mobile_path_mismatch')


def _selection(args, slots):
    if args.preflight is not None and args.start_ports is not None:
        raise VpnError('invalid_arguments')
    if (any(value is not None for value in (args.select, args.gateway, args.diagnostic_port,
                                           args.seconds, args.max_bytes))
            or not slots or len(set(slots)) != len(slots) or not all(1 <= slot <= 64 for slot in slots)):
        raise VpnError('invalid_arguments')
    if not args.confirm_owned_service:
        raise VpnError('confirmation_required')


def _preflight(args, stream, report):
    slots = args.preflight
    data = _service(stream, args)
    host, address, reviews = data['host'], data['address'], data.get('reviews')
    rows = []
    observed = {}
    for slot in slots:
        row = dict(slot=slot, ready=False, route=False, binding=None, matched=None)
        rows.append(row)
        try:
            route = _route(slot, address, watch=args.watch_profile)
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
    report(state='preflight', ready=ready, slots=rows, **({'watch_profile': True} if args.watch_profile else {}))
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


class _Paused(Exception):
    """End this connection while the observer checks for the original path."""


class _GroupBudget:
    """One foreground run. Only its asyncio loop touches this allowance."""

    def __init__(self, maximum):
        self.maximum = self.remaining = maximum
        self.stops = []

    def write(self, transfer, writer, data):
        # No await between clipping, the per-port write and charging exactly
        # what that write accepted. Neither direction can spend the same byte.
        if not self.remaining:
            raise TrafficLimit
        self.remaining -= transfer.write(writer, data[:self.remaining])
        if not self.remaining:
            for stop in self.stops:
                stop.set()  # Includes idle listeners and ports waiting to recover.

    def snapshot(self):
        return dict(max_bytes=self.maximum, used_bytes=self.maximum - self.remaining,
                    remaining_bytes=self.remaining)


class _Port:
    def __init__(self, slot, host, address, spec, watch=False, shared=None):
        self.watch = watch
        self.losses = _PATH_LOSS | _WATCH_LOSS if watch else _PATH_LOSS
        self.slot, self.host, self.address = slot, host, address
        self.token = spec['token'].encode('ascii')
        self.number, self.seconds, self.maximum = spec['port'], spec['seconds'], spec['max_bytes']
        self.budget = TrafficBudget(self.maximum)
        self.checking = asyncio.Lock()
        self.server = None
        self.ready = False
        self.resume_seconds = spec.get('resume_seconds')
        self.paused = asyncio.Event()
        self.stop = asyncio.Event()
        self.shared = shared
        if shared is not None:
            shared.stops.append(self.stop)
        self.failure = None
        self.clients = {}

    def remaining(self):
        return min(self.deadline - time.monotonic(), self.wall - time.time())

    def require_active(self):
        if self.stop.is_set() or self.remaining() <= 0 or self.budget.exhausted:
            raise TrafficLimit

    def read_route(self, previous=None, *, recovering=False):
        if self.watch:
            return _route(self.slot, self.address, previous, watch=True, recovering=recovering)
        return _route(self.slot, self.address, previous)

    async def check(self, *, fresh=False):
        # Pause both directions of this port during a bounded observation.
        # Other modems and their deadlines must not wait for its system bus.
        async with self.checking:
            self.require_active()
            if self.paused.is_set():
                raise _Paused
            if fresh or time.monotonic() >= self.next_read:
                try:
                    await asyncio.to_thread(self.read_route, self.route)
                except VpnError as exc:
                    if self.resume_seconds and exc.code in self.losses:
                        self.pause_reason = exc.code
                        self.pause_deadline = time.monotonic() + self.resume_seconds
                        self.pause_wall = time.time() + self.resume_seconds
                        self.paused.set()
                        raise _Paused from None
                    self.failure = exc
                    self.stop.set()
                    raise
                self.next_read = time.monotonic() + 2
                self.require_active()

    def forward(self, transfer, writer, data):
        if self.shared is None:
            transfer.write(writer, data)
        else:
            self.shared.write(transfer, writer, data)

    async def copy(self, reader, writer, transfer):
        while data := await asyncio.wait_for(reader.read(16384), 30):
            await self.check()
            self.forward(transfer, writer, data)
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
            await self.check(fresh=True)
            async with asyncio.timeout(8):
                upstream, remote = await _connect(self.route, self.address)
            await self.check(fresh=True)
            writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            async with asyncio.timeout(5):
                await writer.drain()
                hello = await _hello(reader, self.host)
            await self.check()
            self.forward(transfer, remote, hello)
            await remote.drain()
            tasks = (asyncio.create_task(self.copy(reader, remote, transfer)),
                     asyncio.create_task(self.copy(upstream, writer, transfer)))
            try:
                await asyncio.gather(*tasks)
            finally:
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
        except _Paused:
            pass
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
                    if self.stop.is_set() or self.paused.is_set() or self.remaining() <= 0:
                        channel.transport.abort()
                    else:
                        channel.close()

    def accept(self, reader, writer):
        if (not self.ready or self.paused.is_set() or self.stop.is_set() or self.remaining() <= 0
                or len(self.clients) >= 4 or (writer.get_extra_info('peername') or ('',))[0] != _LOCAL):
            writer.close()
            return
        task = asyncio.create_task(self.client(reader, writer))
        self.clients[task] = writer
        task.add_done_callback(self.finished)

    def finished(self, task):
        self.clients.pop(task)
        if not task.cancelled() and task.exception() is not None:
            self.failure = VpnError('mobile_port_unavailable')
            self.stop.set()

    async def reserve(self):
        self.server = await asyncio.start_server(self.accept, _LOCAL, self.number, limit=16384,
                                                 reuse_address=False, start_serving=False)
        self.number = self.server.sockets[0].getsockname()[1]

    def activate(self):
        self.deadline = time.monotonic() + self.seconds
        self.wall = time.time() + self.seconds
        self.next_read = time.monotonic() + 2
        self.ready = True
        details = dict(port=self.number, seconds=self.seconds, max_bytes=self.maximum)
        if self.resume_seconds:
            details['resume_seconds'] = self.resume_seconds
        return details

    async def disconnect(self):
        # Cancellation can precede the first step of client(), before its
        # finally clause can close this socket.
        for task, writer in self.clients.items():
            writer.transport.abort()
            task.cancel()
        await asyncio.gather(*self.clients, return_exceptions=True)

    async def close(self):
        self.stop.set()
        if self.server is not None:
            self.server.close()
            await self.disconnect()
            await self.server.wait_closed()
            self.server = None

    def require_window(self):
        self.require_active()
        if time.time() >= self.pause_wall or time.monotonic() >= self.pause_deadline:
            raise TimeoutError

    async def recover(self, report):
        # Keep the loopback number reserved but reject every new client.
        # The original clock and allowance keep running throughout recovery.
        await self.disconnect()
        self.require_active()
        details = dict(selected=self.slot, port=self.number, used_bytes=self.budget.snapshot()['used_bytes'])
        report(state='paused', reason=self.pause_reason, resume_seconds=self.resume_seconds, **details)
        try:
            async with asyncio.timeout(self.pause_deadline - time.monotonic()):
                while True:
                    await asyncio.sleep(min(2, self.resume_seconds / 2))
                    self.require_window()
                    try:
                        candidate = await asyncio.to_thread(self.read_route, self.route, recovering=True)
                        self.require_window()
                        # A fresh binding is mandatory. This probe never connects.
                        with _bound(candidate):
                            if self.watch:
                                # Catch another flap during the bind and reject
                                # stale activations without renewing the window.
                                await asyncio.to_thread(self.read_route, candidate)
                    except VpnError as exc:
                        if exc.code not in self.losses:
                            raise
                        continue
                    self.require_window()
                    if self.watch:
                        details['reactivated'] = candidate != self.route
                        self.route = candidate
                    self.next_read = time.monotonic() + 2
                    self.paused.clear()
                    report(state='resumed', **details)
                    return
        except TimeoutError:
            # When both timers fire in the same event-loop turn, the original
            # lifetime and traffic limit take precedence over a reconnect.
            if self.deadline <= self.pause_deadline or self.wall <= self.pause_wall:
                while True:
                    self.require_active()
                    monotonic, wall = time.monotonic(), time.time()
                    wait = min(self.deadline - monotonic, self.wall - wall,
                               self.pause_deadline - monotonic, self.pause_wall - wall)
                    if wait <= 0:
                        break
                    try:
                        await asyncio.wait_for(self.stop.wait(), wait)
                    except TimeoutError:
                        continue
            self.require_active()
            raise VpnError('mobile_resume_timeout') from None

    async def observe(self, report):
        try:
            while not self.stop.is_set():
                try:
                    await asyncio.wait_for(self.paused.wait(), 2)
                except TimeoutError:
                    try:
                        await self.check()
                    except _Paused:
                        pass
                if self.paused.is_set():
                    await self.recover(report)
        except TrafficLimit:
            pass
        except VpnError as exc:
            self.failure = exc
        except Exception:
            self.failure = VpnError('mobile_port_unavailable')
        finally:
            self.stop.set()

    async def serve(self, report, group):
        observer = asyncio.create_task(self.observe(report))
        try:
            await asyncio.wait_for(self.stop.wait(), max(0, self.remaining()))
            reason = 'signal'
        except TimeoutError:
            reason = 'expired'
        finally:
            observer.cancel()
            await asyncio.gather(observer, return_exceptions=True)
            await self.close()
        if self.failure:
            if not group:
                raise self.failure
            reason = self.failure.code
        elif self.budget.exhausted:
            reason = 'traffic_limit'
        elif self.remaining() <= 0:
            reason = 'expired'
        elif self.shared is not None and not self.shared.remaining:
            reason = 'group_traffic_limit'
        report(state='stopped', selected=self.slot, used_bytes=self.budget.snapshot()['used_bytes'], reason=reason)


async def _serve(data, slots, report, group, watch=False):
    shared = _GroupBudget(data['group_max_bytes']) if group and 'group_max_bytes' in data else None
    ports = [_Port(slot, data['host'], data['address'], data['ports'][str(slot)], watch, shared) for slot in slots]
    loop = asyncio.get_running_loop()
    interrupted = None

    def status(**event):
        if shared is not None:
            event['group_budget'] = shared.snapshot()
        report(**event)

    async def read_routes():
        return await asyncio.gather(*(asyncio.to_thread(p.read_route) for p in ports))

    def stop(number, frame):
        nonlocal interrupted
        interrupted = number
        for port in ports:
            loop.call_soon_threadsafe(port.stop.set)

    with ExitStack() as stack:
        if threading.current_thread() is threading.main_thread():
            for sig in (signal.SIGINT, signal.SIGTERM):
                previous = signal.signal(sig, stop)
                stack.callback(signal.signal, sig, previous)
        routes = await read_routes()
        if interrupted:
            return 128 + interrupted
        observed = set()
        for port, route in zip(ports, routes):
            spec = data['ports'][str(port.slot)]
            if 'review' in spec:
                _match(spec['review'], port.slot, port.host, route)
            keys = (route.physical, route.interface, route.index)
            if not observed.isdisjoint(keys):
                raise VpnError('network_ambiguous')
            observed.update(keys)
            port.route = route
        for port in ports:
            with _bound(port.route):
                pass

        try:
            # Reserve fixed numbers first so automatic assignment cannot steal
            # them. A partially started group cannot accept a single client.
            for port in sorted(ports, key=lambda p: p.number == 0):
                await port.reserve()
            # A modem can be replaced while another slot is still being
            # checked or reserved. A successful bind alone cannot prove its
            # identity. Compare every slot with the exact reviewed route.
            if interrupted:
                return 128 + interrupted
            if group and await read_routes() != routes:
                raise VpnError('mobile_path_mismatch')
            if interrupted:
                return 128 + interrupted
            for port in ports:
                await port.server.start_serving()
            if interrupted:
                return 128 + interrupted
            details = dict(state='listening', host=_LOCAL, username='workbench')
            if watch:
                details['watch_profile'] = True
            if group:
                status(**details, slots=[dict(slot=p.slot, **p.activate()) for p in ports])
            else:
                report(**details, selected=ports[0].slot, **ports[0].activate())
            await asyncio.gather(*(port.serve(status, group) for port in ports))
        finally:
            await asyncio.gather(*(port.close() for port in ports))
        if shared is not None:
            report(state='group_stopped', **shared.snapshot())
        if interrupted:
            return 128 + interrupted
        return 3 if any(p.failure for p in ports) else 0


def run(args, stream, report):
    group = args.start_ports is not None
    if group or args.preflight is not None:
        slots = args.start_ports if group else args.preflight
        _selection(args, slots)
        if not group:
            return _preflight(args, stream, report)
        data = _service(stream, args)
        if args.watch_profile and any('resume_seconds' not in spec for spec in data['ports'].values()):
            raise VpnError('invalid_mobile_service')
    else:
        if (args.watch_profile or args.select is None or not 1 <= args.select <= 64 or args.gateway is not None
                or not _limits(args.diagnostic_port, args.seconds, args.max_bytes)):
            raise VpnError('invalid_arguments')
        if not args.confirm_owned_service:
            raise VpnError('confirmation_required')
        data = _service(stream, args)
        slots = [args.select]
        spec = dict(port=args.diagnostic_port, seconds=args.seconds, max_bytes=args.max_bytes, token=data['token'])
        if args.require_review:
            spec['review'] = data['review']
        data['ports'] = {str(args.select): spec}
    try:
        return asyncio.run(_serve(data, slots, report, group, args.watch_profile))
    except OSError:
        raise VpnError('mobile_port_unavailable') from None
    except KeyboardInterrupt:
        return 130
