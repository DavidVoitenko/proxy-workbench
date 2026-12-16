"""Per-connection CI limits on top of the shared group and job budget."""
import asyncio
from contextvars import ContextVar

from . import gateway
from .traffic_budget import TrafficLimit


class _DeadlineWriter:
    def __init__(self, writer, deadline):
        self.writer, self.deadline = writer, deadline

    def write(self, data):
        # A group window reservation can block across the deadline. Check
        # inside the shared meter, immediately before committing this write.
        if asyncio.get_running_loop().time() >= self.deadline:
            raise TrafficLimit
        self.writer.write(data)


class _ConnectionTransfer:
    """One gateway relay owns both directions on the same event loop."""

    def __init__(self, shared, remaining, deadline):
        self.shared, self.remaining, self.deadline = shared, remaining, deadline
        self.owner = asyncio.current_task()

    @property
    def stopped(self):
        return self.shared.stopped or not self.remaining

    def close(self):
        self.shared.close()
        self.owner = None

    def write(self, writer, data):
        if self.stopped:
            raise TrafficLimit
        if type(data) is not bytes:
            data = memoryview(data).cast('B')
        size = self.shared.write(_DeadlineWriter(writer, self.deadline), data[:self.remaining])
        self.remaining -= size
        # CountedWriter stops the writing task. An upload may also need to
        # interrupt the relay owner waiting for a response that will never come.
        if not self.remaining and not self.shared.stopped and self.owner is not asyncio.current_task():
            self.owner.cancel()
        return size


class _ConnectionBudget:
    def __init__(self, shared, limit):
        self.shared, self.limit = shared, limit
        self.deadline = ContextVar('connection_deadline')

    @property
    def exhausted(self):
        return self.shared.exhausted

    def snapshot(self):
        return self.shared.snapshot()

    def attach(self):
        # The gateway attaches once while dialing (no metered writes), then
        # once for the single HTTP exchange or tunnel on this connection.
        deadline = self.deadline.get()
        return _ConnectionTransfer(self.shared.attach(), self.limit, deadline)


class JobGateway(gateway.Background):
    async def _listen(self, data, *, pool_factory, connection_bytes, **options):
        # A strict run must only serve the socket bound in the child namespace.
        sock = options.pop('sock', None)
        meter = _ConnectionBudget(options.pop('traffic_budget'), connection_bytes)
        service = gateway.Gateway(pool_factory(), traffic_budget=meter, **options)

        async def handle(reader, writer):
            # One deadline from admission, including handshake, upload and
            # every interim HTTP response. Child tasks inherit this context.
            deadline = asyncio.get_running_loop().time() + service.max_session
            token = meter.deadline.set(deadline)
            try:
                async with asyncio.timeout_at(deadline):
                    await service.handle(reader, writer)
            except TimeoutError:
                pass
            finally:
                meter.deadline.reset(token)

        await service.pool.arefresh()
        if sock is None:
            server = await asyncio.start_server(handle, service.bind.listen_host, service.bind.port, limit=gateway.MAX_HEAD)
        else:
            server = await asyncio.start_server(handle, sock=sock.dup(), limit=gateway.MAX_HEAD)
        server.gateway = service
        server.bind = service.bind
        service.refresher = asyncio.create_task(service.refresh_loop())
        return server
