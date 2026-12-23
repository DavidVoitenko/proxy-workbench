"""Private UDP evidence in the Desktop list. Disposable vault, loopback only."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from tests.base import test_udp179 as previous

udp = previous.udp


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class VerifyUdp(unittest.TestCase):
    free_port = staticmethod(previous.Renewal.free_port)
    setUp = previous.Renewal.setUp
    open_desk = previous.Renewal.open_desk
    datagram = previous.Renewal.datagram
    upstream_control = previous.Renewal.upstream_control
    measure = previous.Renewal.measure
    associate = previous.Renewal.associate
    post = previous.Renewal.post
    begin = previous.Renewal.begin

    def row(self):
        listing = self.post('list')
        row, = [item for item in listing['items'] if item['id'] == self.select[1]]
        return row

    def refuse(self):
        with self.upstream.accept()[0] as peer, peer.makefile('rb') as lines:
            peer.settimeout(3)
            self.assertEqual(lines.read(3), b'\x05\x01\x02')
            peer.sendall(b'\x05\x02')
            self.assertEqual(lines.read(24), b'\x01\x04test\x11local-test-secret')
            peer.sendall(b'\x01\x00')
            self.assertEqual(lines.read(10), udp.ASSOCIATE + bytes(6))
            peer.sendall(b'\x05\x07\x00\x01' + bytes(6))

    def test_bad_reply_does_not_decide_support_and_stop_beats_a_late_success(self):
        self.assertEqual(self.row()['status'], 'passed')
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure, bad=True)
            self.post('connect-udp', self.start, status=400)
            probe.result()
            self.assertNotIn('udp_history_until', self.row())
            attempt = pool.submit(self.post, 'connect-udp', self.start, status=400)
            with self.upstream_control():
                data, source = self.relay.recvfrom(1024)
                self.post('disconnect')
                self.relay.sendto(udp.ECHO + udp.vpn_udp._reply(data[10:], udp.KEY, time.time()), source)
                attempt.result()
        self.assertNotIn('udp_history_until', self.row())

    def test_refusal_expires_on_vault_lock_and_never_grants_access(self):
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.refuse)
            self.post('connect-udp', self.start, status=400)
            probe.result()
        row = self.row()
        self.assertNotIn('udp_echo_at', row)
        self.assertLessEqual(row['udp_refused_at'], time.time())
        self.assertIsNone(self.post('listener-status')['listener'])
        self.post('vault-lock')
        self.post('vault-unlock', dict(password=udp.broker.PASSWORD))
        self.assertNotIn('udp_history_until', self.row())

    def test_new_echo_configuration_or_account_check_drops_the_old_date(self):
        measured = self.begin()['udp']
        self.post('disconnect')
        self.assertEqual(self.row()['udp_echo_at'], measured['measured_at'])
        with patch.dict(os.environ, PROXY_WORKBENCH_UDP_ECHO_KEY=bytes(reversed(range(32))).hex()):
            self.assertNotIn('udp_history_until', self.row())
        self.assertNotIn('udp_history_until', self.row())
        self.begin()
        self.post('disconnect')
        desk = self.server.app.personal
        with patch.object(udp.personal_check, 'check_one', return_value=udp.broker.PASSED):
            self.post('check', dict(ids=self.start['ids'], target=udp.broker.TARGET))
            desk.worker.join(3)
        self.assertNotIn('udp_history_until', self.row())

    def test_refused_renewal_preserves_success_until_credentials_change(self):
        measured = self.begin()['udp']
        self.approval.measurements._last_send = 0
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.refuse)
            self.post('extend-udp', self.request, status=400)
            probe.result()
        self.assertEqual(self.post('listener-status')['listener']['udp']['expires_at'], measured['expires_at'])
        self.post('disconnect')
        row = self.row()
        self.assertEqual(row['udp_echo_at'], measured['measured_at'])
        self.assertGreaterEqual(row['udp_refused_at'], row['udp_echo_at'])
        store = self.server.app.personal._store('file')
        ref = store.require(row['id']).secret_ref
        store.vault.stage(ref, replace(store.vault.get(ref), password='another synthetic password'))
        store.vault.mark_ready(ref)
        self.assertNotIn('udp_history_until', self.row())

    def test_listener_expiry_keeps_only_the_historical_date(self):
        measured = self.begin(1)['udp']
        self.gateway.thread.join(4)
        self.assertIsNone(self.post('listener-status')['listener'])
        self.assertEqual(self.row()['udp_echo_at'], measured['measured_at'])
        with patch.object(time, 'time', return_value=measured['limit_at']):
            self.assertNotIn('udp_history_until', self.row())
        self.assertNotIn('udp_history_until', self.row())

    def test_renewal_and_new_policy(self):
        self.begin()
        self.approval.measurements._last_send = 0
        with ThreadPoolExecutor(1) as pool:
            probe = pool.submit(self.measure)
            new = self.post('extend-udp', self.request)['listener']['udp']
            probe.result()
        self.post('disconnect')
        row = self.row()
        self.assertEqual(row['udp_echo_at'], new['measured_at'])
        self.assertEqual(row['udp_history_until'], new['limit_at'])
        (self.data / 'denylist.txt').write_text(f'socks5://{udp.TARGET}:4322\n')
        self.assertNotIn('udp_history_until', self.row())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_desktop_signed_echo_one_application_stop_and_explicit_refusal(self):
        from playwright.sync_api import expect, sync_playwright
        browser = self.enterContext(sync_playwright()).chromium.launch(
            channel='chrome', headless=True, args=['--disable-background-networking', '--disable-sync',
                '--disable-component-update', '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                '--no-proxy-server'])
        self.addCleanup(browser.close)
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        page = browser.new_page(locale='en-US', service_workers='block')
        page.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page.set_default_timeout(10000)
        page.goto(base + '#sources')
        page.on('dialog', lambda dialog: dialog.accept())
        root = page.locator('#personal-proxies')
        root.get_by_role('button', name='My proxies', exact=True).click()
        row = root.locator('tbody tr').filter(has_text='socks5://owned.invalid')
        expect(row).to_have_count(1)
        expect(row).not_to_contain_text('Last signed UDP echo')
        row.get_by_role('checkbox').first.check()
        panel = root.locator('#personal-udp')

        def launch(responder):
            panel.locator('summary').click()
            panel.locator('input[type=text]').fill(self.options[1])
            panel.get_by_role('checkbox').check()
            with ThreadPoolExecutor(1) as pool:
                reply = pool.submit(responder)
                with page.expect_response(lambda r: r.url.endswith('/api/personal/connect-udp')) as result:
                    panel.get_by_role('button', name='Verify and start UDP').click()
                reply.result()
            return result.value

        listener = launch(self.measure).json()['listener']
        expect(root).to_contain_text(listener['url'])
        client = self.datagram()
        _, _, addr = self.associate(int(listener['url'].rsplit(':', 1)[1]), client.getsockname())
        packet = udp.APP + b'owned application'
        client.sendto(udp.ECHO + b'wrong port', addr)
        client.sendto(packet, addr)
        data, source = self.relay.recvfrom(1024)
        self.assertEqual(data, packet)
        self.relay.sendto(packet, source)
        self.assertEqual(client.recvfrom(1024), (packet, addr))
        root.get_by_role('button', name='Stop private gateway').click()
        expect(row).to_contain_text('Last signed UDP echo')
        expect(root).not_to_contain_text(listener['url'])
        stamp = listener['udp']['measured_at']
        self.assertEqual(datetime.fromisoformat(row.locator('time').first.get_attribute('datetime')),
                         datetime.fromtimestamp(stamp, timezone.utc))
        expect(panel.get_by_role('checkbox', include_hidden=True)).not_to_be_checked()
        self.assertEqual(launch(self.refuse).status, 400)
        expect(row).to_contain_text('Proxy refused UDP ASSOCIATE')
        expect(row).to_contain_text('Last signed UDP echo')
        expect(root.locator('tbody tr').filter(has_text='http://private.invalid')).not_to_contain_text('UDP')
        self.assertIsNone(self.post('listener-status')['listener'])
        self.assertNotIn('local-test-secret', root.inner_html())
