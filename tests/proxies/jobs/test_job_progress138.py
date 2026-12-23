"""One authorized API snapshot supplies both ETA and progress on every poll."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.jobs import test_api_progress_cost as fixture


class JointProgress(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.ProgressCost()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.scope = jobs.Scope(fixture.db.PUBLIC_COLLECTION_ID, 'fixture', 1,
                                filters={'check_as_collected': True, 'reuse_fresh': False, 'want': 20})
        case.running(8000)
        case.store.submit('check', jobs.Scope('other', 'fixture', 1),
                          [jobs.QueueItem(f'private-{n}') for n in range(8)])
        case.store.finish_scan_batch(case.job, [(f'item-{n}', 'done', f'obs-{n}', None) for n in range(8)])
        self.save(8)

    def save(self, count):
        case = self.case
        case.store.save_checkpoint(case.job, 'execution', dict(
            seconds=4, checked=count, pending=8000-count, found=count, requests=count,
            queue_seq=case.store.last_seq(case.job)), emit=False)

    def poll(self, key=fixture.ADMIN.key_id):
        case = self.case
        case.sql.clear()
        reply = fixture.get(case.api, '/v1/jobs/' + case.job, key=key, query='progress=true&eta=true')
        self.assertEqual(reply.status_code, 200 if key == fixture.ADMIN.key_id else 404)
        self.assertNotIn('private-', str(reply.json()))
        return reply.json()

    def test_repeated_polls_do_not_walk_the_dominant_queue_or_reread_checkpoints(self):
        case = self.case
        original = case.service.connection
        ticks = []

        def reader():
            conn = original()
            conn.set_progress_handler(lambda: ticks.append(1), 100)
            return conn

        with patch.object(case.service, 'connection', reader):
            for expected_counts in (1, 0, 0):
                ticks.clear()
                data = self.poll()
                self.assertEqual((data['progress']['total'], data['progress']['finished']), (8000, 8))
                self.assertEqual((data['eta']['pending'], data['eta']['eta_goal_s']), (7992, 6))
                self.assertEqual(sum('SCOPE_JSON' in sql for sql in case.sql), 1)
                self.assertEqual(sum('CHECKPOINT' in sql for sql in case.sql), 2)
                self.assertEqual(sum('JOB_EVENT' in sql for sql in case.sql), expected_counts)
                self.assertEqual(sum('FROM JOB_ITEM' in sql for sql in case.sql), expected_counts)
                self.assertLess(len(ticks), 50)
            self.poll('other')
            self.assertFalse(any('JOB_ITEM' in s or 'CHECKPOINT' in s for s in case.sql))

    def test_commit_between_counts_and_checkpoint_becomes_visible_on_next_poll(self):
        case = self.case
        case.conn.execute('BEGIN IMMEDIATE')
        case.store.finish_scan_batch(case.job, [('item-8', 'done', 'obs-8', None)])
        case.store.pause(case.job)
        self.save(9)
        case.before_checkpoint = case.conn.commit
        first = self.poll()
        self.assertFalse(case.conn.in_transaction)
        self.assertEqual((first['state'], first['progress']['finished'], first['eta']['checked']), ('running', 8, 8))
        second = self.poll()
        self.assertEqual((second['state'], second['progress']['finished'], second['eta']['checked']), ('paused', 9, 9))
        self.assertEqual(second['eta']['eta_goal_reason'], 'paused')
        case.store.resume(case.job)
        case.store.start(case.job)
        stale = self.poll()
        self.assertNotIn('sampled_at', stale)
        self.assertEqual(stale['eta']['eta_goal_reason'], 'awaiting_checkpoint')
        self.save(9)
        current = self.poll()
        self.assertEqual(current['eta'], case.store.run_eta(case.job))
        # Claiming has no event of its own. Sequence-only caching would
        # keep returning the old queue even after the claim commits.
        case.store.claim(case.job, item_id='item-9')
        after = self.poll()
        self.assertEqual(current['progress']['last_seq'], after['progress']['last_seq'])
        self.assertEqual(after['progress']['by_state']['probing'], 1)
