"""Offline scan entry points preserve scope and stop as soon as the goal is known."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import pipeline, engine as proxytool
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, resume, saved, tracked_job
from tests.support.workbench_support import add_candidate, store_result


class FindScanTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))

    def test_find_one_stops_parsing_and_fetching_pages_on_the_first_match(self):
        for repeated_host in (False, True):
            with self.subTest(repeated_host=repeated_host), database(0) as (conn, _):
                for i in range(300):
                    host = 'one' if repeated_host else f'h{i:03}'
                    add_candidate(conn, f'http://{host}.invalid:{8000+i}')
                conn.commit()
                original_pages = proxytool._candidate_batches
                original_line = pipeline.Pipeline._feed_line
                pages, extra = [], []

                def batches(*args, **kwargs):
                    for page in original_pages(*args, **kwargs):
                        if 'job_window' in kwargs:  # exclude the initial scope count
                            pages.append(len(page))
                        yield page

                async def line(engine, data, source, emit):
                    if engine.progress().satisfied:
                        extra.append(data)
                    return await original_line(engine, data, source, emit)

                with patch.object(proxytool, 'CANDIDATE_PAGE', 128), \
                        patch.object(proxytool.random, 'shuffle', lambda page: None), \
                        patch.object(proxytool, '_candidate_batches', batches), \
                        patch.object(pipeline.Pipeline, '_feed_line', line):
                    calls, state = resume(conn, want=1)
                self.assertEqual((len(calls), state['stop_reason']), (1, 'want_reached'))
                self.assertEqual(extra, [])
                self.assertEqual(pages, [128])

    def test_long_addresses_use_exact_pending_bytes_across_priority_passes_and_resume(self):
        with database(0) as (conn, _):
            suffix = '.'.join(['a' * 58, 'b' * 58, 'c' * 58, 'invalid'])
            addresses = [f'http://h{i % 5}.{suffix}:{8100+i}' for i in range(80)]
            for proxy in addresses:
                add_candidate(conn, proxy)
            for proxy in addresses[::7]:
                store_result(conn, ('prior', proxy, saved(proxy, time.time())))
            conn.commit()
            job = tracked_job(conn, addresses)
            with patch.object(proxytool, 'CANDIDATE_PAGE', 9), \
                    patch.object(proxytool, '_check_budgets', wraps=proxytool._check_budgets) as budgets:
                first, partial = resume(conn, recheck=True, max_requests=17, **job)
                self.assertEqual((len(first), partial['stop_reason']), (17, 'E_LIMIT_BUDGET'))
                self.assertEqual(budgets.call_args.kwargs['source_bytes'],
                                 sum(len(p.encode('utf-8')) + 1 for p in addresses))
                self.assertCountEqual(first[:len(addresses[::7])], addresses[::7])
                store, job_id = job['job_store'], job['job_id']
                store.pause(job_id)
                store.resume(job_id)
                store.start(job_id)
                remaining, final = resume(conn, recheck=True, **job)
                self.assertEqual(budgets.call_args.kwargs['source_bytes'],
                                 sum(len(p.encode('utf-8')) + 1 for p in remaining))
            self.assertCountEqual(first + remaining, addresses)
            self.assertEqual((final['checked'], final['pending'], final['stop_reason']), (80, 0, 'complete'))
            self.assertEqual(store.progress(job_id).finished, 80)

    def test_candidate_budget_counts_encoded_bytes_including_the_newline(self):
        for text in ('http://host.invalid:80', 'http://[fe80::1%локальный]:8080'):
            self.assertEqual(proxytool._candidate_line_bytes(text), len((text + '\n').encode('utf-8')))

    def test_priority_looks_at_only_the_pages_needed_and_preserves_old_order(self):
        with database(96) as (conn, proxies), patch.object(proxytool, 'CANDIDATE_PAGE', 8), \
                patch.object(proxytool.random, 'shuffle', lambda page: None):
            ordered = sorted(proxies)
            calls, reads = [], []

            async def measure(proxy, config, limiter):
                calls.append(proxy)
                return saved(proxy, time.time())

            def search(profile, target):
                calls.clear()
                state = {}
                asyncio.run(proxytool.scan(conn, CONFIG, profile_id=profile, workers=1, rate=0,
                                           probe=measure, want=target, progress=False, run_state=state))
                self.assertEqual((state['found'], state['checked'], state['stop_reason']),
                                 (target, target, 'want_reached'))

            conn.set_trace_callback(lambda sql: reads.append(sql) if 'r.profile<>' in sql else None)
            try:
                search('first', 3)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(calls, ordered[:3])
            self.assertTrue(reads)
            self.assertTrue(all('LIMIT 1' in sql or 'r.endpoint_id IN' in sql for sql in reads))
            self.assertFalse(any(ordered[-1] in sql for sql in reads))

            # A late success still precedes every unproven address, including
            # the first one on page one. Each must be measured only once.
            proven = [ordered[i] for i in (2, 43, 95)]
            conn.execute("UPDATE results SET payload=json_set(payload,'$.min_target_reliability',0)")
            conn.executemany("UPDATE results SET payload=json_set(payload,'$.min_target_reliability',1) "
                             "WHERE proxy=?", [(address,) for address in proven])
            search('second', 5)
            self.assertEqual(calls, proven + ordered[:2])

    def test_collection_job_can_resume_an_earlier_explicit_queue_without_recreating_endpoints(self):
        with database(25) as (conn, proxies):
            with proxytool.Workbench('.', conn=conn) as workbench:
                def start(candidates):
                    return proxytool.submit_scan_job(workbench, conn, 'check', profile=PROFILE, profile_revision=1,
                                                     collection_id=db.PUBLIC_COLLECTION_ID, candidates=candidates,
                                                     continue_interrupted=True)
                ordered = sorted(proxies)
                original = start(ordered)
                store = workbench.jobs()
                store.pause(original)
                with patch.object(db, 'upsert_endpoint', side_effect=AssertionError('redundant insert')):
                    self.assertEqual(start(None), original)
                    store.pause(original)
                    empty = start([])
                    self.assertNotEqual(empty, original)
                    self.assertEqual(store.items(empty), [])
                    store.finish(empty)
                    extra = 'http://additional.invalid:8080'
                add_candidate(conn, extra)
                changed = start(None)
                self.assertNotEqual(changed, original)
                self.assertEqual([i.endpoint_id for i in store.items(changed)],
                                 [db.endpoint_id(p) for p in sorted([*ordered, extra])])

    def test_confirmed_exit_can_satisfy_the_goal_even_if_no_new_exits_are_measurable(self):
        with database(2) as (conn, proxies):
            store_result(conn, (PROFILE, proxies[0], saved(proxies[0], time.time(), exit_ip='192.0.2.17')))
            conn.execute('DELETE FROM results WHERE proxy=?', (proxies[1],))
            for want, stop in ((1, 'want_reached'), (2, 'want_unreachable_exit')):
                state = {}
                calls = []
                conn.set_trace_callback(lambda sql: calls.append(sql) if 'r.profile<>' in sql else None)
                try:
                    with patch.object(proxytool, 'check_proxy', side_effect=AssertionError('must not probe')) as probe:
                        asyncio.run(proxytool.scan(conn, CONFIG, profile_id=PROFILE, workers=1, rate=0,
                                                   probe=probe, want=want, count_what='exit', progress=False,
                                                   run_state=state))
                        probe.assert_not_called()
                finally:
                    conn.set_trace_callback(None)
                self.assertEqual(calls, [])
                self.assertEqual((state['found'], state['checked'], state['pending'], state['stop_reason']),
                                 (1, 1, 1, stop))

    def test_real_scan_command_reuses_n_and_skips_foreign_profile_priorities(self):
        with database(256) as (conn, proxies):
            home = Path(conn.execute('PRAGMA database_list').fetchone()[2]).parent
            calls, statements = [], []
            original = proxytool.open_db

            async def measure(proxy, config, limiter):
                calls.append(proxy)
                return saved(proxy, time.time())

            def connect(*args, **kwargs):
                opened = original(*args, **kwargs)
                opened.set_trace_callback(statements.append)
                return opened

            args = ['scan', '--data', str(home), '--url', 'http://test.invalid/', '--attempts', '1',
                    '--prefilter', '0', '--rate', '0', '--workers', '1', '--want', '4']
            with patch.object(proxytool, 'open_db', connect), patch.object(proxytool, 'check_proxy', measure), \
                    patch.object(proxytool, 'screen_proxy', return_value={'status': 'clean'}), \
                    patch.object(jobs, '_input_digest', wraps=jobs._input_digest) as digest:
                for run in range(2):
                    statements.clear()
                    digest.reset_mock()
                    output = io.StringIO()
                    with redirect_stdout(output), redirect_stderr(output):
                        code = proxytool.main(args)
                    self.assertEqual(code, 0, output.getvalue())
                    self.assertEqual(len(calls), 4)
                    self.assertEqual(digest.call_count, 1)
                    self.assertEqual(sum('r.profile<>' in sql for sql in statements), 1 - run)
                    self.assertFalse(any('INTO ENDPOINTS' in sql.upper() for sql in statements))
                    exported = (home / 'exports' / 'proxies.txt').read_text().splitlines()
                    self.assertCountEqual(exported, calls)
                    status = json.loads((home / 'exports' / 'status.json').read_bytes())
                    self.assertEqual((status['checked'], status['scope_candidates']), (4, len(proxies)))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 4)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM job_item').fetchone()[0], 2 * len(proxies))
