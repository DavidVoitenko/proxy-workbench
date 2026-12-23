"""Compare only adjacent accepted owner reports. Disposable loopback TLS and Chrome."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import wake as vpn_wake
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.reach import Reach
from tests.vpn.sharing import test_devices228 as devices
from tests.vpn import test_reach_variants169 as variants


class Comparison(unittest.TestCase):
    ports = (8443, 8444, 8445)
    peer = '127.0.0.1'

    def setUp(self):
        self.now = 0
        self.ledger = Reach(clock=lambda: self.now, monotonic=lambda: self.now)

    def desktop(self):
        return self.ledger.status(desktop=True)

    def begin(self, ports=ports):
        issued = self.ledger.issue(ports=ports)
        self.assertNotIn('previous_entries', issued)
        challenge = self.ledger.begin(issued['ticket'], variants=True, peer=self.peer)
        self.assertNotIn('previous_entries', self.desktop())
        proofs = [self.ledger.proof(issued['id'], port, self.peer) for port in ports[1:]]
        return issued, dict(challenge=challenge, proofs=proofs, peer=self.peer)

    def accept(self, ports=ports):
        _, report = self.begin(ports)
        self.ledger.finish(**report)
        return self.desktop()

    def test_only_two_results_and_no_double_count_on_retry_ack_or_receipt_expiry(self):
        first, report = self.begin()
        dropped = report['proofs'][0]
        report['proofs'][0] = None
        self.ledger.finish(**report, recover=True)
        self.ledger.finish(**report, recover=True)
        before = self.desktop()
        self.assertNotIn('previous_entries', before)
        self.assertTrue(before['entries'][1]['request_received'])
        second, current = self.begin()
        current['proofs'][1] = None
        with self.assertRaises(VpnError):
            self.ledger.finish(**report, recover=True)
        self.ledger.finish(**current, recover=True)
        status = self.desktop()
        self.assertEqual(status['previous_entries'], before['entries'])
        self.assertNotIn('previous_entries', self.ledger.status())
        self.assertNotIn('request_received', json.dumps(self.ledger.status()))
        private = repr(vars(self.ledger)) + json.dumps(status)
        for value in (first['id'], first['ticket'], second['ticket'], self.peer, dropped,
                      report['challenge'], current['challenge'], report['proofs'][1], current['proofs'][0]):
            self.assertNotIn(value, private)
        self.now += 1
        self.ledger.finish(**current, recover=True)
        self.ledger.received(**current)
        self.assertEqual(status, self.desktop())
        status['previous_entries'][1].clear()
        self.assertEqual(self.desktop()['previous_entries'], before['entries'])
        _, last = self.begin()
        self.ledger.finish(**last, recover=True)
        self.now += 21
        self.assertFalse(self.ledger.awaiting_receipt())
        self.assertEqual(self.desktop()['previous_entries'], status['entries'])
        self.assertEqual(self.desktop()['state'], 'confirmed')

    def test_incomplete_expired_revoked_and_replaced_checks_break_comparison(self):
        for action in ('expired', 'revoked', 'replaced', 'clear', 'revoked_after_finish'):
            with self.subTest(action=action):
                self.accept()
                issued, report = self.begin()
                with self.assertRaises(VpnError):
                    self.ledger.finish(**(report | dict(proofs=report['proofs'][:1])))
                if action == 'expired':
                    self.now += 20
                    with self.assertRaises(VpnError):
                        self.ledger.finish(**report)
                elif action == 'clear':
                    self.ledger.clear()
                elif action.startswith('revoked'):
                    if action == 'revoked_after_finish':
                        self.ledger.finish(**report, recover=True)
                    self.ledger.revoke(issued['id'])
                self.assertNotIn('previous_entries', self.desktop())
                self.assertNotIn('previous_entries', self.accept())

    def test_exact_order_scope_and_distinct_ids_required(self):
        self.accept()
        for ports in ((8443, 8445, 8444), self.ports[:2], self.ports):
            self.assertNotIn('previous_entries', self.accept(ports))
        with patch('proxy_workbench.vpn.sharing.reach.secrets.token_hex', return_value=self.desktop()['id']):
            self.assertNotIn('previous_entries', self.accept())
        single = self.ledger.issue()
        self.ledger.finish(self.ledger.begin(single['ticket']))
        self.assertNotIn('previous_entries', self.desktop())
        self.assertNotIn('previous_entries', self.accept())


class Owner(unittest.TestCase):
    setUp = variants.Variants.setUp
    start = variants.Variants.start
    post = variants.Variants.post
    issue = variants.Variants.issue
    begin = variants.Variants.begin
    handshake = variants.Variants.handshake
    proof = variants.Variants.proof

    def test_partial_observations_and_network_and_authority_resets(self):
        for reason in ('network', 'vault-lock'):
            for n in range(2):
                revision = self.post('status')['delivery']['revision']
                identifier, ticket = self.issue(delivery_revision=revision)
                challenge = self.begin(ticket)['challenge']
                self.proof(n, identifier)
                body = dict(challenge=challenge, proofs=[None, None], recover=True)
                self.assertEqual(self.handshake('finish', body), {'confirmed': True})
                status = self.post('reach-status')
                self.handshake('finish', body)
                self.assertEqual(status, self.post('reach-status'))
                if n == 0:
                    self.assertNotIn('previous_entries', status)
                else:
                    for key, expected in [('previous_entries', [True, False]), ('entries', [False, True])]:
                        self.assertEqual(status[key][1:], [
                            dict(port=p, state='failed', request_received=seen)
                            for p, seen in zip(self.ports[1:], expected)])
            vpn_wake.interrupt(self.server.app, reason)
            self.assertNotIn('previous_entries', self.post('reach-status'))
            self.assertEqual(self.post('reach-status')['state'], 'idle')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class Browser(unittest.TestCase):
    setUp = devices.MobileCheck.setUp
    start = devices.MobileCheck.start
    post = devices.MobileCheck.post
    issue = devices.MobileCheck.issue
    wait_closed = devices.MobileCheck.wait_closed
    open_check = devices.MobileCheck.open_check

    def test_desktop_shows_restored_and_lost_ports_after_two_real_mobile_reports(self):
        self.open_check()
        self.phone.evaluate("""url => {
          const original = window.fetch;
          window.fetch = async (...args) => {
            const reply = await original(...args);
            if (reply.url === url && reply.ok) throw new TypeError('reply lost');
            return reply;
          };
        }""", self.urls[0])
        self.button.tap()
        self.expect(self.rows).to_have_count(3)
        self.wait_closed()
        self.open_check()
        self.phone.route(self.urls[1], lambda r: r.abort())
        self.button.tap()
        self.expect(self.rows).to_have_count(3)
        self.wait_closed()
        owner = str(self.owner.base_url).rstrip('/')
        for locale, setup, same, restored, earlier, lost, missing in (
            ('en-US', 'VPN setup', 'Same as the previous check', 'Confirmation restored',
             'Request received. Reply unconfirmed.', 'Confirmation lost', 'No valid request received'),
            ('ru-RU', 'Настройка VPN', 'Как в прошлой проверке', 'Связь снова подтверждена',
             'Запрос получен. Доставка ответа не подтверждена.', 'В прошлый раз связь была подтверждена',
             'До получения отчёта корректный запрос не поступил'),
        ):
            desk = self.phone.context.browser.new_context(locale=locale, service_workers='block')
            self.addCleanup(desk.close)
            desk.route('**/*', lambda r: r.continue_() if r.request.url.startswith(owner + '/') else r.abort())
            page = desk.new_page()
            page.set_default_timeout(9000)
            page.goto(owner + '/#sources')
            page.locator('#vpn-preview').get_by_role('button', name=setup, exact=True).click()
            rows = page.locator('#reach-entries li')
            for i, values in enumerate(((same,), (restored, earlier), (lost, missing))):
                for value in (str(self.ports[i]), *values):
                    self.expect(rows.nth(i)).to_contain_text(value)
            self.expect(page.locator('#reach-qr svg')).to_have_count(0)
        page.once('dialog', lambda d: d.accept())
        page.locator('#reach-variants').click()
        self.expect(page.locator('#reach-status')).to_have_attribute('data-state', 'pending')
        self.expect(rows.locator('strong')).to_have_count(0)
