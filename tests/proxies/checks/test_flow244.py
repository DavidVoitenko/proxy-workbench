"""First visible verdicts and grouped writes through a real offline API run."""
import asyncio
from collections import Counter
import sqlite3
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_api_run_overlap as live


class FirstResults(unittest.TestCase):
    def setUp(self):
        self.case = case = live.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()  # Offline guard, temporary SQLite and a separate reader.
        self.addresses = [f'http://192.0.2.{i}:8080' for i in range(1, 9)]
        self.plans = [p.SourcePlan('first', live.FAST), p.SourcePlan('second', live.SLOW)]
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=self.plans))

    def test_grouped_writes_follow_sqlite_limit_without_losing_links_or_charging_duplicates(self):
        case = self.case
        shared = [live.A] + [f'socks4://192.0.2.100:{i}' for i in range(10000, 11024)]
        case.rows = {live.FAST: shared * 4, live.SLOW: shared * 2 + [live.B, live.C]}
        calls = Counter()
        collect, normalize = p.collect, p.normalize

        def parse(value):
            calls['parse'] += 1
            return normalize(value)

        def trace(sql):
            for table in ('endpoints', 'membership', 'candidates', 'candidate_seen', 'membership_source',
                          'candidate_meta'):
                if sql.startswith('INSERT') and 'INTO ' + table + '(' in sql:
                    calls[table] += 1
                    break

        async def observed(conn, *args, **kwargs):
            old = conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 96)
            conn.set_trace_callback(trace)
            try:
                return await collect(conn, *args, **kwargs)
            finally:
                conn.set_trace_callback(None)
                conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, old)

        case.submit(protocol='http', budget={'max_items': 2, 'max_requests': 2})
        with patch.object(p, 'collect', observed), patch.object(p, 'normalize', parse):
            final = case.execute()
        case.assert_checked(final, live.A, live.B)
        self.assertEqual((final['collect']['added'], final['collect']['raw_rows']), (1027, 6152))
        self.assertEqual(case.reads, [live.FAST, live.SLOW])
        self.assertEqual(calls.pop('parse'), 2052)
        self.assertEqual(len(calls), 6)
        self.assertLessEqual(max(calls.values()), 130)
        self.assertEqual(dict(case.conn.execute(
            'SELECT source_id, count(*) FROM membership_source WHERE collection_id=? GROUP BY source_id',
            (case.group,))), {'first': 1025, 'second': 1027})
        observations = case.conn.execute(
            'SELECT source_id,accepted,duplicate,new_endpoints FROM source_observation ORDER BY source_id')
        self.assertEqual(list(map(tuple, observations)), [('first', 1025, 3075, 1025), ('second', 1027, 1025, 2)])

    def test_first_and_fourth_visible_before_slow_list_or_idle_commit(self):
        case = self.case
        case.rows = {live.FAST: self.addresses * 2, live.SLOW: [live.A, live.B]}
        snapshots = []

        def client(proxy, config):
            async def answer(request):
                case.checks.append(proxy)
                if len(case.checks) in (2, 5):
                    # Let the previous result reach the consumer, without a
                    # wall-clock sleep or a write from the second source.
                    for _ in range(10):
                        await asyncio.sleep(0)
                    reply = live.get(case.api, case.path, key=live.ADMIN.key_id, query='progress=true')
                    detail = reply.json()
                    snapshots.append((detail['progress']['finished'], detail.get('checked'),
                                      case.conn.execute('SELECT count(*) FROM observations').fetchone()[0],
                                      case.slow_released))
                if len(case.checks) == 5:
                    case.first_check.set()
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        case.submit(budget={'max_requests': 8})
        with patch.object(p, 'proxy_client', client), patch.object(p, 'SCAN_IDLE_COMMIT_S', 20):
            final = case.execute()
        case.assert_checked(final, *self.addresses)
        self.assertEqual(snapshots, [(1, 1, 1, False), (4, 4, 4, False)])
        events = case.store.events(case.job)
        self.assertEqual([event.seq for event in events], list(range(1, len(events) + 1)))
        self.assertEqual([(event.item_id, event.type) for event in events if event.type.startswith('item.')],
                         [(db.endpoint_id(proxy), kind) for proxy in case.checks
                          for kind in ('item.observation', 'item.verdict')])

    def test_restart_after_lost_seal_does_not_repeat_either_list_or_early_checks(self):
        case = self.case
        case.rows = {live.FAST: self.addresses * 3, live.SLOW: [*self.addresses, 'http://192.0.2.9:8080']}
        case.submit(budget={'max_requests': 9}, collect_budget={'max_requests': 2, 'max_items': 9})
        case.conn.execute("""CREATE TRIGGER lose_seal BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json,'$.queue_ready')=1
            BEGIN SELECT RAISE(ROLLBACK, 'lost seal'); END""")
        paused = case.execute('paused')
        self.assertEqual((paused['checked'], paused['requests'], paused['collect']['requests']), (9, 9, 2))
        case.conn.execute('DROP TRIGGER lose_seal')
        case.post(case.path + '/resume')
        final = case.execute()
        case.assert_checked(final, *self.addresses, 'http://192.0.2.9:8080')
        self.assertEqual(case.reads, [live.FAST, live.SLOW])
        self.assertEqual((final['pending'], final['collect']['added']), (0, 9))
