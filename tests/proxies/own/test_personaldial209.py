"""One private host on two families. Test traffic is confined to local sockets."""
import asyncio
from contextlib import closing
import errno
import ipaddress
import os
import socket
import ssl
import sys
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpcore
import httpx

from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.base import private_dial as personal_dial, secrets
from proxy_workbench.proxies.checks import engine as proxytool, reputation
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.support import web_support


class DualStack(unittest.TestCase):
    _serve = echo.ExitSampleTLSTests._serve

    def setUp(self):
        echo.ExitSampleTLSTests.setUp(self)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.trust = ssl.create_default_context(cafile=str(self.ca))
        self.enterContext(patch.object(proxytool, 'TLS', self.trust))
        self.upstream = self._serve([(200, b'ok'), (200, b'via-gateway')])
        self.server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        self.desk = self.server.app.personal
        self.desk._factory = lambda: None
        self.desk.schedule.background = False
        self.port = self.upstream.server_port
        proxy = f'http://fixture:synthetic-only@proxy.invalid:{self.port}'
        ticket = self.post('preview', text=proxy)['ticket']
        self.access = self.post('import', storage='session', ticket=ticket)['items'][0]['id']
        self.addresses = personal_dial.Pair('::1', '127.0.0.1')
        self.routes = []

    def post(self, action, **data):
        reply = self.server.client.post('/api/personal/' + action, json=data)
        self.assertEqual(reply.status_code, 200, reply.text[:120])
        self.assertNotIn('synthetic-only', reply.text)
        return reply.json()

    def check(self):
        self.post('check', ids=[self.access], target=echo.ECHO_URL)
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        return self.post('list')['items'][0]

    def intercept(self, first, second=None):
        self.pins = self.enterContext(patch.object(personal_check, 'resolve_address', return_value=self.addresses))
        # Keep HTTPcore's real error mapping and the private gateway's
        # numeric TCP dial. Only the initial router error is synthetic.
        original = asyncio.selector_events.BaseSelectorEventLoop.sock_connect

        async def route(loop, sock, address):
            if address[1] == self.port:
                self.routes.append(address[0])
                if address[0] == self.addresses.first:
                    raise first
                if second:
                    raise second
            return await original(loop, sock, address)

        self.enterContext(patch.object(asyncio.selector_events.BaseSelectorEventLoop, 'sock_connect', route))

    @unittest.skipUnless(sys.platform == 'linux' and os.environ.get('PWB_TEST_IPV4_LOOPBACK_ONLY') == '1',
                         'requires the disconnected guest with only IPv4 on loopback')
    def test_guest_without_an_ipv6_route(self):
        self.assertEqual(socket.if_nameindex(), [(1, 'lo')])
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as control:
            control.settimeout(1)
            with self.assertRaises(OSError) as exc:
                control.connect(('::1', self.port))
            self.assertTrue(personal_dial.unreachable(exc.exception, first=self.addresses.first), exc.exception)
        with patch.object(personal_check, 'resolve_address', return_value=self.addresses) as resolve:
            self.assertEqual(self.check()['status'], 'passed')
            info = self.post('connect', ids=[self.access], confirm=True)['listener']
            with httpx.Client(proxy=info['url'], verify=self.trust, timeout=4, trust_env=False) as client:
                self.assertEqual(client.get(echo.ECHO_URL).content, b'via-gateway')
            self.post('disconnect')
            self.assertEqual(resolve.await_count, 2)
        self.assertEqual([url for url, _ in self.upstream.requests], ['/ip', '/ip'])
        self.assertEqual(len(self.upstream.tunnels), 2)

    @unittest.skipUnless(os.name == 'posix' and socket.has_ipv6, 'requires a dual-stack selector loop')
    def test_check_and_gateway_keep_one_login_and_one_https_request_each(self):
        self.intercept(OSError(errno.ENETUNREACH, 'fixture'))
        self.assertEqual(self.check()['status'], 'passed')
        info = self.post('connect', ids=[self.access], confirm=True)['listener']
        with httpx.Client(proxy=info['url'], verify=self.trust, timeout=4, trust_env=False) as client:
            response = client.get(echo.ECHO_URL)
        self.assertEqual(response.content, b'via-gateway')
        self.post('disconnect')
        self.assertEqual(self.routes, ['::1', '127.0.0.1'] * 2)
        self.assertEqual(self.pins.await_count, 2)
        self.assertEqual([x for x, _ in self.upstream.tunnels], ['echo.example.test:443'] * 2)
        self.assertEqual(len(self.upstream.requests), 2)
        for _, headers in self.upstream.requests:
            self.assertNotIn('Proxy-Authorization', headers)
            self.assertNotIn('Authorization', headers)

    @unittest.skipUnless(os.name == 'posix' and socket.has_ipv6, 'requires a dual-stack selector loop')
    def test_refused_first_dial_never_changes_address(self):
        self.intercept(ConnectionRefusedError(errno.ECONNREFUSED, 'fixture'))
        row = self.check()
        self.assertEqual((row['status'], row['history']['failure_streak']), ('failed', 1))
        self.assertEqual(self.routes, ['::1'])
        self.assertFalse(self.upstream.requests)

    @unittest.skipUnless(os.name == 'posix' and socket.has_ipv6, 'requires a dual-stack selector loop')
    def test_lost_route_then_refusal_does_not_quarantine_the_account(self):
        self.intercept(OSError(errno.ENETUNREACH, 'fixture'), ConnectionRefusedError(errno.ECONNREFUSED, 'fixture'))
        row = self.check()
        self.assertEqual(self.routes, ['::1', '127.0.0.1'])
        self.assertEqual(row['history']['failure_streak'], 0)
        self.assertFalse(row['history']['quarantined'])

    def test_resolver_checks_all_answers_and_respects_the_numeric_denylist(self):
        end = secrets.Endpoint('https', 'proxy.invalid', 8443)
        primary, alternate = '2600:abcd::1', '45.67.89.101'
        records = [(0, 0, 0, '', (value, 8443)) for value in (primary, primary, alternate)]

        async def run():
            with patch.object(asyncio.get_running_loop(), 'getaddrinfo', return_value=records):
                self.assertEqual(await personal_check.resolve_address(end), primary)
                pair = await personal_check.resolve_address(end, dual=True)
                self.assertEqual(pair, personal_dial.Pair(primary, alternate))
                records.append((0, 0, 0, '', ('127.0.0.1', 8443)))
                with self.assertRaises(ValueError):
                    await personal_check.resolve_address(end, dual=True)
                return pair

        pair = asyncio.run(run())
        def block(address):
            return reputation.Denylist(networks=[ipaddress.ip_network(address)])
        self.assertIsNone(personal_dial.select(end, pair, block(primary), Mock()))
        self.assertEqual(personal_dial.select(end, pair, block(alternate), Mock()), primary)

    def test_no_assumption_about_resource_errors_if_ipv6_exists(self):
        failed = OSError(errno.EADDRNOTAVAIL, 'fixture')
        self.assertFalse(personal_dial.unreachable(failed))
        with patch.object(personal_dial, '_no_ipv6_address', return_value=False):
            self.assertFalse(personal_dial.unreachable(failed, first='2600:abcd::1'))
        with patch.object(personal_dial, '_no_ipv6_address', return_value=True):
            self.assertFalse(personal_dial.unreachable(failed, first='45.67.89.101'))
            self.assertTrue(personal_dial.unreachable(failed, first='2600:abcd::1'))

    def test_single_budget_windows_errors_and_cancellation(self):
        async def run():
            pair = personal_dial.Pair('45.67.89.101', '2600:abcd::1')
            denied = (TimeoutError(), ConnectionResetError(), ssl.SSLError(),
                      OSError(errno.ENETDOWN, 'fixture'), OSError(errno.EMFILE, 'fixture'))
            for error in denied:
                self.assertFalse(personal_dial.unreachable(error))
            check = Mock()
            route = personal_dial.Route(pair, check)
            base = AsyncMock()
            base.connect_tcp.side_effect = [OSError(10047, 'family'), 'second']
            self.assertEqual(await route.connect_tcp(base, 8443, timeout=5.0), 'second')
            self.assertEqual(route.address, pair.other)
            self.assertLessEqual(base.connect_tcp.await_args.kwargs['timeout'], 5.0)
            check.assert_called_once_with()
            route = personal_dial.Route(pair, Mock(side_effect=asyncio.CancelledError))
            base = AsyncMock()
            wrapped = httpcore.ConnectError('route')
            wrapped.__cause__ = OSError(errno.EHOSTUNREACH, 'fixture')
            base.connect_tcp.side_effect = wrapped
            with self.assertRaises(asyncio.CancelledError):
                await route.connect_tcp(base, 8443)
            base.connect_tcp.assert_awaited_once()

        asyncio.run(run())
