"""Resuming a protocol-filtered stream skips members already in the journal."""
import asyncio
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_run_stream_resilience as fixture
from tests.support.workbench_support import add_candidates


class ProtocolResume(unittest.TestCase):
    def setUp(self):
        case = self.case = fixture.StreamResilience()
        self.addCleanup(case.doCleanups)
        case.setUp()
        add_candidates(case.conn, ['socks5h://outside.invalid:1080', 'http://outside.invalid:80'])
        add_candidates(case.conn, [f'http://other{i}.invalid:80' for i in range(12)], collection_id=case.group)
        case.conn.commit()

    def execute_with_submissions(self):
        submitted = []
        append = jobs.JobStore.append_run_batch

        def record(store, job, items, **kwargs):
            batch = list(items)
            submitted.extend(item.item_id for item in batch)
            return append(store, job, batch, **kwargs)

        with patch.object(jobs.JobStore, 'append_run_batch', record):
            return self.case.execute('succeeded'), submitted

    def test_api_resumes_pending_socks5h_without_readmitting_the_known_prefix(self):
        case = self.case
        case.statuses = [200] * 8
        case.addresses = [f'{"socks5h" if i % 2 else "socks5"}://192.0.2.{i+1}:1080' for i in range(8)]
        case.urls = [f'https://list.invalid/{i}' for i in range(8)]
        case.gates = [asyncio.Event() for _ in case.urls]
        case.gates[0].set()
        case.job = case.post('/v1/checks/run', collection_id=case.group, profile_id='fixture',
                             protocol='socks5', workers=1, check_as_collected=True, reuse_fresh=False,
                             max_seconds=15, budget={'max_requests': 10, 'max_items': 8})['job_id']
        case.path = '/v1/jobs/' + case.job
        case.stall_on = 5
        paused = case.execute('paused')
        self.assertEqual((paused['checked'], paused['pending']), (5, 1))
        previous = {item.item_id: item.observation_id for item in case.store.items(case.job)}
        case.resume()
        final, submitted = self.execute_with_submissions()
        self.assertCountEqual(submitted, [db.endpoint_id(url) for url in case.addresses[6:]])
        self.assertCountEqual(case.calls, [*range(8), 5])
        self.assertEqual((final['checked'], final['passed'], final['requests'], final['pending']), (8, 8, 9, 0))
        for key, observation in previous.items():
            if observation is not None:
                self.assertEqual(case.store.item(case.job, key).observation_id, observation)

    def test_both_query_plans_match_normal_selection_minus_queued_items(self):
        case = self.case
        members = [f'{scheme}://member{i}.invalid:1080'
                   for scheme in ('http', 'https', 'socks4', 'socks5', 'socks5h') for i in range(4)]
        add_candidates(case.conn, reversed(members), collection_id=case.group)
        case.conn.commit()
        case.submit([200])
        job = case.store.start(case.job)
        initial = p.collection_queue(case.conn, case.group)[::2]
        case.store.append_run_batch(case.job, initial)
        known = {item.item_id for item in initial}
        for protocol in p.PROTOCOLS:
            expected = [item for item in p.collection_queue(case.conn, case.group, protocol=protocol)
                        if item.item_id not in known]
            for page in (4, 4096):
                with self.subTest(protocol=protocol, page=page), patch.object(p, 'CANDIDATE_PAGE', page):
                    for limit in (None, 2):
                        actual = p.collection_queue(case.conn, case.group, protocol=protocol,
                                                    exclude_job_id=job.id, limit=limit)
                        self.assertEqual(actual, expected[:limit])
        with self.assertRaises(ValueError):
            p.collection_queue(case.conn, case.group, protocol='unsupported', exclude_job_id=job.id)

    def test_initial_batch_materializes_only_the_job_limit(self):
        case = self.case
        case.addresses = sorted(row[0] for row in p.collection_candidates(case.conn, case.group))
        case.statuses = [200] * len(case.addresses)
        case.urls = ['https://list.invalid/0']
        case.gates = [asyncio.Event()]
        case.gates[0].set()
        case.job = case.post('/v1/checks/run', collection_id=case.group, profile_id='fixture',
                             workers=1, check_as_collected=True, reuse_fresh=False, max_seconds=15,
                             budget={'max_items': 3})['job_id']
        case.path = '/v1/jobs/' + case.job
        final, submitted = self.execute_with_submissions()
        self.assertEqual(submitted, [db.endpoint_id(url) for url in case.addresses[:3]])
        self.assertCountEqual(case.calls, range(3))
        self.assertEqual((final['checked'], final['requests']), (3, 3))
