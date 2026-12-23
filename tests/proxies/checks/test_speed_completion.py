"""Speed download boundaries, with a loopback origin and in-memory streams."""
import asyncio
import gzip
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.checks import pipeline, probes, engine as p


CAP = 1_500_000


def config(url):
    return dict(speedtest=dict(url=url, max_bytes=CAP), attempts=1, timeout=8, connect_timeout=1)


class SpeedCompletion(unittest.IsolatedAsyncioTestCase):
    async def test_real_http_body_disconnect_immediately_after_headers(self):
        async def origin(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\nContent-Length: 12345\r\nConnection: close\r\n\r\n')
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        async with await asyncio.start_server(origin, '127.0.0.1', 0) as server:
            url = f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}/file'
            speed = await p.measure_speed(None, config(url), p.Rate(0))
        self.assertEqual((speed['state'], speed['code'], speed['bytes']), ('error', 'CONTENT_TRUNCATED', 0))
        self.assertFalse(speed['partial'])
        self.assertIsNone(speed['mbps'])
        self.assertIsNone(speed['partial_mbps'])

    async def test_buffered_decoded_bytes_do_not_use_the_compressed_length(self):
        def client(*args, **kwargs):
            body = gzip.compress(b'ok')
            headers = {'Content-Encoding': 'gzip', 'Content-Length': str(len(body))}
            transport = httpx.MockTransport(lambda request: httpx.Response(200, headers=headers, content=body))
            return httpx.AsyncClient(transport=transport, trust_env=False)

        with patch.object(p.Transport, '_client', client):
            speed = await p.measure_speed(None, config('https://speed.invalid/file'), p.Rate(0))
        self.assertEqual((speed['bytes'], speed['code'], speed['partial']), (2, probes.INSUFFICIENT_SAMPLE, False))
        self.assertIsNone(speed['mbps'])

    async def test_parallel_short_eof_read_timeout_and_slow_complete_body(self):
        # Each stream delivers its first chunk before any can finish.
        ready = asyncio.Barrier(3)
        clock = [0.]
        tails = {'short': 500_031, 'timeout': 520_009, 'slow': 550_017}
        first = 600_005

        async def chunks(name):
            yield b'x' * first
            await ready.wait()
            clock[0] = 4.
            yield b'y' * tails[name]
            if name == 'timeout':
                raise httpx.ReadTimeout('private')

        def answer(request):
            name = request.url.path.strip('/')
            size = first + tails[name] + int(name != 'slow')
            return httpx.Response(200, headers={'Content-Length': str(size)}, content=chunks(name))

        def client(*args, **kwargs):
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        gate = pipeline.ResourceGate(pipeline.Budgets(max_bytes=3 * CAP), pipeline.SystemClock())
        rate = p.Rate(0)
        with pipeline.RequestBudget(gate, pipeline.Reservation()) as budget, \
                patch.object(p.Transport, '_client', client), patch.object(p, 'time', wraps=p.time) as timer:
            timer.perf_counter.side_effect = lambda: clock[0]
            results = await asyncio.wait_for(asyncio.gather(*(
                p.measure_speed(None, config(f'https://speed.invalid/{name}'), rate) for name in tails
            )), timeout=2)

        self.assertEqual((budget.requests, budget.bytes), (3, 3 * first + sum(tails.values())))
        stats = gate.snapshot()
        self.assertEqual((stats.bytes, stats.peak_requests, stats.active_requests), (budget.bytes, 3, 0))
        for sample, tail, code in zip(results, tails.values(), ('CONTENT_TRUNCATED', 'TIMEOUT', None)):
            with self.subTest(code=code):
                size = first + tail
                self.assertEqual((sample['bytes'], sample['chunks'], sample['transfer_ms']), (size, 2, 4000))
                self.assertEqual((sample['state'], sample['code']), ('error' if code else 'ok', code))
                self.assertEqual(sample['partial'], bool(code))
                value = round(size * 8 / 4 / 1e6, 2)
                self.assertEqual(sample['partial_mbps'], value if code else None)
                self.assertEqual(sample['mbps'], None if code else value)

    async def test_chunked_response_cannot_prove_completion_from_content_length_at_cap(self):
        clock = [0.]
        reads = []

        async def chunks():
            for i, size in enumerate((600_000, CAP - 600_000, 1)):
                clock[0] = i
                reads.append(size)
                yield b'x' * size

        def client(*args, **kwargs):
            headers = {'Transfer-Encoding': 'chunked', 'Content-Length': str(CAP)}
            transport = httpx.MockTransport(lambda request: httpx.Response(200, headers=headers, content=chunks()))
            return httpx.AsyncClient(transport=transport, trust_env=False)

        with patch.object(p.Transport, '_client', client), patch.object(p, 'time', wraps=p.time) as timer:
            timer.perf_counter.side_effect = lambda: clock[0]
            speed = await p.measure_speed(None, config('https://speed.invalid/file'), p.Rate(0))
        self.assertEqual(sum(reads), CAP)
        self.assertEqual((speed['code'], speed['bytes']), (probes.INSUFFICIENT_SAMPLE, CAP))
        self.assertTrue(speed['partial'])
        self.assertIsNone(speed['mbps'])
