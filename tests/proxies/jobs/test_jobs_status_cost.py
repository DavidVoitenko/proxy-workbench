"""Polling a busy job and persisting its counters need no extra scope decodes."""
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


class JobStatusCost(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn, _ = db.open_db(self.home / db.DB_FILENAME)
        self.enterContext(closing(self.conn))
        self.store = jobs.JobStore(self.conn)
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1,
                           filters={'ids': [f'private-item-{n}' for n in range(1000)]})
        self.job = self.store.start(self.store.submit('check', scope, [jobs.QueueItem('first')]).id)

    def test_event_polls_only_decode_the_scope_for_authorization(self):
        reader = apiv1.Principal('reader', collections=(self.job.collection_id,), permissions=ADMIN.permissions)
        client = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([reader]))
        path = f'/v1/jobs/{self.job.id}/events'
        with patch.object(jobs.Scope, 'from_json', wraps=jobs.Scope.from_json) as decode:
            response = get(client, path, key=reader.key_id)
            self.assertEqual(response.status_code, 200)
            frames = list(response.stream)
            self.assertEqual(len(frames), self.store.last_seq(self.job.id))
            self.assertNotIn('private-item-', str(frames))
            cursor = frames[-1].splitlines()[0].removeprefix('id: ')
            resumed = get(client, path, key=reader.key_id, query='cursor=' + cursor)
            self.assertEqual(resumed.status_code, 200)
            self.assertEqual(list(resumed.stream), [])
        self.assertEqual(decode.call_count, 2)

    def test_queue_and_budget_checks_use_the_current_transaction_without_loading_filters(self):
        store, key = self.store, self.job.id
        sql = []
        self.conn.set_trace_callback(sql.append)
        self.conn.execute('BEGIN')
        try:
            counters = {'budget_remaining': {'requests': 7}}
            store.save_checkpoint(key, 'execution', counters, emit=False)
            self.assertEqual(store.checkpoint(key)['execution']['state'], counters)
            self.assertEqual(store.unfinished(key), 1)
            self.assertEqual([item.item_id for item in store.items(key)], ['first'])
            self.assertTrue(self.conn.in_transaction)
        finally:
            self.conn.rollback()
            self.conn.set_trace_callback(None)
        self.assertIsNone(store.checkpoint(key, 'execution'))
        self.assertNotIn('scope_json', ' '.join(sql).lower())

    def test_missing_and_invalid_jobs_still_reject_reads_and_writes(self):
        store = self.store
        for action in (store.items, store.unfinished, store.checkpoint, store.events,
                       lambda key: store.save_checkpoint(key, 'execution', {}, emit=False)):
            for key, error in (('missing', jobs.JobNotFound), (' ', jobs.Validation), ('x' * 257, jobs.Validation)):
                with self.subTest(action=action, key=key), self.assertRaises(error):
                    action(key)
        self.assertFalse(self.conn.in_transaction)
