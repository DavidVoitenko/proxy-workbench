"""Phone report recovery. Only fixture HTTPS listeners on loopback."""
import os
import unittest

from proxy_workbench.vpn.sharing.reach import Reach
from tests.vpn import test_reach_variants169 as variants


class MissingReport(unittest.TestCase):
    def test_unreported_proofs_never_count_as_success_or_failure(self):
        now = 0
        ledger = Reach(clock=lambda: now, monotonic=lambda: now)
        ports = (8443, 8444, 8445)
        issued = ledger.issue(ports=ports)
        ledger.begin(issued['ticket'], variants=True, peer='phone')
        ledger.proof(issued['id'], ports[1], 'phone')
        self.assertTrue(ledger.status(desktop=True)['checking'])
        now = 20
        status = ledger.status(desktop=True)
        self.assertEqual(status['entries'], [dict(port=p, state='expired') for p in ports])
        self.assertIsNone(status['rtt_ms'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
class MobileCheck(unittest.TestCase):
    start = variants.Variants.start
    post = variants.Variants.post
    issue = variants.Variants.issue
    wait_closed = variants.Variants.wait_closed

    def setUp(self):
        from playwright.sync_api import sync_playwright, expect

        variants.Variants.setUp(self)
        self.expect = expect
        runtime = self.enterContext(sync_playwright())
        browser = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(browser.close)
        mobile = browser.new_context(locale='en-US', is_mobile=True, has_touch=True,
                                     viewport=dict(width=390, height=844), service_workers='block')
        self.addCleanup(mobile.close)
        mobile.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/')
                     or r.request.url in self.urls else r.abort())
        self.phone = phone = mobile.new_page()
        phone.set_default_timeout(7000)
        phone.clock.install()
        self.posts = []
        # Requests that move to another port are test_reach_fallback's subject.
        phone.on('request', lambda req: self.posts.append(req.url) if req.method == 'POST' and (
            req.url.startswith(self.tls.origin + '/') or req.url in self.urls) else None)
        self.finish = self.tls.origin + '/check/finish'
        self.button = phone.locator('#check')
        self.status = phone.locator('#status')
        self.note = phone.locator('#delivery')
        self.rows = phone.locator('#results li')

    def open_check(self):
        _, ticket = self.issue()
        landing = self.tls.origin + '/check'
        self.posts.clear()
        with self.phone.expect_response(landing):
            self.phone.goto(landing + '#' + ticket)
        self.expect(self.button).to_have_text('Check all listed ports')
        self.expect(self.button).to_be_enabled()
        self.assertEqual(self.phone.url, landing)
        self.assertFalse(ticket in self.phone.content())
        self.assertEqual(self.posts, [])

    def visibility(self, hidden):
        # Chrome headless can keep every tab visible. Simulate the OS event
        # while retaining the real page, requests, clock and listeners.
        self.phone.evaluate("""hidden => {
          Object.defineProperty(document, 'hidden', {configurable:true, value:hidden});
          document.dispatchEvent(new Event('visibilitychange'));
        }""", hidden)

    def test_two_ports_stalled_report_and_replacement_in_original_tab(self):
        self.tls.check_ports = self.tls.check_ports[:1]
        self.urls.pop()
        self.ports.pop()
        self.open_check()
        held = []
        self.phone.route(self.finish, lambda item: held.append(item), times=1)
        with self.phone.expect_request(self.finish):
            self.button.tap()
        self.expect(self.status).to_have_text('Sending the report. Keep this tab open.')
        self.phone.clock.fast_forward(4100)
        self.expect(self.button).to_have_text('Send report again')
        self.expect(self.note).to_contain_text('Time left on this phone')
        self.assertTrue(self.post('reach-status')['checking'])
        self.assertEqual(self.rows.count(), 0)
        self.button.evaluate('b => b.click()')
        self.assertEqual(self.posts.count(self.finish), 1)
        with self.phone.expect_response(self.finish) as sent:
            self.button.tap()
        self.assertTrue(sent.value.request.post_data == held[0].request.post_data)
        self.assertCountEqual(self.posts, [self.tls.origin + '/check/begin', *self.urls, self.finish, self.finish])
        self.expect(self.rows).to_have_count(2)
        self.assertEqual(self.post('reach-status')['state'], 'confirmed')
        self.wait_closed()

        # Complete another owner-approved check after the old link is spent.
        self.open_check()
        self.assertEqual(self.rows.count(), 0)
        self.button.tap()
        self.expect(self.rows).to_have_count(2)
        self.assertCountEqual(self.posts, [self.tls.origin + '/check/begin', *self.urls, self.finish])
        self.wait_closed()

    def test_hidden_tab_holds_report_and_distinguishes_timeout_from_bad_reply(self):
        self.open_check()
        held = []
        self.phone.route(self.urls[0], lambda item: held.append(item))
        self.phone.route(self.urls[1], lambda r: r.fulfill(json={'proof': 'bad'}))
        with self.phone.expect_request(self.urls[0]), self.phone.expect_response(self.urls[1]):
            self.button.tap()
        self.visibility(True)
        self.phone.clock.fast_forward(5100)
        self.expect(self.button).to_have_text('Send report')
        self.visibility(False)
        self.expect(self.note).to_contain_text('Observed on this phone only')
        self.expect(self.note).to_contain_text('No reply within 5 seconds')
        self.expect(self.note).to_contain_text('The reply could not be verified')
        self.assertNotIn(self.finish, self.posts)
        pending = self.post('reach-status')
        self.assertEqual([row['state'] for row in pending['entries']], ['pending'] * 3)
        self.phone.locator('#language').select_option('ru')
        self.expect(self.button).to_have_text('Отправить отчёт')
        with self.phone.expect_response(self.finish) as sent:
            self.button.tap()
        body = sent.value.request.post_data_json
        self.assertEqual(set(body), {'challenge', 'proofs', 'recover'})
        self.assertEqual(body['proofs'], [None, None])
        self.expect(self.rows.nth(1)).to_contain_text('За 5 секунд ответ не получен')
        self.expect(self.rows.nth(2)).to_contain_text('Не удалось проверить ответ')
        self.expect(self.note).to_contain_text('новую ссылку')
        after = self.post('reach-status')
        self.assertEqual([r['state'] for r in after['entries']], ['confirmed', 'failed', 'failed'])
        self.wait_closed()

    def test_app_switch_interrupts_delivery_without_replaying_or_extending_deadline(self):
        self.open_check()
        held = []
        self.phone.route(self.urls[1], lambda r: r.abort())
        self.phone.route(self.finish, lambda item: held.append(item))
        with self.phone.expect_request(self.finish):
            self.button.tap()
        self.visibility(True)
        self.visibility(False)
        self.expect(self.button).to_have_text('Send report again')
        self.expect(self.note).to_contain_text('The browser could not complete the request')
        self.assertEqual(self.posts.count(self.finish), 1)
        self.phone.clock.fast_forward(12000)
        self.expect(self.button).to_be_disabled()
        self.expect(self.status).to_contain_text('Report delivery is unknown')
        self.expect(self.note).to_be_hidden()
        self.expect(self.rows).to_have_count(0)
        self.assertTrue(self.post('reach-status')['checking'])
        self.assertTrue(self.phone.evaluate('localStorage.length + sessionStorage.length === 0'))
        self.phone.reload()
        self.expect(self.button).to_be_disabled()
        self.expect(self.status).to_contain_text('Open the complete one-time link')
        self.assertEqual(self.posts.count(self.finish), 1)

    def test_lost_begin_requires_new_link_and_explicit_refusal_stops_retry(self):
        self.open_check()
        self.phone.route(self.tls.origin + '/check/begin', lambda r: r.abort(), times=1)
        self.button.tap()
        self.expect(self.status).to_contain_text('The report was not sent')
        self.expect(self.button).to_be_disabled()
        self.assertEqual(self.posts, [self.tls.origin + '/check/begin'])
        self.assertNotIn('checking', self.post('reach-status'))

        self.open_check()
        self.phone.route(self.finish, lambda r: r.fulfill(status=404))
        self.button.tap()
        self.expect(self.status).to_contain_text('Report delivery is unknown')
        self.expect(self.button).to_be_disabled()
        self.expect(self.rows).to_have_count(0)
        self.assertTrue(self.post('reach-status')['checking'])
        self.assertEqual(self.posts.count(self.finish), 1)
