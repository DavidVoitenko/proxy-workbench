"""Recover an interrupted port report without repeating the check."""
import json
import os
import time
import unittest

from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.sharing.reach import Reach
from tests.vpn import test_reach_variants169 as variants, test_vpn_preview as fixture


class Recovery(unittest.TestCase):
    def report(self, *, start=0, partial=False):
        self.wall = self.mono = 0
        self.ledger = ledger = Reach(lambda: self.wall, lambda: self.mono)
        self.issued = issued = ledger.issue(ports=(8443, 8444, 8445))
        self.wall = self.mono = start
        peer = '192.168.1.123'
        challenge = ledger.begin(issued['ticket'], variants=True, peer=peer)
        self.proofs = [ledger.proof(issued['id'], p, peer) for p in (8444, 8445)]
        self.body = dict(challenge=challenge, peer=peer, proofs=[self.proofs[0], None] if partial else self.proofs)
        self.wall = self.mono = start + .25
        ledger.finish(**self.body, recover=True)
        return ledger.status(desktop=True)

    def denied(self, call, **kwargs):
        with self.assertRaisesRegex(VpnError, '^denied$'):
            call(**kwargs)

    def test_exact_report_only_and_original_measurement(self):
        for partial in (True, False):
            status = self.report(partial=partial)
            ledger = self.ledger
            self.assertEqual(status['rtt_ms'], 250)
            self.assertEqual(status['state'], 'partial' if partial else 'confirmed')
            self.assertNotIn('checking', status)
            self.wall = self.mono = 12
            for change in (dict(peer='other'), dict(challenge=self.issued['ticket']),
                           dict(proofs=[None, None]), dict(proofs=self.body['proofs'][::-1]),
                           dict(proofs=self.proofs[:1]), dict(proofs=[None, self.proofs[1]]),
                           dict(proofs=self.proofs if partial else [self.proofs[0], None])):
                altered = self.body | change
                self.denied(ledger.finish, **altered, recover=True)
                self.denied(ledger.received, **altered)
            self.denied(ledger.finish, **self.body)
            self.denied(ledger.proof, identifier=self.issued['id'], port=8444, peer=self.body['peer'])
            self.denied(ledger.begin, ticket=self.issued['ticket'], peer=self.body['peer'], variants=True)
            ledger.finish(**self.body, recover=True)
            self.assertEqual(status, ledger.status(desktop=True))
            public = repr(vars(ledger)) + json.dumps(status)
            for value in [self.issued['ticket'], self.body['peer'], self.body['challenge'], *self.proofs]:
                self.assertFalse(value in public)
            ledger.received(**self.body)
            self.assertFalse(ledger.awaiting_receipt())
            self.denied(ledger.finish, **self.body, recover=True)
            self.assertEqual(status, ledger.status(desktop=True))
            self.assertNotIn('request_received', json.dumps(ledger.status()))
            if partial:
                self.assertTrue(status['entries'][2]['request_received'])

    def test_deadlines_and_bad_clock_forget_only_the_receipt(self):
        for start, end in ((0, 20), (299, 300)):
            status = self.report(start=start)
            self.wall = self.mono = end - .125
            self.ledger.finish(**self.body, recover=True)
            self.wall = 0
            self.mono = end
            self.denied(self.ledger.finish, **self.body, recover=True)
            self.assertEqual(status, self.ledger.status())
        for wall, mono in ((20, 1), (1, 0), (float('nan'), 1)):
            status = self.report()
            self.wall, self.mono = wall, mono
            self.denied(self.ledger.finish, **self.body, recover=True)
            self.assertFalse(self.ledger.awaiting_receipt())
            self.assertEqual(status, self.ledger.status())

    def test_revocation_reissue_and_clear(self):
        for action in ('revoke', 'issue', 'clear'):
            self.report()
            if action == 'revoke':
                self.ledger.revoke(self.issued['id'])
            else:
                getattr(self.ledger, action)()
            status = self.ledger.status()
            self.denied(self.ledger.finish, **self.body, recover=True)
            self.denied(self.ledger.received, **self.body)
            self.assertEqual(status, self.ledger.status())


class ReportDelivery(unittest.TestCase):
    setUp = variants.Variants.setUp
    start = variants.Variants.start
    post = variants.Variants.post
    wait_closed = variants.Variants.wait_closed
    issue = variants.Variants.issue
    begin = variants.Variants.begin
    proof = variants.Variants.proof
    handshake = variants.Variants.handshake

    def test_receipt_cannot_commit_change_or_reopen_report(self):
        identifier, ticket = self.issue()
        challenge = self.begin(ticket)['challenge']
        receipt = dict(challenge=challenge, proofs=[self.proof(0, identifier), None])
        report = dict(receipt, recover=True)
        path = '/check/received'

        def acknowledge(body, headers=None):
            return self.remote.put(path, headers=self.origin if headers is None else headers, json=body).status_code

        self.assertEqual(acknowledge(receipt), 404)
        self.handshake('finish', dict(receipt, recover=1), 404)
        self.assertTrue(self.post('reach-status')['checking'])
        self.handshake('finish', report)
        self.assertEqual(acknowledge(receipt, {}), 403)
        self.assertEqual(acknowledge(receipt, self.origin | {'Cookie': 'x=1'}), 404)
        self.assertEqual(acknowledge(dict(receipt, proofs=[None, None])), 404)
        self.assertEqual(acknowledge(report), 404)
        self.assertEqual(self.handshake('finish', report), {'confirmed': True})
        self.assertEqual(acknowledge(receipt), 200)
        self.wait_closed()
        self.assertEqual(self.post('reach-status')['state'], 'partial')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_phone_recovers_after_lost_reply(self):
        from playwright.sync_api import expect, sync_playwright

        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        owner = str(self.owner.base_url).rstrip('/')
        desk = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(desk.close)
        desk.route('**/*', lambda r: r.continue_() if r.request.url.startswith(owner + '/') else r.abort())
        page = desk.new_page()
        page.set_default_timeout(10000)
        page.goto(owner + '/#sources')
        page.locator('#vpn-preview').get_by_role('button', name='VPN setup', exact=True).click()

        def issue():
            page.bring_to_front()
            page.once('dialog', lambda d: d.accept())
            with page.expect_response(lambda r: r.url.endswith(fixture.URL)
                                      and r.request.post_data_json.get('action') == 'reach-issue') as result:
                page.locator('#reach-variants').click()
            expect(page.locator('#reach-qr svg')).to_be_visible()
            return result.value.json()['url']

        mobile = chrome.new_context(locale='ru-RU', is_mobile=True, has_touch=True, service_workers='block')
        self.addCleanup(mobile.close)
        mobile.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/')
                     or r.request.url in self.urls else r.abort())
        phone = mobile.new_page()
        phone.set_default_timeout(9000)
        button = phone.locator('#check')
        status = phone.locator('#status')
        reports, posts = [], []
        phone.on('request', lambda r: posts.append(r.url) if r.method == 'POST' and (
            r.url.startswith(self.tls.origin + '/') or r.url in self.urls) else None)

        def interrupt(route):
            reports.append(route.request.post_data)
            if len(reports) > 1:
                return route.continue_()
            if committed:
                response = self.remote.post('/check/finish', headers=self.origin, json=route.request.post_data_json)
                self.assertEqual(response.status_code, 200)
            route.abort()

        finish = self.tls.origin + '/check/finish'
        phone.route(finish, interrupt)
        for committed in (True, False):
            link = issue()
            reports.clear()
            posts.clear()
            if not committed:
                phone.route(self.urls[-1], lambda r: r.abort())
            phone.bring_to_front()
            phone.goto(link)
            button.tap()
            expect(button).to_have_text('Отправить отчёт ещё раз')
            expect(phone.locator('#results')).to_be_hidden()
            self.assertEqual(phone.url, self.tls.origin + '/check')
            self.assertTrue(phone.evaluate('localStorage.length + sessionStorage.length === 0'))
            report = json.loads(reports[0])
            for value in [link.split('#')[1], report['challenge'], *filter(None, report['proofs'])]:
                self.assertFalse(value in phone.content())
            before = self.post('reach-status')
            self.assertEqual(before['state'], 'confirmed' if committed else 'pending')
            if committed:
                # Let the ordinary idle sweep close the proof listeners.
                deadline = time.monotonic() + 3
                while self.preview.share._checks and time.monotonic() < deadline:
                    time.sleep(.025)
                self.assertFalse(self.preview.share._checks)
            phone.locator('#language').select_option('en')
            expect(button).to_have_text('Send report again')
            button.evaluate('b => b.click()')
            self.assertEqual(len(reports), 1)
            with phone.expect_response(self.tls.origin + '/check/received') as ack:
                button.tap()
            self.assertEqual(ack.value.status, 200)
            self.assertCountEqual(posts, [self.tls.origin + '/check/begin', *self.urls, finish, finish])
            self.assertTrue(reports[0] == reports[1])
            expect(button).to_be_disabled()
            expect(phone.locator('#results li')).to_have_count(3)
            after = self.post('reach-status')
            if committed:
                self.assertEqual(before, after)
                expect(status).to_have_text('Two-way HTTPS access confirmed.')
            else:
                expect(status).to_contain_text('Some additional ports could not be confirmed.')
                self.assertEqual([r['state'] for r in after['entries']], ['confirmed', 'confirmed', 'failed'])
            page.bring_to_front()
            expect(page.locator('#reach-status')).to_have_attribute('data-state', after['state'])
            self.wait_closed()

        # A second failed send cannot start another 12-second window.
        link = issue()
        phone.bring_to_front()
        phone.clock.install()
        phone.route(finish, lambda r: r.abort())
        phone.goto(link)
        button.tap()
        expect(button).to_have_text('Отправить отчёт ещё раз')
        phone.clock.fast_forward(7000)
        button.tap()
        expect(button).to_have_text('Отправить отчёт ещё раз')
        phone.clock.fast_forward(5000)
        expect(button).to_be_disabled()
        expect(status).to_contain_text('Связь подтвердить не удалось')
        expect(phone.locator('#results')).to_be_hidden()
        self.assertTrue(self.post('reach-status')['checking'])
