"""Stored checks must never resolve configured source lists, even on resume."""
import unittest
from dataclasses import replace

from tests.proxies.checks import test_api_combined_run as fx


class StoredRun(unittest.TestCase):
    def setUp(self):
        c = self.c = fx.CombinedRun()
        self.addCleanup(c.doCleanups)
        c.setUp()
        c.sources.side_effect = AssertionError('resolved sources for a stored-only check')
        self.addCleanup(c.sources.assert_not_called)
        self.body = dict(collection_id=c.group, profile_id='fixture', no_sources=True)
        self.url = '/v1/checks/run'

    def add(self, *addresses):
        for address in addresses:
            fx.add_candidate(self.c.conn, address, collection_id=self.c.group)
        self.c.conn.commit()

    def test_limit_and_explicit_scope(self):
        c = self.c
        self.add(fx.A, fx.B)
        c.submit(no_sources=True, budget={'max_items': 1})
        self.assertEqual(c.details()['phase'], 'check')
        result = c.execute('succeeded')
        self.assertTrue(result['no_sources'])
        self.assertEqual((result['checked'], result['collect']['requests'], result['collect']['sources_total']),
                         (1, 0, 0))
        self.assertIn(c.checks[0], (fx.A, fx.B))
        self.assertFalse(c.reads)
        self.assertFalse((c.home / 'exports' / 'current.json').exists())
        self.assertFalse((c.home / 'last-profile.txt').exists())

    def test_empty_collection_stays_empty(self):
        c = self.c
        c.submit(no_sources=True)
        report = c.execute('succeeded')
        self.assertEqual((report['checked'], c.checks, c.reads), (0, [], []))

    def test_pause_resume_does_not_expand_membership(self):
        c = self.c
        self.add(fx.A, fx.B)
        c.pause_on = 'check'
        c.submit(no_sources=True)
        self.assertEqual(c.execute('paused')['progress']['total'], 2)
        self.add(fx.C)
        c.restart_api()
        self.assertEqual(c.post(c.path + '/resume', 'resume').status_code, 200)
        self.assertEqual(c.execute('succeeded')['checked'], 2)
        self.assertCountEqual(c.checks[1:], [fx.A, fx.B])
        self.assertFalse(c.reads)

    def test_reject_implicit_targets_and_conflicting_collection_options(self):
        c = self.c
        for n, change in enumerate((dict(no_sources='true'), dict(collect_budget={}),
                                    dict(check_as_collected=True), dict(prioritize_sources=True),
                                    dict(collection_id=None), dict(profile_id=None))):
            body = {k: v for k, v in (self.body | change).items() if v is not None}
            self.assertEqual(c.post(self.url, str(n), **body).status_code, 400, change)
        self.assertEqual(c.store.jobs(), [])

    def test_replay_rechecks_access_and_cannot_enable_feeds(self):
        c = self.c
        accepted = c.post(self.url, 'nonce', **self.body)
        self.assertTrue(accepted.json()['no_sources'])
        c.keys.principals[fx.ADMIN.key_id] = replace(fx.ADMIN, collections=(fx.db.PUBLIC_COLLECTION_ID,))
        self.assertEqual(c.post(self.url, 'nonce', **self.body).status_code, 404)
        c.keys.principals[fx.ADMIN.key_id] = fx.ADMIN
        c.restart_api()
        self.assertEqual(c.post(self.url, 'nonce', **self.body).json()['job_id'], accepted.json()['job_id'])
        self.assertEqual(c.post(self.url, 'nonce', **(self.body | dict(no_sources=False))).status_code, 409)
        self.assertEqual(len(c.store.jobs()), 1)
