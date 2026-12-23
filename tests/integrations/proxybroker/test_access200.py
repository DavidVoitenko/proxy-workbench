"""Legacy local source selection and real capped personal TCP connections."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import socket
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.integrations.proxybroker import test_broker178 as files, test_broker_serve184 as leases
from tests.proxies.own import test_broker_serve168 as vault


class Providers(unittest.TestCase):
    launch = files.Migration.launch
    scope = files.Migration.scope

    def setUp(self):
        files.Migration.setUp(self)
        self.west = self.directory / 'west.txt'
        self.east = self.directory / 'east.list'
        self.west.write_bytes(b'one.invalid:8080\r\nexpired.invalid:8080\r\nfailed.invalid:8080')
        self.east.write_bytes(b'https://two.invalid:8443\none.invalid:8080\nforeign.invalid:1080\n')

    def cli(self, *args, error=None):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            result = __main__.main(['proxybroker', *map(str, args)])
        self.assertEqual(result, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), dict(error=error))
        else:
            self.assertEqual(err.getvalue(), '')
            return out.getvalue()

    def test_merge_then_narrow_by_redirected_data_and_resume(self):
        args = ['--file', self.file, '--providers', self.west, self.east]
        self.assertEqual(self.cli('find', *args), 'http://one.invalid:8080\nhttps://two.invalid:8443\n')
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', '--provider', self.east,
               'grab', '--provider', self.west, '--file', self.file, '--data', '-', '-f', 'txt']
        run = subprocess.run(cmd, text=True, input='two.invalid:8443\nfour.invalid:8080\n', capture_output=True,
                             cwd=files.ROOT, timeout=15)
        self.assertEqual((run.returncode, run.stderr, run.stdout), (0, '', 'two.invalid:8443\n'))
        page = json.loads(self.cli('find', *args, '--page-size', 1))
        resume = ['--page-size', 1, '--cursor', page['next_cursor']]
        self.assertEqual(json.loads(self.cli('grab', *args, *resume))['items'][0]['host'], 'two.invalid')
        self.east.write_bytes(b'')
        self.cli('grab', *args, *resume, error='invalid_cursor')
        self.assertEqual(self.cli('grab', '--file', self.file, '--provider', self.east), '')

    def test_both_imports_pin_the_union_and_never_expand_a_caller_filter(self):
        async def collect():
            options = dict(providers=[self.west, self.east])
            with self.scope() as mod:
                brokers = (mod.Broker(**options), proxybroker.Broker(file=self.file, **options))
                self.east.write_text('four.invalid:8080\n')
                for broker in brokers:
                    await broker.find(data=['two.invalid:8443', 'four.invalid:8080'])
                    self.assertEqual(broker.queue.get_nowait().host, 'two.invalid')
                    self.assertIsNone(broker.queue.get_nowait())
                    await broker.grab(countries=['DE'])
                    self.assertEqual(broker.queue.get_nowait().host, 'one.invalid')
                    self.assertIsNone(broker.queue.get_nowait())
        asyncio.run(collect())

    def test_run_legacy_script_and_reject_malformed_or_remote_lists(self):
        script = self.directory / 'legacy.py'
        script.write_text("""import asyncio, sys
from proxybroker.api import Broker
async def main():
    q = asyncio.Queue()
    b = Broker(q, providers=sys.argv[1:])
    await b.grab(['NL'], 1)
    print(await q.get())
    assert await q.get() is None
asyncio.run(main())
""")
        self.assertEqual(self.launch('--file', self.file, '--confirm-owner', script, self.west, self.east),
                         'https://two.invalid:8443\n')
        args = ('find', '--file', self.file, '--provider', self.west)
        self.cli(*args, 'https://PRIVATE.invalid/list.txt', error='invalid_file')
        self.cli(*args, *([self.east] * 16), error='invalid_arguments')
        for bad in (b'\xff', b'one.invalid:8080\n\n', b'http://user:PRIVATE@x.invalid:80',
                    b'one.invalid:8080\n' * 1000):
            self.east.write_bytes(bad)
            self.cli(*args, self.east, error='invalid_filter')


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class CappedPort(unittest.TestCase):
    setUp = vault.Serve.setUp
    command = vault.Serve.command
    free_port = staticmethod(vault.Serve.free_port)

    def test_reject_invalid_bounds_and_non_listener_modes(self):
        for args in (['--max-conn', '25'], ['--max-conn', '0'], ['--timeout', '9'], ['--timeout', '0'],
                     ['--max-conn', '1', '--max-conn', '2'], ['--timeout', '2', '--udp-target', 'PRIVATE']):
            self.command(*self.select, *args, error='invalid_arguments')
        self.command('--list-accounts', '--timeout', '1', error='invalid_arguments')

    def test_real_client_limit_handshake_expiry_and_readmission(self):
        cmd = [sys.executable, '-B', '-m', 'proxy_workbench', 'proxybroker', '--max-conn', '1',
               *self.args[1:], *self.select, '--timeout', '2', '--seconds', '4']
        with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              cwd=files.ROOT) as proc:
            proc.stdin.write((vault.PASSWORD + '\n').encode())
            proc.stdin.close()
            line = proc.stdout.readline()
            self.assertTrue(line.startswith(b'http://127.0.0.1:'))
            address = ('127.0.0.1', int(line.rsplit(b':', 1)[1]))
            with socket.create_connection(address, timeout=3) as first:
                start = time.monotonic()
                first.sendall(b'\x05\x01\x00')
                self.assertEqual(first.recv(2), b'\x05\x00')
                with socket.create_connection(address, timeout=2) as extra:
                    self.assertTrue(extra.recv(256).startswith(b'HTTP/1.1 503'))
                # Stay in the handshake through a real periodic readiness probe.
                self.assertEqual(first.recv(1), b'')
                self.assertGreater(time.monotonic() - start, 1.5)
            with socket.create_connection(address, timeout=2) as next_client:
                next_client.sendall(b'\x05\x01\x00')
                self.assertEqual(next_client.recv(2), b'\x05\x00')
            self.assertEqual(proc.wait(timeout=8), 0)
            self.assertEqual(proc.stderr.read(), b'')


class LeaseLimits(unittest.IsolatedAsyncioTestCase):
    setUp = leases.ScopedServe.setUp
    tearDown = leases.ScopedServe.tearDown
    add = leases.ScopedServe.add
    check = leases.ScopedServe.check
    connect = leases.ScopedServe.connect
    scope = leases.ScopedServe.scope
    marker = leases.ScopedServe.marker

    async def test_real_managed_connections_only_and_custom_admission_deadline(self):
        with self.scope() as mod:
            with self.assertRaisesRegex(proxybroker.BrokerError, 'unsupported_mode'):
                mod.Broker(max_conn=1)
            for broker in (mod.Broker(self.queue, max_conn=1, timeout=1),
                           proxybroker.Broker(self.queue, max_conn=1, timeout=1, app=self.app)):
                task = asyncio.create_task(broker.serve(port=self.port))
                lease = await asyncio.wait_for(self.queue.get(), 3)
                self.queue.task_done()
                try:
                    async with lease.connection() as (_, writer):
                        with self.assertRaisesRegex(proxybroker.BrokerError, 'connection_limit'):
                            async with lease.connection():
                                self.fail()
                        self.assertFalse(writer.is_closing())
                    now = asyncio.get_running_loop().time()
                    with patch.object(asyncio, 'timeout_at', wraps=asyncio.timeout_at) as timer:
                        async with lease.connection():
                            self.assertAlmostEqual(timer.call_args_list[0].args[0], now + 1, delta=.25)
                    self.assertEqual(self.listener.gateway.max_clients, 24)
                finally:
                    broker.stop()
                    self.assertEqual(await asyncio.wait_for(task, 3), 'stopped')
                await self.marker()
