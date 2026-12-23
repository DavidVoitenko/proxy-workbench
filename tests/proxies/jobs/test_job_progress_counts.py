"""Job progress agrees with SQLite's grouped counts, including uncommitted changes."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs


SCOPE = jobs.Scope('fixture-collection', 'fixture-profile', 1)


class JobProgressCountTests(unittest.TestCase):
    def databases(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        migrated, _ = db.open_db(root / db.DB_FILENAME)
        self.enterContext(closing(migrated))
        standalone = self.enterContext(closing(sqlite3.connect(':memory:', isolation_level=None)))
        jobs.install_schema(standalone)
        for indexed, conn in ((True, migrated), (False, standalone)):
            indexes = {r[1] for r in conn.execute('PRAGMA index_list(job_item)')}
            self.assertEqual('job_item_state' in indexes, indexed)
            yield indexed, conn, jobs.JobStore(conn)

    def assert_grouped(self, conn, store, job_id):
        expected = dict.fromkeys(jobs.ITEM_STATES, 0)
        expected.update(conn.execute('SELECT state, count(*) FROM job_item WHERE job_id=? GROUP BY state',
                                     (job_id,)))
        total = sum(expected.values())
        finished = sum(expected[state] for state in jobs.TERMINAL_ITEM_STATES)
        progress = store.progress(job_id)
        self.assertEqual(dict(progress.by_state), expected)
        self.assertEqual((progress.total, progress.finished, progress.unfinished),
                         (total, finished, total - finished))
        return progress

    def test_all_item_states_are_scoped_to_their_job_including_empty_queues(self):
        for indexed, conn, store in self.databases():
            with self.subTest(indexed=indexed):
                queue = [jobs.QueueItem(f'item-{i}') for i in range(1200)]
                empty = store.submit('check', SCOPE, [])
                other = store.submit('check', SCOPE, queue[:11])
                mixed = store.submit('check', SCOPE, queue)
                store.start(mixed.id)
                items = iter(queue)
                with conn:
                    conn.execute('BEGIN')
                    # Different frequencies expose accidentally transposed counts.
                    for n, state in enumerate(jobs.ITEM_STATES, 1):
                        if state == 'pending':
                            continue
                        for _ in range(n):
                            key = next(items).item_id
                            if state == 'prefiltered':
                                store.mark_prefiltered(mixed.id, key)
                                continue
                            store.claim(mixed.id, item_id=key)
                            if state != 'probing':
                                observation = 'obs-' + key if state == 'done' else None
                                store.finish_item(mixed.id, key, state, observation_id=observation)
                self.assert_grouped(conn, store, mixed.id)
                self.assert_grouped(conn, store, empty.id)
                self.assert_grouped(conn, store, other.id)

    def test_prefilter_and_claim_are_visible_without_events_and_disappear_on_rollback(self):
        for indexed, conn, store in self.databases():
            with self.subTest(indexed=indexed):
                job = store.submit('check', SCOPE, [jobs.QueueItem('first'), jobs.QueueItem('second')])
                store.start(job.id)
                initial = self.assert_grouped(conn, store, job.id)
                conn.execute('BEGIN')
                try:
                    store.mark_prefiltered(job.id, 'first')
                    filtered = self.assert_grouped(conn, store, job.id)
                    self.assertEqual((filtered.last_seq, filtered.by_state['prefiltered']), (initial.last_seq, 1))
                    store.claim(job.id, item_id='first')
                    claimed = self.assert_grouped(conn, store, job.id)
                    self.assertEqual((claimed.last_seq, claimed.by_state['probing']), (initial.last_seq, 1))
                finally:
                    conn.rollback()
                restored = self.assert_grouped(conn, store, job.id)
                self.assertEqual(restored.by_state, initial.by_state)
                self.assertEqual(restored.last_seq, initial.last_seq)

    def test_legacy_state_values_are_retained_and_counted_as_unfinished(self):
        for indexed, conn, store in self.databases():
            with self.subTest(indexed=indexed):
                queue = [jobs.QueueItem(f'item-{i}') for i in range(1200)]
                job = store.submit('check', SCOPE, queue)
                # Both schema versions permit state names outside the current
                # state machine, including a missing value in an old row.
                states = ('done', 'legacy', 'legacy', 'other', 'DONE', '', None)
                conn.executemany('UPDATE job_item SET state=? WHERE job_id=? AND item_id=?',
                                 [(state, job.id, item.item_id) for state, item in zip(states, queue)])
                progress = self.assert_grouped(conn, store, job.id)
                self.assertEqual(progress.unfinished, len(queue) - 1)
