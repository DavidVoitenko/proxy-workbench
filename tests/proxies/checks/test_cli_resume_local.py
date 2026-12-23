"""CLI run recovery with local inputs, under the offline CLI fixture."""
import asyncio
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_cli_resume_collection as fixture


A, B, C = fixture.A, fixture.B, fixture.C


class LocalResume(unittest.TestCase):
    def setUp(self):
        self.case = fixture.ResumeCollection()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.path = self.case.home / 'private-list.txt'
        self.options = ('--allow-private-endpoints', '--input', str(self.path))
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=[]))

    def saved(self):
        return json.loads(self.case.conn.execute(
            "SELECT state_json FROM checkpoint WHERE name='collection'").fetchone()[0])

    def report(self):
        return json.loads((self.case.home / 'sources-report.json').read_bytes())

    def reuse(self, *mode):
        data = ('\ufeff# закрыто\r\n' + A + ' # note\r' + B + '\n' + A + '\n').encode()
        self.path.write_bytes(data)
        options = (*self.options, *mode, '--collect-max-items', '3', '--collect-max-bytes', str(len(data)))
        self.case.cli(*options, interrupt=B)
        self.assertEqual(self.case.hits, [A, B])
        with patch.object(p, '_local_address', wraps=p._local_address) as parse, \
                patch.object(p, '_write_local_candidates', wraps=p._write_local_candidates) as write:
            self.case.cli(*options, interrupt=B)
            result = self.case.cli(*options)
            parse.assert_not_called()
            write.assert_not_called()
        self.assertEqual(self.case.hits, [B])
        self.assertEqual((result['checked'], result['pending']), (2, 0))
        state = self.saved()
        self.assertEqual((state['bytes'], state['raw_rows'], state['added']), (len(data), 3, 2))
        self.assertEqual(state.get('sources_reused', 0), 0)
        self.assertNotIn('закрыто', json.dumps(state, ensure_ascii=False))
        report = self.report()
        self.assertTrue(report['sources'][0]['resumed'])
        self.assertFalse(report['budget_exhausted'])
        # Successful completion retires the CLI cursor.
        self.case.cli(*options)
        self.assertEqual(self.report()['budget']['bytes'], len(data))

    def test_exact_byte_budget_across_two_stops(self):
        self.reuse()

    def test_exact_byte_budget_across_two_overlapping_stops(self):
        self.reuse('--check-as-collected')

    def test_same_size_and_mtime_still_require_a_matching_digest(self):
        size = self.path.write_bytes((A + '\n' + B + '\n').encode())
        stamp = self.path.stat().st_mtime_ns
        self.case.cli(*self.options, interrupt=B)
        self.path.write_bytes((A + '\n' + C + '\n').encode())
        os.utime(self.path, ns=(stamp, stamp))
        result = self.case.cli(*self.options)
        self.assertCountEqual(self.case.hits, [B, C])
        self.assertEqual((result['checked'], self.saved()['bytes']), (3, 2 * size))

    def rollback(self, *mode):
        first = self.path.write_bytes((A + '\n' + B + '\n').encode())
        path = self.case.home / 'other.txt'
        second = path.write_bytes((C + '\n').encode())
        limit = first + 2 * second
        options = (*self.options, *mode, '--input', str(path), '--collect-max-bytes', str(limit),
                   '--collect-max-items', '3')
        self.case.conn.execute("""
            CREATE TRIGGER lose_second BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND (SELECT count(*) FROM membership)=3
            BEGIN SELECT RAISE(ABORT, 'lose second'); END
        """)
        self.case.cli(*options, expected=2)
        self.case.conn.execute('DROP TRIGGER lose_second')
        saved = self.saved()
        self.assertEqual((saved['added'], saved['bytes']), (2, first + second))
        result = self.case.cli(*options)
        self.assertEqual((result['checked'], result['pending']), (3, 0))
        self.assertCountEqual([r[0] for r in self.case.conn.execute('SELECT proxy FROM results')], [A, B, C])
        self.assertFalse(self.report()['budget_exhausted'])
        self.assertEqual((self.saved()['bytes'], self.saved()['added']), (limit, 3))

    def test_retry_rolled_back_input_only(self):
        self.rollback()

    def test_retry_rolled_back_input_only_during_overlap(self):
        self.rollback('--check-as-collected')

    def test_byte_limited_prefix_never_marks_a_file_complete(self):
        size = self.path.write_bytes((A + '\n' + B + '\n').encode())
        options = (*self.options, '--collect-max-bytes', str(size - 1))
        self.case.cli(*options, interrupt=A)
        self.assertFalse(self.saved().get('completed_inputs'))
        self.case.cli(*options)
        self.assertTrue(self.report()['budget_exhausted'])
        self.assertEqual(self.case.hits, [A])

    def test_completed_file_preserves_remaining_budget_for_unfinished_feed(self):
        size = self.path.write_bytes((C + '\n').encode())
        limit = size + len(A) + len(B) + 2
        options = (*self.options, '--collect-max-bytes', str(limit), '--check-as-collected')
        with patch.object(p, 'resolve_collect_sources', self.case.sources):
            self.case.cli(*options, interrupt='collect')
            result = self.case.cli(*options)
        self.assertEqual(self.case.feeds, [fixture.SLOW])
        self.assertEqual(result['checked'], 3)
        state = self.saved()
        self.assertEqual((state['bytes'], state['sources_reused'], state['sources_total']), (limit, 1, 2))

    def test_changed_rules_recheck_the_file(self):
        self.path.write_bytes((A + '\n' + B + '\n').encode())
        cursor = {}

        def collect(denylist):
            return asyncio.run(p.collect(self.case.conn, [], [self.path], allow_private_endpoints=True,
                                         denylist=denylist, _completed_inputs=cursor))

        first = collect(p.Denylist(proxies=[B]))
        self.assertEqual((first['blocked'], first['budget']['items']), (1, 1))
        second = collect(p.Denylist.empty())
        self.assertEqual((second['raw_rows'], second['budget']['items']), (2, 1))

    def test_cancel_after_a_committed_prefix_retries_the_unread_tail(self):
        self.path.write_bytes(((A + '\n') * 1024 + B + '\n').encode())
        cursor = {}

        def collect():
            return p.collect(self.case.conn, [], [self.path], allow_private_endpoints=True,
                             _completed_inputs=cursor)

        async def stop():
            task = asyncio.create_task(collect())
            await asyncio.sleep(0)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        with patch.object(p, 'COLLECT_WRITE_BATCH', 1024):
            asyncio.run(stop())
        self.assertFalse(cursor)
        self.assertEqual(self.case.conn.execute('SELECT count(*) FROM membership').fetchone()[0], 1)
        self.assertEqual(asyncio.run(collect())['budget']['items'], 1)
