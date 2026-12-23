"""Recover a sealed phone report using only temporary loopback TLS listeners."""
import hashlib
import hmac
import json
import os
import time
import unittest

from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.reach import Reach
from tests.vpn.sharing import test_devices228 as devices


class ResumeLedger(unittest.TestCase):
    def prepare(self, start=299):
        self.now = 0
        ledger = Reach(lambda: self.now, lambda: self.now)
        self.ports = (8443, 8445, 8444)
        self.issued = ledger.issue(ports=self.ports)
        self.now = start
        self.challenge = ledger.begin(self.issued['ticket'], peer='phone', variants=True)
        self.body = dict(challenge=self.challenge, peer='phone',
                         proofs=[ledger.proof(self.issued['id'], 8445, 'phone'), None])
        self.digest = '1' * 64
        return ledger

    def derive(self, role):
        return hashlib.sha256(b'pwb-reach-v1\0reload-' + role + b'\0' + self.challenge.encode()).digest()

    def request(self, ports=None, identifier=None):
        scope = (identifier or self.issued['id']) + ':' + ','.join(map(str, ports or self.ports)) + ':' + self.digest
        return dict(digest=self.digest, tag=hmac.digest(self.derive(b'auth'), scope.encode(), 'sha256').hex(),
                    peer='phone')

    def test_authenticated_only_original_scope_peer_and_deadline(self):
        ledger = self.prepare()
        request = self.request()
        for committed in (False, True):
            if committed:
                ledger.finish(**self.body, recover=True)
            status = ledger.status(desktop=True)
            for invalid in (dict(peer='different'), dict(tag='0' * 64), dict(digest=[]), dict(digest='2' * 64),
                            self.request(ports=self.ports[::-1]), self.request(identifier='0' * 32)):
                with self.assertRaises(VpnError):
                    ledger.resume(**(request | invalid))
            self.assertEqual(ledger.resume(**request), dict(key=self.derive(b'aes').hex(),
                                                            remaining_ms=1000, committed=committed))
            self.assertEqual(status, ledger.status(desktop=True))
        self.now += .75
        self.assertEqual(ledger.resume(**request)['remaining_ms'], 250)
        self.now += .25
        with self.assertRaises(VpnError):
            ledger.resume(**request)
        self.assertEqual(status, ledger.status(desktop=True))
        self.assertIsNone(ledger._reload)

    def test_reload_cap_never_extends_the_phone_window(self):
        for commit in (True, False):
            ledger = self.prepare(start=0)
            self.now = 8
            if commit:
                ledger.finish(**self.body, recover=True)
            self.assertEqual(ledger.resume(**self.request())['remaining_ms'], 4000)
            self.now = 12
            with self.assertRaises(VpnError):
                ledger.resume(**self.request())
            self.assertIsNone(ledger._reload)
            self.assertEqual(ledger.status()['state'], 'partial' if commit else 'pending')

    def test_replacement_revocation_receipt_and_clear_forget_keys(self):
        for action in ('issue', 'revoke', 'received', 'clear'):
            ledger = self.prepare()
            ledger.finish(**self.body, recover=True)
            if action == 'issue':
                replacement = ledger.issue(ports=self.ports)
                ledger.begin(replacement['ticket'], peer='phone', variants=True)
            elif action == 'revoke':
                ledger.revoke(self.issued['id'])
            elif action == 'received':
                ledger.received(**self.body)
            else:
                ledger.clear()
            with self.assertRaises(VpnError):
                ledger.resume(**self.request())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class Reload(unittest.TestCase):
    start = devices.MobileCheck.start
    post = devices.MobileCheck.post
    issue = devices.MobileCheck.issue
    wait_closed = devices.MobileCheck.wait_closed
    setUp = devices.MobileCheck.setUp
    open_check = devices.MobileCheck.open_check
    visibility = devices.MobileCheck.visibility

    def test_lost_delivery_or_lost_reply_exact_resend_only_after_tap(self):
        resume = self.tls.origin + '/check/resume'
        reports = []

        def interrupt(route):
            reports.append(route.request.post_data)
            if len(reports) > 1:
                return route.continue_()
            if committed:
                response = self.remote.post('/check/finish', headers=self.origin, json=route.request.post_data_json)
                self.assertEqual(response.status_code, 200)
            route.abort()

        self.phone.route(self.finish, interrupt)
        for committed in (False, True):
            self.open_check()
            reports.clear()
            if not committed:
                self.phone.route(self.urls[1], lambda r: r.abort(), times=1)
            self.button.tap()
            self.expect(self.button).to_have_text('Send report again')
            self.assertTrue(self.phone.evaluate("""() => history.state?.packet instanceof Uint8Array &&
                            localStorage.length + sessionStorage.length === 0"""))
            status = self.post('reach-status')
            if committed:
                deadline = time.monotonic() + 3
                while self.preview.share._checks and time.monotonic() < deadline:
                    time.sleep(.025)
                self.assertFalse(self.preview.share._checks)
            for _ in range(2):
                with self.phone.expect_response(resume) as response:
                    self.phone.reload()
                self.assertEqual(response.value.status, 200)
                self.assertEqual(set(response.value.request.post_data_json), {'digest', 'tag'})
                self.expect(self.button).to_have_text('Send report again')
                self.expect(self.status).to_contain_text('Report restored')
                self.expect(self.rows).to_have_count(0)
                for port in self.ports:
                    self.expect(self.phone.locator('#scope')).to_contain_text(str(port))
                if not committed:
                    self.expect(self.note).to_contain_text('could not complete the request')
                self.assertEqual(self.phone.url, self.tls.origin + '/check')
                visible = self.phone.content() + self.phone.evaluate('JSON.stringify(history.state)')
                report = json.loads(reports[0])
                for secret in [response.value.json()['key'], report['challenge'], *filter(None, report['proofs'])]:
                    self.assertFalse(secret in visible)
                # The countdown of a pending check goes on during the reload.
                self.assertEqual(status | {'seconds': 0}, self.post('reach-status') | {'seconds': 0})
                self.button.evaluate('b => b.click()')
                self.assertEqual(len(reports), 1)
            with self.phone.expect_response(self.tls.origin + '/check/received') as ack:
                self.button.tap()
            self.assertEqual(ack.value.status, 200)
            self.expect(self.rows).to_have_count(3)
            self.assertEqual(len(reports), 2)
            self.assertTrue(reports[0] == reports[1])
            self.assertCountEqual(self.posts, [self.tls.origin + '/check/begin', *self.urls,
                                               self.finish, resume, resume, self.finish])
            self.assertTrue(self.phone.evaluate('history.state === null'))
            after = self.post('reach-status')
            if committed:
                self.assertEqual(status, after)
            else:
                self.assertEqual(after['state'], 'partial')
            self.wait_closed()

    def test_hidden_report_original_timeout_and_no_recheck(self):
        self.tls.check_ports = self.tls.check_ports[:1]
        self.urls.pop()
        self.ports.pop()
        self.open_check()
        held = []
        self.phone.route(self.urls[0], lambda item: held.append(item))
        with self.phone.expect_request(self.urls[0]):
            self.button.tap()
        self.visibility(True)
        self.phone.clock.fast_forward(6000)
        self.expect(self.button).to_have_text('Send report')
        self.phone.reload()
        self.expect(self.button).to_have_text('Send report')
        self.expect(self.note).to_contain_text('No reply within 5 seconds')
        self.assertNotIn(self.finish, self.posts)
        self.phone.route(self.finish, lambda route: route.abort())
        self.button.tap()
        self.expect(self.button).to_have_text('Send report again')
        self.phone.reload()
        self.expect(self.button).to_have_text('Send report again')
        self.phone.locator('#language').select_option('ru')
        self.expect(self.status).to_contain_text('Отчёт восстановлен')
        self.phone.clock.fast_forward(6000)
        self.expect(self.button).to_be_disabled()
        self.expect(self.status).to_contain_text('Доставка отчёта неизвестна')
        self.assertTrue(self.phone.evaluate('history.state === null'))
        resume = self.tls.origin + '/check/resume'
        self.assertEqual(self.posts, [self.tls.origin + '/check/begin', self.urls[0], resume, self.finish, resume])
        self.assertTrue(self.post('reach-status')['checking'])

    def test_tamper_and_identical_replacement_cannot_resume(self):
        for replace in (False, True):
            self.open_check()
            self.phone.route(self.finish, lambda route: route.abort(), times=1)
            self.button.tap()
            self.expect(self.button).to_have_text('Send report again')
            if replace:
                self.issue()
            else:
                self.phone.evaluate("""() => {
                    const saved = history.state;
                    saved.packet[15] ^= 1;
                    history.replaceState(saved, '');
                }""")
            with self.phone.expect_response(self.tls.origin + '/check/resume') as denied:
                self.phone.reload()
            self.assertEqual(denied.value.status, 404)
            self.expect(self.status).to_contain_text('This report could not be restored')
            self.expect(self.button).to_be_disabled()
            self.assertTrue(self.phone.evaluate('history.state === null'))
            self.assertEqual(self.posts.count(self.finish), 1)
            self.assertEqual(self.post('reach-status').get('checking', False), not replace)

    def test_reload_in_flight_real_clock_and_independent_tab(self):
        # The shared fixture installs a simulated clock on its whole context.
        mobile = self.phone.context.browser.new_context(locale='en-US', is_mobile=True, has_touch=True,
                                                        service_workers='block')
        self.addCleanup(mobile.close)
        mobile.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/')
                     or r.request.url in self.urls else r.abort())
        phone = mobile.new_page()
        phone.set_default_timeout(7000)
        self.phone = phone
        self.button = phone.locator('#check')
        self.open_check()
        held = []
        phone.route(self.finish, lambda item: held.append(item), times=1)
        with phone.expect_request(self.finish):
            self.button.tap()
        other = phone.context.new_page()
        self.addCleanup(other.close)
        other.goto(self.tls.origin + '/check')
        self.expect(other.locator('#check')).to_be_disabled()
        self.assertTrue(other.evaluate('history.state === null'))
        # Even a copied history entry has a different browser navigation key.
        copied = phone.evaluate('() => ({packet: [...history.state.packet], tag: history.state.tag})')
        other.evaluate('s => history.replaceState({...s, packet: Uint8Array.from(s.packet)}, "")', copied)
        with other.expect_response(self.tls.origin + '/check/resume') as replay:
            other.reload()
        self.assertEqual(replay.value.status, 404)
        self.expect(other.locator('#check')).to_be_disabled()
        self.assertTrue(self.post('reach-status')['checking'])
        phone.bring_to_front()
        phone.reload()
        self.expect(self.button).to_have_text('Send report again')
        with phone.expect_response(self.finish) as sent:
            self.button.tap()
        self.assertTrue(sent.value.request.post_data == held[0].request.post_data)
        self.expect(phone.locator('#results li')).to_have_count(3)
        self.wait_closed()

    def test_without_crypto_preserves_live_retry(self):
        self.open_check()
        self.phone.evaluate("Object.defineProperty(window, 'crypto', {value: undefined})")
        self.phone.route(self.finish, lambda r: r.abort(), times=1)
        self.button.tap()
        self.expect(self.button).to_have_text('Send report again')
        self.expect(self.note).to_contain_text('Reload recovery is unavailable')
        self.assertTrue(self.phone.evaluate('history.state === null'))
        self.button.tap()
        self.expect(self.rows).to_have_count(3)
        self.wait_closed()
