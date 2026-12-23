"""Resuming a saved check after its collection changes."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys, get
from tests.support.workbench_support import add_candidate


class SavedResults(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.conn.execute('BEGIN')
        self.collection = db.PUBLIC_COLLECTION_ID
        self.addresses = [f'http://192.0.2.1:{8080 + i}' for i in range(512)]
        self.ends = [add_candidate(self.conn, address) for address in self.addresses]
        store = jobs.JobStore(self.conn)
        scope = jobs.Scope(self.collection, 'fixture', 1)
        self.job = store.submit('check', scope, map(jobs.QueueItem, self.ends)).id
        store.start(self.job)
        self.conn.executemany("INSERT INTO accesses(id,endpoint_id,mode,access_revision) VALUES (?,?,'none',1)",
                              [(e, e) for e in self.ends])
        verdict = json.dumps(dict(collection_id=self.collection, check_passed=True, checked_at=100, valid_until=200))
        self.conn.executemany(
            "INSERT INTO observations(id,job_id,endpoint_id,access_id,access_revision,profile_id,"
            "profile_revision,started_at,verdict) VALUES (?,?,?,?,1,'fixture',1,100,?)",
            [(e, self.job, e, e, verdict) for e in self.ends])
        for i in range(0, len(self.ends), jobs.SCAN_BATCH_SIZE):
            store.finish_scan_batch(self.job, [(e, 'done', e, None) for e in self.ends[i:i + jobs.SCAN_BATCH_SIZE]])
        store.finish(self.job)
        self.conn.commit()

        reader = apiv1.Principal('reader', collections=(self.collection,),
                                  permissions=frozenset({'jobs.read', 'read.results', 'read.results.detail'}))
        service = api.WorkbenchService(home)
        self.client = apiv1.ApiV1(service, FakeKeys([reader]))
        self.ticks = []
        connect = service.connection

        def traced():
            conn = connect()
            conn.set_progress_handler(lambda: self.ticks.append(1), 100)
            return conn

        self.enterContext(patch.object(service, 'connection', traced))

    def page(self, cursor='', limit=2):
        query = f'limit={limit}' + ('&cursor=' + cursor if cursor else '')
        self.ticks.clear()
        reply = get(self.client, f'/v1/jobs/{self.job}/results', key='reader', query=query)
        self.assertEqual(reply.status, 200, reply.body)
        self.assertEqual(dict(reply.headers)['Cache-Control'], 'no-store')
        return [(frame.splitlines()[0].removeprefix('id: '), json.loads(frame.split('data: ', 1)[1])['data'])
                for frame in reply.stream]

    def test_skip_invisible_history_and_resume_in_commit_order(self):
        cursor = self.page(limit=150)[-1][0]
        self.conn.execute('UPDATE collections SET archived_at=500 WHERE id=?', (self.collection,))
        self.conn.commit()
        self.assertEqual(self.page(cursor), [])
        self.assertLess(len(self.ticks), 25)  # No walk over the remaining 362 verdicts.

        self.conn.execute('UPDATE collections SET archived_at=NULL WHERE id=?', (self.collection,))
        self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.collection,))
        self.conn.commit()
        self.assertEqual(self.page(cursor), [])
        self.assertLess(len(self.ticks), 25)

        for i in (511, 20, 380, 160):
            db.add_member(self.conn, self.collection, self.ends[i])
        self.conn.commit()
        first = self.page(cursor)
        self.assertEqual([data['proxy'] for _, data in first], [self.addresses[160], self.addresses[380]])
        self.assertEqual(first[0][1]['valid_until'], 200)
        self.assertEqual(self.page(first[-1][0])[0][1]['proxy'], self.addresses[511])
        db.add_member(self.conn, self.collection, self.ends[150])
        self.conn.commit()
        self.assertEqual(self.page(cursor)[0][1]['proxy'], self.addresses[150])
