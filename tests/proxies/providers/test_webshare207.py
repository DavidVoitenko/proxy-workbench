"""Desktop owner route and Chrome, using a memory vault and Webshare MockTransport."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import replacement_webshare as online
from tests.project import test_chargelimit204 as queue_cli
from tests.proxies.own import test_metered202 as ranked
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.own import test_provider_sync as fixture, test_provider_ui171 as ui
from tests.support import web_support
from tests.support.offline_guard import offline_network


def configure(case):
    client = httpx.Client
    ranked.seed(case)
    case.live = []
    transport = httpx.MockTransport(lambda req: queue_cli.Queue.response(case, req))
    case.enterContext(patch.object(httpx, 'Client', side_effect=lambda **kw: client(transport=transport, **kw)))
    case.select(2, 2)


class Actions(unittest.TestCase):
    select = queue_cli.Queue.select

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.http_client = httpx.Client
        self.start_server()
        self.addCleanup(lambda: self.server.close())
        configure(self)
        self.preview = dict(action='preview', policy=self.policy)
        self.policy.update(proposal_hours=1)
        self.open = dict(action='queue-open', entries=self.policy['static'][::-1])
        self.assertEqual(self.post(self.open)['state'], 'empty')
        review = self.post(self.preview)
        self.selection = dict(order=review['proposals'], policy=self.policy, plan_id=str(preview.PLAN),
                              revision=review['revision'])
        self.save = dict(action='queue-save', selection=self.selection)
        self.post(self.save)
        report = self.post(self.open)
        self.assertEqual(report['positions'], [1, 0])
        self.action = dict(action='queue-estimate', queue_key=report['queue_key'], item=2, confirm=True, dry_run=True)

    def start_server(self):
        # The fixture needs a real loopback client. Restore the mock before any provider action.
        with patch.object(httpx, 'Client', self.http_client):
            self.server = web_support.ServerFixture(self.home)
        self.server.app.personal._factory = lambda: None
        self.server.app.personal.schedule.background = False
        self.client = self.server.client

    def post(self, payload, error=None):
        response = self.client.post(ui.ROUTE, json=payload)
        self.assertEqual(response.status_code, 400 if error else 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('acc_', '11.22.', 'owned.invalid', 'private-path', fixture.PASSWORD, fixture.TOKEN, fixture.USER):
            self.assertNotIn(marker, response.text)
        if error:
            self.assertEqual(response.json()['code'], error)
        return response.json()

    def prepare(self):
        self.queue.extend([self.plan, self.inventory, self.estimate, self.plan, self.inventory])
        self.assertEqual(self.post(self.action)['state'], 'validated')
        result = self.post(dict(self.action, action='queue-prepare'))
        return dict(self.action, action='queue-submit', dry_run=False, confirm_zero_cost=True, approval=result['approval'])

    def test_strict_per_item_approval_and_stop_after_lost_reply(self):
        for change in (dict(order=[]), dict(order=[True]), dict(order=[2, 2]), dict(plan_id=preview.PLAN),
                       dict(path='file'), dict(order=[4]), dict(order=[2] * 11)):
            self.post(dict(self.save, selection=dict(self.selection, **change)), 'invalid_request')
        self.post(dict(self.action, item=3), 'queue_out_of_order')
        self.post(dict(self.action, queue_key='a' * 64), 'queue_conflict')
        self.post(dict(self.action, action='queue-prepare'), 'preview_required')
        self.vault.assert_not_called()
        submit = self.prepare()
        for key in submit:
            self.post({k: v for k, v in submit.items() if k != key}, 'invalid_request')
        for change in (dict(confirm=1), dict(confirm_zero_cost=1), dict(dry_run=True), dict(key='fake')):
            self.post(dict(submit, **change), 'invalid_request')
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout('lost')])
        job = self.post(submit)
        self.assertEqual(job['state'], 'unknown')
        report = self.post(self.open)
        self.assertEqual((report['state'], report['next_item']), ('stopped', None))
        self.assertEqual(report['history'], [dict(item=2, code=job['code'], state='unknown')])
        self.post(submit, 'queue_out_of_order')
        self.post(dict(self.action, item=3), 'queue_out_of_order')
        self.assertEqual(self.post(dict(action='webshare-status', confirm=True, code=job['code']))['state'], 'unknown')
        fresh = self.post(self.preview)
        self.post(dict(self.save, selection=dict(self.selection, revision=fresh['revision'], order=[3])), 'queue_pending')
        self.assertEqual(self.live, [preview.IP])
        self.assertEqual(len(self.calls), 8)

    def test_restart_server_and_finish_both_steps_without_replaying(self):
        for number in (2, 3):
            self.select(number, 4 - number)
            self.action.update(item=number)
            submit = self.prepare()
            self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
            self.assertTrue(self.post(submit)['provider_confirmed'])
            self.server.close()
            self.start_server()
            self.calls.clear()
            report = self.post(self.open)
            self.assertEqual(report['state'], 'ready' if number == 2 else 'completed')
            self.assertEqual(report['next_item'], 3 if number == 2 else None)
            self.assertEqual([job['state'] for job in report['history']], ['completed'] * (number - 1))
            self.post(submit, 'queue_out_of_order')
            self.assertEqual(self.calls, [])
        self.assertEqual(self.live, [preview.IP, self.ip])
        self.assertEqual(self.post(self.preview)['used'], 2)

    def test_lost_estimate_blocks_another_post_after_reopening(self):
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout('lost')])
        self.post(self.action, 'preview_timeout')
        self.assertEqual(self.post(self.open)['state'], 'preview_unknown')
        self.post(self.action, 'preview_unknown')
        self.assertEqual([method for method, _ in self.calls], ['GET', 'GET', 'POST'])

    def test_progress_visible_when_a_new_check_invalidates_the_next_step(self):
        submit = self.prepare()
        self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
        result = self.post(submit)
        self.conn.execute("UPDATE personal_history SET events=replace(events,'connect_refused','proxy_timeout')")
        report = self.post(self.open)
        self.assertEqual(report['state'], 'stale')
        self.assertEqual(report['history'][0]['code'], result['code'])
        self.assertIsNone(report['next_item'])
        self.post(dict(self.action, item=3), 'revision_conflict')

    def test_stale_terms_and_selection_change_while_verifying(self):
        submit = self.prepare()
        self.queue.extend([dict(self.plan, replacement_fee=1), self.inventory])
        self.post(submit, 'cost_unconfirmed')
        self.queue.extend([self.plan, self.inventory])
        self.post(dict(submit, approval='0' * 64), 'approval_conflict')

        def replace_selection():
            self.post(dict(self.save, selection=dict(self.selection, order=[3])))
            return self.inventory

        self.queue.extend([self.plan, replace_selection])
        self.post(submit, 'queue_conflict')
        self.assertFalse(self.live)
        self.assertEqual(self.post(self.preview)['used'], 0)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(unittest.TestCase):
    select = queue_cli.Queue.select

    def test_restart_resume_with_get_only_then_approve_second_separately(self):
        from playwright.sync_api import expect
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        configure(self)
        self.enterContext(patch.object(online, '_POLLS', 0))
        area = self.page.locator('#personal-proxies')
        prompts = []

        def click(name, accept=None):
            def dialog(prompt):
                prompts.append(prompt.message)
                prompt.accept() if accept else prompt.dismiss()
            if accept is not None:
                self.page.once('dialog', dialog)
            area.get_by_role('button', name=name, exact=True).click()

        def review():
            click('Review replacements')
            click('Open saved Webshare queue')

        def approve():
            self.queue.extend([self.plan, self.inventory, self.estimate, self.plan, self.inventory])
            click('Estimate next replacement', True)
            self.assertIn(self.ip, prompts[-1])
            click('Check included balance online')
            expect(area).to_contain_text('Estimated extra cost USD 0')
            expect(area.get_by_role('button', name='Replace this IP permanently')).to_be_disabled()
            area.get_by_role('checkbox').check()

        click('Review replacements')
        for i in range(1, 5):
            area.get_by_label(f'http://11.22.33.{i}:8500').select_option('control' if i == 4 else 'fixed')
        area.get_by_role('checkbox').check()
        area.get_by_label('First day (UTC)').fill(self.policy['period_start'])
        area.get_by_label('End date, excluded (UTC)').fill(self.policy['period_end'])
        area.get_by_label('Replacement limit').fill('2')
        area.get_by_label('Minimum TCP refusal span in hours').fill('1')
        click('Review saved checks')
        area.get_by_label('Webshare plan ID', exact=True).fill(str(preview.PLAN))
        for pick in area.get_by_label('Add to queue', exact=True).all():
            pick.check()
        click('Save Webshare queue')
        expect(area).to_contain_text('Confirmed 0 of 2')
        click('Estimate next replacement', False)
        self.vault.assert_not_called()
        approve()
        click('Replace this IP permanently', False)
        self.assertFalse(self.live)
        self.queue.extend([self.plan, self.inventory, dict(self.job, state='processing')])
        click('Replace this IP permanently', True)
        self.assertIn(self.ip, prompts[-1])
        expect(area).to_contain_text('processing')
        self.calls.clear()
        self.page.reload()
        review()
        click('Check status with Webshare', False)
        self.assertEqual(self.calls, [])
        self.enterContext(patch.object(online, '_POLLS', 2))
        self.queue.extend([self.job, fixture.page(self.pair)])
        click('Check status with Webshare', True)
        expect(area).to_contain_text('Confirmed 1 of 2')
        self.assertEqual([x[0] for x in self.calls], ['GET', 'GET'])
        self.select(3, 1)
        approve()
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout('lost')])
        click('Replace this IP permanently', True)
        self.assertIn(self.ip, prompts[-1])
        expect(area).to_contain_text('Never resend this request')
        self.page.reload()
        review()
        expect(area).to_contain_text('Never resend this request')
        expect(area.get_by_role('button', name='Check status with Webshare')).to_have_count(0)
        expect(area.get_by_role('button', name='Estimate next replacement')).to_have_count(0)
        self.assertEqual(self.live, [preview.IP, self.ip])
        self.assertFalse(self.queue)
        for marker in (fixture.TOKEN, fixture.PASSWORD, fixture.USER, 'private-path'):
            self.assertNotIn(marker, str(prompts) + area.inner_html())
