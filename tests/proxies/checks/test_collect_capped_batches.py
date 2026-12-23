"""Capped remote collection with synthetic HTTP responses and a real SQLite store."""
import asyncio
from contextlib import asynccontextmanager
from itertools import count
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate


def address(i):
    return f'http://192.0.2.1:{10000 + i}'


class CappedCollectionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = p.open_db(home / 'collect.sqlite3')
        self.addCleanup(self.conn.close)
        self.group = db.create_collection(self.conn, 'Synthetic')
        self.clock = count(1_800_000_000).__next__
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))

    async def collect(self, bodies, cap, kind='http'):
        plans = [p.SourcePlan(key, 'https://source.invalid/' + key, kind) for key in bodies]

        @asynccontextmanager
        async def stream(client, url, *args, **kwargs):
            await asyncio.sleep(0)  # all sources start before the first response
            body = bodies[url.rsplit('/', 1)[-1]]
            yield httpx.Response(304 if body is None else 200, content=body or b'',
                                 headers={'ETag': '"fixture"'}, request=httpx.Request('GET', url))

        with patch.object(p, '_source_stream', stream):
            return await p.collect(self.conn, plans, [], collection_id=self.group, quiet=True,
                                   max_items=cap, now=self.clock, denylist=p.Denylist(proxies=[address(9999)]))

    def members(self):
        return [r[0] for r in p.collection_candidates(self.conn, self.group)]

    def links(self):
        return {(source, proxy): stamp for source, proxy, stamp in self.conn.execute(
            'SELECT s.source_id,e.canonical,s.last_seen_at FROM membership_source s '
            'JOIN endpoints e ON e.id=s.endpoint_id WHERE s.collection_id=?', (self.group,))}

    async def test_only_new_members_spend_slots_across_overlapping_sources(self):
        for i in (1, 3, 6, 8):
            add_candidate(self.conn, address(i), collection_id=self.group)
        add_candidate(self.conn, address(2))  # known globally, new to this collection
        first = [1, 2, 3, 2, 9999, 4, 1]
        second = [4, 3, 5, 6, 5, 7, 8]
        bodies = {key: ('bad\n' + '\n'.join(map(address, ids))).encode()
                  for key, ids in [('first', first), ('second', second)]}
        with patch.object(p, 'COLLECT_WRITE_BATCH', 3):
            report = await self.collect(bodies, 3)
        self.assertEqual(report['budget']['items'], 3)
        self.assertEqual(report['budget']['exhausted'], ['SOURCE_ITEM_BUDGET'])
        self.assertEqual(self.members(), list(map(address, (1, 2, 3, 4, 5, 6, 8))))
        self.assertEqual([r[0] for r in p.collection_candidates(self.conn, db.PUBLIC_COLLECTION_ID)], [address(2)])
        rows = {r['source_id']: r for r in report['sources']}
        for key, ids, duplicates, blocked in [('first', [1, 2, 3, 4], 2, 1), ('second', [4, 3, 5, 6], 1, 0)]:
            row = rows[key]
            self.assertEqual((row['accepted'], row['new'], row['rejected'], row['duplicate'], row['blocked']),
                             (4, 1, 1, duplicates, blocked))
            links = self.links()
            self.assertEqual({proxy for source, proxy in links if source == key}, set(map(address, ids)))
            stamps = [links[key, address(i)] for i in ids]
            self.assertEqual(stamps, sorted(set(stamps)))
        self.assertTrue(rows['first']['generation_id'])
        self.assertIsNone(rows['second']['generation_id'])
        self.assertEqual(rows['second']['error'], 'SOURCE_ITEM_BUDGET')
        self.assertEqual(dict(self.conn.execute('SELECT source_id,accepted FROM source_observation')),
                         {'first': 4, 'second': 4})

    async def test_repeated_list_and_304_read_membership_in_batches(self):
        proxies = list(map(address, range(1000)))
        body = '\n'.join(proxies + proxies).encode()
        self.conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, 64)
        reads = []
        self.conn.set_trace_callback(lambda sql: reads.append(sql[:80]) if sql.startswith('SELECT') else None)
        try:
            initial = await self.collect({'list': body}, len(proxies))
            repeat = await self.collect({'list': body}, 1)
            before = self.links()
            replay = await self.collect({'list': None}, 1)
        finally:
            self.conn.set_trace_callback(None)
        self.assertEqual([r['budget']['items'] for r in (initial, repeat, replay)], [1000, 0, 0])
        self.assertEqual(repeat['sources'][0]['duplicate'], 1000)
        self.assertTrue(replay['sources'][0]['served_from_cache'])
        self.assertEqual(self.links(), before)
        self.assertEqual(self.members(), proxies)
        self.assertLess(len(reads), 200)

        # Replay follows endpoint ID order. Restore only the first missing
        # member and retain the original dates for all surviving links.
        ordered = sorted(proxies, key=db.endpoint_id)
        first, excess = ordered[20], ordered[-4]
        for proxy in (first, excess):
            db.remove_member(self.conn, self.group, db.endpoint_id(proxy))
        capped = await self.collect({'list': None}, 1)
        self.assertEqual(capped['budget']['items'], 1)
        self.assertEqual(capped['sources'][0]['error'], 'SOURCE_ITEM_BUDGET')
        self.assertEqual(self.members(), sorted(set(proxies) - {excess}))
        links = self.links()
        self.assertEqual(links['list', ordered[0]], before['list', ordered[0]])

    async def test_document_metadata_and_protocol_expansion_stop_at_first_excess(self):
        add_candidate(self.conn, address(1), collection_id=self.group)
        body = json.dumps([dict(ip='192.0.2.1', port=10000+i, country='DE', protocols=protocols)
                           for i, protocols in [(1, ['http']), (2, ['http']), (2, ['http']),
                                                (3, ['http', 'socks5']), (4, ['http'])]]).encode()
        report = await self.collect({'doc': body}, 2, kind='json-records')
        row, = report['sources']
        self.assertEqual((row['accepted'], row['new'], row['duplicate'], row['error']),
                         (3, 2, 1, 'SOURCE_ITEM_BUDGET'))
        self.assertEqual(self.members(), list(map(address, (1, 2, 3))))
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT country,source FROM candidate_meta')],
                         [('DE', 'doc')] * 3)
