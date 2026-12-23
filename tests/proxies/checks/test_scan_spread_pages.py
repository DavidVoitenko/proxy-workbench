"""A full scan can start on the first port before reading the rest of the collection."""
import asyncio
import socket
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import PROFILE, database, tracked_job
from tests.support.workbench_support import add_candidate


class ScanSpreadPagesTests(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.conn, _ = self.enterContext(database(0))
        self.calls = []
        self.pages = []

    def scan(self, addresses, *, max_requests=None):
        for proxy in reversed(addresses):
            add_candidate(self.conn, proxy)
        self.conn.commit()
        # A tracked job already has its scope count. These page reads are
        # solely for feeding the workers, not for computing the denominator.
        job = tracked_job(self.conn, addresses)
        self.store, self.job_id = job['job_store'], job['job_id']
        original = p._candidate_batches

        def batches(*args, **kwargs):
            for page in original(*args, **kwargs):
                self.pages.append(len(page))
                yield page

        async def probe(proxy, config, limiter):
            self.calls.append((proxy, len(self.pages)))
            sample = dict(target=0, attempt=1, ok=True, status=200, ms=5, bytes=2)
            return p.summarize(proxy, [sample], config)

        state = {}
        config = {'targets': [{'url': 'https://service.invalid/'}], 'attempts': 1}
        with patch.object(p, 'CANDIDATE_PAGE', 8), patch.object(p, '_candidate_batches', batches):
            asyncio.run(p.scan(self.conn, config, profile_id=PROFILE, workers=1, rate=0, want=0,
                               max_requests=max_requests, probe=probe, progress=False, run_state=state, **job))
        self.assertEqual(state['scope_candidates'], len(addresses))
        self.assertEqual((state['requests'], state['checked'], state['passed']), (len(self.calls),) * 3)
        return state

    def test_full_scan_starts_on_page_one_and_visits_each_port_in_host_rounds(self):
        # The first four pages contain only ports of the first host.
        hosts = [('a.invalid', 32), ('b.invalid', 9), ('c.invalid', 4)]
        addresses = [f'http://{host}:{8000+i}' for host, count in hosts for i in range(count)]
        state = self.scan(addresses)
        expected = [f'http://{host}:{8000+i}' for i in range(32) for host, count in hosts if i < count]
        self.assertEqual([proxy for proxy, _ in self.calls], expected)
        self.assertEqual((state['stop_reason'], state['pending']), ('complete', 0))
        self.assertEqual(self.store.progress(self.job_id).finished, len(addresses))
        self.assertEqual(sum(self.pages), len(addresses))
        self.assertEqual(self.calls[0][1], 1, self.pages)

    def test_one_request_limit_stops_before_reading_other_pages_and_leaves_the_tail_pending(self):
        addresses = [f'http://one.invalid:{8000+i}' for i in range(48)]
        state = self.scan(addresses, max_requests=1)
        self.assertEqual((state['stop_reason'], state['pending']), ('E_LIMIT_BUDGET', len(addresses) - 1))
        self.assertEqual([proxy for proxy, _ in self.calls], addresses[:1])
        first, *pending = self.store.items(self.job_id)
        self.assertEqual((first.endpoint_id, first.state), (db.endpoint_id(addresses[0]), 'done'))
        self.assertIsNotNone(first.observation_id)
        self.assertEqual([item.endpoint_id for item in pending], list(map(db.endpoint_id, addresses[1:])))
        self.assertTrue(all(item.state == 'pending' and item.observation_id is None and item.error_code is None
                            for item in pending))
        self.assertEqual([r[0] for r in self.conn.execute('SELECT proxy FROM results')], addresses[:1])
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
        self.assertEqual(self.pages, [8])
