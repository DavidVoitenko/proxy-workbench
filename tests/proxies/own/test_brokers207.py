"""One checked synthetic account, real TCP sockets and no external connections."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import select
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.proxies.own import test_broker_serve168 as vault, test_personal_gateway_limits as private


REQUEST = (b'GET http://service.invalid/owned?q=1 HTTP/1.1\r\nHost: service.invalid\r\n'
           b'Proxy-Authorization: Basic bG9jYWw6dGVzdA==\r\n\r\n')
SCRIPT = f"""import asyncio, socket, sys
from proxybroker.api import Broker
broker = Broker(loop=asyncio.get_event_loop(), max_tries=1)
host, port = '127.0.0.1', int(sys.argv[1])
broker.serve(host, port, 10, types=['HTTP'], backlog=5, prefer_connect=True, max_tries=1)
try:
    with socket.create_connection((host, port), timeout=4) as client:
        client.sendall({REQUEST!r})
        with client.makefile('rb') as response:
            print(response.read().split(b'\\r\\n\\r\\n')[1].decode())
finally:
    broker.stop()
"""


class Tunnel:
    def peer(self, login, *, refuse=False):
        with self.upstream.accept()[0] as upstream:
            upstream.settimeout(4)
            with upstream.makefile('rb') as reader:
                self.assertEqual(reader.readline(), b'CONNECT service.invalid:80 HTTP/1.1\r\n')
                self.assertEqual(reader.readline(), b'Host: service.invalid:80\r\n')
                self.assertEqual(reader.readline(), b'Proxy-Authorization: Basic ' + base64.b64encode(login) + b'\r\n')
                self.assertEqual(reader.readline(), b'\r\n')
                if refuse:
                    upstream.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n')
                    self.assertEqual(reader.read(), b'')
                    return
                upstream.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
                self.assertEqual(reader.readline(), b'GET /owned?q=1 HTTP/1.1\r\n')
                self.assertEqual(reader.readline(), b'Host: service.invalid\r\n')
                self.assertEqual(reader.readline(), b'Connection: close\r\n')
                self.assertEqual(reader.readline(), b'\r\n')
                upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nOK')

    def request(self, port, request=REQUEST):
        with socket.create_connection(('127.0.0.1', port), timeout=4) as client:
            client.sendall(request)
            with client.makefile('rb') as reader:
                return reader.read()


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class Command(Tunnel, unittest.TestCase):
    setUp = vault.Serve.setUp
    free_port = staticmethod(vault.Serve.free_port)
    command = vault.Serve.command

    def test_cli_passes_backlog_to_socket_and_credentials_only_to_proxy(self):
        owner = self
        backlogs = []
        create = asyncio.BaseEventLoop.create_server

        async def record(loop, *args, **kwargs):
            backlogs.append(kwargs.get('backlog'))
            return await create(loop, *args, **kwargs)

        class Output(StringIO):
            def flush(self):
                if self.getvalue().strip() and not self.closed:
                    owner.assertEqual(self.getvalue(), f'http://127.0.0.1:{owner.port}\n')
                    owner.assertTrue(owner.request(owner.port).endswith(b'\r\n\r\nOK'))

        args = ['proxybroker', '--max-tries', '1', *self.args[1:], *self.select,
                '--port', str(self.port), '--backlog', '5', '--prefer-connect', '--seconds', '1']
        with (ThreadPoolExecutor(max_workers=1) as pool, patch.object(asyncio.BaseEventLoop, 'create_server', record),
              patch.object(personal_check, 'resolve_address', return_value='127.0.0.1') as resolve,
              patch.object(sys, 'stdin', StringIO(vault.PASSWORD + '\n')),
              redirect_stdout(Output()), redirect_stderr(StringIO()) as errors):
            peer = pool.submit(self.peer, b'test:local-test-secret')
            self.assertEqual(__main__.main(args), 0, errors.getvalue())
            peer.result(timeout=5)
            self.assertEqual(errors.getvalue(), '')
            resolve.assert_awaited_once()
        self.assertEqual(backlogs, [5])
        with self.assertRaises(OSError):
            self.request(self.port)

    def test_unsupported_values_duplicates_and_incompatible_modes(self):
        for opts in (['--max-tries', '4'], ['--max-tries', '1', '--max-tries', '1'],
                     ['--backlog', '0'], ['--backlog', '101'], ['--backlog', '5', '--backlog', '4'],
                     ['--prefer-connect', '--prefer-connect'], ['--prefer-connect', '--pac', 'PRIVATE'],
                     ['--backlog', '1', '--udp-target', 'PRIVATE'], ['--prefer-connect', '--verify-ssl']):
            with self.subTest(opts=opts):
                self.command(*self.select, *opts, error='invalid_arguments')
        self.command('--list-accounts', '--backlog', '1', error='invalid_arguments')
        self.command('--list-accounts', '--prefer-connect', error='invalid_arguments')
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])


class Owner(Tunnel, unittest.TestCase):
    setUp = private.ListenerLimits.setUp
    add = private.ListenerLimits.add
    check = private.ListenerLimits.check

    def launch(self):
        self.desk.handle('connect', dict(ids=[self.access], confirm=True, backlog=5, prefer_connect=True))
        self.app = SimpleNamespace(personal=self.desk)
        self.port = self.desk.listener.port

    def test_script_and_direct_import_require_owner_settings(self):
        self.launch()
        script = self.home / 'legacy.py'
        script.write_text(SCRIPT, encoding='ascii')
        args = ['run', '--port', str(self.port), '--confirm-owner', str(script), str(self.port)]
        with (asyncio.Runner() as runner, ThreadPoolExecutor(max_workers=1) as pool,
              redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors):
            peer = pool.submit(self.peer, b'user:private-password')
            self.assertEqual(proxybroker.main(args, app=self.app), 0, errors.getvalue())
            peer.result(timeout=5)
            self.assertEqual(output.getvalue(), 'OK\n')
            self.assertEqual(errors.getvalue(), '')
            self.assertFalse(asyncio.all_tasks(runner.get_loop()))
        self.assertEqual(script.read_text(), SCRIPT)
        self.assertNotIn('proxybroker', sys.modules)

        async def check():
            queue = asyncio.Queue()
            broker = proxybroker.Broker(queue, app=self.app, max_tries=1)
            for opts in (dict(backlog=True), dict(backlog=4), dict(prefer_connect=False),
                         dict(prefer_connect=1), dict(max_tries=True), dict(max_tries=2)):
                with self.assertRaisesRegex(proxybroker.BrokerError, '^unsupported_mode$'):
                    await broker.serve(port=self.port, **opts)
                self.assertIsNone(queue.get_nowait())
                queue.task_done()
            task = asyncio.create_task(broker.serve(port=self.port, backlog=5, prefer_connect=True))
            lease = await asyncio.wait_for(queue.get(), 4)
            queue.task_done()
            self.assertEqual(lease.port, self.port)
            lease.close()
            self.assertEqual(await asyncio.wait_for(task, 4), 'stopped')
            self.assertIsNone(queue.get_nowait())
            queue.task_done()

        asyncio.run(check())
        self.assertTrue(self.desk.listener.server.is_serving())
        exchange, = self.desk.listener.gateway._traffic.snapshot()['recent']
        self.assertEqual((exchange['kind'], exchange['outcome']), ('forward', 'ok'))
        self.resolve.assert_awaited_once()

    def test_invalid_host_never_dials_and_connect_refusal_never_retries(self):
        self.launch()
        for header in (b'', b'Host: other.invalid\r\n', b'Host: service.invalid\r\n' * 2):
            request = REQUEST.replace(b'Host: service.invalid\r\n', header)
            self.assertTrue(self.request(self.port, request).startswith(b'HTTP/1.1 400 '))
        self.resolve.assert_not_awaited()
        with ThreadPoolExecutor(max_workers=1) as pool:
            peer = pool.submit(self.peer, b'user:private-password', refuse=True)
            self.assertTrue(self.request(self.port).startswith(b'HTTP/1.1 502 '))
            peer.result(timeout=5)
        self.resolve.assert_awaited_once()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_invalid_owner_settings_fail_before_opening_a_listener(self):
        for opts in (dict(backlog=False), dict(backlog=0), dict(backlog=101), dict(prefer_connect=1)):
            with self.assertRaises(personal.PersonalError) as error:
                self.desk.handle('connect', dict(ids=[self.access], confirm=True, **opts))
            self.assertEqual(error.exception.code, 'invalid_request')
            self.assertIsNone(self.desk.listener)
