"""Simulate a slow or interrupted local TCP gateway, or self-check UDP on loopback."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, replace
import json
import random
import re
import secrets
import socket
import struct
import time

HOST = '127.0.0.1'
MAX_CLIENTS = 32
IDLE_SECONDS = 60
BLOCK = 16 * 1024
# Illustrative one-way delay in ms and per-direction rate in KiB/s.
PROFILES = {'3g': (120, 128), 'poor-wifi': (60, 512)}
# Reproducible fault scenarios. Connection counts restart with each lab run.
SCENARIOS = {
    'slow-response': {'delay_ms': 1000, 'rate_kib_s': 64},
    'mid-stream-drop': {'disconnect_after_bytes': 16 * 1024, 'disconnect_connections': 1},
    'recover-after-failures': {'fail_first_connections': 3},
    'periodic-outage': {'delay_ms': 40, 'jitter_ms': 60, 'rate_kib_s': 512, 'outage_cycle': (5, 2)},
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

    def __post_init__(self):
        for name, low, high in (
            ('gateway_port', 1, 65535), ('listen_port', 0, 65535),
            ('jitter_ms', 0, 10000), ('delay_ms', 0, 10000), ('rate_kib_s', 0, 1024 * 1024),
            ('disconnect_after_bytes', 0, 2**63 - 1),
            ('disconnect_connections', 0, MAX_SCENARIO_CONNECTIONS),
            ('fail_first_connections', 0, MAX_SCENARIO_CONNECTIONS),
        ):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"--{name.replace('_', '-')} must be an integer in {low}..{high}")
        if self.delay_ms + self.jitter_ms > 10000:
            raise ValueError('Combined delay and jitter must not exceed 10000 ms')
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
        if not (self.delay_ms or self.jitter_ms or self.rate_kib_s or self.disconnect_after_bytes
                or self.fail_first_connections or period):
            raise ValueError('Select a profile or enable at least one impairment')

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


async def _pump(reader, writer, settings, idle, cutoff, delay_ms):
    """Timestamp incoming blocks so the one-way delay overlaps across a burst."""
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=8)
    rate = settings.rate_kib_s * 1024
    block = min(BLOCK, rate // 20) if rate else BLOCK

    async def receive():
        while True:
            data = await reader.read(block)
            await queue.put((loop.time() + delay_ms / 1000, data))
            if not data:
                return

    async with asyncio.TaskGroup() as group:
        group.create_task(receive())
        remaining = cutoff
        while True:
            ready, data = await queue.get()
            if not data:
                writer.write_eof()
                return
            if remaining:
                data = data[:remaining]
            pause = max(0, ready - loop.time()) + (len(data) / rate if rate else 0)
            if pause:
                await asyncio.sleep(pause)
            writer.write(data)
            await writer.drain()
            idle.reschedule(loop.time() + IDLE_SECONDS)
            if remaining:
                remaining -= len(data)
                if not remaining:
                    # Cancel both pumps immediately, including queued blocks.
                    raise ConnectionAbortedError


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


async def _session(reader, writer, settings, cutoff, delay_ms):
    upstream = None
    try:
        async with asyncio.timeout(5):
            source, upstream = await asyncio.open_connection(HOST, settings.gateway_port, limit=BLOCK)
        async with asyncio.timeout(IDLE_SECONDS) as idle, asyncio.TaskGroup() as group:
            group.create_task(_pump(reader, upstream, settings, idle, cutoff, delay_ms))
            group.create_task(_pump(source, writer, settings, idle, cutoff, delay_ms))
    except* OSError:
        # Refusal, idle timeout, peer reset or the requested disconnect.
        pass
    finally:
        await _close((writer, upstream) if upstream is not None else (writer,))


def _reset(writer):
    """Refuse an admitted client with a reset, before any gateway contact."""
    try:
        writer.get_extra_info('socket').setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))
    except (OSError, AttributeError):
        pass  # The client then observes EOF instead of a reset.
    writer.transport.abort()


@asynccontextmanager
async def listen(settings):
    """Yield the actual loopback port and own all sessions until context exit."""
    clients = set()
    stopping = False
    admitted = 0

    def accept(reader, writer):
        nonlocal admitted
        if stopping or len(clients) >= MAX_CLIENTS:
            writer.close()
            return
        index = admitted
        admitted += 1
        outcome = settings.outcome(index)
        if outcome == 'failed':
            _reset(writer)
            return
        cutoff = settings.disconnect_after_bytes if outcome == 'cut' else 0
        task = sessions.create_task(_session(reader, writer, settings, cutoff, settings.latency_ms(index)))
        clients.add(task)

        def release(done):
            # Also runs if cancelled before the coroutine's first instruction.
            writer.close()
            clients.discard(done)

        task.add_done_callback(release)

    server = await asyncio.start_server(accept, HOST, settings.listen_port, start_serving=False,
                                        backlog=MAX_CLIENTS, limit=BLOCK)
    async with server:
        port = server.sockets[0].getsockname()[1]
        if port == settings.gateway_port:
            raise ValueError('Automatic port matches gateway port. Choose a different --listen-port')
        async with asyncio.TaskGroup() as sessions:
            try:
                await server.start_serving()
                yield port
            finally:
                stopping = True
                server.close()
                for task in clients:
                    task.cancel()


def _describe(settings):
    rate = f'{settings.rate_kib_s} KiB/s' if settings.rate_kib_s else 'unlimited'
    cutoff = f'{settings.disconnect_after_bytes} bytes' if settings.disconnect_after_bytes else 'off'
    if settings.disconnect_connections:
        cutoff += f' on first {settings.disconnect_connections} forwarded connection(s)'
    text = f'delay {settings.delay_ms} ms, rate {rate}, disconnect {cutoff}'
    if settings.fail_first_connections:
        text += f', reset first {settings.fail_first_connections} connection(s)'
    if settings.jitter_ms:
        text += f', jitter +0..{settings.jitter_ms} ms per connection'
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
        except OSError:
            pass

    def accept(reader, writer):
        accepted.append(writer)
        peers.create_task(echo(reader, writer))

    server = await asyncio.start_server(accept, HOST, 0, start_serving=False, limit=BLOCK)
    async with server, asyncio.TaskGroup() as peers:
        try:
            await server.start_serving()
            yield server.sockets[0].getsockname()[1], accepted
        finally:
            server.close()
            for writer in accepted:
                writer.transport.abort()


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


async def _self_check(settings, out=print):
    """Run the scenario against an own echo fixture and compare with the plan."""
    payload = bytes(range(256)) * (SELF_CHECK_BYTES // 256)
    # Include the first recovery after a full outage cycle and every limited
    # cutoff. Reset slots do not advance the count of forwarded connections.
    period, resets = settings.outage_cycle
    cuts = settings.disconnect_connections if settings.disconnect_after_bytes <= len(payload) else 0
    slots = cuts + (cuts // (period - resets) * resets if period else 0)
    attempts = settings.fail_first_connections + max(period, slots) + 1
    rate = settings.rate_kib_s * 1024
    loop = asyncio.get_running_loop()
    counts = {'failed': 0, 'cut': 0, 'complete': 0}
    try:
        async with asyncio.timeout(SELF_CHECK_SECONDS), _echo_fixture() as (fixture_port, accepted):
            settings = replace(settings, gateway_port=fixture_port)
            async with listen(settings) as port:
                out(f'Self-check {HOST}:{port} -> own echo fixture {HOST}:{fixture_port} ({_describe(settings)})')
                for index in range(attempts):
                    expected = settings.outcome(index, len(payload))
                    delay = settings.latency_ms(index)
                    minimum = 0.8 * (2 * delay / 1000 + (len(payload) / rate if rate else 0))
                    before = len(accepted)
                    started = loop.time()
                    received = await _attempt(port, payload)
                    elapsed = loop.time() - started
                    if received == payload:
                        observed = 'complete'
                    elif len(received) == len(payload):
                        observed = 'corrupted'
                    else:
                        observed = 'cut' if await _settled(lambda: len(accepted) > before) else 'failed'
                    timing = f', delay {delay} ms' if settings.jitter_ms and expected != 'failed' else ''
                    out(f'attempt {index + 1}/{attempts}: {observed} (expected {expected}), '
                        f'{len(received)}/{len(payload)} bytes back, {elapsed:.2f} s{timing}')
                    if observed != expected:
                        out(f'Self-check FAILED at attempt {index + 1}: {observed}, expected {expected}')
                        return 1
                    if observed == 'complete' and elapsed < minimum:
                        out(f'Self-check FAILED at attempt {index + 1}: {elapsed:.2f} s, expected >= {minimum:.2f} s')
                        return 1
                    counts[observed] += 1
    except TimeoutError:
        out(f'Self-check FAILED: not finished within {SELF_CHECK_SECONDS} s')
        return 1
    if expected != 'complete':
        final = 'no recovery planned (cutoff applies to every connection)'
    else:
        final = f"{'recovered' if attempts > 1 else 'completed'} on attempt {attempts}"
    out(f"Self-check passed: {counts['failed']} reset, {counts['cut']} cut, {final}; fixture and lab closed")
    return 0


def _udp_probe(client, peer, marker, drop, delay, deadline):
    """One bounded exchange. Both sockets are connected only to each other."""
    def remaining():
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError
        return min(left, 1.0)

    request, reply = b'Q' + marker, b'R' + marker
    started = time.monotonic()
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
    elapsed = time.monotonic() - started
    return ('delivered' if elapsed >= 0.8 * (2 * delay) else 'early_reply'), round(elapsed * 1000, 3)


def _udp_check(settings, count):
    """Test fixed-size markers only, with no gateway or user-controlled destination."""
    if type(count) is not int or not 1 <= count <= MAX_DATAGRAMS:
        raise ValueError(f'--datagrams must be in 1..{MAX_DATAGRAMS}')
    nonce = secrets.token_bytes(16)
    deadline = time.monotonic() + SELF_CHECK_SECONDS
    rate = settings.rate_kib_s * 1024
    rows = []
    for index in range(count):
        planned = 'dropped' if settings.outcome(index) == 'failed' else 'delivered'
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
                        client, peer, marker, row['planned'] == 'dropped', delay, deadline)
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
                datagrams=count, planned_losses=sum(row['planned'] == 'dropped' for row in rows),
                intentional_losses=losses, delivered=len(samples), unexpected_failures=failures,
                rtt_ms=dict(samples=len(samples), min=min(samples, default=None), max=max(samples, default=None),
                            mean=round(sum(samples) / len(samples), 3) if samples else None), attempts=rows)


def _cycle(value):
    if not re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}', value):
        raise argparse.ArgumentTypeError('Expected N:M, e.g. 5:2')
    return tuple(map(int, value.split(':')))


def _parser():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--gateway-port', type=int,
                        help='Running QA gateway on 127.0.0.1 (required unless --self-check or --recovery-check)')
    parser.add_argument('--listen-port', type=int, help='Lab port on 127.0.0.1 (default automatic)')
    parser.add_argument('--profile', choices=[*PROFILES, *SCENARIOS],
                        help='Preset or fault scenario, overridden by individual options')
    parser.add_argument('--delay-ms', type=int, help='One-way delay in milliseconds (0 disables)')
    parser.add_argument('--jitter-ms', type=int,
                        help='Repeatable extra one-way delay per TCP connection or UDP marker in milliseconds')
    parser.add_argument('--outage-cycle', type=_cycle, metavar='N:M',
                        help='Reset the last M of every N TCP connections or drop their UDP replies (0:0 disables)')
    parser.add_argument('--rate-kib-s', type=int, help='KiB/s per connection in each direction (0 unlimited)')
    parser.add_argument('--disconnect-after-bytes', type=int,
                        help='Close when either direction has forwarded this many bytes (0 disables)')
    parser.add_argument('--disconnect-connections', type=int,
                        help='Apply the cutoff only to the first N forwarded connections (0 means all)')
    parser.add_argument('--fail-first-connections', type=int,
                        help=f'Reset the first N connections without contacting the gateway (0..{MAX_SCENARIO_CONNECTIONS})')
    parser.add_argument('--udp', action='store_true',
                        help='Self-check only: drop UDP markers using --outage-cycle on isolated loopback sockets')
    parser.add_argument('--datagrams', type=int, help=f'UDP self-check attempts (1..{MAX_DATAGRAMS}, default 10)')
    parser.add_argument('--self-check', action='store_true',
                        help='Verify the settings against an own temporary loopback echo fixture, then exit')
    parser.add_argument('--recovery-check', action='store_true',
                        help='Run fixed HTTP recovery, timeout and 503 Retry-After checks on 127.0.0.1, then exit')
    return parser


def main(argv=None):
    parser = _parser()
    args = parser.parse_args(argv)
    modes = sum((args.gateway_port is not None, args.self_check, args.recovery_check))
    if modes != 1:
        parser.error('Use one of --gateway-port, --self-check or --recovery-check')
    if args.recovery_check:
        disallowed = ('listen_port', 'profile', 'delay_ms', 'jitter_ms', 'outage_cycle', 'rate_kib_s',
                      'disconnect_after_bytes', 'disconnect_connections', 'fail_first_connections', 'datagrams')
        if args.udp or any(getattr(args, name) is not None for name in disallowed):
            parser.error('--recovery-check uses a fixed loopback scenario and accepts no other options')
        from . import network_recovery
        try:
            report = asyncio.run(network_recovery.run_recovery_check())
        except KeyboardInterrupt:
            return 130
        print(json.dumps(report, sort_keys=True))
        return int(report['verdict'] != 'pass')
    if args.udp:
        if not args.self_check or args.listen_port is not None:
            parser.error('--udp requires --self-check and accepts no ports')
        if args.datagrams is None:
            args.datagrams = 10
    elif args.datagrams is not None:
        parser.error('--datagrams requires --udp')
    if args.listen_port is None:
        args.listen_port = 0
    values = dict(zip(('delay_ms', 'rate_kib_s'), PROFILES.get(args.profile, (0, 0))))
    values.update(SCENARIOS.get(args.profile, {}))
    for name in ('delay_ms', 'rate_kib_s', 'disconnect_after_bytes', 'disconnect_connections',
                 'fail_first_connections', 'jitter_ms', 'outage_cycle'):
        if getattr(args, name) is not None:
            values[name] = getattr(args, name)
    try:
        if args.udp:
            if values.keys() & {'disconnect_after_bytes', 'disconnect_connections', 'fail_first_connections'}:
                parser.error('TCP disconnect and initial reset settings are unavailable with --udp')
            report = _udp_check(Settings(1, **values), args.datagrams)
            print(json.dumps(report, sort_keys=True))
            return int(report['verdict'] != 'pass')
        if args.self_check:
            # Validate before opening anything; the fixture port replaces this placeholder.
            settings = Settings(args.listen_port % 65535 + 1, args.listen_port, **values)
            return asyncio.run(_self_check(settings))
        settings = Settings(args.gateway_port, args.listen_port, **values)
        asyncio.run(_run(settings))
    except KeyboardInterrupt:
        return 130 if args.self_check else 0
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
