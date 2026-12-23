"""Crash a disposable worker at a real SQLite commit, then recover through v1."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import store_profile


URLS = ['https://lists.invalid/0', 'https://lists.invalid/1']
ROWS = ['http://192.0.2.1:8080', 'http://192.0.2.2:8080']
STOP = 79


def worker(home, job_id, *, crash=None, pause=None, stall=False):
    """The second list is delivered only after an independent reader sees A."""
    commit = db._Connection.commit
    calls = []

    def boundary(conn):
        if crash and conn.in_transaction:
            seen = conn.execute('SELECT count(*) FROM observations WHERE job_id=?', (job_id,)).fetchone()[0]
            members = conn.execute('SELECT count(*) FROM membership').fetchone()[0]
            if (crash.startswith('source') and members == 2) or (crash.startswith('check') and seen == 2):
                if crash.endswith('after'):
                    commit(conn)
                print(json.dumps(calls), flush=True)
                os._exit(STOP)  # only the isolated child, no Python cleanup
        return commit(conn)

    @asynccontextmanager
    async def feed(client, url, *args, **kwargs):
        index = URLS.index(url)
        calls.append('source' + str(index))
        if index:
            async with asyncio.timeout(4):
                while not reader.jobs().progress(job_id).finished:
                    await asyncio.sleep(.01)
        yield httpx.Response(200, content=(ROWS[index] + '\n').encode(), request=httpx.Request('GET', url))

    def client(proxy, config):
        async def answer(request):
            index = ROWS.index(proxy)
            calls.append('check' + str(index))
            if index == 1 and pause:
                pause()
                if stall:
                    await asyncio.Future()
                return httpx.Response(429, headers={'Retry-After': '120'})
            return httpx.Response(200, content=b'ok')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    with engine.Workbench(home) as reader, patch.object(db._Connection, 'commit', boundary), \
            patch.object(engine, '_source_stream', feed), patch.object(engine, 'normalize', engine.normalize_custom), \
            patch.object(engine, 'resolve_collect_sources', return_value=URLS), \
            patch.object(engine, 'proxy_client', client):
        report, = jobrunner.JobRunner(home).run_pending()
    return report, calls


class CrashWindow(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(engine.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        group = db.create_collection(self.conn, 'Selected')
        config = engine.validate_targets([dict(url='https://service.invalid/fixture', statuses=[200])],
                                         SimpleNamespace(attempts=1, timeout=3, max_bytes=128))
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.group = group

    def submit(self, cap=3):
        reply = self.post('/v1/checks/run', collection_id=self.group, profile_id='fixture', workers=1,
                          check_as_collected=True, reuse_fresh=False, max_seconds=10,
                          collect_budget={'max_requests': 3}, budget={'max_requests': cap, 'max_bytes': 1024})
        self.job = reply['job_id']
        self.path = '/v1/jobs/' + self.job

    def post(self, path, **body):
        response = self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': path.split('/')[-1], 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertIn(response.status_code, (200, 202), response.json())
        return response.json()

    def resume(self):
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.post(self.path + '/resume')
        report, calls = worker(self.home, self.job)
        detail = get(self.api, self.path, key=ADMIN.key_id, query='progress=true').json()
        self.assertEqual((report['job_id'], report['state']), (self.job, detail['state']))
        return detail, calls

    def crash_at(self, point, expected_calls):
        self.submit()
        # The offline guard installs its socket audit hook in the child before imports.
        child = subprocess.run([sys.executable, '-c',
                                'import sys; from tests.web.api.test_api_crash_window import worker; '
                                'worker(sys.argv[1], sys.argv[2], crash=sys.argv[3])',
                                str(self.home), self.job, point],
                               cwd=Path(__file__).resolve().parents[3], capture_output=True, text=True, timeout=15)
        self.guard.collect_children()
        self.assertEqual(child.returncode, STOP, child.stderr)
        self.assertIn('source1', json.loads(child.stdout))
        self.assertEqual(self.store.job(self.job).state, 'running')
        saved = self.store.checkpoint(self.job, 'execution')['state']
        sources = self.store.checkpoint(self.job, 'collection')['state']
        prior = {item.item_id: item.observation_id for item in self.store.items(self.job) if item.observation_id}
        self.assertEqual(len(prior), 2 if point == 'check_after' else 1)
        self.assertEqual(len(sources['completed_feeds']), 1 if point == 'source_before' else 2)
        beat = self.store.checkpoint(self.job, 'heartbeat')['at']
        self.store.recover(heartbeat_timeout_s=60, now=beat + 61)
        detail, calls = self.resume()
        self.assertEqual(calls, expected_calls)
        self.assertEqual((detail['state'], detail['checked'], detail['passed']), ('succeeded', 2, 2))
        self.assertEqual(detail['requests'], saved['requests'] + calls.count('check1'))
        self.assertEqual(detail['collect']['requests'], sources['requests'] + calls.count('source1'))
        self.assertEqual((detail['bytes'], detail['collect']['added']), (4, 2))
        for item, observation in prior.items():
            self.assertEqual(self.store.item(self.job, item).observation_id, observation)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 2)

    def test_exit_before_second_source_commit(self):
        self.crash_at('source_before', ['source1', 'check1'])

    def test_exit_after_second_source_commit(self):
        self.crash_at('source_after', ['check1'])

    def test_exit_before_second_check_commit(self):
        self.crash_at('check_before', ['check1'])

    def test_exit_after_second_check_commit(self):
        self.crash_at('check_after', [])

    def pause_with_service_stop(self, cap=3):
        self.submit(cap)
        report, calls = worker(self.home, self.job, pause=lambda: self.post(self.path + '/pause'))
        self.assertEqual(report['state'], 'paused')
        self.assertEqual(calls.count('check1'), 1)
        return self.store.checkpoint(self.job, 'execution')['state']

    def stopped(self):
        detail, calls = self.resume()
        self.assertEqual(calls, [])
        self.assertEqual((detail['state'], detail['stop_reason'], detail['target_status']),
                         ('partial', 'RATE_LIMITED', 429))
        self.assertEqual((detail['requests'], detail['budget_remaining']['requests']), (2, 1))
        return detail

    def test_resume_preserves_rate_and_redacts_control_keys_for_readers(self):
        self.pause_with_service_stop()
        paused = get(self.api, self.path, key=ADMIN.key_id, query='progress=true').json()
        final = self.stopped()
        self.assertIsNotNone(paused['rate'])
        self.assertEqual(final['rate'], paused['rate'])
        reader = apiv1.Principal('observer', permissions=frozenset({'jobs.read'}), collections=(self.group,))
        client = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([reader]))
        for path, query in ((self.path + '/events', ''), ('/v1/events', ''),
                            ('/v1/events', 'stream=job:' + self.job)):
            with self.subTest(path=path, query=query):
                response = get(client, path, key=reader.key_id, query=query)
                self.assertEqual(response.status_code, 200)
                events = [json.loads(frame.split('data: ', 1)[1]) for frame in response.stream]
                actions = [item['data'].get('action') for item in events]
                self.assertIn('pause', actions)
                self.assertIn('resume', actions)
                self.assertNotIn('idempotency_key', json.dumps(events))

    def test_missing_reason_cannot_erase_a_saved_retry_time(self):
        saved = self.pause_with_service_stop()
        del saved['stop_reason']
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        self.assertEqual(self.stopped()['next_attempt_at'], saved['next_attempt_at'])

    def test_invalid_retry_time_never_becomes_permission_to_retry(self):
        saved = self.pause_with_service_stop()
        saved['next_attempt_at'] = 'private-invalid-value'
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        detail = self.stopped()
        self.assertIsNone(detail.get('next_attempt_at'))
        self.assertNotIn('private-invalid-value', json.dumps(detail))

    def test_missing_retry_time_preserves_stop_without_inventing_a_date(self):
        saved = self.pause_with_service_stop()
        del saved['next_attempt_at']
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        self.assertIsNone(self.stopped().get('next_attempt_at'))

    def test_invalid_balance_does_not_double_count_an_intact_charge(self):
        saved = self.pause_with_service_stop()
        saved['budget_remaining'] = 'private-invalid-value'
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        detail = self.stopped()
        self.assertNotIn('private-invalid-value', json.dumps(detail))

    def test_zero_retry_time_cannot_override_a_service_stop(self):
        saved = self.pause_with_service_stop()
        saved['next_attempt_at'] = 0
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        self.assertIsNone(self.stopped().get('next_attempt_at'))

    def test_last_request_keeps_service_stop_even_if_balance_is_missing(self):
        saved = self.pause_with_service_stop(cap=2)
        del saved['budget_remaining']
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        detail, calls = self.resume()
        self.assertEqual(calls, [])
        self.assertEqual(detail['stop_reason'], 'RATE_LIMITED')
        self.assertEqual(detail['next_attempt_at'], saved['next_attempt_at'])
        self.assertEqual((detail['requests'], detail['budget_remaining']['requests']), (2, 0))

    def test_unusable_balance_and_missing_charge_cannot_grant_a_second_allowance(self):
        self.submit(cap=2)
        worker(self.home, self.job, pause=lambda: self.post(self.path + '/pause'), stall=True)
        saved = self.store.checkpoint(self.job, 'execution')['state']
        self.assertEqual(saved.pop('requests'), 2)
        saved['budget_remaining']['requests'] = 'unknown'
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        detail, calls = self.resume()
        self.assertEqual(calls, [])
        self.assertEqual((detail['state'], detail['stop_reason']), ('partial', 'E_LIMIT_BUDGET'))
        self.assertEqual(detail['budget_remaining']['requests'], 0)

    def test_lost_stop_transaction_keeps_delay_in_recovery_write(self):
        save = jobs.JobStore.save_checkpoint
        failures = []

        def lose_stop(store, job, name, state, **kwargs):
            if name == 'execution' and state.get('stop_reason') == 'RATE_LIMITED' and not failures:
                failures.append(state['next_attempt_at'])
                store._conn.rollback()
                raise sqlite3.OperationalError('lost stop')
            return save(store, job, name, state, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', lose_stop):
            self.pause_with_service_stop()
        self.assertEqual(len(failures), 1)
        self.assertEqual(self.stopped()['next_attempt_at'], failures[0])
