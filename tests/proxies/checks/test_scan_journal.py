"""Offline scan checks for journal writes, cancellation and safe retry."""
import asyncio
import json
import time
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, resume, saved, tracked_job


class ScanJournalTests(unittest.TestCase):
    def assert_events(self, conn, job_id, observations, verdicts):
        events = conn.execute('SELECT seq,type,data_json FROM job_event WHERE job_id=? ORDER BY seq',
                              (job_id,)).fetchall()
        self.assertEqual([row[0] for row in events], list(range(1, len(events) + 1)))
        seen = set()
        for _, name, raw in events:
            if name == 'item.observation':
                data = json.loads(raw)
                seen.add((data['item_id'], data['observation_id']))
            if name == 'item.verdict':
                data = json.loads(raw)
                if data['observation_id']:
                    self.assertIn((data['item_id'], data['observation_id']), seen)
        self.assertEqual(len(seen), observations)
        self.assertEqual(sum(name == 'item.verdict' for _, name, _ in events), verdicts)

    def test_resume_uses_bounded_job_reads_and_commits_the_short_final_batch(self):
        with database(259) as (conn, proxies):
            job = tracked_job(conn, proxies)
            reads = []
            conn.set_trace_callback(lambda sql: reads.append(sql) if 'FROM JOB_ITEM ' in sql.upper() else None)
            try:
                calls, state = resume(conn, **job)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(calls, [])
            self.assertEqual((state['checked'], state['pending']), (259, 0))
            self.assertLessEqual(len(reads), 5)
            self.assert_events(conn, job['job_id'], 0, 259)
            self.assertTrue(all(i.state == 'partial' for i in job['job_store'].items(job['job_id'])))

    def test_one_failed_journal_entry_is_reported_then_recovered_without_rechecking(self):
        with database(133) as (conn, proxies):
            job = tracked_job(conn, proxies)
            target = db.endpoint_id(proxies[57])
            conn.execute(f"""CREATE TRIGGER reject_one BEFORE INSERT ON job_event
                              WHEN NEW.type='item.verdict' AND json_extract(NEW.data_json,'$.item_id')='{target}'
                              BEGIN SELECT RAISE(ABORT, 'fixture rejection'); END""")
            calls, state = resume(conn, recheck=True, **job)
            self.assertEqual(len(calls), len(proxies))
            self.assertEqual((state['state'], state['stop_reason'], state['job_item_failures']),
                             ('partial', 'E_DATA_WRITE', 1))
            self.assert_events(conn, job['job_id'], 132, 132)
            self.assertEqual(job['job_store'].item(job['job_id'], target).state, 'pending')
            prior = conn.execute('SELECT observation_id FROM results WHERE endpoint_id=?', (target,)).fetchone()[0]
            self.assertTrue(prior)
            conn.execute('DROP TRIGGER reject_one')
            calls, state = resume(conn, **job)
            self.assertEqual(calls, [])
            self.assertEqual((state['state'], state['pending']), ('complete', 0))
            recovered = job['job_store'].item(job['job_id'], target)
            self.assertEqual((recovered.state, recovered.observation_id), ('done', prior))
            self.assert_events(conn, job['job_id'], 133, 133)

    def test_cancel_during_next_measurement_flushes_only_completed_items(self):
        async def run(conn, job):
            waiting = asyncio.Event()
            entered = []

            async def probe(proxy, config, limiter):
                entered.append(proxy)
                if len(entered) == 2:
                    waiting.set()
                    await asyncio.Future()
                return saved(proxy, time.time())

            task = asyncio.create_task(proxytool.scan(conn, CONFIG, profile_id=PROFILE, probe=probe,
                                                       workers=1, rate=0, progress=False, recheck=True, **job))
            await waiting.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            return entered

        with database(6) as (conn, proxies):
            job = tracked_job(conn, proxies)
            entered = asyncio.run(asyncio.wait_for(run(conn, job), timeout=5))
            self.assertFalse(conn.in_transaction)
            items = job['job_store'].items(job['job_id'])
            self.assertEqual([i.endpoint_id for i in items if i.state == 'done'], [db.endpoint_id(entered[0])])
            self.assertEqual(sum(i.state == 'pending' for i in items), 5)
            self.assert_events(conn, job['job_id'], 1, 1)

    def test_every_commit_includes_the_job_items_for_new_results(self):
        with database(1003) as (conn, proxies):
            job = tracked_job(conn, proxies)
            commits = []

            def trace(statement):
                if statement.strip().upper() == 'COMMIT':
                    commits.append(tuple(conn.execute(
                        "SELECT COUNT(*), SUM(j.state='done' AND j.observation_id=r.observation_id) "
                        "FROM results r JOIN job_item j ON j.job_id=r.job_id AND j.endpoint_id=r.endpoint_id "
                        "WHERE j.job_id=?", (job['job_id'],)).fetchone()))

            conn.set_trace_callback(trace)
            try:
                calls, state = resume(conn, recheck=True, **job)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(len(calls), 1003)
            self.assertEqual(state['state'], 'complete')
            self.assertIn((1000, 1000), commits)
            self.assertIn((1003, 1003), commits)
            self.assertTrue(all(n == done for n, done in commits if n))
            self.assert_events(conn, job['job_id'], 1003, 1003)

    def test_tracked_failure_is_not_counted_as_a_successful_measurement(self):
        with database(3) as (conn, proxies):
            job = tracked_job(conn, proxies)
            state = {}

            async def fail(proxy, config, limiter):
                return proxytool.unreachable_result(proxy)

            asyncio.run(proxytool.scan(conn, CONFIG, profile_id=PROFILE, probe=fail, workers=1, rate=0,
                                       progress=False, recheck=True, run_state=state, **job))
            self.assertEqual((state['checked'], state['passed']), (3, 0))
            items = job['job_store'].items(job['job_id'])
            self.assertEqual({i.state for i in items}, {'unreachable'})
            self.assertTrue(all(i.observation_id for i in items))
            self.assert_events(conn, job['job_id'], 3, 3)
