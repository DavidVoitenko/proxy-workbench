"""CLI run can start checking committed members while the next feed is still open."""
import asyncio
from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


FAST = 'https://fast.invalid/list'
SLOW = 'https://slow.invalid/list'
A, B, C, OUTSIDE = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]


class RunCheckAsCollected(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Selected')
        add_candidate(self.conn, OUTSIDE)
        add_candidate(self.conn, A)  # Known globally, new to Selected.
        self.conn.commit()
        self.slow_started = asyncio.Event()
        self.first_probe = asyncio.Event()
        self.calls = []
        self.hits = []
        self.cancelled_after = None
        plans = [p.SourcePlan('fast', FAST), p.SourcePlan('slow', SLOW)]
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=plans))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.calls.append(url)
        if url == FAST:
            await asyncio.wait_for(self.slow_started.wait(), 5)
            rows = [A]
        else:
            self.slow_started.set()
            # A sequential implementation cannot release this response. The
            # timeout only bounds a broken run and never counts as cancellation.
            try:
                async with asyncio.timeout(5):
                    if self.slow_rows is None:
                        await asyncio.Future()
                    await self.first_probe.wait()
            except asyncio.CancelledError:
                self.cancelled_after = list(self.hits)
                raise
            rows = self.slow_rows
        body = ('\n'.join(rows) + '\n').encode()
        yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

    def client(self, proxy, config):
        def answer(request):
            self.hits.append(proxy)
            if proxy == A:
                self.first_probe.set()
            return httpx.Response(200, content=b'ok')

        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def run_cli(self, slow_rows, *options):
        self.slow_rows = slow_rows
        output = io.StringIO()
        progress = self.home / 'progress.json'
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main([
                'run', '--check-as-collected', '--data', str(self.home), '--collection', self.group,
                '--url', 'https://service.invalid/health', '--attempts', '1', '--workers', '1',
                '--prefilter', '0', '--rate', '0', '--recheck', '--progress-file', str(progress), *options])
        self.assertEqual(code, 0, output.getvalue())
        self.assertCountEqual(self.calls, [FAST, SLOW])
        saved = self.conn.execute('SELECT proxy FROM results')
        self.assertCountEqual([row[0] for row in saved], self.hits)
        report = json.loads(progress.read_bytes())
        self.assertEqual((report['checked'], report['passed'], report['exported']), (len(self.hits),) * 3)
        self.assertEqual((report['requests'], report['bytes']), (len(self.hits), 2 * len(self.hits)))
        return report

    def test_slow_feed_waits_for_a_probe_and_its_duplicate_is_not_rechecked(self):
        report = self.run_cli([A, B])
        self.assertEqual(self.hits, [A, B])
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, self.group)], [A, B])
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, db.PUBLIC_COLLECTION_ID)],
                              [A, OUTSIDE])
        self.assertEqual((report['scope_candidates'], report['pending'], report['stop_reason']), (2, 0, 'complete'))
        sources = json.loads((self.home / 'sources-report.json').read_bytes())
        self.assertEqual((sources['collection_id'], sources['added'], sources['budget']['requests']),
                         (self.group, 2, 2))

    def test_goal_cancels_the_stalled_feed_without_marking_it_unhealthy(self):
        report = self.run_cli(None, '--want', '1', '--cancel-on-goal')
        self.assertEqual(self.hits, [A])
        self.assertEqual(self.cancelled_after, [A])
        self.assertEqual((report['found'], report['stop_reason']), (1, 'want_reached'))
        self.assertEqual(self.conn.execute(
            "SELECT source_id FROM source_observation WHERE outcome='failed' OR error IS NOT NULL").fetchall(), [])
        self.assertEqual(self.conn.execute(
            'SELECT source_id FROM source_state WHERE consecutive_failures>0 OR last_error IS NOT NULL '
            'OR backoff_until>0 OR quarantine_until>0 OR retry_after>0').fetchall(), [])

    def test_check_request_limit_is_shared_across_batches(self):
        report = self.run_cli([A, B, C], '--max-requests', '2')
        self.assertEqual(len(self.hits), 2)
        self.assertEqual(self.hits[0], A)
        self.assertIn(self.hits[1], (B, C))
        self.assertEqual((report['scope_candidates'], report['pending'], report['stop_reason']),
                         (3, 1, 'E_LIMIT_BUDGET'))

    def test_ip_goal_spans_batches_and_does_not_count_another_port_twice(self):
        another_port = A.replace(':8080', ':8888')
        report = self.run_cli([another_port], '--count-what', 'ip', '--want', '2')
        self.assertEqual(self.hits, [A, another_port])
        self.assertEqual((report['check_batches'], report['passed'], report['found']), (2, 2, 1))
        self.assertEqual(report['stop_reason'], 'want_short_ip')

    def test_arrivals_while_the_winner_is_in_flight_are_pending(self):
        second_complete = asyncio.Event()

        def client(proxy, config):
            async def answer(request):
                self.hits.append(proxy)
                self.first_probe.set()
                await asyncio.wait_for(second_complete.wait(), 2)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        @asynccontextmanager
        async def send(client, url, *args, **kwargs):
            async with self.feed(client, url, *args, **kwargs) as response:
                yield response
            if url == SLOW:
                second_complete.set()

        with patch.object(p, '_source_stream', send), patch.object(p, 'proxy_client', client):
            report = self.run_cli([B, C], '--want', '1')
        self.assertEqual(self.hits, [A])
        self.assertEqual((report['scope_candidates'], report['pending'], report['stop_reason']),
                         (3, 2, 'want_reached'))

    def test_a_long_list_is_written_between_two_batches_and_not_after_the_goal(self):
        # Half a million addresses hold the event loop for a quarter of a minute.
        during = []

        def client(proxy, config):
            async def answer(request):
                self.hits.append(proxy)
                if proxy == A:
                    self.first_probe.set()
                    await asyncio.sleep(.3)
                    during.append([row[0] for row in p.collection_candidates(self.conn, self.group)])
                return httpx.Response(200, content=b'ok')

            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(p, 'proxy_client', client), patch('proxy_workbench.proxies.sources.collection_run.LONG_LIST', 1):
            report = self.run_cli([B, C])
            self.assertEqual(during, [[A]])
            self.assertCountEqual(self.hits, [A, B, C])
            self.assertEqual((report['check_batches'], report['stop_reason']), (2, 'complete'))
            self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
            self.conn.execute('DELETE FROM results')
            self.conn.commit()
            self.slow_started, self.first_probe = asyncio.Event(), asyncio.Event()
            self.hits.clear()
            self.calls.clear()
            self.run_cli([B, C], '--want', '1')
        self.assertEqual(self.hits, [A])
        self.assertEqual([row[0] for row in p.collection_candidates(self.conn, self.group)], [A])

    def test_check_deadline_includes_wait_for_another_batch(self):
        report = self.run_cli(None, '--deadline', '0.4')
        self.assertEqual(self.cancelled_after, [A])
        self.assertEqual(report['stop_reason'], 'DEADLINE_EXCEEDED')
