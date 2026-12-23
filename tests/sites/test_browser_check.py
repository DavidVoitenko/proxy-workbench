"""Offline unit tests and opt-in Chrome loopback integration for proxy_workbench.sites.browser_check."""
import builtins
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import socket
import socketserver
import ssl
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch

from proxy_workbench.sites import browser_check
from proxy_workbench.sites.regions import qa as region_qa
from tests.support.offline_guard import offline_network
from tests.gateway.test_gateway_transports import openssl_available, self_signed


URL = 'https://shop.invalid/app'
DOMAIN = 'shop.invalid'
SELECTOR = '#app-ready'


def _profile(*ports, host='127.0.0.1'):
    return {
        'schema': 1,
        'host': host,
        'ports': list(ports) or [
            {'name': 'de', 'port': 8901, 'country': 'DE'},
            {'name': 'us', 'port': 8902, 'country': 'US'},
        ],
    }


def _fake_ok(status=200, *, dom_ready=True, code='ok', latency_ms=25, blocked=None):
    return {
        'status': 'ok' if code == 'ok' else ('refused' if code in ('rate_limited', 'service_refused') else 'failed'),
        'code': code,
        'http': {'reached': status is not None, 'ok': bool(status and 200 <= status < 300),
                 'status': status, 'latency_ms': 10 if status is not None else None},
        'dom': {'checked': dom_ready or code in ('dom_timeout', 'ownership_unverified', 'invalid_selector'),
                'ready': dom_ready, 'latency_ms': 15 if dom_ready else None},
        'latency_ms': latency_ms,
        'network_error': code in ('port_closed', 'tls_failed', 'network_error'),
        'timed_out': code in ('dom_timeout', 'navigation_timeout'),
        'blocked': blocked or {},
    }


class ValidationAndCliTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def _base_kwargs(self, **overrides):
        params = dict(
            url=URL,
            domain=DOMAIN,
            confirm_owner=DOMAIN,
            ready_selector=SELECTOR,
            ports=[8901],
            delay_ms=0,
        )
        params.update(overrides)
        return params

    def test_parser_lazy_playwright_and_no_bypass_flags(self):
        with patch.dict(sys.modules, {'playwright': None, 'playwright.sync_api': None}):
            parser = browser_check._parser()
        flags = {opt for action in parser._actions for opt in action.option_strings}
        for required in ('--url', '--domain', '--confirm-owner', '--ready-selector', '--port', '--profile', '--output'):
            self.assertIn(required, flags)
        for forbidden in ('--insecure', '--ignore-https-errors', '--allow-http', '--proxy', '--remote-proxy'):
            self.assertNotIn(forbidden, flags)
        with self.assertRaises(SystemExit) as caught, patch('sys.stdout', io.StringIO()) as out:
            parser.parse_args(['--help'])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn('browser-check', out.getvalue())

    def test_malformed_inputs_are_redacted_before_launch(self):
        for option, value in (('--url', 'https://[secret-value'),
                              ('--domain', '127.1'), ('--domain', '0x7f.0.0.1'),
                              ('--domain', 'secret-value.localhost'), ('--port', '1' * 5000)):
            values = {'--url': URL, '--domain': DOMAIN, '--confirm-owner': DOMAIN,
                      '--ready-selector': SELECTOR, '--port': '8901'}
            values[option] = value
            if option == '--domain':
                values.update({'--url': 'https://' + value, '--confirm-owner': value})
            stderr = io.StringIO()
            with self.subTest(option=option), patch.object(browser_check, '_default_runner') as launch:
                code = browser_check.main([arg for pair in values.items() for arg in pair],
                                          stdout=io.StringIO(), stderr=stderr)
                self.assertEqual(code, 2)
                launch.assert_not_called()
                self.assertNotIn('secret-value', stderr.getvalue())

    def test_browser_runtime_failure_never_exposes_driver_message(self):
        stderr = io.StringIO()
        with patch.object(browser_check, '_default_runner', side_effect=RuntimeError(URL + '/canary')):
            code = browser_check.main(
                ['--url', URL, '--domain', DOMAIN, '--confirm-owner', DOMAIN,
                 '--ready-selector', SELECTOR, '--port', '8901'], stdout=io.StringIO(), stderr=stderr)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stderr.getvalue())['error'], 'browser_check_failed')
        self.assertNotIn(DOMAIN, stderr.getvalue())
        self.assertNotIn('canary', stderr.getvalue())

    def test_proxy_or_service_refusal_aborts_sequence(self):
        for result in (_fake_ok(403), _fake_ok(None, code='proxy_auth_required'),
                       _fake_ok(None, code='tunnel_failed')):
            calls = []
            report = browser_check.run(**self._base_kwargs(ports=[8901, 8902]),
                                       runner=lambda port, *_: calls.append(port) or result)
            self.assertEqual(calls, [8901])
            self.assertEqual(report['results'][1]['code'], 'stopped_after_refusal')

    def test_domain_and_url_validation(self):
        for bad_domain in ('', 'localhost', '127.0.0.1', 'https://shop.invalid', '*.shop.invalid',
                           'shop.invalid:443', 'shop.invalid/app', 'user@shop.invalid', 'bad..invalid'):
            with self.subTest(bad_domain=bad_domain), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.normalize_domain(bad_domain)
            self.assertEqual(caught.exception.code, 'invalid_domain')

        self.assertEqual(browser_check.normalize_domain('SHOP.INVALID.'), 'shop.invalid')

        for bad_url, expected in (
            ('http://shop.invalid/app', 'url_not_https'),
            ('ftp://shop.invalid/app', 'url_not_https'),
            ('https://sub.shop.invalid/app', 'domain_mismatch'),
            ('https://other.invalid/app', 'domain_mismatch'),
            ('https://127.0.0.1/app', 'invalid_url'),
            ('https://user:secret@shop.invalid/app', 'invalid_url'),
            ('https://shop.invalid/app#frag', 'invalid_url'),
            (' https://shop.invalid/app', 'invalid_url'),
            ('https://shop.invalid:99999/app', 'invalid_url'),
        ):
            with self.subTest(bad_url=bad_url), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.parse_target_url(bad_url, 'shop.invalid')
            self.assertEqual(caught.exception.code, expected)

        # Even in test mode, non-.invalid HTTP URLs are strictly refused.
        for bad_test_url in ('http://example.com/app', 'http://site.test/app'):
            with self.subTest(bad_test_url=bad_test_url), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.parse_target_url(bad_test_url, 'example.com', _allow_test_http_invalid=True)
            self.assertEqual(caught.exception.code, 'url_not_https')

        url, origin = browser_check.parse_target_url('https://shop.invalid:8443/app?v=1', 'shop.invalid')
        self.assertEqual(url, 'https://shop.invalid:8443/app?v=1')
        self.assertEqual(origin, ('https', 'shop.invalid', 8443))

    def test_ownership_confirmation_and_selector_validation(self):
        for bad_confirm, code in (
            ('', 'ownership_confirmation_required'),
            ('   ', 'ownership_confirmation_required'),
            ('other.invalid', 'ownership_confirmation_mismatch'),
            ('sub.shop.invalid', 'ownership_confirmation_mismatch'),
        ):
            with self.subTest(bad_confirm=bad_confirm), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.validate_config(**self._base_kwargs(confirm_owner=bad_confirm))
            self.assertEqual(caught.exception.code, code)

        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.validate_config(**self._base_kwargs(owner_meta='bad\ntoken'))
        self.assertEqual(caught.exception.code, 'invalid_owner_meta')

        for header_selector in ('title', 'TITLE', 'head', 'head > title', 'meta', 'html', '*'):
            with self.subTest(selector=header_selector), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.validate_config(**self._base_kwargs(ready_selector=header_selector))
            self.assertEqual(caught.exception.code, 'header_only_selector_forbidden')

        for bad_sel in ('', '   ', '#app\nready', 'xpath=//title', 'css=head >> title'):
            with self.subTest(bad_sel=bad_sel), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.validate_config(**self._base_kwargs(ready_selector=bad_sel))
            self.assertEqual(caught.exception.code, 'invalid_selector')

        for bad_text in ('', '   ', 'ok\nline'):
            with self.subTest(bad_text=bad_text), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.validate_config(**self._base_kwargs(ready_text=bad_text))
            self.assertEqual(caught.exception.code, 'invalid_ready_text')

        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.validate_config(**self._base_kwargs(ready_state='hidden'))
        self.assertEqual(caught.exception.code, 'invalid_ready_state')

    def test_ports_profile_and_group_ports_validation(self):
        self.assertEqual(browser_check.parse_ports([8901, '127.0.0.1:8902']), (8901, 8902))

        for bad_ports, code in (
            ([], 'invalid_ports'),
            (None, 'invalid_ports'),
            ([True], 'invalid_ports'),
            ([0], 'invalid_ports'),
            ([65536], 'invalid_ports'),
            (list(range(8001, 8052)), 'too_many_ports'),
            ([8901, '127.0.0.1:8901'], 'duplicate_port'),
            (['0.0.0.0:8901'], 'host_not_loopback'),
            (['localhost:8901'], 'host_not_loopback'),
            (['::1:8901'], 'host_not_loopback'),
            (['127.0.0.2:8901'], 'host_not_loopback'),
            (['10.0.0.5:8901'], 'host_not_loopback'),
            (['http://127.0.0.1:8901'], 'remote_proxy_forbidden'),
            (['user:pass@127.0.0.1:8901'], 'remote_proxy_forbidden'),
        ):
            with self.subTest(bad_ports=bad_ports), self.assertRaises(browser_check.BrowserCheckError) as caught:
                browser_check.parse_ports(bad_ports)
            self.assertEqual(caught.exception.code, code)

        profile_path = self.home / 'qa.json'
        profile_path.write_text(json.dumps(_profile()), encoding='utf-8')
        self.assertEqual(browser_check.parse_ports(profile_path=profile_path), (8901, 8902))

        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.parse_ports([8901], profile_path=profile_path)
        self.assertEqual(caught.exception.code, 'ports_and_profile_conflict')

        too_many = self.home / 'many.json'
        too_many.write_text(json.dumps(_profile(
            *[{'name': f'p{i}', 'port': 9000 + i, 'country': 'DE'} for i in range(51)]
        )), encoding='utf-8')
        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.parse_ports(profile_path=too_many)
        self.assertEqual(caught.exception.code, 'too_many_ports')

        bad_host = self.home / 'bad_host.json'
        bad_host.write_text(json.dumps(_profile(host='0.0.0.0')), encoding='utf-8')
        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.parse_ports(profile_path=bad_host)
        self.assertEqual(caught.exception.code, 'host_not_loopback')

        link = self.home / 'link.json'
        link.symlink_to(profile_path)
        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.parse_ports(profile_path=link)
        self.assertEqual(caught.exception.code, 'profile_missing')

        # Cross-check against group-ports.json
        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.parse_ports([8901], data_dir=self.home)
        self.assertEqual(caught.exception.code, 'group_ports_missing')

        (self.home / 'group-ports.json').write_text(json.dumps({
            'schema': 1,
            'groups': [{'port': 8901, 'country': 'DE'}, {'port': 8902, 'country': 'NL'}],
        }), encoding='utf-8')
        self.assertEqual(browser_check.parse_ports([8901], data_dir=self.home), (8901,))
        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.parse_ports([8903], data_dir=self.home)
        self.assertEqual(caught.exception.code, 'port_not_in_group_ports')
        with self.assertRaises(browser_check.BrowserCheckError) as caught:
            browser_check.parse_ports(profile_path=profile_path, data_dir=self.home)
        self.assertEqual(caught.exception.code, 'group_country_differs')

    def test_numeric_limits_and_output_refusals(self):
        for bad in (
            dict(timeout=0),
            dict(timeout=61),
            dict(timeout=True),
            dict(timeout=float('nan')),
            dict(total_timeout=4),
            dict(total_timeout=601),
            dict(max_requests=0),
            dict(max_requests=101),
            dict(delay_ms=-1),
            dict(delay_ms=5001),
            dict(channel='firefox'),
        ):
            with self.subTest(bad=bad), self.assertRaises(browser_check.BrowserCheckError):
                browser_check.validate_config(**self._base_kwargs(**bad))

        existing = self.home / 'report.json'
        existing.write_text('{}', encoding='utf-8')
        symlink_out = self.home / 'out-link.json'
        symlink_out.symlink_to(self.home / 'fresh.json')
        for out_path in (existing, symlink_out, self.home):
            called = []
            stdout, stderr = io.StringIO(), io.StringIO()
            code = browser_check.main(
                ['--url', URL, '--domain', DOMAIN, '--confirm-owner', DOMAIN,
                 '--ready-selector', SELECTOR, '--port', '8901', '--output', str(out_path)],
                runner=lambda *a: called.append(a),
                stdout=stdout,
                stderr=stderr,
            )
            self.assertEqual(code, 2)
            self.assertEqual(called, [])
            err = json.loads(stderr.getvalue())
            self.assertIn(err['error'], ('output_exists', 'invalid_output'))
            self.assertNotIn(str(self.home), stderr.getvalue())

    def test_missing_playwright_and_missing_browser_emit_manual_instructions(self):
        real_import = builtins.__import__

        def fail_playwright(name, *args, **kwargs):
            if name == 'playwright' or name.startswith('playwright.'):
                raise ImportError('No module named playwright')
            return real_import(name, *args, **kwargs)

        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(builtins, '__import__', side_effect=fail_playwright):
            code = browser_check.main(
                ['--url', URL, '--domain', DOMAIN, '--confirm-owner', DOMAIN,
                 '--ready-selector', SELECTOR, '--port', '8901'],
                stdout=stdout,
                stderr=stderr,
            )
        self.assertEqual(code, 2)
        err = json.loads(stderr.getvalue())
        self.assertEqual(err['error'], 'playwright_missing')
        self.assertIn('pip install playwright', err['instruction'])
        self.assertIn('playwright install chromium', err['instruction'])
        self.assertIn('--channel chrome', err['instruction'])

        fake_pw = types.ModuleType('playwright')
        fake_sync = types.ModuleType('playwright.sync_api')

        class FakeError(Exception):
            pass

        class FakeTimeout(FakeError):
            pass

        class FakeContextMgr:
            def __enter__(self):
                return types.SimpleNamespace(chromium=types.SimpleNamespace(
                    launch=lambda **kw: (_ for _ in ()).throw(FakeError("Executable doesn't exist at /secret/path/chrome"))
                ))

            def __exit__(self, *args):
                return False

        fake_sync.Error = FakeError
        fake_sync.TimeoutError = FakeTimeout
        fake_sync.sync_playwright = FakeContextMgr
        stderr2 = io.StringIO()
        with patch.dict(sys.modules, {'playwright': fake_pw, 'playwright.sync_api': fake_sync}):
            code2 = browser_check.main(
                ['--url', URL, '--domain', DOMAIN, '--confirm-owner', DOMAIN,
                 '--ready-selector', SELECTOR, '--port', '8901'],
                stdout=io.StringIO(),
                stderr=stderr2,
            )
        self.assertEqual(code2, 2)
        err2 = json.loads(stderr2.getvalue())
        self.assertEqual(err2['error'], 'browser_missing')
        self.assertIn('playwright install chromium', err2['instruction'])
        self.assertNotIn('/secret/path', stderr2.getvalue())

    def test_orchestration_stops_on_429_and_refusal_and_keeps_report_anonymous(self):
        # 1) Mixed results without refusal: all ports checked
        calls = []
        answers = {
            8901: _fake_ok(200, dom_ready=True, code='ok', blocked={'third_party': 2, 'iframe': 1}),
            8902: _fake_ok(200, dom_ready=False, code='dom_timeout'),
            8903: _fake_ok(None, dom_ready=False, code='port_closed'),
        }

        def runner(port, slot, config, timeout_s):
            calls.append(port)
            return answers[port]

        sleeps = []
        report = browser_check.run(
            url='https://shop.invalid/private/page?token=secret-query',
            domain='shop.invalid',
            confirm_owner='shop.invalid',
            ready_selector='#secret-dom-marker',
            ready_text='super-secret-text',
            owner_meta='secret-owner-token',
            ports=[8901, 8902, 8903],
            delay_ms=100,
            now=1_800_000_000,
            runner=runner,
            sleep=sleeps.append,
        )
        self.assertEqual(calls, [8901, 8902, 8903])
        self.assertEqual(sleeps, [0.1, 0.1])
        self.assertFalse(report['stopped_early'])
        self.assertEqual(report['totals'], {
            'requested': 3, 'attempted': 3, 'passed': 1, 'failed': 2, 'skipped': 0,
            'http_ok': 2, 'dom_ready': 1, 'network_errors': 1, 'timeouts': 1, 'refused': 0,
        })
        serialized = json.dumps(report)
        for leak in ('shop.invalid', '/private/page', 'secret-query', '#secret-dom-marker',
                     'super-secret-text', 'secret-owner-token', '8901', '8902', '8903', '127.0.0.1'):
            self.assertNotIn(leak, serialized)

        # 2) HTTP 429 stops immediately; remaining ports never run
        calls_429 = []
        report_429 = browser_check.run(
            url=URL, domain=DOMAIN, confirm_owner=DOMAIN, ready_selector=SELECTOR,
            ports=[8901, 8902, 8903], delay_ms=0, now=1_800_000_000,
            runner=lambda p, s, c, t: (calls_429.append(p), _fake_ok(429, dom_ready=False, code='rate_limited'))[1],
        )
        self.assertEqual(calls_429, [8901])
        self.assertTrue(report_429['stopped_early'])
        self.assertEqual(report_429['stop_code'], 'rate_limited')
        self.assertEqual([r['code'] for r in report_429['results']],
                         ['rate_limited', 'stopped_after_rate_limit', 'stopped_after_rate_limit'])
        self.assertEqual(report_429['totals']['refused'], 1)
        self.assertEqual(report_429['totals']['skipped'], 2)

        # 3) HTTP 403 stops immediately
        calls_403 = []
        report_403 = browser_check.run(
            url=URL, domain=DOMAIN, confirm_owner=DOMAIN, ready_selector=SELECTOR,
            ports=[8901, 8902], delay_ms=0, now=1_800_000_000,
            runner=lambda p, s, c, t: (calls_403.append(p), _fake_ok(403, dom_ready=False, code='service_refused'))[1],
        )
        self.assertEqual(calls_403, [8901])
        self.assertTrue(report_403['stopped_early'])
        self.assertEqual(report_403['stop_code'], 'service_refused')
        self.assertEqual(report_403['results'][1]['code'], 'stopped_after_refusal')

    def test_total_timeout_and_cli_output_file(self):
        ticks = iter([0.0, 0.0, 6.0])  # second port sees deadline exceeded
        report = browser_check.run(
            url=URL, domain=DOMAIN, confirm_owner=DOMAIN, ready_selector=SELECTOR,
            ports=[8901, 8902], delay_ms=0, total_timeout=5.0, now=1_800_000_000,
            monotonic=lambda: next(ticks, 10.0),
            runner=lambda p, s, c, t: _fake_ok(200, dom_ready=True, code='ok'),
        )
        self.assertTrue(report['stopped_early'])
        self.assertEqual(report['stop_code'], 'total_timeout')
        self.assertEqual(report['results'][1]['status'], 'skipped')
        self.assertTrue(report['results'][1]['timed_out'])

        # Closed ephemeral port probe on loopback
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            free_port = sock.getsockname()[1]
        self.assertFalse(region_qa.port_open(free_port, 1.0))

        # CLI writes anonymous JSON report to new --output file and returns 0/1 properly
        profile_path = self.home / 'qa.json'
        profile_path.write_text(json.dumps(_profile({'name': 'secret-node-name', 'port': 8901, 'country': 'DE'})),
                                encoding='utf-8')
        out_file = self.home / 'out.json'
        stdout, stderr = io.StringIO(), io.StringIO()
        code = browser_check.main(
            ['--url', URL, '--domain', DOMAIN, '--confirm-owner', DOMAIN,
             '--ready-selector', SELECTOR, '--profile', str(profile_path),
             '--delay-ms', '0', '--output', str(out_file)],
            runner=lambda p, s, c, t: _fake_ok(200, dom_ready=True, code='ok'),
            now=1_800_000_000,
            stdout=stdout,
            stderr=stderr,
        )
        self.assertEqual(code, 0)
        self.assertEqual(stdout.getvalue(), '')
        self.assertEqual(stderr.getvalue(), '')
        raw_out = out_file.read_text(encoding='utf-8')
        self.assertNotIn('secret-node-name', raw_out)
        self.assertNotIn('8901', raw_out)
        self.assertEqual(json.loads(raw_out)['totals']['passed'], 1)


def _start_http_proxy_fixture(routes):
    """Non-forwarding loopback HTTP fixture speaking proxy-form GET for .invalid tests."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            entry = routes.get(self.path)
            if entry is None:
                self.send_response(404)
                self.send_header('Content-Length', '0')
                self.end_headers()
                return
            status, headers, body = entry
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key, value)
            if 'Content-Length' not in headers:
                self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            if body:
                self.wfile.write(body)

        do_POST = do_GET

        def do_CONNECT(self):
            # This plaintext fixture never tunnels. Chrome can probe its
            # connectivity even before loading the .invalid page. Keep all
            # other attempts (including preconnects) in the assertions.
            if self.path != 'www.google.com:443':
                seen.append(self.path)
            self.send_error(403)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()
    return server, thread, seen


class PlaintextFixtureTests(unittest.TestCase):
    def test_refuses_all_tunnels_and_reports_unexpected_destinations(self):
        with offline_network() as guard:
            server, thread, seen = _start_http_proxy_fixture({})
            try:
                for target in (b'www.google.com:443', b'third.invalid:443'):
                    with socket.create_connection(server.server_address, timeout=2) as client:
                        client.sendall(b'CONNECT ' + target + b' HTTP/1.1\r\n\r\n')
                        with client.makefile('rb') as reply:
                            self.assertEqual(reply.readline().split()[1], b'403')
                            reply.read()
            finally:
                server.shutdown()
                server.server_close()
                thread.join(3)
            self.assertEqual(seen, ['third.invalid:443'])
            self.assertEqual(guard, [])


def _start_tls_connect_fixture(cert_file, key_file):
    """Non-forwarding CONNECT loopback proxy serving a self-signed cert inside TLS."""
    seen = []
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(certfile=cert_file, keyfile=key_file)

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            head = []
            while True:
                line = self.rfile.readline(4096)
                if line in (b'\r\n', b'\n', b''):
                    break
                head.append(line.decode('latin-1').strip())
            if not head:
                return
            seen.append(head[0])
            if not head[0].startswith('CONNECT '):
                self.wfile.write(b'HTTP/1.1 403 Refused\r\nContent-Length: 0\r\n\r\n')
                self.wfile.flush()
                return
            self.wfile.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
            self.wfile.flush()
            try:
                with server_ctx.wrap_socket(self.connection, server_side=True) as tls_sock:
                    tls_sock.settimeout(1.0)
                    tls_sock.recv(1024)
            except (OSError, ssl.SSLError):
                pass

    server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
    thread.start()
    return server, thread, seen


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ChromeLoopbackTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(self.guard, []))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def _fixture(self, routes):
        server, thread, seen = _start_http_proxy_fixture(routes)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port, seen

    def test_chrome_js_dom_isolation_and_blocking(self):
        html_port1 = (
            '<!doctype html><html><head>'
            '<meta name="proxy-workbench-owner" content="owner-tok-1">'
            '</head><body>'
            '<div id="app">loading</div>'
            '<iframe src="http://shop.invalid/sub"></iframe>'
            '<img src="http://third.invalid/pixel.png">'
            '<script>'
            'document.cookie = "session=leak1; path=/";'
            'try { localStorage.setItem("k", "leak1"); } catch (e) {}'
            'const ws = new WebSocket("ws://shop.invalid/ws");'
            'let opened = false;'
            'ws.onopen = function() { opened = true; };'
            'ws.onclose = function() {'
            '  setTimeout(function() {'
            '    document.getElementById("app").textContent = opened ? "opened" : "ready-ok";'
            '  }, 60);'
            '};'
            '</script></body></html>'
        ).encode('utf-8')
        html_port2 = (
            '<!doctype html><html><head>'
            '<meta name="proxy-workbench-owner" content="owner-tok-1">'
            '</head><body>'
            '<div id="app">loading</div>'
            '<script>'
            'setTimeout(function() {'
            '  var clean = (document.cookie === "" && localStorage.getItem("k") === null);'
            '  document.getElementById("app").textContent = clean ? "ready-ok" : "leaked";'
            '}, 60);'
            '</script></body></html>'
        ).encode('utf-8')

        p1, seen1 = self._fixture({
            'http://shop.invalid/app': (200, {'Content-Type': 'text/html; charset=utf-8'}, html_port1),
        })
        p2, seen2 = self._fixture({
            'http://shop.invalid/app': (200, {'Content-Type': 'text/html; charset=utf-8'}, html_port2),
        })

        report = browser_check.run(
            url='http://shop.invalid/app',
            domain='shop.invalid',
            confirm_owner='shop.invalid',
            ready_selector='#app',
            ready_text='ready-ok',
            owner_meta='owner-tok-1',
            ports=[p1, p2],
            delay_ms=0,
            timeout=10.0,
            now=1_800_000_000,
            _allow_test_http_invalid=True,
        )
        self.assertEqual(report['totals']['passed'], 2, report)
        r1, r2 = report['results']
        self.assertEqual((r1['status'], r1['code']), ('ok', 'ok'))
        self.assertTrue(r1['http']['ok'] and r1['http']['status'] == 200)
        self.assertTrue(r1['dom']['checked'] and r1['dom']['ready'])
        self.assertGreaterEqual(r1['latency_ms'], 0)
        self.assertGreaterEqual(r1['blocked']['third_party'], 1)
        self.assertGreaterEqual(r1['blocked']['iframe'], 1)
        self.assertGreaterEqual(r1['blocked']['websocket'], 1)
        self.assertEqual((r2['status'], r2['code']), ('ok', 'ok'))

        # Neither fixture ever received blocked subresources.
        self.assertEqual(seen1, ['http://shop.invalid/app'])
        self.assertEqual(seen2, ['http://shop.invalid/app'])

        serialized = json.dumps(report)
        for leak in ('shop.invalid', 'third.invalid', '127.0.0.1', str(p1), str(p2),
                     '/app', '#app', 'ready-ok', 'owner-tok-1', 'leak1'):
            self.assertNotIn(leak, serialized)

    def test_chrome_same_origin_redirect_vs_third_party_redirect_and_download(self):
        final_html = (
            b'<!doctype html><html><body><div id="done"></div>'
            b'<script>setTimeout(function(){document.getElementById("done").textContent="ok";},40);</script>'
            b'</body></html>'
        )
        p_same, seen_same = self._fixture({
            'http://shop.invalid/start': (302, {'Location': '/final'}, b''),
            'http://shop.invalid/final': (200, {'Content-Type': 'text/html'}, final_html),
        })
        p_third, seen_third = self._fixture({
            'http://shop.invalid/start': (302, {'Location': 'http://other.invalid/out'}, b''),
        })
        p_dl, seen_dl = self._fixture({
            'http://shop.invalid/start': (
                200,
                {'Content-Type': 'application/octet-stream', 'Content-Disposition': 'attachment; filename="x.bin"'},
                b'binary-payload',
            ),
        })

        report = browser_check.run(
            url='http://shop.invalid/start',
            domain='shop.invalid',
            confirm_owner='shop.invalid',
            ready_selector='#done',
            ready_text='ok',
            ports=[p_same, p_third, p_dl],
            delay_ms=0,
            timeout=10.0,
            now=1_800_000_000,
            _allow_test_http_invalid=True,
        )
        r_same, r_third, r_dl = report['results']
        self.assertEqual(r_same['code'], 'ok')
        self.assertEqual(seen_same, ['http://shop.invalid/start', 'http://shop.invalid/final'])

        self.assertEqual(r_third['code'], 'third_party_redirect')
        self.assertGreaterEqual(r_third['blocked']['redirect'], 1)
        self.assertEqual(seen_third, ['http://shop.invalid/start'])

        self.assertEqual(r_dl['code'], 'download_blocked')
        self.assertGreaterEqual(r_dl['blocked']['download'], 1)
        self.assertEqual(seen_dl, ['http://shop.invalid/start'])

    def test_chrome_http_ok_but_dom_timeout_and_port_closed(self):
        p_hang, _ = self._fixture({
            'http://shop.invalid/slow': (
                200,
                {'Content-Type': 'text/html'},
                b'<!doctype html><html><body><div id="pending">wait</div></body></html>',
            ),
        })
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            p_closed = sock.getsockname()[1]

        report = browser_check.run(
            url='http://shop.invalid/slow',
            domain='shop.invalid',
            confirm_owner='shop.invalid',
            ready_selector='#never-appears',
            ports=[p_hang, p_closed],
            delay_ms=0,
            # The per-port budget includes cold context setup and navigation.
            # Leave time to reach the HTTP 200 page before testing DOM expiry.
            timeout=8.0,
            now=1_800_000_000,
            _allow_test_http_invalid=True,
        )
        r_dom, r_closed = report['results']
        self.assertEqual(r_dom['code'], 'dom_timeout')
        self.assertTrue(r_dom['http']['reached'] and r_dom['http']['ok'] and r_dom['http']['status'] == 200)
        self.assertTrue(r_dom['dom']['checked'] and not r_dom['dom']['ready'])
        self.assertTrue(r_dom['timed_out'])
        self.assertFalse(r_dom['network_error'])

        self.assertEqual(r_closed['code'], 'port_closed')
        self.assertFalse(r_closed['http']['reached'])
        self.assertFalse(r_closed['dom']['checked'])
        self.assertTrue(r_closed['network_error'])
        self.assertFalse(r_closed['timed_out'])

    def _run_local(self, ports, **extra):
        return browser_check.run(
            url='http://shop.invalid/app', domain=DOMAIN, confirm_owner=DOMAIN,
            ready_selector='#ok', ports=ports, delay_ms=0, timeout=2.5,
            _allow_test_http_invalid=True, **extra)

    def test_refused_subresource_stops_followups(self):
        page = (b'<body><script>fetch("/data").catch(()=>{}).then(()=>{'
                b'fetch("/later");document.body.innerHTML="<div id=ok>ready</div>"})</script>')
        first, seen = self._fixture({
            'http://shop.invalid/app': (200, {'Content-Type': 'text/html'}, page),
            'http://shop.invalid/data': (429, {}, b''),
        })
        other, second = self._fixture({})
        report = self._run_local([first, other])
        self.assertEqual(report['stop_code'], 'rate_limited')
        self.assertEqual(report['results'][0]['status'], 'refused')
        self.assertEqual(seen, ['http://shop.invalid/app', 'http://shop.invalid/data'])
        self.assertEqual(second, [])

    def test_redirect_is_counted_against_request_limit(self):
        first, seen = self._fixture({
            'http://shop.invalid/app': (302, {'Location': '/next'}, b''),
            'http://shop.invalid/next': (200, {'Content-Type': 'text/html'}, b'<div id=ok>ready</div>'),
        })
        report = self._run_local([first], max_requests=1)
        self.assertEqual(report['results'][0]['code'], 'request_limit')
        self.assertEqual(seen, ['http://shop.invalid/app'])

    def test_rejects_header_disguised_as_marker(self):
        first, _ = self._fixture({
            'http://shop.invalid/app': (200, {'Content-Type': 'text/html'}, b'<title id=ok>ready</title>'),
        })
        report = self._run_local([first], ready_state='attached')
        self.assertFalse(report['results'][0]['dom']['ready'])

    def test_disallows_state_changing_requests(self):
        page = (b'<body><script>fetch("/write",{method:"POST"}).catch(()=>{}).then(()=>{'
                b'document.body.innerHTML="<div id=ok>ready</div>"})</script>')
        first, seen = self._fixture({'http://shop.invalid/app': (200, {'Content-Type': 'text/html'}, page)})
        report = self._run_local([first])
        self.assertEqual(seen, ['http://shop.invalid/app'])
        self.assertGreater(report['results'][0]['blocked']['method'], 0)

    def test_nested_requests_and_preconnect_are_isolated(self):
        page = (b'<link rel="preconnect" href="https://third.invalid">'
                b'<body><script>window.open("/popup");'
                b'fetch("/redirect").catch(()=>{});'
                b'setTimeout(()=>{document.body.innerHTML="<div id=ok>ready</div>"},350)</script>')
        first, seen = self._fixture({
            'http://shop.invalid/app': (200, {'Content-Type': 'text/html'}, page),
            'http://shop.invalid/redirect': (302, {'Location': 'http://third.invalid/next'}, b''),
        })
        report = self._run_local([first])
        self.assertEqual(seen, ['http://shop.invalid/app', 'http://shop.invalid/redirect'])
        self.assertEqual(report['totals']['passed'], 1)

    def test_chrome_stops_after_429_and_403(self):
        for status, expected_code, expected_skip in (
            (429, 'rate_limited', 'stopped_after_rate_limit'),
            (403, 'service_refused', 'stopped_after_refusal'),
        ):
            with self.subTest(status=status):
                p1, seen1 = self._fixture({'http://shop.invalid/app': (status, {}, b'')})
                p2, seen2 = self._fixture({'http://shop.invalid/app': (200, {'Content-Type': 'text/html'}, b'<div id="ok">ok</div>')})
                report = browser_check.run(
                    url='http://shop.invalid/app',
                    domain='shop.invalid',
                    confirm_owner='shop.invalid',
                    ready_selector='#ok',
                    ports=[p1, p2],
                    delay_ms=0,
                    timeout=8.0,
                    now=1_800_000_000,
                    _allow_test_http_invalid=True,
                )
                self.assertTrue(report['stopped_early'])
                self.assertEqual(report['stop_code'], expected_code)
                self.assertEqual(report['results'][0]['code'], expected_code)
                self.assertEqual(report['results'][1]['code'], expected_skip)
                self.assertEqual(seen1, ['http://shop.invalid/app'])
                self.assertEqual(seen2, [])

    @unittest.skipUnless(openssl_available(), 'openssl is needed for a local TLS certificate')
    def test_chrome_production_https_enforces_tls_verification(self):
        pair = self_signed(self.home)
        self.assertIsNotNone(pair)
        cert_file, key_file = pair
        server, thread, seen = _start_tls_connect_fixture(cert_file, key_file)
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)

        report = browser_check.run(
            url='https://shop.invalid/app',
            domain='shop.invalid',
            confirm_owner='shop.invalid',
            ready_selector='#app',
            ports=[server.server_address[1]],
            delay_ms=0,
            timeout=8.0,
            now=1_800_000_000,
            _allow_test_http_invalid=False,
        )
        connects = [req for req in seen if req.startswith('CONNECT ')]
        self.assertTrue(connects)
        self.assertEqual(set(connects), {'CONNECT shop.invalid:443 HTTP/1.1'})
        row = report['results'][0]
        self.assertEqual(row['status'], 'failed')
        self.assertEqual(row['code'], 'tls_failed')
        self.assertTrue(row['network_error'])
        self.assertFalse(row['http']['reached'])
        self.assertFalse(row['dom']['ready'])
        self.assertTrue(report['config']['tls_verified'])


if __name__ == '__main__':
    unittest.main()
