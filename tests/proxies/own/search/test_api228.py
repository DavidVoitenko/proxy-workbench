"""Default-order private job reads through the loopback HTTP handler."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own.search import api as private_find_api, matches as private_matches
from tests.proxies.checks import test_jobmatches212 as jobs
from tests.proxies.own.search import test_matching226 as concurrent
from tests.proxies.jobs.test_progress225 import timings


DEFAULT = '&progress=true'
CAPPED = '&max_latency_ms=3'


class QueueReads(unittest.TestCase):
    now = jobs.JobPoll.now
    poll = jobs.JobPoll.poll
    pending = concurrent.ConcurrentJob.pending

    def setUp(self):
        jobs.JobPoll.setUp(self)
        jobs.JobPoll.prepare(self, 513, reused_from=511)
        self.work.jobs().start(self.job.id)
        # Reused observations at the very end outrank the first address.
        self.first, self.second = self.addresses[-2:]
        timings(self.conn, [(3, self.first), (2, self.second), (1, self.addresses[0])])
        self.options = dict(suffix=DEFAULT)

    def test_one_scan_for_four_bodies_then_conditional_poll(self):
        for suffix in (DEFAULT, CAPPED):
            self.options = dict(suffix=suffix)
            with self.subTest(suffix=suffix), self.pending(3) as (pool, first, blocked, release, scans, joined):
                rest = [pool.submit(self.poll, **self.options) for _ in range(3)]
                self.assertTrue(blocked.wait(5))
                release.set()
                responses = [future.result(5) for future in (first, *rest)]
                expected = responses[0].json()
                rows = expected['matches']['items']
                self.assertEqual([row['proxy'] for row in rows], [self.first, self.second, self.addresses[0]])
                self.assertEqual('progress' in expected, suffix == DEFAULT)
                self.assertEqual('latency_ms' in rows[0], suffix == CAPPED)
                self.assertEqual((len(scans), len(joined)), (1, 3))
                for reply in responses:
                    self.assertEqual(reply.json(), expected)
            with patch.object(private_matches, '_member_query', side_effect=AssertionError('rescanned')):
                for reply in responses:
                    self.poll(reply.headers['etag'], 304, suffix=suffix)
                if suffix == DEFAULT:
                    self.poll(reply.headers['etag'], 304, suffix=suffix + '&wait_s=0.01')

    def test_other_grants_filters_and_conditional_reads_do_not_join(self):
        principal = self.keys.principals['owner']
        self.keys.principals.update(reader=replace(principal, key_id='reader'),
                                    narrower=replace(principal, collections=('elsewhere',)))
        tag = self.poll().headers['etag']
        with self.pending() as (_, first, _, release, scans, joined):
            self.poll(key='reader')
            self.poll(key='narrower', code=404)
            self.poll(key='limited', code=403)
            self.poll(tag, 304, suffix=DEFAULT + '&wait_s=0.01')
            self.poll('W/"unknown"')
            self.poll(suffix=DEFAULT + CAPPED)
            self.assertFalse(joined)
            release.set()
            first.result(5)
            self.assertEqual(len(scans), 4)

    def test_secret_replacement_and_reduced_grants_reject_both_requests(self):
        principal = self.keys.principals['owner']
        for status, change in [(401, None), (403, replace(principal, collections=('elsewhere',))),
                               (403, replace(principal, permissions=principal.permissions - {'read.results'}))]:
            self.keys.principals['owner'] = principal
            with self.subTest(status=status), self.pending(expected=status) as (pool, first, blocked, release, _, _):
                other = pool.submit(self.poll, code=status)
                self.assertTrue(blocked.wait(5))
                if change is None:
                    self.keys.principals['replacement'] = self.keys.principals.pop('owner')
                else:
                    self.keys.principals['owner'] = change
                release.set()
                for future in (first, other):
                    response = future.result(5)
                    self.assertNotIn(b'192.0.2.', response.content)
                    self.assertNotIn('etag', response.headers)
        self.poll(key='replacement')

    def test_waiter_rechecks_queue_after_commit(self):
        with self.pending() as (pool, first, blocked, release, scans, _):
            second = pool.submit(self.poll)
            self.assertTrue(blocked.wait(5))
            self.conn.execute("UPDATE job_item SET state='pending' WHERE endpoint_id IN "
                              "(SELECT endpoint_id FROM results WHERE proxy=?)", (self.first,))
            self.conn.commit()
            release.set()
            before, after = first.result(5).json(), second.result(5).json()
            self.assertNotEqual(before['progress'], after['progress'])
            self.assertEqual(before['matches']['items'][0]['proxy'], self.first)
            self.assertEqual(after['matches']['items'][0]['proxy'], self.second)
            self.assertEqual(len(scans), 2)

    def test_capped_waiter_recovers_after_failed_read_or_new_deny_rule(self):
        self.options = dict(suffix=CAPPED)
        for failed in (True, False):
            with self.subTest(failed=failed), self.pending(fail=failed) as (pool, first, blocked, release, scans, _):
                second = pool.submit(self.poll, **self.options)
                self.assertTrue(blocked.wait(5))
                if not failed:
                    (self.work.data / 'denylist.txt').write_text(self.first, encoding='utf-8')
                release.set()
                first.result(5)
                rows = second.result(5).json()['matches']['items']
                self.assertEqual(rows[0]['proxy'], self.first if failed else self.second)
                self.assertEqual(len(scans), 2)

    def test_waiter_rechecks_time_without_a_commit(self):
        original = private_find_api._MatchPoll.response
        start = self.now

        def advance(poll, *args, **kwargs):
            answer = original(poll, *args, **kwargs)
            self.now = start + 600
            return answer

        with self.pending() as (pool, first, blocked, release, scans, _):
            second = pool.submit(self.poll)
            self.assertTrue(blocked.wait(5))
            with patch.object(private_find_api._MatchPoll, 'response', advance):
                release.set()
                self.assertEqual(first.result(5).json()['matches']['found'], 3)
                self.assertEqual(second.result(5).json()['matches']['found'], 0)
            self.assertEqual(len(scans), 2)

    def test_short_waiter_deadline_leaves_first_read_intact(self):
        invoke = self.service.invoke

        def short(operation, call):
            return invoke(operation, replace(call, deadline_s=.01))

        with self.pending() as (_, first, _, release, scans, joined):
            with patch.object(self.service, 'invoke', short):
                self.assertNotIn(b'192.0.2.', self.poll(code=503).content)
            self.assertEqual(len(joined), 1)
            release.set()
            first.result(5)
            self.assertEqual(len(scans), 1)
        self.poll()
