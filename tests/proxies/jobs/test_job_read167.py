"""Batch polls count visible state ranges and keep the grouped scan's exact response."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import FakeKeys, get


class BatchProgressCost(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn)
        reader = apiv1.Principal('reader', permissions=frozenset({'jobs.read'}),
                                 collections=('visible',), pools=('first',))
        self.service = api.WorkbenchService(home)
        self.addCleanup(self.service._progress_version.close)
        self.client = apiv1.ApiV1(self.service, FakeKeys([reader]))

    def job(self, size, collection='visible', pool='first'):
        scope = jobs.Scope(collection, 'fixture', 1, filters={'pool_id': pool})
        return self.store.submit('check', scope, (jobs.QueueItem(str(i)) for i in range(size))).id

    def poll(self, ids):
        ticks = []
        connect = self.service.connection

        def reader():
            conn = connect()
            conn.set_progress_handler(lambda: ticks.append(1), 100)
            return conn

        with patch.object(self.service, 'connection', reader):
            response = get(self.client, '/v1/jobs/progress', query='ids=' + ','.join(ids), key='reader')
        self.assertEqual(response.status_code, 200, response.body)
        return response.json(), dict(response.headers)['ETag'], len(ticks)

    def test_scoped_ranges_match_grouping_on_the_same_index_with_less_vm_work(self):
        first, second, empty = self.job(12000), self.job(8000), self.job(0)
        ids = [second, self.job(100, pool='second'), empty, 'missing', self.job(200, 'other'), first]
        with self.conn:
            self.conn.execute('BEGIN')
            self.conn.execute("UPDATE job_item SET state='done' WHERE job_id=?", (first,))
            states = (*jobs.ITEM_STATES, None, '', 'legacy')
            self.conn.executemany('UPDATE job_item SET state=? WHERE job_id=? AND item_id=?',
                                  ((state, second, str(i)) for i, state in enumerate(states)))
            self.conn.execute('DELETE FROM job_event WHERE job_id=?', (empty,))
        with patch.object(jobs.JobStore, '_has_queue_index', return_value=False):
            grouped, old_tag, old_ticks = self.poll(ids)
        data, tag, ticks = self.poll(ids)
        self.assertEqual((data, tag), (grouped, old_tag))
        self.assertLess(ticks * 2, old_ticks)
        self.assertEqual(data['totals'], dict(total=20000, finished=12005, unfinished=7995))
        self.assertEqual([item['id'] for item in data['items']], ids)
        self.assertEqual([item['status'] for item in data['items']], [200, 404, 200, 404, 404, 200])
        self.assertEqual(data['items'][0]['progress']['by_state']['unknown'], 3)
        self.assertEqual(data['items'][2]['progress'], self.store.queue_progress(self.store.job(empty)))
        self.conn.execute('DROP INDEX job_item_state')
        self.assertEqual(self.poll(ids)[:2], (data, tag))

    def test_claim_changes_counts_and_etag_even_without_a_new_event(self):
        job = self.job(32)
        self.store.start(job)
        before, tag, _ = self.poll([job])
        self.store.claim(job, item_id='2')
        after, next_tag, _ = self.poll([job])
        self.assertNotEqual(tag, next_tag)
        current = after['items'][0]['progress']
        self.assertEqual(current['last_seq'], before['items'][0]['progress']['last_seq'])
        self.assertEqual(current['by_state']['probing'], 1)
        self.assertEqual(current['by_state']['pending'], 31)
