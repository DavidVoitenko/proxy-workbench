"""Invalid stored assertions fail the durable job before measuring any endpoint."""
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.support.workbench_support import add_candidate, store_profile


PROXIES = ('http://192.0.2.21:8080', 'http://192.0.2.22:8080')
TARGETS = ('https://first.invalid/health', 'https://second.invalid/private-route')


class SavedTargetValidation(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.workbench = self.enterContext(p.Workbench(self.home))
        self.conn = self.workbench.conn
        self.store = self.workbench.jobs()
        self.runner = jobrunner.JobRunner(self.home)
        config = p.validate_targets([
            dict(url=TARGETS[0], content_type='application/json'),
            dict(url=TARGETS[1], json_assertions=[dict(path='path-marker', op='equals', value='value-marker')]),
        ], SimpleNamespace(attempts=1, timeout=2, max_bytes=1024))
        for profile in ('original', 'control'):
            store_profile(self.conn, profile, config)
        for proxy in PROXIES:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        self.calls = []
        self.client = self.enterContext(patch.object(p, 'proxy_client', side_effect=self.fake_client))

    def fake_client(self, proxy, config):
        def answer(request):
            self.calls.append((proxy, str(request.url)))
            return httpx.Response(200, json={'path-marker': 'value-marker'})
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def corrupt_second_target(self):
        # Simulate a damaged saved rule after the normal input validator has run.
        self.conn.execute("""UPDATE profiles SET config=json_set(
            config, '$.targets[1].json_assertions[0].op', 'typo') WHERE id='original'""")
        self.conn.commit()

    def run_job(self, kind, profile='original'):
        self.calls.clear()
        self.client.reset_mock()
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1, budgets={'workers': 2, 'max_seconds': 3})
        job = self.store.submit(kind, scope, jobrunner.queue_items(self.workbench, db.PUBLIC_COLLECTION_ID))
        report, = self.runner.run_pending()
        self.assertEqual(report['job_id'], job.id)
        return report

    def assert_rejected(self, report):
        job_id = report['job_id']
        self.assertEqual((report['state'], self.store.job(job_id).state), ('failed', 'failed'))
        self.assertEqual(self.calls, [])
        self.client.assert_not_called()
        checkpoint = self.store.checkpoint(job_id, 'execution')
        for result in (report['result'], checkpoint['state']):
            self.assertEqual(result['error'], 'E_VALIDATION_FIELD')
            self.assertEqual((result['requests'], result['bytes']), (0, 0))
        items = self.store.items(job_id)
        self.assertCountEqual([item.endpoint_id for item in items], [db.endpoint_id(proxy) for proxy in PROXIES])
        for item in items:
            self.assertEqual((item.state, item.observation_id, item.error_code), ('pending', None, None))
        events = [event.to_json() for event in self.store.events(job_id)]
        terminal = [event for event in events if event['type'] == 'job.state'][-1]
        self.assertEqual((terminal['data']['to'], terminal['code']), ('failed', 'E_VALIDATION_FIELD'))
        metadata = json.dumps([report, checkpoint, events, self.store.job(job_id).to_json(),
                               self.store.progress(job_id).to_json(), [item.to_json() for item in items]])
        for marker in ('first.invalid', 'second.invalid', 'private-route', 'path-marker', 'value-marker', 'typo'):
            self.assertNotIn(marker, metadata)

    def measurements(self):
        results = list(self.conn.execute('SELECT proxy,job_id,observation_id,payload FROM results ORDER BY proxy'))
        observations = list(self.conn.execute('SELECT id,job_id,verdict FROM observations ORDER BY id'))
        return results, observations

    def test_bad_second_target_prevents_first_request_and_creates_no_verdict(self):
        self.corrupt_second_target()
        report = self.run_job('check')
        self.assert_rejected(report)
        self.assertEqual(self.measurements(), ([], []))
        self.assertFalse((self.home / 'exports' / 'current.json').exists())

    def test_invalid_recheck_preserves_history_and_allows_next_valid_profile(self):
        first = self.run_job('check')
        self.assertEqual(first['state'], 'succeeded', first)
        self.assertEqual(first['result']['passed'], len(PROXIES))
        expected_calls = [(proxy, url) for proxy in PROXIES for url in TARGETS]
        self.assertCountEqual(self.calls, expected_calls)
        results, observations = self.measurements()
        self.assertEqual((len(results), len(observations)), (2, 2))
        for _, _, _, raw in results:
            history = json.loads(raw)['history']
            self.assertEqual((history['checks'], history['passes']), (1, 1))
        pointer = self.home / 'exports' / 'current.json'
        publication = pointer.read_bytes()

        self.corrupt_second_target()
        rejected = self.run_job('recheck')
        self.assertEqual(self.measurements(), (results, observations))
        self.assertEqual(pointer.read_bytes(), publication)
        rows, status = api.Exports(self.home / 'exports').load()
        self.assertEqual(status['profile'], 'original')
        self.assertCountEqual([row['proxy'] for row in rows], PROXIES)
        self.assert_rejected(rejected)

        control = self.run_job('check', 'control')
        self.assertEqual(control['state'], 'succeeded', control)
        self.assertEqual(control['result']['passed'], len(PROXIES))
        self.assertCountEqual(self.calls, expected_calls)
        self.assertEqual(api.Exports(self.home / 'exports').load()[1]['profile'], 'control')
