"""Desktop PAC on an isolated local server, encrypted fixture and synthetic HTTP proxy."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
import socket
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.network import system_proxy_gateway
from tests.proxies.own import test_broker_serve168 as fixture
from tests.support import web_support


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class DesktopPAC(unittest.TestCase):
    free_port = staticmethod(fixture.Serve.free_port)

    def setUp(self):
        fixture.Serve.setUp(self)  # includes the offline socket guard
        self.web = web_support.ServerFixture(self.data)
        self.addCleanup(self.web.close)
        self.desk = self.web.app.personal
        self.desk._factory = lambda: None
        self.post(dict(password=fixture.PASSWORD), route='vault-unlock')
        self.file = self.data / 'corporate-pac' / 'proxy.pac'
        self.file.parent.mkdir(mode=0o700)
        self.proxy = f'private.invalid:{self.upstream.getsockname()[1]}'
        self.pin = self.write(f'if (dnsDomainIs(host, ".owned.example")) return "PROXY {self.proxy}";')
        self.request = dict(action='preview', ids=[self.select[1]], expected_accesses=[['file', int(self.select[3])]],
                            confirm_sha256=self.pin, confirm_owned_host=['app.owned.example'], seconds=60)

    def write(self, rule):
        raw = f'\ufefffunction FindProxyForURL(url, host) {{\r\n{rule}\r\n}}'.encode()
        self.file.write_bytes(raw)
        self.file.chmod(0o600)
        return hashlib.sha256(raw).hexdigest()

    def post(self, payload, status=200, route='corporate-pac'):
        response = self.web.client.post('/api/personal/' + route, json=payload)
        self.assertEqual(response.status_code, status, response.text)
        for marker in ('local-test-secret', fixture.PASSWORD, str(self.data), 'FindProxyForURL', 'owned.example'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def approve(self):
        reply = self.post(self.request)
        self.assertFalse(reply['applied'])
        self.assertTrue(reply['upstream_pinned'])
        self.assertEqual(reply['account']['proxy'], 'http://' + self.proxy)
        self.assertEqual(reply['rows'], [dict(position=1, rule_line=2, action='allow')])
        self.assertEqual(reply['pac_sha256'], self.pin)
        return dict(self.request, action='start', review=reply['review'], confirm=True, confirm_pac=True)

    def test_strict_offline_review_and_consent(self):
        self.assertIn('/corporate-pac.js', self.web.client.get('/').text)
        self.assertIn('/api/personal/corporate-pac', self.web.client.get('/corporate-pac.js').text)
        account, = self.post(dict(action='status'))['accounts']
        self.assertEqual(account['proxy'], 'http://' + self.proxy)
        with patch.object(self.desk, '_open_listener') as start, patch.object(personal_check, 'resolve_address') as dns:
            for change in (dict(path=str(self.file)), dict(pac_url='https://invalid.local/'),
                           dict(approved_proxy=account['proxy']), dict(confirm_sha256='0'*64), dict(hard_limit=False),
                           dict(ids=[]), dict(seconds=True), dict(seconds=901), dict(expected_accesses=[['file', True]])):
                self.post(dict(self.request, **change), 400)
            for names in ([], [1], ['*.owned.example'], ['127.0.0.1'], ['App.owned.example'],
                          ['app.owned.example'] * 2, ['app.owned.example', 'outside.example'],
                          [f'a{i}.owned.example' for i in range(65)]):
                self.post(dict(self.request, confirm_owned_host=names), 400)
            for change in (dict(confirm=False), dict(confirm_pac=1), dict(review='bad'), dict(seconds=300),
                           dict(confirm_owned_host=['other.owned.example'])):
                self.post(dict(self.approve(), **change), 400)
            self.post(self.approve(), 400, route='connect')
            stale = self.approve()
            self.post({}, route='vault-lock')
            self.post(dict(password=fixture.PASSWORD), route='vault-unlock')
            self.post(stale, 400)
            for rule in ('return "DIRECT";', 'return "PROXY other.example:80";',
                         f'if (isResolvable(host)) return "PROXY {self.proxy}";',
                         f'if (shExpMatch(url, "*")) return "PROXY {self.proxy}";'):
                self.post(dict(self.request, confirm_sha256=self.write(rule)), 400)
            dns.assert_not_called()
            start.assert_not_called()

    def test_private_file_and_changed_review(self):
        approval = self.approve()
        saved = self.file.rename(self.file.with_suffix('.saved'))
        self.file.write_bytes(saved.read_bytes())
        self.file.chmod(0o600)
        self.assertEqual(self.post(approval, 409)['code'], 'preview_expired')
        if os.name == 'posix':
            self.file.chmod(0o644)
            self.post(self.request, 400)
            self.file.chmod(0o600)
            self.file.parent.chmod(0o755)
            self.post(self.request, 400)
            self.file.parent.chmod(0o700)
            self.file.rename(self.file.with_suffix('.new'))
            self.file.symlink_to(saved)
            self.post(self.request, 400)
        self.assertIsNone(self.desk.listener)

    def test_exact_connect_and_revocation_even_without_ui(self):
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1') as dns:
            active = self.post(self.approve())['active']
            self.assertEqual(self.post(dict(action='status'))['active']['listener'], active['listener'])
            self.assertRegex(active['url'], r'^http://127\.0\.0\.1:[1-9][0-9]{0,4}$')
            address = ('127.0.0.1', int(active['url'].rsplit(':', 1)[1]))
            listener = self.desk.listener
            with socket.create_connection(address, timeout=3) as client:
                client.sendall(b'CONNECT other.owned.example:443 HTTP/1.1\r\nHost: other.owned.example\r\n\r\n')
                self.assertTrue(client.recv(1024).startswith(b'HTTP/1.1 403'))
            dns.assert_not_called()
            with socket.create_connection(address, timeout=3) as client:
                client.sendall(b'CONNECT app.owned.example:443 HTTP/1.1\r\nHost: app.owned.example\r\n\r\n')
                with self.upstream.accept()[0] as peer:
                    peer.settimeout(3)
                    with peer.makefile('rb') as lines:
                        self.assertEqual(lines.readline(), b'CONNECT app.owned.example:443 HTTP/1.1\r\n')
                        while (line := lines.readline()) and line != b'\r\n':
                            pass
                        peer.sendall(b'HTTP/1.1 200 OK\r\n\r\n')
                        self.assertTrue(client.recv(1024).startswith(b'HTTP/1.1 200'))
                        self.file.write_bytes(self.file.read_bytes() + b' ')
                        for sock in (client, peer):
                            try:
                                self.assertEqual(sock.recv(1), b'')
                            except ConnectionResetError:
                                pass
            dns.assert_awaited_once()
            self.assertEqual(dns.await_args.args[0].canonical, 'http://' + self.proxy)
            listener.thread.join(4)
            self.assertFalse(listener.thread.is_alive())
            self.assertIsNone(self.post({}, route='listener-status')['listener'])

    def test_loss_of_file_vault_closes_without_polling(self):
        self.post(self.approve())
        listener = self.desk.listener
        vault = self.desk._file.path
        vault.rename(vault.with_suffix('.offline'))
        listener.thread.join(4)
        self.assertFalse(listener.thread.is_alive())
        self.assertIsNone(self.post({}, route='listener-status')['listener'])
        self.assertIsNone(self.desk._file)

    def test_stop_instance_and_expiry(self):
        os_vault = self.enterContext(patch.object(self.desk, '_factory', return_value=None))
        request = self.approve()
        active = self.post(request)['active']
        stop = dict(action='stop', listener=active['listener'], confirm=True)
        self.post(dict(stop, listener='wrong'), 400)
        self.assertTrue(self.post(stop)['stopped'])
        os_vault.assert_not_called()
        self.post(request, 400)
        self.request['seconds'] = 1
        self.post(self.approve())
        self.post(stop, 400)
        listener = self.desk.listener
        listener.thread.join(4)
        self.assertFalse(listener.thread.is_alive())
        self.assertIsNone(self.post({}, route='listener-status')['listener'])

    def test_interrupted_probe_cannot_publish_or_stop_a_replacement(self):
        waiting, release = threading.Event(), threading.Event()

        def probe(port):
            waiting.set()
            release.wait(5)

        with patch.object(system_proxy_gateway._Selection, 'probe', side_effect=probe), ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.post, self.approve(), 400)
            self.assertTrue(waiting.wait(3))
            self.assertIsNone(self.post({}, route='listener-status')['listener']['url'])
            self.post({}, route='disconnect')
            replacement = self.post(dict(ids=self.request['ids'], confirm=True), route='connect')['listener']
            release.set()
            self.assertEqual(result.result()['code'], 'unavailable')
        self.assertEqual(self.post({}, route='listener-status')['listener'], replacement)
        self.post({}, route='disconnect')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_browser_consent_and_stop(self):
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
        panel.get_by_role('button', name='Check port and accounts').click()
        panel.get_by_role('combobox').select_option(index=1)
        panel.get_by_label('Approved PAC SHA-256').fill(self.pin)
        panel.locator('textarea').fill('app.owned.example')
        panel.get_by_role('button', name='Review offline').click()
        expect(panel).to_contain_text('CONNECT app.owned.example:443')
        start = panel.get_by_role('button', name='Open CONNECT port')
        expect(start).to_be_disabled()
        panel.get_by_role('checkbox').check()
        start.click()
        expect(panel).to_contain_text('http://127.0.0.1:')
        panel.get_by_role('button', name='Close this port').click()
        expect(panel).to_contain_text('Port closed.')
        self.assertIsNone(self.desk.listener)
