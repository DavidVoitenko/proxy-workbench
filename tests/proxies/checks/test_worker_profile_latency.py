"""Named service latency decisions on the real worker, request and budget paths."""
import asyncio
from collections import Counter
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import profiles, engine as p, service_catalog as servicecatalog
from tests.support.workbench_support import add_candidate


PROXY = 'http://192.0.2.19:8080'
BODY = b'healthy'
LATENCY = 'E_TARGET_LATENCY_EXCEEDED'


class WorkerProfileLatency(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workbench = self.enterContext(p.Workbench(self.home))
        add_candidate(self.workbench.conn, PROXY)
        self.workbench.conn.commit()
        self.calls = Counter()
        self.success_bytes = 0

    def preset(self, key):
        names = self.urls.get(key, (key,))
        probes = tuple(servicecatalog.Probe(name, f'https://{name}.invalid/health', 'GET', (200,),
                                            'healthy', None, (), 'fixture', 'fixture') for name in names)
        return SimpleNamespace(probes=probes, title_ru=key)

    def client(self, proxy, config):
        async def answer(request):
            key = request.url.host.split('.')[0]
            self.calls[key] += 1
            if getattr(self, 'overlap', None) and key in self.overlap:
                self.overlap[key].set()
                await asyncio.wait_for(asyncio.gather(*(ready.wait() for ready in self.overlap.values())), 1)
            status, _ = self.reply(key)
            if status == 200:
                self.success_bytes += len(BODY)
            return httpx.Response(status, content=BODY)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def reply(self, key):
        # Repeat the last response so extra requests are visible in the counters.
        rounds = self.replies.get(key, [(200, 10)])
        return rounds[min(self.calls[key], len(rounds)) - 1]

    def measure(self, rules, replies, expected_calls, *, passes, urls=None, optional_rule=None):
        self.replies = replies
        self.urls = urls or {}
        spec = profiles.create_spec(targets=rules, attempts=3, optional_rule=optional_rule)
        ref = self.workbench.profiles().create('Fixture services', spec)
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, ref.profile_id, ref.revision,
                           filters={'max_per_host': 4}, budgets={'workers': 4, 'max_seconds': 3})
        job = self.workbench.jobs().submit('check', scope, [jobs.QueueItem(db.endpoint_id(PROXY))])
        request_once = p.request_once

        async def timed(proxy, target, config, rate):
            # Keep the actual transport, assertions and reservations. Only the
            # elapsed time is synthetic, including on rejected HTTP statuses.
            sample = await request_once(proxy, target, config, rate)
            key = httpx.URL(target['url']).host.split('.')[0]
            _, sample['ms'] = self.reply(key)
            return sample

        catalog = SimpleNamespace(preset=self.preset)
        with patch.object(servicecatalog, 'load_catalog', return_value=catalog), \
                patch.object(p, 'proxy_client', self.client), patch.object(p, 'request_once', timed):
            report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['job_id'], report['state']), (job.id, 'succeeded'), report)
        self.assertEqual(dict(self.calls), expected_calls)
        raw, = self.workbench.conn.execute('SELECT payload FROM results WHERE job_id=?', (job.id,)).fetchone()
        row = json.loads(raw)
        state = report['result']
        count = sum(expected_calls.values())
        self.assertEqual((state['requests'], row['requests'], len(row['samples'])), (count, count, count))
        self.assertEqual(sum(target['attempts'] for target in row['probe_targets']), count)
        # Rejected status responses are closed before reading the body.
        self.assertEqual(state['bytes'], self.success_bytes)
        self.assertEqual(sum(sample['bytes'] for sample in row['samples']), self.success_bytes)
        self.assertEqual((state['passed'], row['history']['passes']), (int(passes), int(passes)))
        self.assertIs(row['profile_verdict']['pass'], passes)
        self.assertIs(row['is_working'], passes)
        return row

    def test_slow_required_success_stops_before_next_parallel_eligible_service(self):
        rules = [dict(id='limited', min_success=1 / 3, max_latency_ms=50), dict(id='later')]
        row = self.measure(rules, {'limited': [(200, 51)]}, {'limited': 1}, passes=False)
        self.assertEqual(row['samples'][0]['status'], 200)
        self.assertTrue(row['samples'][0]['ok'])
        self.assertEqual(row['code'], LATENCY)
        self.assertFalse(row['probe_targets'][0]['ok'])
        self.assertEqual(row['probe_targets'][0]['code'], LATENCY)
        verdict = row['profile_verdict']
        self.assertEqual(verdict['targets']['limited']['reason'], LATENCY)
        self.assertEqual(verdict['targets']['limited']['latency_ms'], 51)
        self.assertEqual(verdict['targets']['later']['state'], 'skipped')
        self.assertEqual([item['attempts'] for item in row['probe_targets']], [1, 0])

    def test_second_url_above_limit_ends_service_after_its_first_round(self):
        row = self.measure([dict(id='pair', max_latency_ms=50)], {'part-b': [(200, 80)]},
                           {'part-a': 1, 'part-b': 1}, passes=False, urls={'pair': ('part-a', 'part-b')})
        target = row['profile_verdict']['targets']['pair']
        self.assertEqual((target['attempts'], target['reason']), (1, LATENCY))
        self.assertEqual([item['attempts'] for item in row['probe_targets']], [1, 1])

    def test_slow_optional_service_skips_its_remaining_urls_but_keeps_fallback(self):
        rules = [dict(id='base'), dict(id='limited', kind='optional', max_latency_ms=50),
                 dict(id='fallback', kind='optional')]
        row = self.measure(rules, {'limited': [(200, 90)]}, {'base': 3, 'limited': 1, 'fallback': 3},
                           passes=True, urls={'limited': ('limited', 'unused')}, optional_rule='any')
        verdict = row['profile_verdict']
        self.assertEqual(verdict['optional_passed'], ['fallback'])
        self.assertEqual(verdict['targets']['limited']['reason'], LATENCY)
        self.assertEqual([item['attempts'] for item in row['probe_targets']], [3, 1, 0, 3])

    def test_slow_http_error_does_not_count_as_success_latency(self):
        row = self.measure([dict(id='recover', min_success=2 / 3, max_latency_ms=50)],
                           {'recover': [(503, 800), (200, 12), (200, 25)]}, {'recover': 3}, passes=True)
        self.assertEqual([item['status'] for item in row['samples']], [503, 200, 200])
        self.assertEqual(row['profile_verdict']['targets']['recover']['ok'], 2)
        self.assertEqual(row['profile_verdict']['targets']['recover']['latency_ms'], 25)

    def test_independent_optional_services_overlap_until_quorum_becomes_decisive(self):
        rules = [dict(id='base'), dict(id='limited', kind='optional', max_latency_ms=50),
                 dict(id='fallback', kind='optional', max_latency_ms=100)]
        self.overlap = {key: asyncio.Event() for key in ('limited', 'fallback')}
        row = self.measure(rules, {'limited': [(200, 80)]}, {'base': 3, 'limited': 1, 'fallback': 3},
                           passes=True, optional_rule='any')
        self.assertTrue(all(event.is_set() for event in self.overlap.values()))
        verdict = row['profile_verdict']
        self.assertEqual(verdict['targets']['limited']['reason'], LATENCY)
        self.assertEqual(verdict['optional_passed'], ['fallback'])

    def test_each_service_accepts_its_own_exact_limit(self):
        rules = [dict(id='fast', max_latency_ms=25), dict(id='slow', max_latency_ms=100)]
        row = self.measure(rules, {'fast': [(200, 25)], 'slow': [(200, 100)]},
                           {'fast': 3, 'slow': 3}, passes=True)
        self.assertEqual([item['attempts'] for item in row['probe_targets']], [3, 3])
