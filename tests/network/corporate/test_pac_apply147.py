"""A loopback CONNECT fixture terminates TLS itself. No traffic is forwarded."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import patch

from cryptography import x509

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac_status as corporate_pac_status
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import pem, private_key
from tests.network.corporate.test_corporate_chain import make_cert


URL = 'https://service.example/private-status'


class PACStatusTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.pac = self.home / 'secret.pac'

    def _plan(self, route, url=URL):
        script = f'function FindProxyForURL(url,host){{return "{route}";}}'.encode()
        self.pac.write_bytes(script)
        return ['pac-review', '--pac', str(self.pac), '--url', url,
                '--confirm-sha256', hashlib.sha256(script).hexdigest()]

    def _cli(self, args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(args)
        self.assertEqual(err.getvalue(), '')
        for marker in ('service.example', 'private-status', 'secret', '127.0.0.1', str(self.home)):
            self.assertNotIn(marker, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        return report

    def test_only_exact_confirmed_service_and_pinned_proxy_can_start_transport(self):
        upstream = ['--approved-proxy', 'http://127.0.0.1:8000']
        check = ['--check-status', '--confirm-owned-url', URL]
        route = 'PROXY 127.0.0.1:8000'
        plan = self._plan(route)
        with patch.object(corporate_pac_status, 'head') as head:
            self.assertEqual(self._cli(plan + upstream)['code'], 'approved_proxy')
            for args, code in (
                (plan + upstream + ['--check-status'], 'owned_url_confirmation_required'),
                (plan + upstream + check[:-1] + [URL + '/other'], 'owned_url_confirmation_required'),
                (plan[:-2] + upstream + check, 'pac_pin_required'),
                (plan[:-1] + ['0' * 64] + upstream + check, 'pac_pin_mismatch'),
                (plan + check, 'proxy_approval_required'),
                (plan + ['--approved-proxy', 'https://127.0.0.1:8000'] + check, 'proxy_not_approved'),
            ):
                self.assertEqual(self._cli(args)['code'], code)
            direct = self._plan('DIRECT')
            self.assertEqual(self._cli(direct + upstream + check)['code'], 'direct_not_allowed')
            for url in ('http://service.example/', 'https://127.0.0.1/', 'https://localhost/',
                        'https://service.example:444/', URL + '?secret=token', URL + '#secret',
                        URL + '/%2fother', 'https://secret@service.example/'):
                with self.subTest(url=url):
                    result = self._cli(self._plan(route, url) + upstream + check[:-1] + [url])
                    self.assertFalse(result['ok'])
                    self.assertFalse(result['applied'])
            for extras in (['--confirm-owned-url', URL], check + ['--confirm-owned-url', 'secret']):
                with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                    __main__.main(self._plan(route) + upstream + extras)
                self.assertEqual(exc.exception.code, 2)
                self.assertNotIn('secret', err.getvalue())
                self.assertNotIn(URL, err.getvalue())
            head.assert_not_called()

    async def _fixture(self, *, status=204, https_proxy=False, bad_name=False, bad_proxy=False, refuse=False):
        root = make_cert('Loopback CA')
        leaf = make_cert('test', root, is_ca=False, san=[
            x509.DNSName('wrong.example' if bad_name else 'service.example'),
            x509.IPAddress(ipaddress.ip_address('127.0.0.2' if bad_proxy else '127.0.0.1')),
        ])
        ca, chain = self.home / 'ca.pem', self.home / 'chain.pem'
        ca.write_bytes(pem(root))
        chain.write_bytes(pem(leaf) + private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain)
        seen = []

        async def handler(reader, writer):
            try:
                seen.append(await reader.readuntil(b'\r\n\r\n'))
                if refuse:
                    writer.write(b'HTTP/1.1 407 secret\r\nProxy-Authenticate: Basic\r\n\r\n')
                    return
                writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
                await writer.start_tls(context)
                seen.append(await reader.readuntil(b'\r\n\r\n'))
                writer.write(f'HTTP/1.1 {status} secret\r\nLocation: https://secret.example/\r\n'
                             'Set-Cookie: secret=value\r\nConnection: close\r\n\r\n'.encode())
                await writer.drain()
            except (OSError, asyncio.IncompleteReadError):
                pass
            finally:
                writer.close()

        server = await asyncio.start_server(handler, '127.0.0.1', 0, ssl=context if https_proxy else None)
        async with server:
            addr = f'127.0.0.1:{server.sockets[0].getsockname()[1]}'
            scheme, directive = ('https', 'HTTPS') if https_proxy else ('http', 'PROXY')
            args = self._plan(f'{directive} {addr}') + [
                '--approved-proxy', 'http://127.0.0.1:1', '--approved-proxy', f'{scheme}://{addr}',
                '--check-status', '--confirm-owned-url', URL]
            log = self.home / 'tls.log'
            with patch.dict(os.environ, SSL_CERT_FILE=str(ca), SSLKEYLOGFILE=str(log),
                            HTTPS_PROXY='http://secret.invalid', NO_PROXY='*'), self.assertNoLogs('httpcore', 'DEBUG'):
                report = await asyncio.to_thread(self._cli, args)
            self.assertFalse(log.exists())
        if bad_proxy:
            self.assertEqual(seen, [])
            return report
        self.assertEqual(len(seen), 1 if bad_name or refuse else 2)
        self.assertTrue(seen[0].startswith(b'CONNECT service.example:443 HTTP/1.1\r\n'))
        if len(seen) == 2:
            self.assertTrue(seen[1].startswith(b'HEAD /private-status HTTP/1.1\r\n'))
            self.assertIn(b'\r\nHost: service.example\r\n', seen[1])
        for request in seen:
            self.assertNotIn(b'authorization:', request.lower())
            self.assertNotIn(b'cookie:', request.lower())
        return report

    def test_http_and_https_connect_one_verified_head(self):
        for https_proxy in (False, True):
            with self.subTest(https_proxy=https_proxy):
                report = asyncio.run(self._fixture(https_proxy=https_proxy))
                self.assertEqual((report['code'], report['http_status']), ('status_ok', 204))
                self.assertTrue(report['ok'] and report['applied'])
                self.assertEqual(report['upstream_scheme'], 'https' if https_proxy else 'http')

    def test_redirect_and_service_error_are_not_followed_or_retried(self):
        for status in (302, 503):
            with self.subTest(status=status):
                report = asyncio.run(self._fixture(status=status))
                self.assertEqual((report['code'], report['http_status']), ('status_not_2xx', status))
                self.assertFalse(report['ok'])

    def test_wrong_certificates_and_proxy_auth_challenge_prevent_head(self):
        for options in (dict(bad_name=True), dict(https_proxy=True, bad_proxy=True), dict(refuse=True)):
            with self.subTest(options=options):
                report = asyncio.run(self._fixture(**options))
                self.assertEqual(report['code'], 'status_request_failed')
                self.assertFalse(report['ok'])
                self.assertNotIn('http_status', report)
