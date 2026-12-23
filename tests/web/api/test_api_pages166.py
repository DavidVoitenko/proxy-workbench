"""The scoped jobs cursor skips index entries before loading job fields."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_resilience import Keys, request
from tests.proxies.jobs.test_jobs_list_cost import insert, ordered, synthetic_rows


class ScopedJobPages(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        jobs.install_schema(self.conn)
        self.rows = synthetic_rows(0, 2400)
        insert(self.conn, self.rows)
        self.groups = ('c7', 'c1', 'c11', 'c3')
        service = api.WorkbenchService(home)
        self.client = apiv1.ApiV1(service, Keys(collections=self.groups))
        self.sql = []
        connect = service.connection

        def traced():
            reader = connect()
            reader.set_trace_callback(self.sql.append)
            return reader

        self.enterContext(patch.object(service, 'connection', traced))

    def test_scoped_cursor_reads_only_page_payloads_in_both_formats(self):
        visible = ordered([r for r in self.rows if r[7] in self.groups])
        for compact in (True, False):
            with self.subTest(compact=compact):
                cursor = apiv1.encode_cursor('jobs', 711)
                query = f'limit=50&cursor={cursor}' + ('&compact=true' if compact else '')
                self.sql.clear()
                response = self.client.handle(request('GET', '/v1/jobs', query=query))
                self.assertEqual(response.status_code, 200, response.body)
                page = response.json()
                self.assertEqual(page['total'], len(visible))
                self.assertEqual([r['id'] for r in page['items']], [r[0] for r in visible[710:760]])
                self.assertEqual(apiv1.decode_cursor(page['next_cursor'])[:2], ('jobs', 761))
                query, = [s for s in self.sql if 'FROM job ' in s and 'ORDER BY' in s]
                self.assertEqual('scope_json' in query, not compact)
                plan = [r[3] for r in self.conn.execute('EXPLAIN QUERY PLAN ' + query)]
                self.assertTrue(any('COVERING INDEX job_collection_created' in s for s in plan), plan)
                self.assertTrue(any('INTEGER PRIMARY KEY' in s for s in plan), plan)

    def test_filters_and_reverse_order_apply_before_the_page_boundary(self):
        expected = ordered([r for r in self.rows if r[7] in self.groups and r[1:3] == ('scan', 'queued')],
                           newest_first=True)
        self.assertGreater(len(expected), 30)
        actual = jobs.JobStore(self.conn).jobs(collection_ids=(*self.groups, 'c1'), kind='scan',
                                              state='queued', newest_first=True, offset=20, limit=10)
        self.assertEqual([job.id for job in actual], [r[0] for r in expected[20:30]])
