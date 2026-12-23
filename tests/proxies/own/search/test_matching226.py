"""Concurrent ranked job reads keep separate authorizations and snapshot checks."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
import sqlite3
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own.search import api as routes, matches as private_matches
from tests.proxies.checks import test_jobmatches212 as fixture
from tests.proxies.jobs.test_progress225 import timings


RANK = '&progress=true&sort=latency'


class ConcurrentJob(unittest.TestCase):
    now = fixture.JobPoll.now
    poll = fixture.JobPoll.poll

    def setUp(self):
        fixture.JobPoll.setUp(self)
        self.home = self.work.data
        fixture.JobPoll.prepare(self, 240)
        self.work.jobs().start(self.job.id)
        timings(self.conn, enumerate(self.addresses))
        self.first, self.second = self.addresses[:2]
        self.options = dict(suffix=RANK)

    @contextmanager
    def pending(self, count=1, *, fail=False, expected=200):
        began, release, blocked = threading.Event(), threading.Event(), threading.Event()
        joined = []
        reads = []
        original = private_matches._member_query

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
              patch.object(private_matches, '_member_query', pause), ThreadPoolExecutor(max_workers=count+1) as pool):
            try:
                first = pool.submit(self.poll, code=503 if fail else expected, **self.options)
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
                self.assertEqual(answer.json(), response.json())
                self.assertEqual(answer.json()['matches']['items'], response.json()['matches']['items'])
            self.assertEqual((len(reads),len(joined)), (1,3))
        self.poll(tag, 304, **self.options)
        self.assertEqual(self.poll(**self.options).json()['matches']['items'][0]['proxy'], self.first)

    def test_job_item_changes_before_second_snapshot(self):
        with self.pending() as (pool, first, blocked, release, reads, _):
            second = pool.submit(self.poll, **self.options)
            self.assertTrue(blocked.wait(5))
            self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id IN "
                              "(SELECT endpoint_id FROM results WHERE proxy=?)", (self.first,))
            self.conn.commit()
            release.set()
            early, later = first.result(5).json(), second.result(5).json()
            self.assertEqual(early['matches']['items'][0]['proxy'], self.first)
            self.assertEqual(later['matches']['items'][0]['proxy'], self.second)
            self.assertNotEqual(early['progress'], later['progress'])
            self.assertEqual(len(reads), 2)

    def test_different_filter_and_conditional_get_never_wait(self):
        with self.pending() as (_, first, _, release, reads, joined):
            self.assertEqual(self.poll(suffix=RANK+'&max_latency_ms=1').json()['matches']['found'], 2)
            self.assertEqual(self.poll('W/"missing"', suffix=RANK).json()['matches']['found'], 3)
            self.poll(key='limited', code=403, suffix=RANK)
            self.assertFalse(joined)
            release.set()
            first.result(5)
            self.assertEqual(len(reads), 3)

    def test_rule_change_and_failed_leader_cannot_supply_a_selection(self):
        for fail in (False, True):
            with self.subTest(fail=fail), self.pending(fail=fail) as (pool, first, blocked, release, reads, _):
                second = pool.submit(self.poll, **self.options)
                self.assertTrue(blocked.wait(5))
                if not fail:
                    (self.home/'denylist.txt').write_text(self.first, encoding='utf-8')
                release.set()
                first.result(5)
                self.assertEqual(second.result(5).json()['matches']['items'][0]['proxy'], self.second)
                self.assertEqual(len(reads),2)

    def test_expiry_during_wait_uses_the_next_eligible_row(self):
        self.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',?) WHERE proxy=?",
                          (self.now + 60, self.first))
        self.conn.commit()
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
                self.assertEqual(first.result(5).json()['matches']['items'][0]['proxy'], self.first)
                self.assertEqual(second.result(5).json()['matches']['items'][0]['proxy'], self.second)
            self.assertEqual(len(reads),2)

    def test_revocation_while_a_second_request_is_waiting_rejects_both_bodies(self):
        with self.pending(expected=401) as (pool, first, blocked, release, _, _):
            second = pool.submit(self.poll, code=401, **self.options)
            self.assertTrue(blocked.wait(5))
            self.keys.principals.clear()
            release.set()
            for request in (first, second):
                denied = request.result(5)
                self.assertNotIn(b'192.0.2.', denied.content)
