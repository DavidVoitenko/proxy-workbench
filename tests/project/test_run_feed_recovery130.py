"""Both transports spend their budget even if the shared commit rolls back."""
import asyncio
from contextlib import asynccontextmanager
import unittest

import httpx

from tests.proxies.checks import test_api_run_overlap as fixture


FIRST = (fixture.A + '\n' + fixture.B + '\n').encode()
LATER = (fixture.A + '\n' + fixture.C + '\n').encode()
PREFIX = LATER[:-4]


class RunFeedRecovery(unittest.TestCase):
    setUp = fixture.ApiRunOverlapTests.setUp
    post = fixture.ApiRunOverlapTests.post
    submit = fixture.ApiRunOverlapTests.submit
    execute = fixture.ApiRunOverlapTests.execute

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.reads.append(url)
        request = httpx.Request('GET', url)
        if url == fixture.FAST:
            yield httpx.Response(200, content=FIRST, request=request)
            return
        if self.reads.count(url) == 1:
            await self.first_check.wait()

            async def interrupted():
                yield PREFIX
                raise httpx.ReadError('interrupted line', request=request)

            yield httpx.Response(200, content=interrupted(), request=request)
            return
        yield httpx.Response(200, content=LATER, request=request)

    def client(self, proxy, config):
        async def answer(request):
            self.checks.append(proxy)
            if len(self.checks) == 2:
                self.first_check.set()
                await asyncio.Future()
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def resume_lost_commit(self, limit):
        self.submit(collect_budget=dict(max_items=3, max_requests=limit, max_bytes=1024))
        self.conn.execute("""CREATE TRIGGER lose_joint_commit BEFORE INSERT ON checkpoint
            WHEN NEW.name='execution' AND (SELECT count(*) FROM membership)=3
            BEGIN SELECT RAISE(ROLLBACK, 'lost joint batch'); END""")
        paused = self.execute('paused')
        self.assertEqual(self.reads, [fixture.FAST, fixture.SLOW, fixture.SLOW])
        self.assertEqual((paused['checked'], paused['requests']), (1, 2))
        cost = len(FIRST) + len(PREFIX) + len(LATER)
        saved = self.store.checkpoint(self.job, 'collection')['state']
        self.assertEqual((saved['added'], len(saved['completed_feeds'])), (2, 1))
        self.assertEqual((saved['requests'], saved['bytes']), (3, cost))
        self.assertEqual(paused['collect']['budget_remaining'], dict(items=1, requests=limit - 3, bytes=1024 - cost))

        self.conn.execute('DROP TRIGGER lose_joint_commit')
        self.post(self.path + '/resume')
        return self.execute(), cost

    def test_spent_allowance_does_not_authorize_an_extra_read(self):
        final, cost = self.resume_lost_commit(3)
        self.assertEqual(self.reads, [fixture.FAST, fixture.SLOW, fixture.SLOW])
        self.assertEqual(self.checks[2:], [self.checks[1]])
        self.assertEqual((final['checked'], final['collect']['added'], final['collect']['bytes']), (2, 2, cost))
        self.assertEqual(final['collect']['stop_reason'], 'E_LIMIT_BUDGET')

    def test_only_the_uncommitted_feed_and_check_are_retried(self):
        final, cost = self.resume_lost_commit(4)
        self.assertEqual(self.reads, [fixture.FAST] + [fixture.SLOW] * 3)
        self.assertCountEqual(self.checks[2:], [self.checks[1], fixture.C])
        self.assertEqual((final['checked'], final['requests'], final['collect']['added']), (3, 4, 3))
        self.assertEqual((final['collect']['requests'], final['collect']['bytes']), (4, cost + len(LATER)))
