"""Loopback shutdown while accept, transport creation or a handler is pending."""
import asyncio
import socket
import unittest

from proxy_workbench import network_lab as lab, network_recovery as recovery
from tests.offline_guard import offline_network


class ListenerShutdown(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        loop = asyncio.get_running_loop()
        errors = []

        def report(loop, context):
            errors.append(context['message'])
            loop.default_exception_handler(context)

        self.addCleanup(loop.set_exception_handler, loop.get_exception_handler())
        self.addCleanup(self.assertEqual, errors, [])
        loop.set_exception_handler(report)

    async def assert_disconnected(self, peer):
        peer.setblocking(False)
        try:
            self.assertEqual(await asyncio.get_running_loop().sock_recv(peer, 1), b'')
        except ConnectionResetError:
            pass  # Closing a listener with a queued connection can reset it.

    async def test_deadline_in_same_turn_as_accept(self):
        fixtures = (
            ('lab', lab.listen(lab.Settings(1, fail_first_connections=1)), lambda port: port),
            ('gateway', recovery._StubHttpGateway().open(), lambda stub: stub.port),
            ('echo', lab._echo_fixture(), lambda pair: pair[0]),
        )
        for name, fixture, port_of in fixtures:
            with self.subTest(name=name), socket.socket() as peer:
                async with asyncio.timeout(3):
                    with self.assertRaises(TimeoutError):
                        async with asyncio.timeout(None) as deadline, fixture as item:
                            # Queue accept without giving transport creation a head start.
                            peer.settimeout(1)
                            peer.connect((lab.HOST, port_of(item)))
                            deadline.reschedule(0)
                            await asyncio.Event().wait()
                    self.assertTrue(deadline.expired())
                    await self.assert_disconnected(peer)

    async def test_close_before_first_step_and_during_read(self):
        for wait_for_read in (False, True):
            with self.subTest(wait_for_read=wait_for_read), socket.socket() as peer:
                admitted = asyncio.Event()
                reading = asyncio.Event()
                stub = recovery._StubHttpGateway()
                handle = stub._handle

                async def read(reader, writer):
                    reading.set()
                    await handle(reader, writer)

                def accept(reader, writer):
                    # Wake the owner before the new handler's first step.
                    admitted.set()
                    return read(reader, writer)

                stub._handle = accept
                async with asyncio.timeout(3):
                    async with stub.open():
                        peer.settimeout(1)
                        peer.connect((lab.HOST, stub.port))
                        await (reading if wait_for_read else admitted).wait()
                    self.assertEqual(reading.is_set(), wait_for_read)
                    self.assertTrue(stub.closed)
                    await self.assert_disconnected(peer)
