"""Resuming a growing queue excludes journaled members before admission."""
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from tests.proxies.checks import test_run_stream_resilience as fixture


class ResumeQueueCost(unittest.TestCase):
    def test_resume_only_submits_unqueued_members_and_finishes_the_interrupted_check(self):
        case = fixture.StreamResilience()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.submit([200] * 8, max_requests=9)
        case.stall_on = 5
        paused = case.execute('paused')
        self.assertEqual((paused['checked'], paused['pending']), (5, 1))
        saved = {item.item_id: item.observation_id for item in case.store.items(case.job)}
        self.assertEqual(len(saved), 6)

        submitted = []
        append = jobs.JobStore.append_run_batch

        def record(store, job, items, **kwargs):
            batch = list(items)
            submitted.extend(item.item_id for item in batch)
            return append(store, job, batch, **kwargs)

        case.resume()
        with patch.object(jobs.JobStore, 'append_run_batch', record):
            final = case.execute('succeeded')
        self.assertCountEqual(submitted, [db.endpoint_id(address) for address in case.addresses[6:]])
        self.assertCountEqual(case.calls, [*range(8), 5])
        self.assertEqual((final['checked'], final['passed'], final['requests']), (8, 8, 9))
        self.assertEqual((final['pending'], final['budget_remaining']['requests']), (0, 0))
        for key, observation in saved.items():
            if observation is not None:
                self.assertEqual(case.store.item(case.job, key).observation_id, observation)
