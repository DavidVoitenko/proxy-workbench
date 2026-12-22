"""One real listener handoff, with no free-port window or hidden retry."""
import asyncio
import socket
import unittest

from tests.loopback_ports import async_port
from tests.offline_guard import offline_network


class ReservedLoopback(unittest.IsolatedAsyncioTestCase):
    async def test_only_reserved_address_is_transferred_and_listener_closes(self):
        with offline_network() as attempts:
            port = async_port(self)
            with socket.socket() as contender, self.assertRaises(OSError):
                contender.bind(('127.0.0.1', port))
            # An unrelated occupied endpoint must still fail rather than
            # consuming the reservation or silently choosing another port.
            with socket.socket() as unrelated:
                unrelated.bind(('127.0.0.1', 0))
                unrelated.listen()
                with self.assertRaises(OSError):
                    await asyncio.start_server(lambda r, w: w.close(), *unrelated.getsockname())
            server = await asyncio.start_server(lambda r, w: w.close(), '127.0.0.1', port)
            async with server:
                self.assertEqual(server.sockets[0].getsockname(), ('127.0.0.1', port))
                reader, writer = await asyncio.open_connection('127.0.0.1', port)
                self.assertEqual(await asyncio.wait_for(reader.read(1), 2), b'')
                writer.close()
                await writer.wait_closed()
            await server.wait_closed()
            with self.assertRaises(OSError):
                await asyncio.open_connection('127.0.0.1', port)
            self.assertEqual(attempts, [])
