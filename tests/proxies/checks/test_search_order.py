"""A search for a few proxies starts with the addresses that are most likely to work."""
import asyncio
from pathlib import Path
import tempfile
import time
import unittest

from proxy_workbench.base.storage import db as schema
from proxy_workbench.proxies.jobs import overlap
from proxy_workbench.proxies.checks import engine as p
from proxy_workbench.proxies.sources import catalog as source_catalog
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate


class SearchOrderTest(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.db = p.open_db(Path(self.enterContext(tempfile.TemporaryDirectory())) / 'proxies.sqlite3')
        self.addCleanup(self.db.close)

    def listed(self, address, lists, age=0, late=0):
        add_candidate(self.db, address, collection_id=schema.PUBLIC_COLLECTION_ID)
        now = time.time() - age
        self.db.executemany('INSERT INTO membership_source VALUES (?,?,?,?,?,?)', [
            (schema.PUBLIC_COLLECTION_ID, schema.endpoint_id(address), name, 'public', now, now)
            for name in (*(f'list-{n}' for n in range(lists)), *(*source_catalog.DEFAULT_LAST, *source_catalog.DEFAULT_STOPPED)[:late])])
        self.db.commit()

    def asked(self, want):
        order = []

        async def probe(proxy, config, limiter):
            order.append(proxy)
            return dict(proxy=proxy, min_target_reliability=0, successes=0, requests=1, error='PROBE_FAILED',
                        error_stage='target', checked_at=time.time())
        config = dict(targets=[dict(url='https://service.invalid/')], attempts=1, timeout=1, connect_timeout=1)
        asyncio.run(p.scan(self.db, config, workers=1, probe=probe, progress=False, want=want, rate=0))
        return order

    def test_addresses_in_most_lists_come_first(self):
        for n in range(1, 21):
            self.listed(f'http://192.0.2.{n}:80', 1)
        self.listed('http://203.0.113.200:80', 4)
        self.listed('http://203.0.113.201:80', 12)
        self.listed('http://203.0.113.202:80', 12, age=2 * 86400)       # Yesterday's lists say nothing about today.
        order = self.asked(want=5)
        self.assertEqual(order[:2], ['http://203.0.113.201:80', 'http://203.0.113.200:80'])
        self.assertEqual((len(order), len(set(order))), (23, 23))

    def test_lists_that_are_read_last_are_no_witnesses_and_their_own_addresses_come_last(self):
        """They repeat each other: twenty copies of a dead address must not come before a living one."""
        for n in range(1, 11):
            self.listed(f'http://192.0.2.{n}:80', 0, late=20)
        self.listed('http://203.0.113.200:80', 4, late=20)
        self.listed('http://203.0.113.201:80', 12)
        self.listed('http://203.0.113.202:80', 1, late=20)
        for want in (5, 0):                                     # In a full check too: hours for hardly anything.
            order = self.asked(want)
            self.assertEqual({*order[:3]}, {f'http://203.0.113.20{n}:80' for n in range(3)}, want)
            self.assertEqual((len(order), len(set(order))), (13, 13))
            self.db.execute('DELETE FROM results')
            self.db.commit()

    def test_a_person_who_reads_only_these_lists_gets_all_of_them(self):
        for n in range(1, 11):
            self.listed(f'http://192.0.2.{n}:80', 0, late=1)
        self.assertEqual(len(self.asked(5)), 10)

    def test_a_full_check_keeps_the_order_of_addresses(self):
        for n, lists in enumerate((1, 12, 1, 4)):
            self.listed(f'http://192.0.2.{n + 1}:80', lists)
        self.assertEqual(self.asked(want=0), [f'http://192.0.2.{n + 1}:80' for n in range(4)])


class GatherTest(unittest.TestCase):
    def first_check(self, want, delay):
        async def main():
            arrived, checked = [], []
            batches = overlap.CheckBatches(max_requests=None, max_bytes=None, deadline_s=30)

            async def read(name, after):
                await asyncio.sleep(after)
                arrived.append(name)
                batches.ready.set()

            async def collect(active):
                active.readers = [asyncio.create_task(read('quick', 0)), asyncio.create_task(read('next', delay))]
                await asyncio.gather(*active.readers, return_exceptions=True)
                return dict(sources=[], sources_total=0)

            def take(_):
                taken, arrived[:] = list(arrived), []
                return taken

            async def check(queue, limits, *, exhausted=None):
                checked.append(queue)
                return dict(state='complete', found=0, checked=len(queue), scope_candidates=len(queue), pending=0)
            await batches.run(collect, take, check, want)
            return checked
        return asyncio.run(main())

    def test_a_search_waits_a_moment_for_the_other_lists(self):
        self.assertEqual(self.first_check(want=5, delay=.05), [['quick', 'next']])

    def test_a_slow_list_does_not_hold_up_the_quick_ones(self):
        self.assertEqual(self.first_check(want=5, delay=1.2), [['quick'], ['next']])

    def test_a_full_check_starts_at_once(self):
        self.assertEqual(self.first_check(want=0, delay=.05), [['quick'], ['next']])


if __name__ == '__main__':
    unittest.main()
