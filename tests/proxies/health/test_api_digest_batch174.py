"""Private batch summaries over loopback HTTP with a competing SQLite writer."""
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import job_digest as api_job_digest
from proxy_workbench.proxies.health import digest
from proxy_workbench.proxies.health import history
from tests.proxies.health import test_api_digest170 as api
from tests.proxies.jobs import test_recovery_snapshot167 as recovery


class DigestBatch(unittest.TestCase):
    setUp = api.JobDigest.setUp
    client = api.JobDigest.client
    start = api.JobDigest.start
    complete = api.JobDigest.complete
    segment = api.JobDigest.segment
    get = api.JobDigest.get
    hide = api.JobDigest.hide

    def batch(self, *ids):
        return 'progress?ids=' + ','.join(ids) + '&digest=true'

    def assert_full_scan_equal(self, path, reply):
        with patch.object(self.service._progress_version, 'sample', return_value=None):
            full = self.get(path)
        self.assertEqual(full.content, reply.content)
        self.assertEqual(full.headers['etag'], reply.headers['etag'])

    def test_prefetched_and_streaming_records_produce_identical_pages(self):
        ids = [self.complete(), self.complete()]
        path = self.batch(*ids)
        now = time.time() + 1
        self.service.clock = lambda: now
        with patch.object(history, '_records', wraps=history._records) as fetch:
            first = self.get(path)
            self.assertEqual(first.json()['visible'], 2)
            fetch.assert_not_called()
            # A change in the middle of the job must be seen even if the
            # row IDs, event sequence and progress counters have not changed.
            with self.conn:
                self.conn.execute("""UPDATE observations SET verdict=json_set(verdict,'$.valid_until',?)
                                      WHERE rowid IN (SELECT rowid FROM observations WHERE job_id=?
                                                      ORDER BY rowid LIMIT 1 OFFSET 2)""", (now - 1, ids[1]))
            reply = self.get(path, tag=first.headers['etag'])
            self.assertEqual([i['digest']['queue']['confirmed'] for i in reply.json()['items']], [6, 5])
            fetch.assert_not_called()
        self.assert_full_scan_equal(path, reply)
        # A cold read above the memory limit takes the original path.
        with patch.object(api_job_digest, '_PREFETCH_BYTES', 1), \
                patch.object(self.service._progress_version, 'digest_batch', return_value={}), \
                patch.object(history, '_records', wraps=history._records) as fetch:
            streamed = self.get(path)
            self.assertEqual(fetch.call_count, 12)
        self.assertEqual(streamed.content, reply.content)
        self.assertEqual(streamed.headers['etag'], reply.headers['etag'])

    def test_only_changed_job_is_measured_but_all_history_is_current(self):
        older, middle, newest = [self.complete() for _ in range(3)]
        now = time.time() + 2
        self.service.clock = lambda: now
        path = self.batch(newest, older, middle)
        first = self.get(path)
        self.assertEqual(first.json()['items'][0]['digest']['history']['fresh_jobs'], 3)
        initial = self.service._progress_version._digest_batch
        for marker in ('192.0.2.', '.invalid', 'fixture', self.group, 'reader', 'summary', *self.keys):
            self.assertNotIn(marker, repr(initial))
        with patch.object(digest, 'measure', wraps=digest.measure) as measure:
            self.get(path, 304, first.headers['etag'])
            measure.assert_not_called()
            # A different process edits a verdict in place, without changing
            # any event, item state, queue identity or observation ID.
            subprocess.run([sys.executable, '-B', '-c', """
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
with conn:
    conn.execute("UPDATE observations SET verdict=json_set(verdict,'$.valid_until',?) WHERE job_id=?",
                 (float(sys.argv[3]), sys.argv[2]))
conn.close()
""", str(self.service.db_path), middle, str(now - 1)], check=True, timeout=10)
            current = self.get(path, tag=first.headers['etag'])
            rows = current.json()['items']
            self.assertEqual([row['digest']['queue']['confirmed'] for row in rows], [6, 6, 0])
            self.assertEqual(rows[0]['digest']['history']['fresh_jobs'], 2)
            self.assertEqual([call.args[1]['job_id'] for call in measure.call_args_list], [middle])
            self.hide(middle)
            hidden = self.get(path, tag=current.headers['etag'])
            self.assertEqual(hidden.json()['items'][2]['status'], 404)
            self.assertEqual(hidden.json()['items'][0]['digest']['history']['jobs'], 2)
            self.assertEqual(measure.call_count, 1)
        self.assert_full_scan_equal(path, hidden)

    def test_time_access_profile_and_membership_are_rechecked(self):
        path = self.batch(self.complete(), self.complete())
        first = self.get(path)
        until, = self.conn.execute('SELECT max(valid_until) FROM results').fetchone()
        self.service.clock = lambda: until
        expired = self.get(path, tag=first.headers['etag'])
        self.assertEqual([r['digest']['queue']['confirmed'] for r in expired.json()['items']], [0, 0])
        self.assert_full_scan_equal(path, expired)
        self.service.clock = time.time
        self.assertEqual(self.get(path, tag=expired.headers['etag']).content, first.content)
        self.conn.execute("UPDATE accesses SET mode='other' WHERE endpoint_id=?", (self.keys[0],))
        self.conn.commit()
        revoked = self.get(path, tag=first.headers['etag'])
        self.assertEqual([r['digest']['queue']['unavailable'] for r in revoked.json()['items']], [1, 1])
        self.assert_full_scan_equal(path, revoked)
        self.conn.execute("UPDATE accesses SET mode='none'")
        self.conn.commit()
        self.get(path)
        rules = self.home / 'denylist.txt'
        rules.write_text('192.0.2.1\n')
        self.assertEqual(self.get(path, tag=first.headers['etag']).json()['visible'], 0)
        rules.write_text('')
        self.get(path)
        self.conn.execute("UPDATE profiles SET archived_at=1 WHERE id='fixture'")
        self.conn.commit()
        self.assertEqual(self.get(path, tag=first.headers['etag']).json()['visible'], 0)
        self.conn.execute("UPDATE profiles SET archived_at=NULL WHERE id='fixture'")
        self.conn.commit()
        self.get(path)
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (self.keys[0],))
        self.conn.commit()
        with patch.object(api_job_digest, '_fingerprint', side_effect=AssertionError):
            self.assertEqual(self.get(path, tag=first.headers['etag']).json()['visible'], 0)

    def test_pause_deadline_and_cancellation(self):
        completed = self.complete()
        paused = self.start()
        self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        path = self.batch(completed, paused)
        first = self.get(path)
        until = first.json()['items'][1]['digest']['wait_until']
        with patch.object(digest, 'measure', side_effect=AssertionError):
            self.get(path, 304, first.headers['etag'])
        self.service.clock = lambda: until
        due = self.get(path, tag=first.headers['etag'])
        self.assertNotIn('wait_until', due.json()['items'][1]['digest'])
        self.assert_full_scan_equal(path, due)
        self.store.cancel(paused)
        remaining = self.get(path, tag=due.headers['etag']).json()
        self.assertEqual(remaining['items'][1]['status'], 404)
        self.assertEqual(remaining['totals']['total'], 6)

    def test_twenty_paused_queues_revalidate_changed_waits_and_resume(self):
        ids, state = recovery.RecoverySnapshot.batch(self, count=20, size=6)
        self.service.clock = lambda: state['next_attempt_at'] - 1
        path = self.batch(*ids)
        first = self.get(path)
        self.assertEqual(first.json()['visible'], 20)
        observer = self.service._progress_version
        _, cached = observer._digest_batch
        self.assertEqual(len(cached), 20)
        self.assertLessEqual(max(len(entry[-1]) for entry in cached.values()), 32768)
        deadline = state['next_attempt_at'] + 10
        for key in ids[:2]:
            self.store.save_checkpoint(key, 'execution', dict(state, next_attempt_at=deadline))
        with patch.object(digest, 'measure', wraps=digest.measure) as measure:
            changed = self.get(path, tag=first.headers['etag'])
            self.assertEqual([call.args[1]['job_id'] for call in measure.call_args_list], ids[:2])
            self.assertEqual([r['digest']['wait_until'] for r in changed.json()['items']],
                             [deadline] * 2 + [state['next_attempt_at']] * 18)
            self.store.resume(ids[0])
            self.store.start(ids[0])
            running = self.get(path, tag=changed.headers['etag'])
            self.assertEqual(running.json()['items'][0]['status'], 404)
            self.assertEqual(running.json()['visible'], 19)
            self.assertEqual(measure.call_count, 2)
        self.assert_full_scan_equal(path, running)
        observer.close()
        self.assertIsNone(observer._digest_batch)

    def test_reader_scope_and_revocation_during_a_hit(self):
        path = self.batch(self.complete(), self.complete())
        self.get(path)
        self.grants['another'] = replace(self.reader, key_id='another')
        with patch.object(digest, 'measure', wraps=digest.measure) as read:
            self.get(path, key='another')
            self.assertEqual(read.call_count, 2)
            self.get(path)
            self.assertEqual(read.call_count, 4)
            self.grants['reader'] = replace(self.reader, pools=('elsewhere',))
            first = self.get(path)
            self.assertEqual(read.call_count, 6)
        self.during_hit(path, first, 401, lambda: self.grants.pop('reader'))

    def test_writer_hiding_history_during_a_hit_forces_a_new_snapshot(self):
        earlier, latest = self.complete(), self.complete()
        path = self.batch(latest, earlier)
        first = self.get(path)
        self.assertEqual(first.json()['items'][0]['digest']['history']['jobs'], 2)
        updated = self.during_hit(path, first, 200, lambda: self.hide(earlier))
        latest_row, old_row = updated.json()['items']
        self.assertEqual(latest_row['digest']['history']['jobs'], 1)
        self.assertEqual(old_row['status'], 404)
        self.assert_full_scan_equal(path, updated)

    def during_hit(self, path, first, status, change):
        began, release = threading.Event(), threading.Event()
        fingerprint = api_job_digest._fingerprint

        def slow(*args):
            value = fingerprint(*args)
            began.set()
            self.assertTrue(release.wait(5))
            return value

        with (patch.object(api_job_digest, '_fingerprint', slow),
              patch.object(digest, 'measure', side_effect=AssertionError), ThreadPoolExecutor(1) as pool):
            try:
                reply = pool.submit(self.get, path, status, first.headers['etag'])
                self.assertTrue(began.wait(5))
                change()
            finally:
                release.set()
            return reply.result(5)
