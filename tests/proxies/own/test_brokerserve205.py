"""One real Desktop port, an unchanged server script and a loopback-only HTTP peer."""
import asyncio
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_limits import TARGET


SCRIPT = r"""import asyncio
import sys
from proxybroker.api import Broker

loop = asyncio.get_event_loop()
host, port = '127.0.0.1', int(sys.argv[1])
broker = Broker(loop=loop, timeout=8, max_conn=200, max_tries=3)
broker.serve(host, port, 10, types=['HTTP', 'HTTPS'], countries=['DE'],
             strict=False, prefer_connect=False, post=False, dnsbl=None,
             max_resp_time=0.125)

async def client():
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write(b'GET http://service.invalid/owned HTTP/1.1\r\n'
                     b'Host: service.invalid\r\nConnection: close\r\n\r\n')
        await writer.drain()
        head, body = (await reader.read()).split(b'\r\n\r\n', 1)
        assert head.startswith(b'HTTP/1.1 200 ') and b'Authorization' not in head
        assert body == bytes(range(256)) * 512
        print(len(body))
    finally:
        writer.close()
        await writer.wait_closed()

try:
    loop.run_until_complete(asyncio.wait_for(client(), 5))
finally:
    broker.stop()
"""


class DesktopScript(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.upstream = self.enterContext(socket.socket())
        self.upstream.bind(('127.0.0.1', 0))
        self.upstream.listen()
        self.upstream.settimeout(5)
        self.app = gui.App(self.home)
        self.addCleanup(self.app.close)
        self.desk = self.app.personal
        self.desk._factory = lambda: None
        entry = 'http://user:private-password@private.invalid:%d' % self.upstream.getsockname()[1]
        ticket = self.desk.handle('preview', dict(text=entry))['ticket']
        item, = self.desk.handle('import', dict(ticket=ticket, storage='session', provider='Local'))['items']
        ids = [item['id']]
        measurement = ('passed', 125, 'DE', 'passed', 12, None)
        with patch.object(personal_check, 'check_one', return_value=measurement):
            self.desk.handle('check', dict(ids=ids, target=TARGET))
            self.desk.worker.join(3)
        self.desk.handle('connect', dict(ids=ids, confirm=True))
        self.listener = self.desk.listener
        self.port = str(self.listener.port)
        self.script = self.home / 'legacy.py'
        self.args = ['run', '--port', self.port, '--confirm-owner']
        self.resolve = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))

    def peer(self):
        with self.upstream.accept()[0] as upstream:
            upstream.settimeout(5)
            with upstream.makefile('rb') as lines:
                self.assertEqual(lines.readline(), b'GET http://service.invalid/owned HTTP/1.1\r\n')
                headers = []
                while (line := lines.readline()) != b'\r\n':
                    self.assertTrue(line)
                    if line.lower().startswith(b'proxy-authorization:'):
                        headers.append(line.split(b':', 1)[1].strip())
            self.assertEqual(headers, [b'Basic ' + base64.b64encode(b'user:private-password')])
            upstream.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 131072\r\nConnection: close\r\n\r\n')
            upstream.sendall(bytes(range(256)) * 512)

    def launch(self, *args, error=None, standalone=False):
        argv, path = sys.argv, sys.path
        command = [*args, str(self.script), self.port]
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            if standalone:
                code = __main__.main(['proxybroker', *command])
            else:
                code = proxybroker.main(command, app=self.app)
        self.assertIs(sys.argv, argv)
        self.assertIs(sys.path, path)
        self.assertNotIn('proxybroker', sys.modules)
        self.assertTrue(self.listener.server.is_serving())
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            self.assertEqual(out.getvalue(), '')
        else:
            self.assertEqual(err.getvalue(), '')
        return out.getvalue()

    def test_owner_launch_authenticates_and_finishes_transfer_before_stop(self):
        self.script.write_text(SCRIPT, encoding='ascii')
        with asyncio.Runner() as runner, ThreadPoolExecutor(max_workers=1) as pool:
            peer = pool.submit(self.peer)
            self.assertEqual(self.launch(*self.args), '131072\n')
            peer.result(timeout=6)
            self.assertFalse(asyncio.all_tasks(runner.get_loop()))
            self.assertIs(asyncio.get_event_loop(), runner.get_loop())
        self.resolve.assert_awaited_once()
        self.assertEqual(self.script.read_text(), SCRIPT)
        self.assertIsNone(self.desk.handle('disconnect', {})['listener'])
        self.assertGreater(self.desk.handle('list', {})['items'][0]['traffic_bytes'], 131072)
        with self.assertRaises(OSError):
            socket.create_connection(('127.0.0.1', int(self.port)), timeout=1).close()

    def test_no_attach_by_number_no_ambiguous_source_and_no_unapproved_script(self):
        self.script.write_text("raise AssertionError('unexpected script')", encoding='ascii')
        self.launch(*self.args, standalone=True, error='app_required')
        self.launch(*self.args[:-1], error='invalid_arguments')
        self.launch(*self.args, '--port', self.port, error='invalid_arguments')
        self.launch(*self.args, '--file', 'other.json', error='invalid_arguments')
        self.launch(*self.args, '--input-file', '-', error='invalid_arguments')
        self.launch(*self.args, '--sort', 'speed', error='unsupported_mode')
        self.launch('run', '--port', str(self.upstream.getsockname()[1]), '--confirm-owner',
                    error='gateway_unavailable')
        self.desk._session.lock()
        self.launch(*self.args, error='gateway_unavailable')
        self.resolve.assert_not_awaited()

    def test_legacy_filters_fail_closed_and_implicit_cleanup_precedes_loop_shutdown(self):
        for option, error in [('max_resp_time=.124', 'account_filter_mismatch'),
                              ('max_resp_time=True', 'invalid_response_time'),
                              ('max_resp_time=float("nan")', 'invalid_response_time'),
                              ('prefer_connect=True', 'unsupported_mode'),
                              ('strict=True', 'unsupported_mode'), ('post=0', 'unsupported_mode'),
                              ('data=[]', 'unsupported_mode'), ('dnsbl=[]', 'unsupported_mode'),
                              ('backlog=5', 'unsupported_mode')]:
            with self.subTest(option=option):
                self.script.write_text(f'from proxybroker import Broker\nBroker().serve({option})\n')
                self.launch(*self.args, error=error)
        self.script.write_text('from proxybroker import Broker\nBroker().serve()\n')
        with ThreadPoolExecutor(max_workers=1) as pool:
            self.assertEqual(pool.submit(self.launch, *self.args).result(timeout=6), '')
        self.resolve.assert_not_awaited()

    def test_cli_response_time_validation_before_opening_any_vault(self):
        for value in ('0', '-1', 'nan', 'inf'):
            with redirect_stderr(StringIO()) as err:
                code = __main__.main(['proxybroker', 'serve', '--data', str(self.home),
                                      '--account', 'a', '--max-resp-time', value])
            self.assertEqual(code, 2)
            self.assertEqual(json.loads(err.getvalue()), {'error': 'invalid_response_time'})
