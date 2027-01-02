"""Loopback-safe TCP/UDP port gate, friend bridge, and session lifecycle for peers.

Enforces exact per-peer `(protocol, port)` allowlists verified via `PeerStore.authorize_gate`,
forwards strictly to `127.0.0.1:<port>`, and drops all active TCP streams and UDP
associations immediately upon revocation, expiration, or active protection conflicts.
"""
from __future__ import annotations

import asyncio
from contextlib import suppress
import struct
import threading
import time

from proxy_workbench.unblock.nodes.model import UnblockError
from .exits import VpnError
from .peers import DEFAULT_WG_PORT, PeerStore, protection_conflicts


_LOOPBACK = '127.0.0.1'
_MAGIC = b'PWP1'
_PROTO_TCP = b'T'
_PROTO_UDP = b'U'
_HANDSHAKE_TIMEOUT = 5.0
_MAX_HANDSHAKE_BYTES = 256
_TCP_CHUNK = 64 * 1024
_TCP_IDLE = 300.0
_UDP_IDLE = 120.0
_MAX_UDP_PAYLOAD = 65507
_MAX_TCP_PER_PEER = 64
_MAX_TCP_TOTAL = 256
_MAX_UDP_PER_PEER = 32
_MAX_UDP_TOTAL = 128


def _encode_header(proto: bytes, port: int, peer_id: str, token: str) -> bytes:
    pid_bytes = peer_id.encode('ascii')
    tok_bytes = token.encode('ascii')
    return _MAGIC + proto + struct.pack('!H', port) + bytes([len(pid_bytes)]) + pid_bytes + bytes([len(tok_bytes)]) + tok_bytes


def _parse_udp_packet(data: bytes) -> tuple[int, str, str, bytes] | None:
    if len(data) < 9 or data[:4] != _MAGIC or data[4:5] != _PROTO_UDP:
        return None
    port = struct.unpack_from('!H', data, 5)[0]
    if not 1 <= port <= 65535:
        return None
    pos = 7
    pid_len = data[pos]
    pos += 1
    if not 1 <= pid_len <= 32 or pos + pid_len + 1 > len(data):
        return None
    try:
        peer_id = data[pos:pos + pid_len].decode('ascii')
    except UnicodeDecodeError:
        return None
    pos += pid_len
    tok_len = data[pos]
    pos += 1
    if not 1 <= tok_len <= 96 or pos + tok_len > len(data):
        return None
    try:
        token = data[pos:pos + tok_len].decode('ascii')
    except UnicodeDecodeError:
        return None
    pos += tok_len
    return port, peer_id, token, data[pos:]


def _parse_udp_reply(data: bytes) -> tuple[int, bytes] | None:
    if len(data) < 7 or data[:4] != _MAGIC or data[4:5] != _PROTO_UDP:
        return None
    port = struct.unpack_from('!H', data, 5)[0]
    if not 1 <= port <= 65535:
        return None
    return port, data[7:]


def format_minecraft_lan_motd(title: str, port: int) -> bytes:
    """Format a Minecraft Java LAN multicast announcement payload."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise VpnError('invalid_port')
    if type(title) is not str:
        title = 'Minecraft World'
    clean = ''.join(ch for ch in title if ch.isprintable() and ch not in '[]').strip()[:60]
    if not clean:
        clean = 'Minecraft World'
    return f'[MOTD]{clean}[/MOTD][AD]{port}[/AD]'.encode('utf-8')


class _UdpGateProtocol(asyncio.DatagramProtocol):
    def __init__(self, gate: PortGate):
        self._gate = gate
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, addr):
        if len(data) > _MAX_UDP_PAYLOAD:
            return
        parsed = _parse_udp_packet(data)
        if parsed is None:
            return
        port, peer_id, token, payload = parsed
        if not self._gate.store.authorize_gate(peer_id, token, 'udp', port):
            return
        self._gate._handle_udp_packet(peer_id, addr, port, payload)


class _UdpAssocProtocol(asyncio.DatagramProtocol):
    def __init__(self, gate: PortGate, key: tuple, port: int):
        self._gate = gate
        self._key = key
        self._port = port
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, _addr):
        self._gate._handle_udp_reply(self._key, self._port, data)


class PortGate:
    """Loopback-only TCP and UDP gate enforcing per-peer allowlists with instant revoke."""

    def __init__(
        self,
        store: PeerStore,
        *,
        bind_host: str = _LOOPBACK,
        tcp_port: int = 0,
        udp_port: int = 0,
    ):
        self.store = store
        self.bind_host = bind_host
        self._wanted_tcp_port = tcp_port
        self._wanted_udp_port = udp_port
        self.tcp_port: int | None = None
        self.udp_port: int | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._thread: threading.Thread | None = None
        self._start_error: BaseException | None = None
        self._tcp_streams: dict[str, set[tuple[asyncio.Task, object, object]]] = {}
        self._tcp_total = 0
        # key = (peer_id, client_addr, target_port) -> [transport, last_seen, peer_id, client_addr]
        self._udp_assocs: dict[tuple, list] = {}
        self._udp_transport: asyncio.DatagramTransport | None = None
        self._stats_lock = threading.Lock()
        self._activity: dict[str, dict] = {}

    def _entry_for(self, peer_id: str) -> dict:
        entry = self._activity.get(peer_id)
        if entry is None:
            entry = {
                'active_streams': 0,
                'udp_sessions': 0,
                'connections': 0,
                'first_seen_at': None,
                'last_seen_at': None,
                'last_udp_mono': None,
            }
            self._activity[peer_id] = entry
        entry['dropped'] = False
        return entry

    def _note_tcp_open(self, peer_id: str) -> None:
        now = int(time.time())
        with self._stats_lock:
            entry = self._entry_for(peer_id)
            entry['active_streams'] += 1
            entry['connections'] += 1
            if entry['first_seen_at'] is None:
                entry['first_seen_at'] = now
            entry['last_seen_at'] = now

    def _note_tcp_close(self, peer_id: str) -> None:
        with self._stats_lock:
            entry = self._activity.get(peer_id)
            if entry is not None and entry['active_streams'] > 0:
                entry['active_streams'] -= 1

    def _note_udp_open(self, peer_id: str) -> None:
        now = int(time.time())
        mono = time.monotonic()
        with self._stats_lock:
            entry = self._entry_for(peer_id)
            entry['udp_sessions'] += 1
            entry['connections'] += 1
            if entry['first_seen_at'] is None:
                entry['first_seen_at'] = now
            entry['last_seen_at'] = now
            entry['last_udp_mono'] = mono

    def _note_udp_seen(self, peer_id: str) -> None:
        now = int(time.time())
        mono = time.monotonic()
        with self._stats_lock:
            entry = self._entry_for(peer_id)
            entry['last_seen_at'] = now
            entry['last_udp_mono'] = mono

    def _note_udp_close(self, peer_id: str) -> None:
        with self._stats_lock:
            entry = self._activity.get(peer_id)
            if entry is not None and entry['udp_sessions'] > 0:
                entry['udp_sessions'] -= 1
                if entry['udp_sessions'] == 0:
                    entry['last_udp_mono'] = None

    def active_connections(self) -> dict[str, dict]:
        """The same counters as the window of the home computer names them. Without secrets."""
        with self._stats_lock:
            return {peer_id: {
                'tcp': entry['active_streams'],
                'udp': entry['udp_sessions'],
                'connected': entry['active_streams'] > 0 or entry['udp_sessions'] > 0,
                'last_seen': entry['last_seen_at'],
            } for peer_id, entry in self._activity.items() if not entry['dropped']}

    def peer_activity(self) -> dict[str, dict]:
        """Return JSON-safe live connection counters per peer without secrets."""
        mono = time.monotonic()
        with self._stats_lock:
            snapshot = {}
            for peer_id, entry in self._activity.items():
                udp_recent = (
                    entry['udp_sessions'] > 0
                    and entry['last_udp_mono'] is not None
                    and (mono - entry['last_udp_mono']) < _UDP_IDLE
                )
                snapshot[peer_id] = {
                    'connected': entry['active_streams'] > 0 or udp_recent,
                    'active_streams': entry['active_streams'],
                    'udp_sessions': entry['udp_sessions'],
                    'connections': entry['connections'],
                    'first_seen_at': entry['first_seen_at'],
                    'last_seen_at': entry['last_seen_at'],
                }
            return snapshot

    def start(self) -> PortGate:
        if self._thread is not None and self._thread.is_alive():
            return self
        ready = threading.Event()
        self._start_error = None

        async def runner():
            self._loop = asyncio.get_running_loop()
            self._stop_event = asyncio.Event()
            tcp_server = None
            reaper = None
            try:
                tcp_server = await asyncio.start_server(
                    self._handle_tcp, self.bind_host, self._wanted_tcp_port, limit=_TCP_CHUNK
                )
                self.tcp_port = tcp_server.sockets[0].getsockname()[1]
                self._udp_transport, _ = await self._loop.create_datagram_endpoint(
                    lambda: _UdpGateProtocol(self),
                    local_addr=(self.bind_host, self._wanted_udp_port),
                )
                self.udp_port = self._udp_transport.get_extra_info('sockname')[1]
                reaper = asyncio.create_task(self._reap_udp())
            except BaseException as exc:
                self._start_error = exc
                if tcp_server is not None:
                    tcp_server.close()
                if self._udp_transport is not None:
                    self._udp_transport.close()
                    self._udp_transport = None
                self.tcp_port = self.udp_port = None
                ready.set()
                return
            ready.set()
            await self._stop_event.wait()
            if reaper is not None:
                reaper.cancel()
                with suppress(asyncio.CancelledError):
                    await reaper
            tcp_server.close()
            self._close_all_udp()
            self._cancel_all_tcp()
            with suppress(OSError):
                await tcp_server.wait_closed()
            if self._udp_transport is not None:
                self._udp_transport.close()
                self._udp_transport = None
            tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            for t in tasks:
                t.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

        self._thread = threading.Thread(target=lambda: asyncio.run(runner()), name='vpn-peer-gate', daemon=True)
        self._thread.start()
        ready.wait(10.0)
        if self._start_error is not None:
            self._thread.join(5.0)
            self._thread = None
            raise self._start_error
        if self.tcp_port is None or self.udp_port is None:
            raise VpnError('invalid_request')
        return self

    def close(self) -> None:
        thread = self._thread
        loop = self._loop
        stop = self._stop_event
        if thread is not None and thread.is_alive():
            if loop is not None and stop is not None:
                with suppress(RuntimeError):
                    loop.call_soon_threadsafe(stop.set)
            thread.join(10.0)
        self._thread = None
        self._loop = None
        self._stop_event = None
        self.tcp_port = None
        self.udp_port = None
        with self._stats_lock:
            self._activity.clear()

    def drop_peer(self, peer_id: str) -> None:
        """Immediately cancel and abort every TCP stream and UDP association of a peer."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        with suppress(RuntimeError):
            loop.call_soon_threadsafe(self._drop_peer_on_loop, peer_id)

    def _drop_peer_on_loop(self, peer_id: str) -> None:
        entries = self._tcp_streams.pop(peer_id, set())
        for task, writer, remote_writer in list(entries):
            if writer is not None:
                with suppress(Exception):
                    writer.transport.abort()
            if remote_writer is not None:
                with suppress(Exception):
                    remote_writer.transport.abort()
            task.cancel()
        for key in [k for k, entry in self._udp_assocs.items() if entry[2] == peer_id]:
            entry = self._udp_assocs.pop(key, None)
            if entry is not None:
                if len(entry) > 4 and entry[4] is not None:
                    with suppress(Exception):
                        entry[4].cancel()
                if entry[0] is not None:
                    with suppress(Exception):
                        entry[0].close()
        with self._stats_lock:
            stats = self._activity.get(peer_id)
            if stats is not None:
                stats['active_streams'] = 0
                stats['udp_sessions'] = 0
                stats['last_udp_mono'] = None
                stats['dropped'] = True

    def _cancel_all_tcp(self) -> None:
        for peer_id in list(self._tcp_streams):
            self._drop_peer_on_loop(peer_id)

    def _close_all_udp(self) -> None:
        for key in list(self._udp_assocs):
            entry = self._udp_assocs.pop(key, None)
            if entry is not None:
                self._note_udp_close(entry[2])
                if entry[0] is not None:
                    with suppress(Exception):
                        entry[0].close()

    async def _reap_udp(self) -> None:
        while True:
            await asyncio.sleep(15.0)
            now = time.monotonic()
            for key, entry in list(self._udp_assocs.items()):
                if now - entry[1] >= _UDP_IDLE:
                    self._udp_assocs.pop(key, None)
                    self._note_udp_close(entry[2])
                    if entry[0] is not None:
                        with suppress(Exception):
                            entry[0].close()

    def _handle_udp_packet(self, peer_id: str, client_addr, port: int, payload: bytes) -> None:
        key = (peer_id, client_addr, port)
        entry = self._udp_assocs.get(key)
        if entry is not None:
            entry[1] = time.monotonic()
            self._note_udp_seen(peer_id)
            transport = entry[0]
            if transport is not None and not transport.is_closing():
                with suppress(OSError):
                    transport.sendto(payload, (_LOOPBACK, port))
            return
        peer_count = sum(1 for item in self._udp_assocs.values() if item[2] == peer_id)
        if peer_count >= _MAX_UDP_PER_PEER or len(self._udp_assocs) >= _MAX_UDP_TOTAL:
            return
        task = asyncio.create_task(self._open_udp_assoc(key, peer_id, client_addr, port, payload))
        # Hold placeholder slot to enforce cap under concurrent bursts.
        self._udp_assocs[key] = [None, time.monotonic(), peer_id, client_addr, task]
        self._note_udp_open(peer_id)

    async def _open_udp_assoc(self, key: tuple, peer_id: str, client_addr, port: int, payload: bytes) -> None:
        try:
            transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
                lambda: _UdpAssocProtocol(self, key, port),
                local_addr=(_LOOPBACK, 0),
            )
            entry = self._udp_assocs.get(key)
            if entry is None:
                transport.close()
                return
            entry[0] = transport
            entry[1] = time.monotonic()
            with suppress(OSError):
                transport.sendto(payload, (_LOOPBACK, port))
        except BaseException as exc:
            removed = self._udp_assocs.pop(key, None)
            if removed is not None:
                self._note_udp_close(peer_id)
            if isinstance(exc, asyncio.CancelledError):
                raise

    def _handle_udp_reply(self, key: tuple, port: int, payload: bytes) -> None:
        entry = self._udp_assocs.get(key)
        if entry is None or self._udp_transport is None or self._udp_transport.is_closing():
            return
        entry[1] = time.monotonic()
        self._note_udp_seen(entry[2])
        frame = _MAGIC + _PROTO_UDP + struct.pack('!H', port) + payload
        if len(frame) <= _MAX_UDP_PAYLOAD:
            with suppress(OSError):
                self._udp_transport.sendto(frame, entry[3])

    async def _read_handshake(self, reader: asyncio.StreamReader) -> tuple[int, str, str] | None:
        head = await reader.readexactly(8)
        if head[:4] != _MAGIC or head[4:5] != _PROTO_TCP:
            return None
        port = struct.unpack_from('!H', head, 5)[0]
        pid_len = head[7]
        if not 1 <= port <= 65535 or not 1 <= pid_len <= 32:
            return None
        peer_id = (await reader.readexactly(pid_len)).decode('ascii')
        tok_len = (await reader.readexactly(1))[0]
        if not 1 <= tok_len <= 96 or 9 + pid_len + tok_len > _MAX_HANDSHAKE_BYTES:
            return None
        token = (await reader.readexactly(tok_len)).decode('ascii')
        return port, peer_id, token

    async def _handle_tcp(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        task = asyncio.current_task()
        peer_id: str | None = None
        remote_writer: asyncio.StreamWriter | None = None
        record = None
        registered = False
        counted_stream = False
        try:
            async with asyncio.timeout(_HANDSHAKE_TIMEOUT):
                parsed = await self._read_handshake(reader)
            if parsed is None:
                writer.write(b'NO')
                with suppress(OSError):
                    await writer.drain()
                return
            port, peer_id, token = parsed
            if not self.store.authorize_gate(peer_id, token, 'tcp', port):
                writer.write(b'NO')
                with suppress(OSError):
                    await writer.drain()
                return
            peer_set = self._tcp_streams.setdefault(peer_id, set())
            if len(peer_set) >= _MAX_TCP_PER_PEER or self._tcp_total >= _MAX_TCP_TOTAL:
                writer.write(b'NO')
                with suppress(OSError):
                    await writer.drain()
                return
            record = (task, writer, None)
            peer_set.add(record)
            self._tcp_total += 1
            registered = True

            try:
                async with asyncio.timeout(5.0):
                    remote_reader, remote_writer = await asyncio.open_connection(
                        _LOOPBACK, port, limit=_TCP_CHUNK
                    )
            except (OSError, TimeoutError):
                writer.write(b'NO')
                with suppress(OSError):
                    await writer.drain()
                return

            peer_set.discard(record)
            record = (task, writer, remote_writer)
            peer_set.add(record)

            # Re-check authorization in case the peer was revoked during dial.
            if not self.store.authorize_gate(peer_id, token, 'tcp', port):
                writer.write(b'NO')
                with suppress(OSError):
                    await writer.drain()
                return

            self._note_tcp_open(peer_id)
            counted_stream = True
            writer.write(b'OK')
            await writer.drain()

            moved = [time.monotonic()]
            async with asyncio.TaskGroup() as group:
                group.create_task(self._pump(reader, remote_writer, moved))
                group.create_task(self._pump(remote_reader, writer, moved))
        except* (asyncio.CancelledError, OSError, EOFError, ValueError, UnicodeDecodeError, TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            if counted_stream and peer_id is not None:
                self._note_tcp_close(peer_id)
            if registered and peer_id is not None:
                self._tcp_total = max(0, self._tcp_total - 1)
                peer_set = self._tcp_streams.get(peer_id)
                if peer_set is not None:
                    peer_set.discard(record)
                    if not peer_set:
                        self._tcp_streams.pop(peer_id, None)
            if remote_writer is not None:
                with suppress(Exception):
                    remote_writer.close()
            with suppress(Exception):
                writer.close()

    @staticmethod
    async def _pump(reader: asyncio.StreamReader, writer: asyncio.StreamWriter, moved: list[float]) -> None:
        """One direction. ``moved`` is shared: while a file goes one way, the other way is silent."""
        while True:
            limit = asyncio.timeout(max(0.0, _TCP_IDLE - (time.monotonic() - moved[0])))
            try:
                async with limit:
                    data = await reader.read(_TCP_CHUNK)
            except TimeoutError:
                if time.monotonic() - moved[0] >= _TCP_IDLE or not limit.expired():  # Or the system gave it up.
                    raise
                continue
            moved[0] = time.monotonic()
            if not data:
                break
            writer.write(data)
            await asyncio.wait_for(writer.drain(), _TCP_IDLE)
        if writer.can_write_eof():
            with suppress(OSError):
                writer.write_eof()


class _BridgeUdpLocalProtocol(asyncio.DatagramProtocol):
    def __init__(self, bridge: PeerClientBridge):
        self._bridge = bridge
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, addr):
        self._bridge._forward_udp(data, addr)


class _BridgeUdpRemoteProtocol(asyncio.DatagramProtocol):
    def __init__(self, bridge: PeerClientBridge):
        self._bridge = bridge
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, _addr):
        parsed = _parse_udp_reply(data)
        if parsed is None:
            return
        _, payload = parsed
        self._bridge._deliver_udp_reply(payload)


class PeerClientBridge:
    """Friend-side local loopback bridge forwarding one port through a host PortGate."""

    def __init__(
        self,
        gate_host: str,
        gate_port: int,
        peer_id: str,
        gate_token: str,
        target_port: int,
        *,
        protocol: str = 'tcp',
        local_port: int = 0,
    ):
        if protocol not in ('tcp', 'udp'):
            raise VpnError('invalid_protocol')
        if type(target_port) is not int or not 1 <= target_port <= 65535:
            raise VpnError('invalid_port')
        self.gate_host = gate_host
        self.gate_port = gate_port
        self.peer_id = peer_id
        self.gate_token = gate_token
        self.target_port = target_port
        self.protocol = protocol
        self._wanted_local_port = local_port
        self.local_port: int | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._thread: threading.Thread | None = None
        self._start_error: BaseException | None = None
        self._udp_local: asyncio.DatagramTransport | None = None
        self._udp_remote: asyncio.DatagramTransport | None = None
        self._last_client = None

    def __enter__(self) -> PeerClientBridge:
        return self.start()

    def __exit__(self, *_exc) -> None:
        self.close()

    def start(self) -> PeerClientBridge:
        if self._thread is not None and self._thread.is_alive():
            return self
        ready = threading.Event()
        self._start_error = None

        async def runner():
            self._loop = asyncio.get_running_loop()
            self._stop_event = asyncio.Event()
            tcp_server = None
            try:
                if self.protocol == 'tcp':
                    tcp_server = await asyncio.start_server(
                        self._handle_tcp, _LOOPBACK, self._wanted_local_port, limit=_TCP_CHUNK
                    )
                    self.local_port = tcp_server.sockets[0].getsockname()[1]
                else:
                    self._udp_local, _ = await self._loop.create_datagram_endpoint(
                        lambda: _BridgeUdpLocalProtocol(self),
                        local_addr=(_LOOPBACK, self._wanted_local_port),
                    )
                    self._udp_remote, _ = await self._loop.create_datagram_endpoint(
                        lambda: _BridgeUdpRemoteProtocol(self),
                        remote_addr=(self.gate_host, self.gate_port),
                    )
                    self.local_port = self._udp_local.get_extra_info('sockname')[1]
            except BaseException as exc:
                self._start_error = exc
                if tcp_server is not None:
                    tcp_server.close()
                if self._udp_local is not None:
                    self._udp_local.close()
                if self._udp_remote is not None:
                    self._udp_remote.close()
                self.local_port = None
                ready.set()
                return
            ready.set()
            await self._stop_event.wait()
            if tcp_server is not None:
                tcp_server.close()
                with suppress(OSError):
                    await tcp_server.wait_closed()
            if self._udp_local is not None:
                self._udp_local.close()
                self._udp_local = None
            if self._udp_remote is not None:
                self._udp_remote.close()
                self._udp_remote = None
            tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
            for t in tasks:
                t.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)

        self._thread = threading.Thread(target=lambda: asyncio.run(runner()), name='vpn-peer-bridge', daemon=True)
        self._thread.start()
        ready.wait(10.0)
        if self._start_error is not None:
            self._thread.join(5.0)
            self._thread = None
            raise self._start_error
        if self.local_port is None:
            raise VpnError('invalid_request')
        return self

    def close(self) -> None:
        thread = self._thread
        loop = self._loop
        stop = self._stop_event
        if thread is not None and thread.is_alive():
            if loop is not None and stop is not None:
                with suppress(RuntimeError):
                    loop.call_soon_threadsafe(stop.set)
            thread.join(10.0)
        self._thread = None
        self._loop = None
        self._stop_event = None
        self.local_port = None

    def _forward_udp(self, data: bytes, addr) -> None:
        if self._udp_remote is None or self._udp_remote.is_closing():
            return
        self._last_client = addr
        header = _encode_header(_PROTO_UDP, self.target_port, self.peer_id, self.gate_token)
        packet = header + data
        if len(packet) <= _MAX_UDP_PAYLOAD:
            with suppress(OSError):
                self._udp_remote.sendto(packet)

    def _deliver_udp_reply(self, payload: bytes) -> None:
        if self._udp_local is None or self._udp_local.is_closing() or self._last_client is None:
            return
        with suppress(OSError):
            self._udp_local.sendto(payload, self._last_client)

    async def _handle_tcp(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        remote_writer: asyncio.StreamWriter | None = None
        try:
            async with asyncio.timeout(5.0):
                remote_reader, remote_writer = await asyncio.open_connection(
                    self.gate_host, self.gate_port, limit=_TCP_CHUNK
                )
                remote_writer.write(_encode_header(_PROTO_TCP, self.target_port, self.peer_id, self.gate_token))
                await remote_writer.drain()
                reply = await remote_reader.readexactly(2)
            if reply != b'OK':
                return
            moved = [time.monotonic()]
            async with asyncio.TaskGroup() as group:
                group.create_task(PortGate._pump(reader, remote_writer, moved))
                group.create_task(PortGate._pump(remote_reader, writer, moved))
        except* (asyncio.CancelledError, OSError, EOFError, TimeoutError, asyncio.IncompleteReadError):
            pass
        finally:
            if remote_writer is not None:
                with suppress(Exception):
                    remote_writer.close()
            with suppress(Exception):
                writer.close()


class PeerSession:
    """Lifecycle controller tying PeerStore, PortGate, optional PortMap, and protection rules."""

    def __init__(
        self,
        store: PeerStore,
        *,
        ports=None,
        bind_host: str = _LOOPBACK,
        tcp_port: int = 0,
        udp_port: int = 0,
    ):
        self.store = store
        self.ports = ports
        self.bind_host = bind_host
        self._wanted_tcp_port = tcp_port
        self._wanted_udp_port = udp_port
        self._lock = threading.RLock()
        self.gate: PortGate | None = None
        self.running: bool = False
        self.stopped_by_protection: bool = False
        self._opened = None
        self._listener = None

    def start(
        self,
        *,
        protection: dict | None = None,
        open_router_ports: bool = False,
        wg_port: int = DEFAULT_WG_PORT,
    ) -> dict:
        with self._lock:
            conflicts = protection_conflicts(protection, bypasses_vpn=True)
            if conflicts:
                raise VpnError('blocked_by_protection')
            if self.running:
                return self.state()
            gate = PortGate(
                self.store,
                bind_host=self.bind_host,
                tcp_port=self._wanted_tcp_port,
                udp_port=self._wanted_udp_port,
            )
            listener = gate.drop_peer
            self.store.add_revoke_listener(listener)
            try:
                gate.start()
                opened = None
                if open_router_ports and self.ports is not None:
                    try:
                        opened = self.ports.open([('udp', wg_port, wg_port)])
                    except (UnblockError, OSError) as exc:
                        gate.close()
                        raise VpnError(exc.code if isinstance(exc, UnblockError) else 'invalid_request') from None
            except BaseException:
                self.store.remove_revoke_listener(listener)
                raise
            self.gate = gate
            self._listener = listener
            self._opened = opened
            self.running = True
            self.stopped_by_protection = False
            return self.state()

    def enforce_protection(self, protection: dict | None) -> bool:
        """Stop immediately when any active protection rule conflicts with peer access."""
        conflicts = protection_conflicts(protection, bypasses_vpn=True)
        if not conflicts:
            return False
        with self._lock:
            if not self.running:
                return False
            self._stop_locked()
            self.stopped_by_protection = True
            return True

    def revoke(self, peer_id: str) -> bool:
        return self.store.revoke(peer_id)

    def revoke_all(self) -> int:
        return self.store.revoke_all()

    def _stop_locked(self) -> None:
        listener, self._listener = self._listener, None
        if listener is not None:
            self.store.remove_revoke_listener(listener)
        gate, self.gate = self.gate, None
        if gate is not None:
            gate.close()
        opened, self._opened = self._opened, None
        if opened is not None and self.ports is not None:
            with suppress(Exception):
                self.ports.close()
        self.running = False

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    def connected_peers(self) -> dict[str, dict]:
        """Return live per-peer TCP/UDP connection info for this running session."""
        with self._lock:
            if not self.running or self.gate is None:
                return {}
            return self.gate.active_connections()

    def state(self) -> dict:
        with self._lock:
            return {
                'running': self.running,
                'stopped_by_protection': self.stopped_by_protection,
                'tcp_port': self.gate.tcp_port if self.gate is not None else None,
                'udp_port': self.gate.udp_port if self.gate is not None else None,
                'router_ports': [m.public() for m in self._opened.mappings] if self._opened is not None else [],
                'peers': self.gate.peer_activity() if self.gate is not None else {},
            }
