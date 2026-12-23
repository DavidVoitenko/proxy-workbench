"""A rejected SOCKS negotiation must release its socket even before HTTP exists."""
import asyncio
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import httpcore
from httpcore._backends.auto import AutoBackend

from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network


class SocksCleanup(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.config = proxytool.validate_targets(
            [dict(url='http://service.invalid/ready', method='GET', statuses=[200])],
            SimpleNamespace(attempts=1, timeout=3, max_bytes=1024))
        self.stream = AsyncMock(spec=httpcore.AsyncNetworkStream)
        self.stream.get_extra_info.return_value = None
        self.enterContext(patch.object(AutoBackend, 'connect_tcp', return_value=self.stream))

    async def measure(self):
        return await proxytool.check_proxy('socks5://127.0.0.1:8000', self.config, proxytool.Rate(0))

    async def test_rejected_handshake_closes_the_unassigned_stream(self):
        for replies in ([b'\x05\xff'], [b'\x05\x00', b'\x05\x05\x00\x01' + bytes(6)],
                        [httpcore.ReadTimeout('unavailable')], [b'\x05\x00', b'']):
            with self.subTest(replies=replies):
                self.stream.reset_mock()
                self.stream.read.side_effect = replies
                result = await self.measure()
                self.assertFalse(result['is_working'])
                self.assertEqual(result['requests'], 1)
                self.stream.aclose.assert_awaited_once()

    async def test_cancellation_releases_the_socket_and_propagates(self):
        ready = asyncio.Event()

        async def waiting(*args, **kwargs):
            ready.set()
            await asyncio.Event().wait()

        self.stream.read.side_effect = waiting
        task = asyncio.create_task(self.measure())
        await asyncio.wait_for(ready.wait(), timeout=2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.stream.aclose.assert_awaited_once()

    async def test_established_connection_still_belongs_to_http_client(self):
        self.stream.read.side_effect = [b'\x05\x00', b'\x05\x00\x00\x01' + bytes(6),
                                        b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok']
        result = await self.measure()
        self.assertTrue(result['is_working'])
        self.stream.aclose.assert_awaited_once()
