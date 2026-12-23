"""First HTTP cursor reads after commits to a sparse run journal."""
import unittest

from proxy_workbench.base.storage import db
from tests.proxies.jobs import test_reads244 as fixture


class SparseResults(unittest.TestCase):
    count = 35
    setUp = fixture.CursorReads.setUp
    append = fixture.CursorReads.append
    gap = fixture.CursorReads.gap
    page = fixture.CursorReads.page
    frames = fixture.CursorReads.frames

    def test_each_commit_keeps_live_results_in_event_order_across_gaps(self):
        for _ in range(3):
            self.gap(128)
            self.assertEqual(self.page(cursor=self.cursor), '')
        self.append(self.ends[2:3], measured=True)
        self.gap(192)
        self.append(self.ends[1:2], measured=True)

        # State is determined by the queue. A repeated item in a legacy
        # event may have no observation ID or a different recorded state.
        self.store.emit(self.job, 'item.verdict', item_id=self.ends[2],
                        data={'state': 'partial', 'observation_id': None, 'verdict': {'reused': True}})
        self.conn.execute("UPDATE job_item SET state='unreachable' WHERE job_id=? AND item_id=?",
                          (self.job, self.ends[2]))
        self.conn.commit()
        expected = self.page(cursor=self.cursor, limit='3&history=true')
        rows = self.frames(cursor=self.cursor, limit=2)
        self.assertEqual([row['data']['proxy'] for _, row in rows], [self.addresses[2], self.addresses[1]])
        self.assertEqual(rows[0][1]['data']['state'], 'unreachable')
        last, = self.frames(cursor=rows[-1][0], limit=1)
        self.assertEqual(last[1]['item_id'], self.ends[2])
        self.assertGreater(last[1]['seq'], rows[-1][1]['seq'])

        self.conn.execute('DELETE FROM membership WHERE collection_id=? AND endpoint_id=?',
                          (db.PUBLIC_COLLECTION_ID, self.ends[2]))
        self.conn.commit()
        only, = self.frames(cursor=self.cursor, limit=3)
        self.assertEqual(only, rows[1])
        db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, self.ends[2])
        self.conn.commit()
        self.assertEqual(self.page(cursor=self.cursor, limit='3&history=true'), expected)
        self.conn.execute('DROP INDEX job_item_state')
        self.conn.commit()
        self.assertEqual(self.page(cursor=self.cursor, limit='3&history=true'), expected)

    def test_candidate_threshold_never_truncates_a_page(self):
        self.gap(256)
        sql = []
        reader = self.service._idle_stream_reader[1]
        reader.set_trace_callback(sql.append)
        self.addCleanup(reader.set_trace_callback, None)
        for start, end in ((1, 32), (32, 33), (33, 35)):
            self.append(self.ends[start:end], measured=True)
            sql.clear()
            rows = self.frames(cursor=self.cursor, limit=40)
            # Only a small candidate set should be built before looking
            # up each item. A dense page keeps its ordinary ordered scan.
            query = next(q for q in sql if 'item.verdict' in q)
            plan = self.conn.execute('EXPLAIN QUERY PLAN ' + query)
            self.assertEqual(any('job_item_state' in step[3] for step in plan), end <= 32)
            self.assertEqual([row['item_id'] for _, row in rows], self.ends[1:end])
            self.assertEqual(self.page(cursor=rows[-1][0]), '')
