"""One private IPv4/IPv6 run through TLS inside loopback proxy tunnels."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import ipaddress
import json
import signal
import ssl
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.sites import ipv6_pair
from proxy_workbench.proxies.own import desk as personal, check as personal_check, check_ipv6 as personal_check_ipv6
from proxy_workbench.base import secrets
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.proxies.own.test_ipv6_host188 import URL, IP


V4 = '5.9.1.10'


class FamilyPair(unittest.TestCase):
    _serve = echo.ExitSampleTLSTests._serve

    def setUp(self):
        echo.ExitSampleTLSTests.setUp(self)
        self.sni = []
        self.tls.set_servername_callback(lambda sock, host, context: self.sni.append(host))
        self.enterContext(patch.object(personal_check.engine, 'TLS', ssl.create_default_context(cafile=self.ca)))
        self.lookup = self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.input = self.home / 'my-proxies'
        self.input.write_text('http://hidden-login:hidden-password@proxy.invalid:8041\n')
        self.sessions = set(secrets._SESSIONS)

    def cli(self, expected, *, url=URL, v4=V4, v6=IP, confirm=None, trust=True, extra=()):
        args = ['ipv6-pair', '--input', str(self.input), '--data', str(self.home),
                '--target', url, '--ipv4', v4, '--ipv6', v6, *extra]
        if trust:
            args.append('--trust-proxies')
        if confirm is None:
            confirm = [url, v4, v6]
        if confirm:
            args.extend(['--confirm-owned', *confirm])
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(args)
        result = out.getvalue() + err.getvalue()
        self.assertEqual(code, expected, result)
        self.assertFalse((out if code == 2 else err).getvalue())
        for marker in ('hidden-', 'proxy.invalid', 'echo.example.test', V4, IP, str(self.home), 'private-body'):
            self.assertNotIn(marker, result)
        self.assertEqual(set(secrets._SESSIONS), self.sessions)
        self.assertFalse((self.home / personal.PRIVATE_DB).exists())
        return json.loads(result)

    def access(self, server, rows=1):
        self.input.write_text(''.join(f'http://hidden-{i}:hidden-password@proxy.invalid:{server.server_port}\n'
                                      for i in range(rows)))

    def test_authenticated_pair_over_distinct_tunnels(self):
        server = self._serve([(200, b'private-body')] * 4)
        self.access(server, rows=2)
        report = self.cli(0)
        self.assertEqual(report['counts'], dict(both_passed=2))
        self.assertEqual(report['limits']['requests'], 4)
        self.assertEqual(self.lookup.await_count, 2)
        self.assertEqual(self.sni, ['echo.example.test'] * 4)
        self.assertEqual([path for path, _ in server.tunnels], [f'{V4}:8443', f'[{IP}]:8443'] * 2)
        auth = []
        for path, headers in server.tunnels:
            self.assertEqual(path, headers['Host'])
            auth.append(headers['Proxy-Authorization'])
        self.assertEqual(auth[0], auth[1])
        self.assertEqual(auth[2], auth[3])
        self.assertNotEqual(auth[0], auth[2])
        for path, headers in server.requests:
            self.assertEqual((path, headers['Host']), ('/ip', 'echo.example.test:8443'))
            self.assertEqual(headers['Accept-Encoding'], 'identity')
            self.assertNotIn('Proxy-Authorization', headers)
            self.assertNotIn('Authorization', headers)
        for row in report['rows']:
            for key in ('ipv4', 'ipv6'):
                self.assertIsNone(row[key]['exit_family'])
                self.assertEqual(row[key]['body_bytes'], len(b'private-body'))

    def test_independent_site_failure_and_oversize_response(self):
        server = self._serve([(200, b'ok'), (302, b''), (200, b'x' * (ipv6_pair.BODY_BYTES + 1)), (200, b'ok')])
        self.access(server)
        row, = self.cli(1)['rows']
        self.assertEqual(row['verdict'], 'ipv6_failed')
        self.assertEqual(row['ipv6']['result'], 'site_failure')
        row, = self.cli(3)['rows']
        self.assertEqual(row['verdict'], 'uncertain')
        self.assertEqual(row['ipv4']['result'], 'inconclusive')
        self.assertEqual(row['ipv6']['result'], 'passed')
        self.assertEqual(len(server.tunnels), 4)

    def test_no_direct_fallback_on_certificate_failure(self):
        server = self._serve([])
        self.access(server)
        self.assertEqual(self.cli(3, url='https://wrong.example.test/ip')['counts'], dict(uncertain=1))
        self.assertEqual(self.sni, ['wrong.example.test'] * 2)
        self.assertEqual([path for path, _ in server.tunnels], [f'{V4}:443', f'[{IP}]:443'])
        self.assertFalse(server.requests)

    def test_refuse_without_complete_consent_and_valid_selection(self):
        for kwargs in (dict(trust=False), dict(confirm=[]), dict(confirm=[URL, V4, IP + 'a']),
                       dict(confirm=[URL, '5.9.1.11', IP]), dict(confirm=[URL + '2', V4, IP]),
                       dict(v4='127.0.0.1'), dict(v4='10.1.1.1'), dict(v4='203.0.113.1'), dict(v4=IP),
                       dict(v6=V4), dict(v6='::ffff:' + V4), dict(v6='::1'), dict(v6=IP + '%1'),
                       dict(url='http://echo.example.test/ip'), dict(url='https://127.0.0.1/'),
                       dict(url=URL + '?secret'), dict(url=URL + '/../other'), dict(extra=['--insecure'])):
            with self.subTest(kwargs=kwargs):
                self.cli(2, **kwargs)
        self.input.write_text(self.input.read_text() * 2)
        self.cli(2)
        self.input.write_text(''.join(f'proxy.invalid:{i + 8000}\n' for i in range(ipv6_pair.MAX_ROWS + 1)))
        self.assertEqual(self.cli(2)['error'], 'too_many_accesses')
        self.lookup.assert_not_called()

    def test_denylist_and_service_pause(self):
        server = self._serve([(429, b'')])
        self.access(server, rows=2)
        deny = self.home / 'denylist.txt'
        deny.write_text(f'http://proxy.invalid:{server.server_port}\n')
        self.assertEqual(self.cli(3)['rows'][0]['ipv4']['status'], 'local_denied')
        self.lookup.assert_not_called()
        deny.write_text('127.0.0.1\n')
        self.assertEqual(self.cli(3)['rows'][1]['ipv6']['status'], 'local_denied')
        self.assertFalse(server.tunnels)
        deny.write_text('')
        report = self.cli(3)
        self.assertEqual(report['stop_reason'], 'RATE_LIMITED')
        self.assertEqual(report['counts'], dict(only_ipv4_checked=1, no_checks=1))
        self.assertEqual(len(server.tunnels), 1)

    def test_deadline_keeps_finished_result_and_closes_sibling(self):
        server = self._serve([(200, b'ok')])
        self.access(server, rows=2)
        check = personal_check.check_one
        closed = []

        async def hold(store, access, endpoint, config, limiter, rules):
            if 'ipv6_pin' in config['targets'][0]:
                limiter.dispatched()
                try:
                    await asyncio.Event().wait()
                finally:
                    closed.append(True)
            return await check(store, access, endpoint, config, limiter, rules)

        with patch.object(ipv6_pair, 'DEADLINE', 0.6), patch.object(personal_check, 'check_one', hold):
            report = self.cli(3)
        self.assertEqual(report['stop_reason'], 'deadline')
        first, second = report['rows']
        self.assertEqual(first['ipv4']['result'], 'passed')
        self.assertEqual(first['ipv6']['status'], 'interrupted')
        self.assertEqual(second['verdict'], 'no_checks')
        self.assertEqual(closed, [True])

    def test_ctrl_c_keeps_completed_side_and_cancels_the_pair(self):
        self.input.write_text('proxy.invalid:8041\nproxy.invalid:8042\n')
        previous = signal.getsignal(signal.SIGINT)
        self.addCleanup(signal.signal, signal.SIGINT, previous)
        signal.signal(signal.SIGINT, signal.default_int_handler)
        attempts = []

        async def hold(store, access, endpoint, config, limiter, rules):
            limiter.dispatched()
            attempts.append(endpoint.port)
            if 'ipv6_pin' in config['targets'][0]:
                # Invoke the asyncio runner's installed Ctrl+C handler locally.
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
                await asyncio.sleep(1)
            return 'passed', 3, None, 'passed', 2, None

        with patch.object(personal_check, 'check_one', hold):
            report = self.cli(130)
        self.assertEqual(attempts, [8041, 8041])
        self.assertEqual(report['stop_reason'], 'interrupted')
        self.assertEqual(report['rows'][0]['ipv4']['result'], 'passed')
        self.assertEqual(report['rows'][0]['ipv6']['status'], 'interrupted')
        self.assertEqual(report['rows'][1]['verdict'], 'no_checks')

    def test_socks5h_uses_numeric_addresses_even_with_remote_dns(self):
        configs = ipv6_pair._configs(ipv6_pair._parser().parse_args([
            '--input', str(self.input), '--data', str(self.home), '--target', URL, '--ipv4', V4, '--ipv6', IP,
            '--trust-proxies', '--confirm-owned', URL, V4, IP]))
        requests = []

        async def serve(reader, writer):
            try:
                hello = await reader.readexactly(3)
                writer.write(b'\x05\x00')
                start = await reader.readexactly(4)
                address = await reader.readexactly(6 if start[3] == 1 else 18)
                writer.write(b'\x05\x00\x00\x01' + bytes(6))
                await writer.drain()
                await writer.start_tls(self.tls)
                message = await reader.readuntil(b'\r\n\r\n')
                requests.append((hello, start + address, message))
                writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok')
                await writer.drain()
            finally:
                writer.close()

        async def run():
            async with await asyncio.start_server(serve, '127.0.0.1', 0) as server:
                port = server.sockets[0].getsockname()[1]
                endpoint = personal.parse_entry(f'socks5h://proxy.invalid:{port}').endpoint
                for config in configs:
                    async with personal_check.private_client(endpoint, '127.0.0.1', None, config) as client:
                        self.assertEqual((await client.get(URL)).text, 'ok')

        asyncio.run(run())
        self.assertEqual(self.sni, ['echo.example.test'] * 2)
        for (hello, tunnel, message), kind, address in zip(requests, (1, 4), (V4, IP), strict=True):
            self.assertEqual(hello, b'\x05\x01\x00')
            self.assertEqual(tunnel, bytes([5, 1, 0, kind]) + ipaddress.ip_address(address).packed
                             + (8443).to_bytes(2, 'big'))
            self.assertIn(b'\r\nHost: echo.example.test:8443\r\n', message)

    def test_raw_response_limit_counts_headers_even_for_small_bodies(self):
        server = self._serve([(200, b'ok')] * 2)
        self.access(server)
        with patch.object(personal_check_ipv6, 'PAIR_RESPONSE_BYTES', 32):
            report = self.cli(3)
        self.assertEqual(report['counts'], dict(uncertain=1))
        self.assertEqual(len(server.requests), 2)
