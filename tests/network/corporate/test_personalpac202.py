"""Desktop PAC via real loopback HTTP and TLS with synthetic Windows SSPI."""
import base64
import hashlib
import os
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from proxy_workbench.network.corporate import pac_port as port
from tests.network.corporate import test_corporate201 as cli
from tests.support import web_support

DIRECT = 'files.team.example'
OTHER = 'second.team.example'
SPN = 'HTTP/' + cli.PROXY


class DesktopKerberos(unittest.TestCase):
    request = cli.CorporateKerberos.request

    def setUp(self):
        # Reuse the CLI's loopback-only guard, test CA, TLS proxy and mock secur32.
        cli.CorporateKerberos.setUp(self)
        self.windows = self.enterContext(patch.object(port, '_windows', return_value=True))
        self.web = web_support.ServerFixture(self.data)
        self.addCleanup(self.web.close)
        self.desk = self.web.app.personal
        self.desk._factory = lambda: None
        self.file = self.data / 'corporate-pac' / 'proxy.pac'
        self.file.parent.mkdir(mode=0o700)
        self.file.write_text('function FindProxyForURL(url, host) {\n'
                             f'if (host === "{DIRECT}") return "DIRECT";\n'
                             f'return "HTTPS {self.address}";\n}}', encoding='ascii')
        self.file.chmod(0o600)
        self.preview = dict(action='preview', approved_proxy='https://' + self.address, confirm_kerberos_spn=SPN,
                            confirm_sha256=hashlib.sha256(self.file.read_bytes()).hexdigest(),
                            confirm_owned_host=[cli.OWNER, DIRECT, OTHER], pac_direct_positions=[2], seconds=45)

    def post(self, payload, status=200, route='corporate-pac'):
        response = self.web.client.post('/api/personal/' + route, json=payload)
        self.assertEqual(response.status_code, status, response.text)
        for marker in (cli.OWNER, DIRECT, OTHER, str(self.data), 'FindProxyForURL', cli.TOKEN.decode(),
                       base64.b64encode(cli.TOKEN).decode()):
            self.assertNotIn(marker, response.text)
        return response.json()

    def approve(self):
        reply = self.post(self.preview)
        self.assertFalse(reply['applied'])
        self.assertEqual([row['route'] for row in reply['rows']], ['proxy', 'direct', 'proxy'])
        self.assertEqual(reply['account'], dict(proxy='https://' + self.address, spn=SPN))
        self.assertNotIn(cli.OWNER, repr(self.desk._pac_review))
        payload = dict(self.preview, action='start', confirm=True, confirm_pac=True, confirm_kerberos=True,
                       review=reply['review'], pac_confirm_proxy_positions=[1, 3])
        payload['pac_confirm_direct_positions'] = payload.pop('pac_direct_positions')
        return payload

    def test_exact_offline_consent_and_no_fallback(self):
        self.windows.return_value = False
        self.assertFalse(self.post(dict(action='status'))['kerberos'])
        self.post(self.preview, 400)
        self.windows.return_value = True
        for changes in (dict(confirm_kerberos_spn=SPN + ':443'), dict(confirm_kerberos_spn=SPN.upper()),
                        dict(approved_proxy='http://' + self.address), dict(approved_proxy='https://user@' + self.address),
                        dict(password='forbidden'), dict(ids=['file']), dict(confirm_sha256='0'*64),
                        dict(confirm_owned_host=[DIRECT], pac_direct_positions=[1]), dict(pac_direct_positions=[3])):
            self.post(dict(self.preview, **changes), 400)
        for changes in (dict(confirm_kerberos=1), dict(confirm_pac=False), dict(confirm=False),
                        dict(confirm_owned_host=[OTHER, DIRECT, cli.OWNER]), dict(seconds=50),
                        dict(pac_confirm_proxy_positions=[True, 3]), dict(pac_confirm_proxy_positions=[1]),
                        dict(pac_confirm_proxy_positions=[1, 2, 3]), dict(pac_confirm_direct_positions=[])):
            self.post(dict(self.approve(), **changes), 400)
        stale = self.approve()
        saved = self.file.rename(self.file.with_suffix('.saved'))
        self.file.write_bytes(saved.read_bytes())
        self.file.chmod(0o600)
        self.post(stale, 409)
        self.loader.assert_not_called()
        self.loader.side_effect = OSError('synthetic')
        self.assertEqual(self.post(self.approve(), 400)['code'], 'windows_sspi_required')
        self.resolve.assert_not_called()
        self.dll.AcquireCredentialsHandleW.assert_not_called()
        self.assertIsNone(self.desk.listener)

    def connect(self, key, url):
        self.local = ('127.0.0.1', urlsplit(url).port)
        self.local_auth = base64.b64encode(('workbench:' + key).encode())
        self.request(b'407', auth=False)
        self.request(b'403', host='other.team.example')
        self.resolve.assert_not_called()
        client = self.request(b'200')
        self.assertEqual(self.dll.InitializeSecurityContextW.call_args.args[2], SPN)
        self.assertEqual(self.dll.AcquireCredentialsHandleW.call_args.args[1], 'Kerberos')
        self.assertIn(cli.AUTH, self.server.requests[1])
        self.assertNotIn(self.local_auth, self.server.requests[1])
        return client

    def test_key_only_at_start_and_revocation_without_browser(self):
        start = self.approve()
        reply = self.post(start)
        listener = self.desk.listener
        self.post(start, 409)
        self.desk._refresh_listener_limit()
        self.assertEqual(listener.slots.snapshot()['limit'], 4)
        status = self.post(dict(action='status'))
        self.assertEqual(status['active']['direct_count'], 1)
        self.assertNotIn('local_key', status)
        self.assertNotIn(reply['local_key'], repr(self.post({}, route='listener-status')))
        self.dll.AcquireCredentialsHandleW.assert_not_called()
        client = self.connect(reply['local_key'], status['active']['url'])
        (self.data / 'denylist.txt').write_text('https://blocked.team.example:443\n')
        self.assertEqual(client.recv(1), b'')
        listener.thread.join(4)
        self.assertFalse(listener.thread.is_alive())
        self.assertIsNone(self.post({}, route='listener-status')['listener'])
        self.post(start, 400)

    def test_generic_disconnect_and_expiry_do_not_follow_replacement(self):
        active = self.post(self.approve())['active']
        self.post({}, route='disconnect')
        self.assertIsNone(self.desk.listener)
        self.preview['seconds'] = 1
        self.post(self.approve())
        listener = self.desk.listener
        self.post(dict(action='stop', listener=active['listener'], confirm=True), 400)
        listener.thread.join(4)
        self.assertFalse(listener.thread.is_alive())
        self.assertIsNone(self.post({}, route='listener-status')['listener'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_each_name_key_once_and_stop(self):
        from playwright.sync_api import expect, sync_playwright
        url = f'http://127.0.0.1:{self.web.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        page.goto(url + '#gateway')
        panel = page.locator('#corporate-pac')
        refresh = panel.get_by_role('button', name='Check port and accounts')
        refresh.click()
        panel.get_by_role('button', name='Windows Kerberos').click()
        panel.get_by_label('Approved HTTPS proxy').fill(self.preview['approved_proxy'])
        panel.get_by_label('Exact service name').fill(SPN)
        panel.get_by_label('Approved PAC SHA-256').fill(self.preview['confirm_sha256'])
        panel.get_by_label('Your DNS names').fill('\n'.join(self.preview['confirm_owned_host']))
        panel.get_by_label('Specify DIRECT exceptions').check()
        panel.get_by_label('Repeat only the names').fill(DIRECT)
        panel.get_by_role('button', name='Review offline').click()
        expect(panel.locator('li strong')).to_have_text(['HTTPS', 'DIRECT', 'HTTPS'])
        start = panel.get_by_role('button', name='Open CONNECT port')
        for name in ['I control these names', cli.OWNER, DIRECT, OTHER, 'I authorize my current Windows']:
            expect(start).to_be_disabled()
            panel.get_by_role('checkbox', name=name).check()
        self.loader.assert_not_called()
        start.click()
        key = panel.get_by_label('Local Basic key').input_value()
        self.connect(key, panel.locator('code').first.inner_text())
        expect(panel).not_to_contain_text(cli.OWNER)
        expect(panel).not_to_contain_text(base64.b64encode(cli.TOKEN).decode())
        page.route('**/api/personal/corporate-pac', lambda route: route.abort(), times=1)
        expect(panel.get_by_label('Local Basic key')).to_have_count(0)
        expect(panel).to_contain_text('To get a new local Basic key')
        refresh.click()
        expect(panel).to_contain_text('To get a new local Basic key')
        expect(panel).to_contain_text(SPN)
        expect(panel.locator('input')).to_have_count(0)
        panel.get_by_role('button', name='Close this port').click()
        expect(panel).to_contain_text('Port closed.')
        self.assertIsNone(self.desk.listener)
