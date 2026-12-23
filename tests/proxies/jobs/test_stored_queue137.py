"""Small stored-only checks preserve membership totals without scanning the dominant group."""
from contextlib import closing
import sqlite3
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from tests.proxies.checks import test_api_combined_run as fixture
from tests.support.workbench_support import add_candidates


class StoredQueue(unittest.TestCase):
    def workspace(self):
        case = fixture.CombinedRun()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.sources.side_effect = AssertionError('unexpected source resolution')
        self.addCleanup(case.sources.assert_not_called)
        return case

    def test_short_queue_does_not_visit_every_stored_member(self):
        case = self.workspace()
        addresses = [f'http://item{i:05}.invalid:80' for i in range(2048)]
        add_candidates(case.conn, reversed(addresses), collection_id=case.group)
        case.conn.commit()
        case.submit(no_sources=True, budget={'max_items': 3, 'max_requests': 5})
        prepare = jobrunner.JobRunner._prepare_run
        steps = 0

        def tick():
            nonlocal steps
            steps += 10
            return 0

        def measured(runner, wb, *args, **kwargs):
            wb.conn.set_progress_handler(tick, 10)
            try:
                return prepare(runner, wb, *args, **kwargs)
            finally:
                wb.conn.set_progress_handler(None, 0)

        with patch.object(jobrunner.JobRunner, '_prepare_run', measured):
            report = case.execute('succeeded')
        self.assertGreater(steps, 0)
        self.assertLess(steps, 2000)
        self.assertEqual((report['collect']['collection_before'], report['collect']['collection_size']),
                         (len(addresses), len(addresses)))
        self.assertEqual((report['requests'], report['budget_remaining']['requests']), (3, 2))
        self.assertEqual([item.item_id for item in case.store.items(case.job_id)],
                         [db.endpoint_id(url) for url in addresses[:3]])
        self.assertCountEqual(case.checks, addresses[:3])

    def test_pause_keeps_original_size_and_protocol_prefix_when_members_are_added(self):
        case = self.workspace()
        selected = ['socks5://b.invalid:1080', 'socks5h://c.invalid:1080']
        add_candidates(case.conn, [fixture.A, *reversed(selected), 'socks5h://d.invalid:1080'],
                       collection_id=case.group)
        case.conn.commit()
        case.pause_on = 'check'
        case.submit(no_sources=True, protocol='socks5', budget={'max_items': 2, 'max_requests': 4})
        paused = case.execute('paused')
        self.assertEqual((paused['progress']['total'], paused['collect']['collection_size']), (2, 4))
        add_candidates(case.conn, ['socks5://a.invalid:1080'], collection_id=case.group)
        case.conn.commit()
        case.restart_api()
        self.assertEqual(case.post(case.path + '/resume', 'again').status_code, 200)
        with patch.object(jobrunner, '_stored_collection_size', side_effect=AssertionError('recount')):
            final = case.execute('succeeded')
        self.assertEqual((final['collect']['collection_size'], final['budget_remaining']['requests']), (4, 1))
        self.assertCountEqual(case.checks[1:], selected)

    def test_exact_counts_across_both_index_ranges_and_legacy_null_keys(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            conn.execute('CREATE TABLE membership(collection_id TEXT, endpoint_id TEXT, '
                         'PRIMARY KEY(collection_id, endpoint_id))')
            for left, right, missing in ((0, 0, 0), (1, 32, 0), (33, 2, 0), (0, 33, 0), (1, 2, 1)):
                conn.execute('DELETE FROM membership')
                for group, n in [('a', left), ('middle', 51), ('z', right), (None, missing)]:
                    conn.executemany('INSERT INTO membership VALUES (?,?)', ((group, i) for i in range(n)))
                for group in ('a', 'middle', 'z', 'empty'):
                    expected = conn.execute('SELECT count(*) FROM membership WHERE collection_id=?',
                                            (group,)).fetchone()[0]
                    self.assertEqual(jobrunner._stored_collection_size(conn, group), expected)
