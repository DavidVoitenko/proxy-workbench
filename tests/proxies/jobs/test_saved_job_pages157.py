"""Loopback job streams over sparse windows, large scopes and server restarts."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs import test_job_stream169 as fixture


class SavedJobPages(unittest.TestCase):
    count = 260
    page = fixture.JobStreams.page
    frames = fixture.JobStreams.frames

    def setUp(self):
        fixture.JobStreams.setUp(self)
        self.store = jobs.JobStore(self.conn)

    def sparse(self):
        cursor = self.frames(limit=1)[0][0]
        self.conn.execute('BEGIN')
        self.conn.executemany('DELETE FROM membership WHERE endpoint_id=?',
                              [(end,) for end in self.ends[2:-3]])
        self.conn.commit()
        return cursor

    def test_seek_across_interior_gaps_with_smaller_and_larger_limits(self):
        cursor = self.sparse()
        reader = self.service._idle_stream_reader[1]
        ticks = []
        reader.set_progress_handler(lambda: ticks.append(1), 100)
        self.addCleanup(reader.set_progress_handler, None, 0)
        first = self.frames(cursor=cursor, limit=2)
        self.assertEqual([x['item_id'] for _, x in first], [self.ends[1], self.ends[-3]])
        cold = len(ticks)
        ticks.clear()
        self.assertEqual(self.frames(cursor=cursor, limit=2), first)
        self.assertLess(len(ticks) * 3, cold)
        self.assertEqual(self.frames(cursor=cursor, limit=1), first[:1])
        more = self.frames(cursor=cursor, limit=8)
        self.assertEqual(more, first + self.frames(cursor=first[-1][0]))
        self.assertEqual([x['item_id'] for _, x in more], [self.ends[1], *self.ends[-3:]])
        self.assertEqual(self.frames(cursor=cursor, limit=9), more)
        self.assertEqual(self.frames(cursor=more[-1][0]), [])

    def test_dense_resumed_page_probes_small_queue_only_once(self):
        cursor = self.frames(limit=1)[0][0]
        with patch.object(jobs.JobStore, '_has_queue_index', autospec=True,
                          side_effect=jobs.JobStore._has_queue_index) as probe:
            rows = self.frames(cursor=cursor, limit=128)
        self.assertEqual([x['item_id'] for _, x in rows], self.ends[1:129])
        self.assertEqual(probe.call_count, 1)

    def test_sparse_tail_after_the_first_batch_is_rechecked_after_a_commit(self):
        cursor = self.frames(limit=1)[0][0]
        self.conn.execute('BEGIN')
        self.conn.executemany('DELETE FROM membership WHERE endpoint_id=?',
                              [(end,) for end in self.ends[34:]])
        self.conn.commit()
        first = self.frames(cursor=cursor, limit=65)
        self.assertEqual([x['item_id'] for _, x in first], self.ends[1:34])
        self.assertEqual(self.frames(cursor=cursor, limit=65), first)
        db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, self.ends[-1])
        self.conn.commit()
        last = self.frames(cursor=first[-1][0])
        self.assertEqual([x['item_id'] for _, x in last], [self.ends[-1]])
        self.assertEqual(self.frames(cursor=cursor, limit=65), first + last)

    def test_cache_is_before_validation_and_only_for_the_authorized_commit(self):
        cursor = self.sparse()
        self.conn.execute("UPDATE observations SET verdict='invalid' WHERE id=?", (self.ends[-3],))
        self.conn.commit()
        for _ in range(2):
            rows = self.frames(cursor=cursor, limit=2)
            self.assertEqual([row['item_id'] for _, row in rows], [self.ends[1], self.ends[-2]])
        self.keys.principals['reader'] = replace(self.reader, collections=('elsewhere',))
        self.page(cursor=cursor, status=404)
        self.keys.principals['reader'] = replace(self.reader, permissions=frozenset({'jobs.read'}))
        self.page(cursor=cursor, status=403)
        self.keys.principals['reader'] = self.reader
        self.conn.execute('BEGIN IMMEDIATE')
        db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, self.ends[2])
        db.remove_member(self.conn, db.PUBLIC_COLLECTION_ID, self.ends[1])
        self.assertEqual(self.frames(cursor=cursor, limit=2), rows)
        self.conn.commit()
        rows = self.frames(cursor=cursor, limit=2)
        self.assertEqual([row['item_id'] for _, row in rows], [self.ends[2], self.ends[-2]])

    def test_one_scope_decode_per_unchanged_stream_and_fresh_reads_between_batches(self):
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1, filters={'ids': self.ends})
        self.conn.execute('UPDATE job SET scope_json=? WHERE id=?', (scope.to_json(), self.job))
        self.conn.commit()
        with patch.object(jobs.Scope, 'from_json', wraps=jobs.Scope.from_json) as decode:
            expected = self.frames(limit=100)
        self.assertEqual(decode.call_count, 1)
        read = jobs.JobStore.result_events
        pinned, release = threading.Event(), threading.Event()

        def hold(store, *args, **kwargs):
            rows = read(store, *args, **kwargs)
            pinned.set()
            self.assertTrue(release.wait(5))
            return rows

        with (patch.object(jobs.JobStore, 'result_events', hold),
              patch.object(jobs.Scope, 'from_json', wraps=jobs.Scope.from_json) as decode,
              ThreadPoolExecutor(1) as pool):
            future = pool.submit(self.frames, limit=100)
            try:
                self.assertTrue(pinned.wait(5))
                changed = replace(scope, profile_revision=2)
                self.conn.execute('UPDATE job SET scope_json=?,profile_revision=2 WHERE id=?',
                                  (changed.to_json(), self.job))
                self.conn.commit()
            finally:
                release.set()
            self.assertEqual(future.result(), expected[:32])
            self.assertEqual(decode.call_count, 2)
        self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)

    def test_event_data_keeps_number_checks_and_handles_legacy_json_blobs(self):
        cursor, first = self.frames('events', limit=1)[0]

        def write(raw):
            self.conn.execute('UPDATE job_event SET data_json=? WHERE job_id=? AND seq=?',
                              (raw, self.job, first['seq'] + 1))
            self.conn.commit()

        write('{"n":1.5,"idempotency_key":"private-marker"}'.encode('utf-16'))
        self.assertEqual(self.frames('events', cursor, limit=1)[0][1]['data'], {'n': 1.5})
        for number in ('NaN', '1e1000'):
            write('{"nested":[' + number + ']}')
            self.page('events', cursor, limit=1, status=500)

    def test_commit_then_resume_both_streams_on_a_new_http_server(self):
        scope = self.store.finish(self.job).scope
        self.job = self.store.submit('check', scope, map(jobs.QueueItem, self.ends[:4])).id
        self.store.start(self.job)
        self.store.finish_scan_batch(self.job, [(e, 'done', e, None) for e in self.ends[:2]])
        results = self.frames()
        events = self.frames('events')
        self.conn.execute('BEGIN IMMEDIATE')
        self.store.finish_scan_batch(self.job, [(e, 'done', e, None) for e in self.ends[2:4]])
        self.store.emit(self.job, 'job.progress', data={'nested': [1.25, {'value': True}],
                                                       'idempotency_key': 'private-marker'})
        self.assertEqual(self.frames(cursor=results[-1][0]), [])
        self.assertEqual(self.frames('events', events[-1][0]), [])
        self.conn.commit()
        self.server.shutdown()
        self.server.server_close()
        with (patch.object(api, 'LegacyKeyStore', return_value=self.keys),
              patch.object(api, 'key_manager', return_value=None)):
            self.server = api.make_api_server(self.service.data, port=0)
        thread = threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        results += self.frames(cursor=results[-1][0])
        events += self.frames('events', events[-1][0])
        self.assertEqual([row['item_id'] for _, row in results], self.ends[:4])
        self.assertEqual([row for _, row in events], [event.to_json() for event in self.store.events(self.job)])
        self.assertNotIn('private-marker', str(events))
        self.assertEqual(self.frames(cursor=results[-1][0]), [])
        self.assertEqual(self.frames('events', events[-1][0]), [])
