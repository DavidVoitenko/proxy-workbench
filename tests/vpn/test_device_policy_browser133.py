"""Opt-in loopback Chrome test for restricted device exports and replacement links."""
import json
import os
import unittest
from urllib.parse import urlsplit

from proxy_workbench.vpn.wake import interrupt
from tests.vpn import test_vpn_restore_browser as restore
from tests.vpn import test_vpn_wake_restore as fixture


SITES = ('zeta.invalid', 'alpha.invalid')  # Deliberately different from alphabetical order.
LIMIT = 'Limit this device to specific sites'
ALLOWED = 'Allowed sites'
LIMITED = 'Limited to selected sites'


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DevicePolicyBrowser(unittest.TestCase):
    # The shared fixture uses a temporary session, guards Python sockets,
    # blocks non-local browser requests and checks every subscription URL.
    setUp = restore.RestoreBrowser.setUp
    button = staticmethod(restore.RestoreBrowser.button)
    request = restore.RestoreBrowser.request
    status = restore.RestoreBrowser.status
    read = restore.RestoreBrowser.read
    review = restore.RestoreBrowser.review

    def choose(self, kind):
        from playwright.sync_api import expect

        self.button(self.panel, 'VPN setup').click()
        self.panel.get_by_role('checkbox', name='Alpha').check()
        self.panel.get_by_label('Device profile format').select_option(kind)
        self.panel.get_by_label(LIMIT).check()
        trust = self.panel.get_by_label(restore.TRUST)
        sites = self.panel.get_by_label(ALLOWED)
        sites.fill(SITES[0])
        trust.check()
        sites.fill('\n'.join(SITES))
        expect(trust).not_to_be_checked()
        trust.check()

    def verify_request(self, response, kind):
        self.assertEqual(response.status, 200)
        body = response.request.post_data_json
        self.assertEqual(body['format'], kind)
        self.assertTrue(body['confirm'] and not body['include_credentials'] and not body['confirm_credentials'])
        self.assertTrue(body['selection'] == fixture._selection([self.primary]))
        self.assertEqual(body['destination_policy'], dict(
            schema=1, rules=[dict(match=name, action='allow') for name in SITES]))

    def verify_sing_box(self, url):
        data = json.loads(self.read(url))
        self.assertEqual(data['route'], dict(rules=[
            dict(network='udp', action='reject'),
            *[dict(domain=[name], action='route', outbound='Personal') for name in SITES],
            dict(action='reject'),
        ]))
        selector, member = data['outbounds']
        self.assertEqual(selector['type'], 'selector')
        self.assertEqual(selector['tag'], 'Personal')
        self.assertTrue(selector['outbounds'] == [member['tag']] and member['server'] == fixture.HOST)

    def test_issue_sleep_review_reenter_same_order_and_revoke(self):
        from playwright.sync_api import expect

        self.choose('sing-box')
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.request('issue') as issue:
            self.button(self.panel, 'Create local subscription').click()
        self.verify_request(issue.value, 'sing-box')
        expect(self.link).to_be_visible()
        expect(self.panel).to_contain_text(LIMITED)
        old = self.link.input_value()
        self.verify_sing_box(old)
        state = self.status()
        served, = state['devices']['served']
        self.assertTrue(served['grant']['destination_restricted'])
        self.assertFalse(any(site in json.dumps(state) for site in SITES))

        interrupt(self.app, 'sleep')
        self.read(old, revoked=True)
        self.button(self.panel, 'Refresh').click()
        expect(self.panel).to_contain_text('Delivery is paused while this device is asleep.')
        expect(self.link).to_have_count(0)
        interrupt(self.app, 'wake')
        report = self.review()
        self.assertFalse(any(site in json.dumps(report) for site in SITES))
        entry, = report['entries']
        self.assertTrue(entry['destination_restricted'] and entry['can_resume'])
        self.restore.get_by_role('checkbox', name='Alpha').check()
        sites = self.restore.get_by_label(ALLOWED)
        expect(sites).to_have_value('')
        trust = self.restore.get_by_label(restore.TRUST, exact=True)
        create = self.button(self.restore, restore.REPLACE)
        sites.fill('\n'.join(reversed(SITES)))
        trust.check()
        sites.fill('\n'.join(SITES))
        expect(trust).not_to_be_checked()
        expect(create).to_be_disabled()
        trust.check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.request('restore-issue') as replacement:
            create.click()
        self.verify_request(replacement.value, 'sing-box')
        issued = replacement.value.json()
        self.assertTrue(issued['grant']['destination_restricted'])
        self.assertFalse(issued['reused_token'] or issued['auto_activated'] or issued['can_enable_tunnel'])
        expect(self.link).to_be_visible()
        new = self.link.input_value()
        self.assertTrue(urlsplit(old).path != urlsplit(new).path and new == issued['url'])
        self.verify_sing_box(new)
        self.read(old, revoked=True)
        self.assertEqual(self.status()['restore']['pending_count'], 0)
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(self.panel, 'Revoke all subscriptions').click()
        expect(self.panel).to_contain_text('No active subscriptions.')
        expect(self.link).to_have_count(0)
        self.read(new, revoked=True)
        self.assertFalse(self.status()['devices']['listening'])

    def test_incompatible_format_and_duplicate_domains_never_issue_unrestricted_profile(self):
        from playwright.sync_api import expect

        self.choose('clash')
        field = self.panel.get_by_label(ALLOWED)
        trust = self.panel.get_by_label(restore.TRUST)
        issue = self.button(self.panel, 'Create local subscription')
        fmt = self.panel.get_by_label('Device profile format')
        fmt.select_option('base64')
        trust.check()
        expect(issue).to_be_disabled()
        expect(self.panel).to_contain_text('Rules require Clash or sing-box.')
        with self.request('formats') as response:
            self.button(self.panel, 'Check export formats').click()
        records = response.value.json()['formats']
        self.assertEqual(records['base64']['refusal'], 'unsupported_policy')
        self.assertEqual(records['sing-box']['export'], 'ready')
        fmt.select_option('clash')
        field.fill('site.invalid\nSITE.invalid.')
        trust.check()
        issue.click()
        expect(self.panel).to_contain_text('Check the list of domains.')
        self.assertNotIn('issue', self.actions)
        self.assertFalse(self.status()['devices']['served'])

    def test_download_clash_file_includes_ordered_policy_and_issues_no_grant(self):
        self.choose('clash')
        self.page.once('dialog', lambda dialog: dialog.accept())
        with self.request('export') as export, self.page.expect_download() as downloading:
            self.button(self.panel, 'Save device profile').click()
        self.verify_request(export.value, 'clash')
        raw = downloading.value.path().read_text(encoding='utf-8')
        self.assertFalse(any(value in raw for value in (fixture.USER, fixture.SECRET, fixture.HOST_B, 'pwg_')))
        profile = json.loads(raw)
        self.assertEqual(profile['rules'], ['NETWORK,UDP,REJECT',
                                            *[f'DOMAIN,{name},Personal' for name in SITES], 'MATCH,REJECT'])
        member, = profile['proxies']
        self.assertTrue(member['server'] == fixture.HOST)
        self.assertEqual(profile['proxy-groups'][0]['type'], 'select')
        self.assertNotIn('issue', self.actions)
        self.assertFalse(self.status()['devices']['listening'])
