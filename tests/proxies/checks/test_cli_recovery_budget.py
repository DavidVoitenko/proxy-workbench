"""CLI transport balances across repeated interruptions and shared SQLite commits."""
import asyncio
from contextlib import asynccontextmanager
import json
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_cli_resume_collection as fixture
from tests.support.offline_guard import offline_network


A, B = fixture.A, fixture.B
FAST, SLOW = fixture.FAST, fixture.SLOW
PREFIX = b'http://192.'


class RecoveryBudget(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.case = self.workspace()

    def workspace(self):
        case = fixture.ResumeCollection()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def saved(self, name, case=None):
        data, = (case or self.case).conn.execute('SELECT state_json FROM checkpoint WHERE name=?', (name,)).fetchone()
        return json.loads(data)

    def backoff(self, status, *mode):
        case = self.case
        options = (*mode, '--collect-max-requests', '4', '--max-requests', '3', '--deadline', '8')
        before = time.time()

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url != SLOW:
                async with case.feed(client, url, *args, **kwargs) as response:
                    yield response
                return
            case.feeds.append(url)
            try:
                yield httpx.Response(status, request=httpx.Request('GET', url), headers={'Retry-After': '180'})
            finally:
                # The collector has seen the headers, but closing a response
                # is an async operation that can itself be interrupted.
                case.stop.touch()
                await asyncio.wait_for(asyncio.Future(), 3)

        with patch.object(proxytool, '_source_stream', feed):
            case.cli(*options, interrupt='collect')
        self.assertEqual(self.saved('collection')['requests'], 2)
        self.assertEqual(len(self.saved('collection')['completed_feeds']), 1)
        checked = list(case.hits)
        case.cli(*options)
        self.assertEqual(case.feeds, [])
        self.assertEqual(checked + case.hits, [A])
        retry, failures = case.conn.execute(
            "SELECT retry_after, consecutive_failures FROM source_state WHERE source_id='slow-list'").fetchone()
        self.assertGreaterEqual(retry, before + 180)
        self.assertEqual(failures, 1)
        self.assertEqual(self.saved('collection')['requests'], 2)
        self.assertEqual(case.conn.execute(
            'SELECT count(*) FROM source_observation WHERE status=?', (status,)).fetchone()[0], 1)

    def test_429_cooldown_survives_stop_during_response_close(self):
        self.backoff(429)

    def test_503_cooldown_survives_stop_during_overlapping_response_close(self):
        self.backoff(503, '--check-as-collected')

    def test_502_cooldown_survives_stop_during_response_close(self):
        self.backoff(502)

    def test_504_cooldown_survives_stop_during_overlapping_response_close(self):
        self.backoff(504, '--check-as-collected')

    def test_check_commit_charges_the_still_open_source_on_a_restart(self):
        case = self.case
        snapshot = self.workspace()
        options = ('--check-as-collected', '--collect-max-requests', '2', '--collect-max-bytes', '256',
                   '--max-requests', '3', '--run-max-bytes', '32')
        copied = []

        async def body():
            yield PREFIX
            async with asyncio.timeout(3):
                while not case.conn.execute('SELECT 1 FROM observations').fetchone():
                    await asyncio.sleep(.005)
            # Copy just the committed state, before stop-file cleanup can
            # write another checkpoint. Resume it as after a process exit.
            case.conn.backup(snapshot.conn)
            copied.append(True)
            case.stop.touch()
            await asyncio.wait_for(asyncio.Future(), 3)

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url == SLOW:
                case.feeds.append(url)
                yield httpx.Response(200, content=body(), request=httpx.Request('GET', url))
            else:
                async with case.feed(client, url, *args, **kwargs) as response:
                    yield response

        with patch.object(proxytool, '_source_stream', feed), patch.object(proxytool, 'proxy_client', case.client), \
                patch.object(proxytool, 'SCAN_IDLE_COMMIT_S', 10):
            case.cli(*options, interrupt='collect')
        self.assertEqual(copied, [True])
        self.assertEqual(case.hits, [A])
        saved = self.saved('collection', snapshot)
        self.assertEqual((saved['requests'], saved['bytes']), (2, len(A) + 1 + len(PREFIX)))
        report = snapshot.cli(*options)
        self.assertEqual((snapshot.feeds, snapshot.hits), ([], []))
        self.assertEqual((report['requests'], report['bytes'], report['checked']), (1, 2, 1))

    def test_source_commit_charges_live_probe_before_second_and_third_stops(self):
        case = self.case
        snapshot = self.workspace()
        options = ('--check-as-collected', '--collect-max-requests', '3',
                   '--max-requests', '3', '--run-max-bytes', '32')
        case.rows[FAST] = [A, B]
        entered = asyncio.Event()
        copied = []

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url == SLOW:
                case.feeds.append(url)
                await asyncio.wait_for(entered.wait(), 3)
                yield httpx.Response(429, request=httpx.Request('GET', url), headers={'Retry-After': '180'})
            else:
                async with case.feed(client, url, *args, **kwargs) as response:
                    yield response

        def client(proxy, config):
            async def answer(request):
                case.hits.append(proxy)
                if proxy == B:
                    entered.set()
                    async with asyncio.timeout(3):
                        while not case.conn.execute('SELECT 1 FROM source_observation WHERE status=429').fetchone():
                            await asyncio.sleep(.005)
                    case.conn.backup(snapshot.conn)
                    copied.append(True)
                    case.stop.touch()
                    await asyncio.wait_for(asyncio.Future(), 3)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(proxytool, '_source_stream', feed), patch.object(proxytool, 'proxy_client', client), \
                patch.object(proxytool, 'SCAN_IDLE_COMMIT_S', 10):
            case.cli(*options, interrupt=B)
        self.assertEqual(copied, [True])
        self.assertEqual(case.hits, [A, B])
        cost = self.saved('cli_resume', snapshot)['cost']
        self.assertEqual((cost.get('requests'), cost.get('bytes')), (2, 2))
        snapshot.cli(*options, interrupt=B)
        self.assertEqual((snapshot.feeds, snapshot.hits), ([], [B]))
        report = snapshot.cli(*options)
        self.assertEqual((snapshot.feeds, snapshot.hits), ([], []))
        self.assertEqual((report['requests'], report['bytes'], report['checked'], report['pending']), (3, 2, 1, 1))
        self.assertEqual(report['stop_reason'], 'E_LIMIT_BUDGET')

    def test_two_partial_source_reads_use_bytes_and_requests_once_each(self):
        case = self.case
        paused = []
        cost = len(A) + 1 + 2 * len(PREFIX) + len(B) + 1
        options = ('--check-as-collected', '--collect-max-requests', '5', '--collect-max-bytes', str(cost),
                   '--collect-max-items', '2', '--max-requests', '3', '--run-max-bytes', '8', '--deadline', '8')
        plans = case.sources() + [proxytool.SourcePlan('extra', fixture.REPLACED)]

        async def chunks():
            yield PREFIX
            case.stop.touch()
            await asyncio.wait_for(asyncio.Future(), 3)

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url == fixture.REPLACED:
                case.feeds.append(url)
                yield httpx.Response(503, request=httpx.Request('GET', url), headers={'Retry-After': '180'})
            elif url == SLOW and case.interrupt:
                case.feeds.append(url)
                yield httpx.Response(200, request=httpx.Request('GET', url), content=chunks())
            else:
                async with case.feed(client, url, *args, **kwargs) as result:
                    yield result

        with patch.object(proxytool, 'resolve_collect_sources', return_value=plans), \
                patch.object(proxytool, '_source_stream', feed):
            for attempt in (1, 2):
                case.cli(*options, interrupt='collect')
                self.assertEqual(case.hits, [A] if attempt == 1 else [])
                self.assertCountEqual(case.feeds, [FAST, SLOW, fixture.REPLACED] if attempt == 1 else [SLOW])
                saved = self.saved('collection')
                self.assertEqual((saved['added'], saved['requests'], saved['bytes']),
                                 (1, 2 + attempt, len(A) + 1 + attempt * len(PREFIX)))
                self.assertEqual(len(saved['completed_feeds']), 1)
                paused.append(self.saved('cli_resume')['cost'])
            report = case.cli(*options)
        self.assertGreater(paused[1]['seconds'], paused[0]['seconds'])
        self.assertEqual([(row['requests'], row['bytes']) for row in paused], [(1, 2), (1, 2)])
        self.assertEqual(case.feeds, [SLOW])
        self.assertEqual(case.hits, [B])
        saved = self.saved('collection')
        self.assertEqual((saved['requests'], saved['bytes'], saved['added']), (5, cost, 2))
        self.assertEqual((report['checked'], report['requests'], report['bytes']), (2, 2, 4))

    def test_repeated_check_interruptions_report_all_finished_batches(self):
        case = self.case
        options = ('--max-requests', '4', '--run-max-bytes', '8', '--deadline', '8', '--check-as-collected')
        for attempt in (1, 2):
            report = case.cli(*options, interrupt=B, wait_for=A if attempt == 1 else None)
            self.assertEqual(case.hits, [A, B] if attempt == 1 else [B])
            self.assertEqual((report['requests'], report['bytes']), (attempt + 1, 2))
            self.assertEqual((report['scope_candidates'], report['checked'], report['passed'], report['pending']),
                             (2, 1, 1, 1))
        report = case.cli(*options)
        self.assertEqual(case.hits, [B])
        self.assertEqual((report['requests'], report['bytes'], report['checked'], report['pending']), (4, 4, 2, 0))
