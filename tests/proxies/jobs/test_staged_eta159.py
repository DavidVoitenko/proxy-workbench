"""Staged TXT forecasts use committed file positions, never the transient scanner queue."""
from contextlib import closing
from http.client import HTTPConnection
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.jobs import store as jobs, run_inputs
from tests.proxies.jobs import test_progress155_http as loopback
from tests.proxies.checks import test_stream322 as streams
from tests.web.api.test_apiv1_service import ADMIN, get


class StagedForecastHTTP(unittest.TestCase):
    setUp = loopback.ProgressHTTP.setUp

    def start(self):
        filters = dict(local_inputs=[('private-input', 240, 'a' * 64, False)], staged_candidates=[10],
                       check_as_collected=True, reuse_fresh=False, collect_budget=dict(max_bytes=300))
        scope = jobs.Scope(self.scope.collection_id, 'fixture', 1, filters=filters)
        self.job = self.store.start(self.store.submit('run', scope).id).id
        self.store.save_checkpoint(self.job, 'execution', dict(
            seconds=20, checked=3, pending=0, queue_seq=self.store.last_seq(self.job)), emit=False)
        self.sample = dict(seconds=4, bytes=180, raw_rows=9, sources_total=0, sources_done=0,
                           budget_remaining=dict(bytes=120),
                           input_prefix=dict(index=1, rows=5, offset=120, digest='b' * 64))

    def poll(self, **updates):
        self.store.save_checkpoint(self.job, 'collection', self.sample | updates, emit=False)
        with closing(HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)) as client:
            client.request('GET', '/v1/jobs/' + self.job + '?progress=true&eta=true',
                           headers={'Authorization': 'Bearer reader'})
            response = client.getresponse()
            raw = response.read()
        self.assertEqual(response.status, 200, raw[:200])
        for private in (b'private-input', b'a' * 64, b'b' * 64, b'input_prefix'):
            self.assertNotIn(private, raw)
        page = json.loads(raw)
        if 'staged' in page:
            self.assertEqual(page['staged'], {k: page['eta']['staged'][k] for k in page['staged']})
        return page['eta']

    def test_exact_balance_ignores_rereads_and_empty_check_queue(self):
        self.start()
        with patch.object(run_inputs, '_read', side_effect=AssertionError('unexpected TXT access')):
            view = self.poll()
        self.assertIsNone(view['eta_queue_s'])
        self.assertEqual(view['eta_queue_reason'], 'collecting')
        read = view['staged']
        self.assertEqual((read['active_s'], read['bytes_per_s'], read['candidates_per_s']), (4, 30, 1.25))
        self.assertEqual((read['budget_bytes_remaining'], read['budget_shortfall_bytes']), (120, 0))
        self.assertEqual((read['eta_read_s'], read['eta_read_reason']), (4, None))
        reply = subprocess.run([sys.executable, '-m', 'proxy_workbench', 'run-eta', '--data', str(self.home),
                                '--job', self.job], capture_output=True, timeout=20, text=True)
        self.assertEqual(reply.returncode, 0, reply.stderr)
        self.assertEqual(json.loads(reply.stdout), view)
        short = self.poll(bytes=181, budget_remaining=dict(bytes=119))['staged']
        self.assertIsNone(short['eta_read_s'])
        self.assertEqual((short['budget_shortfall_bytes'], short['eta_read_reason']), (1, 'insufficient_byte_budget'))

    def test_missing_damaged_or_insufficient_data_cannot_invent_a_finish(self):
        self.start()
        for change in (dict(seconds=0), dict(seconds=True), dict(seconds=5e-324),
                       dict(input_prefix=dict(self.sample['input_prefix'], rows=1)),
                       dict(input_prefix=dict(index=1, offset=120, digest='b' * 64))):
            read = self.poll(**change)['staged']
            self.assertIsNone(read['eta_read_s'])
            self.assertIsNone(read['bytes_per_s'])
            self.assertEqual(read['eta_read_reason'], 'insufficient_samples')
        self.assertNotIn('staged', self.poll(input_prefix=dict(self.sample['input_prefix'], offset=240)))
        read = self.poll(budget_remaining=dict(bytes=999))['staged']
        self.assertIsNone(read['budget_bytes_remaining'])
        self.assertEqual(read['eta_read_reason'], 'awaiting_checkpoint')
        self.assertEqual(self.poll(queue_ready=True)['staged']['eta_read_reason'], 'read_stopped')
        self.assertEqual(self.poll(stop_reason='E_LIMIT_BUDGET')['staged']['eta_read_reason'], 'budget_exhausted')


@unittest.skipUnless(os.name == 'posix', 'uses the descriptor-relative staged input fixture')
class StagedRunForecast(unittest.TestCase):
    setUp = streams.StagedResume.setUp
    submit = streams.StagedResume.submit
    saved = streams.StagedResume.saved
    resume = streams.StagedResume.resume
    pause_after_admission_error = streams.StagedResume.pause_after_admission_error

    def forecast(self):
        case = self.case
        response = get(case.api, case.path, key=ADMIN.key_id, query='eta=true')
        self.assertEqual(response.status, 200, response.body[:200])
        return response.json()['eta']['staged']

    def test_early_goal_ends_checks_with_unread_lines(self):
        case = self.case
        rows = [streams.A, *map(streams.socks, range(10000, 22000))]
        self.submit(rows, [streams.B], want=1, cancel_on_goal=True, budget=dict(max_items=1))
        observed = []

        def observe(proxy, config):
            observed.append(self.forecast())
            return case.client(proxy, config)

        with patch.object(streams.engine, 'proxy_client', observe):
            case.execute('succeeded')
        live, = observed
        self.assertGreater(live['bytes_per_s'], 0)
        self.assertGreater(live['eta_read_s'], 0)
        self.assertEqual(live['candidates_total'], len(rows) + 1)
        final = self.forecast()
        self.assertGreater(final['bytes_remaining'], 0)
        self.assertIsNone(final['eta_read_s'])
        self.assertEqual(final['eta_read_reason'], 'not_running')

    def test_collection_cap_can_leave_unread_bytes_after_successful_checks(self):
        first = len(streams.A) + len(streams.B) + 2
        tail = len(streams.C) + 1
        self.submit([streams.A, streams.B], [streams.C], check_as_collected=False,
                    collect_budget=dict(max_bytes=first + 1))
        self.assertEqual(self.forecast()['budget_shortfall_bytes'], tail - 1)
        self.case.execute('succeeded')
        final = self.forecast()
        self.assertEqual((final['bytes_saved'], final['budget_bytes_remaining']), (first, 0))
        self.assertEqual(final['budget_shortfall_bytes'], tail)
        self.assertEqual((final['eta_read_s'], final['eta_read_reason']), (None, 'insufficient_byte_budget'))

    def test_pause_resume_and_final_history_exclude_wall_clock_and_replayed_lines(self):
        case = self.case
        rows = [streams.A, *map(streams.socks, range(10000, 10127)), streams.B]
        self.pause_after_admission_error(rows)
        paused = self.forecast()
        self.assertEqual((paused['eta_read_s'], paused['eta_read_reason']), (None, 'paused'))
        self.assertGreater(paused['bytes_per_s'], 0)
        later = jobs.JobStore(case.conn, clock=lambda: 10**11)
        self.assertEqual(later.run_eta(case.job_id)['staged'], paused)
        (case.home / 'denylist.txt').write_text(streams.A + '\n')
        self.resume()
        final = case.execute('succeeded')
        case.restart_api()
        done = self.forecast()
        self.assertEqual((done['eta_read_s'], done['eta_read_reason']), (0, None))
        self.assertGreater(final['collect']['bytes'], done['bytes_saved'])
        self.assertEqual(done['active_s'], self.saved()['seconds'])
        self.assertGreater(done['active_s'], paused['active_s'])
        self.assertEqual(done['bytes_per_s'], done['bytes_total'] / done['active_s'])
        self.assertEqual(done['candidates_per_s'], len(rows) / done['active_s'])
        self.assertEqual(get(case.api, case.path, key='other', query='eta=true').status, 404)
