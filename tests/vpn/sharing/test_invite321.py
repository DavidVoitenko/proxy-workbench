"""Preserve a single profile retry during an offline or background interruption."""
import json
import os
import shutil
import unittest

from proxy_workbench.vpn.sharing import invite_page as vpn_invite_page, server as vpn_subscription
from tests.vpn.sharing import test_invite_links139 as links
from tests.project import test_mobilehandoff213 as mobile, test_paired211 as browser
from tests.support import web_support


@unittest.skipUnless(shutil.which('node'), 'node required for recipient JS')
class RetryWindow(unittest.TestCase):
    def test_return_to_foreground_requires_a_real_click_before_the_original_deadline(self):
        dom = links.DOM.replace("'claim','actions'", "'resumeFile','stopWait','claim','actions'").replace(
            'events:{},', 'events:{},after(){},before(){},removeEventListener(k){delete this.events[k];},'
        ).replace('assert.equal(path,address);', """
          if (opts.headers['X-PWB-Refresh'].startsWith('start ')) {
            document.hidden = true;
            throw new TypeError('network');
          }
          assert.equal(path,address);
        """).replace('URL, AbortController,', 'URL, TypeError, AbortController,')
        web_support.node_ok('const script=' + json.dumps(vpn_invite_page.script().decode()) +
                            ';const media=' + json.dumps(vpn_subscription._TYPES) + ';\n' + dom + r"""
        (async()=>{
          for (const elapsed of [29999, 30000]) {
            const s = await recipient('sing-box');
            const pending = s.e.check.click();
            await new Promise(resolve => setImmediate(resolve));
            const resume = s.e.resumeFile;
            assert.equal(resume.hidden, false);
            await resume.click();
            s.document.hidden = false;
            await resume.click(false);
            assert.deepEqual(s.calls, ['POST','GET']);
            assert.equal(s.e.copy.disabled, true);
            s.time.now += elapsed;
            await resume.click();
            await pending;
            assert.equal(resume.hidden, true);
            assert.equal(resume.events.click, undefined);
            assert.equal(s.e.open.disabled, elapsed >= 30000);
            assert.equal(s.calls.length, elapsed >= 30000 ? 2 : 3);
            s.privatePage();
          }
        })();
        """)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PendingRetry(unittest.TestCase):
    start = mobile.MobileHandoff.start
    grant = mobile.MobileHandoff.grant
    post = mobile.MobileHandoff.post
    record = mobile.MobileHandoff.record
    issue = mobile.MobileHandoff.issue
    counts = mobile.MobileHandoff.counts
    interrupt = mobile.MobileHandoff.interrupt
    verify_pair = mobile.MobileHandoff.verify_pair

    def setUp(self):
        browser.StalledInvite.setUp(self)
        self.subs = self.preview.subscriptions
        self.requests = []
        self.page.on('request', lambda r: self.requests.append(r) if '/sub/' in r.url else None)
        self.resume = self.page.locator('#resumeFile')

    def activate(self, platform):
        issued = self.issue('sing-box' if platform == 'ios' else 'clash')
        self.key = issued['grant']['id']
        self.page.goto(issued['invitation'])
        self.page.select_option('#platform', platform)
        with self.page.expect_response('**/claim') as claim:
            self.page.locator('#claim').click()
        self.snapshot = claim.value.json()['snapshot']

    def lose_body(self, button='check'):
        from playwright.sync_api import expect
        # The real loopback server interrupts an authorized body. Only the
        # browser's connectivity indicator is simulated.
        page = self.page
        page.evaluate("Object.defineProperty(navigator,'onLine',{value:false,configurable:true})")
        with self.interrupt() as profiles:
            page.locator('#' + button).click()
            expect(self.resume).to_be_visible()
        self.assertEqual(len(profiles), 1)
        page.evaluate("delete navigator.onLine; window.dispatchEvent(new Event('online'))")
        expect(page.locator('#check')).to_be_disabled()
        return profiles[0]

    def test_ios_resume_verifies_one_use_and_reports_no_app_request(self):
        from playwright.sync_api import expect
        self.activate('ios')
        self.lose_body()
        expect(self.resume).to_have_text('Запросить тот же файл')
        expect(self.page.locator('#copy')).to_be_disabled()
        self.page.select_option('#language', 'en')
        self.page.clock.fast_forward(9000)
        self.assertEqual(self.counts(self.key), (1, 0))
        expect(self.resume).to_have_text('Retry the same file')
        with self.page.expect_response('**/invite/verified') as receipt:
            self.resume.click()
        self.assertEqual(receipt.value.status, 204)
        self.verify_pair('profile')
        self.assertEqual(self.counts(self.key), (1, 1))
        self.assertEqual(self.preview.share.delivery(self.key)['reply'], 'waiting')
        expect(self.page.locator('#open')).to_be_enabled()
        expect(self.resume).to_be_hidden()

    def test_android_retry_only_for_confirmed_download(self):
        from playwright.sync_api import expect
        self.activate('android')
        page = self.page
        page.locator('#check').click()
        page.locator('#startup summary').click()
        page.once('dialog', lambda d: d.accept())
        self.lose_body('download')
        page.locator('#startup summary').click()
        expect(self.resume).to_be_hidden()
        page.locator('#startup summary').click()
        page.once('dialog', lambda d: d.dismiss())
        page.locator('#download').click()
        self.assertEqual(len(self.requests), 2)
        page.once('dialog', lambda d: d.accept())
        original = self.lose_body('download')
        expect(page.locator('#fileStatus')).to_contain_text('Запросить тот же файл')
        with page.expect_download() as downloaded:
            self.resume.click()
        self.assertTrue(downloaded.value.path().read_bytes() == original)
        self.verify_pair('startup')
        self.assertEqual(self.counts(self.key), (3, 2))
        self.assertEqual(len(self.requests), 4)

    def test_stop_timeout_and_page_expiry_discard_pending_retry(self):
        from playwright.sync_api import expect
        self.activate('ios')
        page = self.page
        self.lose_body()
        page.locator('#stopWait').click()
        expect(self.resume).to_be_hidden()
        self.lose_body()
        page.clock.fast_forward(30001)
        expect(self.resume).to_be_hidden()
        expect(page.locator('#check')).to_be_enabled()
        page.clock.fast_forward(20000)
        self.lose_body()
        page.clock.fast_forward(10000)
        expect(self.resume).to_be_hidden()
        expect(page.locator('#actions')).to_be_hidden()
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(self.counts(self.key), (3, 0))
        self.assertFalse(self.errors)

    def test_revoke_while_offline_prevents_recovery(self):
        from playwright.sync_api import expect
        self.activate('ios')
        self.issue('clash')  # Keep the loopback server open after revocation.
        self.lose_body()
        self.post('revoke', id=self.key, confirm=True)
        with self.page.expect_response('**/sub/*') as response:
            self.resume.click()
        self.assertEqual(response.value.status, 404)
        expect(self.page.locator('#copy')).to_be_disabled()
        expect(self.page.locator('#open')).to_be_disabled()
        expect(self.resume).to_be_hidden()
        self.assertEqual(len(self.requests), 2)
