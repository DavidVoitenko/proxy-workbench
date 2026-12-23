"""Repeatable outages with local, non-forwarding TCP and HTTP fixtures."""
import asyncio
import contextlib
import io
import signal
import sys
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.network import lab
from tests.support.offline_guard import offline_network


class OutageSettingsTests(unittest.TestCase):
    def test_schedule_and_extra_latency_repeat_without_random_stream_state(self):
        first = lab.Settings(1, **lab.SCENARIOS['periodic-outage'])
        second = lab.Settings(2, **lab.SCENARIOS['periodic-outage'])
        expected = ['complete'] * 3 + ['failed'] * 2
        self.assertEqual([first.outcome(i) for i in range(10)], expected * 2)
        delays = [first.latency_ms(i) for i in range(10)]
        self.assertGreater(len(set(delays)), 1)
        self.assertTrue(all(40 <= delay <= 100 for delay in delays))
        self.assertEqual([second.latency_ms(i) for i in reversed(range(10))], delays[::-1])
        self.assertEqual(lab.Settings(1, delay_ms=40).latency_ms(123), 40)

    def test_reject_invalid_cycles_and_delay_before_binding(self):
        invalid = [['--outage-cycle', value] for value in ('0:1', '1:1', '1:2', '5:0', '101:1', '2', '2:-1', 'a:1')]
        invalid += [['--jitter-ms', '-1'], ['--jitter-ms', '1.5'], ['--delay-ms', '10000', '--jitter-ms', '1']]
        with contextlib.redirect_stderr(io.StringIO()), patch.object(lab, '_self_check') as check:
            for args in invalid:
                with self.subTest(args=args), self.assertRaises(SystemExit) as exc:
                    __main__.main(['network-lab', '--self-check', '--profile', 'periodic-outage', *args])
                self.assertEqual(exc.exception.code, 2)
            check.assert_not_called()
        for value in ((5, True), (5, 1.0), (0, False), (1,), None, [5, 2]):
            with self.assertRaises(ValueError):
                lab.Settings(1, delay_ms=1, outage_cycle=value)
        with self.assertRaises(ValueError):
            lab.Settings(1, jitter_ms=True)


class OutageClientTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    async def cli(self, *args):
        return await asyncio.create_subprocess_exec(
            sys.executable, '-m', 'proxy_workbench', 'network-lab', *args,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

    async def test_cli_self_check_counts_only_forwarded_cutoffs_and_confirms_recovery(self):
        for options, sequence in (
            ([], ['complete', 'complete', 'complete', 'failed', 'failed', 'complete']),
            (['--fail-first-connections', '1', '--outage-cycle', '3:1', '--disconnect-connections', '3',
              '--disconnect-after-bytes', '4096'], ['failed', 'cut', 'cut', 'failed', 'cut', 'complete']),
            (['--outage-cycle', '0:0', '--jitter-ms', '0'], ['complete']),
        ):
            with self.subTest(options=options):
                child = await self.cli('--self-check', '--profile', 'periodic-outage', *options)
                try:
                    output, errors = await asyncio.wait_for(child.communicate(), 20)
                finally:
                    if child.returncode is None:
                        child.kill()
                        await child.wait()
                self.assertEqual((child.returncode, errors), (0, b''), output)
                attempts = [line for line in output.decode().splitlines() if line.startswith('attempt ')]
                self.assertEqual([row.split()[2] for row in attempts], sequence)
                self.assertIn(b'fixture and lab closed', output)
                self.assertIn('65536/65536 bytes back', attempts[-1])
                if not options:
                    self.assertIn(b'2 reset, 0 cut, recovered on attempt 6', output)
                    for i in (0, 1, 2, 5):
                        delay = lab.Settings(1, **lab.SCENARIOS['periodic-outage']).latency_ms(i)
                        self.assertTrue(attempts[i].endswith(f'delay {delay} ms'))

    async def test_http_client_recovers_twice_without_a_gateway_visit_on_reset(self):
        # The entire peer is a fixed HTTP response. It never follows the
        # requested destination, resolves a name or forwards a byte.
        visits = []
        body = bytes(range(256)) * 128

        async def handler(reader, writer):
            try:
                request = await reader.readuntil(b'\r\n\r\n')
                visits.append(request.split(b'\r\n', 1)[0])
                writer.write(b'HTTP/1.1 200 OK\r\nConnection: close\r\nContent-Length: 32768\r\n\r\n' + body)
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        async with asyncio.timeout(15), await asyncio.start_server(handler, lab.HOST, 0) as stub:
            settings = lab.Settings(stub.sockets[0].getsockname()[1], **lab.SCENARIOS['periodic-outage'])
            async with lab.listen(settings) as port, httpx.AsyncClient(
                    proxy=f'http://{lab.HOST}:{port}', trust_env=False, timeout=4) as client:
                for index in range(1, 12):
                    url = f'http://fixture.invalid/check-{index}'
                    if index in (4, 5, 9, 10):
                        with self.assertRaises(httpx.TransportError):
                            await client.get(url)
                    else:
                        response = await client.get(url)
                        self.assertEqual((response.status_code, response.content), (200, body))
            self.assertEqual(visits, [f'GET http://fixture.invalid/check-{i} HTTP/1.1'.encode()
                                      for i in (1, 2, 3, 6, 7, 8, 11)])

    @unittest.skipIf(sys.platform == 'win32', 'POSIX inherited signal disposition')
    async def test_cli_shutdown_with_inherited_ignored_sigint(self):
        child = await asyncio.create_subprocess_exec(
            sys.executable, '-c',
            'import signal, runpy; signal.signal(signal.SIGINT, signal.SIG_IGN); '
            'runpy.run_module("proxy_workbench", run_name="__main__")',
            'network-lab', '--gateway-port', '1', '--profile', 'periodic-outage',
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            self.assertIn(b'Network lab 127.0.0.1:', await asyncio.wait_for(child.stdout.readline(), 5))
            child.send_signal(signal.SIGINT)
            self.assertEqual(await asyncio.wait_for(child.communicate(), 5), (b'', b''))
            self.assertEqual(child.returncode, 0)
        finally:
            if child.returncode is None:
                child.kill()
                await child.wait()

    async def test_cli_shutdown_interrupts_both_delayed_directions(self):
        peers = asyncio.Queue()
        async with asyncio.timeout(15), await asyncio.start_server(
                lambda reader, writer: peers.put_nowait((reader, writer)), lab.HOST, 0) as stub, \
                contextlib.AsyncExitStack() as stack:
            child = await self.cli('--gateway-port', str(stub.sockets[0].getsockname()[1]),
                                   '--profile', 'periodic-outage', '--delay-ms', '9000')
            try:
                line = await child.stdout.readline()
                self.assertIn(b'Network lab 127.0.0.1:', line)
                self.assertIn(b'jitter +0..60 ms', line)
                self.assertIn(b'reset last 2 of every 5', line)
                port = int(line.split(b':', 1)[1].split()[0])
                reader, client = await asyncio.open_connection(lab.HOST, port)
                stack.callback(client.transport.abort)
                source, peer = await peers.get()
                stack.callback(peer.transport.abort)
                for writer in (client, peer):
                    writer.write(b'private fixture marker')
                    await writer.drain()
                if sys.platform == 'win32':
                    child.terminate()
                else:
                    child.send_signal(signal.SIGINT)
                output, errors = await asyncio.wait_for(child.communicate(), 5)
                self.assertEqual((output, errors), (b'', b''))
                if sys.platform != 'win32':
                    self.assertEqual(child.returncode, 0)
                for stream in (reader, source):
                    with contextlib.suppress(ConnectionResetError):
                        self.assertEqual(await stream.read(), b'')
            finally:
                if child.returncode is None:
                    child.kill()
                    await child.wait()
