"""The video button uses a single measured stream, always through the current session."""
import asyncio
import threading
from contextlib import asynccontextmanager
from unittest import mock

import httpx

from proxy_workbench.unblock.service import check
from tests.unblock.service import test_unblock_service as base


class Video(base.Case):
    def setUp(self):
        super().setUp()
        self.requests, self.closed, self.at = [], [], 0
        self.make_client = check.line_check.client
        self.enterContext(mock.patch.object(check.line_check, 'client', self.client))
        self.enterContext(mock.patch.object(check, '_video_clock', lambda: self.at, create=True))

    @asynccontextmanager
    async def client(self, proxy, *args, **kwargs):
        self.assertEqual(proxy, f'http://127.0.0.1:{self.sessions[-1].port}')
        yield self

    @asynccontextmanager
    async def stream(self, method, url, *, headers, **options):
        self.requests.append((method, url, headers))
        reply = httpx.Response(200, headers={'Content-Type': 'application/octet-stream'})
        reply.aiter_raw = lambda size: self.parts()
        if 'cachefly' in url:
            reply.status_code = 206
            reply.headers['Content-Range'] = getattr(self, 'span', 'bytes 0-7999999/50000000')
        if len(self.requests) == 1:
            reply.headers.update(getattr(self, 'bad', {}))
        try:
            yield reply
        finally:
            self.closed.append(url)

    async def parts(self):
        for i in range(250):
            self.at += self.pause if i == 30 else self.step
            yield bytes(32000)
        self.fail('read past the limit')

    def test_smooth_slow_and_interrupted_even_if_fast(self):
        self.connect()
        for self.step, self.pause, expected in ((.02, .02, 'ok'), (.055, .055, 'slow'), (.01, 2.5, 'stalls')):
            row = self.job('check.video')
            self.assertEqual(row['state'], 'done', row)
            result = row['result']
            self.assertEqual(result['status'], expected)
            self.assertEqual(result['bytes'], 8_000_000)
            self.assertEqual(result['max_pause_ms'], round(self.pause * 1000))
            self.assertAlmostEqual(result['mbps'], 64 / (249 * self.step + self.pause), places=2)
        self.assertEqual(len(self.closed), 3)

    def test_video_waits_for_the_last_step_after_connected(self):
        # The page already offers the check while the service finishes recording the connection.
        recorded, release = self.service.connected, threading.Event()

        async def finish(port):
            if port:
                self.assertTrue(await asyncio.to_thread(release.wait, 5))
            await recorded(port)

        self.enterContext(mock.patch.object(self.service, 'connected', finish))
        self.connect()
        self.step = self.pause = .02
        turn = self.service.connection._turn
        acquire = turn.acquire

        async def attempted():
            release.set()
            return await acquire()

        try:
            with mock.patch.object(turn, 'acquire', attempted):
                row = self.job('check.video')
        finally:
            release.set()
        self.assertEqual(row['state'], 'done', row)
        self.assertEqual(len(self.closed), 1)

    def test_video_does_not_follow_a_new_connection_while_waiting(self):
        self.connect()
        connection = self.service.connection
        base.until(connection.steady)
        acquire = connection._turn.acquire

        async def changed():
            await acquire()
            connection.generation += 1
            return True

        self.step = self.pause = .02
        with mock.patch.object(connection._turn, 'acquire', changed):
            row = self.job('check.video')
        self.assertEqual(row['state'], 'cancelled', row)
        self.assertEqual(self.requests, [])

    def test_rejects_pages_and_compressed_data_then_asks_for_a_range(self):
        self.connect()
        self.step = self.pause = .01
        for self.bad in ({'content-type': 'text/html'}, {'content-encoding': 'gzip'}, {'content-length': 'x'}):
            self.requests.clear()
            self.assertEqual(self.job('check.video')['result']['status'], 'ok')
            self.assertIn('speed.cloudflare.com', self.requests[0][1])
            self.assertIn('cachefly.cachefly.net', self.requests[1][1])
            self.assertEqual(self.requests[1][2]['Range'], 'bytes=0-7999999')
        self.assertEqual(len(self.closed), 6)

    def test_no_direct_way_and_no_user_url(self):
        self.assertEqual(self.job('check.video')['code'], 'not_running')
        self.connect(mode='except', direct_domains=['cloudflare.com'])
        self.assertEqual(self.job('check.video')['code'], 'shield_on')
        self.assertEqual(self.act('check.video', url='https://invalid')['code'], 'invalid_request')
        self.assertEqual(self.requests, [])

    def test_bad_range_is_not_a_stream(self):
        self.connect()
        self.bad, self.span = {'content-type': 'text/html'}, 'bytes 0-7999999/1000000'
        result = self.job('check.video')['result']
        self.assertEqual((result['status'], result['bytes']), ('stalls', 0))
        self.assertEqual(len(self.closed), 2)

    def test_password_on_the_local_port(self):
        self.connect()
        self.step = self.pause = .01
        self.sessions[-1].credentials = lambda: ('workbench', 'test-only')
        address = f'http://127.0.0.1:{self.sessions[-1].port}'
        with mock.patch.object(check.line_check, 'client', self.make_client), \
                mock.patch.object(httpx, 'AsyncClient', return_value=self.client(address)) as make:
            row = self.job('check.video')
        self.assertEqual(row['state'], 'done', row)
        options = make.call_args.kwargs
        self.assertEqual(str(options['proxy'].url), address)
        self.assertIsNotNone(options['proxy'].auth)
        self.assertFalse(options['trust_env'])
        self.assertNotIn('test-only', str(row))

    def test_tiny_first_block_is_counted_even_if_the_next_read_fails(self):
        class Interrupted(httpx.AsyncByteStream):
            async def __aiter__(self):
                yield bytes(1000)
                raise httpx.ReadTimeout('interrupted')

        @asynccontextmanager
        async def stream(method, url, **kwargs):
            self.requests.append(url)
            reply = httpx.Response(200, headers={'Content-Type': 'application/octet-stream'}, stream=Interrupted())
            try:
                yield reply
            finally:
                await reply.aclose()

        self.connect()
        self.stream = stream
        result = self.job('check.video')['result']
        self.assertEqual((result['status'], result['bytes']), ('stalls', 1000))
        self.assertEqual(len(self.requests), 1)

    def test_move_invalidates_result(self):
        self.connect()

        async def moved():
            yield bytes(32000)
            self.service.exits.moved()
            yield bytes(32000)

        self.parts = moved
        self.assertEqual(self.job('check.video')['state'], 'cancelled')
        self.assertEqual(len(self.closed), 1)

    def test_only_a_source_on_the_main_server_can_measure_it(self):
        self.connect('One', 'Two', two_paths=True)
        self.step = self.pause = .01
        other = next(node for node in self.sessions[-1].nodes if node.key[:16] != self.view()['current']['id'])
        paths = {'speed.cloudflare.com': other.key[:16]}
        self.sessions[-1].site_paths = lambda: paths
        self.assertEqual(self.job('check.video')['result']['status'], 'ok')
        self.assertEqual(len(self.requests), 1)
        self.assertIn('cachefly.cachefly.net', self.requests[0][1])
        paths['cachefly.cachefly.net'] = other.key[:16]
        self.assertEqual(self.job('check.video')['code'], 'shield_on')
        self.assertEqual(len(self.requests), 1)

    def test_video_respects_country_rules_including_parent_domains(self):
        self.connect(site_countries={'cloudflare.com': 'DE'})
        self.step = self.pause = .01
        self.assertEqual(self.job('check.video')['state'], 'done')
        self.assertEqual(len(self.requests), 1)
        self.assertIn('cachefly.cachefly.net', self.requests[0][1])

    def test_a_stream_truncated_without_an_error_is_not_a_valid_sample(self):
        self.connect()

        async def truncated():
            self.at = .01
            yield bytes(64000)

        self.parts = truncated
        result = self.job('check.video')['result']
        self.assertEqual((result['status'], result['bytes']), ('stalls', 64000))
        self.assertEqual(len(self.requests), 1)

    def test_oversized_stream_is_not_a_complete_sample(self):
        self.connect()

        async def oversized():
            for _ in range(123):
                self.at += .01
                yield bytes(65536)
            self.fail('read past the limit')

        self.parts = oversized
        result = self.job('check.video')['result']
        self.assertEqual((result['status'], result['bytes']), ('stalls', 8_000_000))
        self.assertEqual(len(self.closed), 1)

    def test_deadline_counts_the_last_pause_and_never_opens_a_second_source(self):
        self.connect()
        limits = []
        real = asyncio.timeout_at

        def timeout_at(end):
            scope = real(end)
            limits.append(scope)
            return scope

        async def hanging():
            self.at = 1
            yield bytes(32000)
            self.at = 15
            limits[-1].reschedule(asyncio.get_running_loop().time())
            await asyncio.Event().wait()

        self.parts = hanging
        self.assertEqual(check._VIDEO_SECONDS, 15)
        with mock.patch.object(check.asyncio, 'timeout_at', timeout_at):
            result = self.job('check.video')['result']
        self.assertEqual((result['status'], result['max_pause_ms']), ('stalls', 14000))
        self.assertEqual(len(self.closed), 1)

    def test_truncation_or_read_timeout_is_not_fast(self):
        self.connect()

        async def broken():
            self.at += .1
            yield bytes(64000)
            self.at += 4
            raise httpx.ReadTimeout('no bytes')

        self.parts = broken
        result = self.job('check.video')['result']
        self.assertEqual((result['status'], result['bytes'], result['max_pause_ms']), ('stalls', 64000, 4000))
        self.assertEqual(len(self.requests), 1)

    def test_cancel_during_read_closes_stream_without_retry(self):
        self.connect()
        started, ended = threading.Event(), threading.Event()

        async def pending():
            try:
                started.set()
                await asyncio.Event().wait()
                yield b''
            finally:
                ended.set()

        self.parts = pending
        job = self.ok('check.video')['job']
        self.assertTrue(started.wait(5))
        self.ok('cancel', job=job)
        self.assertTrue(ended.wait(5))
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.service.jobs.get(job).state, 'cancelled')
