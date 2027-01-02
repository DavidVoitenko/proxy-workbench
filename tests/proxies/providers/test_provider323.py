"""Offline schedules, owner approvals and Webshare, using only loopback and MockTransport."""
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.proxies.providers import replacement_schedule as schedule
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_provider_archive182 as archive
from tests.proxies.providers import test_provider_preview176 as preview
from tests.proxies.own import test_provider_sync as fixture, test_provider_ui171 as ui
from tests.proxies.providers import test_webshare207 as desktop
from tests.support.offline_guard import offline_network


class Schedule(unittest.TestCase):
    select = desktop.Actions.select
    post = desktop.Actions.post
    start_server = desktop.Actions.start_server
    prepare = desktop.Actions.prepare

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.http_client = httpx.Client
        self.start_server()
        self.addCleanup(lambda: self.server.close())
        desktop.configure(self)
        self.policy.update(proposal_hours=1)
        self.preview = dict(action='preview', policy=self.policy)
        self.open = dict(action='queue-open', entries=self.policy['static'][::-1])
        self.read = dict(self.open, action='schedule-open')
        self.assertEqual(self.post(self.read)['state'], 'empty')
        self.save = dict(action='schedule-save', policy=self.policy, plan_id=str(preview.PLAN),
                         minutes=1, revision=self.post(self.preview)['revision'], confirm=True, dry_run=True)

    def start(self):
        saved = self.post(self.save)
        self.assertTrue(saved['dry_run'])
        self.assertEqual(saved['provider_changes'], 0)
        self.stop = dict(action='schedule-stop', schedule_id=saved['schedule_id'], confirm=True, dry_run=True)
        self.run_now = dict(self.stop, action='schedule-run')
        self.keep = dict(self.stop, action='schedule-keep', revision=self.save['revision'], item=2)
        self.stage = dict(self.stop, action='schedule-queue', revision=self.save['revision'],
                          order=[2, 3], previous_queue=None)
        return saved

    def test_schedule_consent_and_no_online_settings(self):
        for key in self.save:
            self.post({k: v for k, v in self.save.items() if k != key}, 'invalid_request')
        for change in (dict(minutes=0), dict(minutes=16), dict(minutes=True), dict(minutes=1.5),
                       dict(confirm=False), dict(confirm=1), dict(dry_run=False), dict(dry_run=1),
                       dict(plan_id=preview.PLAN), dict(plan_id='01'), dict(approval='0'*64),
                       dict(confirm_zero_cost=True), dict(account='1'), dict(policy=dict(self.policy, source='proxycheap'))):
            self.post(dict(self.save, **change), 'invalid_request')
        self.post(dict(self.save, revision='0'*64), 'revision_conflict')
        self.post(dict(self.save, policy=dict(self.policy, proposal_hours=0)), 'invalid_policy')
        self.post(dict(self.read, entries=self.read['entries']*2), 'invalid_request')
        saved = self.start()
        self.post(self.save, 'schedule_exists')
        data = self.post(self.read)
        self.assertEqual(data['approved_at'], saved['approved_at'])
        self.assertEqual(data['next_at'] - data['checked_at'], 60)
        self.assertEqual(data['review']['proposals'], [2, 3])
        self.assertEqual(data['positions'], [2, 1, 0])
        self.assertEqual(self.post(dict(self.read, entries=[]))['positions'], [None]*3)
        self.assertNotIn('approval', data)
        for request in [self.stage, self.keep, self.run_now, self.stop]:
            self.post(dict(request, dry_run=False), 'invalid_request')
            self.post(dict(request, confirm=1), 'invalid_request')
            self.post(dict(request, schedule_id='0'*64), 'revision_conflict')
            self.post(dict(request, token='fake'), 'invalid_request')
        self.post(dict(self.keep, item=True), 'not_eligible')
        self.post(dict(self.keep, item=1), 'not_eligible')
        for order, reason in (([3, 2], 'not_eligible'), ([1], 'not_eligible'), ([True], 'invalid_request'),
                              ([3, 3], 'invalid_request'), ([], 'invalid_request')):
            self.post(dict(self.stage, order=order), reason)
        self.post(self.stop)
        self.assertEqual(self.post(self.read)['state'], 'empty')
        self.assertEqual(self.post(self.open)['state'], 'empty')
        self.assertEqual(self.post(self.preview)['used'], 0)
        self.assertFalse(self.calls)
        self.vault.assert_not_called()

    def test_background_on_restart_fills_empty_shortlist_once_and_leaves_existing_queue_alone(self):
        previous = dict(policy=self.policy, revision=self.save['revision'], plan_id=self.save['plan_id'], order=[3])
        self.post(dict(action='queue-save', selection=previous))
        key = self.post(self.open)['queue_key']
        self.conn.execute("UPDATE personal_history SET events=replace(events,'connect_refused','proxy_timeout')")
        self.save.update(revision=self.post(self.preview)['revision'])
        saved = self.start()
        self.assertEqual(self.post(self.read)['review']['proposals'], [])
        self.conn.execute("UPDATE personal_history SET events=replace(events,'proxy_timeout','connect_refused')")
        self.assertEqual(self.post(self.read)['state'], 'paused')
        self.server.close()
        # The clock advances past three intervals while Desktop is closed.
        with patch.object(schedule.time, 'time', return_value=saved['approved_at'] + 200):
            self.start_server()
            deadline = time.monotonic() + 5
            while True:
                result = self.post(self.read)
                if result['checked_at'] > saved['approved_at']:
                    break
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
            self.assertEqual(result['approved_at'], saved['approved_at'])
            self.assertEqual(result['schedule_id'], saved['schedule_id'])
            self.assertEqual(result['review']['proposals'], [2, 3])
            self.assertEqual(result['next_at'], result['checked_at'] + 60)
            self.assertEqual(result['previous_queue'], key)
            self.assertEqual(self.post(self.open)['queue_key'], key)
            self.assertEqual(schedule._tick(self.home), 60)
            self.post(dict(self.stage, revision=result['review']['revision']), 'queue_conflict')
            self.post(dict(self.stage, revision=result['review']['revision'], previous_queue=key, order=[2]))
            self.assertEqual(self.post(self.open)['positions'], [1])
            self.post(self.stop)
        self.assertFalse(self.calls)
        self.vault.assert_not_called()

    def test_keep_reranks_recovered_proxy_rejected_and_controls_checked(self):
        self.start()
        self.post(self.keep)
        self.post(self.stage, 'revision_conflict')
        result = self.post(self.read)['review']
        self.assertEqual(result['proposals'], [3, 1])
        self.assertEqual(result['remaining'], 2)
        self.assertEqual(result['rows'][1]['state'], 'kept')
        entry = self.policy['static'][2]
        self.assertTrue(personal_history.record(self.conn, entry['id'], entry['revision'], ui.TARGET,
                                               'passed', 15, time.time() - 1))
        self.post(dict(self.stage, order=[3], revision=result['revision']), 'revision_conflict')
        self.post(self.run_now)
        self.assertEqual(self.post(self.read)['review']['proposals'], [1])
        self.conn.execute("UPDATE personal_history SET events=replace(events,'passed','proxy_timeout') WHERE id=?",
                          (self.policy['controls'][0]['id'],))
        self.post(self.run_now)
        self.assertFalse(self.post(self.read)['review']['proposals'])
        self.assertEqual(self.post(self.open)['state'], 'empty')
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_no_transfer_to_reconnected_account_new_identity_or_expired_period(self):
        saved = self.start()
        ref = self.conn.execute('SELECT ref FROM provider_account').fetchone()[0]
        self.conn.execute("UPDATE provider_account SET ref=?", ('sec_' + '0'*32,))
        self.post(self.run_now)
        self.assertEqual(self.post(self.read)['issue'], 'revision_conflict')
        self.assertIsNone(self.post(self.read)['next_at'])
        self.post(self.stage, 'revision_conflict')
        self.conn.execute('UPDATE provider_account SET ref=?', (ref,))
        self.post(self.run_now)
        with patch.object(schedule.time, 'time', return_value=saved['approved_at'] + 4*86400):
            self.post(self.run_now)
            self.assertEqual(self.post(self.read)['issue'], 'outside_period')
            self.assertIsNone(self.post(self.read)['next_at'])
        self.post(self.stop)
        self.start()
        self.conn.execute('UPDATE provider_link SET row_key=? WHERE access_id=?',
                          ('e'*64, self.policy['static'][1]['id']))
        self.post(self.run_now)
        self.assertEqual(self.post(self.read)['issue'], 'revision_conflict')
        self.assertFalse(self.calls)
        self.vault.assert_not_called()

    def test_pending_estimate_and_unknown_result_never_overwrite_another_queue(self):
        self.start()
        self.post(self.stage)
        current = self.post(self.open)
        self.assertEqual(current['positions'], [1, 0])
        self.action = dict(action='queue-estimate', queue_key=current['queue_key'], item=2, confirm=True, dry_run=True)
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout('interrupted')])
        self.post(self.action, 'preview_timeout')
        self.post(self.run_now)
        self.assertEqual(self.post(self.read)['issue'], 'queue_pending')
        self.post(dict(self.stage, previous_queue=current['queue_key'], order=[3]), 'queue_pending')
        self.assertEqual(self.post(self.open)['state'], 'preview_unknown')
        self.assertEqual(self.post(self.preview)['used'], 0)
        self.assertFalse(self.live)

    def test_interrupted_estimate_on_another_selection_keeps_its_recovery_controls(self):
        previous = dict(policy=self.policy, revision=self.save['revision'], plan_id=self.save['plan_id'], order=[2])
        self.post(dict(action='queue-save', selection=previous))
        key = self.post(self.open)['queue_key']
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout('interrupted')])
        self.post(dict(action='queue-estimate', queue_key=key, item=2, confirm=True, dry_run=True), 'preview_timeout')
        self.policy = dict(self.policy, static=self.policy['static'][2:])
        fresh = self.post(dict(action='preview', policy=self.policy))
        self.save.update(policy=self.policy, revision=fresh['revision'], plan_id='2')
        self.start()
        self.assertEqual(self.post(self.read)['review']['proposals'], [1])
        self.post(dict(self.stage, previous_queue=key, order=[1]), 'queue_pending')
        self.assertEqual(self.post(self.open)['state'], 'preview_unknown')
        self.assertFalse(self.live)

    def test_no_proposals_beyond_external_limit_and_no_approval_for_manual_submission(self):
        self.policy.update(prior_used=1, already_submitted=[self.policy['static'][1]['id']])
        self.save.update(revision=self.post(self.preview)['revision'])
        self.start()
        report = self.post(self.read)['review']
        self.assertEqual((report['remaining'], report['proposals']), (1, [3]))
        self.post(dict(self.stage, order=[1]), 'not_eligible')
        self.post(dict(action='record', policy=self.policy, decision='submitted', item=3,
                       confirm=True, revision=report['revision']))
        self.post(self.run_now)
        report = self.post(self.read)['review']
        self.assertEqual((report['remaining'], report['proposals']), (0, []))
        history = self.post(dict(action='archive', **archive.period(self.policy)))
        self.assertNotIn('approved_plan_id', history['rows'][0])
        self.vault.assert_not_called()
        self.assertFalse(self.calls)

    def test_provider_limits_explicit_confirmation_and_permanent_audit_after_uncertain_reply(self):
        self.start()
        self.post(self.stage)
        self.action = dict(action='queue-estimate', queue_key=self.post(self.open)['queue_key'], item=2,
                           confirm=True, dry_run=True)
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
        self.queue.extend([dict(self.plan, proxy_replacements_available=1, proxy_replacements_used=9), self.inventory])
        self.post(self.action, 'provider_limit')
        submit = self.prepare()
        self.post(dict(submit, confirm_zero_cost=False), 'invalid_request')
        self.post(dict(submit, confirm=False), 'invalid_request')
        self.assertEqual(self.post(self.preview)['remaining'], 2)
        self.assertFalse(self.live)
        self.queue.extend([self.plan, self.inventory, httpx.ReadTimeout('lost')])
        job = self.post(submit)
        self.assertEqual(job['state'], 'unknown')
        self.post(self.run_now)
        self.assertEqual(self.post(self.read)['issue'], 'queue_pending')
        self.post(self.stop)
        self.server.close()
        self.start_server()
        self.assertEqual(self.post(self.read)['state'], 'empty')
        history = self.post(dict(action='archive', **archive.period(self.policy)))
        self.assertEqual(history['remaining'], 1)
        row, = history['rows']
        self.assertEqual(row['approved_plan_id'], str(preview.PLAN))
        self.assertEqual(row['code'], job['code'])
        self.assertNotIn(submit['approval'], json.dumps(history))
        self.assertEqual(self.post(self.open)['state'], 'stopped')
        self.post(submit, 'queue_out_of_order')
        self.assertEqual(self.live, [preview.IP])
        self.assertFalse(self.queue)

    def test_a_corrected_clock_does_not_lock_the_review_for_good(self):
        approved = self.start()['approved_at']
        schedule._scan(self.conn, schedule._saved(self.conn), approved - 1)
        self.assertEqual(schedule._saved(self.conn)['checked_at'], approved)
        self.post(self.run_now)
        self.assertEqual(self.post(self.read)['state'], 'ready')
        # A clock that was ahead for a while must not hold the next review back either.
        self.conn.execute('UPDATE provider_replacement_schedule SET checked_at=? WHERE slot=1', (approved + 9e6,))
        schedule._scan(self.conn, schedule._saved(self.conn), approved + 1)
        self.assertEqual(schedule._saved(self.conn)['checked_at'], approved + 1)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class Browser(unittest.TestCase):
    select = desktop.Actions.select

    def test_consent_schedule_dry_run_and_replacement_are_separate(self):
        from playwright.sync_api import expect

        browser.PersonalBrowser.setUp(self)
        desktop.configure(self)
        area = self.page.locator('#personal-proxies')
        prompts = []

        def click(name, accept=None):
            def dialog(prompt):
                prompts.append(prompt.message)
                prompt.accept() if accept else prompt.dismiss()
            if accept is not None:
                self.page.once('dialog', dialog)
            area.get_by_role('button', name=name, exact=True).click()

        click('Review replacements')
        for i in range(1, 5):
            area.get_by_label(f'http://11.22.33.{i}:8500').select_option('control' if i == 4 else 'fixed')
        area.get_by_role('checkbox').check()
        area.get_by_label('First day (UTC)').fill(self.policy['period_start'])
        area.get_by_label('End date, excluded (UTC)').fill(self.policy['period_end'])
        area.get_by_label('Replacement limit').fill('2')
        area.get_by_label('Minimum TCP refusal span in hours').fill('2')
        click('Review saved checks')
        area.get_by_label('Webshare plan ID', exact=True).fill(str(preview.PLAN))
        area.get_by_label('Review interval in minutes').fill('3')
        click('Schedule offline reviews', False)
        self.assertIn('every 3 min', prompts[-1])
        self.assertIsNone(self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='provider_replacement_schedule'").fetchone())
        click('Schedule offline reviews', True)
        expect(area).to_contain_text('Every 3 min')
        self.page.reload()
        click('Review replacements')
        click('Scheduled Webshare proposals')
        expect(area).to_contain_text('Every 3 min')
        rows = area.locator('table').first.locator('tbody tr')
        expect(rows).to_have_count(2)
        expect(rows.first).to_contain_text(self.ip)
        expect(rows.first).to_contain_text('3:00:00')
        rows.first.get_by_label('Add to queue').check()
        click('Save Webshare queue', False)
        self.assertIn(self.ip, prompts[-1])
        click('Save Webshare queue', True)
        expect(area).to_contain_text('Confirmed 0 of 1')
        click('Estimate next replacement', False)
        self.vault.assert_not_called()
        self.assertFalse(self.calls)
        self.queue.extend([self.plan, self.inventory, self.estimate])
        click('Estimate next replacement', True)
        expect(area).to_contain_text('One IP would be removed and one added')
        self.assertFalse(self.live)
        self.queue.extend([self.plan, self.inventory])
        click('Check included balance online')
        expect(area.get_by_role('button', name='Replace this IP permanently')).to_be_disabled()
        area.get_by_role('checkbox').check()
        click('Replace this IP permanently', False)
        self.assertFalse(self.live)
        self.queue.extend([self.plan, self.inventory, self.job, fixture.page(self.pair)])
        click('Replace this IP permanently', True)
        expect(area).to_contain_text('Confirmed 1 of 1')
        self.assertIn(self.ip, prompts[-1])
        self.assertEqual(self.live, [preview.IP])
        self.page.reload()
        click('Review replacements')
        click('Request history')
        click('Check saved list')
        expect(area).to_contain_text(f'Replacement approved for plan {preview.PLAN}')
        click('Review replacements')
        click('Scheduled Webshare proposals')
        click('Review saved checks')
        expect(area).to_contain_text('Remaining 1')
        click('Stop scheduled reviews', True)
        expect(area).to_contain_text('No schedule.')
        click('Open saved Webshare queue')
        expect(area).to_contain_text('Confirmed 1 of 1')
        self.assertEqual(self.live, [preview.IP])
        self.assertFalse(self.queue)
        for marker in (fixture.TOKEN, fixture.PASSWORD, fixture.USER, 'private-path'):
            self.assertNotIn(marker, str(prompts) + area.inner_html())
