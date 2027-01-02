"""TCP interception detection with synthetic answers and loopback sockets only."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import ipaddress
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from proxy_workbench.base import i18n
from proxy_workbench.proxies.checks import engine, run
from proxy_workbench.proxies.checks.open_network import (
    CANARY_PROXIES, CANARY_TIMEOUT_S, check_open_network, has_public_candidates, warning_text,
)
from tests.proxies.checks.test_prefilter import config
from tests.support.workbench_support import add_candidates


class OpenNetworkTests(unittest.IsolatedAsyncioTestCase):
    def test_test_addresses_belong_to_nobody_and_use_the_ports_of_proxies(self):
        nobody = [ipaddress.ip_network(item) for item in ('192.0.2.0/24', '198.51.100.0/24', '203.0.113.0/24')]
        parts = [urlsplit(proxy) for proxy in CANARY_PROXIES]
        for part, network in zip(parts, nobody, strict=True):
            self.assertIn(ipaddress.ip_address(part.hostname), network)
        self.assertEqual([part.port for part in parts], [80, 8080, 3128])

    def test_candidate_hosts(self):
        self.assertFalse(has_public_candidates([]))
        self.assertFalse(has_public_candidates([
            'http://127.0.0.1:80', 'socks5://127.0.0.2:1080', 'http://[::1]:80',
            'http://localhost:8080', 'LOCALHOST.:80', 'http://0.0.0.0:9', 'http://[::]:9',
            'http://[::ffff:127.0.0.1]:9',
        ]))
        for host in ('proxy.invalid', '192.0.2.42', '[2001:db8::1]', '10.0.0.1'):
            self.assertTrue(has_public_candidates(['http://localhost:80', f'http://{host}:80']))

    async def test_threshold_and_advice(self):
        for opened in (3, 2, 1, 0):
            with self.subTest(opened=opened):
                async def reach(proxy, timeout):
                    return proxy in CANARY_PROXIES[:opened]

                result = await check_open_network(reach)
                self.assertEqual(result['tested'], 3)
                self.assertEqual(result['opened'], opened)
                self.assertIs(result['detected'], opened >= 2)
                self.assertIs(result['prefilter_disabled'], opened >= 2)
                expected = ('portal', 'interception', 'prefilter_off', 'another_network') if opened >= 2 else ()
                self.assertEqual(result['advice_codes'], expected)

    async def test_errors_and_truthy_non_booleans_do_not_count(self):
        async def reach(proxy, timeout):
            if proxy == CANARY_PROXIES[0]:
                raise OSError
            if proxy == CANARY_PROXIES[1]:
                raise TimeoutError
            return 1

        result = await check_open_network(reach)
        self.assertEqual((result['tested'], result['opened']), (3, 0))
        self.assertFalse(result['detected'])

    async def test_custom_canaries_run_concurrently(self):
        started = []
        ready = asyncio.Event()

        async def reach(proxy, timeout):
            started.append((proxy, timeout))
            if len(started) == 2:
                ready.set()
            await ready.wait()
            return proxy == 'a'

        async with asyncio.timeout(2):
            result = await check_open_network(reach, canaries=('a', 'b'), timeout=.25, threshold=1)
        self.assertTrue(result['detected'])
        self.assertCountEqual(started, [('a', .25), ('b', .25)])

    def test_warning_in_both_languages(self):
        for lang, counts in [('ru', '2 из 3'), ('en', '2 of 3')]:
            with patch.object(i18n, 'LANG', lang):
                warning = warning_text({'opened': 2, 'tested': 3})
                for part in (counts, 'TCP', 'Wi-Fi', 'VPN', '--prefilter 0'):
                    self.assertIn(part, warning)


class ScanOpenNetworkTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.db = engine.open_db(Path(folder) / 'db.sqlite3')
        self.addCleanup(self.db.close)
        # Reserve without listening. Any full probe of these addresses
        # proves the quick filter did not discard them.
        self.closed = []
        for _ in range(28):
            sock = self.enterContext(socket.socket())
            sock.bind(('127.0.0.1', 0))
            self.closed.append(f'http://127.0.0.1:{sock.getsockname()[1]}')
        self.candidates = self.closed[:25]
        add_candidates(self.db, ((proxy,) for proxy in self.candidates))
        self.db.commit()
        self.probed = []
        self.state = {}
        self.events = []
        self.stderr = io.StringIO()

    async def probe(self, proxy, cfg, rate):
        self.probed.append(proxy)
        samples = [dict(ok=True, ms=5, target=0, attempt=1, status=200, error=None, bytes=1)]
        return engine.summarize(proxy, samples, cfg)

    async def scan(self, *, prefilter=8, prefilter_timeout=.5, progress=True, **kwargs):
        loop = asyncio.get_running_loop()
        previous = loop.slow_callback_duration
        loop.slow_callback_duration = 10.0
        try:
            with redirect_stdout(io.StringIO()), redirect_stderr(self.stderr):
                await engine.scan(self.db, config(), probe=self.probe, rate=0, workers=4, max_per_host=4,
                                  progress=progress, on_progress=self.events.append, run_state=self.state,
                                  prefilter=prefilter, prefilter_timeout=prefilter_timeout, **kwargs)
        finally:
            loop.slow_callback_duration = previous

    async def test_open_listeners_disable_only_the_quick_stage(self):
        canaries = []
        for _ in range(3):
            server = await asyncio.start_server(lambda reader, writer: writer.close(), '127.0.0.1', 0)
            await self.enterAsyncContext(server)
            canaries.append(f'http://127.0.0.1:{server.sockets[0].getsockname()[1]}')
        with patch.object(engine, '_check_budgets', wraps=engine._check_budgets) as budgets:
            await self.scan(canary_proxies=canaries)
        self.assertEqual(budgets.call_args.kwargs['connects'], 0)
        self.assertCountEqual(self.probed, self.candidates)
        info = self.state['open_network']
        self.assertTrue(info['prefilter_disabled'])
        self.assertEqual(info['opened'], 3)
        self.assertEqual(self.stderr.getvalue(), warning_text(info) + '\n')
        self.assertGreaterEqual(len(self.events), 2)
        for event in self.events:
            self.assertEqual(event['open_network'], info)
        self.assertEqual((self.events[-1]['unreachable'], self.events[-1]['passed']), (0, 25))

    async def test_closed_canaries_keep_the_quick_stage_and_stay_silent(self):
        with patch.object(engine, 'reachable', wraps=engine.reachable) as reach:
            await self.scan(canary_proxies=self.closed[25:])
        self.assertEqual(reach.await_count, 28)
        self.assertEqual(self.probed, [])
        self.assertEqual(self.events[-1]['unreachable'], 25)
        self.assertNotIn('open_network', self.state)
        for event in self.events:
            self.assertNotIn('open_network', event)
        self.assertEqual(self.stderr.getvalue(), '')

    async def test_loopback_small_and_unfiltered_scans_skip_canaries(self):
        with patch.object(run, 'check_open_network') as check:
            await self.scan()
            await self.scan(recheck=True, canary_proxies=self.closed[25:], canary_min_candidates=26)
            await self.scan(recheck=True, canary_proxies=self.closed[25:], prefilter=0)
        check.assert_not_awaited()
        self.assertCountEqual(self.probed, self.candidates)

    async def test_public_sample_uses_default_canaries_with_capped_timeout(self):
        add_candidates(self.db, [('http://192.0.2.42:80',)])
        self.db.commit()
        with patch.object(engine, 'reachable', return_value=True) as reach:
            await self.scan(prefilter_timeout=3, progress=False)
        self.assertCountEqual([call.args for call in reach.await_args_list],
                              [(proxy, CANARY_TIMEOUT_S) for proxy in CANARY_PROXIES])
        self.assertTrue(self.state['open_network']['detected'])
        self.assertEqual(self.stderr.getvalue(), '')
        self.assertEqual(len(self.probed), 26)

    async def test_diagnostic_failure_keeps_the_quick_stage(self):
        with patch.object(run, 'check_open_network', side_effect=RuntimeError) as check:
            await self.scan(canary_proxies=self.closed[25:])
        self.assertEqual(check.await_args.kwargs['timeout'], .5)
        self.assertEqual(self.events[-1]['unreachable'], 25)
        self.assertNotIn('open_network', self.state)
        self.assertEqual(self.stderr.getvalue(), '')
