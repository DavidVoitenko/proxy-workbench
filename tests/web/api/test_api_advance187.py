"""One reviewed successor per full private API queue. No network or provider access."""
from dataclasses import replace
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.jobs import runner as jobrunner
from tests.web.api import test_local_find167 as fixture
from tests.web.api.test_apiv1_service import get
from tests.support.workbench_support import store_result


class PrivateAdvance(unittest.TestCase):
    post = fixture.LocalFindPlanTests.post

    def setUp(self):
        fixture.LocalFindPlanTests.setUp(self)
        self.now = 1800000000
        self.client.service.clock = lambda: self.now
        self.keys = self.client.keys
        self.owner = replace(self.keys.principals['owner'], permissions=frozenset(
            {'jobs.read', 'jobs.submit', 'read.results', 'read.results.detail'}))
        self.keys.principals['owner'] = self.owner
        self.body['budget'].update(max_requests=10, max_bytes=1000, max_seconds=45)
        self.store = self.work.jobs()
        self.seen = []

    def approve(self, plan, request_id, status=202):
        options = dict(advance_from=plan['advance_from']) if 'advance_from' in plan else {}
        return self.post('run', status, request_id=request_id, plan_id=plan['plan_id'], confirm_plan=True, **options)

    def finish(self, passes=0, lifetime=30):
        async def scan(conn, config, *, job_store, job_id, run_state, **options):
            rows = conn.execute("""SELECT e.canonical,j.endpoint_id FROM job_item j
                                   JOIN endpoints e ON e.id=j.endpoint_id WHERE j.job_id=? ORDER BY j.rowid""",
                                (job_id,)).fetchall()
            self.seen.append(([r[0] for r in rows], options))
            for index, (address, endpoint) in enumerate(rows):
                job_store.claim(job_id, item_id=endpoint)
                if index < passes:
                    row = dict(endpoint_id=endpoint, checked_at=self.now-1, valid_until=self.now+lifetime,
                               job_id=job_id, check_passed=True, min_target_reliability=1.0)
                    store_result(conn, ('local', address, row), collection_id=self.body['collection_id'], job_id=job_id)
                    observation = 'saved-' + endpoint
                    conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                                 (endpoint, endpoint))
                    conn.execute("""INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,
                                       profile_id,profile_revision,started_at,finished_at,verdict)
                                    SELECT ?,job_id,endpoint_id,endpoint_id,1,profile_id,profile_revision,
                                           checked_at,checked_at,payload FROM results WHERE endpoint_id=?""",
                                 (observation, endpoint))
                    conn.execute('UPDATE results SET observation_id=? WHERE endpoint_id=?', (observation, endpoint))
                    job_store.finish_item(job_id, endpoint, 'done', observation_id=observation)
                else:
                    job_store.finish_item(job_id, endpoint, 'unreachable')
            run_state.update(state='complete', requests=len(rows), bytes=90, found=passes,
                             stop_reason='want_reached' if passes >= options['want'] else 'want_short_endpoint')

        result, = jobrunner.JobRunner(self.work.data, scan=scan).run_pending()
        self.assertEqual(result['state'], 'succeeded', result)

    def first(self, passes=0):
        job = self.approve(self.post('plan', 200), 'first')['job_id']
        self.finish(passes)
        return job

    def matches(self, job):
        response = get(self.client, '/v1/jobs/' + job, key='owner', query='progress=true&matches=true')
        self.assertEqual(response.status_code, 200, response.json())
        return response.json()['matches']

    # Three in-memory jobs can fit in one tick of the old Windows clock.
    @patch.object(time, 'monotonic', time.perf_counter)
    def test_preview_aggregate_admission_and_shared_worker_budget_across_three_queues(self):
        root = self.first(1)
        plan = self.post('plan', 200, advance_from=root)
        self.assertEqual((plan['carried'], plan['queue_want'], plan['missing']), (1, 1, 1))
        self.assertEqual((plan['excluded']['previous'], plan['selected']), (3, 3))
        self.assertEqual(plan['expires_at'], self.now + 30)
        self.assertNotIn('192.0.2.', str(plan))
        child = self.approve(plan, 'second')
        self.assertEqual((child['want'], child['queue_want'], child['advance_from']), (2, 1, root))
        self.assertEqual(self.matches(child['job_id'])['found'], 1)
        self.finish()
        third = self.post('plan', 200, advance_from=child['job_id'])
        self.assertEqual(third['excluded']['previous'], 6)
        self.assertEqual(third['budget_remaining']['requests'], 4)
        self.assertEqual(third['budget_remaining']['bytes'], 820)
        self.assertLess(third['budget_remaining']['seconds'], plan['budget_remaining']['seconds'])
        last = self.approve(third, 'third')['job_id']
        self.finish(1, lifetime=120)
        self.assertEqual([a for rows, _ in self.seen for a in rows], self.addresses[2:11])
        self.assertEqual([options['max_requests'] for _, options in self.seen], [10, 7, 4])
        self.assertEqual([options['want'] for _, options in self.seen], [2, 1, 1])
        self.assertEqual(self.seen[-1][1]['max_bytes'], 820)
        self.assertLess(self.seen[-1][1]['deadline_s'], third['budget_remaining']['seconds'])
        self.assertEqual([item['proxy'] for item in self.matches(last)['items']],
                         [self.addresses[2], self.addresses[8]])
        self.post('plan', 409, advance_from=last)
        self.now += 30
        self.assertEqual([item['proxy'] for item in self.matches(last)['items']], [self.addresses[8]])
        self.assertEqual(self.post('plan', 200, advance_from=last)['queue_want'], 1)

    def test_one_successor_and_replay_survives_restart(self):
        root = self.first()
        plan, competing = [self.post('plan', 200, advance_from=root) for _ in range(2)]
        self.post('run', 400, request_id='direct', advance_from=root)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)
        receipt = self.approve(plan, 'next')
        self.assertEqual(self.approve(plan, 'next'), receipt)
        self.approve(competing, 'different', 409)
        self.post('plan', 409, advance_from=root)
        self.client = apiv1.ApiV1(api.WorkbenchService(self.work.data, clock=lambda: self.now), self.keys)
        self.addCleanup(self.client.service._progress_version.close)
        self.assertEqual(self.approve(plan, 'next')['job_id'], receipt['job_id'])
        self.approve(competing, 'next', 409)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 2)

    def test_scope_and_permissions_include_receipt_replay(self):
        root = self.first()
        self.post('plan', 404, advance_from='job-' + '0'*16)
        self.post('plan', 400, advance_from='invalid')
        self.post('plan', 409, advance_from=root, want=1)
        self.post('plan', 409, advance_from=root, budget=dict(self.body['budget'], max_bytes=1001))
        self.keys.principals['owner'] = replace(self.owner, key_id='different')
        self.post('plan', 409, advance_from=root)
        self.keys.principals['owner'] = self.owner
        plan = self.post('plan', 200, advance_from=root)
        self.approve(plan, 'next')
        for permission in ('jobs.read', 'jobs.submit', 'read.results'):
            self.keys.principals['owner'] = replace(self.owner, permissions=self.owner.permissions - {permission})
            self.approve(plan, 'next', 403)
            self.post('plan', 403, advance_from=root)
        self.keys.principals['owner'] = replace(self.owner, collections=('another',))
        self.post('plan', 404, advance_from=root)
        self.approve(plan, 'next', 404)

    def test_expiry_and_changed_tail_prevent_confirmation(self):
        root = self.first(1)
        plan = self.post('plan', 200, advance_from=root)
        self.now = plan['expires_at']
        self.approve(plan, 'stale', 409)
        retry = self.post('plan', 200, advance_from=root)
        self.assertEqual((retry['carried'], retry['queue_want']), (0, 2))
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (self.addresses[-1],))
        self.conn.commit()
        self.approve(retry, 'tail', 409)
        self.post('plan', 409, advance_from=root)

    def assert_dispatch_refused(self, job):
        def scan(*args, **kwargs):
            self.seen.append('unexpected scan')
            raise AssertionError
        previous = len(self.seen)
        result, = jobrunner.JobRunner(self.work.data, scan=scan).run_pending()
        self.assertEqual((result['job_id'], result['state']), (job, 'failed'))
        self.assertEqual(len(self.seen), previous)

    def test_missing_inherited_cost_cannot_reset_api_budget(self):
        plan = self.post('plan', 200, advance_from=self.first())
        key = self.approve(plan, 'next')['job_id']
        self.store.drop_checkpoint(key, 'execution')
        self.assert_dispatch_refused(key)

    def test_rolled_back_cost_refuses_before_work(self):
        plan = self.post('plan', 200, advance_from=self.first())
        key = self.approve(plan, 'next')['job_id']
        state = self.store.checkpoint(key, 'execution')['state']
        self.store.save_checkpoint(key, 'execution', dict(state, bytes=state['bytes'] - 1), emit=False)
        self.assert_dispatch_refused(key)

    def test_new_restricted_access_stops_pending_successor(self):
        plan = self.post('plan', 200, advance_from=self.first())
        key = self.approve(plan, 'next')['job_id']
        self.conn.execute("""INSERT INTO accesses(id,endpoint_id,mode,access_revision)
                             SELECT 'private',endpoint_id,'none',2 FROM job_item WHERE job_id=? LIMIT 1""", (key,))
        self.conn.commit()
        self.assert_dispatch_refused(key)

    def test_running_exhausted_or_deferred_jobs_never_advance(self):
        root = self.approve(self.post('plan', 200), 'first')['job_id']
        self.post('plan', 409, advance_from=root)
        self.finish()
        state = self.store.checkpoint(root, 'execution')['state']
        for values in (dict(requests=10), dict(bytes=1000), dict(seconds=45), dict(requests=None),
                       dict(stop_reason='RATE_LIMITED'), dict(target_status=503), dict(next_attempt_at=self.now+100)):
            with self.subTest(values=values):
                self.store.save_checkpoint(root, 'execution', dict(state, **values))
                self.post('plan', 409, advance_from=root)
        self.store.save_checkpoint(root, 'execution', state)
        plan = self.post('plan', 200, advance_from=root)
        self.store.save_checkpoint(root, 'execution', dict(state, target_status=429))
        self.approve(plan, 'deferred', 409)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)

    def test_no_remaining_addresses_and_unplanned_jobs_are_refused(self):
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy>?", (self.addresses[4],))
        self.conn.commit()
        self.post('plan', 409, advance_from=self.first())
        direct = self.post('run', 202, request_id='direct')
        self.finish()
        self.post('plan', 409, advance_from=direct['job_id'])
