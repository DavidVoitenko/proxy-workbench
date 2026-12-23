"""Real loopback port conflicts, a temporary GUI and isolated Chrome profiles."""
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import recovery as gateway_recovery
from proxy_workbench.desktop.updates import version_notice
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


HOST = '127.0.0.1'


class LocalProfileTests(unittest.TestCase):
    def test_strict_ports_and_formats(self):
        for port in (0, 65536, -1, True, 8899.0, '8899', None, [], {}):
            with self.assertRaisesRegex(ValueError, '^invalid_port$'):
                gateway_recovery.local_profile(port, 'pac')
        for kind in ('PAC', 'pac\n', 'clash.yaml', 'http', b'pac', None, True, [], {}):
            with self.assertRaisesRegex(ValueError, '^invalid_kind$'):
                gateway_recovery.local_profile(8899, kind)

    def test_one_loopback_route_no_direct_fallback_credentials_or_remote_probe(self):
        for port in (1, 8899, 65535):
            pac = gateway_recovery.local_profile(port, 'pac')
            self.assertEqual(pac, 'function FindProxyForURL(url, host) {\n'
                             f'  return "PROXY {HOST}:{port}";\n'
                             '}\n')
            clash = json.loads(gateway_recovery.local_profile(port, 'clash'))
            self.assertEqual(clash, {'mode': 'rule', 'allow-lan': False,
                                     'proxies': [dict(name='Workbench', type='http', server=HOST, port=port)],
                                     'rules': ['NETWORK,UDP,REJECT', 'MATCH,Workbench']})


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PortRecoveryBrowserTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import expect, sync_playwright

        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        # Keep the original socket open during recovery. Use an ephemeral
        # requested port to avoid touching any service on the usual 8899.
        self.holder = self.enterContext(socket.socket())
        self.holder.bind((HOST, 0))
        self.holder.listen(1)
        self.port = self.holder.getsockname()[1]
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.gui = self.enterContext(closing(ServerFixture(home)))
        self.app = self.gui.app
        self.app.personal._factory = lambda: None
        self.app.personal.schedule.background = False
        self.app.gateway_bind = dict(host=HOST, port=self.port)
        base = f'http://{HOST}:{self.gui.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block',
                                                              accept_downloads=True)))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        # Exercise the actual copy button without touching the system clipboard
        # or retaining any credential from the address.
        context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async value => { window.copiedEndpoint = new URL(value).host; }}
        });""")
        self.page = context.new_page()
        self.page.set_default_timeout(12000)
        errors = []
        self.page.on('pageerror', lambda error: errors.append(type(error).__name__))
        self.addCleanup(self.assertEqual, errors, [])
        self.page.goto(base + '#gateway')
        self.switch = self.page.get_by_role('switch', name='Local gateway')
        self.alert = self.page.locator('#page-gateway [role=alert]')
        expect(self.switch).not_to_be_checked()
        self.action(self.switch, 'start', 400)
        self.assert_occupied()

    def action(self, button, path, status):
        with self.page.expect_response(lambda r: r.url.endswith('/api/gateway/' + path)) as event:
            button.click()
        response = event.value
        self.assertEqual((response.request.method, response.status), ('POST', status))
        return response

    def assert_occupied(self):
        from playwright.sync_api import expect
        expect(self.alert).to_contain_text(f'Port {self.port} is in use. The gateway did not start.', timeout=12000)
        expect(self.alert).to_be_visible()
        expect(self.page.locator('#gateway-address')).to_have_text('—')
        expect(self.page.locator('#copy-gateway-hero')).to_be_disabled()
        for kind in ('curl', 'python'):
            expect(self.page.locator(f'#gw-{kind}-code')).not_to_contain_text('8899:8899')
        self.assertIsNone(self.app.gateway_state())
        self.assertEqual(self.app.gateway_bind, dict(host=HOST, port=self.port))
        self.assertEqual(self.holder.getsockname(), (HOST, self.port))

    def recover(self, *, free, status):
        name = 'Choose an available port' if free else 'Retry'
        response = self.action(self.alert.get_by_role('button', name=name, exact=True), 'recover', status)
        self.assertEqual(response.request.post_data_json, dict(port=self.port, free_port=free))
        if status != 200:
            self.assert_occupied()
            return
        from playwright.sync_api import expect
        runner = self.app.gateway
        self.assertTrue(runner.server.is_serving())
        self.assertFalse(runner.lan)
        self.assertEqual([sock.getsockname() for sock in runner.server.sockets], [(HOST, runner.port)])
        self.assertEqual(self.app.gateway_bind, dict(host=HOST, port=runner.port))
        self.assertEqual(runner.port != self.port, free)
        address = f'{HOST}:{runner.port}'
        self.assertEqual(response.json(), dict(port=runner.port, address=address))
        expect(self.alert).to_have_count(0)
        expect(self.page.locator('#gateway-address')).to_have_text(address)
        expect(self.page.locator('#connect-port')).to_have_text(str(runner.port))
        expect(self.page.locator('#connect-pool')).to_contain_text(address)
        self.page.locator('#copy-gateway-hero').click()
        self.page.wait_for_function('addr => window.copiedEndpoint === addr', arg=address)
        self.page.locator('[data-gw-tab=browser]').click()
        expect(self.page.locator('#gw-browser-port')).to_have_text(str(runner.port))
        for kind in ('curl', 'python'):
            expect(self.page.locator(f'#gw-{kind}-code')).to_contain_text(address)
            self.assertIn(address, self.page.locator(f'#gw-copy-{kind}').get_attribute('data-copy-text'))
        return runner.port

    def test_retry_after_releasing_the_requested_port_keeps_it(self):
        self.holder.close()
        self.assertEqual(self.recover(free=False, status=200), self.port)
        self.action(self.switch, 'stop', 200)

    def test_only_explicit_free_port_choice_changes_the_live_address(self):
        self.recover(free=False, status=400)
        port = self.recover(free=True, status=200)
        self.assertEqual(self.holder.getsockname(), (HOST, self.port))
        self.check_profiles(port)
        self.action(self.switch, 'stop', 200)
        self.assertEqual(self.app.gateway_bind['port'], port)
        from playwright.sync_api import expect
        expect(self.page.locator('#gw-local-pac')).to_be_disabled()
        expect(self.page.locator('#gw-local-clash')).to_be_disabled()
        for kind in ('pac', 'clash'):
            stopped = self.gui.client.post('/api/gateway/profile', json=dict(kind=kind, port=port))
            self.assertEqual(stopped.status_code, 400)

    def check_profiles(self, port):
        from playwright.sync_api import expect
        self.page.locator('[data-gw-tab=clash]').click()
        # The independent pool download is unavailable in a fresh data folder.
        expect(self.page.locator('#gw-tab-clash [data-download="clash.yaml"]')).to_be_disabled()
        self.assertTrue(self.app.gateway.token)
        expect(self.page.locator('#gw-tab-clash')).to_contain_text('workbench')
        no_session = self.gui.client.post('/api/gateway/profile', json=dict(kind='pac', port=port),
                                          headers={'X-Workbench-Token': ''})
        self.assertEqual(no_session.status_code, 403)
        for kind, filename in (('pac', 'gateway.pac'), ('clash', 'gateway.yaml')):
            old = self.gui.client.post('/api/gateway/profile', json=dict(kind=kind, port=self.port))
            self.assertEqual(old.status_code, 400)
            button = self.page.locator('#gw-local-' + kind)
            expect(button).to_be_enabled()
            with self.page.expect_download() as downloaded:
                response = self.action(button, 'profile', 200)
            self.assertEqual(response.request.post_data_json, dict(kind=kind, port=port))
            file = downloaded.value
            self.assertEqual(file.suggested_filename, filename)
            content = file.path().read_text(encoding='utf-8')
            for token in (self.app.gateway.token, self.app.token):
                self.assertFalse(token in content or token in response.text())
            self.assertEqual(response.json(), dict(text=content))
            self.assertEqual(content, gateway_recovery.local_profile(port, kind))
