"""Parallel private match reads keep separate authorizations and snapshot checks."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
import sqlite3
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import api as routes
from proxy_workbench.proxies.results import quick_find
from tests.proxies.checks import test_match_poll170 as fixture


@unittest.skipIf(sqlite3.sqlite_version_info < (3, 38), 'requires SQLite JSON ->')
class SharedSelection(unittest.TestCase):
    member = fixture.MatchPolling.member
    poll = fixture.MatchPolling.poll

    def setUp(self):
        fixture.MatchPolling.setUp(self)
        self.options = dict(sort='latency', want=1)
        for address, latency in [(self.first, 10), (self.second, 20)]:
            self.conn.execute("UPDATE results SET payload=json_set(payload,'$.latency_ms',?) WHERE proxy=?",
                              (latency, address))
        self.conn.commit()

    @contextmanager
    def pending(self, count=1, *, fail=False, expected=200):
        began, release, blocked = threading.Event(), threading.Event(), threading.Event()
        joined = []
        reads = []
        original = quick_find._cached_candidates

        class Observed(Future):
            def result(self, timeout=None):
                joined.append(timeout)
                if len(joined) == count:
                    blocked.set()
                return super().result(timeout=timeout)

        def pause(*args):
            reads.append(1)
            if len(reads) == 1:
                began.set()
                self.assertTrue(release.wait(8))
                if fail:
                    raise sqlite3.OperationalError('private read failed')
            return original(*args)

        with (patch.object(routes, 'Future', Observed),
              patch.object(quick_find, '_cached_candidates', pause), ThreadPoolExecutor(max_workers=count+1) as pool):
            try:
                first = pool.submit(self.poll, status=503 if fail else expected, **self.options)
                self.assertTrue(began.wait(5))
                yield pool, first, blocked, release, reads, joined
            finally:
                release.set()
        self.assertFalse(self.service._pending_matches)

    def test_three_joiners_receive_independent_bodies_and_can_poll_again(self):
        with self.pending(count=3) as (pool, first, blocked, release, reads, joined):
            rest = [pool.submit(self.poll, **self.options) for _ in range(3)]
            self.assertTrue(blocked.wait(5))
            self.assertEqual(len(self.service._pending_matches), 1)
            self.assertNotIn(self.first, repr(self.service._pending_matches))
            release.set()
            response = first.result(5)
            tag = response.headers['etag']
            for later in rest:
                answer = later.result(5)
                self.assertEqual(answer.headers['etag'], tag)
                self.assertEqual(answer.json()['items'], response.json()['items'])
            self.assertEqual((len(reads),len(joined)), (1,3))
        self.poll(tag, 304, **self.options)
        self.assertEqual(self.poll(**self.options).json()['items'][0]['proxy'], self.first)

    def test_commit_excluding_first_member_forces_a_new_read(self):
        with self.pending() as (pool, first, blocked, release, reads, _):
            second = pool.submit(self.poll, **self.options)
            self.assertTrue(blocked.wait(5))
            self.conn.execute("UPDATE membership SET origin='public' WHERE collection_id=? AND endpoint_id=?",
                              (self.group, db.endpoint_id(self.first)))
            self.conn.commit()
            release.set()
            self.assertEqual(first.result(5).json()['items'][0]['proxy'], self.first)
            self.assertEqual(second.result(5).json()['items'][0]['proxy'], self.second)
            self.assertEqual(len(reads),2)

    def test_rule_change_and_failed_leader_cannot_supply_a_selection(self):
        for fail in (False, True):
            with self.subTest(fail=fail), self.pending(fail=fail) as (pool, first, blocked, release, reads, _):
                second = pool.submit(self.poll, **self.options)
                self.assertTrue(blocked.wait(5))
                if not fail:
                    (self.home/'denylist.txt').write_text(self.first, encoding='utf-8')
                release.set()
                first.result(5)
                self.assertEqual(second.result(5).json()['items'][0]['proxy'], self.second)
                self.assertEqual(len(reads),2)

    def test_expiry_during_wait_uses_the_next_eligible_row(self):
        self.options['min_valid_seconds'] = 30
        with self.pending() as (pool, first, blocked, release, reads, _):
            second = pool.submit(self.poll, **self.options)
            self.assertTrue(blocked.wait(5))
            original = routes._MatchPoll.response

            def advance(poll, answer, **options):
                value = original(poll, answer, **options)
                if not self.advanced:
                    self.advanced = True
                    self.now += 90
                return value

            self.advanced = False
            with patch.object(routes._MatchPoll, 'response', advance):
                release.set()
                self.assertEqual(first.result(5).json()['items'][0]['proxy'], self.first)
                self.assertEqual(second.result(5).json()['items'][0]['proxy'], self.second)
            self.assertEqual(len(reads),2)

    def test_different_filter_key_and_conditional_get_never_wait(self):
        call = apiv1._MatchCall(operation='collections.matches', principal=self.reader, params={'id':self.group},
                                query=dict(self.options, profile_id='saved', profile_revision=1))
        with self.pending() as (_, first, _, release, reads, joined):
            self.assertEqual(self.poll(**self.options, max_latency_ms=1).json()['found'], 0)
            self.assertEqual(self.poll('W/"unknown"', **self.options).status_code, 200)
            other = replace(call, principal=replace(self.reader, key_id='another'))
            self.assertEqual(routes.cached(self.service, other)['found'], 1)
            denied = replace(call, principal=replace(self.reader, permissions=frozenset()))
            with self.assertRaises(apiv1.ApiError):
                routes.cached(self.service, denied)
            self.assertFalse(joined)
            with self.assertRaises(apiv1.ApiError) as caught:
                routes.cached(self.service, replace(call, deadline_s=.01))
            self.assertEqual(caught.exception.status, 503)
            release.set()
            first.result(5)
            self.assertEqual(len(reads), 4)

    def test_revocation_while_a_second_request_is_waiting_rejects_both_bodies(self):
        with self.pending(expected=401) as (pool, first, blocked, release, _, _):
            second = pool.submit(self.poll, status=401, **self.options)
            self.assertTrue(blocked.wait(5))
            self.keys.principals.clear()
            release.set()
            for request in (first, second):
                denied = request.result(5)
                self.assertNotIn(b'192.0.2.', denied.content)
