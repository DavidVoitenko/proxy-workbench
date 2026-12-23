"""Recovery when a streaming API run is paused during HTTP response cleanup."""
import asyncio
from contextlib import asynccontextmanager
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_api_run_overlap as live


class SourceCleanup(unittest.TestCase):
    def setUp(self):
        self.case = case = live.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        self.plans = [p.SourcePlan('first', live.FAST), p.SourcePlan('second', live.SLOW)]
        self.enterContext(patch.object(p, 'resolve_collect_sources', return_value=self.plans))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.bodies = {live.FAST: live.A.encode(), live.SLOW: live.B.encode()}
        self.closing = {live.SLOW}
        self.headers = []
        self.status = 200
        self.tag = '"new"'
        self.disconnect = False
        self.control = 'pause'

    @asynccontextmanager
    async def feed(self, client, url, *args, headers=None):
        case = self.case
        case.reads.append(url)
        self.headers.append(headers)
        status = self.status if url == live.SLOW else 200
        body = self.bodies[url] if status != 304 else b''
        yield httpx.Response(status, request=httpx.Request('GET', url),
                             content=body, headers={'ETag': self.tag})
        if url in self.closing:
            if self.disconnect:
                raise httpx.CloseError('after EOF')
            self.closing.remove(url)
            async with asyncio.timeout(5):
                if not self.closing and self.control:
                    while not case.store.progress(case.job).finished:
                        await asyncio.sleep(.01)
                    case.post(case.path + '/' + self.control)
                await asyncio.Future()

    def saved(self):
        return self.case.store.checkpoint(self.case.job, 'collection')['state']

    def resume(self):
        self.case.post(self.case.path + '/resume')
        return self.case.execute()

    def test_pause_seven_readers_after_eof_with_live_cursor_and_exact_budget(self):
        case = self.case
        # Cross the inline digest threshold before the final seven readers.
        self.plans.clear()
        self.closing.clear()
        expected = [live.A]
        for index in range(73):
            url = f'https://lists.invalid/{index}'
            self.plans.append(p.SourcePlan(f'list-{index}', url))
            if index >= 66:
                self.closing.add(url)
                expected.append(f'http://192.0.2.{index - 64}:8080')
            self.bodies[url] = expected[-1].encode()
        size = sum(len(self.bodies[plan.url]) for plan in self.plans)
        case.submit(collect_budget=dict(max_requests=73, max_items=8, max_bytes=size),
                    budget=dict(max_requests=8))
        paused = case.execute('paused')
        self.assertEqual((paused['checked'], paused['collect']['added']), (1, 8))
        first = case.store.item(case.job, db.endpoint_id(live.A)).observation_id
        self.assertEqual(len(self.saved()['completed_feeds']), 73)
        final = self.resume()
        self.assertEqual(case.store.item(case.job, db.endpoint_id(live.A)).observation_id, first)
        self.assertEqual((final['checked'], final['pending'], final['requests']), (8, 0, 8))
        self.assertCountEqual(case.checks, expected)
        self.assertCountEqual(case.reads, [plan.url for plan in self.plans])
        self.assertEqual((final['collect']['requests'], final['collect']['bytes']), (73, size))
        self.assertNotIn('stop_reason', final['collect'])

    def test_close_error_after_eof_does_not_retry(self):
        self.disconnect = True
        self.case.submit(collect_budget=dict(max_requests=2))
        final = self.case.execute()
        self.assertEqual((final['checked'], final['collect']['requests']), (2, 2))
        self.assertCountEqual(self.case.checks, [live.A, live.B])
        self.assertEqual(len(self.saved()['completed_feeds']), 2)

    def test_goal_stop_during_close_does_not_grow_the_queue(self):
        self.control = None
        self.case.submit(want=1)
        final = self.case.execute()
        self.assertFalse(self.closing)
        self.assertEqual((final['collect']['added'], final['pending'], final['found']), (1, 0, 1))
        self.assertEqual(final['stop_reason'], 'want_reached')

    def test_cancel_during_close_does_not_publish_another_list(self):
        self.control = 'cancel'
        self.case.submit()
        self.case.execute('cancelled')
        self.assertEqual((self.saved()['added'], len(self.saved()['completed_feeds'])), (1, 1))
        self.assertIsNone(p._source_state_row(self.case.conn, 'second'))

    def test_interruption_before_eof_does_not_save_a_prefix_or_validator(self):
        case = self.case
        prefix = live.C.encode() + b'\nhttp://192.'

        class Partial(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield prefix
                async with asyncio.timeout(5):
                    while not case.store.progress(case.job).finished:
                        await asyncio.sleep(.01)
                    case.post(case.path + '/pause')
                    await asyncio.Future()

        @asynccontextmanager
        async def interrupted(client, url, *args, **kwargs):
            if url == live.SLOW:
                case.reads.append(url)
                yield httpx.Response(200, request=httpx.Request('GET', url),
                                     stream=Partial(), headers={'ETag': '"incomplete"'})
            else:
                async with self.feed(client, url, *args, **kwargs) as response:
                    yield response

        case.submit(collect_budget=dict(max_requests=3))
        with patch.object(p, '_source_stream', interrupted):
            case.execute('paused')
        self.assertEqual((self.saved()['added'], len(self.saved()['completed_feeds'])), (1, 1))
        self.closing.clear()
        final = self.resume()
        self.assertEqual(case.reads, [live.FAST, live.SLOW, live.SLOW])
        self.assertNotIn('If-None-Match', self.headers[-1])
        self.assertCountEqual(case.checks, [live.A, live.B])
        self.assertEqual(final['collect']['bytes'], len(prefix) + len(live.A) + len(live.B))

    def seed_generation(self):
        self.closing.clear()
        self.tag = '"previous"'
        asyncio.run(p.collect(self.case.conn, self.plans[1:], [], quiet=True))
        self.case.reads.clear()
        self.headers.clear()
        self.closing.add(live.SLOW)

    def test_validated_304_survives_pause_without_another_get(self):
        self.seed_generation()
        self.status = 304
        self.case.submit(collect_budget=dict(max_requests=3))
        self.case.execute('paused')
        self.assertEqual(self.headers[-1]['If-None-Match'], '"previous"')
        self.assertEqual(len(self.saved()['completed_feeds']), 2)
        final = self.resume()
        self.assertCountEqual(self.case.checks, [live.A, live.B])
        self.assertEqual(self.case.reads, [live.FAST, live.SLOW])
        self.assertEqual(final['collect']['bytes'], len(live.A))

    def test_range_response_keeps_previous_validator_and_is_retried(self):
        self.seed_generation()
        self.tag = '"range"'
        self.status = 206
        self.case.submit(collect_budget=dict(max_requests=3))
        self.case.execute('paused')
        self.assertEqual(len(self.saved()['completed_feeds']), 1)
        self.status = 200
        self.tag = '"complete"'
        self.bodies[live.SLOW] += b'\n' + live.C.encode()
        final = self.resume()
        self.assertEqual(self.case.reads, [live.FAST, live.SLOW, live.SLOW])
        self.assertEqual(self.headers[-1]['If-None-Match'], '"previous"')
        self.assertCountEqual(self.case.checks, [live.A, live.B, live.C])
        self.assertEqual(final['collect']['bytes'], len(live.A) + len(live.B) + len(self.bodies[live.SLOW]))

    def test_failed_checkpoint_discards_both_validator_and_cursor_but_charges_bytes(self):
        case = self.case
        case.submit(collect_budget=dict(max_requests=3))
        case.conn.execute("""CREATE TRIGGER lost_close BEFORE INSERT ON checkpoint
            WHEN NEW.name='collection' AND json_extract(NEW.state_json, '$.added')=2
            BEGIN SELECT RAISE(ROLLBACK, 'lost page'); END""")
        case.execute('paused')
        case.conn.execute('DROP TRIGGER lost_close')
        saved = self.saved()
        self.assertEqual((saved['added'], len(saved['completed_feeds'])), (1, 1))
        self.assertIsNone(p._source_state_row(case.conn, 'second'))
        final = self.resume()
        self.assertEqual(case.reads, [live.FAST, live.SLOW, live.SLOW])
        self.assertNotIn('If-None-Match', self.headers[-1])
        self.assertCountEqual(case.checks, [live.A, live.B])
        self.assertEqual(final['collect']['bytes'], len(live.A) + 2 * len(live.B))
