"""Hiddify Android invitation and HTTPS refresh contract. No APK or real accounts."""
import base64
import json
import shutil
import unittest
from urllib.parse import urlsplit

from proxy_workbench.vpn.sharing import invite_page as vpn_invite_page, server as vpn_subscription
from tests.vpn.sharing import test_invite_links139 as links
from tests.project import test_mobileclient215 as fixture
from tests.support import web_support
from tests.proxies.own.test_country_export_flow134 import HOSTS


class HiddifyInvitation(fixture._Subscription, unittest.TestCase):
    def issue(self):
        invitation = self.post('invite', **dict(self.options, format='base64', confirm_share=True))
        claim = self.claim(urlsplit(invitation['invitation']).fragment)
        self.assertEqual(claim.status_code, 200)
        return invitation['grant']['id'], claim.json()

    def read(self, url, hosts, hours, headers=None):
        response = self.remote.get(url, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['content-type'], 'text/plain; charset=us-ascii')
        self.assertEqual(response.headers['profile-title'], 'Proxy Workbench')
        self.assertEqual(response.headers['profile-update-interval'], str(hours))
        data = base64.b64decode(response.content.removesuffix(b'\n'), validate=True)
        expected = [f'https://{host}:8080'.encode() for host in hosts]
        self.assertTrue(sorted(data.splitlines()) == sorted(expected))
        return response.content

    def test_verified_page_import_refresh_and_revocation(self):
        _, other = self.activate(format='base64')
        key, claim = self.issue()
        self.assertEqual(claim['kind'], 'base64')
        url = claim['url']
        page = self.read(url, HOSTS[:2], 1, {
            'X-PWB-Invite-Check': '1', 'If-Match': claim['snapshot']['profile'],
            'X-PWB-Refresh': 'start ' + 'a' * 32,
        })
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'waiting')
        self.assertTrue(self.read(url, HOSTS[:2], 1) == page)
        self.assertEqual(self.preview.share.delivery(key)['reply'], 'sent')
        self.narrow(key)
        self.read(url, HOSTS[1:2], 4)
        self.assertFalse(self.panel(key)['pending'])
        self.post('revoke', id=key, confirm=True)
        blocked = self.remote.get(url)
        self.assertEqual((blocked.status_code, len(blocked.content)), (404, 0))
        self.assertNotIn('profile-title', blocked.headers)
        self.assertTrue(self.read(other, HOSTS[:2], 1) == page)

    def test_mixed_exits_refused_before_invitation(self):
        mixed = self.entries[:1] + self.grant(scheme='socks5h')
        refusal = self.post('invite', 400, **dict(self.options, format='base64', confirm_share=True,
                                                  selection=mixed))
        self.assertEqual(refusal['code'], 'https_exit_required')
        self.assertNotIn('invitation', refusal)


@unittest.skipUnless(shutil.which('node'), 'node required for recipient JS')
class AndroidHandoff(unittest.TestCase):
    def test_only_explicit_hiddify_on_android_after_verified_check(self):
        self.assertIn(b'<option value="hiddify">', vpn_invite_page.page())
        web_support.node_ok('const script=' + json.dumps(vpn_invite_page.script().decode()) +
                            ';const media=' + json.dumps(vpn_subscription._TYPES) + ';\n' + links.DOM + r"""
        (async()=>{
          const s = await recipient('base64');
          await s.e.check.click();
          assert.equal(s.e.open.hidden,true);
          await s.e.open.click();
          s.e.client.change('hiddify');
          assert.equal(s.e.open.textContent,'Open in Hiddify');
          assert.match(s.e.guide.textContent,/without routing rules/);
          await s.e.open.click(false);
          s.nav.userActivation.isActive=false;
          await s.e.open.click();
          s.nav.userActivation.isActive=true;
          for (const platform of ['ios','linux']) {
            s.e.platform.change(platform);
            assert.equal(s.e.open.hidden,true);
            assert.match(s.e.steps.textContent,/select Android/);
            await s.e.open.click();
          }
          s.e.platform.change('android');
          s.e.client.change('manual');
          await s.e.open.click();
          s.e.client.change('hiddify');
          s.e.language.change('ru');
          assert.equal(s.e.open.textContent,'Открыть в Hiddify');
          assert.equal(s.handoffs.length,0);
          await s.e.open.click();
          assert.deepEqual(s.handoffs,['hiddify://import/'+s.address]);
          assert.deepEqual(s.calls,['POST','GET']);
          s.privatePage();
          s.time.now+=60000;
          await s.e.open.click();
          assert.equal(s.handoffs.length,1);
          for (const [kind,opts] of [
            ['sing-box',{}], ['clash',{}], ['links',{}],
            ['base64',{status:404}],
            ['base64',{redirected:true}], ['base64',{url:'http://127.0.0.1/'}]
          ]) {
            const test = await recipient(kind,opts);
            test.e.client.change('hiddify');
            await test.e.open.click();
            await test.e.check.click();
            await test.e.open.click();
            assert.equal(test.handoffs.length,0);
            test.privatePage();
          }
        })();
        """)
