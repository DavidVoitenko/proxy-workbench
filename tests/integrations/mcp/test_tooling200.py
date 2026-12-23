"""Desktop Playwright MCP export -> local Chrome -> metered TLS. No external servers."""
import base64
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
import socketserver
import ssl
import sys
import threading
import unittest
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from proxy_workbench.vpn.sharing import usage as device_usage, grants as vpn_grants
from proxy_workbench.integrations.mcp import playwright as mcp_playwright
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn import personal as vpn_personal
from tests.proxies.providers import test_exit_sample_tls as tls
from tests.support import web_support


OWNER = 'echo.example.test'


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class MeteredBrowser(unittest.TestCase):
    _serve = tls.ExitSampleTLSTests._serve

    def setUp(self):
        tls.ExitSampleTLSTests.setUp(self)
        self.enterContext(patch.object(proxytool, 'TLS', ssl.create_default_context(cafile=str(self.ca))))
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.upstream = self._serve([(200, b'ok'), (200, b'{}'), (429, b'{}')])
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        desk = self.server.app.personal
        desk._factory = lambda: None
        text = f'http://synthetic:private-pass@private.invalid:{self.upstream.server_port}'
        preview = self.post('personal/preview', text=text)
        item, = self.post('personal/import', storage='session', ticket=preview['ticket'])['items']
        self.access = item['id']
        self.post('personal/check', ids=[self.access], target=tls.ECHO_URL)
        desk.worker.join(5)
        self.assertEqual(self.post('personal/list')['items'][0]['status'], 'passed')
        policy = dict(schema=1, rules=[dict(match=OWNER, action='allow')])
        selection = [{k: item[k] for k in ('id', 'revision', 'storage')}]
        grant = vpn_grants.GrantStore(self.home).issue(
            selection, available=vpn_personal.PersonalPool(desk).candidates(), confirm=True, destination_policy=policy)
        self.device = grant.grant['id']
        self.usage = device_usage.DeviceUsageStore(self.home)
        self.connect(65536)
        export = self.post('developer-export', tool='playwright-mcp', gateway='personal')
        self.config = self.home / export['filename']
        self.config.write_text(export['content'])
        self.rules = self.home / 'robots.json'
        self.rules.write_text(json.dumps(dict(origin='https://' + OWNER,
                                              robots_txt='User-agent: *\nDisallow: /\nAllow: /probe$')))

    def post(self, name, code=200, **values):
        reply = self.server.client.post('/api/' + name, json=values)
        self.assertEqual(reply.status_code, code)
        self.assertNotIn('private-pass', reply.text)
        return reply.json()

    def connect(self, limit):
        self.usage.set_policy(self.device, limit_bytes=limit, confirm=True)
        self.post('personal/connect', ids=[self.access], confirm=True, device_id=self.device)

    def run_client(self, path='/probe'):
        session = dict(api_port=self.server.server.server_port, api_token=self.server.app.token, access_id=self.access)
        stdout = io.StringIO()
        with patch.object(sys, 'stdin', io.StringIO(json.dumps(session))), redirect_stdout(stdout):
            code = mcp_playwright.main(['--config', str(self.config), '--confirm-owner', OWNER,
                                        '--path', path, '--robots', str(self.rules)])
        for marker in (self.server.app.token, self.access, self.device, OWNER, 'private-pass', str(self.home)):
            self.assertNotIn(marker, stdout.getvalue())
        report = json.loads(stdout.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        return report

    def test_require_exact_profile_fresh_rules_and_finite_session(self):
        with patch.object(mcp_playwright.browser_check, '_load_playwright') as launch:
            original = self.config.read_text()
            for bad in (original.replace('--isolated', '--other'), original.replace('127.0.0.1', 'localhost'),
                        original.replace(OWNER, 'other.invalid'), original.replace('playwright-mcp', 'other')):
                self.config.write_text(bad)
                self.assertEqual(self.run_client()['error'], 'personal_route_changed')
            self.config.write_text(original)
            for path in ('/denied', '/probe?extra', '/blocked/../probe'):
                self.assertEqual(self.run_client(path)['error'], 'robots_refused')
            self.post('personal/disconnect')
            self.assertEqual(self.run_client()['error'], 'desktop_unavailable')
            self.connect(None)
            self.post('developer-export', 400, action='playwright-meter', access_id=self.access)
            os.utime(self.rules, (1, 1))
            self.assertEqual(self.run_client()['error'], 'robots_refused')
            launch.assert_not_called()
        self.assertEqual(len(self.upstream.tunnels), 1)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_device_limit_stops_chrome_before_the_https_get(self):
        self.post('personal/disconnect')
        self.connect(1)
        export = self.post('developer-export', tool='playwright-mcp', gateway='personal')
        self.config.write_text(export['content'])
        result = self.run_client()
        self.assertFalse(result['ok'])
        self.assertEqual(self.run_client()['error'], 'desktop_unavailable')
        self.post('personal/disconnect')
        self.assertEqual([path for path, _ in self.upstream.requests], ['/ip'])
        self.assertEqual(sorted(row['total_bytes'] for row in self.usage.sessions(device_id=self.device)), [0, 1])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_real_chrome_meter_refusal_and_listener_lost_during_launch(self):
        from playwright.sync_api import BrowserType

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
        launch = BrowserType.launch

        def local_chrome(browser, **options):
            # Trust only the synthetic TLS leaf. A direct dial has a real loopback destination.
            options['args'] = [arg.replace('MAP * ~NOTFOUND',
                               f'MAP {OWNER} 127.0.0.1:{trap.server_address[1]}, MAP * ~NOTFOUND')
                               for arg in options['args']]
            options['args'].append('--ignore-certificate-errors-spki-list=' + pin)
            return launch(browser, **options)

        self.enterContext(patch.object(BrowserType, 'launch', local_chrome))
        first = self.run_client()
        self.assertTrue(first['ok'], first)
        self.assertEqual((first['http_status'], first['limit_bytes']), (200, 65536))
        self.assertGreater(first['measured_bytes'], 0)
        self.assertEqual(first['remaining_bytes'], 65536 - first['measured_bytes'])
        refused = self.run_client()
        self.assertEqual(refused.get('http_status'), 429, refused)
        self.assertFalse(refused['ok'])
        self.assertEqual(first['remaining_bytes'] - refused['measured_bytes'], refused['remaining_bytes'])
        navigate = mcp_playwright._navigate

        def stop(context, url):
            self.post('personal/disconnect')
            return navigate(context, url)

        with patch.object(mcp_playwright, '_navigate', stop):
            result = self.run_client()
            self.assertEqual(result.get('error'), 'proxy_failed', result)
        self.assertEqual(direct, [])
        self.assertEqual([path for path, _ in self.upstream.requests], ['/ip', '/probe', '/probe'])
        self.assertEqual([dest for dest, _ in self.upstream.tunnels], [OWNER + ':443'] * 3)
        session, = self.usage.sessions(device_id=self.device)
        self.assertEqual(session['total_bytes'], 65536 - refused['remaining_bytes'])
