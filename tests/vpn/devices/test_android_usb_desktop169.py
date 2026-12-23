"""Existing manual USB forward only. Loopback phone and temporary TLS certificates."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import android_usb
from proxy_workbench.desktop import host as desktop
from tests.vpn.devices import test_usb231
from tests.support import web_support


class DesktopUSB(unittest.TestCase):
    def setUp(self):
        self.phone = test_usb231.USBSession()
        self.addCleanup(self.phone.doCleanups)
        self.phone.setUp()
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'data'
        self.enterContext(patch.dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.data)))
        os.environ.pop('PROXY_WORKBENCH_VPN_PREVIEW', None)
        self.service = dict(host='owned.example.com', address='8.8.8.8', port=int(self.phone.args[3]))

    def launch(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            self.server = web_support.ServerFixture(self.data)
        self.addCleanup(self.server.close)

    def send(self, action, expected=200, **fields):
        response = self.server.client.post('/api/network-trust', json=dict(action=action, **fields))
        self.assertEqual(response.status_code, expected, response.text)
        for marker in (self.phone.key, self.service['host'], self.service['address'], 'PRIVATE'):
            self.assertNotIn(marker, response.text)
        return response.json()

    def review(self):
        return self.send('usb-review', **self.service)['revision']

    def test_strict_owner_review_no_automatic_action_or_replay(self):
        self.launch()
        with patch.object(android_usb.asyncio, 'open_connection', side_effect=AssertionError) as dial:
            for change in (dict(port=True), dict(port=5037), dict(port=80), dict(port=65536),
                           dict(host='https://owned.example.com/'), dict(address='127.0.0.1'),
                           dict(address='192.168.0.1'), dict(address='169.254.169.254')):
                self.send('usb-review', 409, **(self.service | change))
            for extra in ('serial', 'adb', 'phone_port', 'password', 'url'):
                self.send('usb-review', 400, **self.service, **{extra:'no'})
            token = self.review()
            approved = dict(revision=token, password=self.phone.key, confirm=True)
            for change in (dict(confirm=1), dict(port=self.service['port']), dict(host='other.example.com')):
                self.send('usb-check', 400, **(approved | change))
            self.send('usb-check', 409, **(approved | dict(password=self.phone.key + '\n')))
            self.send('usb-cancel', revision=token)
            self.send('usb-check', 409, **approved)
            token = self.review()
            latest = self.review()
            self.send('usb-check', 409, **(approved | dict(revision=token)))
            with patch.object(android_usb, 'time') as clock:
                clock.monotonic.return_value = time.monotonic() + 301
                self.send('usb-check', 409, **(approved | dict(revision=latest)))
            dial.assert_not_called()

    def test_actual_tls_redirect_and_bad_pairing(self):
        self.launch()

        def run(args, exit_code):
            token = self.review()
            fields = dict(revision=token, password=self.phone.key, confirm=True)
            result = self.send('usb-check', 409 if exit_code == 3 else 200, **fields)
            self.assertEqual(self.send('usb-check', 409, **fields), dict(code='stale_review'))
            return result

        self.phone.run_cli = run
        self.assertEqual(self.phone.exchange(302)['outcome'], 'http_error')
        self.assertEqual(len(self.phone.sent), 3)
        self.assertEqual(self.phone.exchange(None), dict(code='usb_pairing_failed'))
        self.assertEqual(self.phone.sent[-1], b'')

    def test_cancel_closes_in_flight_socket(self):
        self.launch()
        token = self.review()
        with ThreadPoolExecutor(1) as pool:
            result = pool.submit(self.send, 'usb-check', revision=token, password=self.phone.key, confirm=True)
            peer, _ = self.phone.listener.accept()
            with peer:
                peer.settimeout(3)
                self.assertIn(b'WorkbenchUSB ', peer.recv(4096))
                self.send('usb-review', 409, **self.service)
                self.send('usb-cancel', revision=token)
                self.assertEqual(peer.recv(1), b'')
            self.assertEqual(result.result(timeout=3), dict(outcome='cancelled'))

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_desktop_session_confirm_in_chrome(self):
        from playwright.sync_api import expect
        area = open_usb(self)
        page = area.page
        for label, key in [('Computer port', 'port'), ('Approved HTTPS hostname', 'host'),
                           ('Approved public IPv4', 'address')]:
            area.get_by_label(label).fill(str(self.service[key]))
        password = area.get_by_label('Session password')
        expect(password).to_have_attribute('type', 'password')
        button = area.get_by_role('button', name='Check once')
        status = area.get_by_role('status')
        password.fill(self.phone.key + 'x')
        button.click()
        expect(status).to_contain_text('43-character password')
        expect(password).to_have_value('')
        dialogs = []
        password.fill(self.phone.key)
        page.once('dialog', lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
        button.click()
        expect(status).to_have_text('Cancelled')
        expect(password).to_have_value('')
        self.assertIsNone(self.gui.app._network_trust.usb.review)
        self.assertNotIn(self.phone.key, dialogs[0])
        for item in self.service.values():
            self.assertIn(str(item), dialogs[0])

        def run(args, code):
            password.fill(self.phone.key)
            page.once('dialog', lambda dialog: dialog.accept())
            button.click()
            expect(status).to_contain_text('HTTPS available · HTTP 204')
            expect(password).to_have_value('')
            self.assertNotIn(self.phone.key, area.inner_text())

        self.phone.run_cli = run
        self.phone.exchange(204)
        self.assertEqual(len(self.phone.sent), 3)
        password.fill(self.phone.key)
        page.once('dialog', lambda dialog: dialog.accept())
        button.click()
        expect(area.get_by_role('button', name='Cancel')).to_be_visible()
        peer, _ = self.phone.listener.accept()
        with peer:
            peer.settimeout(4)
            self.assertIn(b'WorkbenchUSB ', peer.recv(4096))
            area.get_by_role('button', name='Cancel').click()
            expect(status).to_have_text('Cancelled')
            self.assertEqual(peer.recv(1), b'')
        self.assertIsNone(self.gui.app._network_trust.thread)
        for file in self.data.rglob('*'):
            if file.is_file():
                self.assertNotIn(self.phone.key.encode(), file.read_bytes())


def open_usb(case):
    """Start an isolated Desktop session and open the USB card."""
    from playwright.sync_api import sync_playwright
    case.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
    case.enterContext(patch.object(desktop.PlatformObserver, 'start'))
    ready = threading.Event()
    adopt = desktop.DesktopHost.adopt

    def capture(host, server):
        adopt(host, server)
        case.gui = server
        ready.set()

    case.enterContext(patch.object(desktop.DesktopHost, 'adopt', capture))
    worker = case.enterContext(ThreadPoolExecutor(1))
    old_mask = os.umask(0o077)
    case.addCleanup(os.umask, old_mask)
    result = worker.submit(desktop.main, ['--data', str(case.data), '--no-browser', '--no-tray',
                                          '--no-api', '--no-gateway'])
    if not ready.wait(8):
        case.fail(str(result.result(timeout=1)))
    case.addCleanup(result.result, timeout=5)
    case.addCleanup(case.gui.shutdown)
    url = f'http://127.0.0.1:{case.gui.server_port}/'
    pw = case.enterContext(sync_playwright())
    chrome = pw.chromium.launch(channel='chrome', headless=True, args=[
        '--disable-background-networking', '--disable-sync', '--disable-component-update',
        '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
    case.addCleanup(chrome.close)
    page = chrome.new_page(locale='en-US', service_workers='block')
    page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
    page.set_default_timeout(7000)
    page.goto(url + '#sources')
    page.once('dialog', lambda dialog: dialog.accept())
    page.get_by_role('button', name='Show VPN setup for this session').click()
    area = page.locator('#android-usb')
    area.get_by_text('Check Android over USB', exact=True).click()
    return area
