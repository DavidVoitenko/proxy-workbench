"""Per-connection CI limits on top of the shared group and job budget."""
import asyncio
import ipaddress
import socket
from contextvars import ContextVar

from .. import server as gateway
from proxy_workbench.base.traffic_budget import TrafficLimit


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


def _public_address(rows):
    """Reject the entire answer set on any unsafe address, even after a good one."""
    from proxy_workbench.base.browser_origin import public_ipv4

    selected = None
    for family, _, _, _, address in rows:
        value = address[0]
        if family == socket.AF_INET:
            public_ipv4(value)
        elif family == socket.AF_INET6:
            ip = ipaddress.IPv6Address(value)
            if (len(address) != 4 or address[3] or ip.scope_id or not ip.is_global
                    or ip not in ipaddress.IPv6Network('2000::/3')
                    or ip in ipaddress.IPv6Network('2001::/23') or ip.sixtofour or ip.is_reserved
                    or ip in ipaddress.IPv6Network('3fff::/20')):
                raise ValueError('not public unicast')
            value = ip.compressed
        else:
            raise ValueError('unexpected address family')
        if selected is None:
            selected = value
    if selected is None:
        raise ValueError('no public address')
    return selected


class _PublicGateway(gateway.Gateway):
    """Only for opted-in CI jobs. Check once before any lease or upstream attempt."""

    async def connect(self, host, port, forward=False, **options):
        # Plain HTTP forwarding carries the original authority to an upstream
        # that could resolve it again. In this mode require a numeric tunnel.
        if forward or not self.pool.route_policy.allows(host, port):
            raise gateway.DestinationDenied
        try:
            name = host.rstrip('.') + '.'
            answers = await asyncio.wait_for(
                asyncio.get_running_loop().getaddrinfo(name, port, type=socket.SOCK_STREAM),
                self.connect_timeout)
            pinned = _public_address(answers)
        except (OSError, ValueError):
            raise gateway.DestinationDenied from None
        return await super().connect(pinned, port, **options)

    async def _tunnel(self, proxy, host, port, forward):
        # SOCKS4a always uses a name field. Never hand a name to an exit here.
        if proxy.startswith('socks4a://'):
            raise gateway.UpstreamError('UNSUPPORTED')
        return await super()._tunnel(proxy, host, port, forward)


class JobGateway(gateway.Background):
    async def _listen(self, data, *, pool_factory, connection_bytes, public_dns=False, **options):
        # A strict run must only serve the socket bound in the child namespace.
        sock = options.pop('sock', None)
        meter = _ConnectionBudget(options.pop('traffic_budget'), connection_bytes)
        implementation = _PublicGateway if public_dns else gateway.Gateway
        service = implementation(pool_factory(), traffic_budget=meter, **options)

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
