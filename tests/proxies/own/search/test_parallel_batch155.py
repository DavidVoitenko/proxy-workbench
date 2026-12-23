"""Simultaneous local batch reads keep their individual grants and expiry checks."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager
import sqlite3
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.own.search import api as private_find_api, match_batch as private_match_batch
from tests.proxies.results import test_bulk154 as fixture


class SimultaneousGroups(unittest.TestCase):
    member = fixture.SavedBatch.member
    add = fixture.SavedBatch.add
    poll = fixture.SavedBatch.poll

    def setUp(self):
        fixture.SavedBatch.setUp(self)
        self.groups = [dict(want=1), dict(want=2, min_valid_seconds=30)]

    def batch(self, groups, status=200, *, at=None):
        response = self.client.post(self.path, json=dict(self.profile, groups=groups))
        self.assertEqual(response.status_code, status, response.text[:160])
        self.assertNotIn('etag', response.headers)
        if status != 200:
            self.assertNotIn('192.0.2.', response.text)
            return response.json()['error']
        data = response.json()
        self.assertEqual(data['as_of'], self.now if at is None else at)
        return data['groups']

    @contextmanager
    def pending(self, *, status=200, after=None, fail=False):
        began, blocked, release = threading.Event(), threading.Event(), threading.Event()
        outcome = []
        scans = []
        original = private_match_batch._prefixes

        class Observed(Future):
            def result(self, timeout=None):
                blocked.set()
                record = super().result(timeout=timeout)
                if after is not None:
                    after()
                return record

        def pause(*args, **kwargs):
            result = original(*args, **kwargs)
            scans.append(1)
            if len(scans) == 1:
                began.set()
                if not release.wait(8):
                    raise AssertionError('waiting reader did not join')
                if fail:
                    raise sqlite3.OperationalError('private exception')
            return result

        with (patch.object(private_find_api, 'Future', Observed),
              patch.object(private_match_batch, '_prefixes', pause), ThreadPoolExecutor(max_workers=2) as pool):
            try:
                first = pool.submit(self.batch, self.groups, 503 if fail else status, at=self.now)
                self.assertTrue(began.wait(5))
                second = pool.submit(self.batch, self.groups, status)
                self.assertTrue(blocked.wait(5))
                self.assertEqual(len(self.service._pending_matches), 1)
                self.assertNotIn(self.first, repr(self.service._pending_matches))
                yield scans, outcome
            finally:
                release.set()
            outcome.extend([first.result(5), second.result(5)])
        self.assertFalse(self.service._pending_matches)

    def test_only_simultaneous_identical_requests_share_a_scan(self):
        with self.pending() as (scans, outcome):
            other = self.batch(self.groups[::-1])
            self.assertEqual([row['requested'] for row in other], [2, 1])
        self.assertEqual(len(scans), 2)
        self.assertEqual(outcome[0], outcome[1])
        self.assertFalse(self.service._match_tags)
        with patch.object(private_match_batch, '_prefixes', wraps=private_match_batch._prefixes) as reads:
            self.batch(self.groups)
            reads.assert_called_once()

    def test_readers_reject_changed_access_and_do_not_reuse_a_failed_scan(self):
        with self.pending(fail=True) as (scans, outcome):
            pass
        self.assertEqual((len(scans), outcome[0]['code']), (2, 'E_STATE_SNAPSHOT_STATIC'))
        self.assertEqual(outcome[1][1]['found'], 2)
        with self.pending() as (scans, outcome):
            self.conn.execute("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES ('x',?,'basic',1)",
                              (db.endpoint_id(self.first),))
            self.conn.commit()
        self.assertEqual(len(scans), 2)
        self.assertEqual([answer[1]['found'] for answer in outcome], [2, 1])

    def test_earliest_group_cutoff_and_future_eligibility(self):
        def advance():
            self.now += 90
        with self.pending(after=advance) as (scans, outcome):
            pass
        self.assertEqual(len(scans), 2)
        self.assertEqual([answer[1]['found'] for answer in outcome], [2, 1])
        for number in range(10100, 10140):
            self.member(number, 610, checked=1)
        with self.pending(after=advance) as (scans, outcome):
            pass
        self.assertEqual(len(scans), 2)
        self.assertNotEqual(outcome[0][0]['items'], outcome[1][0]['items'])

    def test_policy_file_changes_and_revocation_while_waiting(self):
        def exclude():
            (self.home / 'denylist.txt').write_text(self.second + '\n')
        with self.pending(after=exclude) as (scans, outcome):
            pass
        self.assertEqual(len(scans), 2)
        self.assertEqual(outcome[1][0]['items'][0]['proxy'], self.first)
        with self.pending(status=401) as (_, outcome):
            self.keys.principals.clear()
        self.assertTrue(all('code' in error for error in outcome))
