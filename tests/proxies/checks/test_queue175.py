"""Restart a nearly complete queue using only local SQLite rows."""
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_api_run_overlap as fixture
from tests.support.workbench_support import add_candidates


class QueueRestart(unittest.TestCase):
    def paused(self, size, slots):
        case = fixture.ApiRunOverlapTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        budget = {'max_requests': size}
        if slots is not None:
            budget['max_items'] = size + slots
        case.submit(protocol='http', budget=budget)
        conn, store, key = case.conn, case.store, case.job
        stored = [f'http://known{i:06}.invalid:80' for i in range(size)]
        add_candidates(conn, stored, collection_id=case.group)
        store.start(key)
        queue = proxytool.collection_queue(conn, case.group)
        store.append_run_batch(key, queue)
        with store._write():
            for begin in range(0, size - 1, jobs.SCAN_BATCH_SIZE):
                batch = queue[begin:min(begin + jobs.SCAN_BATCH_SIZE, size - 1)]
                store.finish_scan_batch(key, [(i.item_id, 'done', 'obs-' + i.item_id, None) for i in batch])
            store.claim(key, item_id=queue[-1].item_id)
            store.save_checkpoint(key, 'collection', dict(requests=1, added=size, bytes=234), emit=False)
            store.save_checkpoint(key, 'execution', dict(requests=size, checked=size-1, pending=1,
                                                        scope_candidates=size, bytes=123), emit=False)
        store.pause(key, idempotency_key='pause-first')
        return case

    def test_control_replay_skips_measurement_events_and_survives_rollback(self):
        case = self.paused(4096, None)
        conn, key = case.conn, case.job
        store = jobs.JobStore(conn)
        seq = store.last_seq(key)
        ticks = []
        conn.set_progress_handler(lambda: ticks.append(1), 100)
        try:
            self.assertEqual(store.resume(key, idempotency_key='again').state, 'queued')
        finally:
            conn.set_progress_handler(None, 0)
        self.assertLess(len(ticks), 50)
        self.assertEqual(store.last_seq(key), seq + 1)
        self.assertEqual(store.pause(key, idempotency_key='pause-first').state, 'queued')
        store.pause(key, idempotency_key='pause-again')
        self.assertEqual(store.resume(key, idempotency_key='again').state, 'paused')
        conn.execute('BEGIN')
        try:
            store.resume(key, idempotency_key='retry')
            store.cancel(key, idempotency_key='cancel')
        finally:
            conn.rollback()
        self.assertEqual(store.resume(key, idempotency_key='retry').state, 'queued')
        self.assertEqual(store.cancel(key, idempotency_key='cancel').state, 'cancelled')
        # A legacy database without the optional index must give the same answer.
        conn.execute('DROP INDEX job_event_transition')
        self.assertEqual(store.resume(key, idempotency_key='retry').state, 'cancelled')
        self.assertEqual(store.unfinished(key), 1)

    def test_exhausted_run_seals_only_new_members_in_order_up_to_remaining_limit(self):
        for slots in (0, 1, None):
            with self.subTest(slots=slots):
                case = self.paused(128, slots)
                before = case.store.items(case.job)
                late = ['http://a.invalid:80', 'http://z.invalid:80']
                add_candidates(case.conn, [late[1], 'https://other.invalid:443', late[0]], collection_id=case.group)
                add_candidates(case.conn, ['http://outside.invalid:80'])
                case.post(case.path + '/resume')
                selected = []
                choose = proxytool.collection_queue

                def record(*args, **kwargs):
                    items = choose(*args, **kwargs)
                    selected.extend(i.item_id for i in items)
                    return items

                with patch.object(proxytool, 'collection_queue', record):
                    report = case.execute('partial')
                expected = [db.endpoint_id(url) for url in late[:slots]]
                self.assertEqual(selected, expected)
                queue = case.store.items(case.job)
                self.assertEqual(queue[:128], before)
                self.assertEqual([i.item_id for i in queue[128:]], expected)
                self.assertEqual((case.reads, case.checks), ([], []))
                self.assertEqual((report['checked'], report['pending']), (127, 1 + len(expected)))
                self.assertEqual((report['requests'], report['bytes'], report['collect']['bytes']), (128, 123, 234))
                self.assertEqual(report['stop_reason'], 'E_LIMIT_BUDGET')
                self.assertTrue(case.store.checkpoint(case.job, 'collection')['state']['queue_ready'])
