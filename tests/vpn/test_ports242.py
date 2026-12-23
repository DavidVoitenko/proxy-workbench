"""Single-ticket HTTPS series. Only disposable loopback listeners."""
import json
import os
import unittest

from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.reach import Reach
from tests.vpn.sharing import test_devices228 as devices
from tests.vpn import test_reach_variants169 as variants


class Series(unittest.TestCase):
    ports = (8443, 8445, 8444)
    peer = '127.0.0.1'

    def setUp(self):
        self.now = 0
        self.ledger = Reach(lambda: self.now, lambda: self.now)
        self.link = self.ledger.issue(ports=self.ports)

    def begin(self, peer=peer):
        return self.ledger.begin(self.link['ticket'], peer=peer, variants=True)

    def status(self):
        return self.ledger.status(desktop=True, history=True)

    def test_order_rotation_wrong_peer_bound_and_recovery(self):
        first = self.begin()
        proof = self.ledger.proof(self.link['id'], self.ports[1], self.peer)
        self.now = .5
        report = dict(challenge=first, proofs=[proof, None], next_round=True, peer=self.peer)
        for changes in (dict(peer='other'), dict(proofs=[None, proof]), dict(recover=True)):
            with self.assertRaises(VpnError):
                self.ledger.finish(**(report | changes))
        second = self.ledger.finish(**report)
        with self.assertRaises(VpnError):
            self.ledger.finish(**report)
        with self.assertRaises(VpnError):
            self.ledger.proof(self.link['id'], self.ports[-1], self.peer)
        with self.assertRaises(VpnError):
            self.ledger.finish(**(report | dict(challenge=second['challenge'])))
        with self.assertRaises(VpnError):
            self.begin()
        self.now = 2
        dropped = self.ledger.proof(second['id'], self.ports[-1], self.peer)
        third = self.ledger.finish(second['challenge'], proofs=[None, None], next_round=True, peer=self.peer)
        self.now = 3
        final = dict(challenge=third['challenge'], peer=self.peer,
                     proofs=[self.ledger.proof(third['id'], p, self.peer) for p in self.ports[1:]])
        with self.assertRaises(VpnError):
            self.ledger.finish(**final, next_round=True)
        self.ledger.finish(**final, recover=True)
        self.ledger.finish(**final, recover=True)
        self.ledger.received(**final)
        snapshot = self.status()['session']
        self.assertEqual(snapshot, dict(family=4, attempts=[
            dict(rtt_ms=500, results=['confirmed', 'confirmed', 'no_request']),
            dict(rtt_ms=1500, results=['confirmed', 'no_request', 'no_return']),
            dict(rtt_ms=1000, results=['confirmed'] * 3),
        ]))
        self.assertNotIn('session', self.ledger.status())
        for secret in [self.peer, self.link['ticket'], self.link['id'], proof, dropped,
                       first, *second.values(), *third.values(), *final['proofs']]:
            self.assertNotIn(secret, json.dumps(snapshot))
        snapshot['attempts'][0]['results'].clear()
        self.assertEqual(len(self.status()['session']['attempts'][0]['results']), 3)
        self.ledger.issue(ports=self.ports)
        self.assertNotIn('session', self.status())

    def test_missing_report_is_neither_failure_nor_confirmation_and_no_deadline_reset(self):
        challenge = self.begin('phone-label')
        self.now = 19
        second = self.ledger.finish(challenge, proofs=[None, None], peer='phone-label', next_round=True)
        self.ledger.proof(second['id'], self.ports[1], 'phone-label')
        self.assertEqual(self.status()['seconds'], 1)
        self.now = 20
        with self.assertRaises(VpnError):
            self.ledger.finish(second['challenge'], peer='phone-label', proofs=[None, None])
        self.assertEqual(self.status()['state'], 'expired')
        self.assertEqual(self.status()['session'], dict(family=None, attempts=[
            dict(rtt_ms=19000, results=['confirmed', 'no_request', 'no_request']),
            dict(rtt_ms=None, results=None),
        ]))
        self.ledger.clear()
        self.assertNotIn('session', self.status())
        self.ledger.issue(ports=self.ports)
        self.now += 301
        self.assertEqual(self.status()['session'], dict(family=None, attempts=[]))


class HTTPS(unittest.TestCase):
    setUp = variants.Variants.setUp
    start = variants.Variants.start
    post = variants.Variants.post
    issue = variants.Variants.issue
    begin = variants.Variants.begin
    handshake = variants.Variants.handshake
    proof = variants.Variants.proof

    def test_cancel_during_second_round_and_exact_request_shape(self):
        key, ticket = self.issue()
        first = self.begin(ticket)
        body = dict(challenge=first['challenge'], proofs=[None, None], next_round=True)
        for changes in (dict(next_round=1), dict(port=1), dict(recover=True)):
            self.handshake('finish', body | changes, 404)
        turn = self.handshake('finish', body)
        self.proof(0, turn['id'])
        self.handshake('begin', dict(ticket=ticket, confirm_variants=True), 404)
        reply = self.post('reach-revoke', id=key, confirm=True)
        self.assertEqual(reply['session']['attempts'][1], dict(rtt_ms=None, results=None))
        self.assertEqual(reply['session'], self.post('reach-status')['session'])
        self.assertFalse(self.preview.share._checks)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class Browser(unittest.TestCase):
    setUp = devices.MobileCheck.setUp
    start = devices.MobileCheck.start
    post = devices.MobileCheck.post
    issue = devices.MobileCheck.issue
    wait_closed = devices.MobileCheck.wait_closed
    open_check = devices.MobileCheck.open_check

    def desktop(self, locale, setup):
        owner = str(self.owner.base_url).rstrip('/')
        desk = self.phone.context.browser.new_context(locale=locale, service_workers='block')
        self.addCleanup(desk.close)
        desk.route('**/*', lambda r: r.continue_() if r.request.url.startswith(owner + '/') else r.abort())
        page = desk.new_page()
        page.set_default_timeout(9000)
        page.goto(owner + '/#sources')
        page.locator('#vpn-preview').get_by_role('button', name=setup, exact=True).click()
        return page

    def test_real_ordered_requests_and_local_export(self):
        self.open_check()
        self.phone.locator('#rounds').select_option('3')
        self.assertEqual(self.posts, [])
        self.phone.route(self.urls[0], lambda r: r.abort(), times=1)
        self.phone.evaluate("""url => {
          const original = window.fetch;
          let drop = true;
          window.fetch = async (...args) => {
            const response = await original(...args);
            if (response.url === url && response.ok && drop) {
              drop = false;
              throw new TypeError('lost');
            }
            return response;
          };
        }""", self.urls[1])
        self.button.tap()
        self.expect(self.rows).to_have_count(3)
        self.expect(self.note).to_contain_text('Showing the last check')
        self.assertEqual(self.posts, [self.tls.origin + '/check/begin'] + [*self.urls, self.finish] * 3)
        self.wait_closed()
        for locale, setup, summary in [('en-US', 'VPN setup', 'Reports · 3'),
                                        ('ru-RU', 'Настройка VPN', 'Отчётов · 3')]:
            page = self.desktop(locale, setup)
            history = page.locator('#reach-history')
            self.expect(history).to_contain_text('IPv4')
            self.expect(history).to_contain_text(summary)
            self.expect(history.locator('li')).to_have_count(3)
            with page.expect_download() as downloaded:
                page.locator('#reach-export').click()
            report = json.loads(downloaded.value.path().read_text())
            self.assertEqual(set(report), {'family', 'state', 'started', 'reports', 'missing', 'ports', 'attempts'})
            self.assertEqual((report['family'], report['started'], report['reports'], report['missing']), (4, 3, 3, 0))
            self.assertEqual(report['ports'], [
                dict(port=self.ports[0], confirmed=3, no_return=0, no_request=0),
                dict(port=self.ports[1], confirmed=2, no_return=0, no_request=1),
                dict(port=self.ports[2], confirmed=2, no_return=1, no_request=0)])
            self.assertEqual(report['attempts'], self.post('reach-status')['session']['attempts'])
            self.assertNotIn(self.tls.host, json.dumps(report))
        page.once('dialog', lambda d: d.accept())
        page.locator('#reach-variants').click()
        self.expect(page.locator('#reach-status')).to_have_attribute('data-state', 'pending')
        self.expect(history).to_be_hidden()

    def test_retry_after_reload_sends_only_the_last_report(self):
        self.open_check()
        self.phone.locator('#rounds').select_option('2')

        def interrupt_final(route):
            if route.request.post_data_json.get('recover'):
                route.abort()
            else:
                route.continue_()

        self.phone.route(self.finish, interrupt_final)
        self.button.tap()
        self.expect(self.button).to_have_text('Send report again')
        partial = self.post('reach-status')['session']['attempts']
        self.assertEqual(partial[0]['results'], ['confirmed'] * 3)
        self.assertIsNone(partial[1]['results'])
        self.phone.unroute(self.finish, interrupt_final)
        self.phone.reload()
        self.expect(self.status).to_contain_text('Report restored')
        self.button.tap()
        self.expect(self.rows).to_have_count(3)
        self.wait_closed()
        final = self.post('reach-status')['session']['attempts']
        self.assertEqual(len(final), 2)
        self.assertEqual(final[0], partial[0])
        self.assertEqual(final[1]['results'], ['confirmed'] * 3)
        self.assertEqual(self.posts.count(self.finish), 3)
        for url in self.urls:
            self.assertEqual(self.posts.count(url), 2)

    def test_no_report_is_counted_separately_from_an_unused_link(self):
        for started in (0, 1):
            self.open_check()
            if started:
                self.phone.route(self.finish, lambda route: route.abort())
                self.button.tap()
                self.expect(self.button).to_have_text('Send report again')
            page = self.desktop('en-US', 'VPN setup')
            page.once('dialog', lambda d: d.accept())
            page.locator('#reach-revoke').click()
            self.expect(page.locator('#reach-history')).to_contain_text('No report received')
            with page.expect_download() as downloaded:
                page.locator('#reach-export').click()
            report = json.loads(downloaded.value.path().read_text())
            self.assertEqual(report['family'], 4 if started else None)
            self.assertEqual((report['started'], report['reports'], report['missing']), (started, 0, started))
            self.assertEqual(report['ports'], [dict(port=p, confirmed=0, no_return=0, no_request=0)
                                                for p in self.ports])
            self.assertEqual(report['attempts'], [dict(rtt_ms=None, results=None)] * started)
            page.close()
