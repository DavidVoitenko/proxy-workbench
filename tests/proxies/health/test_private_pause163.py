"""Private search holds the original approved queue through a service interruption."""
import asyncio
from contextlib import nullcontext
import sqlite3
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.sources import collection_find
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.health import outage_retry
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api import test_outage323 as check
from tests.proxies.checks import test_stored_pause161 as stored
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.support.workbench_support import add_candidate, add_candidates


class SearchInterruption(unittest.TestCase):
    client = check.Recovery.client
    segment = check.Recovery.segment
    review = check.Recovery.review
    send = stored.StoredInterruption.send
    recovery = stored.StoredInterruption.recovery

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        check.Recovery.setUp(self)
        self.app.collection_write = lambda: nullcontext(self.conn)
        self.enterContext(patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError))
        self.enterContext(patch('proxy_workbench.proxies.checks.run.random.shuffle'))

    def start(self, *, workers=1, protect=True, cap=32, items=5, want=3, **kwargs):
        outage_retry.handler(self.app, dict(action='protection', enabled=protect))
        body = dict(profile_id='fixture', profile_revision=1, collection_id=self.group, workers=workers,
                    rate=100, max_seconds=15, private_find=True, no_sources=True, want=want,
                    budget=dict(max_items=items, max_requests=cap, max_bytes=32768), **kwargs)
        self.job = self.send('checks/run', body, 'private-' + str(len(self.store.jobs())), 202)['job_id']
        return self.job

    def matches(self):
        result = get(self.api, '/v1/jobs/' + self.job, key=ADMIN.key_id, query='matches=true&progress=true')
        self.assertEqual(result.status_code, 200, result.json())
        return result.json()['matches']

    def test_resume_via_api_stops_at_goal_and_charges_the_original_queue(self):
        key = self.start()
        self.assertEqual(self.recovery()['status'], 'not_recorded')
        before = self.store.checkpoint(key, 'collection')['state']
        first = self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
        self.assertEqual((first['checked'], first['requests'], first['pending']), (1, 8, 4))
        self.assertEqual(self.matches()['found'], 1)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
        add_candidate(self.conn, 'http://192.0.2.10:8080', collection_id=self.group, origin='manual')
        self.conn.commit()
        outage_retry.handler(self.app, dict(action='protection', enabled=False))
        time.sleep(.025)
        report = self.recovery()
        self.assertEqual((report['status'], report['finished'], report['total']), ('eligible', 1, 5))
        self.assertAlmostEqual(report['remaining']['seconds'], 15 - first['seconds'] - before['seconds'])
        self.send(f'jobs/{key}/resume', {}, 'proceed')
        done = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual((done['checked'], done['pending'], done['requests'], done['found']), (3, 2, 12, 3))
        self.assertEqual(done['stop_reason'], 'want_reached')
        self.assertCountEqual(self.calls, [(i, s) for i in (1, 2) for s in (1, 2)])
        self.assertEqual(self.matches()['missing'], 0)
        self.assertEqual(self.store.checkpoint(key, 'collection')['state'], before)
        self.assertEqual(self.recovery()['status'], 'history')
        self.assertEqual(self.recovery()['remaining']['requests'], 20)
        self.assertEqual(self.recovery()['remaining']['bytes'], 32768 - first['bytes'] - 8)
        self.assertAlmostEqual(self.recovery()['remaining']['seconds'], 15 - before['seconds'] - done['seconds'])
        self.assertGreater(done['seconds'], first['seconds'])
        self.assertEqual(self.review()['windows'][-1]['reason'], 'complete')
        self.assertEqual(len(self.review()['windows']), 2)
        self.send(f'jobs/{key}/retry', {}, 'clone', 409)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_desktop_start_resume_and_results_keep_boundaries(self):
        outage_retry.handler(self.app, dict(action='protection', enabled=True))
        result = collection_find.handler(self.app, dict(action='start', collection_id=self.group,
            profile_id='fixture', profile_revision=1, workers=1, rate=100, want=2, max_items=4, confirm=True))
        self.assertTrue(result['ok'], result)
        self.job = result['job_id']
        self.segment(lambda i, s: 503, 'paused')
        paused = collection_find.handler(self.app, dict(action='result', job_id=self.job))
        self.assertEqual((paused['checked'], paused['pending'], paused['can_advance']), (0, 4, False))
        time.sleep(.025)
        response = collection_find.handler(self.app, dict(action='resume', job_id=self.job, confirm=True,
                                                         last_seq=paused['last_seq']))
        self.assertTrue(response['ok'], response)
        self.segment(lambda i, s: 200, 'partial')
        final = collection_find.handler(self.app, dict(action='result', job_id=self.job))
        self.assertEqual((final['found'], final['pending'], final['requests']), (2, 2, 10))
        self.assertFalse(final['can_advance'])

    def test_confirmed_successor_keeps_prior_cost_and_reduced_goal(self):
        outage_retry.handler(self.app, dict(action='protection', enabled=True))
        body = dict(profile_id='fixture', profile_revision=1, collection_id=self.group, workers=1, rate=100,
                    private_find=True, no_sources=True, want=2,
                    budget=dict(max_items=3, max_requests=18, max_bytes=32768, max_seconds=15))

        def approve(key):
            preview = self.send('checks/plan', body, 'preview-' + key)
            self.job = self.send('checks/run', dict(body, confirm_plan=True, plan_id=preview['plan_id']),
                                 key, 202)['job_id']
            return self.job

        first = approve('first')
        root = self.segment(lambda i, s: 200 if not i else 400, 'succeeded')
        self.assertEqual(root['found'], 1)
        body['advance_from'] = first
        key = approve('second')
        state = self.segment(lambda i, s: 503, 'paused')
        self.assertEqual(state['interruption']['goal'], 1)
        self.assertEqual(state['requests'], root['requests'] + len(self.calls))
        self.assertEqual(self.matches()['found'], 1)
        self.send('checks/plan', dict(body, advance_from=key), 'skip-ahead', 409)
        time.sleep(.025)
        self.send(f'jobs/{key}/resume', {}, 'proceed')
        done = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual((done['pending'], done['requests']), (2, state['requests'] + 2))
        self.assertEqual(self.matches()['found'], 2)
        self.assertEqual(self.recovery()['remaining']['requests'], 18 - done['requests'])
        self.assertEqual(len(self.store.jobs()), 2)

    def test_lost_execution_does_not_restore_allowance(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        self.conn.execute("DELETE FROM checkpoint WHERE name='execution' AND job_id=?", (key,))
        self.conn.commit()
        self.assertEqual(self.recovery()['status'], 'changed')
        self.send(f'jobs/{key}/resume', {}, 'missing')
        self.calls.clear()
        result, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(result['state'], 'paused')
        self.assertEqual(self.calls, [])

    def test_429_cannot_be_retried_or_cloned(self):
        key = self.start()
        self.segment(lambda i, s: 429, 'partial')
        self.assertEqual(self.calls, [(0, 1)])
        self.assertEqual(self.recovery()['status'], 'rate')
        self.send(f'jobs/{key}/retry', {}, 'renew', 409)
        self.send(f'jobs/{key}/resume', {}, 'resume', 409)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_longer_simultaneous_service_delay_cannot_hide_a_429(self):
        released = asyncio.Event()

        async def late_503():
            await asyncio.wait_for(released.wait(), 2)
            return httpx.Response(503, headers={'Retry-After': '60'})

        def replies(i, s):
            if not i:
                return late_503
            released.set()
            return 429

        key = self.start(workers=2)
        final = self.segment(replies, 'partial')
        self.assertEqual(final['target_status'], 503)
        self.assertEqual(final['checked'], 0)
        self.assertEqual(self.recovery()['status'], 'rate')
        with patch.object(time, 'time', return_value=final['next_attempt_at'] + 10):
            self.send(f'jobs/{key}/retry', {}, 'clone', 409)
            self.assertEqual(self.recovery()['status'], 'rate')
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))

    def test_protection_uses_actual_size_and_never_extends_a_large_search(self):
        add_candidates(self.conn, (f'http://198.51.100.1:{port}' for port in range(10000, 10495)),
                       collection_id=self.group, origin='import')
        self.conn.commit()
        self.start(items=5000)
        self.segment(lambda i, s: 503 if s == 1 else 200, 'partial')
        self.assertEqual(self.recovery(), {'status': 'not_recorded'})
        self.start(items=500)
        self.segment(lambda i, s: 503 if s == 1 else 200, 'paused')
        self.assertEqual(self.recovery()['total'], 500)

    def test_submission_excludes_non_owned_and_restricted_members(self):
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (self.keys[0],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (self.keys[1],))
        self.conn.executemany("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')",
                              ((a,) for a in self.proxies))
        self.conn.commit()
        key = self.start(countries='NL', protocol='http')
        first = self.segment(lambda i, s: 503, 'paused')
        self.assertEqual(first['pending'], 4)
        self.assertEqual({i for i, s in self.calls}, {2, 3, 4})
        self.conn.execute("UPDATE candidate_meta SET country='DE' WHERE proxy=?", (self.proxies[5],))
        self.conn.commit()
        self.send(f'jobs/{key}/resume', {}, 'changed-country')
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), first)
        self.assertFalse(self.calls)

    def test_opt_out_keeps_the_existing_service_stop(self):
        self.start(protect=False)
        saved = self.segment(lambda i, s: 503 if s == 1 else 200, 'partial')
        self.assertNotIn('interruption', saved)
        self.assertEqual(saved['stop_reason'], 'TARGET_UNAVAILABLE')

    def test_reused_result_counts_once_and_expiry_never_rechecks_it(self):
        self.start(want=1)
        self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(self.calls, [(0, 1), (0, 2)])
        key = self.start()
        first = self.segment(lambda i, s: 200 if i == 1 else 503, 'paused')
        self.assertEqual((first['checked'], first['found'], first['requests']), (2, 2, 8))
        self.assertEqual(self.matches()['reused'], 1)
        expiry = self.conn.execute('SELECT valid_until FROM results WHERE proxy=?', (self.proxies[0],)).fetchone()[0]
        with patch.object(time, 'time', return_value=expiry + 10):
            self.store.resume(key, expected_seq=self.review()['resume_seq'])
            final = self.segment(lambda i, s: 200, 'succeeded')
        self.assertEqual((final['checked'], final['found'], final['requests']), (5, 3, 14))
        self.assertCountEqual(self.calls, [(i, s) for i in (2, 3, 4) for s in (1, 2)])

    def test_limited_requests_at_second_interruption_are_not_reissued(self):
        key = self.start(cap=12)
        self.segment(lambda i, s: 503, 'paused')
        time.sleep(.025)
        self.store.resume(key, expected_seq=self.review()['resume_seq'])
        final = self.segment(lambda i, s: 504, 'partial')
        self.assertEqual((final['requests'], final['checked'], final['pending']), (12, 0, 5))
        self.assertEqual(self.recovery()['status'], 'spent')
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM results')))

    def test_cost_or_delay_rollback_cannot_release_an_interrupted_queue(self):
        key = self.start()
        first = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        saved = dict(first, next_attempt_at=None, requests=0,
                     budget_remaining=dict(first['budget_remaining'], requests=32))
        self.store.save_checkpoint(key, 'execution', saved)
        time.sleep(.025)
        self.assertEqual(self.recovery(), {'status': 'changed'})
        self.send(f'jobs/{key}/resume', {}, 'proceed')
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), saved)
        self.assertFalse(self.calls)

    def test_membership_access_and_network_change_block_dispatch(self):
        key = self.start()
        saved = self.segment(lambda i, s: 503, 'paused')
        time.sleep(.025)
        for update in ("UPDATE membership SET origin='public'",
                       "INSERT INTO accesses(id,endpoint_id,mode,access_revision) "
                       "SELECT 'x',endpoint_id,'none',2 FROM job_item LIMIT 1",
                       "UPDATE profiles SET config=json_set(config,'$.request_profile_digest','other')",
                       "UPDATE job SET scope_json=json_set(scope_json,'$.budgets.max_items',6)",
                       "UPDATE job SET scope_json=json_set(scope_json,'$.filters.no_sources',0)"):
            with self.subTest(sql=update):
                self.conn.execute('BEGIN')
                self.conn.execute(update)
                self.assertFalse(outage_retry.resume_ready(
                    proxytool.Workbench(self.home, conn=self.conn), self.store.job(key), saved))
                self.conn.rollback()
        self.conn.execute("UPDATE job SET scope_json=json_set(scope_json,'$.filters.no_sources',0)")
        self.conn.commit()
        self.assertEqual(self.recovery(), {'status': 'changed'})
        self.send(f'jobs/{key}/resume', {}, 'proceed')
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), saved)
        self.assertFalse(self.calls)

    def interrupted_commit(self, field, answer):
        save = jobs.JobStore.save_checkpoint
        failures = []

        def lose(store, job, name, state, **kwargs):
            if name == 'execution' and not failures and state.get(field):
                failures.append(True)
                raise sqlite3.OperationalError('uncommitted')
            return save(store, job, name, state, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', lose):
            result = self.segment(answer, 'paused')
        self.assertTrue(failures)
        return result

    def test_uncommitted_resumed_result_cannot_reset_transport_costs(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        time.sleep(.025)
        self.store.resume(key, expected_seq=self.review()['resume_seq'])
        result = self.interrupted_commit('checked', lambda i, s: 200)
        self.assertEqual(result['requests'], 6 + len(self.calls))
        self.assertEqual(self.store.unfinished(key), 5)
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))
        self.assertEqual(self.recovery(), {'status': 'changed'})
        self.store.resume(key)
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), result)
        self.assertFalse(self.calls)

    def test_first_failed_commit_keeps_rate_limit_binding(self):
        key = self.start()
        saved = self.interrupted_commit('interruption', lambda i, s: httpx.Response(429, headers={'Retry-After': '60'}))
        self.assertEqual(saved['requests'], 1)
        with patch.object(time, 'time', return_value=saved['next_attempt_at'] + 1):
            self.assertEqual(self.recovery(), {'status': 'changed'})
            self.send(f'jobs/{key}/retry', {}, 'copy', 409)
            self.send(f'jobs/{key}/resume', {}, 'resume')
            self.assertEqual(self.segment(lambda i, s: 200, 'paused'), saved)
            self.assertFalse(self.calls)

    test_held_delay = check.Recovery.test_retry_after_is_checked_again_during_dispatch_and_429_is_not_resumed
    test_returned_member = check.Recovery.test_removed_and_readded_member_cannot_resume
    test_changed_profile = check.Recovery.test_changed_profile_while_paused_is_not_dispatched
