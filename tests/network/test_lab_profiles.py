"""Fault scenarios of the network lab, checked only against per-test loopback peers."""

import asyncio
import contextlib
import io
import sys
import unittest
from unittest.mock import AsyncMock, patch

from proxy_workbench.network import lab
from tests.support.offline_guard import offline_network


class ScenarioListenerTests(unittest.IsolatedAsyncioTestCase):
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
            writer.transport.abort()
        await self.stub.wait_closed()

    async def connect(self, port):
        client = await asyncio.open_connection('127.0.0.1', port)
        self.writers.append(client[1])
        return client

    async def read_until_closed(self, reader):
        data = bytearray()
        with contextlib.suppress(ConnectionResetError, BrokenPipeError):
            while chunk := await reader.read(4096):
                data.extend(chunk)
        return bytes(data)

    def listen(self, **options):
        return lab.listen(lab.Settings(self.gateway_port, **options))

    async def test_recover_after_failures_resets_without_gateway_contact(self):
        async with asyncio.timeout(5), self.listen(**lab.SCENARIOS['recover-after-failures']) as port:
            for _ in range(3):
                reader, writer = await self.connect(port)
                with contextlib.suppress(ConnectionResetError, BrokenPipeError):
                    writer.write(b'probe')
                    await writer.drain()
                self.assertEqual(await self.read_until_closed(reader), b'')
            await asyncio.sleep(0.05)
            self.assertTrue(self.accepted.empty())
            reader, writer = await self.connect(port)
            source, reply = await self.accepted.get()
            writer.write(b'hello')
            self.assertEqual(await source.readexactly(5), b'hello')
            reply.write(b'world')
            self.assertEqual(await reader.readexactly(5), b'world')

    async def test_mid_stream_drop_cuts_first_connection_then_recovers(self):
        cutoff = lab.SCENARIOS['mid-stream-drop']['disconnect_after_bytes']
        body = bytes(range(256)) * (2 * cutoff // 256)
        async with asyncio.timeout(5), self.listen(**lab.SCENARIOS['mid-stream-drop']) as port:
            for expected in (body[:cutoff], body):
                reader, writer = await self.connect(port)
                source, reply = await self.accepted.get()
                reply.write(body)
                reply.write_eof()
                self.assertEqual(await self.read_until_closed(reader), expected)

    async def test_failed_connections_count_before_the_limited_cutoff(self):
        async with asyncio.timeout(5), self.listen(fail_first_connections=1, disconnect_after_bytes=3,
                                                   disconnect_connections=1) as port:
            reader, _ = await self.connect(port)
            self.assertEqual(await self.read_until_closed(reader), b'')
            for expected in (b'abc', b'abcdef'):
                reader, writer = await self.connect(port)
                source, reply = await self.accepted.get()
                reply.write(b'abcdef')
                reply.write_eof()
                self.assertEqual(await self.read_until_closed(reader), expected)

    async def test_self_check_cli_confirms_each_scenario_and_cleans_up(self):
        for argv, summary in (
            (['--profile', 'recover-after-failures'], b'3 reset, 0 cut, recovered on attempt 4'),
            (['--profile', 'mid-stream-drop'], b'0 reset, 1 cut, recovered on attempt 2'),
            (['--profile', 'slow-response', '--delay-ms', '40', '--rate-kib-s', '1024'],
             b'0 reset, 0 cut, completed on attempt 1'),
        ):
            with self.subTest(argv=argv):
                child = await asyncio.create_subprocess_exec(
                    sys.executable, '-m', 'proxy_workbench.network.lab', '--self-check', *argv,
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
                try:
                    output, errors = await asyncio.wait_for(child.communicate(), 30)
                except TimeoutError:
                    child.kill()
                    await child.wait()
                    raise
                self.assertEqual(errors, b'')
                self.assertEqual(child.returncode, 0, output)
                self.assertIn(b'own echo fixture 127.0.0.1:', output)
                self.assertIn(b'Self-check passed: ' + summary + b'; fixture and lab closed', output)
                self.assertNotIn(b'\x00\x01\x02', output)
        self.assertTrue(self.accepted.empty())


class ScenarioCliTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])

    def settings(self, argv):
        with patch.object(lab, '_run', new=AsyncMock()) as run:
            self.assertEqual(lab.main(['--gateway-port', '8899', *argv]), 0)
        return run.await_args.args[0]

    def test_presets_and_individual_overrides(self):
        self.assertEqual(self.settings(['--profile', '3g']), lab.Settings(8899, delay_ms=120, rate_kib_s=128))
        self.assertEqual(self.settings(['--profile', 'mid-stream-drop', '--disconnect-connections', '2']),
                         lab.Settings(8899, disconnect_after_bytes=16384, disconnect_connections=2))
        self.assertEqual(self.settings(['--profile', 'recover-after-failures', '--delay-ms', '5']),
                         lab.Settings(8899, delay_ms=5, fail_first_connections=3))
        self.assertEqual(self.settings(['--profile', 'slow-response', '--rate-kib-s', '0']),
                         lab.Settings(8899, delay_ms=1000))

    def test_invalid_scenario_options_never_start_anything(self):
        base = ['--gateway-port', '8899']
        for argv in (base + ['--disconnect-connections', '1', '--delay-ms', '1'],
                     base + ['--fail-first-connections', '-1'],
                     base + ['--fail-first-connections', str(lab.MAX_SCENARIO_CONNECTIONS + 1)],
                     base + ['--profile', 'mid-stream-drop', '--disconnect-connections', '101'],
                     base + ['--profile', 'recover-after-failures', '--fail-first-connections', '0'],
                     base + ['--self-check', '--profile', '3g'],
                     ['--self-check'],
                     ['--self-check', '--profile', '3g', '--listen-port', '70000'],
                     ['--self-check', '--profile', 'nowhere']):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(lab, '_run') as run, patch.object(lab, '_self_check') as check, \
                    self.assertRaises(SystemExit) as stopped:
                lab.main(argv)
            self.assertEqual(stopped.exception.code, 2)
            run.assert_not_called()
            check.assert_not_called()

    def test_self_check_reports_a_mismatch_with_exit_code_one(self):
        def outcome(settings, index, payload_bytes=None):
            # The listener resets every client while the self-check plan expects success.
            return 'complete' if payload_bytes else 'failed'

        lines = []
        with patch.object(lab.Settings, 'outcome', outcome):
            code = asyncio.run(lab._self_check(lab.Settings(1, delay_ms=1), out=lines.append))
        self.assertEqual(code, 1)
        self.assertEqual(lines[-1], 'Self-check FAILED at attempt 1: failed, expected complete')


if __name__ == '__main__':
    unittest.main()
