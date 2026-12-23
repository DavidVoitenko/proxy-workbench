"""Near completion a running job can have very few pending items."""
from contextlib import closing
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get


class ProgressTailCost(unittest.TestCase):
    def test_running_status_skips_the_large_finished_range_even_before_the_final_claim(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(conn))
        store = jobs.JobStore(conn)
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1)
        job = store.start(store.submit('check', scope, (jobs.QueueItem(str(i)) for i in range(12000))).id)
        service = api.WorkbenchService(home)
        client = apiv1.ApiV1(service, FakeKeys([ADMIN]))
        connect = service.connection
        ticks = []

        def reader():
            connection = connect()
            connection.set_progress_handler(lambda: ticks.append(1), 100)
            return connection

        with patch.object(service, 'connection', reader):
            for state in ('done', 'unreachable'):
                with conn:
                    conn.execute('BEGIN')
                    conn.execute("UPDATE job_item SET state=? WHERE item_id NOT IN ('0', '1')", (state,))
                    conn.execute("UPDATE job_item SET state='probing' WHERE item_id='1'")
                ticks.clear()
                response = get(client, '/v1/jobs/' + job.id, key=ADMIN.key_id, query='progress=true')
                self.assertEqual(response.status_code, 200)
                view = response.json()
                self.assertEqual(view['state'], 'running')
                progress = view['progress']
                self.assertEqual((progress['total'], progress['finished'], progress['unfinished']), (12000, 11998, 2))
                counts = progress['by_state']
                self.assertEqual((counts[state], counts['pending'], counts['probing']), (11998, 1, 1))
                self.assertEqual(progress['last_seq'], store.last_seq(job.id))
                # Scanning even one VM instruction per item would require 120 callbacks.
                self.assertLess(len(ticks), 50)
