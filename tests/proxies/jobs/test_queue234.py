"""Incremental API runs admit late and restored members without a second item list."""
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_api_run_overlap as live, test_run_resume140 as saved
from tests.support.workbench_support import add_candidates


class Incremental(unittest.TestCase):
    interrupted = saved.LastCheckResume.interrupted
    resume = saved.LastCheckResume.resume

    def test_restart_keeps_results_and_admits_missing_members_in_one_step(self):
        case, _ = self.interrupted(check_budget={'max_requests': 2, 'max_items': 2202})
        addresses = [f'http://own{i:05d}.invalid:8080' for i in range(3200)]
        add_candidates(case.conn, reversed(addresses), collection_id=case.group)
        add_candidates(case.conn, ['http://000other.invalid:8080'])
        with patch.object(proxytool, 'collection_queue', side_effect=AssertionError('materialized resumed queue')):
            final = self.resume(case, 'partial')
        self.assertEqual((final['pending'], final['checked'], final['requests']), (2200, 2, 2))
        self.assertEqual([row.item_id for row in case.store.items(case.job)[2:]],
                         [db.endpoint_id(a) for a in addresses[:2200]])

    def test_late_arrivals_after_budget_are_counted_once(self):
        case = live.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        addresses = [f'http://test{i:05d}.invalid:8080' for i in range(2400)]
        case.rows[live.SLOW] = [*reversed(addresses), live.A, addresses[0]]
        case.submit(protocol='http', budget={'max_requests': 1})
        with patch.object(jobs, 'QueueItem', side_effect=AssertionError('materialized later queue')):
            final = case.execute('partial')
        self.assertEqual(case.checks, [live.A])
        self.assertEqual((final['checked'], final['pending'], final['progress']['total']), (1, 2400, 2401))
        self.assertEqual([row.item_id for row in case.store.items(case.job)],
                         [db.endpoint_id(a) for a in [live.A, *addresses]])

    def test_rollback_and_limit_keep_original_queue_and_event_position(self):
        case = live.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        all_rows = [f'{scheme}://own{i}.invalid:1080' for i in range(800)
                    for scheme in ('socks5h', 'http', 'socks5')]
        add_candidates(case.conn, reversed(all_rows), collection_id=case.group)
        case.submit(protocol='socks5', budget={'max_items': 1500})
        case.store.start(case.job)
        initial = proxytool.collection_queue(case.conn, case.group, protocol='socks5', limit=2)
        case.store.append_run_batch(case.job, initial)
        previous = case.store.items(case.job)
        seq = case.store.last_seq(case.job)
        expected = [db.endpoint_id(a) for a in sorted(all_rows) if a.startswith('socks5')][:1500]
        limited = jobs.JobStore(case.conn, max_queue_items=1499)
        with self.assertRaises(jobs.QueueLimit):
            limited.append_run_members(case.job)
        self.assertEqual((case.store.items(case.job), case.store.last_seq(case.job)), (previous, seq))
        case.conn.execute(f"""CREATE TRIGGER interrupt_append BEFORE INSERT ON job_item
            WHEN NEW.item_id='{expected[1401]}'
            BEGIN SELECT RAISE(ROLLBACK, 'interrupted append'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            case.store.append_run_members(case.job)
        self.assertEqual((case.store.items(case.job), case.store.last_seq(case.job)), (previous, seq))
        case.conn.execute('DROP TRIGGER interrupt_append')
        case.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32)
        with patch.object(proxytool, 'CANDIDATE_PAGE', 8):
            self.assertEqual(case.store.append_run_members(case.job), 1498)
        self.assertEqual([i.item_id for i in case.store.items(case.job)], expected)
        self.assertEqual(case.store.last_seq(case.job), seq + 1)
        self.assertEqual(case.store.append_run_members(case.job), 0)
        case.store.append_run_batch(case.job, (), seal=True)
        with self.assertRaises(jobs.StateConflict):
            case.store.append_run_members(case.job)
