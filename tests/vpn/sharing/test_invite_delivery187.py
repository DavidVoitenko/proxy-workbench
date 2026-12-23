"""Activated invitation status with disposable HTTPS and synthetic device accounting."""
import json
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import (
    usage as device_usage, invite_page as vpn_invite_page, server as vpn_subscription,
)
from tests.vpn.sharing import test_invite_flow135 as flow, test_invite_links139 as links
from tests.support import web_support


class Delivery(unittest.TestCase):
    setUp = flow.InvitationFlow.setUp
    start = flow.InvitationFlow.start
    grant = flow.InvitationFlow.grant
    post = flow.InvitationFlow.post
    invite = flow.InvitationFlow.invite
    claim = flow.InvitationFlow.claim

    def review(self, url, expected=200, **extra):
        token = url.rsplit('/', 1)[-1]
        answer = self.remote.post('/invite/status', headers={'Origin': self.tls.origin},
                                  json=dict(token=token, **extra))
        self.assertEqual(answer.status_code, expected)
        self.assertIn('no-store', answer.headers['cache-control'])
        if expected != 200:
            self.assertFalse(answer.content)
            return
        data = answer.json()
        self.assertEqual(set(data), {'reply', 'expires_at', 'port', 'remaining', 'observed'})
        for marker in ('grt_', 'pwg_', 'inv_', 'ses_', '127.0.0.1', self.selection[0]['id']):
            self.assertNotIn(marker, answer.text)
        return data

    def test_delivery_is_separate_from_browser_check_and_traffic(self):
        grant, ticket = self.invite()
        self.review(ticket, 404)
        url = self.claim(ticket).json()['url']
        initial = self.review(url)
        self.assertEqual(initial['reply'], 'waiting')
        self.assertEqual(initial['remaining'], 12_000_000)
        self.assertIs(initial['observed'], False)
        browser = self.remote.get(url, headers={'X-PWB-Invite-Check': '1'})
        self.assertEqual(browser.status_code, 200)
        self.assertEqual(self.review(url), initial)
        app = self.remote.get(url)
        self.assertEqual(app.status_code, 200)
        self.assertEqual(self.review(url), dict(initial, reply='sent'))
        unchanged = self.remote.get(url, headers={'If-None-Match': app.headers['etag']})
        self.assertEqual(unchanged.status_code, 304)
        self.assertEqual(self.review(url), dict(initial, reply='unchanged'))
        row, = self.post('status')['devices']['served']
        self.assertEqual(row['delivery'], self.review(url))
        self.assertEqual(row['grant']['id'], grant)
        self.assertEqual(self.post('activity')['entries'][0]['sent'], 2)

    def test_only_same_claim_peer_within_window_and_before_revocation(self):
        first, ticket = self.invite()
        other, _ = self.invite()  # Keep the private listener open after revocation.
        url = self.claim(ticket).json()['url']
        share = self.server.app.vpn_preview.share
        self.review(url, 404, id=other)
        self.review('pwg_' + 'a' * 43, 404)
        local = self.post('issue', **self.options)
        self.review(local['url'], 404)
        with patch.dict(share.phone._peers, {first: b'wrong peer'}):
            self.review(url, 404)
        with patch.object(share.owner, '_monotonic', return_value=share.owner._monotonic() + 61):
            self.review(url, 404)
            self.assertIsNotNone(share.delivery(first))
        with patch.object(share.owner, '_permits_delivery', return_value=False):
            self.review(url, 404)
        self.post('revoke', id=first, confirm=True)
        self.review(url, 404)
        self.assertIsNone(share.delivery(first))
        self.assertNotIn(first, share._claims)

    def test_only_verified_post_activation_gateway_transfers_on_this_grant(self):
        first, ticket = self.invite()
        other, second = self.invite()
        share = self.server.app.vpn_preview.share
        now = int(share.owner._clock()) + 5
        ledger = device_usage.DeviceUsageStore(self.home, clock=lambda: now)
        meter = 'gw-' + 'b' * 32

        def settle(key, name, kind='local_gateway', **changes):
            ledger.start_session(key, 'ses_' + name, source_kind=kind, meter_id=meter)
            ledger.end_session('ses_' + name, **dict(dict(bytes_up=20, bytes_down=80, requests=1), **changes))

        with patch.object(self.server.app.vpn_preview, '_clock', side_effect=lambda: now):
            settle(first, 'prior')
            now += 1
            url = self.claim(ticket).json()['url']
            other_url = self.claim(second).json()['url']
            now += 2
            settle(first, 'adapter', 'device_adapter')
            settle(first, 'uncertain', verified=False)
            settle(first, 'failure', errors=1, failed_bytes=100)
            settle(first, 'empty', bytes_up=0, bytes_down=0)
            settle(other, 'elsewhere')
            self.assertIs(self.review(url)['observed'], False)
            self.assertIs(self.review(other_url)['observed'], True)
            settle(first, 'success')
            seen = self.review(url)
            self.assertIs(seen['observed'], True)
            self.assertEqual(seen['reply'], 'waiting')
            self.assertEqual(seen['remaining'], 12_000_000 - 500)
            self.assertEqual(share.delivery(first), seen)
            settle(first, 'budget', bytes_down=12_000_000)
            exhausted = self.review(url)
            self.assertEqual((exhausted['port'], exhausted['remaining']), ('exhausted', 0))
            ledger.revoke_device(first, suspend=True, confirm=True)
            self.assertEqual(self.review(url)['port'], 'restricted')

    def test_no_meter_and_expired_subscription(self):
        invite = self.post('invite', **dict(self.options, minutes=1), confirm_share=True)
        url = self.claim(invite['invitation'].split('#')[1]).json()['url']
        self.invite()
        data = self.review(url)
        self.assertIsNone(data['remaining'])
        self.assertIs(data['observed'], False)
        store = self.server.app.vpn_preview.share.owner._store
        with patch.object(store, '_clock', return_value=data['expires_at'] + 1):
            self.review(url, 404)


@unittest.skipUnless(shutil.which('node'), 'node required for recipient JS')
class Recipient(unittest.TestCase):
    def test_review_refresh_and_clear(self):
        dom = links.DOM.replace("'claim','actions'", """'connection','reviewSteps','review','profileResult',
          'delivery','works','trouble','verdict','claim','actions'""").replace(
            'events:{},', 'events:{},setAttribute(){},').replace(
            'Date:{now:()=>time.now}', 'Date:class extends Date {static now(){return time.now;}}').replace(
            'assert.equal(path,address);', """
            if (path === '/invite/status') {
              assert.deepEqual(JSON.parse(opts.body),{token});
              return {status:200, redirected:false, json:async()=>override.report};
            }
            assert.equal(opts.headers['X-PWB-Invite-Check'],'1');
            assert.equal(path,address);""")
        web_support.node_ok('const script=' + json.dumps(vpn_invite_page.script().decode()) +
                            ';const media=' + json.dumps(vpn_subscription._TYPES) + ';\n' + dom + r"""
        (async()=>{
          const report={expires_at:1800000000,reply:'unchanged',observed:false,port:'paused',remaining:42};
          const s=await recipient('clash',{report});
          await s.e.check.click();
          await s.e.review.click();
          assert.match(s.e.delivery.textContent,/304/);
          assert.match(s.e.delivery.textContent,/paused/);
          assert.match(s.e.delivery.textContent,/Route use is unconfirmed/);
          await s.e.works.click();
          assert.match(s.e.delivery.textContent,/Route use is unconfirmed/);
          s.e.language.change('ru');
          assert.match(s.e.delivery.textContent,/не подтверждено/);
          report.observed=true;
          await s.e.review.click();
          assert.match(s.e.delivery.textContent,/зафиксировал трафик/);
          await s.e.clear.click();
          await s.e.review.click();
          assert.match(s.e.delivery.textContent,/Статус недоступен/);
          assert.deepEqual(s.calls,['POST','GET','POST','POST']);
          s.privatePage();
        })();
        """)
