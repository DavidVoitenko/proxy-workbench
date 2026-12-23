"""Private Passwall2 review, desktop download and local CLI handoff."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn.preview import Preview
from tests.proxies.own import test_home_export176 as home
from tests.vpn import test_vpn_personal as fixture


def refresh(test, *args, error=None):
    out, err = io.StringIO(), io.StringIO()
    command = ['router-profile', '--target', 'passwall2', '--input-format', 'links',
               '--input', str(test.home / 'passwall2-links.txt'), '--output', str(test.home / 'best.txt'),
               '--max-exits', '1', '--confirm-owner', '--confirm-nodes-only']
    if '--revoke-refresh' not in args:
        command.extend(['--measurements', str(test.home / 'checks.json')])
    with redirect_stdout(out), redirect_stderr(err):
        code = __main__.main([*command, *args])
    test.assertEqual(code, 2 if error else 0, err.getvalue())
    report = json.loads((err if error else out).getvalue())
    if error:
        test.assertEqual(report['code'], error)
    return report


class PasswallDesktop(unittest.TestCase):
    observe = home.HomeChecks.observe

    def setUp(self):
        fixture.PoolTests.setUp(self)
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network')))
        self.desktop = Preview(self.desk)
        self.addCleanup(self.desktop.close)
        self.items = fixture.PoolTests.add(self, fixture.TEXT + '\nhttp://second.invalid:8080\nsocks5://last.invalid:1080')
        self.items.sort(key=lambda row: row['proxy'].split(':')[0])
        for i, latency in enumerate((30, 2, 10)):
            self.observe(i, latency)
        self.body = dict(action='router-export', target='passwall2', step='preview', confirm=True,
                         selection=fixture.selection(self.items), max_exits=8, max_bytes=65536,
                         include_credentials=False, confirm_credentials=False, confirm_nodes_only=True,
                         include_measurements=True, delivery_revision=self.desktop.delivery.state()['revision'])

    def review(self, **changes):
        request = dict(self.body, **changes)
        preview = self.desktop.action(request)
        self.assertEqual(set(preview), {'preview_token', 'report', 'expires_in'})
        self.assertEqual(preview['report']['target'], request['target'])
        self.assertEqual(preview['expires_in'], 120)
        for marker in ('private-', '.invalid', 'acc_', '://', 'sec_'):
            self.assertNotIn(marker, json.dumps(preview))
        return dict(request, step='save', confirm_export=True, preview_token=preview['preview_token'])

    def reject(self, request, code):
        with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
            self.desktop.action(request)

    def test_exact_pair_for_cli_refresh_and_withdrawal(self):
        result = self.desktop.action(self.review())
        self.assertEqual(result['filename'], 'passwall2-links.txt')
        links = self.home / result['filename']
        checks = self.home / 'checks.json'
        links.write_bytes(result['content'].encode())
        checks.write_bytes(result['measurements'].encode())
        for path in (links, checks):
            path.chmod(0o600)
        raw = links.read_bytes()
        self.assertNotIn(b'private-', raw)
        self.assertEqual(result['report']['credentials_omitted'], 1)
        self.assertIn(b'?allowinsecure=0#PWB%20', raw)
        doc = json.loads(checks.read_bytes())
        self.assertEqual(doc['source_sha256'], hashlib.sha256(raw).hexdigest())
        for marker in ('private-', '.invalid', 'acc_', '://', 'sec_'):
            self.assertNotIn(marker, result['measurements'])
        token = refresh(self, '--preview-refresh')['preview_token']
        refresh(self, '--enable-refresh', '--confirm-preview', token)
        best = self.home / 'best.txt'
        https = b'https://hidden-endpoint.invalid:8080?allowinsecure=0#PWB%2001\n'
        self.assertEqual(best.read_bytes(), https)
        links.write_bytes(raw.replace(b'allowinsecure=0', b'allowinsecure=1'))
        refresh(self, '--refresh', error='invalid_profile')
        links.write_bytes(raw.replace(b'second.invalid', b'changed.invalid'))
        refresh(self, '--refresh', error='incomparable_checks')
        self.assertEqual(best.read_bytes(), https)
        self.observe(1, 150, age=1)
        updated = self.desktop.action(self.review())
        self.assertEqual(updated['content'], result['content'])
        checks.write_bytes(updated['measurements'].encode())
        links.write_bytes(raw)
        self.assertEqual(refresh(self, '--refresh')['code'], 'updated')
        self.assertEqual(best.read_bytes(), b'socks5://last.invalid:1080#PWB%2001\n')
        self.assertEqual(refresh(self, '--revoke-refresh')['code'], 'refresh_revoked')
        refresh(self, '--refresh', error='refresh_revoked')

    def test_limits_secret_confirmation_and_no_fallback(self):
        self.reject(dict(self.body, include_credentials=True), 'confirmation_required')
        self.reject(dict(self.body, confirm_nodes_only=False), 'nodes_only_confirmation_required')
        self.reject(dict(self.body, confirm=False), 'confirmation_required')
        self.reject(dict(self.body, max_exits=True), 'invalid_limit')
        save = self.review(max_exits=1, include_credentials=True, confirm_credentials=True)
        result = self.desktop.action(save)
        self.assertEqual(result['content'], fixture.TEXT + '?allowinsecure=0#PWB%2001\n')
        self.assertEqual(result['report']['included_positions'], [1])
        self.assertEqual(result['report']['omitted_positions'], [0, 2])
        self.assertEqual(result['report']['credentials_included'], 1)
        self.assertEqual(len(json.loads(result['measurements'])['results']), 1)
        self.reject(save, 'preview_expired')
        exact = len(result['content'])
        options = dict(include_credentials=True, confirm_credentials=True)
        result = self.desktop.action(self.review(max_bytes=exact, **options))
        self.assertEqual(result['report']['limit_reason'], 'bytes')
        self.reject(dict(self.body, max_bytes=exact - 1, **options), 'profile_too_large')

    def test_revoke_replacement_binding_and_omitted_check_changes(self):
        stale = self.review()
        save = self.review()
        self.desktop.action(dict(action='router-revoke', preview_token=stale['preview_token']))
        self.assertIn('content', self.desktop.action(save))
        save = self.review()
        self.desktop.action(dict(action='router-revoke', preview_token=save['preview_token']))
        self.reject(save, 'preview_expired')
        for change in (dict(target='homeproxy'), dict(max_bytes=65535), dict(include_measurements=False),
                       dict(include_credentials=True, confirm_credentials=True),
                       dict(selection=self.body['selection'][::-1])):
            self.reject(dict(self.review(), **change), 'preview_expired')
        save = self.review(max_exits=1, include_measurements=False)
        self.observe(0, 30, age=1)
        self.reject(save, 'preview_expired')
        save = self.review()
        with patch('proxy_workbench.vpn.preview.time.monotonic', return_value=self.desktop._router_review[0]):
            self.reject(save, 'preview_expired')
        save = self.review()
        self.observe(1, 2, age=1, status='proxy_error')
        self.reject(save, 'invalid_selection')

    def test_no_loss_of_policy_or_unsupported_omitted_nodes(self):
        for name in ('apps', 'blocked_apps', 'direct_apps', 'country_routes', 'device_limit_mb', 'destination_policy'):
            self.reject(dict(self.body, **{name: []}), 'passwall2_policy_not_representable')
        for link, code in [('socks5h://dns.invalid:8080', 'remote_dns_unsupported'),
                           ('http://127.0.0.1:8081', 'address_unsupported'),
                           ('https://other:pass@hidden-endpoint.invalid:8080', 'duplicate_node')]:
            rows = fixture.PoolTests.add(self, link)
            new = next(row for row in rows if row['checked_at'] is None)
            fixture.PoolTests.record(self, new)
            request = dict(self.body, max_exits=1, selection=fixture.selection([*self.items, new]))
            self.reject(request, 'passwall2_' + code)
        self.observe(0, 12, target='https://alternate.invalid', age=1)
        self.reject(self.body, 'incomparable_checks')
        self.reject(dict(self.body, max_exits=1, include_measurements=False), 'incomparable_checks')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PasswallBrowser(unittest.TestCase):
    def test_ordinary_panel_download_and_rank(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser
        from tests.vpn import test_vpn_preview as preview

        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        preview.DesktopPreview.grant(self, scheme='https')
        self.page.evaluate('window.showSaveFilePicker = undefined')
        self.page.on('dialog', lambda dialog: dialog.accept())
        panel = self.page.locator('#vpn-preview')
        browser.PersonalBrowser.button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='QA').check()
        target = panel.locator('#vpn-router-target')
        router = panel.locator('details:has(#vpn-router-target)').last
        router.locator('summary').first.click()
        target.select_option('passwall2')
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        consent = router.get_by_label('I will manage routing')
        prepare = router.get_by_role('button', name='Preview Passwall2 nodes')
        restrict = panel.get_by_label('Limit this device to specific sites')
        restrict.check()
        trust.check()
        expect(consent).to_be_disabled()
        restrict.uncheck()
        trust.check()
        expect(prepare).to_be_disabled()
        consent.check()
        router.get_by_label('Include passwords').check()
        expect(prepare).to_be_disabled()
        router.get_by_label('Include passwords').uncheck()
        prepare.click()
        expect(router.get_by_role('button', name='Save Passwall2 links')).to_be_disabled()
        router.get_by_role('button', name='Cancel preview').click()
        expect(trust).not_to_be_checked()
        expect(router.locator('#vpn-passwall2-save')).to_have_count(0)
        trust.check()
        consent.check()
        prepare.click()
        expect(router.locator('#vpn-passwall2-save')).to_be_disabled()
        target.select_option('homeproxy')
        expect(trust).not_to_be_checked()
        expect(router.locator('#vpn-passwall2-save')).to_have_count(0)
        target.select_option('passwall2')
        trust.check()
        consent.check()
        router.locator('#vpn-passwall2-checks').check()
        prepare.click()
        router.get_by_label('I reviewed the retained nodes').check()
        for element, name in [('save', 'passwall2-links.txt'), ('save-checks', 'checks.json')]:
            with self.page.expect_download() as downloaded:
                router.locator('#vpn-passwall2-' + element).click()
            self.assertEqual(downloaded.value.suggested_filename, name)
            downloaded.value.save_as(self.home / name)
            (self.home / name).chmod(0o600)
        expect(trust).not_to_be_checked()
        token = refresh(self, '--preview-refresh')['preview_token']
        refresh(self, '--enable-refresh', '--confirm-preview', token)
        raw = (self.home / 'best.txt').read_bytes()
        self.assertEqual(raw, (self.home / 'passwall2-links.txt').read_bytes())
        self.assertEqual(raw, f'https://{preview.HOST}:8080?allowinsecure=0#PWB%2001\n'.encode())
