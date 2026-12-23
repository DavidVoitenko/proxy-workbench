"""One loopback-only UDP ASSOCIATE listener for a live, owner-measured SOCKS exit."""
from __future__ import annotations

import asyncio
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import hmac
import math
import re
import secrets
import socket
import struct
import time

from proxy_workbench.base import file_vault, secrets as vaults
from proxy_workbench.gateway import server as gateway
from ..checks import engine as proxytool
from proxy_workbench.vpn import udp as vpn_udp
from proxy_workbench.gateway.stats import CountedWriter
from .gateway import _PrivateGateway
from proxy_workbench.base.traffic_budget import TrafficLimit
from proxy_workbench.vpn.personal import PersonalPool


_LOCAL = '127.0.0.1'
_OK = b'\x05\x00\x00\x01'
_ASSOCIATE = b'\x05\x03\x00\x01'
_MAX_PACKET = 1210  # Ten-byte IPv4 SOCKS header plus 1200 application bytes.
_IDLE = 30


def _require(condition):
    if not condition:
        raise ValueError('udp_unavailable')


@dataclass(frozen=True)
class _Term:
    expires: float
    deadline: float
    measured_at: int | None = None


class Approval:
    """No persisted UDP grant. Activate only after the desk has reserved the account."""

    def __init__(self, desk, item, destination, stop):
        settings = vpn_udp._settings()
        host, _, port = destination.partition(':')
        _require(settings and host == settings[0][0] and re.fullmatch('[1-9][0-9]{3,4}', port)
                 and 1024 <= int(port) <= 65535 and item['storage'] == 'file' and item['auth']
                 and item['proxy'].startswith(('socks5://', 'socks5h://')))
        self.target = host, int(port)
        self._proof = vpn_udp._proof(settings)
        self._vault = desk._file
        self._unlock = self._vault.unlock_id
        self._stop = stop
        self.account = item['id'], item['revision'], item['proxy']
        self.pool = PersonalPool(desk)
        self.pool.approve([{k: item[k] for k in ('id', 'revision', 'storage')}], confirm=True)
        self.measurements = vpn_udp.Measurements(time.time)
        self.peer = None
        self.renewing = False
        self.binding = secrets.token_hex(16)
        expires = int(item['checked_at'] + vpn_udp.MAX_AGE)
        today = date.today()
        if item['expires'] and date.fromisoformat(item['expires']) == today:
            tomorrow = datetime.combine(today + timedelta(days=1), datetime.min.time())
            expires = min(expires, tomorrow.timestamp())
        self._start = time.time()
        self.limit = self.term = _Term(expires, time.monotonic() + (expires - self._start))

    def extra_seconds(self):
        return max(0, math.floor(min(self.limit.expires - self.term.expires,
                                     self.limit.deadline - self.term.deadline)))

    def cooldown(self):
        return max(0, math.ceil(self.measurements._last_send + 3 - time.monotonic()))

    def permits_delivery(self):
        self._vault.require_current(self._unlock)
        return self.live()

    def live(self):
        now, elapsed = time.time(), time.monotonic()
        term = self.term
        return (not self._stop.is_set() and max(self._start, term.measured_at or 0) <= now < term.expires
                and elapsed < term.deadline and self._proof == vpn_udp._proof(vpn_udp._settings()))

    def measure(self, service, seconds):
        _require(self.peer is None and self.permits_delivery() and service.slots.take_check())
        try:
            service.check_policy()
            grant, = self.pool._approved
            result = self.measurements.probe(self.pool, grant, self)
            _require(result['result'] == 'passed')
            with self.pool._desk.lock:
                pin = self.recheck()
                self.term = _Term(min(self.limit.expires, result['expires_at'], time.time() + seconds),
                                  min(self.limit.deadline, time.monotonic() + seconds), result['measured_at'])
                self.peer = pin
        finally:
            service.slots.release_check()

    def extend(self, peer, seconds):
        # The desk lock serializes publication with recheck, disconnect and
        # credential changes. Keep the old proof live until the new one passes.
        self.recheck()
        grant, = self.pool._approved
        record = self.measurements._records[grant.key]
        _require(peer.address == self.peer.host and peer.relay_port is not None
                 and hmac.compare_digest(peer.auth_tag, record.peer.auth_tag))
        seconds = min(seconds, self.extra_seconds())
        measured = int(time.time())
        term = _Term(self.term.expires + seconds, self.term.deadline + seconds, measured)
        _require(seconds > 0 and self.permits_delivery())
        record.peer = peer
        record.measured['measured_at'] = measured
        self.term = term

    def stop(self):
        self._stop.set()

    def describe(self, listener):
        info = listener.info()
        info['url'] = None
        status = dict(state='checking')
        info['udp'] = status
        budget = listener.gateway.traffic_budget
        if (not self.live() or listener._closed or listener.gateway.shutting_down
                or budget is not None and budget.exhausted):
            status.update(state='stopped')
        elif self.term.measured_at is not None:
            status.update(state='passed', source='probe', measured_at=self.term.measured_at,
                          expires_at=self.term.expires, target=f'{self.target[0]}:{self.target[1]}',
                          bytes=listener.total_bytes(), binding=self.binding, renewing=self.renewing,
                          limit_at=self.limit.expires, extra_seconds=self.extra_seconds(),
                          cooldown=self.cooldown())
            info['url'] = f'socks5://{_LOCAL}:{listener.port}'
        return info

    def recheck(self):
        # The measurement store checks the login, revision, original check,
        # echo proof and measured relay. An imported owner note cannot pass.
        item, = self.measurements.resolve(self.pool, pin=True)
        pin = item.entry.endpoint
        _require(item.udp is True and self.permits_delivery() and self.peer in (None, pin))
        return pin

    def credentials(self, service):
        # Revalidate the actual login just before authentication. The owner
        # can be waiting for this event loop while settling a disconnect.
        lock = self.pool._desk.lock
        _require(lock.acquire(timeout=.15))
        try:
            self.recheck()
            return service._read_access()
        finally:
            lock.release()


class _Datagram:
    """TrafficBudget may offer a prefix of a stream write. UDP is indivisible."""

    def __init__(self, sock, size):
        self.sock, self.size = sock, size

    def write(self, packet):
        if len(packet) != self.size:
            raise TrafficLimit
        if self.sock.send(packet) != self.size:
            raise OSError


class UdpGateway(_PrivateGateway):
    """Reuse the personal gateway's admission, limits, usage and shutdown path."""

    def __init__(self, *args, approval, **kwargs):
        super().__init__(*args, **kwargs)
        account = self.access.id, self.access.access_revision, self.endpoint.canonical
        _require(self.bind.listen_host == _LOCAL and not self.bind.lan and not self.token
                 and self.vault is approval._vault and approval.account == account)
        self.approval = approval
        host, port = approval.target
        self._header = b'\0\0\0\1' + struct.pack('!4sH', socket.inet_aton(host), port)

    async def handle_http(self, first, reader, writer):
        # This port can never open a general HTTP or CONNECT tunnel.
        return None

    async def handle_socks5(self, reader, writer):
        methods = await reader.readexactly((await reader.readexactly(1))[0])
        if (self.approval.peer is None or writer.get_extra_info('peername')[0] != _LOCAL
                or b'\x00' not in methods):
            writer.write(b'\x05\xff')
            return await writer.drain()
        writer.write(b'\x05\x00')
        await writer.drain()
        if await reader.readexactly(4) != _ASSOCIATE:
            writer.write(b'\x05\x07\x00\x01' + bytes(6))
            return await writer.drain()
        host, port = struct.unpack('!4sH', await reader.readexactly(6))
        if host not in (bytes(4), socket.inet_aton(_LOCAL)) or port < 1024:
            writer.write(b'\x05\x02\x00\x01' + bytes(6))
            return await writer.drain()
        return (port,)

    def check_policy(self, relay_port=None):
        approval = self.approval
        rules = proxytool.load_local_denylist(self.pool.data)
        _require(approval.permits_delivery() and not rules.error and not rules.match(self.endpoint.canonical)
                 and not rules.match(f'{self.endpoint.scheme}://{approval.target[0]}:{approval.target[1]}'))
        if approval.peer is not None:
            _require(vpn_udp._allowed(rules, self.endpoint, approval.peer.host, approval.target, relay_port))

    def _active(self):
        client = self._client.get()
        _require(not self.shutting_down and not self._admission_paused() and self.slots.permits_cache()
                 and not client.reader.peer_eof and not client.writer.is_closing()
                 and (not self.expires or self.expires >= date.today())
                 and (not self.traffic_budget or not self.traffic_budget.exhausted)
                 and not self.pool.denylist.error and self.pool.allowed(self.endpoint.canonical)
                 and self.approval.live())

    async def _upstream(self, stack):
        pin = self.approval.peer
        await asyncio.to_thread(self.check_policy)
        self._active()
        auth = await asyncio.to_thread(self.approval.credentials, self)
        _require(auth.authenticated)
        self._active()
        reader, writer = await asyncio.open_connection(pin.host, pin.port, family=socket.AF_INET, limit=1024)
        stack.callback(writer.close)
        _require(writer.get_extra_info('peername') == (pin.host, pin.port))
        self._active()
        writer.write(auth.socks5_greeting)
        await writer.drain()
        _require(await reader.readexactly(2) == b'\x05\x02')
        await asyncio.to_thread(self.check_policy)
        self._active()
        writer.write(auth.socks5_auth)
        await writer.drain()
        _require(await reader.readexactly(2) == b'\x01\x00')
        self._active()
        writer.write(_ASSOCIATE + bytes(6))
        await writer.drain()
        head, host, port = struct.unpack('!4s4sH', await reader.readexactly(10))
        _require(head == _OK and host in (bytes(4), socket.inet_aton(pin.host)) and port >= 1024)
        await asyncio.to_thread(self.check_policy, port)
        self._active()
        _require(not reader.at_eof())
        return reader, (pin.host, port)

    async def relay(self, reader, writer, port):
        announced = False
        exchange = self._traffic.begin('tunnel')
        outcome = 'error'
        try:
            with ExitStack() as stack:
                async with asyncio.timeout(self.connect_timeout):
                    await self.slots.admit(self._client.get(), self.max_clients)
                    lease = self.pool.reserve()
                    _require(lease is not None)
                    stack.enter_context(lease)
                    _require(lease.proxy == self.endpoint.canonical)
                    self.streams[asyncio.current_task()] = lease
                    stack.callback(self.streams.pop, asyncio.current_task(), None)
                    budget = self.traffic_budget.attach() if self.traffic_budget else None
                    if budget:
                        stack.callback(budget.close)
                    started = time.monotonic()
                    try:
                        control, relay = await self._upstream(stack)
                    except (OSError, asyncio.IncompleteReadError):
                        self.pool.failed(lease.proxy)
                        raise
                    self.pool.connected(lease.proxy, (time.monotonic() - started) * 1000)
                    local, remote = [stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
                                     for _ in range(2)]
                    local.bind((_LOCAL, 0))
                    local.connect((_LOCAL, port))
                    remote.connect(relay)
                    for sock in (local, remote):
                        sock.setblocking(False)
                    exchange.select(lease.proxy)
                    writer.write(_OK + struct.pack('!4sH', socket.inet_aton(_LOCAL), local.getsockname()[1]))
                    announced = True
                    await writer.drain()
                await self._forward(reader, control, local, remote, relay[1], exchange, budget)
                outcome = 'ok' if exchange.bytes['bytes_down'] else 'empty'
        except TrafficLimit:
            outcome = 'stopped'
        except asyncio.CancelledError:
            outcome = 'stopped'
            raise
        except (ValueError, OSError, asyncio.IncompleteReadError, gateway.UpstreamError,
                vaults.SecretError, file_vault.VaultError):
            if not announced:
                writer.write(b'\x05\x01\x00\x01' + bytes(6))
                await writer.drain()
        finally:
            exchange.finish(outcome)

    async def _forward(self, reader, control, local, remote, relay_port, exchange, budget):
        loop = asyncio.get_running_loop()
        controls = [asyncio.create_task(stream.read(1)) for stream in (reader, control)]
        packets = {}
        idle = loop.time() + _IDLE
        outstanding = 0
        try:
            while True:
                for sock in (local, remote):
                    if sock not in packets:
                        packets[sock] = asyncio.create_task(loop.sock_recv(sock, _MAX_PACKET + 1))
                remaining = min(idle - loop.time(), self.approval.term.deadline - time.monotonic())
                ready, _ = await asyncio.wait([*controls, *packets.values()], timeout=remaining,
                                              return_when=asyncio.FIRST_COMPLETED)
                if loop.time() >= idle or any(task.done() for task in controls):
                    return
                if not ready:
                    # An in-place extension may have moved the previous deadline
                    # during this wait. It never resets an association's idle timer.
                    if self.approval.live():
                        continue
                    return
                for source in (remote, local):
                    if packets[source] not in ready:
                        continue
                    data = packets.pop(source).result()
                    if not len(self._header) < len(data) <= _MAX_PACKET or not data.startswith(self._header):
                        continue
                    if source is local:
                        target, field = remote, 'bytes_up'
                    elif outstanding:
                        target, field = local, 'bytes_down'
                    else:
                        continue
                    await asyncio.to_thread(self.check_policy, relay_port)
                    self._active()
                    if loop.time() >= idle or control.at_eof() or any(task.done() for task in controls):
                        return
                    first_reply = source is remote and not exchange.bytes['bytes_down']
                    CountedWriter(_Datagram(target, len(data)), exchange, field, budget).write(data)
                    if first_reply:
                        self.pool.outcome(self.endpoint.canonical, 'tunnel_bytes')
                    outstanding = min(64, outstanding + (1 if source is local else -1))
                    idle = loop.time() + _IDLE
        finally:
            tasks = [*controls, *packets.values()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
