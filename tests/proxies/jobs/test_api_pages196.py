"""Concurrent loopback consumers of the same committed result history."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from http.client import HTTPConnection
import json
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import job_reads as api_job_reads
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs import test_job_stream169 as fixture


class ResultHistoryPages(unittest.TestCase):
    def setUp(self):
        self.case = fixture.JobStreams()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.case.keys.principals['peer'] = replace(self.case.reader, key_id='peer')
        self.conn = self.case.conn
        self.endpoint = self.case.ends[0]
        self.conn.executemany(
            "INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,profile_id,"
            "profile_revision,started_at,verdict) VALUES (?,?,?,?,1,'fixture',1,?,?)",
            [(str(at), self.case.job, self.endpoint, self.endpoint, at,
              json.dumps(dict(collection_id=db.PUBLIC_COLLECTION_ID, check_passed=passed)))
             for at, passed in ((10, True), (20, False))])
        self.conn.commit()

    def page(self, key='reader', cursor='', status=200):
        path = f'/v1/jobs/{self.case.job}/results?limit=2&history=true'
        if cursor:
            path += '&cursor=' + cursor
        with closing(HTTPConnection('127.0.0.1', self.case.server.server_port, timeout=10)) as client:
            client.request('GET', path, headers={'Authorization': 'Bearer ' + key})
            response = client.getresponse()
            body = response.read().decode()
            self.assertEqual(response.status, status, body[:200])
            return body

    def test_only_matching_committed_and_authorized_pages_share_a_scan(self):
        original = self.page()
        self.assertIn('"completed_intervals": 1', original)
        cursor = original.splitlines()[0].removeprefix('id: ')
        next_page = self.page(cursor=cursor)
        self.assertNotIn('"completed_intervals": 1', next_page)
        read = jobs.JobStore.recheck_hints
        ready, joined, release = threading.Event(), threading.Event(), threading.Event()

        class WaitingReader(Future):
            def result(self, *args, **kwargs):
                joined.set()
                return super().result(*args, **kwargs)

        def hold_first(store, *args):
            hints = read(store, *args)
            if not ready.is_set():
                ready.set()
                self.assertTrue(release.wait(5))
            return hints

        with (patch.object(api_job_reads, 'Future', WaitingReader),
              patch.object(jobs.JobStore, 'recheck_hints', autospec=True, side_effect=hold_first) as scans,
              ThreadPoolExecutor(2) as pool):
            first = pool.submit(self.page)
            try:
                self.assertTrue(ready.wait(5))
                peer = pool.submit(self.page, 'peer')
                self.assertTrue(joined.wait(5))
                self.assertEqual(scans.call_count, 1)
                for grants, status in ((dict(collections=('elsewhere',)), 404),
                                       (dict(permissions=frozenset({'jobs.read'})), 403),
                                       (dict(revoked_at=1), 401)):
                    self.case.keys.principals['other'] = replace(self.case.reader, key_id='other', **grants)
                    self.page('other', status=status)
                self.assertEqual(self.page(cursor=cursor), next_page)
                self.assertEqual(scans.call_count, 2)
                # Same job, seqs and cursor, only a past observation changed.
                self.conn.execute("DELETE FROM observations WHERE id='20'")
                self.conn.commit()
                current = self.page()
                self.assertEqual(current, original.replace('"completed_intervals": 1', '"completed_intervals": 0'))
                self.assertEqual(scans.call_count, 3)
            finally:
                release.set()
            self.assertEqual(first.result(), original)
            self.assertEqual(peer.result(), original)
            self.assertEqual(self.page(), current)
            self.assertEqual(scans.call_count, 4)
        self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)

    def test_uncertain_version_uses_local_snapshot_and_plain_pages_skip_observer(self):
        expected = self.page()
        observer = self.case.service._progress_version
        with patch.object(observer, '_shared_read', side_effect=AssertionError):
            for versions in ((None,), (1, 2)):
                with patch.object(observer, 'sample', side_effect=versions):
                    self.assertEqual(self.page(), expected)
        with patch.object(observer, 'sample', side_effect=AssertionError):
            plain = self.case.page()
            self.assertIn('check.result', plain)
            self.assertNotIn('"history"', plain)
