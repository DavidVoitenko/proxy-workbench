"""Repeated local rows keep their denylist verdicts without repeated general parsing."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p, reputation


RULES = ('192.0.2.32/28', '2001:db8:30::/48', '192.0.2.22', '2001:db8:20::7',
         'http://192.0.2.18:8080', 'http://edge.invalid:8080')
BLOCKED = ('http://192.0.2.33:8080', 'socks5://[2001:db8:30::6]:1080',
           'http://192.0.2.22:8000', 'http://192.0.2.22:8001', 'http://[2001:db8:20::7]:80',
           'http://192.0.2.18:8080', 'http://edge.invalid:8080')
ALLOWED = ('http://192.0.2.18:8081', 'socks5://192.0.2.18:8080',
           'http://[2001:db8:20::6]:80', 'http://[2001:db8:20::6]:81',
           'http://edge.invalid:8081', 'https://edge.invalid:8080',
           'http://a.b.c.invalid:80')  # Three dots alone do not make a host an IPv4 address.


class CollectRuleParsing(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                          (socket, 'getaddrinfo'), (p.httpx, 'AsyncClient')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Local fixture')
        self.path = home / 'input.txt'
        (home / 'denylist.txt').write_text('\n'.join(RULES), encoding='utf-8')
        self.rules = p.load_local_denylist(home)
        self.assertEqual(self.rules.rules, len(RULES))

    async def collect(self, body, limit):
        self.path.write_bytes(body)
        return await p.collect(self.conn, [], [self.path], quiet=True, collection_id=self.group,
                               origin='import', allow_private_endpoints=True, denylist=self.rules,
                               max_items=limit, max_bytes=len(body), max_requests=0)

    async def test_canonical_repeats_after_cache_eviction_still_check_every_rule(self):
        rows = [f'http://[2001:db8::{i:x}]:8080' for i in range(1, 13)]
        body = ('\n'.join(rows * 2 + ['invalid'] * 2) + '\n').encode()
        visits = Counter()
        match = self.rules.match

        def observe(proxy):
            visits[proxy] += 1
            if proxy == rows[0] and visits[proxy] == 2:
                return 'proxy'
            return match(proxy)

        with patch.object(p, 'LOCAL_PARSE_CACHE', 4), patch.object(self.rules, 'match', observe), \
                patch.object(p, 'normalize_custom', wraps=p.normalize_custom) as parse:
            result = await self.collect(body, None)

        self.assertEqual(visits, Counter(rows * 2))
        self.assertEqual(parse.call_count, len(rows) + 2)
        source, = result['sources']
        self.assertEqual((source['rows'], source['blocked'], source['invalid']), (26, 1, 2))
        self.assertEqual((result['budget']['items'], result['budget']['bytes']), (len(rows), len(body)))
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, self.group)], rows)

    async def test_denied_addresses_can_evict_a_single_pending_member(self):
        rows = [ALLOWED[0], *BLOCKED[:4], ALLOWED[0]]
        body = ('\n'.join(rows) + '\n').encode()
        with patch.object(p, 'LOCAL_PARSE_CACHE', 4), \
                patch.object(p, 'normalize_custom', wraps=p.normalize_custom) as parse:
            result = await self.collect(body, None)

        self.assertEqual(parse.call_count, 5)
        self.assertEqual((result['raw_rows'], result['blocked'], result['budget']['items']), (6, 4, 1))
        self.assertEqual([row[0] for row in p.collection_candidates(self.conn, self.group)], [ALLOWED[0]])

    async def test_repeated_ipv4_ipv6_and_hostnames_preserve_per_row_verdicts(self):
        repeats = 128
        rows = [*BLOCKED, *ALLOWED, 'invalid']
        body = (('\n'.join(rows) + '\n') * repeats).encode()
        counts = Counter()
        match = self.rules.match
        matching = False

        def observe(proxy):
            nonlocal matching
            matching = True
            try:
                return match(proxy)
            finally:
                matching = False

        def counted(parse):
            def call(*args, **kwargs):
                # The input normalizer also uses ipaddress. Only count work
                # done inside the synchronous rule lookup.
                if matching:
                    counts[parse.__name__] += 1
                return parse(*args, **kwargs)
            return call

        with patch.object(self.rules, 'match', observe), \
                patch.object(reputation, 'urlsplit', counted(reputation.urlsplit)), \
                patch.object(reputation.ipaddress, 'ip_address', counted(reputation.ipaddress.ip_address)):
            result = await self.collect(body, len(ALLOWED))

        source, = result['sources']
        budget = result['budget']
        self.assertTrue(source['complete'])
        self.assertEqual((result['raw_rows'], source['rows']), (len(rows) * repeats,) * 2)
        self.assertEqual((source['blocked'], result['blocked']), (len(BLOCKED) * repeats,) * 2)
        self.assertEqual(source['invalid'], repeats)
        self.assertEqual((budget['requests'], budget['bytes'], budget['exhausted']), (0, len(body), []))
        self.assertEqual((budget['items'], result['unique']), (len(ALLOWED), len(ALLOWED)))
        duplicates = source['rows'] - source['invalid'] - source['blocked'] - budget['items']
        self.assertEqual(duplicates, (repeats - 1) * len(ALLOWED))
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, self.group)], ALLOWED)
        # Allow a cold parse per address and an extra IP parse for bracketed hosts.
        for parser in ('urlsplit', 'ip_address'):
            with self.subTest(parser=parser):
                self.assertLessEqual(counts[parser], 2 * (len(ALLOWED) + len(BLOCKED)), counts)

    async def test_blocked_exact_address_does_not_consume_the_last_slot_for_another_port(self):
        prefix = ('http://edge.invalid:8080\nhttp://edge.invalid:8081\n' * 64 +
                  'http://edge.invalid:8082\n').encode()
        result = await self.collect(prefix + b'http://edge.invalid:8080\n', 1)
        source, = result['sources']
        self.assertEqual((result['raw_rows'], result['blocked'], source['invalid']), (129, 64, 0))
        self.assertEqual(source['error'], 'SOURCE_ITEM_BUDGET')
        self.assertEqual(result['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual((result['budget']['bytes'], result['budget']['items']), (len(prefix), 1))
        self.assertEqual([row[0] for row in p.collection_candidates(self.conn, self.group)],
                         ['http://edge.invalid:8081'])
