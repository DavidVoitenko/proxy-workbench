"""Desktop mutual Kerberos via the loopback API, synthetic SSPI and test TLS."""
import base64
import os
import socket
import ssl
import unittest
from urllib.parse import urlsplit

from tests.network.corporate import (
    test_corporate201 as cli, test_corporate212 as exchange, test_personalpac202 as desktop,
)


class DesktopMutual(unittest.TestCase):
    post = desktop.DesktopKerberos.post
    approve = desktop.DesktopKerberos.approve
    request = desktop.DesktopKerberos.request
    initialize = exchange.KerberosExchange.initialize

    def setUp(self):
        desktop.DesktopKerberos.setUp(self)
        self.preview.update(require_kerberos_mutual=True)
        self.server.reply = exchange.OK
        self.inputs = []
        self.steps = [(exchange.CONTINUE, cli.TOKEN, 0), (0, b'', 2)]
        self.dll.InitializeSecurityContextW.side_effect = self.initialize

    def start(self):
        reply = self.post(self.approve())
        active = reply['active']
        self.assertIs(active['require_kerberos_mutual'], True)
        self.assertEqual(active['mutual_checks'], dict(verified=0, failed=0))
        self.local = ('127.0.0.1', urlsplit(active['url']).port)
        self.local_auth = base64.b64encode(('workbench:' + reply['local_key']).encode())
        self.secret = reply['local_key']
        self.binding = active['listener']

    def status(self, verified, failed):
        reply = self.post(dict(action='status'))
        self.assertNotIn(self.secret, str(reply))
        self.assertNotIn(base64.b64encode(exchange.FINAL).decode(), str(reply))
        active = reply['active']
        self.assertEqual(active['listener'], self.binding)
        self.assertIs(active['require_kerberos_mutual'], True)
        self.assertEqual(active['mutual_checks'], dict(verified=verified, failed=failed))

    def test_exact_mode_required_in_review_and_start(self):
        for value in (1, 0, 'true', [], None):
            self.post(dict(self.preview, require_kerberos_mutual=value), 400)
        self.assertIs(self.post(self.preview)['require_kerberos_mutual'], True)
        strict = self.approve()
        self.post(dict(strict, require_kerberos_mutual=False), 400)
        self.post(strict, 400)  # consumed
        missing = self.approve()
        del missing['require_kerberos_mutual']
        self.post(missing, 400)
        self.preview['require_kerberos_mutual'] = False
        self.post(dict(self.approve(), require_kerberos_mutual=True), 400)
        self.loader.assert_not_called()
        self.resolve.assert_not_called()
        self.assertIsNone(self.desk.listener)

    def test_strict_listener_verifies_each_connect_and_denies_early_data(self):
        relays = []

        class Capture(cli._Proxy):
            def handle(self):
                super().handle()
                relays.append(self.server.relay)

        self.server.RequestHandlerClass = Capture
        self.start()
        self.request(b'407', auth=False)
        self.request(b'403', host='other.team.example')
        self.status(0, 0)
        self.dll.AcquireCredentialsHandleW.assert_not_called()
        with self.request(b'200') as client:
            client.sendall(b'marker')
            self.assertEqual(client.recv(6), b'marker')
        self.status(1, 0)
        # Reuse the port but never the first tunnel's verified identity.
        self.steps.extend([(exchange.CONTINUE, cli.TOKEN, 0), (0, b'', 0)])
        with socket.create_connection(self.local, timeout=3) as client:
            client.sendall(f'CONNECT {cli.OWNER}:443 HTTP/1.1\r\nHost: {cli.OWNER}:443\r\n'.encode() +
                           b'Proxy-Authorization: Basic ' + self.local_auth + b'\r\n\r\nSECRET')
            with client.makefile('rb') as stream:
                response = stream.read()
        self.assertTrue(response.startswith(b'HTTP/1.1 502 '), response)
        self.assertEqual(response.split(b'\r\n\r\n')[1], b'kerberos_mutual_not_verified')
        self.status(1, 1)
        self.server.reply = cli.SUCCESS  # HTTP 200 without a service token
        self.steps.append((exchange.CONTINUE, cli.TOKEN, 0))
        self.request(b'502')
        self.status(1, 2)
        # The single-threaded proxy has finished both previous connections.
        self.assertEqual(relays[:2], [b'marker', b''])
        self.assertEqual([x[1:] for x in self.inputs],
                         [(desktop.SPN, 0x802, None), (desktop.SPN, 0x802, exchange.FINAL)] * 2 +
                         [(desktop.SPN, 0x802, None)])
        self.assertEqual(len(self.server.requests), 6)
        for head in self.server.requests:
            self.assertNotIn(self.local_auth, head)
            self.assertNotIn(b'SECRET', head)
        self.assertEqual(self.dll.DeleteSecurityContext.call_count, 3)
        self.post(dict(action='stop', listener=self.binding, confirm=True))
        self.start()
        self.status(0, 0)

    def test_untrusted_tls_rejected_before_credentials(self):
        self.trust.return_value = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.start()
        self.request(b'502')
        self.status(0, 1)
        self.assertEqual(self.server.requests, [])
        self.dll.AcquireCredentialsHandleW.assert_not_called()

    def test_changed_live_grant_cannot_weaken_listener(self):
        self.start()
        self.desk.listener.gateway._grant_guard.require_mutual = False
        self.request(b'502')
        self.resolve.assert_not_called()
        self.assertEqual(self.server.requests, [])
        self.dll.AcquireCredentialsHandleW.assert_not_called()
        self.assertTrue(self.post(dict(action='status'))['ended'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_strict_consent_live_failures_and_refresh(self):
        from playwright.sync_api import expect, sync_playwright

        base = f'http://127.0.0.1:{self.web.server.server_port}/'
        pw = self.enterContext(sync_playwright())
        browser = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(base + '#gateway')
        panel = page.locator('#corporate-pac')
        refresh = panel.get_by_role('button', name='Check port and accounts')
        refresh.click()
        panel.get_by_role('button', name='Windows Kerberos').click()
        panel.get_by_label('Approved HTTPS proxy').fill(self.preview['approved_proxy'])
        panel.get_by_label('Exact service name').fill(desktop.SPN)
        mode = panel.get_by_label('Require mutual Kerberos authentication')
        expect(mode).not_to_be_checked()
        mode.check()
        panel.get_by_label('Approved PAC SHA-256').fill(self.preview['confirm_sha256'])
        panel.get_by_label('Your DNS names').fill(cli.OWNER + '\n' + desktop.DIRECT)
        panel.get_by_label('Specify DIRECT exceptions').check()
        panel.get_by_label('Repeat only the names').fill(desktop.DIRECT)
        panel.get_by_role('button', name='Review offline').click()
        panel.get_by_label(cli.OWNER).check()
        panel.get_by_label(desktop.DIRECT).check()
        panel.get_by_label('I control these names').check()
        start = panel.get_by_role('button', name='Open CONNECT port')
        expect(start).to_be_disabled()
        panel.get_by_label('Mutual Kerberos authentication is required').check()
        start.click()
        expect(panel).to_contain_text('Waiting for a proxied CONNECT')
        key = panel.get_by_label('Local Basic key').input_value()
        with desktop.DesktopKerberos.connect(self, key, panel.locator('code').first.inner_text()) as client:
            client.sendall(b'marker')
            self.assertEqual(client.recv(6), b'marker')
        self.server.reply = cli.SUCCESS
        self.steps.append((exchange.CONTINUE, cli.TOKEN, 0))
        self.request(b'502')
        expect(panel).to_contain_text('1 verified, 1 failed')
        expect(panel).to_contain_text('A tunnel was blocked')
        refresh.click()
        expect(panel.get_by_label('Local Basic key')).to_have_count(0)
        expect(panel).to_contain_text('1 verified, 1 failed')
        panel.get_by_role('button', name='Close this port').click()
        expect(panel).to_contain_text('Port closed.')
