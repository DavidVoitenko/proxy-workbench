"""Traffic accounting with a synthetic clock and paired in-memory streams."""
import asyncio
import base64
import json
import unittest

from proxy_workbench.gateway.stats import GatewayStats
from tests.gateway.test_gateway_regressions import CONTINUE, OK, WireCase


class RollingCounters(unittest.TestCase):
    def test_long_tunnel_contributes_bytes_when_transferred_and_one_error_when_closed(self):
        now = 3599
        stats = GatewayStats(clock=lambda: now)
        proxy = 'http://192.0.2.1:8000'
        exchange = stats.begin('tunnel', proxy)
        exchange.transfer('bytes_up', 91)
        now += 1
        exchange.transfer('bytes_down', 203)
        exchange.finish('error')
        snap = stats.snapshot(include_proxies=True)
        expected = dict(requests=1, errors=1, bytes_up=91, bytes_down=203)
        self.assertEqual(snap['total'], expected)
        self.assertEqual(snap['proxies'], [dict(proxy=proxy, **expected)])
        for field, size, width in [('hour', 60, 60), ('day', 24, 3600)]:
            window = snap[field]
            self.assertEqual(len(window), size)
            self.assertEqual(window[-2], dict(at=3600-width, requests=1, errors=0, bytes_up=91, bytes_down=0))
            self.assertEqual(window[-1], dict(at=3600, requests=0, errors=1, bytes_up=0, bytes_down=203))
        now += 3600
        self.assertFalse(any(row['bytes_down'] for row in stats.snapshot()['hour']))
        self.assertEqual(sum(row['bytes_down'] for row in stats.snapshot()['day']), 203)
        now += 86400
        self.assertFalse(any(row['errors'] for row in stats.snapshot()['day']))
        self.assertEqual(stats.snapshot()['total'], expected)

    def test_bounds_redaction_and_independent_snapshots(self):
        stats = GatewayStats(proxy_limit=2)
        for i in range(250):
            item = stats.begin('forward', f'http://upstream-{i}.invalid:8000')
            item.transfer('bytes_up', i)
            item.finish('ok')
        stats.begin('private-input', 'http://private-user:pass@fixture.invalid:80').finish('private-reason')
        snap = stats.snapshot(include_proxies=True)
        self.assertEqual(len(snap['recent']), 200)
        self.assertEqual([x['bytes_up'] for x in snap['recent'][:3]], [0, 249, 248])
        self.assertEqual(len(snap['proxies']), 3)
        self.assertEqual(sum(row['requests'] for row in snap['proxies']), 251)
        self.assertEqual(sum(row['bytes_up'] for row in snap['proxies']), sum(range(250)))
        self.assertNotIn('private-', json.dumps(snap))
        self.assertNotIn('.invalid', json.dumps(stats.snapshot()))
        for row in (snap['total'], snap['recent'][0], snap['hour'][-1], snap['proxies'][0]):
            row['bytes_up'] = -1
        self.assertNotIn('"bytes_up": -1', json.dumps(stats.snapshot(include_proxies=True)))

    def test_retries_charge_only_the_upstream_that_failed(self):
        stats = GatewayStats()
        item = stats.begin('forward')
        stats.failed_attempt('http://first.invalid:8080')
        item.select('http://second.invalid:8080')
        item.transfer('bytes_down', 11)
        item.finish('ok')
        snap = stats.snapshot(include_proxies=True)
        self.assertEqual(snap['total'], dict(requests=1, errors=0, bytes_up=0, bytes_down=11))
        self.assertEqual([row['errors'] for row in snap['proxies']], [1, 0])
        self.assertEqual([row['requests'] for row in snap['proxies']], [1, 1])


class GatewayTraffic(WireCase):
    async def test_forward_counts_rewritten_head_chunks_trailers_interim_and_final_response(self):
        body = b'4\r\nDATA\r\n0\r\nX-Checksum: match\r\n\r\n'
        reply = b'HTTP/1.1 503 Unavailable\r\nContent-Length: 4\r\n\r\nFAIL'
        uploads = []

        async def upstream(reader, writer):
            head = await reader.readuntil(b'\r\n\r\n')
            writer.write(CONTINUE)
            await writer.drain()
            uploads.append(head + await reader.readexactly(len(body)))
            writer.write(reply)
            await writer.drain()

        running, proxy = await self.start_forwarder(upstream)
        with self.assertLogs('proxy_workbench.gateway'):
            reader, _ = await self.request(running, headers=b'Transfer-Encoding: chunked\r\nCookie: private-marker',
                                           body=body)
            self.assertEqual(await asyncio.wait_for(reader.read(), 2), CONTINUE + reply)
        await self.assert_released(running)
        self.assertNotIn(b'private-marker', uploads[0])
        expected = dict(requests=1, errors=1, bytes_up=len(uploads[0]), bytes_down=len(CONTINUE + reply))
        snap = running.traffic_snapshot(include_proxies=True)
        self.assertEqual(snap['total'], expected)
        self.assertEqual(snap['proxies'], [dict(proxy=proxy, **expected)])
        event, = snap['recent']
        self.assertEqual(set(event), {'at', 'kind', 'outcome', 'bytes_up', 'bytes_down'})
        self.assertEqual((event['kind'], event['outcome']), ('forward', 'error'))
        self.assertEqual(running.pool.report(proxy)['target_failed'], 1)
        self.assertEqual(running.pool.report(proxy)['failed'], 0)
        await running.shutdown(0)
        self.assertEqual(running.traffic_snapshot()['recent'], [])

    async def test_live_tunnel_counts_both_directions_across_multiple_reads(self):
        payload = b'X' * 151001

        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(b'HTTP/1.1 200 OK\r\n\r\n')
            await writer.drain()
            writer.write(await reader.readexactly(len(payload)))
            await writer.drain()
            await reader.read()

        running, _ = await self.start_forwarder(upstream)
        reader, writer = await self.client(running, b'CONNECT secret-target.invalid:443 HTTP/1.1\r\n\r\n' + payload)
        await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 2)
        self.assertEqual(await asyncio.wait_for(reader.readexactly(len(payload)), 2), payload)
        live = running.traffic_snapshot()
        self.assertEqual(live['total'], dict(requests=1, errors=0, bytes_up=len(payload), bytes_down=len(payload)))
        self.assertEqual(live['recent'], [])
        writer.write_eof()
        await self.assert_released(running)
        final = running.traffic_snapshot()
        self.assertEqual(live['total'], final['total'])
        self.assertEqual(final['recent'][0]['outcome'], 'ok')
        self.assertNotIn('secret-target', json.dumps(final))

    async def test_metrics_requires_gateway_auth_and_private_stats_never_name_the_upstream(self):
        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            writer.write(OK)
            await writer.drain()

        token = 'gateway-fixture-private'
        running, proxy = await self.start_forwarder(upstream, token=token, private=True)
        basic = b'Authorization: Basic ' + base64.b64encode(('workbench:' + token).encode()) + b'\r\n'
        wrong_user = b'Proxy-Authorization: Basic ' + base64.b64encode(('client:' + token).encode()) + b'\r\n'

        async def get(target, header=b''):
            reader, _ = await self.client(running, b'GET ' + target + b' HTTP/1.1\r\n' + header + b'\r\n')
            return await asyncio.wait_for(reader.read(), 2)

        self.assertIn(b' 407 ', await get(b'/metrics'))
        self.assertIn(b' 407 ', await get(b'http://target.invalid/private-page', wrong_user))
        self.assertEqual(await get(b'http://target.invalid/private-page', b'Proxy-' + basic), OK)
        await self.assert_released(running)
        snapshot = running.traffic_snapshot(include_proxies=True)
        self.assertEqual(snapshot['proxies'], [])
        self.assertEqual(snapshot['total']['requests'], 1)
        metrics = await get(b'/metrics', basic)
        self.assertIn(b'Content-Type: text/plain; version=0.0.4', metrics)
        data = metrics.split(b'\r\n\r\n', 1)[1].decode()
        for key, value in snapshot['total'].items():
            self.assertIn(f'proxy_workbench_gateway_{key}_total {value}\n', data)
        self.assertIn(b' 200 ', await get(b'/metrics', b'Proxy-' + basic))
        status = await get(b'/status', b'Proxy-' + basic)
        self.assertIn(b' 200 ', await get(b'/status', basic))       # As curl -u sends it.
        self.assertIn(b' 407 ', await get(b'/status', wrong_user.removeprefix(b'Proxy-')))
        for marker in (proxy, token, 'private-page', 'target.invalid', '127.0.0.1:'):
            self.assertNotIn(marker, json.dumps(snapshot) + data + status.decode())
        self.assertEqual(running.traffic_snapshot(), snapshot)

    async def test_no_upstream_records_one_failure_without_counting_a_generated_reply(self):
        async def upstream(reader, writer):
            self.fail('unexpected connection')

        running, _ = await self.start_forwarder(upstream)
        running.pool.rows = []
        reader, _ = await self.request(running, body=b'DATA')
        self.assertIn(b' 502 ', await asyncio.wait_for(reader.read(), 2))
        await self.assert_released(running)
        snap = running.traffic_snapshot()
        self.assertEqual(snap['total'], dict(requests=1, errors=1, bytes_up=0, bytes_down=0))
        self.assertEqual(len(snap['recent']), 1)
