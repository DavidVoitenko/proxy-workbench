"""Out-of-order rechecks must restore the history of the responding endpoint."""
import asyncio
import json
import random
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, resume


NOW = 1_800_000_000


class ParallelHistoryTests(unittest.TestCase):
    def test_short_budget_keeps_in_place_updates_and_does_not_read_a_full_window(self):
        with database(192) as (conn, proxies):
            before = dict(conn.execute('SELECT proxy,rowid FROM results'))
            conn.execute("UPDATE results SET error_code='OLD', error_stage='tcp', job_id='previous'")
            with patch.object(p, '_decode_measurement', wraps=p._decode_measurement) as decode:
                calls, state = resume(conn, recheck=True, max_requests=4)
            self.assertEqual((len(calls), decode.call_count, state['pending']), (4, 4, 188))
            self.assertEqual(dict(conn.execute('SELECT proxy,rowid FROM results')), before)
            refreshed = conn.execute("SELECT proxy FROM results WHERE error_code IS NULL AND error_stage IS NULL "
                                     "AND job_id='' AND json_extract(payload,'$.history.checks')=8")
            self.assertCountEqual([row[0] for row in refreshed], calls)

    def test_failed_search_batches_history_even_when_the_first_response_arrives_late(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.enterContext(patch.object(p.time, 'time', lambda: NOW))
        self.enterContext(patch.object(p.random, 'shuffle', random.Random(42).shuffle))
        conn, proxies = self.enterContext(database(384))
        # Distinct counters and timestamps make a swapped history observable.
        with conn:
            conn.execute('BEGIN')
            conn.executemany(
                "UPDATE results SET payload=json_set(payload, '$.history.checks', ?, '$.history.last_ok', ?, "
                "'$.exit_ip', '192.0.2.1', '$.evidence', 'transfer_ok') WHERE proxy=?",
                [(i + 7, NOW - 100 - i, proxy) for i, proxy in enumerate(proxies)])
            conn.executemany('DELETE FROM results WHERE proxy=?', [(proxy,) for proxy in proxies[::13]])
        previous = {proxy: json.loads(raw)['history'] for proxy, raw in conn.execute(
            'SELECT proxy,payload FROM results')}
        started, finished, reads = [], [], []
        release = asyncio.Event()

        async def fail(proxy, config, limiter):
            started.append(proxy)
            await asyncio.sleep(0)
            if proxy == started[0]:
                await release.wait()
            finished.append(proxy)
            if len(finished) == 96:
                release.set()
            return dict(proxy=proxy, checked_at=NOW, requests=1, successes=0, min_target_reliability=0,
                        samples=[dict(target=0, attempt=1, ok=False, status=503)])

        def trace(sql):
            projection, table, _ = sql.lstrip().upper().partition('FROM RESULTS')
            if table and projection.startswith('SELECT') and 'PAYLOAD' in projection:
                reads.append(1)

        state = {}
        conn.set_trace_callback(trace)
        try:
            scan = p.scan(conn, CONFIG, profile_id=PROFILE, probe=fail, workers=16, rate=0,
                          recheck=True, want=1, progress=False, run_state=state)
            asyncio.run(asyncio.wait_for(scan, timeout=10))
        finally:
            conn.set_trace_callback(None)
        self.assertCountEqual(started, proxies)
        self.assertCountEqual(finished, proxies)
        self.assertNotIn(started[0], finished[:96])
        self.assertEqual((state['checked'], state['requests'], state['pending']), (384, 384, 0))
        self.assertEqual((state['passed'], state['found'], state['stop_reason']), (0, 0, 'want_unreachable_endpoint'))
        rows = dict(conn.execute('SELECT proxy,payload FROM results WHERE profile=?', (PROFILE,)))
        self.assertCountEqual(rows, proxies)
        for proxy, raw in rows.items():
            row = json.loads(raw)
            old = previous.get(proxy, {})
            self.assertEqual(row['history'], dict(checks=old.get('checks', 0) + 1, passes=old.get('passes', 0),
                                                  first_checked=old.get('first_checked', NOW),
                                                  last_ok=old.get('last_ok')), proxy)
            self.assertNotIn('evidence', row)
            self.assertNotIn('exit_ip', row)
            self.assertEqual([sample['status'] for sample in row['samples']], [503])
        self.assertGreater(len(reads), 0)
        self.assertLessEqual(len(reads), 20)
