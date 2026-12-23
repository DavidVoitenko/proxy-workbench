"""Stop API collection while earlier HTTP replies are still draining."""
import asyncio
from contextlib import asynccontextmanager
import unittest

import httpx

from tests.proxies.checks import test_api_run_overlap as fixture


class StopReadersTests(unittest.TestCase):
    setUp = fixture.ApiRunOverlapTests.setUp
    post = fixture.ApiRunOverlapTests.post
    execute = fixture.ApiRunOverlapTests.execute

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.reads.append(url)
        if url == fixture.SLOW:
            self.slow_open.set()
            try:
                await asyncio.Future()
            finally:
                self.closed.set()
        body = (fixture.A + '\n' + fixture.B + '\n').encode()
        yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

    def client(self, proxy, config):
        async def answer(request):
            self.checks.append(proxy)
            if len(self.checks) == 1:
                await self.first_check.wait()
                headers = {'Retry-After': '120'} if self.status == 503 else {}
                return httpx.Response(self.status, content=b'ok', headers=headers)
            await self.slow_open.wait()
            self.first_check.set()
            try:
                await asyncio.wait_for(self.closed.wait(), timeout=1.5)
            except TimeoutError:
                self.blocked = True
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def run_pair(self, status, expected):
        self.closed = asyncio.Event()
        self.blocked = False
        self.status = status
        data = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture',
                         workers=2, max_seconds=5, check_as_collected=True, reuse_fresh=False,
                         budget={'max_requests': 4}, collect_budget={'max_requests': 3},
                         want=1 if status == 200 else 3)
        self.job = data['job_id']
        self.path = '/v1/jobs/' + self.job
        final = self.execute(expected)
        self.assertFalse(self.blocked, 'reader was waiting for an unrelated in-flight check')
        self.assertTrue(self.closed.is_set())
        self.assertCountEqual(self.checks, [fixture.A, fixture.B])
        self.assertEqual((final['requests'], final['budget_remaining']['requests']), (2, 2))
        source = final['collect']
        self.assertEqual((source['requests'], source['budget_remaining']['requests']), (2, 1))
        return final

    def test_goal_stops_reader_before_other_reply(self):
        final = self.run_pair(200, 'succeeded')
        self.assertEqual((final['stop_reason'], final['checked']), ('want_reached', 2))

    def test_service_pause_stops_reader_before_other_reply(self):
        final = self.run_pair(503, 'partial')
        self.assertEqual((final['stop_reason'], final['target_status']), ('TARGET_UNAVAILABLE', 503))
