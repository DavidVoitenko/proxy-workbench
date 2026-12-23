"""Desktop mixed-source Android pool. Synthetic sources, probes and loopback Chrome."""
import os
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import node_port_panel
from tests.vpn.clients import test_androidpool219 as pool, test_mixpanel236 as desktop
from tests.vpn.clients import test_nodes201 as nodes, test_remote231 as lists


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class DesktopPool(unittest.TestCase):
    prepare = desktop.MixedPanel.prepare
    attach = desktop.MixedPanel.attach
    download = desktop.MixedPanel.download
    request = desktop.MixedPanel.request
    approve = desktop.MixedPanel.approve
    finish = desktop.MixedPanel.finish
    check = desktop.MixedPanel.check
    review = desktop.MixedPanel.review
    pause = desktop.MixedPanel.pause

    def setUp(self):
        desktop.MixedPanel.setUp(self)
        self.bodies = [pool.FIRST.encode(), (pool.SECOND + '#Office\n' + nodes._VLESS).encode(),
                       pool.FIRST.encode(), pool.SECOND.encode()]
        self.conf.write_bytes(self.bodies[0])
        self.paths[2].write_bytes(self.bodies[2])
        for index in (1, 3):
            self.sources[index][2] = lists.digest(self.bodies[index])

    def plan(self, action='subscription_preview', **fields):
        if action == 'android_preview':
            return self.request(action, **(self.choice | fields))
        return desktop.MixedPanel.plan(self, action, **fields)

    def checked(self, partial=False):
        plan = self.review()
        saved = self.pause(plan) if partial else self.check(plan)
        self.choice = dict(batch=saved['batch'], sources=self.spec['sources'], target='owner.invalid', rows='2,1')
        self.get.reset_mock()
        self.probe.reset_mock()
        self.start.reset_mock()
        return saved

    def export(self, plan, **changes):
        request = dict(action='android_download', confirmation=plan['confirmation'],
                       confirm=True, confirm_credentials=True, confirm_device_pool=True)
        return node_port_panel.handler(self.app, request | changes)

    def test_order_and_origins_are_bound_to_both_approvals(self):
        self.checked()
        for fields in (dict(rows='1,3'), dict(rows='1,2,2'), dict(rows='4'), dict(serve=0),
                       dict(batch='bogus'), dict(target='other.invalid'), dict(sources=self.sources[::-1]),
                       dict(sources=[*self.sources[:3], [*self.sources[3][:2], 'c' * 64]])):
            self.assertFalse(self.plan('android_preview', **fields)['ok'])
        first = self.plan('android_preview')
        self.assertEqual(first['pool_rows'], [2, 1])
        self.assertFalse(first['destination_rules_included'])
        self.assertFalse(self.export(first)['ok'])
        self.get.assert_not_called()
        review = self.review('android_preview')
        self.assertEqual(review['pool_rows'], [2, 1])
        self.assertEqual((review['requests'], review['direct_gets']), (2, 2))
        self.assertEqual([r['source'] for r in review['rows']], [2, 1])
        self.assertEqual([r['duplicates'][0]['source'] for r in review['rows']], [4, 3])
        self.start.assert_not_called()
        self.assertEqual(self.export(review)['profile'].encode(), pool.EXPORT)
        self.assertEqual([call.args[0] for call in self.probe.call_args_list], ['owner.invalid'] * 2)
        self.assertFalse(self.export(review)['ok'])
        self.assertFalse(self.plan('android_preview')['ok'])
        self.assertFalse(self.plan('from_row', batch=self.choice['batch'], serve='1')['ok'])
        self.assertEqual(self.get.call_count, 4)
        self.assertNotIn('profile', self.request('status'))
        self.assertTrue(self.request('results')['results']['stale'])

    def test_consent_replay_swaps_and_expiry_block_the_second_get(self):
        self.checked()
        for fields in (dict(confirm=1), dict(confirm_credentials=False), dict(confirm_device_pool=False),
                       dict(rows='1,2'), dict(action='subscription_check')):
            plan = self.review('android_preview')
            self.get.reset_mock()
            self.assertFalse(self.export(plan, **fields)['ok'])
            self.assertFalse(self.export(plan)['ok'])
            self.get.assert_not_called()
        self.assertFalse(self.approve(self.review('android_preview'), 'subscription_check')['ok'])
        plan = self.review('android_preview')
        self.get.reset_mock()
        with patch.object(time, 'time', return_value=plan['expires_at']):
            self.assertFalse(self.export(plan)['ok'])
        self.get.assert_not_called()
        self.start.assert_not_called()

    def test_both_handles_bind_the_order_before_traffic(self):
        self.checked()
        first = self.plan('android_preview')
        self.panel.review[1].android_pool = '1,2'
        self.approve(first)
        self.finish()
        self.assertEqual(self.request('status')['code'], 'review_changed')
        self.get.assert_not_called()
        self.checked()
        plan = self.review('android_preview')
        self.get.reset_mock()
        self.panel.review[1].android_pool = '1,2'
        self.assertEqual(self.export(plan)['code'], 'review_changed')
        self.get.assert_not_called()
        self.probe.assert_not_called()

    def test_no_partial_file_or_new_selection_on_refusal(self):
        self.checked()
        plan = self.review('android_preview')
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        self.assertEqual(self.export(plan), dict(ok=False, state='android_failed'))
        self.assertFalse(self.request('results')['results']['can_select'])
        self.assertFalse(self.plan('android_preview', rows='1')['ok'])
        self.assertEqual(self.probe.call_count, 2)

    def test_changed_subscription_and_duplicate_file_block_handoff(self):
        self.checked()
        plan = self.review('android_preview')
        self.bodies[-1] += b'\n'
        self.assertEqual(self.export(plan)['code'], 'subscription_changed')
        self.probe.assert_not_called()
        self.bodies[-1] = self.bodies[-1].rstrip(b'\n')
        plan = self.review('android_preview')

        def change(*args):
            self.paths[2].write_bytes(self.bodies[2] + b'\n')
            return self.probe.return_value
        self.probe.side_effect = change
        self.assertEqual(self.export(plan)['code'], 'profile_changed')
        self.assertEqual(self.probe.call_count, 1)

    def test_subscription_first_partial_check_cancel_and_retry(self):
        a, b, c, d = self.sources
        self.spec['sources'] = [b, a, c, d]
        saved = self.checked(partial=True)
        self.assertFalse(self.plan('android_preview')['ok'])
        plan = self.review('android_preview', rows='1')

        def stop(*args):
            self.panel.stop.set()
            return self.download(*args)
        self.get.side_effect = stop
        self.assertFalse(self.export(plan)['ok'])
        self.assertFalse(self.export(plan)['ok'])
        self.assertEqual(self.request('results')['results'], saved)
        self.get.side_effect = self.download
        reply = self.export(self.review('android_preview', rows='1'))
        self.assertEqual(reply['profile'], pool.SECOND + '\n')
        self.assertFalse(self.plan('resume', batch=saved['batch'])['ok'])
        self.assertEqual(self.probe.call_count, 1)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_mixed_pool_download(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.panel = self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        area = page.locator('#node-port')
        button = lambda name: area.get_by_role('button', name=name, exact=True)
        consent = area.get_by_role('checkbox', name='I manage')
        area.locator('select').select_option('mixed_check')
        area.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        for i, entry in enumerate(self.sources):
            if i:
                button('Add subscription' if len(entry) == 3 else 'Add local node file').click()
            area.get_by_label('Full path to your private').nth(i).fill(entry[0])
            if len(entry) == 3:
                area.get_by_label(f'File {i+1} · Subscription · Subscription hostname').fill(entry[1])
                area.get_by_label(f'File {i+1} · Subscription · Expected SHA-256').fill(entry[2])
        button('Review sources').click()
        fetch = button('Fetch lists for review')
        consent.check()
        fetch.click()
        check = button('Fetch again and check nodes')
        expect(check).to_be_disabled()
        consent.check()
        check.click()
        button('Android pool').click()
        area.get_by_label('Encrypt the Android pool').uncheck()
        order = area.get_by_label('Trojan row numbers in import order')
        expect(order).to_have_value('1,2')
        button('Review Android pool').click()
        expect(fetch).to_be_disabled()
        consent.check()
        order.fill('2,1')
        expect(fetch).to_be_hidden()
        button('Review Android pool').click()
        expect(fetch).to_be_disabled()
        expect(area).to_contain_text('Row order 2 → 1')
        consent.check()
        fetch.click()
        save = button('Recheck and download pool.txt')
        expect(save).to_be_disabled()
        expect(area.locator('ol li')).to_have_count(4)
        expect(area).to_contain_text('Also in File 4, row 1')
        self.assertEqual((self.get.call_count, self.probe.call_count), (6, 3))
        consent.check()
        area.get_by_label('I understand that the Android').check()
        expect(save).to_be_disabled()
        area.get_by_label('I approve saving readable node passwords').check()
        with page.expect_download() as download, page.expect_response('**/api/node-port') as response:
            save.click()
        self.assertEqual(response.value.headers['cache-control'], 'no-store')
        self.assertEqual(download.value.suggested_filename, 'pool.txt')
        self.assertEqual(download.value.path().read_bytes(), pool.EXPORT)
        expect(area.get_by_role('status')).to_contain_text('Download requested')
        expect(button('Android pool')).to_be_hidden()
        self.assertEqual((self.get.call_count, self.probe.call_count), (8, 5))
        stored = page.evaluate('JSON.stringify([localStorage, sessionStorage])')
        for secret in (nodes._USER, nodes._KEY, nodes._SERVER, *self.resources, 'nr1.', 'nc1.', 'ng1.'):
            self.assertNotIn(secret, page.content() + stored)
