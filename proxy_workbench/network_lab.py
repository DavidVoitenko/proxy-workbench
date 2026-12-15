"""Simulate slow or interrupted TCP connections to one local QA gateway."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass

HOST = '127.0.0.1'
MAX_CLIENTS = 32
IDLE_SECONDS = 60
BLOCK = 16 * 1024
# Illustrative one-way delay in ms and per-direction rate in KiB/s.
PROFILES = {'3g': (120, 128), 'poor-wifi': (60, 512)}


@dataclass(frozen=True)
class Settings:
    gateway_port: int
    listen_port: int = 0
    delay_ms: int = 0
    rate_kib_s: int = 0
    disconnect_after_bytes: int = 0

    def __post_init__(self):
        for name, low, high in (
            ('gateway_port', 1, 65535), ('listen_port', 0, 65535),
            ('delay_ms', 0, 10000), ('rate_kib_s', 0, 1024 * 1024),
            ('disconnect_after_bytes', 0, 2**63 - 1),
        ):
            value = getattr(self, name)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"--{name.replace('_', '-')} must be an integer in {low}..{high}")
        if self.listen_port == self.gateway_port:
            raise ValueError('Choose a different port for the lab and the gateway')
        if not (self.delay_ms or self.rate_kib_s or self.disconnect_after_bytes):
            raise ValueError('Select a profile or enable at least one impairment')


async def _pump(reader, writer, settings, idle):
    """Timestamp incoming blocks so the one-way delay overlaps across a burst."""
    loop = asyncio.get_running_loop()
    queue = asyncio.Queue(maxsize=8)
    rate = settings.rate_kib_s * 1024
    block = min(BLOCK, rate // 20) if rate else BLOCK

    async def receive():
        while True:
            data = await reader.read(block)
            await queue.put((loop.time() + settings.delay_ms / 1000, data))
            if not data:
                return

    async with asyncio.TaskGroup() as group:
        group.create_task(receive())
        remaining = settings.disconnect_after_bytes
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


async def _session(reader, writer, settings):
    upstream = None
    try:
        async with asyncio.timeout(5):
            source, upstream = await asyncio.open_connection(HOST, settings.gateway_port, limit=BLOCK)
        async with asyncio.timeout(IDLE_SECONDS) as idle, asyncio.TaskGroup() as group:
            group.create_task(_pump(reader, upstream, settings, idle))
            group.create_task(_pump(source, writer, settings, idle))
    except* OSError:
        # Refusal, idle timeout, peer reset or the requested disconnect.
        pass
    finally:
        await _close((writer, upstream) if upstream is not None else (writer,))


@asynccontextmanager
async def listen(settings):
    """Yield the actual loopback port and own all sessions until context exit."""
    clients = set()
    stopping = False

    def accept(reader, writer):
        if stopping or len(clients) >= MAX_CLIENTS:
            writer.close()
            return
        task = sessions.create_task(_session(reader, writer, settings))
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


async def _run(settings):
    async with listen(settings) as port:
        rate = f'{settings.rate_kib_s} KiB/s' if settings.rate_kib_s else 'unlimited'
        cutoff = f'{settings.disconnect_after_bytes} bytes' if settings.disconnect_after_bytes else 'off'
        print(f'Network lab {HOST}:{port} -> {HOST}:{settings.gateway_port} '
              f'(delay {settings.delay_ms} ms, rate {rate}, disconnect {cutoff})', flush=True)
        await asyncio.Event().wait()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--gateway-port', type=int, required=True, help='Running QA gateway on 127.0.0.1')
    parser.add_argument('--listen-port', type=int, default=0, help='Lab port on 127.0.0.1 (default automatic)')
    parser.add_argument('--profile', choices=PROFILES, help='Preset, overridden by individual options')
    parser.add_argument('--delay-ms', type=int, help='One-way delay in milliseconds (0 disables)')
    parser.add_argument('--rate-kib-s', type=int, help='KiB/s per connection in each direction (0 unlimited)')
    parser.add_argument('--disconnect-after-bytes', type=int, default=0,
                        help='Close when either direction has forwarded this many bytes (0 disables)')
    args = parser.parse_args(argv)
    delay, rate = PROFILES.get(args.profile, (0, 0))
    try:
        settings = Settings(args.gateway_port, args.listen_port,
                            delay if args.delay_ms is None else args.delay_ms,
                            rate if args.rate_kib_s is None else args.rate_kib_s,
                            args.disconnect_after_bytes)
        asyncio.run(_run(settings))
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
