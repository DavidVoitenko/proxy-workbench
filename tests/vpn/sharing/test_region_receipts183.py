"""One owner reads signed-rule receipts for a local and two HTTPS links on loopback."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from threading import Event
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn.sharing import grants as vpn_grants, region as vpn_subscription_region
from tests.sites.regions import test_region155 as fixture, test_region_protocols181 as protocols
from tests.vpn.sharing import test_region163 as group
from tests.project import test_mobilehandoff213 as mobile, test_rollover211 as retry
from tests.vpn.test_vpn_preview import URL


class RuleReceipts(unittest.TestCase):
    start = fixture.RegionalRules.start
    grant = fixture.RegionalRules.grant
    post = fixture.RegionalRules.post
    claim = fixture.RegionalRules.claim
    record = fixture.RegionalRules.record
    activate = fixture.RegionalRules.activate
    release = fixture.RegionalRules.release
    policy = fixture.RegionalRules.policy
    signed = fixture.RegionalRules.signed
    publish = fixture.RegionalRules.publish
    follow = fixture.RegionalRules.follow
    local = protocols.SignedProtocols.local
    install = protocols.SignedProtocols.install
    cli = protocols.SignedProtocols.cli
    compose = retry.LostRefresh.compose
    interrupt = mobile.MobileHandoff.interrupt

    def setUp(self):
        protocols.SignedProtocols.setUp(self)
        self.subs = self.preview.subscriptions
        self.local_id, self.local_url = self.local(self.entries[:1])
        self.ids.append(self.local_id)
        self.review = self.install(8, protocols.ALL, allowed_ports=[443, 8443])
        self.follow()
        self.query = dict(self.review, action='subscription-region-receipts')

    def report(self):
        result = self.post(**self.query)
        self.assertEqual(result['digest'], self.query['digest'])
        for marker in ('one.invalid', 'fixture-', 'pwg_', self.key, 'acc_', 'grt_', self.clash,
                       self.url, self.local_url, '127.0.0.1', 'members', 'credentials'):
            self.assertNotIn(marker, json.dumps(result))
        self.assertEqual([r['id_suffix'] for r in result['devices']], [k[-8:] for k in self.ids])
        return result['devices']

    def narrow(self):
        self.subs.status()
        self.signed(9, dict(count=3, block=[1, 3], allowed_ports=[443], allowed_protocols=['https']))
        self.cli('--confirm')
        package = region_presets.desktop_selection(self.home, 'DE', self.key)
        self.query = dict(self.query, revision=9, digest=package['digest'])
        return group.compare(self.query)

    def test_assignment_auto_refresh_and_same_bytes_are_independent(self):
        old = [self.remote.get(u) for u in (self.clash, self.url, self.local_url)]
        self.assertTrue(all(r['full'] for r in self.report()))
        compare = self.narrow()
        before = self.subs._region_floor, self.subs._store._path.read_bytes()
        with patch.object(self.subs._pool, 'resolve', side_effect=AssertionError):
            plan = self.post(**compare)
            self.assertEqual([(r['status'], r['result'], r['full']) for r in self.report()],
                             [('ready', 'waiting', None)] * 3)
            self.assertEqual(before, (self.subs._region_floor, self.subs._store._path.read_bytes()))
            self.post(**group.advance(compare, plan))
            self.assertEqual([(r['revision'], r['result'], r['full']) for r in self.report()],
                             [(9, 'waiting', None)] * 3)
        new = self.remote.get(self.clash, headers={'If-None-Match': old[0].headers['etag']})
        self.assertIn('DOMAIN,three.invalid,REJECT', new.text)
        self.assertIn('DST-PORT,443', new.text)
        self.assertIn('DOMAIN,three.invalid,REJECT', self.remote.get(self.local_url).text)
        sent = self.report()
        self.assertEqual([r['result'] for r in sent], ['sent', 'waiting', 'sent'])
        self.assertEqual(self.remote.get(self.clash, headers={'If-None-Match': new.headers['etag']}).status_code, 304)
        first = self.report()[0]
        self.assertEqual((first['full'], first['result']), (sent[0]['full'], 'not_modified'))
        self.assertGreater(first['attempt']['number'], first['full']['number'])
        self.subs.status()
        self.signed(10, dict(count=3, block=[1, 3], allowed_ports=[443], allowed_protocols=['https']))
        self.cli('--confirm')
        self.post(expected=400, **self.query)
        self.query.update(revision=10, digest=region_presets.desktop_selection(self.home, 'DE', self.key)['digest'])
        self.assertFalse(any(r['full'] for r in self.report()))
        self.assertEqual(self.remote.get(self.clash).content, new.content)
        self.assertEqual([r['revision'] for r in self.report()], [10, 9, 9])
        self.assertEqual([bool(r['full']) for r in self.report()], [True, False, False])

    def test_truncated_body_then_304_and_page_check_do_not_create_full_receipts(self):
        handler = self.subs._server.RequestHandlerClass
        reply = handler._reply
        tags = []

        def truncate(request, status, body=b'', *args, **kwargs):
            tags.append(kwargs['tag'])
            write = request.wfile.write
            with patch.object(request.wfile, 'write', lambda data: write(data[:5] if data == body else data)):
                return reply(request, status, body, *args, **kwargs)

        with patch.object(handler, '_reply', truncate), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(self.local_url)
        self.assertEqual(self.report()[2]['result'], 'write_failed')
        self.assertEqual(self.remote.get(self.local_url, headers={'If-None-Match': tags[0]}).status_code, 304)
        self.assertEqual(self.remote.get(self.local_url, headers={'X-PWB-Invite-Check': '1'}).status_code, 200)
        self.assertEqual(self.remote.get(self.clash, headers={'X-PWB-Mihomo-Profile': '1'}).status_code, 404)
        rows = self.report()
        self.assertEqual([r['result'] for r in rows], ['waiting', 'waiting', 'not_modified'])
        self.assertFalse(any(r['full'] for r in rows))
        self.query = dict(self.install(9, [], allowed_ports=[443]), action=self.query['action'])
        self.assertEqual(self.remote.get(self.clash).status_code, 503)
        rows = self.report()
        self.assertEqual([r['result'] for r in rows], ['refused', 'waiting', 'waiting'])
        self.assertTrue(all(r['reason'] == 'protocols' and not r['full'] for r in rows))

    def test_lost_https_response_retry_and_same_release_profile_edit(self):
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(self.clash, headers=retry.START)
        lost = self.report()[0]
        self.assertEqual((lost['result'], lost['full']), ('write_failed', None))
        self.assertEqual(self.remote.get(self.clash, headers=retry.RETRY).status_code, 200)
        sent = self.report()[0]
        self.assertEqual(sent['full'], sent['attempt'])
        self.assertGreater(sent['full']['number'], lost['attempt']['number'])
        with self.interrupt(), self.assertRaises(httpx.RemoteProtocolError):
            self.remote.get(self.clash)
        later = self.report()[0]
        self.assertEqual((later['result'], later['full']), ('write_failed', sent['full']))
        revision = next(row['profile_refresh']['revision'] for row in self.post('status')['devices']['served']
                        if row['grant']['id'] == self.mihomo)
        self.compose(self.mihomo, revision, [1], 1)
        changed = self.report()[0]
        self.assertEqual((changed['revision'], changed['result'], changed['full']), (8, 'waiting', None))
        self.assertEqual(len(self.remote.get(self.clash).json()['proxies']), 1)
        self.assertEqual(self.report()[0]['result'], 'sent')

    def test_in_flight_get_cannot_satisfy_an_owner_advance(self):
        ready, resume = Event(), Event()

        def pause(_):
            ready.set()
            if not resume.wait(8):
                raise TimeoutError

        with patch.object(self.subs, '_device_traffic', pause), ThreadPoolExecutor(1) as pool:
            request = pool.submit(self.remote.get, self.url)
            try:
                self.assertTrue(ready.wait(5))
                self.assertEqual(self.report()[1]['result'], 'started')
                compare = self.narrow()
                self.post(**group.advance(compare, self.post(**compare)))
            finally:
                resume.set()
            self.assertEqual(request.result(timeout=5).status_code, 503)
        self.assertTrue(all(r['result'] == 'waiting' and not r['full'] for r in self.report()))

    def test_only_approved_links_current_package_and_authenticated_owner(self):
        self.assertEqual(self.owner.post(URL, json=self.query, headers={'X-Workbench-Token': ''}).status_code, 403)
        other, _ = self.activate()
        for change in (dict(ids=[]), dict(ids=[self.sing] * 2), dict(ids=self.ids + [other]),
                       dict(digest='0' * 64), dict(confirm=True), dict(country='FR'), dict(public_key='0' * 64)):
            self.post(expected=400, **dict(self.query, **change))
        self.post(expected=409, **dict(self.query, delivery_revision='stale'))
        with patch.object(region_presets, '_clock', return_value=self.now + 600):
            self.post(expected=400, **self.query)
        self.trust.rename(self.home / 'untrusted')
        self.post(expected=400, **self.query)

    def test_ended_links_override_completed_writes_even_during_review(self):
        for url in (self.clash, self.url, self.local_url):
            self.assertEqual(self.remote.get(url).status_code, 200)
        self.post('revoke', id=self.mihomo, confirm=True)
        installed = vpn_subscription_region._installed
        store = vpn_grants.GrantStore(self.home)
        calls = []

        def revoke(*args, **kwargs):
            result = installed(*args, **kwargs)
            calls.append(result[0])
            if len(calls) == 2:
                store.revoke(self.sing)
            return result

        with patch.object(vpn_subscription_region, '_installed', revoke):
            rows = self.report()
        self.assertEqual([r['status'] for r in rows], ['revoked', 'revoked', 'current'])
        self.assertEqual([bool(r['full']) for r in rows], [False, False, True])
        with patch.object(self.subs._store, '_clock', return_value=self.now + 3600):
            last = self.report()[-1]
            self.assertEqual((last['status'], last['full']), ('expired', None))

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_checks_exact_group_and_discards_stale_results(self):
        from playwright.sync_api import expect, sync_playwright

        self.narrow()
        extra, extra_url = self.local(self.entries[:1])
        browser = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        base = f'http://127.0.0.1:{self.server.server.server_port}/'
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
        page = context.new_page()
        page.set_default_timeout(10000)
        errors = []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))
        page.goto(base)
        page.locator('[data-tab="scan"]').first.click()
        area = page.locator('#region-options')
        area.locator('summary').first.click()
        area.locator('#region-options-country').fill('DE')
        area.get_by_role('button', name='Preview preset').click()
        panel = area.locator('#region-options-subscriptions')
        panel.get_by_role('button', name='Choose subscriptions').click()
        check = panel.get_by_role('button', name='Check downloads with signed rules')
        panel.get_by_role('checkbox', name=extra[-8:]).check()
        panel.get_by_role('button', name='Review selected subscriptions').click()
        page.once('dialog', lambda d: d.accept())
        panel.get_by_role('button', name='Enable signed updates').click()
        check.click()
        expect(panel).to_contain_text('Full profiles sent for 0 of 1')
        self.assertEqual(self.remote.get(extra_url).status_code, 200)
        check.click()
        expect(panel).to_contain_text('Full profiles sent for 1 of 1')
        panel.get_by_role('button', name='Choose subscriptions').click()
        for k in self.ids:
            panel.get_by_role('checkbox', name=k[-8:]).check()
        check.click()
        expect(panel).to_contain_text('DE r9 · Full profiles sent for 0 of 3')
        panel.get_by_role('checkbox', name=self.sing[-8:]).uncheck()
        expect(panel).not_to_contain_text('Full profiles sent for')
        panel.get_by_role('checkbox', name=self.sing[-8:]).check()
        panel.get_by_role('button', name='Compare approved subscriptions').click()
        page.once('dialog', lambda d: d.accept())
        panel.get_by_role('button', name='Apply DE revision 9').click()
        expect(panel).to_contain_text('Revision 9 applied.')
        check.click()
        expect(panel).to_contain_text('Full profiles sent for 0 of 3')
        self.assertEqual(self.remote.get(self.clash).status_code, 200)
        tag = self.remote.get(self.local_url).headers['etag']
        self.assertEqual(self.remote.get(self.local_url, headers={'If-None-Match': tag}).status_code, 304)
        check.click()
        expect(panel).to_contain_text('Full profiles sent for 2 of 3 · Direct requests for 2 of 3')
        expect(panel).to_contain_text('cannot confirm import')
        lines = panel.locator('li')
        expect(lines.filter(has_text=self.local_id[-8:])).to_contain_text('HTTP 304')
        expect(lines.filter(has_text=self.sing[-8:])).to_contain_text('No new profile request')
        self.post('revoke', id=self.mihomo, confirm=True)
        check.click()
        expect(panel).to_contain_text('Full profiles sent for 1 of 3')
        expect(lines.filter(has_text=self.mihomo[-8:])).to_contain_text('Revoked')
        self.publish(10, [1, 3])
        check.click()
        expect(panel).to_contain_text('The package or subscriptions changed.')
        expect(panel).not_to_contain_text('Full profiles sent for')
        self.assertEqual(errors, [])
