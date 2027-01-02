"""One list with a broken answer must never end the collection of the others."""
import asyncio
from contextlib import closing, suppress
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.proxies.checks import engine
from tests.support.offline_guard import offline_network


class BrokenRedirect(unittest.IsolatedAsyncioTestCase):
    async def test_an_unusable_location_costs_only_its_own_list(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        places = {'/a': 'javascript:alert(1)', '/b': 'http://[bad', '/c': 'mailto:me@example.org'}

        async def handler(reader, writer):
            try:
                path = (await reader.readuntil(b'\r\n\r\n')).split()[1].decode()
                if path in places:
                    writer.write(f'HTTP/1.1 302 Found\r\nLocation: {places[path]}\r\nContent-Length: 0\r\n'
                                 'Connection: close\r\n\r\n'.encode())
                else:
                    body = b'11.0.0.1:8080\n'
                    writer.write(b'HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\n'
                                 b'Connection: close\r\n\r\n' % len(body) + body)
                await writer.drain()
            finally:
                writer.close()
                with suppress(OSError):
                    await writer.wait_closed()

        async with await asyncio.start_server(handler, '127.0.0.1', 0) as server:
            base = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}'
            with closing(engine.open_db(home / 'test.sqlite3')) as db:
                report = await engine.collect(db, [base + path for path in ('/a', '/b', '/c', '/good')], [],
                                              allow_private_sources=True, quiet=True)
                found = [row[0] for row in db.execute('SELECT proxy FROM candidates')]
        errors = {row['source']: row['error'] for row in report['sources']}
        self.assertEqual(found, ['http://11.0.0.1:8080'])
        self.assertEqual(errors, {1: 'SOURCE_REDIRECT_INVALID', 2: 'SOURCE_URL_INVALID',
                                  3: 'SOURCE_REDIRECT_INVALID', 4: None})


if __name__ == '__main__':
    unittest.main()
