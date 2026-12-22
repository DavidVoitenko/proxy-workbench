"""A fast check must not mistake a jammed router for dead proxies."""
import asyncio
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from proxy_workbench import connect_pace
from proxy_workbench import proxytool as p
from tests.workbench_support import add_candidates


def config():
    return dict(version=2, targets=[dict(url='http://service.invalid/', method='GET', statuses=[200], headers={},
                                         contains=None, sha256=None)], attempts=1, timeout=1, max_bytes=1024)


class Router:
    """Carries some new connections a second. Loses the rest, like a home router."""

    def __init__(self, live, per_second):
        self.live, self.per_second = live, per_second
        self.began, self.lost, self.most, self.now = [], 0, 0, 0

    async def reach(self, proxy, timeout):
        now = time.monotonic()
        self.began = [at for at in self.began if at > now - 1] + [now]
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


class ConnectPaceTests(unittest.IsolatedAsyncioTestCase):
    async def scan(self, proxies, router, probe=None, **options):
        rows = {}

        async def answer(proxy, cfg, rate):
            return p.summarize(proxy, [dict(ok=True, ms=5, target=0, attempt=1, status=200, error=None, bytes=1)], cfg)

        with tempfile.TemporaryDirectory() as folder:
            db = p.open_db(Path(folder) / 'db.sqlite3')
            try:
                add_candidates(db, ((proxy,) for proxy in proxies))
                db.commit()
                with mock.patch.object(p, 'reachable', router.reach):
                    await p.scan(db, config(), rate=0, probe=probe or answer, progress=False, min_success=1,
                                 prefilter_timeout=1, **options)
                rows = {proxy: json.loads(payload) for proxy, payload
                        in db.execute('SELECT proxy, payload FROM results')}
            finally:
                db.close()
        return rows

    async def test_a_jammed_router_does_not_bury_live_proxies(self):
        proxies = [f'http://11.0.{i // 250}.{i % 250 + 1}:8080' for i in range(500)]
        live = set(proxies[::2])
        router = Router(live, per_second=90)
        rows = await self.scan(proxies, router, workers=64, prefilter=256)
        self.assertEqual(len(rows), 500)
        found = {proxy for proxy, row in rows.items() if row.get('successes')}
        self.assertGreaterEqual(len(found), len(live) * 0.97)
        self.assertLessEqual(found, live)

    async def test_connects_wait_beside_the_checks_and_not_instead_of_them(self):
        proxies = [f'http://127.0.0.{i + 1}:8080' for i in range(80)]
        router = Router(set(), per_second=10_000)
        rows = await self.scan(proxies, router, workers=4, prefilter=40)
        self.assertEqual(len(rows), 80)
        self.assertGreater(router.most, 30)
        self.assertLessEqual(router.most, 40)

    async def test_a_check_broken_by_the_network_is_asked_again(self):
        asked = []

        async def probe(proxy, cfg, rate):
            asked.append(proxy)
            first = len(asked) == 1
            if first:
                rate.pace._bad_until = time.monotonic()
            sample = dict(ok=not first, ms=5, target=0, attempt=1, status=None if first else 200,
                          error='CONNECT_TIMEOUT' if first else None, bytes=1)
            return p.summarize(proxy, [sample], cfg)

        proxy = 'http://11.0.0.1:8080'
        rows = await self.scan([proxy], Router({proxy}, 100), probe, workers=2, prefilter=2)
        self.assertEqual(asked, [proxy, proxy])
        self.assertEqual(rows[proxy]['successes'], 1)

    async def test_witnesses_that_left_do_not_stop_the_search(self):
        gone = set()

        async def reach(proxy, timeout):
            return proxy not in gone

        pace = connect_pace.ConnectPace(reach)
        names = [f'http://11.0.1.{i}:80' for i in range(1, 9)]
        for name in names:
            pace.answered(name)
        with mock.patch.multiple(connect_pace, ROUND_S=0.01, RECOVERY_S=0.1):
            for _ in range(3):
                self.assertFalse(await pace.lost(time.monotonic()))
            gone.update(names)
            self.assertTrue(await pace.lost(time.monotonic()))
            self.assertFalse(await pace.lost(time.monotonic()))
        self.assertEqual(pace.losses, 1)

    def test_local_addresses_need_no_pace(self):
        self.assertFalse(connect_pace.passes_router('http://192.168.1.5:3128'))
        self.assertFalse(connect_pace.passes_router('socks5://[::1]:1080'))
        self.assertTrue(connect_pace.passes_router('socks5://8.8.8.8:1080'))
        self.assertTrue(connect_pace.passes_router('http://proxy.example:80'))


if __name__ == '__main__':
    unittest.main()
