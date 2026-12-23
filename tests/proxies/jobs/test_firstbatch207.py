"""Initial, bounded and interrupted streams through the local API and journal."""
import asyncio
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_api_run_overlap as fixture
from tests.support.workbench_support import add_candidate, add_candidates


class FirstBatch(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.addresses = [f'http://item{i:05}.invalid:8080' for i in range(2400)]
        case.rows[fixture.FAST] = [*reversed(self.addresses), *self.addresses[:4],
                                  'socks5://other.invalid:1080']
        case.stall = True
        add_candidate(case.conn, 'http://0000outside.invalid:80')
        case.conn.commit()

    def test_api_protocol_cap_first_result_without_copying_the_queue(self):
        case = self.case
        case.submit(protocol='http', want=1, budget={'max_items': 2170, 'max_requests': 3})
        with patch.object(jobs, 'QueueItem', side_effect=AssertionError('unexpected materialization')):
            final = case.execute('partial')
        self.assertEqual((final['found'], final['checked'], final['pending']), (1, 1, 2169))
        self.assertEqual([row.item_id for row in case.store.items(case.job)],
                         [db.endpoint_id(url) for url in self.addresses[:2170]])

    def test_second_chunk_rollback_reuses_committed_source_on_resume(self):
        case = self.case
        case.submit(protocol='http', want=1, budget={'max_requests': 4})
        case.conn.execute(f"""CREATE TRIGGER lose_seed BEFORE INSERT ON job_item
            WHEN NEW.item_id='{db.endpoint_id(self.addresses[2150])}'
            BEGIN SELECT RAISE(ROLLBACK, 'lost second chunk'); END""")
        paused = case.execute('paused')
        self.assertEqual((paused['progress']['total'], case.checks), (0, []))
        self.assertEqual(paused['collect']['added'], 2401)
        case.conn.execute('DROP TRIGGER lose_seed')
        case.first_check, case.slow_open = asyncio.Event(), asyncio.Event()
        case.post(case.path + '/resume')
        final = case.execute('partial')
        self.assertEqual(case.reads.count(fixture.FAST), 1)
        self.assertEqual((final['progress']['total'], final['checked']), (2400, 1))

    def test_aliases_low_sql_limit_and_atomic_overflow(self):
        case = self.case
        addresses = [f'{scheme}://test{i}.invalid:1080' for i in range(60)
                     for scheme in ('socks5h', 'http', 'socks5')]
        add_candidates(case.conn, reversed(addresses), collection_id=case.group)
        case.submit(protocol='socks5', budget={'max_items': 1050})
        case.store.start(case.job)
        expected = [db.endpoint_id(a) for a in sorted(addresses) if a.startswith('socks5')]
        seq = case.store.last_seq(case.job)
        case.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 37)
        bounded = jobs.JobStore(case.conn, max_queue_items=101)
        with self.assertRaises(jobs.QueueLimit):
            bounded.seed_run_queue(case.job)
        self.assertEqual(case.store.items(case.job), [])
        self.assertEqual(case.store.last_seq(case.job), seq)
        self.assertEqual(case.store.seed_run_queue(case.job), len(expected))
        self.assertEqual([i.item_id for i in case.store.items(case.job)], expected)
        with self.assertRaises(jobs.StateConflict):
            case.store.seed_run_queue(case.job)

    def test_large_cap_is_shared_with_late_sources(self):
        case = self.case
        case.stall = False
        case.rows[fixture.FAST] = [fixture.A]
        case.rows[fixture.SLOW] = [fixture.A, *self.addresses, fixture.B]
        case.submit(protocol='http', budget={'max_items': 1024, 'max_requests': 2})
        final = case.execute('partial')
        self.assertEqual((final['progress']['total'], final['pending'], final['checked']), (1024, 1022, 2))
        expected = [fixture.A, fixture.B, *self.addresses[:1022]]
        self.assertEqual([i.item_id for i in case.store.items(case.job)], [db.endpoint_id(x) for x in expected])

    def test_initial_full_scan_all_protocols(self):
        case = self.case
        case.stall = False
        case.rows[fixture.FAST] = [fixture.A, fixture.B]
        case.rows[fixture.SLOW] = [fixture.C]
        case.submit()
        with patch.object(proxytool, 'collection_queue', side_effect=AssertionError('full list rebuilt')):
            final = case.execute()
        case.assert_checked(final, fixture.A, fixture.B, fixture.C)
