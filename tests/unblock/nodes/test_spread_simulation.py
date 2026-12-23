"""Simulation and offline checks for spreading load, gentle renewals, backoff and country loading."""
from __future__ import annotations

import asyncio
from collections import Counter
import contextlib
import hashlib
import random
import tempfile
import unittest
from unittest import mock

import httpx

from proxy_workbench.unblock.connection import controller
from proxy_workbench.unblock.nodes import public_nodes, spread
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import Node, UnblockError
from proxy_workbench.unblock.service import countries as service_countries, service as service_module


def _public_node(index: int, name: str = '', source: str = 'public') -> Node:
    ip = f'45.{(index // 200) % 200 + 1}.{index % 200 + 1}.1'
    return Node.build(
        {'type': 'trojan', 'server': ip, 'port': 443, 'password': f'pw-{index}', 'sni': 'sni.example'},
        name or f'Node {index}',
        source,
    )


class SpreadSimulation(unittest.TestCase):
    def test_ten_thousand_devices_spread_across_three_hundred_similar_servers(self):
        rng = random.Random(20261223)
        good_nodes = [_public_node(i) for i in range(300)]
        slow_nodes = [_public_node(300 + i) for i in range(10)]
        good_keys = {node.key for node in good_nodes}
        slow_keys = {node.key for node in slow_nodes}
        results = [
            controller.Result(node, 80 + (i % 41)) for i, node in enumerate(good_nodes)
        ] + [
            controller.Result(node, 450 + i * 50) for i, node in enumerate(slow_nodes)
        ]

        picks = Counter()
        slow_picks = 0
        devices = 10_000
        fair = devices / len(good_nodes)
        for _ in range(devices):
            seed = rng.getrandbits(53) or 1
            chosen = controller.rank(results, seed=seed)[0].node.key
            if chosen in slow_keys:
                slow_picks += 1
            else:
                self.assertIn(chosen, good_keys)
                picks[chosen] += 1

        max_load = max(picks.values())
        min_load = min(picks.get(node.key, 0) for node in good_nodes)
        self.assertEqual(slow_picks, 0)
        self.assertGreater(min_load, 0)
        self.assertLessEqual(max_load, 3 * fair, f'max_load={max_load} fair={fair:.2f}')

    def test_own_servers_keep_exact_fastest_order(self):
        own = [
            _public_node(1, source='personal'),
            _public_node(2, source='personal'),
            _public_node(3, source='personal'),
        ]
        results = [
            controller.Result(own[0], 110),
            controller.Result(own[1], 80),
            controller.Result(own[2], 100),
        ]
        for seed in (1, 7, 42, 99999, 123456789):
            ranked = controller.rank(results, seed=seed)
            self.assertEqual([r.delay for r in ranked], [80, 100, 110])

    def test_cross_language_hash_vectors(self):
        # Fixed reference values matched in Java and Go tests.
        self.assertEqual(spread.good_limit(100), 200)
        self.assertEqual(spread.good_limit(300), 450)
        self.assertTrue(spread.is_good(150, 100))
        self.assertFalse(spread.is_good(201, 100))
        self.assertEqual(spread.jitter_seconds(None, 'lists'), 0)
        values = {spread.jitter_seconds(i, 'reserve', spread.JITTER_SECONDS) for i in range(1, 500)}
        self.assertTrue(all(0 <= v <= 1800 for v in values))
        self.assertGreater(len(values), 300)


class GentleChecks(unittest.TestCase):
    def setUp(self):
        public_nodes.reset_http_state()
        self.addCleanup(public_nodes.reset_http_state)

    def test_conditional_get_sends_validators_and_reuses_304(self):
        seen_headers = []
        calls = [0]

        class FakeResponse:
            def __init__(self, status_code, headers, body=b''):
                self.status_code = status_code
                self.headers = headers
                self._body = body

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def aiter_raw(self):
                if self._body:
                    yield self._body

        class FakeClient:
            def stream(self, method, url, headers=None, extensions=None):
                seen_headers.append(dict(headers or {}))
                calls[0] += 1
                if calls[0] == 1:
                    return FakeResponse(
                        200,
                        {'etag': '"v1"', 'last-modified': 'Wed, 23 Dec 2026 12:00:00 GMT'},
                        b'trojan://pw@45.1.1.1:443#one\n',
                    )
                return FakeResponse(304, {'etag': '"v1"'})

        fetch = public_nodes.fetcher(partial=True)
        url = httpx.URL('https://example.org/fresh.txt')
        first = asyncio.run(fetch._request(FakeClient(), url, {}, {}, bytearray()))
        second = asyncio.run(fetch._request(FakeClient(), url, {}, {}, bytearray()))
        self.assertEqual(bytes(first), b'trojan://pw@45.1.1.1:443#one\n')
        self.assertEqual(bytes(second), bytes(first))
        self.assertNotIn('If-None-Match', seen_headers[0])
        self.assertEqual(seen_headers[1].get('If-None-Match'), '"v1"')
        self.assertEqual(seen_headers[1].get('If-Modified-Since'), 'Wed, 23 Dec 2026 12:00:00 GMT')

    def test_backoff_skips_throttled_host_and_uses_mirror(self):
        source = public_nodes.Source(
            id='test-backoff',
            url='https://busy.example/fresh.txt',
            format='links',
            homepage='https://busy.example/',
            checked='2026-12-23',
            mirrors=('https://mirror.example/fresh.txt',),
        )
        asked = []

        async def fetch(url):
            asked.append(url)
            if 'busy.example' in url:
                raise UnblockError('source_http_error', 429)
            return b'trojan://pw@45.10.1.1:443?sni=a.example#ok\n'

        with mock.patch.object(public_nodes, 'NEXT_MIRROR', 0.05):
            first = asyncio.run(public_nodes.collect(fetch, consent=True, sources=[source]))
            self.assertEqual(len(first.nodes), 1)
            self.assertTrue(public_nodes.backed_off('busy.example'))
            asked.clear()
            second = asyncio.run(public_nodes.collect(fetch, consent=True, sources=[source]))
            self.assertEqual(len(second.nodes), 1)
            self.assertEqual(asked, ['https://mirror.example/fresh.txt'])


class CountryFileLoading(unittest.TestCase):
    def test_fresh_country_mirrors_match_fresh(self):
        src = public_nodes.fresh_country('de')
        self.assertEqual(src.url, 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/servers/DE.txt')
        self.assertEqual(len(src.mirrors), 2)
        self.assertIn('raw.githack.com', src.mirrors[0])
        self.assertIn('cdn.jsdelivr.net', src.mirrors[1])
        with self.assertRaises(UnblockError):
            public_nodes.fresh_country('bad')

    def test_read_country_loads_when_few_and_respects_consent_and_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = service_module.Service(tmp)
            try:
                de_node = _public_node(1, name='🇩🇪 Germany 90 ms')
                fr_node = _public_node(2, name='🇫🇷 France 95 ms')
                calls = []

                async def fake_collect(fetch, *, consent, sources=None, limit=0, **kwargs):
                    calls.append((consent, [s.id for s in sources or ()], limit))
                    return public_nodes.Collected((de_node, fr_node), (public_nodes.Report('c', 'ok', None, 2, {}),))

                with mock.patch.object(public_nodes, 'collect', fake_collect):
                    added = svc.loop.run(svc.lists.read_country('DE', strict=True))
                self.assertTrue(added)
                self.assertEqual(calls, [(True, ['proxy-workbench-country-de'], 400)])
                self.assertEqual([n.key for n in svc.lists.nodes], [de_node.key])
                # Second call inside cooldown does not ask again.
                with mock.patch.object(public_nodes, 'collect', fake_collect):
                    added_again = svc.loop.run(svc.lists.read_country('DE', strict=True))
                self.assertFalse(added_again)
                self.assertEqual(len(calls), 1)
            finally:
                svc.close()


if __name__ == '__main__':
    unittest.main()
