"""Free proxies die within minutes. One address in front of them should not."""
import asyncio
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.gateway import server as gateway
from tests.support.gateway_support import write_export


async def answer_through(address, target):
    host, port = address
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(f'CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n'.encode())
        head = await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 30)
        if b' 200' not in head.split(b'\r\n')[0]:
            return False
        writer.write(b'ping')
        return await asyncio.wait_for(reader.read(4), 10) == b'pong'
    finally:
        writer.close()


class DyingPoolTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_third_of_the_pool_is_enough(self):
        async def tunnel(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            if await reader.read(4) == b'ping':
                writer.write(b'pong')
            writer.close()

        async def refuse(reader, writer):
            writer.close()

        # The dead ones stand together, as after an outage of one provider.
        servers, proxies = [], []
        for n in range(30):
            server = await asyncio.start_server(refuse if n < 20 else tunnel, '127.0.0.1', 0)
            servers.append(server)
            proxies.append(f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}')
        with tempfile.TemporaryDirectory() as folder:
            write_export(Path(folder), proxies)
            front = await gateway.start(folder, port=0)
            try:
                address = front.sockets[0].getsockname()[:2]
                failed = 0
                for _ in range(60):
                    failed += not await answer_through(address, '203.0.113.5:443')
                asked = sum(use['ok'] + use['failed'] for use in front.gateway.pool.usage.values())
            finally:
                front.close()
                for server in servers:
                    server.close()
        self.assertLessEqual(failed, 2)
        self.assertLessEqual(asked, 85)


if __name__ == '__main__':
    unittest.main()
