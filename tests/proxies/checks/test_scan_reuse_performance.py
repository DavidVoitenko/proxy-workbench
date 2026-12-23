"""Local scan continuation on synthetic saved measurements.

Run python -m tests.proxies.checks.test_scan_reuse_performance to measure the scan phase.
The benchmark excludes setup and measures allocations separately from timing.
"""
import asyncio
from contextlib import closing, contextmanager
import gc
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
import tracemalloc
import unittest
from unittest.mock import patch

from proxy_workbench.base import admission as core
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.workbench_support import add_candidate, store_profile, store_result


PROFILE = 'reuse-fixture'
CONFIG = {'targets': [{'url': 'https://service.invalid/'}], 'attempts': 24}
SAMPLES = [dict(target=0, attempt=i, ok=True, status=200, ms=23, bytes=300) for i in range(1, 25)]


def saved(proxy, now, **fields):
    row = dict(proxy=proxy, checked_at=now - 60, valid_until=now + 600,
               requests=24, successes=24, latency_ms=23, min_target_reliability=1,
               samples=SAMPLES, history=dict(checks=7, passes=5, first_checked=now - 500))
    return dict(row, **fields)


@contextmanager
def database(size):
    with tempfile.TemporaryDirectory() as root:
        conn, _ = db.open_db(Path(root) / db.DB_FILENAME)
        with closing(conn):
            now = time.time()
            proxies = [f'http://[2001:db8::{i:x}]:8080' for i in range(1, size + 1)]
            with conn:
                conn.execute('BEGIN')
                store_profile(conn, PROFILE, CONFIG)
                for proxy in proxies:
                    add_candidate(conn, proxy)
                    store_result(conn, (PROFILE, proxy, saved(proxy, now)))
            yield conn, proxies


def tracked_job(conn, proxies):
    store = jobs.JobStore(conn)
    scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1)
    job = store.submit('check', scope, [jobs.QueueItem(db.endpoint_id(proxy)) for proxy in proxies])
    store.start(job.id)
    return dict(job_store=store, job_id=job.id)


def resume(conn, **options):
    measured, state = [], {}

    async def probe(proxy, config, limiter):
        measured.append(proxy)
        return dict(proxy=proxy, checked_at=time.time(), requests=1, successes=1, min_target_reliability=1,
                    latency_ms=18, samples=[dict(target=0, attempt=1, ok=True, status=200, ms=18)])

    asyncio.run(proxytool.scan(conn, CONFIG, profile_id=PROFILE, probe=probe, workers=1,
                               progress=False, rate=0, run_state=state, **options))
    return measured, state


class ReuseTests(unittest.TestCase):
    def test_candidate_windows_preserve_scope_order_and_cursor_when_consumer_reorders(self):
        with database(39) as (conn, proxies):
            small = db.create_collection(conn, 'Small')
            self.assertEqual(list(proxytool.candidate_pages(conn, small)), [])
            wanted = proxies[::6]
            for proxy in reversed(wanted):
                db.add_member(conn, small, db.endpoint_id(proxy))
            for limit in (1, 3, len(wanted)-1, len(wanted), len(wanted)+1, 4096):
                with self.subTest(page=limit):
                    self.assertEqual(list(proxytool.candidate_pages(conn, small, page=limit)), sorted(wanted))
                    found = []
                    for batch in proxytool._candidate_batches(conn, small, limit):
                        self.assertLessEqual(len(batch), limit)
                        found.extend(batch)
                        batch.reverse()
                    self.assertEqual(found, sorted(wanted))

    def test_small_collection_reads_do_not_walk_unrelated_endpoints(self):
        with database(500) as (conn, proxies):
            small = db.create_collection(conn, 'Single')
            proxy = sorted(proxies)[-1]
            db.add_member(conn, small, db.endpoint_id(proxy))
            # A global sweep needs thousands of virtual-machine steps even
            # when only the last endpoint belongs to the requested list.
            callbacks = []
            conn.set_progress_handler(lambda: callbacks.append(1) or 0, 1000)
            try:
                self.assertEqual(list(proxytool.candidate_pages(conn, small)), [proxy])
            finally:
                conn.set_progress_handler(None, 0)
            self.assertEqual(callbacks, [])

    def test_tracked_reuse_keeps_exact_observation_and_reads_results_once(self):
        with database(130) as (conn, proxies):
            target = db.endpoint_id(proxies[0])
            conn.execute("INSERT INTO accesses(id, endpoint_id, mode, access_revision) VALUES ('default',?,'public',1)",
                         (target,))
            conn.execute("""INSERT INTO observations(id, endpoint_id, access_id, access_revision,
                            profile_id, profile_revision, verdict) VALUES ('original',?,'default',1,?,1,'{}')""",
                         (target, PROFILE))
            conn.execute("UPDATE results SET observation_id='original' WHERE endpoint_id=?", (target,))
            options = tracked_job(conn, proxies[:-1])
            reads = []
            conn.set_trace_callback(lambda sql: reads.append(sql) if 'FROM RESULTS ' in sql.upper() else None)
            calls, state = resume(conn, **options)
            conn.set_trace_callback(None)
            self.assertEqual(len(reads), 1)
            self.assertEqual((calls, state['checked'], state['passed'], state['pending']), ([], 129, 129, 0))
            items = {i.endpoint_id: i for i in options['job_store'].items(options['job_id'])}
            first = items.pop(target)
            self.assertEqual((first.state, first.observation_id), ('done', 'original'))
            self.assertTrue(all(i.state == 'partial' for i in items.values()))
            self.assertNotIn(db.endpoint_id(proxies[-1]), items)

    def test_fresh_results_skip_attempt_decoding_and_preserve_distinct_counts(self):
        with database(32) as (conn, proxies):
            second = proxies[0].replace(':8080', ':9000')
            add_candidate(conn, second)
            store_result(conn, (PROFILE, second, saved(second, time.time())))
            conn.execute("UPDATE results SET payload=json_set(payload,'$.exit_ip','192.0.2.9')")
            decode = json.loads
            expanded = []

            def observed(raw, *args, **kwargs):
                row = decode(raw, *args, **kwargs)
                if isinstance(row, dict) and 'samples' in row:
                    expanded.append(row['proxy'])
                return row

            with patch.object(proxytool.json, 'loads', observed):
                calls, state = resume(conn, count_what='ip', want=32)
            self.assertEqual(expanded, [])
            self.assertEqual(calls, [])
            self.assertEqual((state['passed'], state['found'], state['unique_ips'], state['exit_ips']),
                             (33, 32, 32, 1))

    def test_expiry_failure_and_corruption_only_refresh_pending_addresses(self):
        with database(6) as (conn, proxies):
            now = time.time()
            expired, failed, broken, mismatched, invalid_utf, fresh = proxies
            store_result(conn, (PROFILE, expired, saved(expired, now, valid_until=now - 1, retained='old')))
            store_result(conn, (PROFILE, failed, saved(failed, now, error='UNREACHABLE')))
            conn.execute("UPDATE results SET payload='{broken' WHERE proxy=?", (broken,))
            conn.execute("UPDATE results SET payload=json_set(payload,'$.proxy',?) WHERE proxy=?", (fresh, mismatched))
            raw = json.dumps(saved(invalid_utf, now, marker='bad')).encode().replace(b'bad', b'bad\xff')
            conn.execute('UPDATE results SET payload=CAST(? AS TEXT) WHERE proxy=?', (raw, invalid_utf))
            store_result(conn, ('other', fresh, saved(fresh, now)))
            conn.execute("UPDATE results SET payload='{' WHERE profile='other'")
            calls, state = resume(conn, max_age_seconds=720)
            self.assertCountEqual(calls, proxies[:-1])
            self.assertEqual((state['checked'], state['passed'], state['pending']), (6, 6, 0))
            rows = proxytool.newest_measurements(conn, PROFILE)
            self.assertEqual(rows[expired]['retained'], 'old')
            for proxy in (expired, failed):
                self.assertEqual(rows[proxy]['history'], dict(checks=8, passes=6, first_checked=now - 500,
                                                            last_ok=rows[proxy]['checked_at']))
                self.assertEqual(rows[proxy]['valid_until'], rows[proxy]['checked_at'] + 720)
            for proxy in (broken, mismatched, invalid_utf):
                self.assertEqual(rows[proxy]['history']['checks'], 1)
            self.assertEqual(rows[fresh]['history']['checks'], 7)

    def test_duplicate_jobs_use_latest_eligible_measurement_only(self):
        with database(2) as (conn, proxies):
            # Older result keys included the job. Simulate duplicate rows
            # without changing the shipped schema or its migrations.
            conn.execute('ALTER TABLE results RENAME TO originals')
            conn.execute('CREATE TABLE results AS SELECT * FROM originals')
            proxy = proxies[0]
            for at, until, name in [(10, 20, 'older'), (10, 30, 'winner'), (10, 25, 'later-insert')]:
                row = saved(proxy, time.time(), checked_at=at, valid_until=until, retained=name)
                store_result(conn, (PROFILE, proxy, row), job_id=name)
            conn.execute("DELETE FROM results WHERE proxy=? AND job_id=''", (proxy,))
            store_result(conn, (PROFILE, proxy, saved(proxy, time.time())), network_id='another')
            scope = core.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1, 'default')
            result = proxytool.newest_measurements(conn, PROFILE, scope=scope,
                                                   access=proxytool.PUBLIC_ACCESS, policy=core.Policy())
            self.assertEqual(result[proxy]['retained'], 'winner')
            self.assertEqual(result[proxy]['samples'], SAMPLES)
            calls, state = resume(conn)
            self.assertEqual(calls, [proxy])
            self.assertEqual((state['checked'], state['passed']), (2, 2))
            written = proxytool.newest_measurements(conn, PROFILE, scope=scope,
                                                    access=proxytool.PUBLIC_ACCESS, policy=core.Policy())
            self.assertEqual(written[proxy]['retained'], 'winner')

    @unittest.skipUnless(sys.get_int_max_str_digits(), 'No integer conversion limit')
    def test_summary_does_not_hide_unreadable_attempt_numbers(self):
        with database(1) as (conn, proxies):
            payload = conn.execute('SELECT payload FROM results').fetchone()[0]
            oversized = '9' * (sys.get_int_max_str_digits() + 1)
            damaged = payload.replace('"ms": 23,', '"ms": ' + oversized + ',', 1)
            conn.execute('UPDATE results SET payload=?', (damaged,))
            calls, state = resume(conn)
            self.assertEqual(calls, proxies)
            self.assertEqual(state['checked'], 1)
            self.assertEqual(proxytool.newest_measurements(conn, PROFILE)[proxies[0]]['history']['checks'], 1)

    def test_budget_stop_preserves_unmeasured_prior_rows(self):
        with database(6) as (conn, proxies):
            before = dict(conn.execute('SELECT proxy,payload FROM results'))
            calls, state = resume(conn, recheck_passing=True, max_requests=1)
            after = dict(conn.execute('SELECT proxy,payload FROM results'))
            self.assertEqual((len(calls), state['checked'], state['pending']), (1, 1, 5))
            self.assertEqual(state['stop_reason'], 'E_LIMIT_BUDGET')
            self.assertEqual(json.loads(after[calls[0]])['history']['checks'], 8)
            self.assertEqual([p for p in proxies if before[p] != after[p]], calls)

    def test_cancelled_recheck_keeps_original_payloads(self):
        async def cancel_first(conn):
            started = asyncio.Event()

            async def waiting(proxy, config, limiter):
                started.set()
                await asyncio.Future()

            task = asyncio.create_task(proxytool.scan(
                conn, CONFIG, profile_id=PROFILE, probe=waiting, recheck=True, workers=1, rate=0, progress=False))
            await started.wait()
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

        with database(6) as (conn, _):
            before = dict(conn.execute('SELECT proxy,payload FROM results'))
            asyncio.run(asyncio.wait_for(cancel_first(conn), timeout=5))
            self.assertEqual(dict(conn.execute('SELECT proxy,payload FROM results')), before)

    def test_failed_write_leaves_previous_result_and_reports_failure(self):
        with database(3) as (conn, proxies):
            before = dict(conn.execute('SELECT proxy,payload FROM results'))
            conn.execute("""CREATE TRIGGER reject_update BEFORE INSERT ON results
                            WHEN NEW.proxy='http://[2001:db8::1]:8080'
                            BEGIN SELECT RAISE(ABORT, 'fixture failure'); END""")
            calls, state = resume(conn, recheck=True)
            self.assertCountEqual(calls, proxies)
            self.assertEqual((state['store_failures'], state['checked'], state['pending']), (1, 2, 1))
            after = dict(conn.execute('SELECT proxy,payload FROM results'))
            self.assertEqual([p for p in proxies if before[p] == after[p]], [proxies[0]])


def benchmark(size=12000, tracked_size=2000, repeats=3):
    for count, tracked in ((size, False), (tracked_size, True)):
        timings = []
        statements = result_reads = 0

        def trace(sql):
            nonlocal statements, result_reads
            statements += 1
            result_reads += 'FROM RESULTS ' in sql.upper()

        for iteration in range(repeats + 1):
            with database(count) as (conn, proxies):
                options = tracked_job(conn, proxies) if tracked else {}
                gc.collect()
                if iteration == repeats:
                    conn.set_trace_callback(trace)
                    tracemalloc.start()
                    try:
                        calls, state = resume(conn, **options)
                        peak = tracemalloc.get_traced_memory()[1]
                    finally:
                        tracemalloc.stop()
                        conn.set_trace_callback(None)
                else:
                    start = time.perf_counter()
                    calls, state = resume(conn, **options)
                    timings.append(time.perf_counter() - start)
                assert not calls and state['state'] == 'complete' and state['pending'] == 0
                assert state['checked'] == state['passed'] == state['scope_candidates'] == count
                if tracked:
                    items = options['job_store'].items(options['job_id'])
                    assert len(items) == count and all(item.state == 'partial' for item in items)
        print(f'{count} saved rows, tracked={tracked}, median={statistics.median(timings)*1000:.1f} ms, '
              f'peak={peak/1048576:.2f} MiB, SQL statements={statements}, results reads={result_reads}', flush=True)


if __name__ == '__main__':
    benchmark()
