"""Read-only queue positions across repeated outages, through Results and the CLI."""
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.health import batch as target_health_batch, plan as target_health_plan
from tests.project import test_service238 as saved
from tests.base.storage import test_target_health_peers as peers
from tests.proxies.health.test_service_result_acceptance import address, PROFILE, add_candidate


class Plan(unittest.TestCase):
    setUp = saved.FollowUp.setUp
    cli = saved.FollowUp.cli
    seed = saved.FollowUp.seed
    series = saved.FollowUp.series
    add = saved.FollowUp.add
    insert = saved.FollowUp.insert
    fill = saved.FollowUp.fill
    direct = saved.FollowUp.direct
    batch = saved.FollowUp.batch

    def journal(self):
        saved.FollowUp.journal(self, 6)

    def prepare(self):
        self.series()
        self.pool = self.records

    def queue(self, indices, *args, **kwargs):
        self.records = [self.pool[i] for i in indices]
        return self.add(*args, **kwargs)

    def plan(self, elapsed):
        with patch('time.time', return_value=peers.batch._START + elapsed):
            report = self.batch()
            desktop = target_health_batch.desktop(self.conn, dict(job_id=self.key, batch=True, connectivity=True))
        self.assertEqual(report['recheck_plan'], desktop['recheck_plan'])
        return report['recheck_plan']

    def repeated(self):
        self.prepare()
        self.queue([0, 1, 2], 0, peers._NETWORK, 'offline')
        self.queue([0, 1, 2], 100, peers._NETWORK, 'offline', reverse=True)
        self.queue([1, 2, 3], 200, peers._OK, 200)
        self.queue([2, 3, 4], 300, peers._NETWORK, 'offline')
        self.queue([2, 3, 4], 400, peers._NETWORK, 'offline', reverse=True)
        self.queue([5, 3, 2], 500, peers._OK, 200)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_lists_uncovered_positions_and_services(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.repeated()
        with patch.object(target_health_batch, 'time') as clock:
            clock.time.return_value = peers.batch._START + 520
            page = chrome(self, 'results')
            for language in ('en', 'ru'):
                if language == 'ru':
                    page.keyboard.press('Escape')
                    page.locator('#sidebar-lang-toggle').click()
                    page.locator("#lang-menu [data-code=ru]").click()
                page.locator('#open-local-failures').click()
                page.locator('#compare-local-job').click()
                detail = page.locator('#local-attempt-detail')
                detail.get_by_role('button', name='Compare connectivity across saved jobs' if language == 'en'
                                   else 'Сравнить подключение в сохранённых заданиях').click()
                plan = detail.locator('[data-recheck-plan="uncovered"]')
                if language == 'en':
                    expect(plan).to_contain_text('Job 5 in the comparison')
                    expect(plan).to_contain_text('Positions 1 · Services 1, 2, 3')
                    expect(plan).to_contain_text('Positions 3 · Services 1, 2, 3')
                else:
                    expect(plan).to_contain_text('Задание 2 в сравнении')
                    expect(plan).to_contain_text('Позиции 1–3 · Сервисы 1, 2, 3')
                expect(plan).not_to_contain_text('workspace.')
                expect(plan.get_by_role('button')).to_have_count(0)

    def test_original_positions_after_two_losses_and_reordered_queues(self):
        self.repeated()
        plan = self.plan(520)
        self.assertEqual(plan['selected'], [dict(reason='valid', items=[1, 2, 3], targets=[0, 1, 2])])
        self.assertEqual((plan['checks'], plan['recovery']), (6, 'uncovered'))
        self.assertEqual(plan['recheck'], [
            dict(job=5, recent=2, items=[1], targets=[0, 1, 2], reason='internet_connection'),
            dict(job=2, recent=5, items=[3], targets=[0, 1, 2], reason='internet_connection')])
        self.queue([4, 0, 3], 600, peers._OK, 200)
        self.assertEqual(self.plan(615)['recovery'], 'covered')
        self.assertEqual(self.plan(661)['recovery'], 'stale')
        self.assertEqual(self.plan(725)['selected'][0]['reason'], 'expired')

    def test_gateway_and_one_path_do_not_become_device_failures(self):
        self.prepare()
        self.queue([0, 1, 2], 0, peers._SERVICE, 503)
        self.queue([1, 2, 3], 100, peers._OK, 200)
        self.assertEqual(self.plan(115)['recheck'], [
            dict(job=1, recent=2, items=[1], targets=[0], reason='target')])
        self.queue([1, 2, 3], 200, peers._PATH, 200, reverse=True)
        plan = self.plan(215)
        self.assertEqual(plan['recheck'], [])
        self.assertIn(dict(reason='connection', items=[3], targets=[0, 1, 2]), plan['selected'])
        self.assertIn(dict(reason='valid', items=[1, 2], targets=[0, 1, 2]), plan['selected'])

    def test_incomplete_or_conflicting_jobs_withhold_rechecks(self):
        self.repeated()
        self.queue([0, 1, 2], 600, peers._OK, 200, delay=None)
        self.queue([1, 2, 3], 700, peers._OK, 200)
        self.assertEqual(self.plan(720)['recovery'], 'ambiguous')
        self.conn.execute('''UPDATE job_item SET endpoint_id=(SELECT endpoint_id FROM observations WHERE id=?),
                             observation_id=? WHERE observation_id=?''', (self.ids[1], self.ids[1], self.ids[2]))
        self.conn.commit()
        plan = self.plan(720)
        self.assertEqual(plan['recheck'], [])
        self.assertEqual({g['reason']:g['items'] for g in plan['selected']},
                         dict(valid=[1], duplicate_endpoint=[2], duplicate_observation=[3]))

    def test_cap_never_yields_a_partial_recheck_list(self):
        self.repeated()
        with patch.object(target_health_plan, 'MAX_ITEMS', 4):
            plan = self.plan(520)
        self.assertEqual((plan['recovery'], plan['recheck']), ('too_many', []))
        with patch.object(target_health_plan, 'MAX_ITEMS', 2):
            plan = self.plan(520)
        self.assertEqual(plan['omitted_items'], 1)
        self.assertEqual(plan['selected'][0]['items'], [1, 2])

    def test_missing_control_does_not_invent_a_recovery(self):
        self.prepare()
        self.queue([0, 1, 2], 0, peers._NETWORK, 'offline')
        self.queue([0, 1, 2], 100, peers._NETWORK, 'offline')
        self.queue([1, 2, 3], 200, peers._OK, 200, delay=None)
        plan = self.plan(215)
        self.assertEqual((plan['recovery'], plan['recheck']), ('unconfirmed', []))


class Stops(unittest.TestCase):
    setUp = saved.Paused.setUp
    client = saved.Paused.client
    run_job = saved.Paused.run_job
    cli = saved.Paused.cli
    batch = saved.Paused.batch

    def test_budget_stop_keeps_completed_positions(self):
        self.replies = {address(i): 200 for i in (1, 2, 3)}
        for proxy in self.replies:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1, budgets=dict(workers=1, max_requests=1))
        job = self.workbench.jobs().submit('check', scope, jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID))
        result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['result']['stop_reason'], 'E_LIMIT_BUDGET')
        plan = self.batch(job.id)['recheck_plan']
        self.assertEqual(plan['selected'], [dict(items=[2, 3], targets=[0], reason='budget'),
                                            dict(items=[1], targets=[0], reason='valid')])
        self.conn.execute("UPDATE checkpoint SET state_json=json_set(state_json, '$.pending',1) WHERE name='execution'")
        self.conn.commit()
        self.assertEqual(self.batch()['recheck_plan']['selected'][0]['reason'], 'untimed')
        self.assertEqual(len(self.calls), 1)

    def test_refusal_and_pause_never_produce_retries(self):
        for status, reason in ((403, 'http_403'), (429, 'pending')):
            key = self.run_job(status)['job_id']
            plan = self.batch(key)['recheck_plan']
            self.assertEqual(plan['selected'], [dict(items=[1], targets=[0], reason=reason)])
            self.assertEqual((plan['recheck'], plan['checks']), ([], 0))
        self.assertEqual(len(self.calls), 2)
