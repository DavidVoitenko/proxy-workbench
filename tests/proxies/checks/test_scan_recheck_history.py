"""A short recheck can start without reading the whole collection's history."""
import asyncio
import json
import socket
import sqlite3
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, resume, saved, tracked_job
from tests.support.workbench_support import store_result


class RecheckHistoryTests(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)

    def recheck(self, conn, **options):
        decoded = []
        loads = json.loads

        def observe(raw, *args, **kwargs):
            row = loads(raw, *args, **kwargs)
            # The fixture has seven past checks. Ignore job metadata and the
            # newly written observations, including the one used on resume.
            if isinstance(row, dict) and 'proxy' in row and row.get('history', {}).get('checks') == 7:
                decoded.append(row['proxy'])
            return row

        # resume uses scan with one worker and a successful one-request probe.
        with patch.object(p.json, 'loads', observe):
            calls, state = resume(conn, recheck=True, **options)
        return calls, state, decoded

    def test_one_match_or_one_request_only_decodes_the_replaced_history(self):
        for options, reason in (({'want': 1}, 'want_reached'), ({'max_requests': 1}, 'E_LIMIT_BUDGET')):
            with self.subTest(**options), database(160) as (conn, proxies):
                job = tracked_job(conn, proxies) if 'want' in options else {}
                before = dict(conn.execute('SELECT proxy,payload FROM results'))
                calls, state, decoded = self.recheck(conn, **options, **job)
                self.assertEqual((len(calls), state['requests'], state['stop_reason']), (1, 1, reason))
                self.assertEqual((state['checked'], state['passed'], state['pending']), (1, 1, 159))
                proxy, = calls
                after = dict(conn.execute('SELECT proxy,payload FROM results'))
                original = json.loads(before.pop(proxy))
                changed = json.loads(after.pop(proxy))
                self.assertEqual(after, before)
                self.assertEqual(changed['history'], dict(checks=8, passes=6,
                                                          first_checked=original['history']['first_checked'],
                                                          last_ok=changed['checked_at']))
                self.assertEqual(len(changed['samples']), 1)
                self.assertEqual(len(decoded), 1)
                self.assertEqual(decoded, calls)

    def test_resumed_goal_uses_its_observation_without_decoding_pending_histories(self):
        with database(160) as (conn, proxies):
            job = tracked_job(conn, proxies)
            store, job_id = job['job_store'], job['job_id']
            first, _ = resume(conn, recheck=True, want=1, **job)
            done, = first
            item = store.item(job_id, db.endpoint_id(done))
            self.assertIsNotNone(item.observation_id)
            store.pause(job_id)
            # The current row is mutable. Only this job's own observation proves success.
            conn.execute('DELETE FROM results WHERE proxy=?', (done,))
            conn.commit()
            store.resume(job_id)
            store.start(job_id)
            calls, state, decoded = self.recheck(conn, want=1, **job)
            self.assertEqual((calls, state['requests'], state['found']), ([], 0, 1))
            self.assertEqual((state['stop_reason'], state['checked'], state['pending']), ('want_reached', 1, 159))
            self.assertEqual(store.item(job_id, item.item_id), item)
            self.assertEqual(store.progress(job_id).finished, 1)
            self.assertEqual(len(decoded), 0)

    def test_newer_foreign_access_and_network_never_supply_the_history(self):
        with database(160) as (conn, proxies):
            first, second = sorted(proxies)[:2]
            now = time.time()
            for proxy, identity in ((first, {'access_id': 'other'}),
                                    (second, {'network_id': 'other'})):
                foreign = saved(proxy, now, checked_at=now - 1, retained='foreign',
                                history=dict(checks=99, passes=90, first_checked=now - 5000))
                store_result(conn, (PROFILE, proxy, foreign), **identity)

            def stored():
                rows = conn.execute('SELECT proxy,access_id,payload FROM results')
                return {(proxy, access): raw for proxy, access, raw in rows}

            before = stored()
            calls, state = resume(conn, recheck=True, max_requests=2)
            self.assertEqual((calls, state['pending']), ([first, second], 158))
            after = stored()
            for proxy, expected in ((first, (8, 6)), (second, (1, 1))):
                key = proxy, p.PUBLIC_ACCESS_ID
                before.pop(key)
                row = json.loads(after.pop(key))
                self.assertEqual((row['history']['checks'], row['history']['passes']), expected)
                self.assertNotIn('retained', row)
                self.assertEqual(row['network_id'], 'default')
            self.assertEqual(after, before)

    def test_long_unsuccessful_search_batches_history_reads_with_a_low_sqlite_limit(self):
        with database(384) as (conn, proxies), patch.object(p, 'CANDIDATE_PAGE', 80):
            ordered = sorted(proxies)
            new = set(ordered[::7])
            conn.executemany('DELETE FROM results WHERE proxy=?', [(proxy,) for proxy in new])
            store_result(conn, ('other', ordered[-1], saved(ordered[-1], time.time())))
            conn.commit()
            conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 32)
            reads, calls, state = [], [], {}

            async def fail(proxy, config, limiter):
                calls.append(proxy)
                return dict(proxy=proxy, checked_at=time.time(), requests=1, successes=0,
                            min_target_reliability=0, samples=[dict(target=0, attempt=1, ok=False, status=503)])

            conn.set_trace_callback(lambda sql: reads.append(sql) if 'CAST(r.payload AS BLOB)' in sql else None)
            try:
                asyncio.run(p.scan(conn, CONFIG, profile_id=PROFILE, probe=fail, workers=1, rate=0,
                                   recheck=True, want=1, progress=False, run_state=state))
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(calls[0], ordered[-1])
            self.assertCountEqual(calls, proxies)
            self.assertEqual((state['checked'], state['pending'], state['found']), (384, 0, 0))
            self.assertLess(len(reads), len(proxies) // 2)
            histories = dict(conn.execute("SELECT proxy,json_extract(payload,'$.history.checks') "
                                         "FROM results WHERE profile=?", (PROFILE,)))
            self.assertEqual(histories, {proxy: 1 if proxy in new else 8 for proxy in proxies})
