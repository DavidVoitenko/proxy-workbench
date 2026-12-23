"""Cursor reads while an incremental run appends items with no observations."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs import test_job_stream169 as fixture
from tests.support.workbench_support import add_candidate, store_profile


class CursorReads(unittest.TestCase):
    count = 3
    page = fixture.JobStreams.page
    frames = fixture.JobStreams.frames

    def setUp(self):
        fixture.JobStreams.setUp(self)
        self.store = jobs.JobStore(self.conn)
        self.store.finish(self.job)
        store_profile(self.conn, 'fixture', {})
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, 'fixture', 1, filters={'check_as_collected': True})
        self.job = self.store.submit('run', scope).id
        self.store.start(self.job)
        self.append(self.ends[:1], measured=True)
        self.cursor, _ = self.frames(limit=1)[0]
        self.next_port = 10000

    def append(self, ends, *, measured=False):
        self.store.append_run_batch(self.job, [jobs.QueueItem(e, access_id=db.PUBLIC_ACCESS_ID, access_revision=1)
                                               for e in ends])
        for i in range(0, len(ends), jobs.SCAN_BATCH_SIZE):
            self.store.finish_scan_batch(self.job, [
                (e, 'done', e, None) if measured else (e, 'partial', None, None)
                for e in ends[i:i + jobs.SCAN_BATCH_SIZE]])
        self.conn.commit()

    def gap(self, size):
        self.conn.execute('BEGIN')
        ends = [add_candidate(self.conn, f'http://192.0.2.2:{port}')
                for port in range(self.next_port, self.next_port + size)]
        self.next_port += size
        self.append(ends)

    def test_same_cursor_skips_only_an_empty_prefix_and_keeps_the_next_result(self):
        self.gap(512)
        ticks = []
        reader = self.service._idle_stream_reader[1]
        reader.set_progress_handler(lambda: ticks.append(1), 100)
        self.addCleanup(reader.set_progress_handler, None, 0)
        for count in (0, 2):
            if count:
                self.append(self.ends[1:], measured=True)
            ticks.clear()
            first = self.frames(cursor=self.cursor)
            scanned = len(ticks)
            self.assertEqual([row['data']['proxy'] for _, row in first], self.addresses[1:count + 1])
            ticks.clear()
            self.assertEqual(self.frames(cursor=self.cursor, limit=1), first[:1])
            self.assertLess(len(ticks) * 3, scanned)
            if count:
                self.assertEqual(self.frames(cursor=first[0][0]), first[1:])
                self.assertEqual(self.page(cursor=first[-1][0]), '')
        self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)

    def test_unchanged_journal_does_not_hide_restored_members_or_bypass_access(self):
        self.gap(256)
        self.append(self.ends[1:], measured=True)
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (self.ends[1],))
        self.conn.commit()
        for _ in range(2):
            self.assertEqual(self.frames(cursor=self.cursor, limit=1)[0][1]['data']['proxy'], self.addresses[2])
        self.keys.principals['reader'] = replace(self.reader, collections=('other',))
        self.page(cursor=self.cursor, status=404)
        self.keys.principals['reader'] = replace(self.reader, permissions=frozenset({'jobs.read'}))
        self.page(cursor=self.cursor, status=403)
        self.keys.principals['reader'] = self.reader
        db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, self.ends[1])
        self.conn.commit()
        self.assertEqual(self.frames(cursor=self.cursor, limit=1)[0][1]['data']['proxy'], self.addresses[1])

    def test_commit_after_sampling_before_begin_cannot_apply_an_old_gap(self):
        self.gap(256)
        self.append(self.ends[1:2], measured=True)
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (self.ends[1],))
        self.conn.commit()
        self.assertEqual(self.page(cursor=self.cursor), '')
        observer = self.service._progress_version
        sample = observer.sample
        sampled, committed = threading.Event(), threading.Event()

        def hold(path):
            version = sample(path)
            sampled.set()
            self.assertTrue(committed.wait(5))
            return version

        with patch.object(observer, 'sample', hold), ThreadPoolExecutor(1) as pool:
            reply = pool.submit(self.frames, cursor=self.cursor)
            try:
                self.assertTrue(sampled.wait(5))
                db.add_member(self.conn, db.PUBLIC_COLLECTION_ID, self.ends[1])
                self.conn.commit()
            finally:
                committed.set()
            self.assertEqual(reply.result()[0][1]['data']['proxy'], self.addresses[1])

    def test_wait_on_empty_gap_delivers_later_commit_with_history(self):
        self.gap(256)
        self.assertEqual(self.page(cursor=self.cursor), '')
        scanned = threading.Event()
        fetch = jobs.JobStore.result_events

        def observe(store, *args, **kwargs):
            rows = fetch(store, *args, **kwargs)
            scanned.set()
            return rows

        with patch.object(jobs.JobStore, 'result_events', observe), ThreadPoolExecutor(1) as pool:
            reply = pool.submit(self.frames, cursor=self.cursor, limit='1&wait_s=2&history=true')
            self.assertTrue(scanned.wait(5))
            self.append(self.ends[1:2], measured=True)
            (cursor, event), = reply.result()
        self.assertEqual(event['data']['proxy'], self.addresses[1])
        self.assertEqual(event['data']['history'], {'completed_intervals': 0})
        self.assertEqual(self.page(cursor=cursor), '')
