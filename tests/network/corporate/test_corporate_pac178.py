"""Public pac-review commands with synthetic DNS, HTTPS and status transports."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import socket
import ssl
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.network.corporate import pac as corporate_pac, pac_status as corporate_pac_status
from tests.support.offline_guard import offline_network


SOURCE = 'https://pac.corp.example/private/company.pac'
SERVICE = 'https://service.example/ready'
PROXY = 'http://proxy.corp.example:8080'
PAC = (b'\xef\xbb\xbffunction FindProxyForURL(url,host){\r\n'
       b' if (host === "intranet") return "DIRECT";\r\n'
       b' return "PROXY proxy.corp.example:8080";\r\n}')
PIN = hashlib.sha256(PAC).hexdigest()
SOURCE_ARGS = ['--pac-url', SOURCE, '--confirm-pac-url', SOURCE]
CHECK = ['--check-status', '--confirm-owned-url', SERVICE]


def answer(address):
    if ':' in address:
        return socket.AF_INET6, socket.SOCK_STREAM, 6, '', (address, 443, 0, 0)
    return socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443)


class RemotePAC(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.dns = self.enterContext(patch('socket.getaddrinfo', return_value=[answer('8.8.8.8')]))
        self.transport = self.enterContext(patch.object(httpx, 'AsyncHTTPTransport'))
        self.get = AsyncMock()
        self.transport.return_value.__aenter__.return_value.handle_async_request = self.get
        self.head = self.enterContext(patch.object(corporate_pac_status, 'head', return_value=204))
        self.target = ['--url', SERVICE, '--approved-proxy', PROXY]
        self.remote = [*SOURCE_ARGS, '--confirm-sha256', PIN]
        self.respond()

    def respond(self, raw=PAC, status=200, **headers):
        self.get.return_value = httpx.Response(status, headers=headers, stream=httpx.ByteStream(raw))

    def cli(self, args, expected):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            rc = __main__.main(['pac-review', *args])
        self.assertEqual(err.getvalue(), '')
        for marker in ('corp.example', 'service.example', 'private', 'secret', '8.8.8.8', 'FindProxyForURL'):
            self.assertNotIn(marker, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report['code'], expected)
        self.assertEqual(rc, 0 if report['ok'] else 1)
        return report

    def test_explicit_download_uses_one_pinned_get_and_no_target_request(self):
        result = self.cli(self.remote + self.target, 'approved_proxy')
        self.assertEqual(result['pac_sha256'], PIN)
        self.assertTrue(result['proxy_redacted'])
        self.dns.assert_called_once()
        self.assertEqual(self.dns.call_args.args[:2], ('pac.corp.example.', 443))
        self.transport.assert_called_once()
        options = self.transport.call_args.kwargs
        self.assertTrue(options['verify'].check_hostname)
        self.assertEqual(options['verify'].verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual((options['trust_env'], options['retries']), (False, 0))
        self.get.assert_awaited_once()
        request, = self.get.await_args.args
        self.assertEqual((request.method, str(request.url)), ('GET', 'https://8.8.8.8/private/company.pac'))
        self.assertEqual(request.extensions['sni_hostname'], 'pac.corp.example')
        self.assertEqual(request.headers['host'], 'pac.corp.example')
        self.assertEqual(set(request.headers), {'host', 'connection', 'cache-control', 'accept-encoding'})
        self.head.assert_not_called()

    def test_invalid_inputs_stop_before_dns(self):
        for args, code in (
            (self.remote[:2] + self.remote[4:], 'pac_url_confirmation_required'),
            (self.remote[:3] + [SOURCE + 'x'] + self.remote[4:], 'pac_url_confirmation_required'),
            (SOURCE_ARGS, 'pac_pin_required'),
            (SOURCE_ARGS + ['--confirm-sha256', 'bad'], 'pac_pin_required'),
            (self.remote + ['--check-status'], 'owned_url_confirmation_required'),
            (self.remote + CHECK[:-1] + [SERVICE + 'x'], 'owned_url_confirmation_required'),
        ):
            self.cli(args + self.target, code)
        for url in ('http://pac.example/p', 'https://localhost/p', 'https://metadata.goog/p',
                    'https://pac.local/p', 'https://127.0.0.1/p', 'https://[::1]/p', 'https://8.8.8.8/p',
                    'https://u:secret@pac.example/p', 'https://pac.example:443/p', SOURCE + '?token=secret',
                    SOURCE + '#secret', SOURCE + '/..', SOURCE + '/%2f', SOURCE + '//x', SOURCE + '\n'):
            self.cli(['--pac-url', url, '--confirm-pac-url', url, *self.remote[4:], *self.target], 'invalid_pac_url')
        for args in (self.remote + ['--pac', '/private/file'], self.remote + SOURCE_ARGS,
                     ['--pac', '/private/file', '--confirm-pac-url', SOURCE]):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as exc:
                __main__.main(['pac-review', *args, *self.target])
            self.assertEqual(exc.exception.code, 2)
            self.assertNotIn('private', err.getvalue())
        self.dns.assert_not_called()
        self.transport.assert_not_called()

    def test_any_unsafe_dns_answer_blocks_connection(self):
        for bad in ('127.0.0.1', '10.0.0.1', '169.254.169.254', '147.75.207.207', '::1', '::ffff:127.0.0.1'):
            self.dns.return_value = [answer('8.8.8.8'), answer(bad)]
            self.cli(self.remote + self.target + CHECK, 'pac_destination_refused')
        self.transport.assert_not_called()
        self.head.assert_not_called()

    def test_update_requires_fresh_pin_before_parsing_or_contacting_service(self):
        args = self.remote + self.target + CHECK
        self.cli(args, 'status_ok')
        self.head.assert_called_once_with(SERVICE, PROXY)
        self.head.reset_mock()
        updated = PAC.replace(b'\r\n', b'\n')
        self.respond(updated)
        with patch.object(corporate_pac, '_tokenize', side_effect=AssertionError):
            result = self.cli(args, 'pac_pin_mismatch')
        self.assertEqual(result['pac_sha256'], hashlib.sha256(updated).hexdigest())
        self.respond()
        self.cli(self.remote + self.target[:-1] + ['http://proxy.corp.example:8081'] + CHECK, 'proxy_not_approved')
        unsafe = b'function FindProxyForURL(u,h){ if(dnsResolve(h)) return "DIRECT"; }'
        self.respond(unsafe)
        self.cli(SOURCE_ARGS + ['--confirm-sha256', hashlib.sha256(unsafe).hexdigest()] +
                 self.target + CHECK, 'unsupported_function')
        self.head.assert_not_called()
        self.assertEqual(self.get.await_count, 4)

    def test_refused_or_incomplete_responses_never_retry_or_follow(self):
        for raw, status, headers, code in (
            (PAC, 302, {'Location': 'https://secret.example/'}, 'pac_download_refused'),
            (PAC, 206, {}, 'pac_download_refused'),
            (PAC, 200, {'Content-Range': 'bytes 1-3/17'}, 'pac_download_refused'),
            (PAC, 200, {'Content-Encoding': 'gzip'}, 'pac_download_refused'),
            (PAC, 200, {'Content-Length': '1'}, 'pac_download_refused'),
            (PAC, 200, {'Content-Length': '65537'}, 'pac_too_large'),
            (b'x' * 65537, 200, {}, 'pac_too_large'),
            (b'', 200, {}, 'pac_empty'),
        ):
            self.respond(raw, status, **headers)
            self.get.reset_mock()
            self.cli(self.remote + self.target + CHECK, code)
            self.get.assert_awaited_once()
            self.assertTrue(self.get.return_value.is_closed)
        self.get.side_effect = httpx.ConnectError('secret')
        self.cli(self.remote + self.target + CHECK, 'pac_download_failed')
        self.head.assert_not_called()

    def test_one_snapshot_for_batch_and_local_previous_file(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        urls, previous = root / 'urls', root / 'old'
        urls.write_text(SERVICE + '\nhttps://intranet/', encoding='utf-8')
        previous.write_bytes(b'function FindProxyForURL(){ return "DIRECT"; }')
        result = self.cli(self.remote + ['--urls-file', str(urls), '--previous-pac', str(previous),
                                        '--approved-proxy', PROXY], 'batch_preview')
        self.assertEqual(result['summary']['changed'], 1)
        self.assertFalse(result['applied'])
        self.cli(['--pac', str(previous), '--url', SERVICE], 'preview_direct')
        self.get.assert_awaited_once()
        self.head.assert_not_called()
