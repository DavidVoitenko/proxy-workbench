"""Untracked scan scope totals and candidate bytes, without timing or SQL assumptions."""
import asyncio
import socket
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import CONFIG, PROFILE, database, saved
from tests.support.workbench_support import add_candidate, add_candidates, store_result


class ScanScopeTotals(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.conn, self.public = self.enterContext(database(512))
        self.collection = db.create_collection(self.conn, 'Selected')

    def scan(self, pending, **options):
        self.conn.commit()
        calls, state = [], {}
        wanted = set(pending)
        before_probe = set()
        factory = self.conn.row_factory

        def observe(cursor, row):
            # Count distinct addresses crossing from SQLite into Python. A
            # database aggregate returns numbers, even if it visits every row.
            if not calls:
                before_probe.update(value for value in row if isinstance(value, str) and value in wanted)
            return factory(cursor, row) if factory else row

        async def probe(proxy, config, limiter):
            calls.append(proxy)
            sample = dict(target=0, attempt=1, ok=True, status=200, ms=5, bytes=2)
            return p.summarize(proxy, [sample], config)

        self.conn.row_factory = observe
        try:
            with patch.object(p, 'CANDIDATE_PAGE', 8), \
                    patch.object(p, '_check_budgets', wraps=p._check_budgets) as budgets:
                asyncio.run(p.scan(self.conn, CONFIG, profile_id=PROFILE, collection_id=self.collection,
                                   workers=1, rate=0, probe=probe, progress=False, run_state=state, **options))
        finally:
            self.conn.row_factory = factory
        budgets.assert_called_once()
        expected_bytes = sum(len((address + '\n').encode('utf-8')) for address in pending)
        self.assertEqual(budgets.call_args.kwargs['source_bytes'], expected_bytes)
        self.assertEqual(state['requests'], len(calls))
        self.assertTrue(set(calls) <= wanted, calls)
        return calls, state, before_probe

    def test_short_untracked_recheck_does_not_fetch_whole_scope_before_the_first_probe(self):
        members = [f'http://item-{i:03}.invalid:8080' for i in range(160)]
        members.extend(['http://узел.invalid:8080', 'http://[2001:db8::1%локальный]:8080', self.public[-1]])
        add_candidates(self.conn, members, collection_id=self.collection)
        removed = add_candidate(self.conn, 'http://removed.invalid:80', collection_id=self.collection)
        db.remove_member(self.conn, self.collection, removed)
        # A blank legacy row has no candidate line in the worker stream.
        db.add_member(self.conn, self.collection, db.upsert_endpoint(self.conn, ''))
        for limits, reason in ((dict(want=1), 'want_reached'), (dict(max_requests=1), 'E_LIMIT_BUDGET')):
            with self.subTest(limits=limits):
                calls, state, fetched = self.scan(members, recheck=True, **limits)
                self.assertEqual((len(calls), state['stop_reason']), (1, reason))
                self.assertEqual((state['scope_candidates'], state['checked'], state['pending']),
                                 (len(members), 1, len(members) - 1))
                self.assertLess(len(fetched), len(members), 'all candidates were decoded before the first probe')

    def test_protocol_filter_counts_known_matches_but_budgets_only_new_matching_addresses(self):
        done = 'socks5://known.invalid:1080'
        new = ['socks5://пример.invalid:1080', 'socks5h://remote.invalid:1081']
        other = 'http://other.invalid:80'
        add_candidates(self.conn, [done, *new, other, 'socks4://excluded.invalid:80'], collection_id=self.collection)
        for address in (done, other):
            store_result(self.conn, (PROFILE, address, saved(address, time.time())), collection_id=self.collection)
        calls, state, _ = self.scan(new, protocol='socks5')
        self.assertCountEqual(calls, new)
        self.assertEqual((state['scope_candidates'], state['checked'], state['passed'], state['pending']),
                         (3, 3, 3, 0))

    def test_passing_only_budget_excludes_failed_unchecked_and_removed_members(self):
        passed = ['http://проверка.invalid:8000', 'http://good.invalid:80']
        failed, removed = 'http://failed.invalid:80', 'http://former.invalid:80'
        add_candidates(self.conn, [*passed, failed, removed, 'http://new.invalid:80'], collection_id=self.collection)
        for address in (*passed, failed, removed):
            row = saved(address, time.time(), min_target_reliability=0 if address == failed else 1)
            store_result(self.conn, (PROFILE, address, row), collection_id=self.collection)
        db.remove_member(self.conn, self.collection, db.endpoint_id(removed))
        calls, state, _ = self.scan(passed, recheck_passing=True)
        self.assertCountEqual(calls, passed)
        self.assertEqual((state['scope_candidates'], state['checked'], state['passed'], state['pending']),
                         (2, 2, 2, 0))

    def test_empty_collection_has_no_source_bytes_or_probes(self):
        calls, state, _ = self.scan([], recheck=True, want=1)
        self.assertEqual(calls, [])
        self.assertEqual((state['scope_candidates'], state['checked'], state['pending']), (0, 0, 0))
