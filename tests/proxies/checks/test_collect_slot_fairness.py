"""Source pacing must not occupy one of the eight active HTTP slots."""
import asyncio
from collections import Counter
from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx

from proxy_workbench.proxies.checks import engine as p


class CollectSlotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = p.open_db(home / 'collect.sqlite3')
        self.addCleanup(self.db.close)
        # The synthetic endpoints are reserved documentation addresses.
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))
        self.enterContext(patch.object(p, '_source_stream', self.stream))
        self.plans = [p.SourcePlan(str(i), f'https://source.invalid/{i}') for i in range(1, 10)]
        self.calls = Counter()
        self.active = self.peak = 0
        self.delays = []
        self.waiting = asyncio.Event()
        self.resume = asyncio.Event()
        self.ready = asyncio.Event()
        self.sleep = asyncio.sleep

    @asynccontextmanager
    async def stream(self, client, url, *args, **kwargs):
        parts = urlsplit(url)
        number = int(parts.path[1:])
        self.calls[number] += 1
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            await self.sleep(0)  # let every available slot fill before answering
            request = httpx.Request('GET', url)
            if self.plans[number - 1].kind in ('geonode', 'page-json'):
                page = int(parse_qs(parts.query).get('page', ['1'])[0])
                data = [dict(ip=f'192.0.2.{number}', port=8000 + page, protocols=['http'])]
                body = json.dumps(dict(data=data, page=page, total=2)).encode()
            elif number != 9 and self.calls[number] == 1:
                yield httpx.Response(503, request=request)
                return
            else:
                body = f'192.0.2.{number}:8080\n'.encode()
            yield httpx.Response(200, content=body, request=request)
        finally:
            self.active -= 1

    async def hold(self, delay):
        self.delays.append(delay)
        if len(self.delays) == 8:
            self.waiting.set()
        await self.resume.wait()

    def progress(self, report):
        if any(row['source_id'] == '9' and row['accepted'] for row in report['sources']):
            self.ready.set()

    async def collect_while_paused(self, delay, **limits):
        task = asyncio.create_task(p.collect(self.db, self.plans, [], quiet=True, sleep=self.hold,
                                             on_progress=self.progress, **limits))
        try:
            await asyncio.wait_for(self.waiting.wait(), 2)
            await asyncio.wait_for(self.ready.wait(), 2)
            self.assertEqual(self.delays, [delay] * 8)
            self.assertEqual(self.calls, Counter(range(1, 10)))
            ready = self.db.execute("SELECT 1 FROM candidates WHERE proxy='http://192.0.2.9:8080'")
            self.assertIsNotNone(ready.fetchone())
        finally:
            self.resume.set()
            report = await asyncio.wait_for(task, 3)
        self.assertEqual((self.peak, self.active), (8, 0))
        self.assertEqual(self.db.execute('SELECT count(*) FROM source_observation').fetchone()[0], 9)
        return report

    async def test_ready_source_is_stored_while_eight_others_await_retry(self):
        size = len(b'192.0.2.1:8080\n') * 9
        report = await self.collect_while_paused(1, max_requests=17, max_bytes=size, max_items=9)
        budget = report['budget']
        self.assertEqual((budget['requests'], budget['bytes'], budget['items']), (17, size, 9))
        self.assertFalse(report['budget_exhausted'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM source_generation_entry').fetchone()[0], 9)
        self.assertEqual(sorted(row['attempts'] for row in report['sources']), [1] + [2] * 8)

    async def test_retries_observe_the_budget_spent_by_the_ready_source(self):
        report = await self.collect_while_paused(1, max_requests=9)
        self.assertEqual(report['budget']['requests'], 9)
        self.assertEqual(report['budget']['exhausted'], ['SOURCE_REQUEST_BUDGET'])
        self.assertEqual(self.calls, Counter(range(1, 10)))
        self.assertEqual(self.db.execute('SELECT count(*) FROM source_state').fetchone()[0], 1)

    async def test_cancel_during_backoff_keeps_only_the_completed_source(self):
        task = asyncio.create_task(p.collect(self.db, self.plans, [], quiet=True, sleep=self.hold,
                                             on_progress=self.progress))
        try:
            await asyncio.wait_for(self.waiting.wait(), 2)
            await asyncio.wait_for(self.ready.wait(), 2)
        finally:
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, 3)
        self.assertEqual(self.active, 0)
        self.assertEqual(self.calls, Counter(range(1, 10)))
        self.assertEqual([row[0] for row in self.db.execute('SELECT source_id FROM source_generation')], ['9'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM membership').fetchone()[0], 1)

    async def test_refill_stops_eight_retry_waits_when_ninth_source_fills_the_collection(self):
        report = await asyncio.wait_for(p.collect_to_size(
            self.db, None, lambda: self.plans, [], want=1, quiet=True, sleep=self.hold), 3)
        self.assertEqual(self.calls, Counter(range(1, 10)))
        self.assertEqual(self.delays, [1] * 8)
        self.assertEqual((self.peak, self.active), (8, 0))
        self.assertEqual(report['stop_reason'], 'want_reached')
        self.assertEqual(report['budget']['requests'], 9)
        self.assertEqual([row['source_id'] for row in report['sources']], ['9'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM source_observation').fetchone()[0], 1)

    def paged_plans(self):
        for i, plan in enumerate(self.plans[:8]):
            plan.kind = 'geonode' if i % 2 else 'page-json'
            if plan.kind == 'page-json':
                plan.profile = {'kind': plan.kind, 'profile': 'page-number-v1', 'config': {'records_path': 'data'}}

    async def test_both_pagination_formats_release_the_slot_between_pages(self):
        self.paged_plans()
        with patch.object(p.asyncio, 'sleep', self.hold):
            report = await self.collect_while_paused(.1, max_requests=17)
        self.assertEqual(report['unique'], 17)
        self.assertEqual(sorted(row['pages'] for row in report['sources']), [1] + [2] * 8)
        self.assertEqual(self.db.execute('SELECT count(*) FROM source_generation_entry').fetchone()[0], 17)

    async def test_refill_preserves_finished_pages_and_cancels_page_delays(self):
        self.paged_plans()
        with patch.object(p.asyncio, 'sleep', self.hold):
            report = await asyncio.wait_for(p.collect_to_size(
                self.db, None, lambda: self.plans, [], quiet=True, want=8, max_items=8), 3)
        self.assertEqual(self.calls, Counter(range(1, 9)))
        self.assertEqual(self.delays, [.1] * 7)
        self.assertEqual((report['raw_rows'], report['added'], len(report['sources'])), (8, 8, 8))
        self.assertFalse(report['budget_exhausted'])
        for row in report['sources']:
            self.assertEqual((row['accepted'], row['pages'], row['error']), (1, 1, None))
            self.assertEqual((row['partial'], row['complete'], row['stop_reason']), (True, False, 'want_reached'))
        self.assertEqual(self.db.execute(
            "SELECT count(*) FROM source_observation WHERE outcome='partial' AND error IS NULL").fetchone()[0], 8)
        self.assertEqual(self.db.execute('SELECT count(*) FROM source_state').fetchone()[0], 0)
        self.assertEqual(self.db.execute('SELECT count(*) FROM source_generation').fetchone()[0], 0)

    async def test_partial_refill_preserves_full_cache_and_smaller_hard_cap_still_binds(self):
        plan = self.plans[-1]
        body = b'192.0.2.1:8080\n192.0.2.2:8080\n'
        responses = iter([(200, body), (200, body), (304, b''), (200, body)])

        @asynccontextmanager
        async def answer(client, url, *args, **kwargs):
            status, content = next(responses)
            yield httpx.Response(status, content=content, request=httpx.Request('GET', url))

        with patch.object(p, '_source_stream', answer):
            await p.collect(self.db, [plan], [], quiet=True)
            original = p.stored_generation(self.db, plan.source_id)['generation_id']
            for cached in (False, True):
                group = p.schema.create_collection(self.db, f'Group {cached}')
                report = await p.collect_to_size(self.db, group, lambda: [plan], [], want=1, quiet=True)
                self.assertEqual((report['added'], report['goal_met'], report['budget_exhausted']), (1, True, False))
                row, = report['sources']
                self.assertEqual((row['complete'], row['error'], row['stop_reason']), (False, None, 'want_reached'))
                self.assertEqual(row.get('served_from_cache', False), cached)
                self.assertEqual(row['http_state'], 'not_modified' if cached else 'http_2xx_nonempty')
                self.assertEqual(p.stored_generation(self.db, plan.source_id)['generation_id'], original)
            group = p.schema.create_collection(self.db, 'Smaller hard cap')
            limited = await p.collect_to_size(self.db, group, lambda: [plan], [], want=2, max_items=1, quiet=True)
            self.assertEqual((limited['added'], limited['goal_met']), (1, False))
            self.assertEqual(limited['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
            self.assertEqual(limited['sources'][0]['error'], 'SOURCE_ITEM_BUDGET')
