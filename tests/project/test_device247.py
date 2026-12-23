"""A verified page read and subsequent client requests on disposable HTTPS."""
import hmac
import json
import os
import unittest
from unittest.mock import patch

import httpx

from tests.project import test_handoff225 as fixture, test_rollover211 as protocol


HEADER = 'X-PWB-Page-Challenge'


class Activation(unittest.TestCase):
    setUp = fixture.Handoff.setUp
    start = fixture.Handoff.start
    grant = fixture.Handoff.grant
    post = fixture.Handoff.post
    claim = fixture.Handoff.claim
    record = fixture.Handoff.record
    compose = fixture.Handoff.compose
    counts = fixture.Handoff.counts
    devices = fixture.Handoff.devices
    interrupt = fixture.Handoff.interrupt

    def invite(self):
        return self.post('invite', **dict(self.options, selection=self.entries[:1]),
                         confirm_share=True, device_limit_mb=12)

    def issue(self):
        issued = self.invite()
        response = self.claim(issued['invitation'].split('#')[1])
        self.assertEqual(response.status_code, 200)
        return issued['grant']['id'], response.json()

    def check(self, claim):
        return self.remote.get(claim['url'], headers=protocol.START | fixture.PAGE |
                               {'If-Match': claim['snapshot']['profile']})

    def proof(self, claim):
        reply = self.check(claim)
        self.assertEqual(reply.status_code, 200)
        return hmac.digest(bytes.fromhex(reply.headers[HEADER]), reply.content, 'sha256').hex()

    def receive(self, receipt, status=204, **extra):
        reply = self.remote.post('/invite/verified', json=dict(receipt=receipt, **extra),
                                 headers={'Origin': self.tls.origin})
        self.assertEqual((reply.status_code, reply.content), (status, b''))
        self.assertIn('no-store', reply.headers['cache-control'])

    def test_only_complete_page_write_and_newer_requests_count(self):
        key, claim = self.issue()
        url = claim['url']
        other, _ = self.issue()
        self.assertNotIn(HEADER, self.remote.get(url, headers=fixture.PAGE).headers)
        self.assertNotIn(HEADER, self.remote.get(url, headers=protocol.START | fixture.PAGE | fixture.STARTUP |
                                               {'If-Match': claim['snapshot']['startup']}).headers)
        self.assertNotIn(HEADER, self.remote.get(url).headers)
        with self.interrupt(), self.remote.stream('GET', url, headers=protocol.START | fixture.PAGE |
                                                {'If-Match': claim['snapshot']['profile']}) as cut:
            broken = cut.headers[HEADER]
            with self.assertRaises(httpx.RemoteProtocolError):
                cut.read()
        self.receive(broken, 404)
        reply = self.check(claim)
        challenge = bytes.fromhex(reply.headers[HEADER])
        self.receive(challenge.hex(), 404)
        self.receive(hmac.digest(challenge, reply.content[:-1], 'sha256').hex(), 404)
        first = hmac.digest(challenge, reply.content, 'sha256').hex()
        second = self.proof(claim)
        self.assertTrue(first != second)
        self.receive(first, 404)
        self.receive(second, 404, id=other)
        self.assertIsNone(self.devices()[key]['activation']['verified_at'])
        # Client refresh while the acknowledgement is lost. Count it from
        # the completed write, including when both occur in the same second.
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': '*'}).status_code, 304)
        before = self.counts(key)
        self.receive(second)
        row = self.devices()[key]
        info = row['activation']
        self.assertIsInstance(info['verified_at'], int)
        self.assertEqual((info['revision'], info['after']), (0, 1))
        self.assertEqual(row['profile_refresh']['result'], 'not_modified')
        self.assertEqual(row['profile_refresh']['number'], info['after'] + 1)
        self.assertIsNone(self.devices()[other]['activation']['verified_at'])
        with patch.object(self.subs, '_clock', return_value=self.subs._clock() + 2):
            self.receive(second)
        self.assertEqual(self.devices()[key]['activation'], info)
        self.assertEqual(self.counts(key), before)
        self.assertEqual(row['delivery']['remaining'], 12_000_000)
        self.assertNotIn(HEADER, self.check(claim).headers)
        self.assertEqual(self.devices()[key]['activation'], info)
        recipient = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                     json={'token': url.split('/')[-1]})
        self.assertEqual(recipient.status_code, 200)
        self.assertNotIn('activation', recipient.json())
        private = [first, second, broken, url.split('/')[-1], claim['snapshot']['profile'][1:-1], '127.0.0.1']
        self.assertFalse(any(value in json.dumps([self.devices(), self.subs._store.journal(), recipient.json()])
                             for value in private))

    def test_expiry_peer_revision_and_revocation_invalidate_receipt(self):
        key, claim = self.issue()
        proof = self.proof(claim)
        with patch.dict(self.preview.share.phone._peers, {key: b'wrong'}):
            self.receive(proof, 404)
        for clock in ('_monotonic', '_clock'):
            with patch.object(self.subs, clock, return_value=getattr(self.subs, clock)() + 61):
                self.receive(proof, 404)
                self.assertFalse(self.preview.share.activation(key)['page_window'])
        self.compose(key, 0, [1], 1)
        self.receive(proof, 404)
        row = self.devices()[key]
        self.assertIsNone(row['activation']['verified_at'])
        self.assertEqual((row['activation']['revision'], row['handoff']['revision']), (0, 1))
        replacement, fresh = self.issue()
        second = self.proof(fresh)
        self.post('revoke', id=replacement, confirm=True)
        self.receive(second, 404)
        self.assertNotIn(replacement, self.devices())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome is opt-in')
    def test_browser_recovers_without_reloading_or_losing_owner_edits(self):
        from playwright.sync_api import sync_playwright, expect
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        owner = str(self.owner.base_url).rstrip('/')
        context = chrome.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.set_default_timeout(10000)
        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith((owner + '/', self.tls.origin + '/'))
                      else r.abort())
        issued = self.invite()
        key = issued['grant']['id']
        page = context.new_page()
        page.goto(owner + '/#sources')
        panel = page.locator('#vpn-preview')
        panel.get_by_role('button', name='VPN setup', exact=True).click()
        check = panel.get_by_role('button', name='Check activation · ' + key[-8:])
        expect(panel).to_contain_text('Waiting for activation')
        edit = panel.locator('input[maxlength="40"]').first
        edit.fill('unsaved')
        minutes = panel.get_by_label('Minutes from now · ' + key[-8:], exact=True)
        minutes.fill('47')
        mobile = context.new_page()
        mobile.goto(issued['invitation'])
        with mobile.expect_response('**/claim') as claim:
            mobile.locator('#claim').click()
        url = claim.value.json()['url']
        check.click()
        expect(panel).to_contain_text('Check subscription in the original tab')
        mobile.route('**/invite/verified', lambda r: r.abort(), times=1)
        with mobile.expect_request('**/invite/verified') as receipt:
            mobile.locator('#check').click()
        proof = receipt.value.post_data_json['receipt']
        expect(mobile.locator('#ack')).to_contain_text('Check connection')
        check.click()
        expect(panel).to_contain_text('Page verification is unconfirmed')
        self.assertEqual(self.counts(key), (1, 1))
        mobile.select_option('#language', 'ru')
        expect(mobile.locator('#ack')).to_contain_text('Проверить подключение')
        with mobile.expect_response('**/invite/verified') as confirmed:
            mobile.locator('#review').click()
        self.assertEqual(confirmed.value.status, 204)
        expect(mobile.locator('#ack')).to_be_empty()
        check.click()
        expect(panel).to_contain_text('The page confirmed profile verification')
        expect(panel).to_contain_text('No external profile request since the page download')
        self.assertEqual(self.counts(key), (1, 1))
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': '*'}).status_code, 304)
        check.click()
        expect(panel).to_contain_text('HTTP 304 · no file sent')
        self.assertEqual(self.remote.get(url).status_code, 200)
        check.click()
        expect(panel).to_contain_text('Server sent the full profile')
        self.compose(key, 0, [1], 1)
        check.click()
        expect(panel).to_contain_text('Settings changed since activation')
        expect(panel).not_to_contain_text('Server sent the full profile')
        expect(edit).to_have_value('unsaved')
        expect(minutes).to_have_value('47')
        self.assertFalse(self.devices()[key].get('device_name'))
        self.assertEqual(self.counts(key), (3, 2))
        self.assertFalse(any(value in panel.inner_text() + mobile.content()
                             for value in (proof, 'workspace.inviteProgress.', url.split('/')[-1])))
        self.post('revoke', id=key, confirm=True)
        check.click()
        expect(panel).to_contain_text('This link is no longer active')
        expect(panel).not_to_contain_text('The page confirmed profile verification')
        expect(edit).to_have_count(0)
        expect(minutes).to_have_count(0)
