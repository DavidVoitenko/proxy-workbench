"""One Podkop outbound from verified personal history. No router or real accounts."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from tests.vpn import test_passwall183 as desk, test_vpn_personal as fixture


class PodkopDesktop(unittest.TestCase):
    # Reuse the synthetic desk with three checked candidates and the redaction assertions.
    observe = desk.PasswallDesktop.observe
    review = desk.PasswallDesktop.review
    reject = desk.PasswallDesktop.reject

    def setUp(self):
        desk.PasswallDesktop.setUp(self)
        self.body.update(target='podkop')
        del self.body['include_measurements']

    def test_exact_winner_even_with_larger_count_limit_and_no_byte_fallback(self):
        save = self.review()
        result = self.desktop.action(save)
        self.assertEqual(set(result), {'filename', 'content', 'report'})
        self.assertEqual(result['filename'], 'podkop.json')
        report = result['report']
        self.assertEqual(report['included_positions'], [1])
        self.assertEqual(report['omitted_positions'], [0, 2])
        self.assertEqual(report['limit_reason'], 'count')
        self.assertEqual(report['credentials_omitted'], 1)
        self.assertFalse(report['rules_exported'])
        self.assertEqual(report['policy_omissions'], ['routing', 'dns', 'udp_rejection', 'lan', 'ipv6'])
        expected = dict(server=fixture.HOST, server_port=8080, type='http',
                        tls=dict(enabled=True, insecure=False, server_name=fixture.HOST))
        self.assertEqual(json.loads(result['content']), expected)
        self.reject(save, 'preview_expired')
        self.reject(dict(self.body, include_credentials=True), 'confirmation_required')
        options = dict(include_credentials=True, confirm_credentials=True)
        result = self.desktop.action(self.review(**options))
        self.assertEqual(json.loads(result['content']), dict(expected, username='private-user', password='private-password'))
        self.assertEqual(result['report']['credentials_included'], 1)
        size = len(result['content'].encode())
        self.assertEqual(result['report']['bytes'], size)
        self.reject(dict(self.body, max_bytes=size - 1, **options), 'profile_too_large')
        self.assertEqual(self.desktop.action(self.review(max_bytes=size, **options)), result)

    def test_rate_before_latency_and_stable_order_for_ties(self):
        self.observe(1, None, status='proxy_error', age=1.5)
        self.observe(1, 1, age=1)
        result = self.desktop.action(self.review())
        self.assertEqual(result['report']['included_positions'], [2])
        self.assertEqual(json.loads(result['content']), dict(
            type='socks', version='5', network='tcp', server='last.invalid', server_port=1080))
        self.observe(2, 30, age=1)
        self.observe(0, 10, age=1)
        order = self.body['selection']
        for choice in [order, order[::-1]]:
            self.assertEqual(self.desktop.action(self.review(selection=choice))['report']['included_positions'], [0])

    def test_refuse_missing_or_ambiguous_checks_even_for_one_node(self):
        self.reject(dict(self.body, include_measurements=True), 'invalid_request')
        self.reject(dict(self.body, measurements=[]), 'invalid_request')
        self.observe(0, 10, age=1, target='https://alternate.invalid/status')
        self.reject(self.body, 'incomparable_checks')
        self.observe(0, 10, age=1)
        self.reject(dict(self.body, selection=self.body['selection'][:1]), 'incomparable_checks')
        items = fixture.PoolTests.add(self, 'http://missing.invalid:80')
        self.items.append(next(row for row in items if row['checked_at'] is None))
        self.observe(3, None)
        self.reject(dict(self.body, selection=fixture.selection(self.items[3:])), 'incomparable_checks')
        self.reject(dict(self.body, selection=fixture.selection(self.items[1:])), 'incomparable_checks')

    def test_no_loss_of_policy_or_unsupported_candidate(self):
        self.reject(dict(self.body, confirm=False), 'confirmation_required')
        self.reject(dict(self.body, confirm_nodes_only=1), 'nodes_only_confirmation_required')
        for field in ('apps', 'direct_apps', 'blocked_apps', 'country_routes', 'device_limit_mb', 'destination_policy'):
            self.reject(dict(self.body, **{field: None}), 'podkop_policy_not_representable')
        for url, refusal in [('socks5h://dns.invalid:1080', 'podkop_remote_dns_unsupported'),
                             ('https://other:pass@hidden-endpoint.invalid:8080', 'podkop_duplicate_node')]:
            items = fixture.PoolTests.add(self, url)
            new = next(row for row in items if row['checked_at'] is None)
            fixture.PoolTests.record(self, new)
            self.reject(dict(self.body, selection=fixture.selection([*self.items, new])), refusal)

    def test_recheck_omitted_rows_consent_expiry_and_cancellation(self):
        for change in (dict(target='passwall2'), dict(max_bytes=1000), dict(confirm_export=False),
                       dict(include_credentials=True, confirm_credentials=True),
                       dict(selection=self.body['selection'][::-1])):
            self.reject(dict(self.review(), **change), 'preview_expired')
        save = self.review()
        self.desktop.action(dict(action='router-revoke', preview_token=save['preview_token']))
        self.reject(save, 'preview_expired')
        save = self.review()
        with patch('proxy_workbench.vpn.preview.time.monotonic', return_value=self.desktop._router_review[0]):
            self.reject(save, 'preview_expired')
        save = self.review()
        self.observe(0, 30, age=1)
        self.reject(save, 'preview_expired')
        save = self.review()
        self.observe(2, None, age=1, status='proxy_error')
        self.reject(save, 'invalid_selection')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PodkopBrowser(unittest.TestCase):
    def test_review_download_and_private_picker(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser
        from tests.vpn import test_vpn_preview as preview

        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        preview.DesktopPreview.grant(self, scheme='https')
        preview.DesktopPreview.grant(self, scheme='http')
        self.page.evaluate('window.showSaveFilePicker = undefined')
        warnings = []
        self.page.on('dialog', lambda dialog: (warnings.append(dialog.message), dialog.accept()))
        panel = self.page.locator('#vpn-preview')
        browser.PersonalBrowser.button(panel, 'VPN setup').click()
        candidates = panel.get_by_role('checkbox', name='QA')
        expect(candidates).to_have_count(2)
        for candidate in candidates.all():
            candidate.check()
        router = panel.locator('details:has(#vpn-router-target)').last
        router.locator('summary').first.click()
        target = router.locator('#vpn-router-target')
        target.select_option('podkop')
        expect(router.get_by_label('Maximum exits')).to_be_hidden()
        expect(router.get_by_label('Prepare checks.json')).to_have_count(0)
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        consent = router.get_by_label('I will manage routing')
        passwords = router.get_by_label('Include passwords')
        prepare = router.get_by_role('button', name='Preview Podkop outbound')
        review = router.locator('#vpn-podkop-review')
        reviewed = review.get_by_label('I reviewed the retained nodes')
        save = review.get_by_role('button', name='Save Podkop JSON')
        restrict = panel.get_by_label('Limit this device to specific sites')
        restrict.check()
        trust.check()
        expect(consent).to_be_disabled()
        restrict.uncheck()
        trust.check()
        expect(prepare).to_be_disabled()
        consent.check()
        passwords.check()
        expect(prepare).to_be_disabled()
        passwords.uncheck()
        prepare.click()
        expect(save).to_be_disabled()
        expect(review.locator('ol li')).to_have_count(1)
        expect(review.locator('ul li')).to_have_count(1)
        target.select_option('passwall2')
        expect(save).to_have_count(0)
        expect(trust).not_to_be_checked()
        target.select_option('podkop')
        trust.check()
        consent.check()
        prepare.click()
        reviewed.check()
        with self.page.expect_download() as downloaded:
            save.click()
        self.assertEqual(downloaded.value.suggested_filename, 'podkop.json')
        self.assertIn('no login or password', warnings.pop())
        self.assertEqual(json.loads(downloaded.value.path().read_bytes()),
                         dict(type='http', server=preview.HOST, server_port=8080))
        expect(trust).not_to_be_checked()
        # Substitute only the native dialog, writing to Chrome's disposable private file system.
        self.page.evaluate("""() => {
          window.showSaveFilePicker = async options => {
            const folder = await navigator.storage.getDirectory();
            window.handle = await folder.getFileHandle(options.suggestedName, {create:true});
            return window.handle;
          };
        }""")
        for existing in (False, True):
            trust.check()
            consent.check()
            passwords.check()
            prepare.click()
            expect(review).to_contain_text('readable login and password')
            self.assertIn('readable logins and passwords', warnings.pop())
            for marker in (preview.USER, preview.SECRET, preview.HOST):
                expect(panel).not_to_contain_text(marker)
            reviewed.check()
            save.click()
            expect(trust).not_to_be_checked()
            expect(panel).to_contain_text('new, empty .json' if existing else 'Proxy → Outbound Config')
            raw = self.page.evaluate('async () => (await window.handle.getFile()).text()')
            self.assertEqual(json.loads(raw), dict(type='http', server=preview.HOST, server_port=8080,
                                                   username=preview.USER, password=preview.SECRET))
