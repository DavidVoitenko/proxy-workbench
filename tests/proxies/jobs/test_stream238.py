"""Resume a persisted incremental queue with fewer than 1024 slots."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_api_run_overlap as live, test_run_resume140 as saved
from tests.support.workbench_support import add_candidates


class ShortResume(unittest.TestCase):
    interrupted = saved.LastCheckResume.interrupted
    resume = saved.LastCheckResume.resume

    def test_full_queue_replays_without_reading_membership(self):
        case, _ = self.interrupted(check_budget={'max_requests': 2, 'max_items': 2})
        add_candidates(case.conn, [live.C], collection_id=case.group)
        queries = []
        resume = jobs.JobStore.resume_run_queue

        def trace(store, key):
            store._conn.set_trace_callback(queries.append)
            try:
                return resume(store, key)
            finally:
                store._conn.set_trace_callback(None)

        with patch.object(jobs.JobStore, 'resume_run_queue', trace), \
                patch.object(proxytool, 'collection_queue', side_effect=AssertionError('queue already full')):
            final = self.resume(case, 'succeeded')
        self.assertTrue(queries)
        self.assertFalse(any('membership' in sql.lower() for sql in queries))
        self.assertEqual((final['checked'], final['pending']), (2, 0))

    def test_one_slot_uses_index_after_lost_seal(self):
        case, _ = self.interrupted(check_budget={'max_requests': 2, 'max_items': 3})
        addresses = [f'http://new{i:05}.invalid:80' for i in range(8192)]
        add_candidates(case.conn, reversed(addresses), collection_id=case.group)
        add_candidates(case.conn, ['http://000foreign.invalid:80'])
        ticks = []

        def measure(conn, call):
            ticks.append(0)

            def step():
                ticks[-1] += 10
                return 0

            conn.set_progress_handler(step, 10)
            try:
                return call()
            finally:
                conn.set_progress_handler(None, 0)

        expected = measure(case.conn, lambda: proxytool.collection_queue(
            case.conn, case.group, limit=1, exclude_job_id=case.job))
        resume = jobs.JobStore.resume_run_queue

        def measured(store, key):
            return measure(store._conn, lambda: resume(store, key))

        with patch.object(jobs.JobStore, 'resume_run_queue', measured), \
                patch.object(proxytool, 'collection_queue', side_effect=AssertionError('rebuilt resumed queue')):
            final = self.resume(case, 'partial')
        self.assertEqual((final['checked'], final['pending'], final['requests']), (2, 1, 2))
        self.assertEqual(case.store.items(case.job)[-1].item_id, expected[0].item_id)
        self.assertEqual(expected[0].item_id, db.endpoint_id(addresses[0]))
        baseline, admission = ticks
        self.assertGreater(admission, 0)
        self.assertLess(admission * 10, baseline)

    def test_sparse_socks_alias_fallback_rolls_back_prefix_and_preserves_pending(self):
        case = live.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.submit(protocol='socks5', budget={'max_items': 1024})
        old = 'socks5://000.invalid:80'
        add_candidates(case.conn, [old], collection_id=case.group)
        case.store.start(case.job)
        case.store.seed_run_queue(case.job)
        case.store.pause(case.job)
        outside = [f'socks5://zzz{i:04}.invalid:80' for i in range(2100)]
        add_candidates(case.conn, outside)
        late = ['socks5://001.invalid:80', *[f'socks5h://h{i:04}.invalid:80' for i in range(1050)]]
        add_candidates(case.conn, [*reversed(late), live.A, old], collection_id=case.group)
        case.post(case.path + '/resume')
        case.store.start(case.job)
        before = case.store.items(case.job)
        seq = case.store.last_seq(case.job)
        case.conn.execute(f"""CREATE TRIGGER interrupt_tail BEFORE INSERT ON job_item
            WHEN NEW.item_id='{db.endpoint_id(late[12])}'
            BEGIN SELECT RAISE(ROLLBACK, 'lost tail'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            case.store.resume_run_queue(case.job)
        self.assertEqual((case.store.items(case.job), case.store.last_seq(case.job)), (before, seq))
        case.conn.execute('DROP TRIGGER interrupt_tail')
        with patch.object(jobs, 'QueueItem', side_effect=AssertionError('materialized queue')):
            _, slots = case.store.resume_run_queue(case.job)
        self.assertEqual((slots, case.store.last_seq(case.job)), (0, seq + 1))
        self.assertEqual([i.item_id for i in case.store.items(case.job)],
                         [db.endpoint_id(url) for url in [old, *late[:1023]]])
