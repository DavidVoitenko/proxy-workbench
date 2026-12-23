"""One real QR, a separate recipient browser and disposable loopback TLS only."""
import copy
import json
import os
import unittest
from urllib.parse import urlsplit

import httpx

from tests.vpn.sharing import test_invite_flow135 as invitations
from tests.vpn import test_reach_variants169 as variants
from tests.support import web_support


class RecipientLink(unittest.TestCase):
    setUp = variants.Variants.setUp
    start = variants.Variants.start
    post = variants.Variants.post
    handshake = variants.Variants.handshake
    issue = variants.Variants.issue
    begin = variants.Variants.begin
    proof = variants.Variants.proof
    wait_closed = variants.Variants.wait_closed

    def test_only_a_deliberate_navigation_can_open_the_check_from_another_site(self):
        _, ticket = self.issue()
        headers = {'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'navigate',
                   'Sec-Fetch-Dest': 'document', 'Sec-Fetch-User': '?1'}
        for path in ('/check.js', '/invite.js', '/invite.css', '/phone', '/api/state', '/check?extra', '/invite?extra'):
            self.assertEqual(self.remote.get(path, headers=headers).status_code, 403)
        no_activation = {key: value for key, value in headers.items() if key != 'Sec-Fetch-User'}
        for path in ('/check', '/invite'):
            denied = self.remote.get(path, headers=no_activation)
            self.assertEqual(denied.status_code, 403)
            self.assertIn('Open the original link', denied.text)
            self.assertNotIn(ticket, denied.text)
            self.assertEqual(self.remote.get(path, headers=no_activation | {'Cookie': 'dummy=1'}).content, b'')
        for change in ({'Sec-Fetch-Mode': 'cors'}, {'Sec-Fetch-Dest': 'iframe'},
                       {'Sec-Fetch-User': '?0'}, {'Cookie': 'dummy=1'}, {'Authorization': 'dummy'}):
            for landing in ('/check', '/invite'):
                self.assertEqual(self.remote.get(landing, headers=headers | change).status_code, 403)
        response = self.remote.post('/check/begin', headers=headers | self.origin,
                                    json=dict(ticket=ticket, confirm_variants=True))
        self.assertEqual(response.status_code, 403)
        for site in ('cross-site', 'same-site'):
            for landing in ('/check', '/invite'):
                page = self.remote.get(landing, headers=headers | {'Sec-Fetch-Site': site})
                self.assertEqual(page.status_code, 200)
                self.assertNotIn(ticket, page.text)
        self.assertNotIn('checking', self.post('reach-status'))
        self.begin(ticket)
        self.assertTrue(self.post('reach-status')['checking'])

    def test_wrong_port_and_previous_exchange_cannot_confirm_a_port(self):
        identifier, ticket = self.issue()
        exchange = self.begin(ticket)
        self.handshake('begin', dict(ticket=ticket, confirm_variants=True), 404)
        first = self.proof(0, identifier)
        self.proof(0, identifier, 404)
        self.handshake('finish', dict(challenge=exchange['challenge'], proofs=[None, first]), 404)
        self.assertEqual(self.post('reach-status')['state'], 'pending')
        self.handshake('finish', dict(challenge=exchange['challenge'], proofs=[first, None]))
        self.wait_closed()
        self.issue()
        self.handshake('finish', dict(challenge=exchange['challenge'], proofs=[first, None]), 404)
        self.assertNotIn('checking', self.post('reach-status'))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome opt-in')
    def test_real_qr_from_message_to_desktop_with_one_untrusted_tls_listener(self):
        from playwright.sync_api import expect, sync_playwright

        runtime = self.enterContext(sync_playwright())

        def browser(*args):
            chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server', *args])
            self.addCleanup(chrome.close)
            return chrome

        owner = str(self.owner.base_url).rstrip('/')
        desk = browser().new_context(locale='en-US', service_workers='block')
        self.addCleanup(desk.close)
        desk.route('**/*', lambda r: r.continue_() if r.request.url.startswith(owner + '/') else r.abort())
        page = desk.new_page()
        page.set_default_timeout(10000)
        page.goto(owner + '/#sources')
        page.locator('#vpn-preview').get_by_role('button', name='VPN setup', exact=True).click()
        page.once('dialog', lambda d: d.accept())
        page.locator('#reach-variants').click()
        qr = page.locator('#reach-qr svg')
        expect(qr).to_be_visible()
        link = web_support.decode_qr(qr.evaluate('svg => svg.outerHTML'))
        self.assertEqual(link.partition('#')[0], self.tls.origin + '/check')
        ticket, _, order = urlsplit(link).fragment.partition('.')
        self.assertEqual(len(ticket), 43)
        self.assertEqual(order.split('.'), [str(port) for port in self.ports])

        # Only the last listener presents a different, untrusted key. No request
        # failures are simulated. The CA-verifying client and Chrome must agree.
        other = self.home / 'different-ca'
        other.mkdir()
        wrong = copy.copy(self.tls)
        wrong.server = invitations.LoopbackSettings(other).server
        self.preview.share._checks[self.ports[-1]].settings = wrong
        with self.assertRaisesRegex(httpx.ConnectError, 'CERTIFICATE_VERIFY_FAILED'):
            self.remote.get(self.urls[-1])
        self.assertEqual(self.remote.get(self.urls[0]).status_code, 403)

        # A second Chrome process has its own temporary user data and trusts
        # only the expected fixture key in addition to its default trust.
        recipient = browser('--ignore-certificate-errors-spki-list=' + self.tls.pin)
        mobile = recipient.new_context(locale='ru-RU', has_touch=True, is_mobile=True,
                                       viewport=dict(width=390, height=844), service_workers='block')
        self.addCleanup(mobile.close)
        mobile.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/')
                     or r.request.url in self.urls else r.abort())
        message = 'http://127.0.0.1:12345/message'
        mobile.route(message, lambda r: r.fulfill(content_type='text/html', body=f'<a href="{link}">Open</a>'))
        phone = mobile.new_page()
        phone.set_default_timeout(9000)
        posts, finish = [], []
        phone.on('request', lambda r: posts.append(r.url) if r.method == 'POST' and (
            r.url.startswith(self.tls.origin + '/') or r.url in self.urls) else None)
        phone.route(self.tls.origin + '/check/finish', lambda item: finish.append(item))
        phone.goto(message)
        with phone.expect_response(self.tls.origin + '/check') as landing:
            phone.get_by_role('link').tap()
        self.assertEqual(landing.value.status, 200)
        expect(phone.locator('#check')).to_be_enabled()
        self.assertEqual(posts, [])
        self.assertEqual(phone.url, self.tls.origin + '/check')
        self.assertNotIn(ticket, phone.content())
        with phone.expect_request(self.tls.origin + '/check/finish'):
            phone.locator('#check').tap()
        page.bring_to_front()
        expect(page.locator('#reach-status')).to_have_attribute('data-state', 'checking')
        expect(page.locator('#reach-status')).to_contain_text('Waiting for the report')
        expect(qr).to_have_count(0)
        expect(page.locator('#reach-copy')).to_be_hidden()
        expect(page.locator('#reach-revoke')).to_be_visible()
        self.assertCountEqual(posts, [self.tls.origin + '/check/begin', *self.urls,
                                      self.tls.origin + '/check/finish'])
        report = finish[0].request.post_data_json
        self.assertTrue(report['proofs'][0])
        self.assertIsNone(report['proofs'][1])
        self.handshake('begin', dict(ticket=ticket, confirm_variants=True), 404)
        self.handshake('finish', dict(report, proofs=report['proofs'][::-1]), 404)
        self.assertTrue(self.post('reach-status')['checking'])
        finish[0].continue_()
        expect(phone.locator('#status')).to_contain_text('Основной порт ответил')
        expect(page.locator('#reach-status')).to_have_attribute('data-state', 'partial')
        for panel in (phone.locator('#results li'), page.locator('#reach-entries li')):
            expect(panel).to_have_count(3)
            for i, port in enumerate(self.ports):
                expect(panel.nth(i)).to_contain_text('HTTPS ' + str(port))
        expect(page.locator('#reachability')).to_contain_text('cannot verify a VPN connection')
        expect(phone.locator('#results li').last).to_contain_text('Нет подтверждения')
        expect(page.locator('#reach-entries li').last).to_contain_text('No valid request received before the report.')
        status = self.post('reach-status')
        self.assertIs(status['entries'][-1]['request_received'], False)
        self.assertEqual([r['state'] for r in status['entries']], ['confirmed', 'confirmed', 'failed'])
        for marker in (ticket, report['challenge'], report['proofs'][0], self.tls.host):
            self.assertNotIn(marker, json.dumps(status))
        self.wait_closed()
        profile = self.post('status')
        self.assertFalse(profile['running'] or profile['tunnel'] or profile['devices']['served'])
        self.assertEqual(profile['devices']['store'], 'not_created')
