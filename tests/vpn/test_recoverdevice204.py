"""One private retry after a truncated TLS response, using disposable loopback listeners."""
import base64
from dataclasses import astuple
import json
import os
from pathlib import Path
import secrets
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import usage as device_usage
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.sharing import test_invite_flow135 as flow


class RecoverDevice(unittest.TestCase):
    setUp = flow.InvitationFlow.setUp
    start = flow.InvitationFlow.start
    grant = flow.InvitationFlow.grant
    post = flow.InvitationFlow.post
    invite = flow.InvitationFlow.invite

    @property
    def share(self):
        return self.server.app.vpn_preview.share

    def send(self, body, expected=200, path='/claim'):
        reply = self.remote.post(path, headers={'Origin': self.tls.origin}, json=body)
        self.assertEqual(reply.status_code, expected)
        self.assertIn('no-store', reply.headers['cache-control'])
        if expected != 200:
            self.assertFalse(reply.content)
        else:
            return reply.json()

    def test_only_exact_request_can_retry_once_and_receipt_closes_window(self):
        grant, ticket = self.invite()
        body = dict(ticket=ticket, retry_key=secrets.token_hex(32))
        for bad in [None, '', ['a'], 'A' * 64, 'a' * 63, 'a' * 64 + '\n']:
            self.send(dict(body, retry_key=bad), 404)
        first = self.send(body)
        claim = self.share._claims[grant]
        ledger = self.share._ledger
        (index, row), = ledger._replies.items()
        stored = repr((index, astuple(row), vars(ledger), self.post('status')))
        for value in (ticket, body['retry_key'], first['url'].split('/')[-1]):
            self.assertNotIn(value, stored)
        self.send(dict(ticket=ticket), 404)
        wrong = dict(body, retry_key=secrets.token_hex(32))
        self.send(wrong, 404)
        self.send(wrong, 204, '/invite/received')
        with self.assertRaises(VpnError):
            ledger.claim_for_delivery(**body, peer='127.0.0.2')
        with patch.object(self.share.owner, '_limited', return_value=True):
            self.send(body, 404)
        self.assertEqual(first, self.send(body))
        self.assertIs(self.share._claims[grant], claim)
        self.assertFalse(ledger._replies)
        self.send(body, 404)
        _, ticket = self.invite()
        body.update(ticket=ticket)
        self.send(body)
        self.send(body, 204, '/invite/received')
        self.assertFalse(ledger._replies)
        self.send(body, 404)
        _, ticket = self.invite()
        self.send(dict(ticket=ticket))
        self.send(dict(body, ticket=ticket), 404)

    def test_deadline_and_revocation_never_reopen_or_extend_the_grant(self):
        _, ticket = self.invite()
        body = dict(ticket=ticket, retry_key=secrets.token_hex(32))
        ledger = self.share._ledger
        first = self.send(body)
        deadline = next(iter(ledger._replies.values())).deadline
        self.assertLessEqual(deadline, ledger._now() + 30)
        with patch.object(ledger, '_clock', return_value=deadline):
            self.send(body, 404)
        self.send(body, 404)
        self.assertEqual(self.remote.get(first['url']).status_code, 200)
        revoked, ticket = self.invite()
        body.update(ticket=ticket)
        self.send(body)
        self.post('revoke', id=revoked, confirm=True)
        self.assertFalse(ledger._replies)
        self.send(body, 404)
        other, ticket = self.invite()
        body.update(ticket=ticket)
        self.send(body)
        with patch.object(ledger, '_monotonic', return_value=ledger._monotonic() + 31):
            self.assertEqual(ledger.sweep(), ())
        self.assertFalse(ledger._replies)
        self.assertTrue(ledger.is_active(other))

    def test_optional_budget_and_original_invitation_deadline(self):
        public = self.post('invite', **self.options, confirm_share=True)
        body = dict(ticket=public['invitation'].split('#')[1], retry_key=secrets.token_hex(32))
        self.assertEqual(self.send(body), self.send(body))
        _, ticket = self.invite()
        body.update(ticket=ticket)
        self.send(body)
        with patch.object(self.share, '_device_access', return_value=None):
            self.send(body, 404)
        _, ticket = self.invite()
        body.update(ticket=ticket)
        ledger = self.share._ledger
        deadline = next(iter(ledger._pending.values())).deadline
        with patch.object(ledger, '_clock', return_value=deadline - 1):
            self.send(body)
        with patch.object(ledger, '_clock', return_value=deadline):
            self.send(body, 404)

    def test_exhausted_budget_and_changed_selection_block_recovery(self):
        grant, ticket = self.invite()
        body = dict(ticket=ticket, retry_key=secrets.token_hex(32))
        self.send(body)
        meter = device_usage.DeviceUsageStore(self.home)
        session = 'ses_' + 'a' * 24
        meter.start_session(grant, session, source_kind='local_gateway', meter_id='gw-' + 'b' * 32)
        meter.end_session(session, bytes_up=12_000_000, bytes_down=0, requests=1)
        self.assertEqual(meter.check_access(grant)['remaining_bytes'], 0)
        self.send(body, 404)
        _, ticket = self.invite()
        body.update(ticket=ticket)
        self.send(body)
        self.desk._db['session'].execute("UPDATE personal SET checked_at=0")
        self.send(body, 404)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_loses_body_after_acceptance_and_recovers_in_original_tab(self):
        from playwright.sync_api import sync_playwright, expect
        runtime = self.enterContext(sync_playwright())
        chrome = runtime.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server',
            '--ignore-certificate-errors-spki-list=' + self.tls.pin])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='ru-RU', service_workers='block', is_mobile=True, has_touch=True)
        self.addCleanup(context.close)
        context.route('**/*', lambda r: r.continue_() if r.request.url.startswith(self.tls.origin + '/') else r.abort())
        page = context.new_page()
        page.set_default_timeout(7000)
        page.clock.install()
        grant, ticket = self.invite()
        picture = Path(__file__).parents[2] / 'docs/assets/screenshots/results-light.png'
        png = base64.b64encode(picture.read_bytes()).decode('ascii')
        self.post('invite-pictures', id=grant, ticket=ticket, pictures={'installImage': png},
                  confirm_pictures=True, sequence=1)
        handler = self.share._server.RequestHandlerClass
        send = handler._send
        committed = []

        def truncate(request, status, content=b'', mime=None, **options):
            if request.path == '/claim' and status == 200 and not committed:
                committed.append((self.share._claims[grant], json.loads(content)['url']))
                request.close_connection = request._reply_started = True
                request.send_response_only(200)
                request.send_header('Content-Type', mime)
                request.send_header('Content-Length', str(len(content)))
                request.send_header('Connection', 'close')
                request.end_headers()
                request.wfile.write(content[:3])
                return
            return send(request, status, content, mime, **options)

        self.enterContext(patch.object(handler, '_send', truncate))
        requests = []
        page.on('request', lambda r: requests.append(r.post_data_json) if r.url.endswith('/claim') else None)
        invitation = self.tls.origin + '/invite#' + ticket
        page.goto(invitation)
        page.locator('#claim').click()
        expect(page.locator('#claim')).to_have_text('Повторить активацию')
        expect(page.locator('#actions')).to_be_hidden()
        self.assertEqual(len(committed), 1)
        self.assertEqual(len(requests), 1)
        self.assertEqual(page.url, self.tls.origin + '/invite')
        self.assertFalse(any(s in page.content() for s in (ticket, requests[0]['retry_key'], 'pwg_')))
        self.assertTrue(page.evaluate('!history.state && !localStorage.length && !sessionStorage.length'))
        other = context.new_page()
        other.goto(invitation)
        other.locator('#claim').click()
        expect(other.locator('#status')).to_contain_text('Не удалось активировать')
        expect(other.locator('#actions')).to_be_hidden()
        page.select_option('#language', 'en')
        page.clock.fast_forward(10000)
        with page.expect_response('**/invite/received') as receipt:
            page.get_by_role('button', name='Retry activation').click()
        self.assertEqual(receipt.value.status, 204)
        self.assertEqual(len(requests), 2)
        self.assertTrue(requests[0] == requests[1])
        self.assertIs(self.share._claims[grant], committed[0][0])
        expect(page.locator('#pictures img')).to_be_visible()
        with page.expect_response('**/sub/*') as result:
            page.locator('#check').click()
        self.assertTrue(result.value.url == committed[0][1])
        expect(page.locator('#status')).to_have_text('The subscription profile is available.')
        page.clock.fast_forward(50001)
        expect(page.locator('#actions')).to_be_hidden()
        expect(page.locator('#pictures img')).to_have_count(0)
