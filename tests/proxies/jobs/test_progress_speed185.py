"""Exact queue totals and sharing of overlapping, scoped /v1 progress reads."""
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, job_reads as api_job_reads, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys, get


class ProgressReads(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn)
        self.service = api.WorkbenchService(home)
        self.addCleanup(self.service._progress_version.close)
        reader = apiv1.Principal('reader', permissions=frozenset({'jobs.read'}),
                                 collections=('mine',), pools=('first',))
        keys = FakeKeys([reader, replace(reader, key_id='peer'),
                         replace(reader, key_id='other', collections=('other',)),
                         replace(reader, key_id='second', pools=('second',))])
        self.client = apiv1.ApiV1(self.service, keys)

    def job(self, name, size, collection='mine'):
        scope = jobs.Scope(collection, 'fixture', 1, filters={'pool_id': 'first'})
        self.store.create_job('check', scope, (jobs.QueueItem(str(i)) for i in range(size)), job_id=name)
        self.store.queue(name)

    def poll(self, key='reader', ids='main,missing'):
        reply = get(self.client, '/v1/jobs/progress', query='ids=' + ids, key=key)
        self.assertEqual(reply.status_code, 200, reply.body)
        return reply

    def test_dominant_queue_uses_page_count_with_unrelated_rows_and_unknown_states(self):
        self.job('main', 12000)
        self.job('before', 32, 'other')
        self.job('z', 32)
        states = (*jobs.ITEM_STATES, None, '', 'legacy')
        for common in ('pending', 'done', 'legacy'):
            with self.conn:
                self.conn.execute('BEGIN')
                self.conn.execute("UPDATE job_item SET state=? WHERE job_id='main'", (common,))
                self.conn.executemany("UPDATE job_item SET state=? WHERE job_id='main' AND item_id=?",
                                      ((value, str(i)) for i, value in enumerate(states)))
            ids = 'z,main,missing,before'
            with patch.object(jobs.JobStore, '_has_queue_index', return_value=False):
                grouped = self.poll(ids=ids)
            ticks = []
            connect = self.service.connection

            def reader():
                conn = connect()
                conn.set_progress_handler(lambda: ticks.append(1), 100)
                return conn

            with patch.object(self.service, 'connection', reader):
                indexed = self.poll(ids=ids)
            self.assertEqual(indexed.body, grouped.body)
            self.assertEqual(dict(indexed.headers)['ETag'], dict(grouped.headers)['ETag'])
            self.assertEqual(indexed.json()['totals']['total'], 12032)
            self.assertLess(len(ticks), 100)  # less than one opcode per queue item

    def test_only_matching_access_and_commit_can_join_a_count(self):
        self.job('main', 100)
        self.store.start('main')
        original = self.poll()
        reversed_ids = self.poll('peer', 'missing,main')
        ready, joined, release = threading.Event(), threading.Event(), threading.Event()
        read = jobs.JobStore.progress_many
        calls = []

        class WaitingReader(Future):
            def result(self, *args, **kwargs):
                joined.set()
                return super().result(*args, **kwargs)

        def hold_first(store, *args, **kwargs):
            calls.append(1)
            rows = read(store, *args, **kwargs)
            if len(calls) == 1:
                ready.set()
                self.assertTrue(release.wait(5))
            return rows

        with (patch.object(api_job_reads, 'Future', WaitingReader),
              patch.object(jobs.JobStore, 'progress_many', hold_first),
              ThreadPoolExecutor(2) as pool):
            first = pool.submit(self.poll)
            try:
                self.assertTrue(ready.wait(5))
                peer = pool.submit(self.poll, 'peer', 'missing,main')
                self.assertTrue(joined.wait(5))
                self.assertEqual(len(calls), 1)
                for key in ('other', 'second'):
                    self.assertEqual(self.poll(key).json()['visible'], 0)
                self.store.claim('main', item_id='0')
                current = self.poll()
                self.assertEqual(current.json()['items'][0]['progress']['by_state']['probing'], 1)
                self.assertEqual(len(calls), 4)
            finally:
                release.set()
            for actual, expected in ((first.result(), original), (peer.result(), reversed_ids)):
                self.assertEqual(actual.body, expected.body)
                self.assertEqual(dict(actual.headers)['ETag'], dict(expected.headers)['ETag'])
            self.assertEqual(self.poll().body, current.body)
            self.assertEqual(len(calls), 5)
