"""Desktop export through official Playwright MCP, local Chrome and a synthetic TLS endpoint."""
import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from proxy_workbench.base import branding
from proxy_workbench.integrations.mcp import playwright as mcp_playwright, playwright_stdio as stdio
from tests.integrations.mcp import test_tooling200 as fixture


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class DirectBrowser(unittest.TestCase):
    setUp = fixture.MeteredBrowser.setUp
    _serve = fixture.MeteredBrowser._serve
    post = fixture.MeteredBrowser.post
    connect = fixture.MeteredBrowser.connect

    def probe(self, path='/probe'):
        session = dict(api_port=self.server.server.server_port, api_token=self.server.app.token, access_id=self.access)
        stdout = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(session))), redirect_stdout(stdout):
            code = mcp_playwright.main(['--config', str(self.config), '--confirm-owner', fixture.OWNER,
                                        '--path', path, '--robots', str(self.rules), '--mcp-stdio'])
        for marker in (self.server.app.token, self.access, self.device, fixture.OWNER, 'private-pass', str(self.home)):
            self.assertNotIn(marker, stdout.getvalue())
        report = json.loads(stdout.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        return report

    def test_no_fallback_or_code_from_export(self):
        # Windows checks OS support before searching the installed package.
        # An empty POSIX prefix list alone cannot model a missing Windows client.
        if os.name == 'nt':
            from proxy_workbench.vpn.windows import core as vpn_core_windows
            self.enterContext(patch.object(vpn_core_windows, 'supported', return_value=False))
        with patch.object(stdio.subprocess, 'Popen') as launch, patch.object(stdio, '_PREFIXES', ()):
            self.assertEqual(self.probe()['error'], 'mcp_unavailable')
            self.assertEqual(self.probe('/prohibited')['error'], 'robots_refused')
            self.config.write_text(self.config.read_text().replace('playwright-mcp', '/bin/sh'))
            self.assertEqual(self.probe()['error'], 'personal_route_changed')
            launch.assert_not_called()
        self.assertEqual(len(self.upstream.requests), 1)

    @unittest.skipUnless(os.name == 'posix', 'only POSIX installations are supported')
    def test_untrusted_package_rejected_before_launch(self):
        prefix = self.home.resolve()
        node = prefix / 'bin/node'
        node.parent.mkdir(exist_ok=True)
        node.write_text('untrusted')
        package = prefix / 'lib/node_modules/@playwright/mcp'
        for name in stdio._PINNED:
            path = package / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('untrusted')
            path.chmod(0o600)
        node.chmod(0o700)
        with patch.object(stdio, '_PREFIXES', (prefix,)), patch.object(stdio.subprocess, 'Popen') as launch:
            self.assertEqual(self.probe()['error'], 'mcp_version_refused')
            launch.assert_not_called()

    def test_version_disagreement_stops_before_browser_tools(self):
        hello = dict(protocolVersion='2025-06-18', serverInfo=dict(name='Playwright', version='unknown'))
        with patch.object(stdio, '_exchange', return_value=hello) as exchange:
            with self.assertRaisesRegex(stdio.MonitorError, 'mcp_version_refused'):
                stdio._probe(None, self.home, 'https://' + fixture.OWNER + '/probe', self.fail)
            self.assertEqual(exchange.call_count, 1)
            self.assertEqual(exchange.call_args.args[3], 'initialize')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1'
                         and any((Path(p) / 'lib/node_modules/@playwright/mcp').exists() for p in stdio._PREFIXES),
                         'requires local @playwright/mcp and Chrome opt-in')
    def test_official_mcp_charge_and_stop(self):
        leaf = x509.load_pem_x509_certificate((self.home / 'echo.pem').read_bytes())
        key = leaf.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        pin = base64.b64encode(hashlib.sha256(key).digest()).decode()
        settings = stdio._settings()
        settings['browser']['launchOptions']['args'].append('--ignore-certificate-errors-spki-list=' + pin)
        with patch.object(stdio, '_settings', return_value=settings), patch.dict(os.environ, {
                'NODE_OPTIONS': '--require=/missing-script', 'PLAYWRIGHT_MCP_CONFIG': 'missing.json'}):
            first = self.probe()
            self.assertTrue(first['ok'], first)
            self.assertEqual((first['http_status'], first['transport'], first['playwright_mcp']), (200, 'stdio', '0.0.86'))
            self.assertGreater(first['measured_bytes'], 0)
            self.assertEqual(first['remaining_bytes'], 65536 - first['measured_bytes'])
            self.upstream.answers.insert(0, (302, b''))
            handler = fixture.tls._EchoHandler
            original = handler.end_headers

            def redirect(request):
                request.send_header('Location', '/forbidden')
                original(request)

            with patch.object(handler, 'end_headers', redirect):
                redirected = self.probe()
            self.assertFalse(redirected['ok'])
            self.assertEqual(redirected.get('http_status'), 302, redirected)
            self.assertEqual(first['remaining_bytes'] - redirected['measured_bytes'], redirected['remaining_bytes'])
            refused = self.probe()
            self.assertFalse(refused['ok'])
            self.assertEqual(refused.get('http_status'), 429, refused)
            self.assertEqual(redirected['remaining_bytes'] - refused['measured_bytes'], refused['remaining_bytes'])
        self.assertEqual([path for path, _ in self.upstream.requests], ['/ip', '/probe', '/probe', '/probe'])
        for _, headers in self.upstream.requests[1:]:
            self.assertEqual(headers['User-Agent'], branding.REQUEST_PROFILES['workbench']['User-Agent'])
            self.assertNotIn('X-Workbench-Token', headers)
            self.assertNotIn('Proxy-Authorization', headers)
        self.assertEqual([dest for dest, _ in self.upstream.tunnels], [fixture.OWNER + ':443'] * 4)
        self.post('personal/disconnect')
        session, = self.usage.sessions(device_id=self.device)
        self.assertEqual(session['total_bytes'], 65536 - refused['remaining_bytes'])
