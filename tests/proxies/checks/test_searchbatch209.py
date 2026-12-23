"""Private pages interleaved with other local addresses, including live rereads."""
import asyncio
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.integrations.proxybroker import queue as proxybroker
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_match_poll170 as fixture
from tests.support.workbench_support import store_result


class InterleavedCollection(unittest.TestCase):
    member = fixture.MatchPolling.member
    poll = fixture.MatchPolling.poll

    def setUp(self):
        fixture.MatchPolling.setUp(self)
        self.now = int(time.time())
        self.conn.execute('BEGIN')
        self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
        self.addresses = []
        for n in range(10000):
            address = f'http://192.0.2.2:{10000+n}'
            endpoint = db.upsert_endpoint(self.conn, address)
            self.conn.execute("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')", (address,))
            if n % 10 == 0:
                db.add_member(self.conn, self.group, endpoint, origin='import', now=self.now - 10)
                self.addresses.append(address)
                if n < 1500 or n == 9990:
                    row = dict(endpoint_id=endpoint, checked_at=self.now - 5, valid_until=self.now + 600,
                               check_passed=True, min_target_reliability=1)
                    store_result(self.conn, ('saved', address, row), collection_id=self.group)
        db.ensure_observation_lookup(self.conn)
        self.conn.commit()

    def change(self, offset):
        ids = [db.endpoint_id(address) for address in self.addresses[offset:offset+4]]
        self.conn.execute('BEGIN')
        self.conn.execute("UPDATE membership SET origin='public' WHERE endpoint_id=?", (ids[0],))
        self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'none',2)",
                          (ids[1],))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE endpoint_id=?",
                          (self.now - 1, ids[2]))
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.proxy','other') WHERE endpoint_id=?",
                          (ids[3],))
        self.conn.commit()

    def test_http_reread_refills_prefix_before_checking_deadlines(self):
        options = dict(protocol='http', countries='NL', max_items=64, want=64)
        steps = []
        connect = self.service.connection

        def measured(**kwargs):
            conn = connect(**kwargs)
            conn.set_progress_handler(lambda: steps.append(1) or 0, 1000)
            return conn

        with patch.object(proxytool, '_prefer_protocol_index', side_effect=AssertionError('catalogue probe')):
            with patch.object(self.service, 'connection', measured):
                first = self.poll(**options)
            # Even without a membership sort, a protocol GLOB can walk
            # all 10,000 keys while looking for the end of the first page.
            self.assertLess(len(steps), 75)
            self.assertEqual([x['proxy'] for x in first.json()['items']], self.addresses[:64])
            tag = first.headers['etag']
            self.poll(tag, 304, **options)
            self.change(30)
            current = self.poll(tag, **options)
            answer = current.json()
            self.assertEqual((answer['eligible'], answer['found']), (64, 62))
            self.assertEqual([x['proxy'] for x in answer['items']], self.addresses[:30] + self.addresses[34:66])
            self.now += 600
            self.assertEqual(self.poll(current.headers['etag'], **options).json()['items'], [])

    def test_broker_rechecks_the_second_range_after_partial_delivery(self):
        async def run():
            source = proxybroker.PrivateCollection(self.home, self.group, 1, 'saved', 1)
            queue = asyncio.Queue(1)
            broker = proxybroker.Broker(queue, source=source, confirm_owner=True)
            task = asyncio.create_task(broker.grab(['NL'], 100))
            seen = []
            while (row := await queue.get()) is not None:
                if not seen:
                    self.change(94)
                seen.append(str(row))
            await task
            self.assertEqual(seen, self.addresses[:94] + self.addresses[98:104])

        with patch.object(proxytool, '_prefer_protocol_index', side_effect=AssertionError('catalogue probe')):
            asyncio.run(asyncio.wait_for(run(), 5))

    def test_rare_country_continues_beyond_both_ranges(self):
        self.conn.execute("UPDATE candidate_meta SET country='DE'")
        # With cap 5 the ranges end at offsets 20 and 8213.
        expected = [self.addresses[i] for i in (0, 2, 3, 999)]
        self.conn.executemany("UPDATE candidate_meta SET country='NL' WHERE proxy=?", [(x,) for x in expected])
        self.conn.commit()
        answer = self.poll(protocol='http', countries='NL', max_items=5, want=5).json()
        self.assertEqual(answer['eligible'], len(expected))
        self.assertEqual([x['proxy'] for x in answer['items']], expected)
