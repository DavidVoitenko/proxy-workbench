"""The only peer behind the lab is an inert, per-test loopback socket."""

import asyncio
import contextlib
import io
import signal
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.network import lab
from tests.support.offline_guard import offline_network


class NetworkLabTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        self.accepted = asyncio.Queue()
        self.writers = []

        def accept(reader, writer):
            self.writers.append(writer)
            self.accepted.put_nowait((reader, writer))

        self.stub = await asyncio.start_server(accept, '127.0.0.1', 0)
        self.gateway_port = self.stub.sockets[0].getsockname()[1]
        self.addAsyncCleanup(self.close_peers)

    async def close_peers(self):
        self.stub.close()
        for writer in self.writers:
            writer.close()
        for writer in self.writers:
            with contextlib.suppress(OSError):
                await writer.wait_closed()
        await self.stub.wait_closed()

    async def connect(self, port):
        client = await asyncio.open_connection('127.0.0.1', port)
        self.writers.append(client[1])
        return client

    def listen(self, **options):
        return lab.listen(lab.Settings(self.gateway_port, **options))

    async def test_cli_loopback_only_and_no_content_logged(self):
        child = await asyncio.create_subprocess_exec(
            sys.executable, '-m', 'proxy_workbench.network.lab', '--gateway-port', str(self.gateway_port),
            '--profile', '3g', '--delay-ms', '5', stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            async with asyncio.timeout(10):
                line = await child.stdout.readline()
                self.assertIn(b'Network lab 127.0.0.1:', line)
                self.assertIn(f'-> 127.0.0.1:{self.gateway_port} '.encode(), line)
                self.assertIn(b'delay 5 ms, rate 128 KiB/s', line)
                port = int(line.split(b':', 1)[1].split()[0])
                reader, writer = await self.connect(port)
                source, reply = await self.accepted.get()
                request = b'GET /private-test HTTP/1.1\r\nHost: fixture.invalid\r\n\r\n'
                writer.write(request)
                writer.write_eof()
                self.assertEqual(await source.read(), request)
                reply.write(b'HTTP/1.1 204 No Content\r\n\r\n')
                reply.write_eof()
                self.assertEqual(await reader.read(), b'HTTP/1.1 204 No Content\r\n\r\n')
        finally:
            if child.returncode is None:
                if sys.platform == 'win32':
                    child.terminate()
                else:
                    child.send_signal(signal.SIGINT)
            try:
                output, errors = await asyncio.wait_for(child.communicate(), 5)
            except TimeoutError:
                child.kill()
                await child.wait()
                raise
        self.assertEqual((output, errors), (b'', b''))
        if sys.platform != 'win32':
            self.assertEqual(child.returncode, 0)

    async def test_invalid_cli_options_never_start_a_listener(self):
        base = ['--gateway-port', str(self.gateway_port), '--profile', 'poor-wifi']
        for argv in ([], base[:2], base + ['--listen-port', str(self.gateway_port)],
                     base + ['--gateway-port', '0'], base + ['--listen-port', '65536'],
                     base + ['--listen-host', '0.0.0.0'], base + ['--gateway-port', 'fixture.invalid:80'],
                     base + ['--delay-ms', '-1'], base + ['--rate-kib-s', '1.5'],
                     base + ['--disconnect-after-bytes', '-1']):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(lab, '_run') as run, self.assertRaises(SystemExit) as stopped:
                lab.main(argv)
            self.assertEqual(stopped.exception.code, 2)
            run.assert_not_called()

    async def test_full_duplex_delay_and_unmodified_binary_streams(self):
        async with asyncio.timeout(5), self.listen(delay_ms=100) as port:
            reader, writer = await self.connect(port)
            source, reply = await self.accepted.get()
            now = asyncio.get_running_loop().time
            started = now()
            writer.write(b'\x05\x01\x00')
            self.assertEqual(await source.readexactly(3), b'\x05\x01\x00')
            self.assertGreaterEqual(now() - started, 0.08)
            started = now()
            reply.write(b'\x05\x00')
            self.assertEqual(await reader.readexactly(2), b'\x05\x00')
            self.assertGreaterEqual(now() - started, 0.08)

    async def test_rate_charges_the_first_block_and_preserves_half_close(self):
        async with asyncio.timeout(5), self.listen(rate_kib_s=4) as port:
            reader, writer = await self.connect(port)
            source, reply = await self.accepted.get()
            writer.write_eof()
            self.assertEqual(await source.read(), b'')
            now = asyncio.get_running_loop().time
            started = now()
            reply.write(bytes(range(256)) * 4)
            reply.write_eof()
            self.assertEqual(await reader.read(), bytes(range(256)) * 4)
            self.assertGreaterEqual(now() - started, 0.22)

    async def test_disconnect_exact_boundary_in_either_direction_per_connection(self):
        async with asyncio.timeout(5), self.listen(disconnect_after_bytes=7) as port:
            for upload in (True, False):
                reader, writer = await self.connect(port)
                source, reply = await self.accepted.get()
                sender, receiver = (writer, source) if upload else (reply, reader)
                sender.write(b'abc')
                self.assertEqual(await receiver.readexactly(3), b'abc')
                sender.write(b'defghijkl')
                self.assertEqual(await receiver.read(), b'defg')
                self.assertEqual(await (reader if upload else source).read(), b'')

    async def test_capacity_and_shutdown_during_delay(self):
        with patch.object(lab, 'MAX_CLIENTS', 1):
            async with asyncio.timeout(5):
                async with self.listen(delay_ms=10000) as port:
                    reader, writer = await self.connect(port)
                    source, _ = await self.accepted.get()
                    writer.write(b'waiting')
                    excess, _ = await self.connect(port)
                    self.assertEqual(await excess.read(), b'')
                    self.assertTrue(self.accepted.empty())
                self.assertEqual(await reader.read(), b'')
                self.assertEqual(await source.read(), b'')

    async def test_idle_deadline_releases_both_peers(self):
        with patch.object(lab, 'IDLE_SECONDS', 0.1):
            async with asyncio.timeout(5), self.listen(delay_ms=1) as port:
                reader, _ = await self.connect(port)
                source, _ = await self.accepted.get()
                self.assertEqual(await reader.read(), b'')
                self.assertEqual(await source.read(), b'')

    async def test_unavailable_gateway_closes_client_without_retry_or_fallback(self):
        async with asyncio.timeout(5), self.listen(delay_ms=1) as port:
            # Patch only the lab's gateway connection, leaving the client real.
            connect = asyncio.open_connection
            with patch.object(lab.asyncio, 'open_connection', side_effect=ConnectionRefusedError) as attempt:
                reader, writer = await connect('127.0.0.1', port)
                self.writers.append(writer)
                self.assertEqual(await reader.read(), b'')
                attempt.assert_awaited_once_with('127.0.0.1', self.gateway_port, limit=lab.BLOCK)
            reader, writer = await self.connect(port)
            source, _ = await self.accepted.get()
            writer.write(b'next')
            self.assertEqual(await source.readexactly(4), b'next')
