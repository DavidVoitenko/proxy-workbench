"""Saved URL profiles must use the same threshold for the queue, history and export."""
import json
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import profiles, engine as p, service_catalog as servicecatalog
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile


PROXY = 'http://192.0.2.11:8080'
FIRST = 'https://one.invalid/health'
SECOND = 'https://two.invalid/health'
PROFILE = 'saved-urls'


class WorkerProfileThreshold(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.workbench = wb
        self.conn = wb.conn
        add_candidate(self.conn, PROXY)
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.worker = jobrunner.JobRunner(self.home)
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def answer(request):
            url = str(request.url)
            status = self.responses[url][len(self.calls[url])]
            self.calls[url].append(status)
            return httpx.Response(status, content=b'fixture')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def run_job(self, operation):
        self.calls = {url: [] for url in self.responses}
        body = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id=PROFILE, want=1, max_seconds=3)
        response = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(response.status_code, 202, response.json())
        report, = self.worker.run_pending()
        self.assertEqual(report['job_id'], response.json()['job_id'])
        self.assertEqual(report['state'], 'succeeded', report)
        self.assertEqual(self.calls, self.responses)
        return report

    def exercise(self, threshold, responses, *, passes):
        self.responses = responses
        args = SimpleNamespace(attempts=3, timeout=1, max_bytes=1024, fail_fast=True, min_success=threshold)
        config = p.validate_targets([dict(url=url) for url in responses], args)
        self.assertEqual(config['fail_fast'], {'min_success': threshold})
        store_profile(self.conn, PROFILE, config)
        self.conn.commit()
        requests = 3 * len(responses)
        minimum = min(statuses.count(200) / 3 for statuses in responses.values())
        expected = [PROXY] if passes else []
        for checks, operation in enumerate(('check', 'recheck'), 1):
            with self.subTest(operation=operation):
                report = self.run_job(operation)
                job_id = report['job_id']
                detail = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id)
                self.assertEqual(detail.status_code, 200, detail.json())
                for state in (report['result'], detail.json()):
                    self.assertAlmostEqual(state['min_success'], threshold)
                    self.assertEqual((state['requests'], state['checked'], state['pending']), (requests, 1, 0))
                    self.assertEqual((state['passed'], state['found']), (len(expected), len(expected)))
                self.assertIs(detail.json()['goal_met'], passes)

                raw, = self.conn.execute('SELECT payload FROM results WHERE job_id=? AND proxy=?',
                                         (job_id, PROXY)).fetchone()
                row = json.loads(raw)
                self.assertEqual((row['requests'], len(row['samples'])), (requests, requests))
                self.assertIs(row['is_working'], passes)
                self.assertEqual(row['evidence'], 'transfer_ok' if passes else 'none')
                self.assertAlmostEqual(row['min_target_reliability'], minimum)
                self.assertAlmostEqual(row['reliability'], sum(x.count(200) for x in responses.values()) / requests)
                self.assertEqual((row['history']['checks'], row['history']['passes']),
                                 (checks, checks if passes else 0))

                directory = self.home / 'exports'
                rows, status = api.Exports(directory).load()
                self.assertEqual((status['profile'], status['checked']), (PROFILE, 1))
                self.assertAlmostEqual(status['min_success'], threshold)
                self.assertEqual(status['state'], 'complete' if passes else 'empty')
                self.assertEqual((status['passed'], status['exported']), (len(expected), len(expected)))
                self.assertEqual([item['proxy'] for item in rows], expected)
                active = get(self.api, '/v1/results', key=ADMIN.key_id)
                self.assertEqual(active.status_code, 200, active.json())
                self.assertEqual([item['proxy'] for item in active.json()['items']], expected)
                self.assertEqual(p.export_file(directory, 'proxies.txt').read_text(encoding='utf-8').splitlines(),
                                 expected)

    def test_strict_profile_rejects_two_successes_out_of_three(self):
        self.exercise(1.0, {FIRST: [200, 200, 503]}, passes=False)

    def test_lenient_profile_accepts_one_success_out_of_three(self):
        self.exercise(1 / 3, {FIRST: [200, 503, 503]}, passes=True)
        self.workbench.jobs().submit('export', jobs.Scope(db.PUBLIC_COLLECTION_ID, PROFILE, 1))
        report, = self.worker.run_pending()
        self.assertEqual(report['state'], 'succeeded', report)
        rows, status = api.Exports(self.home / 'exports').load()
        self.assertEqual([row['proxy'] for row in rows], [PROXY])
        self.assertAlmostEqual(status['min_success'], 1/3)

    def test_the_weakest_target_decides_even_when_five_of_six_requests_succeed(self):
        self.exercise(.8, {FIRST: [200, 200, 200], SECOND: [200, 200, 503]}, passes=False)

    def test_bad_saved_threshold_is_a_configuration_error_before_network_work(self):
        args = SimpleNamespace(attempts=3, timeout=1, max_bytes=1024)
        config = p.validate_targets([dict(url=FIRST)], args)
        self.calls = {FIRST: []}
        self.responses = {FIRST: [200, 200, 200]}
        for i, bad in enumerate((True, -0.5, 1.2, '0.5', None)):
            profile = f'bad-{i}'
            store_profile(self.conn, profile, dict(config, fail_fast={'min_success': bad}))
            self.conn.commit()
            scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, profile, 1)
            job = self.workbench.jobs().submit('check', scope, [jobs.QueueItem(db.endpoint_id(PROXY))])
            report, = self.worker.run_pending()
            self.assertEqual((report['state'], report['result']['error']), ('failed', 'E_VALIDATION_FIELD'))
            self.assertEqual(self.workbench.jobs().progress(job.id).unfinished, 1)
        self.assertEqual(self.calls[FIRST], [])
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM observations').fetchone()[0], 0)

    def named(self, targets, replies, *, optional_rule=None, multiple=False):
        def preset(key):
            names = (key, key + '-extra') if multiple and key == 'two' else (key,)
            probes = tuple(servicecatalog.Probe(name, f'https://{name}.invalid/health', 'GET', (200,),
                                                'fixture', None, (), 'fixture', 'fixture') for name in names)
            return SimpleNamespace(probes=probes, title_ru=key)

        self.calls = {f'https://{key}.invalid/health': [] for key in replies}
        self.responses = {f'https://{key}.invalid/health': values for key, values in replies.items()}
        spec = profiles.create_spec(targets=targets, optional_rule=optional_rule, attempts=3)
        ref = self.workbench.profiles().create('Local targets', spec)
        scope = jobs.Scope(db.PUBLIC_COLLECTION_ID, ref.profile_id, ref.revision, filters={'max_per_host': 4})
        job = self.workbench.jobs().submit('check', scope, [jobs.QueueItem(db.endpoint_id(PROXY))])
        with patch.object(servicecatalog, 'load_catalog', return_value=SimpleNamespace(preset=preset)):
            report, = self.worker.run_pending()
        self.assertEqual(report['state'], 'succeeded', report)
        self.assertEqual(self.calls, self.responses)
        self.assertEqual(report['result']['requests'], sum(map(len, replies.values())))
        raw, = self.conn.execute('SELECT payload FROM results WHERE job_id=?', (job.id,)).fetchone()
        row = json.loads(raw)
        passed = row['profile_verdict']['pass']
        self.assertEqual(report['result']['passed'], int(passed))
        self.assertEqual(row['is_working'], passed)
        self.assertEqual(row['evidence'], 'transfer_ok' if passed else 'none')
        return row

    def test_required_loss_stops_without_inventing_evidence_for_later_targets(self):
        row = self.named([{'id': 'one'}, {'id': 'two', 'min_success': .3}], {'one': [503], 'two': []})
        verdict = row['profile_verdict']
        self.assertEqual((verdict['pass'], verdict['probes_used']), (False, 1))
        self.assertEqual(verdict['targets']['two']['state'], 'skipped')
        self.assertEqual([item['attempts'] for item in row['probe_targets']], [1, 0])

    def test_recoverable_required_target_can_still_pass_on_the_last_attempt(self):
        row = self.named([{'id': 'one', 'min_success': 1/3}], {'one': [503, 503, 200]})
        self.assertTrue(row['profile_verdict']['pass'])
        self.assertEqual(row['probe_targets'][0]['successes'], 1)

    def test_optional_failure_skips_only_that_service_and_keeps_a_working_fallback(self):
        targets = [{'id': 'one'}, {'id': 'two', 'kind': 'optional'}, {'id': 'three', 'kind': 'optional'}]
        row = self.named(targets, {'one': [200]*3, 'two': [503], 'two-extra': [], 'three': [200]*3},
                         optional_rule='any', multiple=True)
        verdict = row['profile_verdict']
        self.assertEqual((verdict['pass'], verdict['probes_used']), (True, 7))
        self.assertEqual(verdict['optional_passed'], ['three'])
        self.assertEqual([item['attempts'] for item in row['probe_targets']], [3, 1, 0, 3])

    def test_impossible_two_of_three_stops_at_the_second_optional_failure(self):
        targets = [{'id': 'one'}] + [{'id': key, 'kind': 'optional'} for key in ('two', 'three', 'four')]
        row = self.named(targets, {'one': [200], 'two': [503], 'three': [503], 'four': []},
                         optional_rule={'mode': 'at_least', 'k': 2})
        self.assertFalse(row['profile_verdict']['pass'])
        self.assertEqual(row['profile_verdict']['probes_used'], 3)
        self.assertEqual(row['profile_verdict']['targets']['four']['state'], 'skipped')
