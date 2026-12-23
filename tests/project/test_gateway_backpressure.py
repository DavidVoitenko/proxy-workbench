"""A client that stops reading must not keep the gateway or its provider occupied."""
import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from tests.gateway.test_gateway_regressions import OK, WireCase


class Backpressure(WireCase):
    async def blocked_client(self, *, blocked_close=False, idle=.08):
        stalled = asyncio.Event()
        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(OK)

        running, _ = await self.start_forwarder(upstream, idle_timeout=idle, private=True)
        _, writer = await self.request(running, headers=b'Content-Length: 0')
        connection = writer.peer
        abort = Mock(side_effect=connection.close)
        connection.transport = SimpleNamespace(abort=abort)

        async def hang():
            stalled.set()
            await asyncio.Event().wait()

        if blocked_close:
            connection.wait_closed = hang
        else:
            connection.drain = hang
        await asyncio.wait_for(stalled.wait(), 2)
        return running, abort

    async def test_stalled_response_header_expires_without_a_session_cap(self):
        running, abort = await self.blocked_client()
        await self.assert_released(running)
        abort.assert_called_once()
        self.assertFalse(running.connections)
        self.assertFalse(running.pool.stats['capped'])

    async def test_close_cannot_hold_a_connection_forever(self):
        running, abort = await self.blocked_client(blocked_close=True)
        await self.assert_released(running)
        abort.assert_called_once()
        self.assertFalse(running.connections)

    async def test_shutdown_interrupts_a_stalled_close(self):
        running, abort = await self.blocked_client(blocked_close=True, idle=30)
        await asyncio.wait_for(running.shutdown(0), .5)
        abort.assert_called_once()
        self.assertFalse(running.tasks)
        self.assertFalse(running.connections)
