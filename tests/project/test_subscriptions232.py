"""Owner Desktop only. Simulated pinned GETs and probes, local Chrome."""
import json
import os
import sys
import threading
import time
import unittest

from tests.vpn.clients import test_node_results202 as results, test_nodes201 as nodes, test_remote231 as lists
from tests.network.corporate import test_subdesktop225 as desktop


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class Subscriptions(unittest.TestCase):
    prepare = lists.PrivateLists.prepare
    attach = nodes.Commands.attach
    approve = desktop.Subscriptions.approve
    finish = desktop.Subscriptions.finish

    def setUp(self):
        lists.PrivateLists.setUp(self)
        results.Results.launch(self)
        self.fetch = lists.PrivateLists.mock_get(self)
        self.spec.update(subscription_host=self.hosts[0], fetch_sha256=lists.digest(self.bodies[0]),
                         add_subscription=[self.options[i:i+3] for i in range(5, len(self.options), 4)])

    def request(self, action, **fields):
        result = results.Results.request(self, action, **fields)
        for value in (*map(str, self.paths), *self.hosts, *self.resources, *map(lists.digest, self.bodies),
                      'nr1.', 'nc1.', 'ng1.', 'checked_receipt'):
            self.assertNotIn(value, json.dumps(result))
        return result

    def plan(self, action='subscription_preview', **fields):
        return self.request(action, **(self.spec | fields))

    def review(self, *args, **fields):
        first = self.plan(*args, **fields)
        self.assertTrue(first['fetch_only'])
        self.assertEqual(first['direct_gets'], 1 + len(self.spec['add_subscription']))
        self.assertEqual(first['rows'], [])
        start = self.approve(first)
        self.finish()
        self.assertNotIn('confirmation', self.request('status'))
        second = self.request('status', claim=start['claim'])
        self.assertFalse(second['fetch_only'])
        self.assertNotIn('confirmation', self.request('status', claim=start['claim']))
        return second

    def check(self, review):
        self.assertEqual(self.approve(review, 'subscription_check')['state'], 'checking')
        self.finish()
        self.request('status')
        return self.request('results')['results']

    def test_four_sources_resume_select_and_monitor_duplicate_file(self):
        plan = self.review()
        self.start.assert_not_called()
        self.assertEqual(plan['requests'], 3)
        self.assertEqual(plan['rows'][0]['duplicates'], [dict(source=n, source_row=1) for n in (2, 3)])
        def stop(*args):
            self.panel.stop.set()
            return self.probe.return_value

        self.probe.side_effect = stop
        saved = self.check(plan)
        self.assertEqual(saved['files'], 4)
        self.assertTrue(saved['resume'] and saved['can_select'])
        self.probe.side_effect = None
        batch = saved['batch']
        extra = self.spec['add_subscription']
        for fields in (dict(add_subscription=extra[:-1]), dict(add_subscription=extra[::-1]),
                       dict(fetch_sha256='f'*64), dict(target='other.invalid')):
            self.assertEqual(self.plan('resume', batch=batch, **fields)['code'], 'resume_changed')
        self.assertEqual(self.plan('from_row', batch=batch, serve='2')['code'], 'row_not_passed')
        self.assertEqual(self.fetch.call_count, 8)
        tail = self.review('resume', batch=batch)
        self.assertEqual(tail['rows'], plan['rows'][1:])
        self.assertEqual(tail['completed'][0]['row'], 1)
        finished = self.check(tail)
        self.assertEqual(finished['rows'][:1], saved['rows'])
        self.assertEqual(self.probe.call_count, 3)
        self.assertFalse(finished['resume'])
        self.assertTrue(finished['can_select'])
        selection = self.review('from_row', batch=batch, serve='3')
        self.assertEqual(selection['rows'], plan['rows'][2:])
        self.assertEqual(selection['selected_check']['row'], 3)
        start = self.approve(selection, 'subscription_open')
        for _ in range(100):
            if self.request('status')['state'] != 'checking':
                break
            time.sleep(.02)
        active = self.request('status', claim=start['claim'])
        self.assertEqual(active['active_row'], 3)
        self.assertTrue(active['password'])
        self.assertEqual(self.probe.call_count, 4)
        self.assertEqual(self.fetch.call_count, 24)
        self.paths[-1].write_text('https://' + self.hosts[-1] + '/changed')
        self.finish()
        self.assertEqual(self.request('status')['code'], 'profile_changed')
        self.assertTrue(self.request('results')['results']['stale'])

    def test_bad_inputs_approvals_and_changed_lists(self):
        extra = self.spec['add_subscription']
        for group in (None, [], [[]], [[None]*3], [extra[0]]*4, [extra[0]]*2,
                      [[str(self.conf), *extra[0][1:]]], [['relative.conf', *extra[0][1:]]],
                      [[extra[0][0], self.hosts[2], extra[0][2]]], [[*extra[0][:2], 'f']]):
            self.assertFalse(self.plan(add_subscription=group)['ok'])
        for changes in (dict(add_conf=[str(self.conf)]), dict(serve=False), dict(resume='nr1.'),
                        dict(output='x'), dict(serve='0')):
            self.assertFalse(self.plan(**changes)['ok'])
        self.assertFalse(self.approve(self.plan(), 'subscription_check')['ok'])
        self.assertFalse(self.approve(self.plan(), confirm_credentials=False)['ok'])
        self.fetch.assert_not_called()
        self.assertFalse(self.approve(self.review(), 'subscription_open')['ok'])
        self.assertFalse(self.approve(self.review(), 'subscription_check', confirm_credentials=False)['ok'])
        review = self.review()
        self.bodies[-1] += b'\n'
        self.check(review)
        self.assertEqual(self.request('status')['code'], 'subscription_changed')
        self.assertFalse(self.approve(review, 'subscription_check')['ok'])
        self.start.assert_not_called()

    def test_file_change_before_each_approval_stops_before_next_get(self):
        self.spec['add_subscription'] = self.spec['add_subscription'][:1]
        path = self.paths[1]
        first = self.plan()
        path.write_bytes(path.read_bytes().rstrip())
        self.approve(first)
        self.finish()
        self.assertEqual(self.request('status')['code'], 'review_changed')
        self.fetch.assert_not_called()
        review = self.review()
        path.write_bytes(path.read_bytes() + b'\n')
        self.check(review)
        self.assertEqual(self.request('status')['code'], 'review_changed')
        self.assertEqual(self.fetch.call_count, 2)
        self.start.assert_not_called()

    def test_multiple_targets_refusal_and_no_export(self):
        self.spec['target'] += ',other.invalid'
        self.probe.side_effect = [self.probe.return_value] * 3 + [dict(result='target_refused', http_status=429)]
        plan = self.review()
        self.assertEqual(plan['requests'], 6)
        done = self.check(plan)
        self.assertEqual(len(done['rows']), 2)
        self.assertFalse(done['can_select'] or done['resume'])
        self.assertFalse(self.plan('from_row', batch=done['batch'], serve='1')['ok'])
        common = dict(path=str(self.conf), target=self.spec['target'], batch=done['batch'])
        self.assertFalse(self.request('android_preview', **common, rows='1')['ok'])
        self.assertFalse(self.request('tun_preview', **common, row=1, platform='linux', route_ip='93.184.216.34')['ok'])
        self.assertEqual(self.fetch.call_count, 8)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_review_cancel_resume_and_open_passed_row(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser

        PersonalBrowser.setUp(self)
        self.attach(self.server.app, self.server.server)
        page = self.page
        page.goto(page.url.split('#')[0] + '#gateway')
        page.reload()
        panel = page.locator('#node-port')
        button = lambda name: panel.get_by_role('button', name=name, exact=True)
        consent = panel.get_by_role('checkbox', name='I manage')
        status = panel.get_by_role('status')
        panel.locator('select').select_option('subscription_check')
        panel.get_by_label('Your HTTPS hostname').fill('owner.invalid')
        for i in range(4):
            if i:
                button('Add subscription').click()
            panel.get_by_label('Full path to your private').nth(i).fill(str(self.paths[i]))
            panel.get_by_label('Subscription hostname').nth(i).fill(self.hosts[i])
            panel.get_by_label('Expected SHA-256').nth(i).fill(lists.digest(self.bodies[i]))
        expect(button('Add subscription')).to_be_hidden()
        review = button('Review subscription')
        fetch = button('Fetch lists for review')
        check = button('Fetch again and check nodes')
        review.click()
        expect(fetch).to_be_disabled()
        consent.check()
        button('Remove last subscription').click()
        expect(fetch).to_be_hidden()
        review.click()
        expect(fetch).to_be_disabled()
        expect(panel.locator('ol li')).to_have_count(3)
        expect(panel).to_contain_text('Direct GETs in this step · 3')
        self.fetch.assert_not_called()

        def load(next_button):
            expect(fetch).to_be_disabled()
            consent.check()
            fetch.click()
            expect(next_button).to_be_disabled()
            expect(panel.locator('ol li')).to_have_count(3)

        load(check)
        expect(panel).to_contain_text('Also in File 2, row 1, File 3, row 1')
        self.probe.assert_not_called()
        entered, release = threading.Event(), threading.Event()

        def pause(*args):
            entered.set()
            if not release.wait(15):
                raise AssertionError('no cancellation')
            return self.probe.return_value

        self.probe.side_effect = pause
        consent.check()
        check.click()
        try:
            self.assertTrue(entered.wait(4))
            button('Cancel').click()
            self.assertTrue(self.server.app._node_port.stop.wait(4))
        finally:
            release.set()
        button('Review unfinished rows').click()
        self.probe.side_effect = None
        load(check)
        expect(panel).to_contain_text('Already checked rows to skip · 1')
        expect(panel.locator('tbody tr')).to_have_count(2)
        consent.check()
        check.click()
        open_row = button('Review this node in Gateway')
        expect(open_row).to_have_count(3)
        self.assertEqual(self.probe.call_count, 3)
        open_row.nth(2).click()
        start = button('Fetch again and open checked port')
        load(start)
        expect(panel).to_contain_text('Recheck passed row 3')
        consent.check()
        start.click()
        expect(status).to_contain_text('Active row 3')
        self.assertEqual(self.fetch.call_count, 18)
        self.assertEqual(self.probe.call_count, 4)
        button('Close port').click()
        expect(status).to_contain_text('The port is closed.')
        page.reload()
        expect(panel.get_by_label('Subscription hostname')).to_have_value('')
        stored = page.evaluate('JSON.stringify([localStorage,sessionStorage])')
        for value in (*map(str, self.paths), *self.hosts, *self.resources, *map(lists.digest, self.bodies),
                      nodes._KEY, nodes._USER, 'nr1.', 'nc1.', 'ng1.'):
            self.assertNotIn(value, page.content() + stored)
