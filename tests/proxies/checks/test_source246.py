"""Offline API collection from a large HTTP body and a stalled, split response."""
import asyncio
from contextlib import asynccontextmanager
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_api_run_overlap as live


class Body(httpx.AsyncByteStream):
    def __init__(self, *chunks, wait=None):
        self.chunks = chunks
        self.wait = wait

    async def __aiter__(self):
        for chunk in self.chunks:
            yield chunk
        if self.wait:
            await self.wait()


class StreamedFile(unittest.TestCase):
    def setUp(self):
        self.case = case = live.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()  # Offline guard, SQLite, API and independent progress reader.
        plans = [p.SourcePlan('first', live.FAST), p.SourcePlan('second', live.SLOW)]
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=plans))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.fast = (live.A + '\n').encode()
        self.slow = Body(live.B.encode())
        self.cancelled = False
        self.control = 'pause'

    @asynccontextmanager
    async def feed(self, client, url, *args, headers=None):
        self.case.reads.append(url)
        self.assertNotIn('If-None-Match', headers)
        yield httpx.Response(200, request=httpx.Request('GET', url), headers={'ETag': '"fixture"'},
                             stream=Body(self.fast) if url == live.FAST else self.slow)

    def saved(self):
        return self.case.store.checkpoint(self.case.job, 'collection')['state']

    async def stop(self):
        case = self.case
        async with asyncio.timeout(5):
            while not case.store.progress(case.job).finished:
                await asyncio.sleep(.01)
            case.post(case.path + '/' + self.control)
            try:
                await asyncio.Future()
            except asyncio.CancelledError:
                self.cancelled = True
                raise

    def interrupt(self, expected):
        case = self.case
        rows = [f'socks4://192.0.2.10:{port}' for port in range(10000, 14096)]
        prefix = ('\n'.join(rows * 4) + '\n' + live.C + '\r\nhttp://192.').encode()
        self.slow = Body(prefix, wait=self.stop)
        self.spent = len(prefix) + len(self.fast)
        self.retry = (live.B + '\r\n' + live.A + ' # тест\n' + live.B).encode()
        case.submit(collect_budget=dict(max_requests=3, max_items=2, max_bytes=self.spent + len(self.retry)),
                    budget=dict(max_requests=2))
        case.execute(expected)
        saved = self.saved()
        self.assertTrue(self.cancelled)
        self.assertEqual((saved['bytes'], saved['requests'], saved['added']), (self.spent, 2, 1))
        self.assertEqual(len(saved['completed_feeds']), 1)
        self.assertEqual(case.checks, [live.A])
        self.assertEqual([row[0] for row in case.conn.execute('SELECT canonical FROM endpoints')], [live.A])
        self.assertIsNone(p._source_state_row(case.conn, 'second'))

    def test_cancel_discards_whole_unfinished_body(self):
        self.control = 'cancel'
        self.interrupt('cancelled')

    def test_resume_refetches_only_the_unfinished_body_with_exact_balances(self):
        case = self.case
        self.interrupt('paused')
        self.slow = Body(*(bytes([byte]) for byte in self.retry))
        case.post(case.path + '/resume')
        result = case.execute()
        self.assertEqual(case.reads, [live.FAST, live.SLOW, live.SLOW])
        self.assertEqual(case.checks, [live.A, live.B])
        self.assertEqual((result['checked'], result['requests'], result['pending']), (2, 2, 0))
        costs = result['collect']
        self.assertEqual((costs['requests'], costs['added'], costs['bytes']), (3, 2, self.spent + len(self.retry)))
        self.assertEqual(tuple(costs['budget_remaining'][k] for k in ('requests', 'items', 'bytes')), (0, 0, 0))
        self.assertEqual(tuple(case.conn.execute(
            "SELECT accepted,duplicate,new_endpoints FROM source_observation WHERE source_id='second'"
        ).fetchone()), (2, 1, 1))

    def test_invalid_utf8_after_valid_lines_never_commits_the_prefix(self):
        case = self.case
        good = (live.B + '\r' + live.C + '\r\n').encode() * 4096
        self.slow = Body(good, b'\xc3', b'\xff\n')
        case.submit()
        result = case.execute()
        self.assertEqual((result['collect']['added'], result['collect']['bytes']), (1, len(good) + len(self.fast) + 3))
        self.assertEqual(case.checks, [live.A])
        self.assertEqual(len(self.saved()['completed_feeds']), 1)
        self.assertEqual(tuple(case.conn.execute(
            "SELECT error,accepted,duplicate FROM source_observation WHERE source_id='second'"
        ).fetchone()), ('SOURCE_INVALID_UTF8', 0, 0))

    def test_statement_abort_in_last_table_cannot_commit_half_a_batch(self):
        case = self.case
        self.slow = Body(('\n'.join(f'http://192.0.2.3:{port}' for port in range(10000, 11024))).encode())
        case.conn.execute("""CREATE TRIGGER lost_link BEFORE INSERT ON candidate_meta
                             WHEN NEW.source='second'
                             BEGIN SELECT RAISE(ABORT,'last write failed'); END""")
        case.submit()
        case.execute('failed')
        for table in ('endpoints', 'candidates', 'membership', 'candidate_seen', 'membership_source', 'candidate_meta'):
            self.assertEqual(case.conn.execute('SELECT count(*) FROM ' + table).fetchone()[0], 1, table)
        saved = self.saved()
        self.assertEqual((saved['added'], saved['requests'], len(saved['completed_feeds'])), (1, 2, 1))
        self.assertEqual(saved['bytes'], len(self.fast) + len(self.slow.chunks[0]))
        self.assertIsNone(p._source_state_row(case.conn, 'second'))

    def test_line_limit_counts_a_split_line_and_preserves_preview_rules(self):
        async def read(*chunks, preview=False):
            response = httpx.Response(200, stream=Body(*chunks))
            budget = {'used': 0}
            lines = []
            await p._read_bounded_lines(response, budget, 256, 4, lines.append, keep_prefix=preview)
            return budget, lines

        chunks = (b'ab', b'cd\r\nef\rg', b'h\ni')
        self.assertEqual(asyncio.run(read(*chunks)),
                         ({'used': sum(map(len, chunks))}, [b'abcd', b'ef', b'gh', b'i']))
        for suffix in (b'cde', b'cde\n'):
            with self.assertRaisesRegex(p.SourceFetchError, 'SOURCE_LINE_TOO_LARGE'):
                asyncio.run(read(b'ab', suffix))
        self.assertEqual(asyncio.run(read(b'ab', b'cde', preview=True)), ({'used': 5, 'truncated': True}, []))
