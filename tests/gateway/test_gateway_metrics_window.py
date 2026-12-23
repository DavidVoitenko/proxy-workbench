"""Quality of recent gateway events: 5- and 60-minute windows with synthetic clocks."""
import asyncio
import json
import tempfile
from types import SimpleNamespace
import unittest

from proxy_workbench.gateway import stats as gateway_stats
from proxy_workbench.gateway.stats import CountedWriter, GatewayStats
from tests.support.offline_guard import offline_network
from tests.gateway.test_gateway_regressions import CONTINUE, OK, WireCase
from tests.support.web_support import ServerFixture

PROXY = 'http://192.0.2.7:8080'
COUNTS = ('ok', 'destination', 'connection', 'unknown', 'empty', 'stopped', 'failed_attempts')


class Clock:
    """Separate wall and monotonic readings, so tests can step one of them."""

    def __init__(self, wall=1_800_000_000.0):
        self.wall = wall
        self.mono = 1000.0

    def advance(self, seconds):
        self.wall += seconds
        self.mono += seconds

    def stats(self, **options):
        return GatewayStats(clock=lambda: self.wall, monotonic=lambda: self.mono, **options)


class Sink:
    def write(self, data):
        pass


def forward(stats, *writes, outcome='error', proxy=PROXY):
    """A forwarded request whose relayed response bytes pass through CountedWriter."""
    exchange = stats.begin('forward')
    exchange.select(proxy)
    CountedWriter(Sink(), exchange, 'bytes_up').write(b'GET / HTTP/1.1\r\n\r\n')
    downstream = CountedWriter(Sink(), exchange, 'bytes_down')
    for data in writes:
        downstream.write(data)
    exchange.finish(outcome)


def counts(window):
    return {key: window[key] for key in COUNTS}


class QualityWindows(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.clock = Clock()

    def tearDown(self):
        self.assertEqual(list(self.guard), [])

    def test_error_causes_are_separated_only_where_the_events_prove_them(self):
        stats = self.clock.stats()
        forward(stats, b'HTTP/1.1 404 Not Found\r\n\r\n', b'body')
        forward(stats, CONTINUE, b'HTTP/1.1 503 Unavailable\r\n\r\n')
        forward(stats, b'HTTP/1.1 407 Proxy Authentication Required\r\n\r\n')
        forward(stats)                                   # the gateway answered 502/504 itself
        forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', b'HTTP/1.1 500 x')  # body bytes, then a reset
        forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok')
        stats.begin('forward').finish('error')           # no exit could be reached
        stats.failed_attempt('http://198.51.100.1:3128')
        silent = stats.begin('tunnel', PROXY)
        silent.transfer('bytes_up', 10)
        silent.finish('error')                           # client spoke, nothing came back
        broken = stats.begin('tunnel', PROXY)
        broken.transfer('bytes_up', 10)
        broken.transfer('bytes_down', 10)
        broken.finish('error')                           # either end may have reset
        stats.begin('tunnel', PROXY).finish('empty')
        stats.begin('tunnel', PROXY).finish('stopped')
        snap = stats.snapshot()
        expected = dict(ok=1, destination=2, connection=3, unknown=3, empty=1, stopped=1, failed_attempts=1)
        for name in ('last_5m', 'last_60m'):
            window = snap['quality'][name]
            self.assertEqual(counts(window), expected)
            self.assertEqual(window['judged'], 9)
            self.assertEqual((window['success_rate'], window['path_rate']), (round(1 / 9, 4), round(3 / 9, 4)))
            self.assertEqual(window['status'], 'poor')
        self.assertEqual(snap['total']['errors'], 8)
        text = json.dumps(snap['quality'])
        for marker in ('192.0.2', '198.51.100', 'http'):
            self.assertNotIn(marker, text)

    def test_windows_age_out_and_incomplete_coverage_is_never_good(self):
        stats = self.clock.stats()
        quality = lambda: stats.snapshot()['quality']
        self.assertEqual([quality()[n]['status'] for n in ('last_5m', 'last_60m')], ['no_data', 'no_data'])
        for _ in range(4):
            forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok')
        self.assertEqual(quality()['last_5m']['status'], 'insufficient')
        forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok')
        # Just started (or restarted): perfect results, but most of the window unseen.
        self.assertEqual((quality()['last_5m']['status'], quality()['last_5m']['complete']), ('partial', False))
        self.clock.advance(300)
        for _ in range(19):
            forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok')
        forward(stats, b'HTTP/1.1 404 Not Found\r\n\r\n')   # target refusal does not blame the path
        report = quality()
        self.assertEqual((report['last_5m']['ok'], report['last_5m']['status']), (19, 'good'))
        self.assertEqual(report['last_5m']['success_rate'], 0.95)
        self.assertEqual((report['last_60m']['ok'], report['last_60m']['status']), (24, 'partial'))
        self.clock.advance(3300)
        report = quality()
        self.assertEqual(report['last_5m']['status'], 'no_data')
        self.assertEqual((report['last_60m']['ok'], report['last_60m']['status']), (19, 'good'))
        self.clock.advance(3600)
        self.assertEqual(quality()['last_60m']['judged'], 0)

    def test_unknown_failures_count_against_the_path(self):
        stats = self.clock.stats()
        self.clock.advance(3600)
        for _ in range(17):
            forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok')
        for _ in range(3):
            forward(stats)
        window = stats.snapshot()['quality']['last_60m']
        self.assertEqual((window['path_rate'], window['status']), (0.85, 'degraded'))

    def test_clock_steps_and_sleep_reset_windows_instead_of_reporting_success(self):
        stats = self.clock.stats()
        self.clock.advance(3600)
        for _ in range(10):
            stats.begin('forward').finish('error')
        self.clock.advance(5)
        self.clock.wall += 4                        # ordinary NTP correction: kept
        report = stats.snapshot()['quality']
        self.assertEqual((report['clock_resets'], report['last_5m']['connection']), (0, 10))
        for step in (-1800, 7200):                  # wall clock set back, then a long sleep
            with self.subTest(step=step):
                self.clock.wall += step
                for _ in range(20):
                    forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok')
                report = stats.snapshot()['quality']
                self.assertEqual(report['since'], int(self.clock.wall))
                for name in ('last_5m', 'last_60m'):
                    self.assertEqual((report[name]['connection'], report[name]['ok']), (0, 20))
                    self.assertEqual(report[name]['status'], 'partial')
        self.assertEqual(report['clock_resets'], 2)
        # Lifetime totals are not windows and keep counting.
        self.assertEqual(stats.snapshot()['total']['errors'], 10)

    def test_a_wall_clock_without_monotonic_partner_still_rejects_going_back(self):
        now = 1_800_000_000
        stats = GatewayStats(clock=lambda: now)
        now += 3600
        for _ in range(10):
            stats.begin('forward').finish('error')
        now -= 600
        for _ in range(10):
            forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok')
        report = stats.snapshot()['quality']
        self.assertEqual(report['clock_resets'], 1)
        self.assertEqual(report['last_60m']['status'], 'partial')

    def test_memory_is_bounded_and_existing_contract_is_unchanged(self):
        stats = self.clock.stats(proxy_limit=4)
        ticks = []
        for i in range(5000):
            self.clock.advance(3.7)
            ticks.append(int(self.clock.wall) // 10)
            forward(stats, b'HTTP/1.1 200 OK\r\n\r\n', outcome='ok', proxy=f'http://10.0.{i % 250}.1:80')
        self.assertEqual(len(stats._quality), gateway_stats.QUALITY_SLOTS)
        snap = stats.snapshot(include_proxies=True)
        self.assertEqual(set(snap), {'total', 'hour', 'day', 'proxies', 'recent', 'quality'})
        self.assertEqual(set(snap['recent'][0]), {'at', 'kind', 'outcome', 'bytes_up', 'bytes_down'})
        self.assertEqual(set(snap['hour'][-1]), {'at', 'requests', 'errors', 'bytes_up', 'bytes_down'})
        self.assertEqual(len(snap['proxies']), 5)
        # Ten-second resolution: the window is the current bucket and 359 before it.
        self.assertEqual(snap['quality']['last_60m']['ok'], sum(t > ticks[-1] - 360 for t in ticks))
        self.assertEqual(snap['quality']['last_5m']['ok'], sum(t > ticks[-1] - 30 for t in ticks))
        self.assertNotIn('10.0.', json.dumps(snap['quality']))


class GatewayQualityEndpoint(WireCase):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        self.guard = self.enterContext(offline_network())

    async def answer(self, reply):
        async def upstream(reader, writer):
            await reader.readuntil(b'\r\n\r\n')
            if reply:
                writer.write(reply)
                await writer.drain()

        running, _ = await self.start_forwarder(upstream)
        reader, _ = await self.request(running, body=b'DATA')
        await asyncio.wait_for(reader.read(), 2)
        await self.assert_released(running)
        return running.traffic_snapshot()['quality']['last_5m']

    async def test_real_gateway_classifies_relayed_and_generated_replies(self):
        cases = [(OK, 'ok'), (b'HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n', 'destination'),
                 (CONTINUE + b'HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n', 'destination'),
                 (b'HTTP/1.1 407 Proxy Authentication Required\r\nContent-Length: 0\r\n\r\n', 'connection'),
                 (b'', 'unknown')]
        for reply, cause in cases:
            with self.subTest(cause=cause):
                window = await self.answer(reply)
                self.assertEqual({k: v for k, v in counts(window).items() if v}, {cause: 1})

    async def test_local_endpoint_reports_the_windows_without_addresses(self):
        async def upstream(reader, writer):
            self.fail('unexpected connection')

        running, proxy = await self.start_forwarder(upstream)
        running.pool.rows = []
        reader, _ = await self.request(running, body=b'DATA')
        self.assertIn(b' 502 ', await asyncio.wait_for(reader.read(), 2))
        await self.assert_released(running)
        home = self.enterContext(tempfile.TemporaryDirectory())
        server = ServerFixture(home)
        self.addCleanup(server.close)
        server.app.gateway = SimpleNamespace(gateway=running)
        self.addCleanup(setattr, server.app, 'gateway', None)
        response = await asyncio.to_thread(server.client.get, '/api/gateway/traffic')
        self.assertEqual(response.status_code, 200)
        quality = response.json()['pool']['quality']
        self.assertEqual(quality['resolution_seconds'], 10)
        for name, seconds in (('last_5m', 300), ('last_60m', 3600)):
            window = quality[name]
            self.assertEqual((window['seconds'], window['connection'], window['judged']), (seconds, 1, 1))
            self.assertEqual((window['complete'], window['status'], window['path_rate']), (False, 'insufficient', 0.0))
        self.assertNotIn(proxy, response.text.split('"proxies"')[0] + json.dumps(quality))
        self.assertNotIn('127.0.0.1', json.dumps(quality))


if __name__ == '__main__':
    unittest.main()
