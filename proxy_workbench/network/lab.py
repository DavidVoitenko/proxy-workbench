"""Simulate a slow or interrupted local TCP gateway, or self-check UDP on loopback."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
import json
from math import gcd
from pathlib import Path
import random
import re
import secrets
import signal
import socket
import struct
import threading
import time

HOST = '127.0.0.1'
MAX_CLIENTS = 32
IDLE_SECONDS = 60
BLOCK = 16 * 1024
# Logical units for TCP recovery pauses, independent of OS packet boundaries.
LOSS_UNIT = 1024
RECOVERY_MS = 200
# Illustrative one-way delay in ms and per-direction rate in KiB/s.
PROFILES = {'3g': (120, 128), 'poor-wifi': (60, 512)}
# Reproducible fault scenarios. Connection counts restart with each lab run.
SCENARIOS = {
    'slow-response': {'delay_ms': 1000, 'rate_kib_s': 64},
    'mid-stream-drop': {'disconnect_after_bytes': 16 * 1024, 'disconnect_connections': 1},
    'recover-after-failures': {'fail_first_connections': 3},
    'periodic-outage': {'delay_ms': 40, 'jitter_ms': 60, 'rate_kib_s': 512, 'outage_cycle': (5, 2)},
    'stream-stalls': {'delay_ms': 30, 'stream_jitter_ms': 45, 'stall_ms': 180, 'rate_kib_s': 512},
}
MAX_SCENARIO_CONNECTIONS = 100
# --self-check sends this many bytes through the lab to its own echo fixture.
SELF_CHECK_BYTES = 64 * 1024
SELF_CHECK_SECONDS = 60
SETTLE_SECONDS = 0.2
MAX_DATAGRAMS = 100
UDP_SETTLE_SECONDS = 0.05


@dataclass(frozen=True)
class Settings:
    gateway_port: int
    listen_port: int = 0
    delay_ms: int = 0
    rate_kib_s: int = 0
    disconnect_after_bytes: int = 0
    disconnect_connections: int = 0
    fail_first_connections: int = 0
    jitter_ms: int = 0
    outage_cycle: tuple[int, int] = (0, 0)
    shared_rate_kib_s: int = 0
    stream_jitter_ms: int = 0
    stall_ms: int = 0
    loss_percent: int = 0

    def __post_init__(self):
        for name, low, high in (
            ('gateway_port', 1, 65535), ('listen_port', 0, 65535),
            ('jitter_ms', 0, 10000), ('delay_ms', 0, 10000), ('rate_kib_s', 0, 1024 * 1024),
            ('stream_jitter_ms', 0, 10000), ('stall_ms', 0, 10000),
            ('loss_percent', 0, 100),
            ('shared_rate_kib_s', 0, 1024 * 1024),
            ('disconnect_after_bytes', 0, 2**63 - 1),
            ('disconnect_connections', 0, MAX_SCENARIO_CONNECTIONS),
            ('fail_first_connections', 0, MAX_SCENARIO_CONNECTIONS),
        ):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"--{name.replace('_', '-')} must be an integer in {low}..{high}")
        if self.delay_ms + self.jitter_ms + self.stream_jitter_ms + self.stall_ms > 10000:
            raise ValueError('Combined delay, jitter and stall must not exceed 10000 ms')
        if (type(self.outage_cycle) is not tuple or len(self.outage_cycle) != 2
                or any(type(n) is not int for n in self.outage_cycle)):
            raise ValueError('Expected --outage-cycle N:M')
        period, resets = self.outage_cycle
        if self.outage_cycle != (0, 0) and not 1 <= resets < period <= MAX_SCENARIO_CONNECTIONS:
            raise ValueError(f'Use --outage-cycle N:M with 1 <= M < N <= {MAX_SCENARIO_CONNECTIONS}, or 0:0')
        if self.listen_port == self.gateway_port:
            raise ValueError('Choose a different port for the lab and the gateway')
        if self.disconnect_connections and not self.disconnect_after_bytes:
            raise ValueError('--disconnect-connections requires --disconnect-after-bytes')
        if not (self.delay_ms or self.jitter_ms or self.rate_kib_s or self.shared_rate_kib_s
                or self.disconnect_after_bytes or self.fail_first_connections or period
                or self.stream_jitter_ms or self.stall_ms or self.loss_percent):
            raise ValueError('Select a profile or enable at least one impairment')

    def loss_at(self, index):
        """Spread losses evenly across 100 zero-based units, without rounding the period."""
        return (index + 1) * self.loss_percent // 100 > index * self.loss_percent // 100

    def udp_settings(self):
        """One exchange at a time, so either bandwidth cap can limit the echo."""
        rate = min(filter(None, (self.rate_kib_s, self.shared_rate_kib_s)), default=0)
        return dict(delay_ms=self.delay_ms, jitter_ms=self.jitter_ms,
                    rate_kib_s=rate, loss_percent=self.loss_percent)

    def outcome(self, index, payload_bytes=None):
        """Planned fate of the admitted connection with this zero-based index."""
        if index < self.fail_first_connections:
            return 'failed'
        forwarded = index - self.fail_first_connections
        period, resets = self.outage_cycle
        if period:
            cycles, slot = divmod(forwarded, period)
            if slot >= period - resets:
                return 'failed'
            # A reset must not consume one of the first K forwarded cutoffs.
            forwarded -= cycles * resets
        if self.disconnect_after_bytes and (
                not self.disconnect_connections or forwarded < self.disconnect_connections):
            if payload_bytes is None or self.disconnect_after_bytes <= payload_bytes:
                return 'cut'
        return 'complete'

    def latency_ms(self, index):
        """One deterministic extra delay per admitted connection, independent of TCP chunking."""
        jitter = random.Random(index).randint(0, self.jitter_ms) if self.jitter_ms else 0
        return self.delay_ms + jitter

    def stream_delays(self, index, direction, block_number):
        """One-based 16 KiB block in a single direction. Independent of read sizes."""
        jitter = 0
        if self.stream_jitter_ms:
            jitter = random.Random(f'{index}:{direction}:{block_number}').randint(0, self.stream_jitter_ms)
        return jitter, self.stall_ms if block_number % 3 == 0 else 0


class _PlannedCutoff(ConnectionAbortedError):
    """Raised when a stream reaches the configured disconnect-after-bytes boundary."""


class _SharedRateLimiter:
    """Aggregate bandwidth reservation across all active connections on one lab port."""

    def __init__(self, rate_bytes_per_sec):
        self.rate = rate_bytes_per_sec
        self._next_free = 0.0

    def reserve(self, size, earliest):
        if self.rate <= 0 or size <= 0:
            return 0.0
        start = max(earliest, self._next_free)
        finish = start + size / self.rate
        self._next_free = finish
        return finish - earliest


class LabCounters:
    """Thread-safe aggregate connection and byte counters without addresses or payloads."""

    def __init__(self):
        self._lock = threading.Lock()
        self.connections_accepted = 0
        self.connections_active = 0
        self.connections_completed = 0
        self.connections_reset_planned = 0
        self.connections_cut_planned = 0
        self.connections_rejected_capacity = 0
        self.connections_rejected_binding = 0
        self.connections_upstream_failed = 0
        self.bytes_up = 0
        self.bytes_down = 0
        self.stream_stalls = self.stream_stall_ms = self.stream_jitter_ms = 0
        self.tcp_recovery_pauses = 0
        self._delay_count = 0
        self._delay_sum = 0
        self._delay_min = None
        self._delay_max = None
        self.started_at = time.time()
        self.stopped_at = None
        self._started_mono = time.monotonic()
        self._stopped_mono = None

    def record_accepted(self):
        with self._lock:
            self.connections_accepted += 1

    def record_rejected_capacity(self):
        with self._lock:
            self.connections_rejected_capacity += 1

    def record_rejected_binding(self):
        with self._lock:
            self.connections_rejected_binding += 1

    def record_reset_planned(self):
        with self._lock:
            self.connections_reset_planned += 1

    def record_upstream_failed(self):
        with self._lock:
            self.connections_upstream_failed += 1

    def session_started(self, delay_ms):
        with self._lock:
            self.connections_active += 1
            self._delay_count += 1
            self._delay_sum += delay_ms
            self._delay_min = delay_ms if self._delay_min is None else min(self._delay_min, delay_ms)
            self._delay_max = delay_ms if self._delay_max is None else max(self._delay_max, delay_ms)

    def add_bytes(self, direction, count, jitter=0, stall=0, recovery=False):
        if count <= 0:
            return
        with self._lock:
            self.stream_stalls += int(stall > 0)
            self.tcp_recovery_pauses += int(recovery)
            self.stream_stall_ms += stall
            self.stream_jitter_ms += jitter
            if direction == 'up':
                self.bytes_up += count
            elif direction == 'down':
                self.bytes_down += count

    def session_finished(self, outcome):
        with self._lock:
            self.connections_active = max(0, self.connections_active - 1)
            if outcome == 'cut':
                self.connections_cut_planned += 1
            elif outcome == 'complete':
                self.connections_completed += 1

    def mark_stopped(self):
        with self._lock:
            if self.stopped_at is None:
                self.stopped_at = time.time()
                self._stopped_mono = time.monotonic()

    def snapshot(self):
        with self._lock:
            end_mono = self._stopped_mono if self._stopped_mono is not None else time.monotonic()
            mean = round(self._delay_sum / self._delay_count, 2) if self._delay_count else None
            return dict(
                connections_accepted=self.connections_accepted,
                connections_active=self.connections_active,
                connections_completed=self.connections_completed,
                connections_reset_planned=self.connections_reset_planned,
                connections_cut_planned=self.connections_cut_planned,
                connections_rejected_capacity=self.connections_rejected_capacity,
                connections_rejected_binding=self.connections_rejected_binding,
                connections_upstream_failed=self.connections_upstream_failed,
                bytes_up=self.bytes_up,
                bytes_down=self.bytes_down,
                bytes_total=self.bytes_up + self.bytes_down,
                stream_stalls=self.stream_stalls,
                stream_stall_ms=self.stream_stall_ms,
                stream_jitter_ms=self.stream_jitter_ms,
                tcp_recovery_pauses=self.tcp_recovery_pauses,
                tcp_recovery_ms=self.tcp_recovery_pauses * RECOVERY_MS,
                delay_ms_min=self._delay_min,
                delay_ms_max=self._delay_max,
                delay_ms_mean=mean,
                started_at=round(self.started_at, 3),
                stopped_at=round(self.stopped_at, 3) if self.stopped_at is not None else None,
                duration_s=round(max(0.0, end_mono - self._started_mono), 3),
            )


async def _pump(reader, writer, settings, idle, cutoff, delay_ms, *,
                shared_limiter=None, counters=None, direction=None, idle_seconds=None, index=0):
    """Timestamp incoming blocks so the one-way delay overlaps across a burst."""
    loop = asyncio.get_running_loop()
    # Preserve the burst buffer when recovery boundaries shorten reads.
    queue = asyncio.Queue(maxsize=8 * (BLOCK // LOSS_UNIT if settings.loss_percent else 1))
    rate = settings.rate_kib_s * 1024
    shared_rate = settings.shared_rate_kib_s * 1024
    effective_rate = min(r for r in (rate, shared_rate) if r) if (rate or shared_rate) else 0
    block = min(BLOCK, max(1, effective_rate // 20)) if effective_rate else BLOCK
    idle_timeout = IDLE_SECONDS if idle_seconds is None else idle_seconds
    varying = settings.stream_jitter_ms or settings.stall_ms
    boundary = LOSS_UNIT if settings.loss_percent else BLOCK if varying else 0

    async def receive():
        offset = 0
        while True:
            # Never coalesce across a timing boundary. read() still releases
            # short requests immediately, including proxy handshakes.
            data = await reader.read(min(block, boundary - offset) if boundary else block)
            if boundary:
                offset = (offset + len(data)) % boundary
            await queue.put((loop.time() + delay_ms / 1000, data))
            if not data:
                return

    async with asyncio.TaskGroup() as group:
        group.create_task(receive())
        remaining = cutoff
        sent = 0
        while True:
            ready, data = await queue.get()
            if not data:
                writer.write_eof()
                return
            if remaining:
                data = data[:remaining]
            jitter = stall = 0
            if varying and sent % BLOCK == 0:
                jitter, stall = settings.stream_delays(index, direction, sent // BLOCK + 1)
            # Shift the phase per connection so even short requests can hit a pause.
            # A TCP stream must remain byte-exact. Model the recovery wait only.
            recovery = bool(settings.loss_percent and sent % LOSS_UNIT == 0
                            and settings.loss_at(index + sent // LOSS_UNIT))
            extra_ms = jitter + stall + (RECOVERY_MS if recovery else 0)
            if extra_ms:
                await asyncio.sleep(max(0.0, ready - loop.time()) + extra_ms / 1000)
            now = loop.time()
            wait_delay = max(0.0, ready - now)
            wait_conn = len(data) / rate if rate else 0.0
            wait_shared = shared_limiter.reserve(len(data), now + wait_delay) if shared_limiter is not None else 0.0
            pause = wait_delay + max(wait_conn, wait_shared)
            if pause:
                await asyncio.sleep(pause)
            writer.write(data)
            await writer.drain()
            sent += len(data)
            if counters is not None and direction in ('up', 'down'):
                counters.add_bytes(direction, len(data), jitter, stall, recovery)
            idle.reschedule(loop.time() + idle_timeout)
            if remaining:
                remaining -= len(data)
                if not remaining:
                    # Cancel both pumps immediately, including queued blocks.
                    raise _PlannedCutoff


async def _close(writers):
    for writer in writers:
        writer.close()
    try:
        async with asyncio.timeout(1):
            for writer in writers:
                await writer.wait_closed()
    except OSError:
        pass
    finally:
        # A non-reading peer must not hold shutdown open indefinitely.
        for writer in writers:
            writer.transport.abort()


async def _session(reader, writer, settings, cutoff, delay_ms, *,
                   shared_limiter=None, verify_target=None, counters=None,
                   on_binding_lost=None, idle_seconds=None, index=0):
    if verify_target is not None and not verify_target():
        if counters is not None:
            counters.record_rejected_binding()
        _reset(writer)
        if on_binding_lost is not None:
            on_binding_lost()
        return
    upstream = None
    download = None
    started = False
    outcome = 'interrupted'
    idle_timeout = IDLE_SECONDS if idle_seconds is None else idle_seconds
    try:
        try:
            async with asyncio.timeout(5):
                source, upstream = await asyncio.open_connection(HOST, settings.gateway_port, limit=BLOCK)
        except (OSError, TimeoutError):
            if counters is not None:
                counters.record_upstream_failed()
            return
        started = True
        if counters is not None:
            counters.session_started(delay_ms)
        async with asyncio.timeout(idle_timeout) as idle, asyncio.TaskGroup() as group:
            group.create_task(_pump(reader, upstream, settings, idle, cutoff, delay_ms,
                                    shared_limiter=shared_limiter, counters=counters,
                                    direction='up', idle_seconds=idle_timeout, index=index))
            download = group.create_task(_pump(source, writer, settings, idle, cutoff, delay_ms,
                                               shared_limiter=shared_limiter, counters=counters,
                                               direction='down', idle_seconds=idle_timeout, index=index))
        outcome = 'complete'
    except* _PlannedCutoff:
        outcome = 'cut'
    except* OSError:
        # Refusal, idle timeout, peer reset or the requested disconnect.
        pass
    finally:
        if started and counters is not None:
            # A client can stop the lab immediately after receiving EOF,
            # while its own half-close is still pending in the upload pump.
            if (outcome == 'interrupted' and download is not None and download.done()
                    and not download.cancelled() and download.exception() is None):
                outcome = 'complete'
            counters.session_finished(outcome)
        await _close((writer, upstream) if upstream is not None else (writer,))


def _reset(writer):
    """Refuse an admitted client with a reset, before any gateway contact."""
    try:
        writer.get_extra_info('socket').setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
    except (OSError, AttributeError):
        pass  # The client then observes EOF instead of a reset.
    writer.transport.abort()


@asynccontextmanager
async def _loopback_server(handler, *, port=0, gateway_port=None, max_clients=None, counters=None):
    """Own each accepted writer from admission until its handler finishes."""
    clients = set()
    stopping = False
    cap = MAX_CLIENTS if max_clients is None else max_clients

    def accept(reader, writer):
        if stopping or len(clients) >= cap:
            if not stopping and counters is not None:
                counters.record_rejected_capacity()
            writer.close()
            return
        session = handler(reader, writer)
        if session is None:  # Rejected synchronously with a reset.
            return
        task = sessions.create_task(session)
        clients.add(task)

        def release(done):
            # A task cancelled before its first step never enters its finally.
            clients.discard(done)
            if not writer.is_closing():
                writer.close()
                writer.transport.abort()

        task.add_done_callback(release)

    server = await asyncio.start_server(accept, HOST, port, start_serving=False, backlog=cap, limit=BLOCK)
    async with server:
        if server.sockets[0].getsockname()[1] == gateway_port:
            raise ValueError('Automatic port matches gateway port. Choose a different --listen-port')
        async with asyncio.TaskGroup() as sessions:
            try:
                await server.start_serving()
                yield server
            finally:
                stopping = True
                for task in clients:
                    task.cancel()
                if counters is not None:
                    counters.mark_stopped()
                # Selector loops queue transport creation separately from
                # accept(). Stop new accepts, then let already accepted sockets
                # attach before close() invalidates the server. A late stream
                # callback sees stopping and closes its writer immediately.
                loop = server.get_loop()
                if server.is_serving() and isinstance(loop, asyncio.SelectorEventLoop):
                    for sock in server.sockets:
                        loop.remove_reader(sock.fileno())
                    await asyncio.sleep(0)
                server.close()


@asynccontextmanager
async def listen(settings, *, verify_target=None, counters=None, on_binding_lost=None,
                 max_clients=None, idle_seconds=None):
    """Yield the actual loopback port and own all sessions until context exit."""
    admitted = 0
    shared_limiter = _SharedRateLimiter(settings.shared_rate_kib_s * 1024) if settings.shared_rate_kib_s else None

    def accept(reader, writer):
        nonlocal admitted
        if verify_target is not None and not verify_target():
            if counters is not None:
                counters.record_rejected_binding()
            _reset(writer)
            if on_binding_lost is not None:
                on_binding_lost()
            return
        index = admitted
        admitted += 1
        if counters is not None:
            counters.record_accepted()
        outcome = settings.outcome(index)
        if outcome == 'failed':
            if counters is not None:
                counters.record_reset_planned()
            _reset(writer)
            return
        cutoff = settings.disconnect_after_bytes if outcome == 'cut' else 0
        return _session(
            reader, writer, settings, cutoff, settings.latency_ms(index),
            shared_limiter=shared_limiter, verify_target=verify_target,
            counters=counters, on_binding_lost=on_binding_lost, idle_seconds=idle_seconds, index=index,
        )

    async with _loopback_server(accept, port=settings.listen_port, gateway_port=settings.gateway_port,
                                max_clients=max_clients, counters=counters) as server:
        yield server.sockets[0].getsockname()[1]


def _describe(settings):
    rate = f'{settings.rate_kib_s} KiB/s' if settings.rate_kib_s else 'unlimited'
    cutoff = f'{settings.disconnect_after_bytes} bytes' if settings.disconnect_after_bytes else 'off'
    if settings.disconnect_connections:
        cutoff += f' on first {settings.disconnect_connections} forwarded connection(s)'
    text = f'delay {settings.delay_ms} ms, rate {rate}, disconnect {cutoff}'
    if settings.shared_rate_kib_s:
        text += f', shared rate {settings.shared_rate_kib_s} KiB/s'
    if settings.fail_first_connections:
        text += f', reset first {settings.fail_first_connections} connection(s)'
    if settings.jitter_ms:
        text += f', jitter +0..{settings.jitter_ms} ms per connection'
    if settings.stream_jitter_ms:
        text += f', stream jitter +0..{settings.stream_jitter_ms} ms per 16 KiB'
    if settings.stall_ms:
        text += f', pause {settings.stall_ms} ms before every third 16 KiB block'
    if settings.loss_percent:
        text += f', TCP recovery wait {RECOVERY_MS} ms on {settings.loss_percent}% of 1 KiB blocks'
    period, resets = settings.outage_cycle
    if period:
        text += f', reset last {resets} of every {period} connection(s) after initial failures'
    return text


async def _run(settings):
    async with listen(settings) as port:
        print(f'Network lab {HOST}:{port} -> {HOST}:{settings.gateway_port} ({_describe(settings)})', flush=True)
        await asyncio.Event().wait()


@asynccontextmanager
async def _echo_fixture():
    """Own temporary loopback echo peer. Yields its port and accepted-connection list."""
    accepted = []

    async def echo(reader, writer):
        try:
            while data := await reader.read(BLOCK):
                writer.write(data)
                await writer.drain()
            writer.write_eof()
            await _close((writer,))
        except OSError:
            pass

    def accept(reader, writer):
        accepted.append(writer)
        return echo(reader, writer)

    async with _loopback_server(accept) as server:
        yield server.sockets[0].getsockname()[1], accepted


async def _attempt(port, payload):
    """Send the payload once, half-close and collect the echo until EOF or error."""
    received = bytearray()
    try:
        reader, writer = await asyncio.open_connection(HOST, port, limit=BLOCK)
    except OSError:
        return bytes(received)

    async def read():
        while chunk := await reader.read(BLOCK):
            received.extend(chunk)

    try:
        async with asyncio.TaskGroup() as group:
            group.create_task(read())
            writer.write(payload)
            await writer.drain()
            writer.write_eof()
    except* OSError:
        pass  # Reset, broken pipe or EOF on a closed transport.
    finally:
        writer.transport.abort()
    return bytes(received)


async def _settled(condition):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + SETTLE_SECONDS
    while not condition() and loop.time() < deadline:
        await asyncio.sleep(0.01)
    return condition()


async def _self_check(settings, out=print, *, report=None, counters=None):
    """Run the scenario against an own echo fixture and compare with the plan."""
    # Distinct blocks expose accidental duplication or reordering across pauses.
    payload = random.Random(0).randbytes(SELF_CHECK_BYTES)
    # Include the first recovery after a full outage cycle and every limited
    # cutoff. Reset slots do not advance the count of forwarded connections.
    period, resets = settings.outage_cycle
    cuts = settings.disconnect_connections if settings.disconnect_after_bytes <= len(payload) else 0
    slots = cuts + (cuts // (period - resets) * resets if period else 0)
    attempts = settings.fail_first_connections + max(period, slots) + 1
    rate = settings.rate_kib_s * 1024
    shared = settings.shared_rate_kib_s * 1024
    loop = asyncio.get_running_loop()
    counts = {'failed': 0, 'cut': 0, 'complete': 0}
    check_pauses = settings.stream_jitter_ms or settings.stall_ms or settings.loss_percent
    if counters is None:
        counters = LabCounters()
    if report is None:
        report = {}
    report.update(planned_attempts=attempts, payload_bytes=len(payload), attempts=[])
    try:
        async with asyncio.timeout(SELF_CHECK_SECONDS), _echo_fixture() as (fixture_port, accepted):
            settings = replace(settings, gateway_port=fixture_port)
            async with listen(settings, counters=counters) as port:
                out(f'Self-check {HOST}:{port} -> own echo fixture {HOST}:{fixture_port} ({_describe(settings)})')
                for index in range(attempts):
                    expected = settings.outcome(index, len(payload))
                    delay = settings.latency_ms(index)
                    minimum = 0.8 * (2 * delay / 1000 + (len(payload) / rate if rate else 0))
                    before = len(accepted)
                    initial = counters.snapshot()
                    started = loop.time()
                    received = await _attempt(port, payload)
                    elapsed = loop.time() - started
                    if received == payload:
                        observed = 'complete'
                    elif not payload.startswith(received):
                        observed = 'corrupted'
                    elif await _settled(lambda: len(accepted) > before):
                        observed = 'cut'
                    else:
                        observed = 'failed'
                    final_counts = counters.snapshot()
                    # A refused socket or a truncated echo alone cannot prove
                    # the lab actually applied the requested failure.
                    reset_count = final_counts['connections_reset_planned'] - initial['connections_reset_planned']
                    cut_count = final_counts['connections_cut_planned'] - initial['connections_cut_planned']
                    uploaded = final_counts['bytes_up'] - initial['bytes_up']
                    if observed == 'failed' and reset_count != 1:
                        observed = 'unavailable'
                    if observed == 'cut' and (cut_count != 1 or uploaded != settings.disconnect_after_bytes):
                        observed = 'interrupted'
                    report['attempts'].append(dict(sequence=index + 1, planned=expected, observed=observed,
                                                   echo_bytes=len(received), elapsed_ms=round(elapsed * 1000, 3)))
                    timing = f', delay {delay} ms' if settings.jitter_ms and expected != 'failed' else ''
                    if check_pauses and observed == 'complete':
                        blocks = range(1, (len(payload) - 1) // BLOCK + 2)
                        plan = [[settings.stream_delays(index, side, n) for n in blocks] for side in ('up', 'down')]
                        # The two directions overlap. Each individual direction
                        # must still have waited for all its pauses in sequence.
                        minimum += 0.8 * max(sum(j + s for j, s in side) for side in plan) / 1000
                        pauses = sum(settings.loss_at(index + offset // LOSS_UNIT)
                                     for offset in range(0, len(payload), LOSS_UNIT))
                        minimum += 0.8 * pauses * RECOVERY_MS / 1000
                        for key, planned in (
                            ('stream_stalls', sum(s > 0 for side in plan for _, s in side)),
                            ('stream_stall_ms', sum(s for side in plan for _, s in side)),
                            ('stream_jitter_ms', sum(j for side in plan for j, _ in side)),
                            ('tcp_recovery_pauses', 2 * pauses),
                        ):
                            actual = final_counts[key] - initial[key]
                            if key != 'tcp_recovery_pauses' or settings.loss_percent:
                                timing += f', {key}={actual}'
                            if actual != planned:
                                report['reason'] = 'pause_mismatch'
                                out(f'Self-check FAILED: {key}={actual}, expected {planned}')
                                return 1
                    out(f'attempt {index + 1}/{attempts}: {observed} (expected {expected}), '
                        f'{len(received)}/{len(payload)} bytes back, {elapsed:.2f} s{timing}')
                    if observed != expected:
                        report['reason'] = 'outcome_mismatch'
                        out(f'Self-check FAILED at attempt {index + 1}: {observed}, expected {expected}')
                        return 1
                    # Shared reservations can overlap the opposite pump's pauses.
                    if shared:
                        minimum = max(minimum, 0.8 * 2 * len(payload) / shared)
                    if observed == 'complete' and elapsed < minimum:
                        report['reason'] = 'early_echo'
                        out(f'Self-check FAILED at attempt {index + 1}: {elapsed:.2f} s, expected >= {minimum:.2f} s')
                        return 1
                    counts[observed] += 1
    except TimeoutError:
        report['reason'] = 'budget_exhausted'
        out(f'Self-check FAILED: not finished within {SELF_CHECK_SECONDS} s')
        return 1
    if expected != 'complete':
        final = 'no recovery planned (cutoff applies to every connection)'
    else:
        final = f"{'recovered' if attempts > 1 else 'completed'} on attempt {attempts}"
    out(f"Self-check passed: {counts['failed']} reset, {counts['cut']} cut, {final}; fixture and lab closed")
    return 0


def _udp_probe(client, peer, marker, drop, delay, deadline, volume=None):
    """One bounded exchange. Both sockets are connected only to each other."""
    def remaining():
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        return min(left, 1.0)

    request, reply = b'Q' + marker, b'R' + marker
    started = time.monotonic()
    # time.monotonic() has ~15.6 ms ticks on Windows Python 3.11/3.12; measure
    # short UDP intervals with perf_counter while keeping deadline on monotonic().
    measured = time.perf_counter()
    if delay > deadline - started:
        return 'budget_exhausted', None
    time.sleep(delay)
    client.settimeout(remaining())
    client.send(request)
    peer.settimeout(remaining())
    # The extra byte detects oversized input even on a truncating socket.
    # Never echo arbitrary data or send a reply to a caller-supplied address.
    if not secrets.compare_digest(peer.recv(len(request) + 1), request):
        return 'invalid_request', None
    if volume is not None:
        volume['request_bytes'] += len(request)
    if drop:
        # Count a planned loss only after the fixture saw the exact request
        # and the client confirmed silence for the entire observation window.
        if remaining() < UDP_SETTLE_SECONDS:
            return 'budget_exhausted', None
        client.settimeout(UDP_SETTLE_SECONDS)
        try:
            client.recv(len(reply) + 1)
        except TimeoutError:
            return 'dropped', None
        return 'unexpected_reply', None
    if delay > deadline - time.monotonic():
        return 'budget_exhausted', None
    time.sleep(delay)
    peer.settimeout(remaining())
    peer.send(reply)
    client.settimeout(remaining())
    if not secrets.compare_digest(client.recv(len(reply) + 1), reply):
        return 'invalid_reply', None
    if volume is not None:
        volume['reply_bytes'] += len(reply)
    elapsed = time.perf_counter() - measured
    return ('delivered' if elapsed >= 0.8 * (2 * delay) else 'early_reply'), round(elapsed * 1000, 3)


def _udp_check(settings, count, *, budget_seconds=None):
    """Test fixed-size markers only, with no gateway or user-controlled destination."""
    if type(count) is not int or not 1 <= count <= MAX_DATAGRAMS:
        raise ValueError(f'--datagrams must be in 1..{MAX_DATAGRAMS}')
    volume = dict(request_bytes=0, reply_bytes=0)
    nonce = secrets.token_bytes(16)
    deadline = time.monotonic() + (SELF_CHECK_SECONDS if budget_seconds is None else budget_seconds)
    rate = settings.rate_kib_s * 1024
    rows = []
    for index in range(count):
        planned = 'dropped' if settings.loss_at(index) or settings.outcome(index) == 'failed' else 'delivered'
        rows.append(dict(sequence=index + 1, planned=planned, observed='budget_exhausted',
                         delay_ms=settings.latency_ms(index), rtt_ms=None))
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client, \
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as peer:
            client.bind((HOST, 0))
            peer.bind((HOST, 0))
            client.connect(peer.getsockname())
            peer.connect(client.getsockname())
            for row in rows:
                marker = nonce + struct.pack('!I', row['sequence'])
                delay = row['delay_ms'] / 1000 + ((len(marker) + 1) / rate if rate else 0)
                try:
                    row['observed'], row['rtt_ms'] = _udp_probe(
                        client, peer, marker, row['planned'] == 'dropped', delay, deadline, volume)
                except TimeoutError:
                    row['observed'] = 'budget_exhausted' if time.monotonic() >= deadline else 'timeout'
                if row['observed'] == 'budget_exhausted':
                    break
    except OSError:
        # Fail closed on socket setup or transport errors. Never print an
        # address, payload or platform error text or try a different peer.
        for row in rows:
            if row['observed'] == 'budget_exhausted':
                row['observed'] = 'socket_error'
    samples = [row['rtt_ms'] for row in rows if row['observed'] == 'delivered']
    losses = sum(row['observed'] == 'dropped' for row in rows)
    failures = sum(row['observed'] != row['planned'] for row in rows)
    return dict(version=1, transport='udp', verdict='fail' if failures else 'pass',
                datagrams=count, **volume, planned_losses=sum(row['planned'] == 'dropped' for row in rows),
                intentional_losses=losses, delivered=len(samples), unexpected_failures=failures,
                rtt_ms=dict(samples=len(samples), min=min(samples, default=None), max=max(samples, default=None),
                            mean=round(sum(samples) / len(samples), 3) if samples else None), attempts=rows)


def _compare_check(args):
    """Apply the group preset locally, without reading or starting a group."""
    from proxy_workbench.gateway import group_network_lab as groups

    overrides = groups._extract_overrides(args)
    profile = args.profile if args.profile or overrides else '3g'
    settings = groups.build_settings(1, profile=profile, overrides=overrides)
    period = 100 // gcd(100, settings.loss_percent)
    count = args.datagrams if args.datagrams is not None else period * ((10 + period - 1) // period)
    if not 1 <= count <= MAX_DATAGRAMS:
        raise ValueError(f'--datagrams must be in 1..{MAX_DATAGRAMS}')

    counters = LabCounters()
    tcp = dict(transport='tcp', verdict='fail', attempts=[])
    try:
        code = asyncio.run(_self_check(settings, out=lambda _: None, report=tcp, counters=counters))
        if code == 0:
            tcp['verdict'] = 'pass'
    except* OSError:
        tcp['reason'] = 'socket_error'
    counters.mark_stopped()
    tcp['counters'] = counters.snapshot()
    tcp['echo_bytes'] = sum(row['echo_bytes'] for row in tcp['attempts'])
    if settings.disconnect_after_bytes > SELF_CHECK_BYTES:
        tcp['untested'] = ['disconnect_after_bytes']

    common = settings.udp_settings()
    if any(common.values()):
        udp = _udp_check(Settings(1, **common), count)
    else:
        udp = dict(transport='udp', verdict='unavailable', reason='tcp_only_settings')
    udp['settings'] = common
    only_tcp = ('disconnect_after_bytes', 'disconnect_connections', 'fail_first_connections',
                'stream_jitter_ms', 'stall_ms')
    udp['unsupported'] = [key for key in only_tcp if getattr(settings, key)]
    if settings.outage_cycle != (0, 0):
        udp['unsupported'].append('outage_cycle')
    passed = (tcp['verdict'], udp['verdict']).count('pass')
    return dict(version=1, verdict=('fail', 'partial', 'pass')[passed], profile=profile,
                settings=groups._settings_dict(settings), tcp=tcp, udp=udp)


def _cycle(value):
    if not re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}', value):
        raise argparse.ArgumentTypeError('Expected N:M, e.g. 5:2')
    return tuple(map(int, value.split(':')))


def _add_stream_options(parser):
    parser.add_argument('--loss-percent', type=int,
                        help='0..100: TCP recovery waits per 100 KiB or missing replies per 100 UDP probes')
    parser.add_argument('--stream-jitter-ms', type=int,
                        help='Repeatable extra TCP delay before each 16 KiB block in each direction (ms)')
    parser.add_argument('--stall-ms', type=int,
                        help='Pause TCP before every third 16 KiB block, then continue in order (ms)')


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--gateway-port', type=int,
                        help='Running QA gateway on 127.0.0.1 (live gateway mode)')
    parser.add_argument('--group',
                        help='Configured local Workbench group id or exact name (uses in-process group port)')
    parser.add_argument('--data', type=Path,
                        help='Workbench data directory for --group (default: standard data folder)')
    parser.add_argument('--group-port', type=int,
                        help='Optional confirmation of the configured loopback port for --group')
    parser.add_argument('--listen-port', type=int, help='Lab port on 127.0.0.1 (default automatic)')
    parser.add_argument('--profile', choices=[*PROFILES, *SCENARIOS],
                        help='Preset or fault scenario, overridden by individual options')
    parser.add_argument('--delay-ms', type=int, help='One-way delay in milliseconds (0 disables)')
    parser.add_argument('--jitter-ms', type=int,
                        help='Repeatable extra one-way delay per TCP connection or UDP marker in milliseconds')
    _add_stream_options(parser)
    parser.add_argument('--outage-cycle', type=_cycle, metavar='N:M',
                        help='Reset the last M of every N TCP connections or drop their UDP replies (0:0 disables)')
    parser.add_argument('--rate-kib-s', type=int, help='KiB/s per connection in each direction (0 unlimited)')
    parser.add_argument('--shared-rate-kib-s', type=int,
                        help='Aggregate KiB/s across all active connections on the lab port (0 unlimited)')
    parser.add_argument('--disconnect-after-bytes', type=int,
                        help='Close when either direction has forwarded this many bytes (0 disables)')
    parser.add_argument('--disconnect-connections', type=int,
                        help='Apply the cutoff only to the first N forwarded connections (0 means all)')
    parser.add_argument('--fail-first-connections', type=int,
                        help=f'Reset the first N connections without contacting the gateway (0..{MAX_SCENARIO_CONNECTIONS})')
    parser.add_argument('--udp', action='store_true',
                        help='Self-check only: drop UDP markers using --outage-cycle on isolated loopback sockets')
    parser.add_argument('--datagrams', type=int,
                        help=f'UDP attempts (1..{MAX_DATAGRAMS}, default whole cycles for --compare-check, '
                             'otherwise 10 or 100 with --loss-percent)')
    parser.add_argument('--self-check', action='store_true',
                        help='Verify the settings against an own temporary loopback echo fixture, then exit')
    parser.add_argument('--compare-check', action='store_true',
                        help='Compare TCP and UDP on loopback with integrated group settings (default 3g), emit JSON')
    parser.add_argument('--recovery-check', action='store_true',
                        help='Run fixed HTTP recovery, timeout and 503 Retry-After checks on 127.0.0.1, then exit')
    parser.add_argument('--json', action='store_true',
                        help='Emit JSON startup and counters with --group (automatic for --compare-check)')
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    modes = sum((args.gateway_port is not None, args.group is not None, args.self_check, args.recovery_check,
                 args.compare_check))
    if modes != 1:
        parser.error('Use one of --gateway-port, --group, --self-check, --compare-check or --recovery-check')
    if args.compare_check:
        if args.udp or args.listen_port is not None or args.data is not None or args.group_port is not None:
            parser.error('--compare-check uses both transports and accepts no ports or group data')
        try:
            report = _compare_check(args)
        except ValueError as exc:
            parser.error(str(exc))
        except KeyboardInterrupt:
            return 130
        print(json.dumps(report, sort_keys=True))
        return int(report['verdict'] != 'pass')
    if args.recovery_check:
        disallowed = ('listen_port', 'group', 'data', 'group_port', 'profile', 'delay_ms', 'jitter_ms',
                      'outage_cycle', 'rate_kib_s', 'shared_rate_kib_s', 'disconnect_after_bytes',
                      'disconnect_connections', 'fail_first_connections', 'datagrams', 'stream_jitter_ms', 'stall_ms',
                      'loss_percent')
        if args.udp or args.json or any(getattr(args, name) is not None for name in disallowed):
            parser.error('--recovery-check uses a fixed loopback scenario and accepts no other options')
        from . import recovery as network_recovery
        try:
            report = asyncio.run(network_recovery.run_recovery_check())
        except KeyboardInterrupt:
            return 130
        print(json.dumps(report, sort_keys=True))
        return int(report['verdict'] != 'pass')
    if args.group is not None:
        if args.udp or args.datagrams is not None:
            parser.error('--udp and --datagrams are unavailable with --group')
        from proxy_workbench.gateway import group_network_lab
        return group_network_lab.run_cli_group(args, parser)
    if args.data is not None or args.group_port is not None or args.json:
        parser.error('--data, --group-port and --json require --group')
    if args.udp:
        if not args.self_check or args.listen_port is not None or args.shared_rate_kib_s is not None:
            parser.error('--udp requires --self-check and accepts no ports or shared rate')
        if args.datagrams is None:
            args.datagrams = 100 if args.loss_percent else 10
    elif args.datagrams is not None:
        parser.error('--datagrams requires --udp')
    if args.listen_port is None:
        args.listen_port = 0
    values = dict(zip(('delay_ms', 'rate_kib_s'), PROFILES.get(args.profile, (0, 0))))
    values.update(SCENARIOS.get(args.profile, {}))
    for name in ('delay_ms', 'rate_kib_s', 'shared_rate_kib_s', 'disconnect_after_bytes',
                 'disconnect_connections', 'fail_first_connections', 'jitter_ms', 'outage_cycle',
                 'stream_jitter_ms', 'stall_ms', 'loss_percent'):
        if getattr(args, name) is not None:
            values[name] = getattr(args, name)
    try:
        if args.udp:
            if values.get('loss_percent') and values.get('outage_cycle', (0, 0)) != (0, 0):
                parser.error('Choose either --loss-percent or --outage-cycle for UDP')
            if values.keys() & {'disconnect_after_bytes', 'disconnect_connections', 'fail_first_connections',
                                'stream_jitter_ms', 'stall_ms'}:
                parser.error('TCP disconnect, initial reset and stream timing settings are unavailable with --udp')
            report = _udp_check(Settings(1, **values), args.datagrams)
            print(json.dumps(report, sort_keys=True))
            return int(report['verdict'] != 'pass')
        if args.self_check:
            # Validate before opening anything; the fixture port replaces this placeholder.
            settings = Settings(args.listen_port % 65535 + 1, args.listen_port, **values)
            return asyncio.run(_self_check(settings))
        settings = Settings(args.gateway_port, args.listen_port, **values)
        # A background shell can pass SIG_IGN through exec. asyncio.run
        # only installs its cancellation handler for the default SIGINT.
        ignored = (threading.current_thread() is threading.main_thread()
                   and signal.getsignal(signal.SIGINT) == signal.SIG_IGN)
        if ignored:
            signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            asyncio.run(_run(settings))
        finally:
            if ignored:
                signal.signal(signal.SIGINT, signal.SIG_IGN)
    except KeyboardInterrupt:
        return 130 if args.self_check else 0
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
