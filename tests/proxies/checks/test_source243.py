"""Resume an overlapping list with one place left in the collection budget."""
from collections import Counter
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_api_run_overlap as live
from tests.support.workbench_support import add_candidate


class OverlappingFeeds(unittest.TestCase):
    def setUp(self):
        self.case = case = live.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()  # Offline guard, API, real SQLite and mock transports.
        self.plans = [p.SourcePlan('first', live.FAST), p.SourcePlan('second', live.SLOW)]
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=self.plans))

    def pause(self, count):
        case = self.case
        shared = [live.A] + [f'socks4://192.0.2.3:{10000+i}' for i in range(count - 1)]
        case.rows = {live.FAST: shared, live.SLOW: [*shared, live.A, live.B]}
        case.pause_after_commit = True
        case.submit(protocol='http', collect_budget=dict(max_requests=3, max_items=count + 1),
                    budget=dict(max_requests=2))
        paused = case.execute('paused')
        self.assertEqual((paused['checked'], paused['collect']['added']), (1, count))
        self.assertEqual(paused['collect']['budget_remaining']['items'], 1)
        case.pause_after_commit = False

    def resume(self, expected='succeeded'):
        case = self.case
        calls = Counter()
        collect = p.collect

        def trace(sql):
            if sql.startswith('INSERT OR IGNORE INTO membership('):
                calls['membership'] += 1
            elif sql.startswith('INSERT OR IGNORE INTO endpoints('):
                calls['endpoints'] += 1
            elif sql.startswith('SELECT id FROM endpoints WHERE id IN'):
                calls['endpoint_lookups'] += 1

        async def traced(conn, *args, **kwargs):
            conn.set_trace_callback(trace)
            try:
                return await collect(conn, *args, **kwargs)
            finally:
                conn.set_trace_callback(None)

        case.post(case.path + '/resume')
        with patch.object(p, 'collect', traced):
            final = case.execute(expected)
        case.assert_checked(final, live.A, live.B)
        self.assertEqual(case.reads, [live.FAST, live.SLOW, live.SLOW])
        self.assertEqual(final['collect']['requests'], 3)
        size = sum(len(row) + 1 for group in case.rows.values() for row in group)
        self.assertEqual(final['collect']['bytes'], size)
        return final, calls

    def test_reuse_all_prefetched_windows_and_keep_both_source_links(self):
        count = 4096
        self.pause(count)
        final, calls = self.resume()
        self.assertEqual((final['collect']['added'], final['collect']['raw_rows']), (count + 1, 2 * count + 2))
        self.assertEqual((calls['membership'], calls['endpoints']), (1, 1))
        self.assertLessEqual(calls['endpoint_lookups'], 1)
        self.assertEqual(dict(self.case.conn.execute(
            'SELECT source_id, count(*) FROM membership_source WHERE collection_id=? GROUP BY source_id',
            (self.case.group,))), {'first': count, 'second': count + 1})
        self.assertEqual(tuple(self.case.conn.execute(
            "SELECT new_endpoints,duplicate,accepted FROM source_observation WHERE source_id='second'"
        ).fetchone()), (1, 1, count + 1))

    def test_manual_and_other_collection_members_are_distinct_after_pause(self):
        case = self.case
        self.pause(3)
        manual = 'socks4://192.0.2.8:9030'
        endpoint = db.upsert_endpoint(case.conn, manual, country='PL')
        db.add_member(case.conn, case.group, endpoint, origin='manual', now=123)
        other = add_candidate(case.conn, live.B)
        case.rows[live.SLOW].insert(0, manual)
        case.rows[live.SLOW].append(live.C)
        final, calls = self.resume('partial')
        self.assertEqual((calls['membership'], final['collect']['added']), (1, 4))
        self.assertEqual(final['collect']['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertCountEqual(db.endpoint_collections(case.conn, other), [case.group, db.PUBLIC_COLLECTION_ID])
        self.assertFalse(db.endpoint_collections(case.conn, db.endpoint_id(live.C)))
        record = case.conn.execute("""
            SELECT m.origin,m.added_at,e.country,s.source_id FROM membership m
            JOIN endpoints e ON e.id=m.endpoint_id
            JOIN candidates c ON c.endpoint_id=e.id
            JOIN membership_source s USING(collection_id,endpoint_id)
            WHERE m.collection_id=? AND m.endpoint_id=?
        """, (case.group, endpoint)).fetchone()
        self.assertEqual(tuple(record), ('manual', 123, 'PL', 'second'))
        self.assertEqual(case.conn.execute(
            "SELECT new_endpoints FROM source_observation WHERE source_id='second'").fetchone()[0], 0)

    def test_missing_member_must_spend_a_slot_even_after_a_batch_boundary(self):
        case = self.case
        self.pause(7)
        # Replace a previously read member with a new one in the unfinished list.
        old = case.rows[live.FAST][-1]
        self.assertTrue(db.remove_member(case.conn, case.group, db.endpoint_id(old)))
        case.rows[live.SLOW].remove(old)
        case.rows[live.SLOW].append(old)
        with patch.object(p, 'COLLECT_WRITE_BATCH', 3):
            final, calls = self.resume('partial')
        self.assertEqual(calls['membership'], 1)
        self.assertEqual((final['collect']['added'], final['collect']['collection_size']), (8, 7))
        self.assertEqual(final['collect']['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertFalse(db.endpoint_collections(case.conn, db.endpoint_id(old)))
