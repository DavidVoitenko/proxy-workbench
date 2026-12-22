"""A fast check on a line that carries only so many new connections, and the order in which a search asks."""
import asyncio
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from proxy_workbench import pace
from proxy_workbench import proxytool as p
from tests.workbench_support import add_candidates


def config():
    return dict(version=2, targets=[dict(url='http://service.invalid/', method='GET', statuses=[200], headers={},
                                         contains=None, sha256=None)], attempts=1, timeout=1, max_bytes=1024)


class Router:
    """Carries some new connections a second. Loses the rest, like a home router."""

    def __init__(self, live, per_second):
        self.live, self.per_second = live, per_second
        self.began, self.lost, self.most, self.now, self.fastest = [], 0, 0, 0, 0

    async def reach(self, proxy, timeout):
        now = time.monotonic()
        self.began = [at for at in self.began if at > now - 1] + [now]
        self.fastest = max(self.fastest, len(self.began))
        self.now += 1
        self.most = max(self.most, self.now)
        try:
            await asyncio.sleep(0.02)
            if len(self.began) > self.per_second:
                self.lost += 1
                return False
            if proxy not in self.live:
                await asyncio.sleep(0.4)
                return False
            return True
        finally:
            self.now -= 1


class QuickCheckTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pace = pace.Pace()
        self.pace._watch = lambda: None
        patch = mock.patch.object(pace, 'CURRENT', self.pace)
        patch.start()
        self.addCleanup(patch.stop)

    async def scan(self, proxies, router, probe=None, **options):
        rows = {}

        async def answer(proxy, cfg, rate):
            return p.summarize(proxy, [dict(ok=True, ms=5, target=0, attempt=1, status=200, error=None, bytes=1)], cfg)

        with tempfile.TemporaryDirectory() as folder:
            db = p.open_db(Path(folder) / 'db.sqlite3')
            try:
                add_candidates(db, ((proxy,) for proxy in proxies))
                db.commit()
                with mock.patch.object(p, 'reachable', router.reach if router else p.reachable):
                    await p.scan(db, config(), rate=0, probe=probe or answer, progress=False,
                                 prefilter_timeout=1, **dict(dict(min_success=1), **options))
                rows = {proxy: json.loads(payload) for proxy, payload
                        in db.execute('SELECT proxy, payload FROM results')}
            finally:
                db.close()
        return rows

    async def test_a_spent_budget_ends_also_the_wait_for_a_turn(self):
        """In the middle of the queue: the others are neither dialled nor judged, and stay for the next run."""
        proxies, dialled = [f'http://11.0.{i // 250}.{i % 250 + 1}:8080' for i in range(600)], []

        async def connect(dial, check=None):
            await self.pace.turn(check=check)
            dialled.append(1)
            return True
        self.pace.connect, self.pace.rate = connect, 60
        rows = await self.scan(proxies, None, workers=32, prefilter=512, max_bytes=60)
        self.assertGreaterEqual(len(rows), 60)
        self.assertLess(len(dialled), 200)

    async def scan_through(self, router, proxies, **options):
        """The real connects of the pace, carried or lost by this router."""
        async def open_connection(host, port, **_):
            if not await router.reach(f'http://{host}:{port}', 1):
                await asyncio.sleep(9)
            return None, mock.Mock(get_extra_info=lambda name: None)

        def knock(addresses, timeout):
            free = len(router.began) <= router.per_second
            return {name: ('open', .02) if free else ('silent', timeout) for name in addresses}
        with mock.patch.object(pace.asyncio, 'open_connection', open_connection), mock.patch.object(pace, 'knock', knock):
            return await self.scan(proxies, None, **options)

    async def test_a_jammed_router_does_not_bury_live_proxies(self):
        proxies = [f'http://11.0.{i // 250}.{i % 250 + 1}:8080' for i in range(300)]
        live = set(proxies[::2])
        rows = await self.scan_through(Router(live, per_second=50), proxies, workers=64, prefilter=256)
        self.assertEqual(len(rows), 300)
        found = {proxy for proxy, row in rows.items() if row.get('successes')}
        self.assertGreaterEqual(len(found), len(live) * 0.97)
        self.assertLessEqual(found, live)

    async def test_a_line_without_a_limit_is_not_searched_for_one(self):
        """At 100 new connections a second a home line lost half of the others."""
        proxies = [f'http://11.0.{i // 250}.{i % 250 + 1}:8080' for i in range(500)]
        router = Router(set(proxies[::2]), per_second=10_000)
        await self.scan_through(router, proxies, workers=64, prefilter=512)
        self.assertLess(router.fastest, 95 + pace.RATE_MOST / 2, 'half a second may be saved up')
        self.assertLessEqual(self.pace.rate, pace.RATE_MOST)

    async def test_connects_wait_beside_the_checks_and_not_instead_of_them(self):
        proxies = [f'http://127.0.0.{i + 1}:8080' for i in range(80)]
        router = Router(set(), per_second=10_000)
        rows = await self.scan(proxies, router, workers=4, prefilter=40)
        self.assertEqual(len(rows), 80)
        self.assertGreater(router.most, 30)
        self.assertLessEqual(router.most, 40)

    async def test_many_ports_of_the_last_host_do_not_hold_the_queue(self):
        proxies = [f'http://11.0.0.1:{port}' for port in range(8000, 8009)]
        now, most = [0], [0]

        async def probe(proxy, cfg, rate):
            now[0] += 1
            most[0] = max(most[0], now[0])
            await asyncio.sleep(0.05)
            now[0] -= 1
            return p.summarize(proxy, [dict(ok=True, ms=5, target=0, attempt=1, status=200, error=None, bytes=1)], cfg)

        for more, expected in ((0, 1), (3, 4)):
            most[0] = 0
            await self.scan(proxies, None, probe, workers=16, more_ports=more)
            self.assertEqual(most[0], expected)

    async def test_a_search_takes_socks4_last(self):
        seen = []

        async def probe(proxy, cfg, rate):
            seen.append(proxy.partition(':')[0])
            return p.summarize(proxy, [dict(ok=False, ms=5, target=0, attempt=1, status=404, error='HTTP_404',
                                            bytes=1)], cfg)

        names = [f'{scheme}://11.0.{n}.1:80' for n in range(12) for scheme in ('socks4', 'socks5')]
        names = [name.replace('socks4://11.0.', 'socks4://11.1.') for name in names]
        await self.scan(names, None, probe, workers=1, want=3)
        self.assertEqual(seen, ['socks5'] * 12 + ['socks4'] * 12)

    async def test_a_search_asks_the_last_time_after_a_pause(self):
        plans = {'socks5://11.0.0.1:80': [1, 1, 1], 'socks5://11.0.0.2:80': [1, 1, 0, 0],
                 'socks5://11.0.0.3:80': [1, 0, 1, 1], 'socks5://11.0.0.4:80': [1, 0, 0]}
        asked = {proxy: [] for proxy in plans}

        async def once(proxy, target, cfg, rate):
            ok = bool(plans[proxy][len(asked[proxy])])
            asked[proxy].append(time.monotonic())
            return dict(ok=ok, ms=5, status=200 if ok else 404, error=None if ok else 'HTTP_404', bytes=1)

        async def probe(proxy, cfg, rate):
            return await p.check_proxy(proxy, cfg, rate)

        cfg = dict(config(), attempts=3, fail_fast=dict(min_success=2 / 3))
        with mock.patch.object(p, 'request_once', once), mock.patch(__name__ + '.config', lambda: cfg):
            rows = await self.scan(plans, None, probe, workers=4, want=9, settle_s=0.3, min_success=2 / 3)
        self.assertEqual({proxy: len(at) for proxy, at in asked.items()},
                         {proxy: len(plan) for proxy, plan in plans.items()})
        for proxy in list(plans)[:3]:
            self.assertGreaterEqual(asked[proxy][-1] - asked[proxy][0], 0.28)
        good = {proxy for proxy, row in rows.items() if row['min_target_reliability'] >= 2 / 3}
        self.assertEqual(good, {'socks5://11.0.0.1:80', 'socks5://11.0.0.3:80'})

    async def test_a_check_broken_by_the_network_is_asked_again(self):
        asked = []

        async def probe(proxy, cfg, rate):
            asked.append(proxy)
            first = len(asked) == 1
            if first:
                self.pace._troubles.append([time.monotonic(), time.monotonic() + 9])     # The line was lost meanwhile.
                self.pace._troubles[-1][1] = time.monotonic()
            sample = dict(ok=not first, ms=5, target=0, attempt=1, status=None if first else 200,
                          error='CONNECT_TIMEOUT' if first else None, bytes=1)
            return p.summarize(proxy, [sample], cfg)

        proxy = 'http://11.0.0.1:8080'
        rows = await self.scan([proxy], Router({proxy}, 100), probe, workers=2, prefilter=2)
        self.assertEqual(asked, [proxy, proxy])
        self.assertEqual(rows[proxy]['successes'], 1)

    async def test_a_finished_search_does_not_wait_for_the_queue(self):
        stopped = asyncio.Event()

        class Over(Exception):
            pass

        def check():
            if stopped.is_set():
                raise Over
        self.pace.rate = 5
        waiting = [asyncio.create_task(self.pace.turn(check=check)) for _ in range(300)]
        await asyncio.sleep(0.05)
        stopped.set()
        async with asyncio.timeout(1):
            ended = await asyncio.gather(*waiting, return_exceptions=True)
        self.assertGreater(sum(isinstance(end, Over) for end in ended), 270)


if __name__ == '__main__':
    unittest.main()
