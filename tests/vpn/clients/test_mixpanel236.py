"""Owner Desktop with interleaved synthetic files and lists. Chrome stays on loopback."""
import json
import os
import sys
import time
import unittest

from proxy_workbench.vpn.clients import node_port
from tests.vpn.clients import test_mix235 as cli, test_node_results202 as results, test_remote231 as lists
from tests.project import test_subscriptions232 as panel


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.geteuid() != 0, 'non-root POSIX')
class MixedPanel(unittest.TestCase):
    prepare = panel.Subscriptions.prepare
    attach = panel.Subscriptions.attach
    download = cli.MixedLists.download
    request = panel.Subscriptions.request
    plan = panel.Subscriptions.plan
    approve = panel.Subscriptions.approve
    finish = panel.Subscriptions.finish
    check = panel.Subscriptions.check

    def setUp(self):
        cli.MixedLists.setUp(self)
        results.Results.launch(self)
        self.sources = [[str(path)] + ([self.hosts[i], lists.digest(self.bodies[i])] if i % 2 else [])
                        for i, path in enumerate(self.paths)]
        self.spec.pop('path')
        self.spec['sources'] = self.sources

    def review(self, action='subscription_preview', **changes):
        first = self.plan(action, **changes)
        self.assertTrue(first['mixed'] and first['fetch_only'])
        self.assertEqual(first['rows'], [])
        expected = sum(len(source) == 3 for source in self.spec['sources'])
        self.assertEqual(first['direct_gets'], expected)
        start = self.approve(first)
        self.finish()
        self.assertFalse(self.approve(first)['ok'])
        self.assertNotIn('confirmation', self.request('status'))
        second = self.request('status', claim=start['claim'])
        self.assertNotIn('confirmation', self.request('status', claim=start['claim']))
        self.assertEqual(second['direct_gets'], expected)
        self.assertFalse(second['fetch_only'])
        self.assertEqual(second['expires_at'], first['expires_at'])
        return second

    def pause(self, plan):
        def cancel(*args):
            self.panel.stop.set()
            return self.probe.return_value
        self.probe.side_effect = cancel
        saved = self.check(plan)
        self.probe.side_effect = None
        self.assertTrue(saved['mixed'] and saved['resume'] and saved['can_select'])
        self.assertEqual(saved['files'], 4)
        return saved

    def test_local_first_resume_select_remote_and_monitor_every_file(self):
        plan = self.review()
        self.assertEqual(plan['requests'], 3)
        self.assertEqual([r['source'] for r in plan['rows']], [1, 2, 3])
        self.assertEqual(plan['rows'][0]['duplicates'], [dict(source=n, source_row=1) for n in (2, 3)])
        self.start.assert_not_called()
        saved = self.pause(plan)
        batch = saved['batch']
        a, b, c, d = self.sources
        for fields in (dict(sources=[b, a, c, d]), dict(sources=[a, b, c]),
                       dict(sources=[a, b, c, [*d[:2], 'f'*64]]), dict(target='different.invalid')):
            self.assertEqual(self.plan('resume', batch=batch, **fields)['code'], 'resume_changed')
        self.assertEqual(self.plan('from_row', batch=batch, serve='2')['code'], 'row_not_passed')
        self.assertEqual(self.get.call_count, 4)
        tail = self.review('resume', batch=batch)
        self.assertEqual(tail['completed'][0]['duplicates'], plan['rows'][0]['duplicates'])
        self.assertEqual(tail['rows'], plan['rows'][1:])
        done = self.check(tail)
        self.assertEqual(done['rows'][:1], saved['rows'])
        self.assertTrue(done['can_select'] and not done['resume'])
        self.assertEqual(self.probe.call_count, 3)
        select = self.review('from_row', batch=batch, serve='2')
        self.assertEqual(select['rows'], plan['rows'][1:2])
        start = self.approve(select, 'subscription_open')
        for _ in range(100):
            if self.request('status')['state'] != 'checking':
                break
            time.sleep(.02)
        live = self.request('status', claim=start['claim'])
        self.assertEqual(live['active_row'], 2)
        self.assertTrue(live['mixed'] and live['password'])
        self.assertNotIn('password', self.request('status', claim=start['claim']))
        self.assertEqual((self.get.call_count, self.probe.call_count), (12, 4))
        profile = json.loads(self.start.call_args.args[2].to_bytes())
        self.assertEqual(profile['proxies'], [node_port.vpn_nodes.parse(self.bodies[1])[1].outbound()])
        self.assertEqual(profile['rules'][-1], 'MATCH,REJECT')
        self.conf.write_bytes(self.bodies[0] + b'\n')
        self.finish()
        self.assertEqual(self.request('status')['code'], 'profile_changed')
        self.assertTrue(self.request('results')['results']['stale'])

    def test_cancelled_second_download_does_not_spend_continuation_or_selection(self):
        saved = self.pause(self.review())
        for action, serve, apply in [('resume', 0, 'subscription_check'), ('from_row', '1', 'subscription_open')]:
            plan = self.review(action, batch=saved['batch'], serve=serve)
            def cancel(*args):
                self.panel.stop.set()
                return self.download(*args)
            self.get.side_effect = cancel
            self.approve(plan, apply)
            self.finish()
            self.assertEqual(self.request('results')['results'], saved)
            self.assertFalse(self.approve(plan, apply)['ok'])
            self.get.side_effect = self.download
        self.assertTrue(self.check(self.review('resume', batch=saved['batch']))['can_select'])
        self.assertEqual(self.probe.call_count, 3)

    def test_remote_first_local_selection_refusal_retires_the_whole_batch(self):
        a, b, c, d = self.sources
        self.spec['sources'] = [b, a, c, d]
        plan = self.review()
        self.assertEqual([r['source'] for r in plan['rows']], [1, 1, 3])
        done = self.check(plan)
        select = self.review('from_row', batch=done['batch'], serve='3')
        self.probe.return_value = dict(result='target_refused', http_status=429)
        self.approve(select, 'subscription_open')
        self.finish()
        self.assertEqual(self.request('status')['state'], 'checked')
        self.assertFalse(self.plan('from_row', batch=done['batch'], serve='1')['ok'])
        self.assertFalse(self.request('results')['results']['can_select'])
        self.assertEqual(self.probe.call_count, 4)

    def test_no_ambiguous_scope_or_bypass_of_either_approval(self):
        a, b, c, d = self.sources
        for bad in (None, [], [a], [b, d], [a, c], [a, b, c, d, d, d, d], [a]*8 + [b],
                    [a, b, [None]], [a, b, ['relative.conf']], [a, b, a], [a, b, b],
                    [a, b[:2]], [a, b, d[:2]+['A'*64]], [a, [b[0], d[1], b[2]]]):
            self.assertFalse(self.plan(sources=bad)['ok'])
        for fields in (dict(path=a[0]), dict(add_conf=c), dict(add_subscription=[b]),
                       dict(serve='1'), dict(serve='1,2'), dict(serve=False), dict(output='file'),
                       dict(target='owner.invalid,owner.invalid')):
            self.assertFalse(self.plan(**fields)['ok'])
        for action in ('preview', 'tun_preview', 'android_preview'):
            self.assertFalse(self.plan(action)['ok'])
        for action in ('apply', 'subscription_check', 'subscription_open'):
            self.assertFalse(self.approve(self.plan(), action)['ok'])
        self.assertFalse(self.approve(self.plan(), confirm_credentials=False)['ok'])
        self.get.assert_not_called()
        self.assertFalse(self.approve(self.review(), 'subscription_check', confirm_credentials=False)['ok'])
        self.assertFalse(self.approve(self.review(), 'subscription_open')['ok'])
        review = self.review()
        self.bodies[-1] += b'\n'
        self.check(review)
        self.assertEqual(self.request('status')['code'], 'subscription_changed')
        self.start.assert_not_called()

    def test_modified_local_file_interrupts_first_round_before_another_get(self):
        def change(*args):
            body = self.download(*args)
            self.paths[2].write_bytes(self.bodies[2] + b'\n')
            return body
        self.get.side_effect = change
        self.approve(self.plan())
        self.finish()
        self.assertEqual(self.request('status')['code'], 'profile_changed')
        self.assertEqual(self.get.call_count, 1)
        self.start.assert_not_called()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_chrome_mixed_review_resume_and_open_from_results(self):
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
        review = button('Review sources')
        expect(review).to_be_disabled()
        for i, entry in enumerate(self.sources):
            if i:
                button('Add subscription' if len(entry) == 3 else 'Add local node file').click()
            area.get_by_label('Full path to your private').nth(i).fill(entry[0])
            if len(entry) == 3:
                area.get_by_label(f'File {i+1} · Subscription · Subscription hostname').fill(entry[1])
                area.get_by_label(f'File {i+1} · Subscription · Expected SHA-256').fill(entry[2])
        review.click()
        fetch = button('Fetch lists for review')
        expect(fetch).to_be_disabled()
        consent.check()
        button('Remove last source').click()
        expect(fetch).to_be_hidden()
        review.click()
        fetch = button('Fetch list for review')
        check = button('Fetch again and check nodes')
        self.get.assert_not_called()

        def load(next_step):
            expect(fetch).to_be_disabled()
            expect(area.locator('ol li')).to_have_count(3)
            expect(area.locator('ol li').nth(1)).to_contain_text(self.sources[1][2])
            expect(area).to_contain_text('Direct GETs in this step · 1')
            consent.check()
            fetch.click()
            expect(next_step).to_be_disabled()
            expect(area.locator('ol li')).to_have_count(3)

        load(check)
        expect(area).to_contain_text('Also in File 2, row 1, File 3, row 1')
        self.start.assert_not_called()
        def cancel(*args):
            self.panel.stop.set()
            return self.probe.return_value
        self.probe.side_effect = cancel
        consent.check()
        check.click()
        button('Review unfinished rows').click()
        self.probe.side_effect = None
        load(check)
        expect(area).to_contain_text('Already checked rows to skip · 1')
        expect(area.locator('tbody tr')).to_have_count(2)
        consent.check()
        check.click()
        expect(button('Review this node in Gateway')).to_have_count(3)
        self.assertEqual(self.probe.call_count, 3)
        page.locator('.nav[data-tab="results"]').click()
        page.locator('#show-personal-nodes').check()
        rows = page.locator('#personal-node-rows tr')
        expect(rows).to_have_count(3)
        rows.nth(1).get_by_role('button', name='Review this node in Gateway').click()
        start = button('Fetch again and open checked port')
        load(start)
        expect(area).to_contain_text('Recheck passed row 2')
        consent.check()
        start.click()
        expect(area.get_by_role('status')).to_contain_text('Active row 2')
        self.assertEqual((self.get.call_count, self.probe.call_count), (6, 4))
        button('Close port').click()
        expect(area.get_by_role('status')).to_contain_text('The port is closed.')
        page.reload()
        stored = page.evaluate('JSON.stringify([localStorage, sessionStorage])')
        for value in (*map(str, self.paths), *self.hosts, *self.resources, *map(lists.digest, self.bodies),
                      'nr1.', 'nc1.', 'ng1.'):
            self.assertNotIn(value, page.content() + stored)
