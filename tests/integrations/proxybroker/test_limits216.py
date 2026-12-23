"""Broker 0.3.2 server policy through the owner API, CLI and live TCP listener."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
import errno
from io import StringIO
import select
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.gateway.rotation import broker_limits
from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from tests.proxies.own import test_broker_serve168 as vault, test_brokers207 as clients
from tests.integrations.proxybroker import test_livebroker215 as upstream
from tests.proxies.own import test_personal_gateway_limits as fixtures


LIMITS = dict(min_req_proxy=5, max_error_rate=.5, max_resp_time=8, max_tries=3,
              http_allowed_codes=[200, 301, 302])


class Owner(clients.Tunnel, unittest.TestCase):
    setUp = fixtures.ListenerLimits.setUp
    add = fixtures.ListenerLimits.add
    check = fixtures.ListenerLimits.check

    def start(self, **overrides):
        self.desk.handle('connect', dict(ids=[self.access], confirm=True, prefer_connect=True,
                                        broker_limits={**LIMITS, **overrides}))
        self.app = SimpleNamespace(personal=self.desk)
        self.port = self.desk.listener.port

    def serve_http(self, status):
        with self.upstream.accept()[0] as sock, sock.makefile('rb') as reader:
            sock.settimeout(4)
            for request in (b'CONNECT service.invalid:80 HTTP/1.1\r\n', b'GET /owned?q=1 HTTP/1.1\r\n'):
                self.assertEqual(reader.readline(), request)
                while (header := reader.readline()) != b'\r\n':
                    self.assertTrue(header)
                    if request.startswith(b'GET'):
                        self.assertNotIn(b'authorization', header.lower())
                if request.startswith(b'CONNECT'):
                    sock.sendall(b'HTTP/1.1 200 Connection established\r\n\r\n')
            sock.sendall(b'HTTP/1.1 %d Answer\r\nContent-Type: application/json\r\nContent-Length: 11\r\n'
                         b'Connection: close\r\n\r\n{"ok":true}' % status)

    @unittest.skipUnless(upstream.EXAMPLES, 'set PROXY_WORKBENCH_TEST_PROXYBROKER_032 to v0.3.2 examples')
    def test_upstream_server_all_options_unchanged(self):
        if __name__ != '__main__':
            return upstream.run_in_child(self, 'tests.integrations.proxybroker.test_limits216')
        self.start()
        script = self.home / 'proxy_server.py'
        original = upstream.example(script.name).decode()
        source = original.replace('8888  # by default', str(self.port))
        source = source[:source.index('    urls = [')] + (
            "    urls = ['http://service.invalid/owned?q=1']\n" + source[source.index('    proxy_url = '):])
        script.write_text(source)
        args = ['run', '--port', str(self.port), '--confirm-owner', str(script)]
        with (asyncio.Runner() as loop, ThreadPoolExecutor(max_workers=1) as pool,
              redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err):
            peer = pool.submit(self.serve_http, 200)
            self.assertEqual(proxybroker.main(args, app=self.app), 0, err.getvalue())
            peer.result(timeout=5)
            self.assertFalse(asyncio.all_tasks(loop.get_loop()))
        self.assertIn("Content: {'ok': True}", out.getvalue())
        self.assertEqual(self.desk.listener.info()['broker_quality'], dict(requests=1, errors=0, stopped=None))
        self.resolve.assert_awaited_once()

    def test_threshold_refuses_next_connection_without_replaying_bad_status(self):
        self.start(min_req_proxy=2)
        with ThreadPoolExecutor(max_workers=1) as pool:
            for status, stopped in [(404, None), (200, None), (403, 'error_rate')]:
                peer = pool.submit(self.serve_http, status)
                result = self.request(self.port)
                peer.result(timeout=5)
                if status != 200:
                    self.assertTrue(result.startswith(b'HTTP/1.1 502 '))
                    self.assertNotIn(b'{"ok"', result)
                else:
                    self.assertIn(b'{"ok":true}', result)
                state = self.desk.listener.info()
                self.assertEqual(state['broker_quality']['stopped'], stopped)
        self.assertIsNone(state['url'])
        self.assertEqual(state['broker_quality'], dict(requests=3, errors=2, stopped='error_rate'))
        with self.assertRaisesRegex(proxybroker.BrokerError, 'gateway_unavailable'):
            with proxybroker.local_proxybroker(app=self.app, port=self.port, confirm_owner=True):
                self.fail()
        with socket.create_connection(('127.0.0.1', self.port), timeout=3) as sock:
            try:
                sock.sendall(clients.REQUEST)
                self.assertEqual(sock.recv(1024), b'')
            except ConnectionError:
                pass
        self.assertEqual(self.resolve.await_count, 3)
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_transient_no_route_then_tcp_success_and_single_rejected_connect(self):
        self.start()
        connect = self.desk.listener.loop.sock_connect
        calls = []

        async def route(sock, address):
            calls.append(address)
            if len(calls) <= 2:
                raise OSError(errno.ENETUNREACH, 'no route')
            return await connect(sock, address)

        with (ThreadPoolExecutor(max_workers=1) as pool, patch.object(self.desk.listener.loop, 'sock_connect', route)):
            peer = pool.submit(self.peer, b'user:private-password', refuse=True)
            self.assertTrue(self.request(self.port).startswith(b'HTTP/1.1 502 '))
            peer.result(timeout=5)
        self.assertEqual(calls, [self.upstream.getsockname()] * 3)
        self.resolve.assert_awaited_once()
        self.assertFalse(select.select([self.upstream], [], [], 0)[0])

    def test_no_anonymity_inference_and_no_invalid_thresholds(self):
        for opts in (dict(max_error_rate=float('nan')), dict(min_req_proxy=True), dict(max_resp_time=0),
                     dict(http_allowed_codes=[True]), dict(max_tries=4), dict(http_allowed_codes=[]),
                     dict(http_allowed_codes=[200, 200]), dict(http_allowed_codes=[101]), dict(ignored=10)):
            with self.assertRaises(personal.PersonalError):
                self.start(**opts)
            self.assertIsNone(self.desk.listener)
        with self.assertRaisesRegex(proxybroker.BrokerError, 'invalid_filter'):
            proxybroker._serve_filter([('HTTP', 'High')], None, 1, prefer_connect=True)
        quality = broker_limits.Quality(broker_limits.Limits.parse(dict(min_req_proxy=2, max_resp_time=1)))
        quality.record(True, .8)
        quality.record(True, 1.3)
        self.assertEqual(quality.stopped, 'response_time')


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class Command(clients.Tunnel, unittest.TestCase):
    setUp = vault.Serve.setUp
    free_port = staticmethod(vault.Serve.free_port)
    command = vault.Serve.command

    def test_cli_real_client_and_argument_rejections(self):
        for opts in (['--max-error-rate', '-1'], ['--min-req-proxy', '0'],
                     ['--min-req-proxy', '1', '--min-req-proxy', '2'],
                     ['--http-allowed-codes', '400', '1000'], ['--max-tries', '2', '--udp-target', 'host']):
            self.command(*self.select, *opts, error='invalid_arguments')
        owner = self

        class Output(StringIO):
            def flush(self):
                if not self.closed and self.getvalue().strip():
                    owner.assertTrue(owner.request(owner.port).endswith(b'\r\n\r\nOK'))

        args = [*self.args, *self.select, '--port', str(self.port), '--prefer-connect', '--min-req-proxy', '5',
                '--max-error-rate', '.5', '--max-resp-time', '8', '--http-allowed-codes', '200', '301', '302',
                '--types', 'HTTPS', 'CONNECT:80', '--max-tries', '3', '--seconds', '1']
        with (ThreadPoolExecutor(max_workers=1) as pool,
              patch.object(personal_check, 'resolve_address', return_value='127.0.0.1') as resolve,
              patch.object(sys, 'stdin', StringIO(vault.PASSWORD + '\n')),
              redirect_stdout(Output()), redirect_stderr(StringIO()) as errors):
            peer = pool.submit(self.peer, b'test:local-test-secret')
            self.assertEqual(__main__.main(args), 0, errors.getvalue())
            peer.result(timeout=5)
            resolve.assert_awaited_once()


if __name__ == '__main__':
    unittest.main()
