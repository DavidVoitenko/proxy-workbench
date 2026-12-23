"""Desktop Browser Use export, official local client, loopback HTTPS over a measured grant."""
import base64
import hashlib
import io
import json
import os
import shlex
import socketserver
import sys
import threading
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from proxy_workbench.base import branding
from proxy_workbench.integrations.mcp import browser_use as probe
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.integrations.mcp import test_tooling200 as fixture

CLIENT = os.environ.get('PROXY_WORKBENCH_TEST_BROWSER_USE_PYTHON')


@unittest.skipUnless(os.name == 'posix', 'POSIX local client')
class BrowserUse(unittest.TestCase):
    _serve = fixture.MeteredBrowser._serve
    post = fixture.MeteredBrowser.post
    connect = fixture.MeteredBrowser.connect

    def setUp(self):
        fixture.MeteredBrowser.setUp(self)
        self.export()

    def export(self):
        result = self.post('developer-export', tool='browser-use', gateway='personal')
        self.config = self.home / result['filename']
        self.config.write_text(result['content'])

    def probe(self, path='/probe', access=None):
        session = {'api_port': self.server.server.server_port, 'api_token': self.server.app.token,
                       'access_id': access or self.access}
        out = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(session))), redirect_stdout(out):
            code = probe.main(['--config', str(self.config), '--confirm-owner', fixture.OWNER,
                               '--path', path, '--robots', str(self.rules),
                               '--client-python', CLIENT or '/missing/python'])
        for marker in (self.server.app.token, self.access, self.device, fixture.OWNER, 'private-pass', str(self.home)):
            self.assertNotIn(marker, out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        return report

    def test_profile_and_owner_gate_precedes_client(self):
        with patch.object(probe, '_probe') as launch:
            original = self.config.read_text()
            for bad in (original.replace(fixture.OWNER, 'other.invalid'), original.replace('127.0.0.1', 'localhost'),
                        original.replace('"server"', '"bypass":"*", "server"'),
                        original.replace('"proxy"', '"use_cloud":true, "proxy"')):
                self.config.write_text(bad)
                self.assertEqual(self.probe()['error'], 'personal_route_changed')
            self.config.write_text(original)
            self.assertEqual(self.probe('/other')['error'], 'robots_refused')
            self.assertEqual(self.probe(access='acc_' + '0' * 24)['error'], 'desktop_unavailable')
            self.post('personal/disconnect')
            self.connect(None)
            self.assertEqual(self.probe()['error'], 'desktop_unavailable')
            launch.assert_not_called()

    def test_recheck_before_releasing_request(self):
        def revoke(client, profile, url, preflight):
            self.post('personal/disconnect')
            preflight()
            self.fail('revoked route accepted')
        with patch.object(probe, '_probe', revoke):
            self.assertEqual(self.probe()['error'], 'desktop_unavailable')

    def test_no_success_without_metered_traffic(self):
        with patch.object(probe, '_probe', lambda *args: (args[-1](), 200)):
            self.assertEqual(self.probe()['error'], 'measurement_unavailable')

    @unittest.skipUnless(CLIENT and os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1',
                         'requires Chrome opt-in and PROXY_WORKBENCH_TEST_BROWSER_USE_PYTHON')
    def test_official_client_meter_redirect_refusal_and_proxy_loss(self):
        direct = []

        class Trap(socketserver.BaseRequestHandler):
            def handle(self):
                direct.append(True)

        trap = self.enterContext(socketserver.TCPServer(('127.0.0.1', 0), Trap))
        worker = threading.Thread(target=trap.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(trap.shutdown)
        leaf = x509.load_pem_x509_certificate((self.home / 'echo.pem').read_bytes())
        key = leaf.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        pin = base64.b64encode(hashlib.sha256(key).digest()).decode()
        chrome = self.home / 'chrome'
        chrome.write_text('#!/bin/sh\nexec ' + shlex.quote(probe._chrome()) + ' "$@" '
                          + '--ignore-certificate-errors-spki-list=' + pin
                          + f' "--host-resolver-rules=MAP {fixture.OWNER} 127.0.0.1:{trap.server_address[1]}, '
                          + 'MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"\n')
        chrome.chmod(0o700)
        self.enterContext(patch.object(probe, '_chrome', return_value=str(chrome)))
        self.upstream.answers[:] = [(200, b'<img src="/extra">'), (302, b''), (429, b'')]
        end_headers = tls._EchoHandler.end_headers

        def redirect(handler):
            handler.send_header('Location', '/extra')
            end_headers(handler)

        self.enterContext(patch.object(tls._EchoHandler, 'end_headers', redirect))
        self.enterContext(patch.dict(os.environ, {'BROWSER_USE_PROXY_URL': 'http://127.0.0.1:1',
                                                   'BROWSER_USE_CLOUD_SYNC': 'true'}))
        left = 65536
        for expected in (200, 302, 429):
            report = self.probe()
            self.assertEqual(report.get('http_status'), expected, report)
            self.assertEqual(report['ok'], expected == 200)
            self.assertEqual(report['browser_use'], '0.11.9')
            self.assertEqual(report['limit_bytes'], 65536)
            self.assertGreater(report['measured_bytes'], 0)
            left -= report['measured_bytes']
            self.assertEqual(report['remaining_bytes'], left)
        meter = probe.mcp_playwright._meter
        calls = []

        def drop(*args):
            result = meter(*args)
            calls.append(result)
            if len(calls) == 2:
                self.post('personal/disconnect')
            return result

        with patch.object(probe.mcp_playwright, '_meter', drop):
            self.assertEqual(self.probe()['error'], 'navigation_blocked')
        self.assertEqual(len(calls), 2)
        self.assertEqual(direct, [])
        self.assertEqual([url for url, _ in self.upstream.requests], ['/ip'] + ['/probe'] * 3)
        self.assertEqual([url for url, _ in self.upstream.tunnels], [fixture.OWNER + ':443'] * 4)
        for _, headers in self.upstream.requests[1:]:
            self.assertEqual(headers['User-Agent'], branding.REQUEST_PROFILES['workbench']['User-Agent'])
            self.assertNotIn(self.server.app.token, str(headers))
        session, = self.usage.sessions(device_id=self.device)
        self.assertEqual(session['total_bytes'], 65536 - left)
