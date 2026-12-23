"""One more approved pass through /v1. Synthetic releases and simulated HTTPS only."""

import asyncio
import json
import sqlite3
import subprocess
import sys
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from http.client import HTTPConnection
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, keys as apikeys, v1 as apiv1
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.own.search import resume as private_find_resume
from proxy_workbench.sites.regions import presets as region_presets
from tests.web.api import test_private_region179 as signed
from tests.web.api.test_apiv1_service import ADMIN, get


class SignedContinuation(unittest.TestCase):
    setUp = signed.SignedPlan.setUp
    client = signed.SignedPlan.client
    write = signed.SignedPlan.write
    payload = signed.SignedPlan.payload
    install = signed.SignedPlan.install
    segment = signed.SignedPlan.segment
    preview = signed.SignedPlan.preview
    confirm = signed.SignedPlan.confirm
    start = signed.SignedPlan.start
    restart = signed.SignedPlan.restart
    bearer = ADMIN.key_id

    def post(self, path, body, key):
        headers = {
            'Host': '127.0.0.1',
            'Content-Type': 'application/json',
            'Authorization': 'Bearer ' + self.bearer,
        }
        if key is not None:
            headers['Idempotency-Key'] = key
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        return self.api.handle(apiv1.Request('POST', '/v1/' + path, body=raw, headers=headers))

    def send(self, path, body, key, status=200):
        response = self.post(path, body, key)
        self.assertEqual(response.status, status, response.json())
        if status == 200 and path.endswith(('resume-plan', 'resume-region')):
            self.assertEqual(dict(response.headers)['Cache-Control'], 'no-store')
        return response.json()

    def review(self, status=200):
        return self.send(f'jobs/{self.job}/resume-plan', {}, None, status)

    def approval(self, plan=None):
        plan = plan or self.review()
        self.assertTrue(plan['can_resume'], plan)
        return {
            'plan_id': plan['plan_id'],
            'last_seq': plan['last_seq'],
            'confirm_resume': True,
            'confirm_region': True,
        }

    def resume(self, body, key='again', status=200):
        return self.send(f'jobs/{self.job}/resume-region', body, key, status)

    def pause(self):
        self.start()
        first = self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
        time.sleep(0.04)
        return first

    def test_preview_actual_worker_no_new_selection_or_repeated_observations(self):
        first = self.pause()
        self.restart()
        job = self.store.job(self.job)
        before = self.store.checkpoint(self.job)
        (obs,) = self.conn.execute('SELECT observation_id FROM job_item WHERE state="done"').fetchone()
        with patch('proxy_workbench.proxies.own.search.plan._members', side_effect=AssertionError):
            review = self.review()
            self.assertEqual(self.store.checkpoint(self.job), before)
            self.assertEqual(review['stop_reason'], 'NETWORK_UNCERTAIN')
            self.assertEqual((review['checked'], review['pending'], review['found_at_pause']), (1, 4, 1))
            self.assertEqual(review['pending_positions'], [2, 3, 4, 5])
            self.assertEqual(review['budget'], dict(job.scope.budgets))
            self.assertEqual(review['region']['effective'], self.options)
            self.assertEqual(review['region']['warning']['ru'], 'Проверьте лимиты.')
            self.assertEqual(review['spent'], {k: first[k] for k in ('requests', 'bytes', 'seconds')})
            self.assertEqual(review['budget_remaining'], first['budget_remaining'])
            self.assertEqual(review['last_pass']['requests'], 8)
            self.assertFalse(any(review['reservation'].values()))
            self.assertLessEqual(review['expires_at'], review['as_of'] + 60)
            self.assertEqual(len(self.calls), 8)
            approval = self.approval(review)
            with patch.object(jobrunner, 'notify_queued') as wake:
                receipt = self.resume(approval)
                self.assertEqual(receipt['budget_remaining'], first['budget_remaining'])
                self.assertEqual(receipt['approved_seq'], review['last_seq'] + 1)
                self.assertEqual(self.resume(approval), receipt)
                self.resume(approval, 'duplicate', 409)
                self.restart()
                self.assertEqual(self.resume(approval), receipt)
                wake.assert_called_once()
            done = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(self.calls, [(i, s) for i in (1, 2) for s in (1, 2)])
        self.assertEqual(set(self.seen), {(2, 2048, 'workbench')})
        self.assertEqual((done['checked'], done['requests'], done['budget_remaining']['requests']), (3, 12, 20))
        self.assertEqual(done['budget_remaining']['bytes'], 32768 - first['bytes'] - 8)
        self.assertLess(done['budget_remaining']['seconds'], first['budget_remaining']['seconds'])
        result = get(self.api, '/v1/jobs/' + self.job, key=self.bearer, query='progress=true&matches=true')
        self.assertEqual([x['proxy'] for x in result.json()['matches']['items']], self.proxies[:3])
        self.assertEqual(self.store.job(self.job).input_digest, job.input_digest)
        self.assertEqual(self.store.checkpoint(self.job, 'collection'), before['collection'])
        self.assertEqual(
            self.conn.execute('SELECT count(*) FROM job_item WHERE observation_id=?', (obs,)).fetchone()[0], 1
        )
        self.assertEqual(len(self.store.jobs()), 1)
        self.review(409)
        self.install(8)
        self.restart()
        self.assertEqual(self.resume(approval), receipt)
        self.assertEqual(jobrunner.JobRunner(self.home).run_pending(), [])
        for marker in (self.key, 'owner1.', '192.0.2.', str(self.home)):
            self.assertNotIn(marker, json.dumps([review, receipt, self.api.keys.audit_log]))

    def test_new_pause_needs_new_approval_and_replay_stays_read_only(self):
        first = self.pause()
        approval, stale = self.approval(), self.approval()
        receipt = self.resume(approval)
        second = self.segment(lambda i, s: 503, 'paused')
        time.sleep(0.04)
        self.restart()
        view = self.review()
        self.assertEqual(view['last_pass']['requests'], second['requests'] - first['requests'])
        self.assertEqual(view['budget_remaining'], second['budget_remaining'])
        self.assertEqual(self.resume(approval), receipt)
        self.resume(stale, 'stale', 409)
        self.resume(self.approval(view), 'again', 409)
        self.assertEqual(jobrunner.JobRunner(self.home).run_pending(), [])
        self.resume(self.approval(view), 'third')
        final = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(final['requests'], second['requests'] + 4)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_no_approval_during_service_delay_or_with_another_job(self):
        self.start()
        first = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        waiting = self.review()
        self.assertEqual(waiting['next_attempt_at'], first['next_attempt_at'])
        self.assertFalse(waiting['can_resume'])
        self.assertNotIn('plan_id', waiting)
        now = first['next_attempt_at'] + 1
        with (
            patch.object(time, 'time', return_value=now),
            patch.object(self.api.service, 'clock', return_value=now),
        ):
            approval = self.approval()
            other = self.store.submit('check', self.store.job(self.job).scope, [])
            self.review(409)
            self.store.start(other.id)
            self.resume(approval, status=409)
            self.store.cancel(other.id)
            self.store.save_checkpoint(other.id, 'execution', {'next_attempt_at': now + 30})
            self.review(409)
        self.assertEqual(self.store.job(self.job).state, 'paused')

    def test_no_approval_for_manual_pause_or_failed_dispatch(self):
        self.start()
        self.review(409)
        self.send(f'jobs/{self.job}/pause', {}, 'manual')
        self.review(409)
        self.store.resume(self.job)
        self.segment(lambda i, s: 200, 'paused')
        self.review(409)
        self.assertEqual(self.calls, [])

    def test_no_approval_after_rate_limit_or_unapproved_recovery(self):
        self.start()
        self.segment(lambda i, s: 429, 'partial')
        self.review(409)
        self.send(f'jobs/{self.job}/resume', {}, 'generic', 409)
        self.send(f'jobs/{self.job}/retry', {}, 'retry', 409)
        self.assertEqual(self.calls, [(0, 1)])

    def test_permissions_exact_operator_scope_and_durable_replay(self):
        self.pause()
        approval = self.approval()
        principals = self.api.keys.principals
        for perm in ('jobs.control', 'jobs.read', 'jobs.submit', 'read.results'):
            principals[self.bearer] = replace(ADMIN, permissions=ADMIN.permissions - {perm})
            self.review(403)
            self.resume(approval, status=403)
        for override, status in (
            ({'collections': ('other',)}, 404),
            ({'collections': (self.group,)}, 409),
            ({'key_id': 'different'}, 409),
            ({'pools': ('other',)}, 409),
            ({'permissions': ADMIN.permissions - {'admin.audit'}}, 409),
        ):
            principals[self.bearer] = replace(ADMIN, **override)
            self.review(status)
            self.resume(approval, status=status)
        principals[self.bearer] = ADMIN
        self.resume(approval)
        principals[self.bearer] = replace(ADMIN, permissions=ADMIN.permissions - {'jobs.read'})
        self.resume(approval, status=403)

    def test_rotated_secret_with_same_public_id_cannot_resume(self):
        apikeys.ensure_schema(self.conn)
        manager = apikeys.ApiKeyManager(self.conn)
        issued = manager.bootstrap_admin(local_trusted=True, permissions=ADMIN.permissions)
        self.bearer = issued.secret
        self.api.keys = apiv1.ApiKeyStore(manager)
        self.pause()
        approval = self.approval()
        rotated = manager.rotate(issued.key_id, actor=manager.authenticate(issued.secret))
        self.assertEqual(rotated.key_id, issued.key_id)
        self.bearer = rotated.secret
        self.review(409)
        self.resume(approval, status=409)
        self.assertNotIn(issued.secret, json.dumps(self.store.checkpoint(self.job)))

    def test_changed_grant_after_confirmation_cannot_dispatch(self):
        manager = apikeys.ApiKeyManager(self.conn)
        issued = manager.bootstrap_admin(local_trusted=True, permissions=ADMIN.permissions)
        self.bearer = issued.secret
        self.api.keys = apiv1.ApiKeyStore(manager)
        before = self.pause()
        self.resume(self.approval())
        manager.revoke(issued.key_id, actor=manager.authenticate(issued.secret))
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), before)
        self.assertFalse(self.calls)

    def test_revocation_between_requests_stops_the_approved_pass(self):
        manager = apikeys.ApiKeyManager(self.conn)
        issued = manager.bootstrap_admin(local_trusted=True, permissions=ADMIN.permissions)
        self.bearer = issued.secret
        self.api.keys = apiv1.ApiKeyStore(manager)
        self.pause()
        self.resume(self.approval())

        def revoke(i, s):
            with sqlite3.connect(self.api.service.db_path) as control:
                control.execute('UPDATE api_keys SET revoked_at=? WHERE id=?', (time.time(), issued.key_id))
            control.close()
            return 200

        stopped = self.segment(revoke, 'paused')
        self.assertEqual(self.calls, [(1, 1)])
        self.assertEqual(stopped['requests'], 9)

    def test_new_service_delay_while_waiting_for_dispatch(self):
        first = self.pause()
        self.resume(self.approval())
        other = self.store.submit('check', self.store.job(self.job).scope, [])
        self.store.cancel(other.id)
        self.store.save_checkpoint(other.id, 'execution', {'next_attempt_at': time.time() + 60})
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), first)
        self.assertFalse(self.calls)

    def test_closed_request_and_expiring_single_use_review(self):
        self.pause()
        approval = self.approval()
        for field in approval:
            self.resume({k: v for k, v in approval.items() if k != field}, field, 400)
        for extra in (
            {'confirm_resume': 1},
            {'confirm_region': 'true'},
            {'confirm_resume': False},
            {'last_seq': '6'},
            {'budget': {}},
            {'region': self.body['region']},
            {'advance_from': self.job},
        ):
            self.resume(dict(approval, **extra), 'wrong', 400)
        self.resume(json.dumps(approval).replace('{', '{"confirm_region":false,').encode(), 'dup', 400)
        self.resume(approval, None, 400)
        self.send(f'jobs/{self.job}/resume-plan', {'want': 5}, None, 400)
        self.resume(dict(approval, last_seq=1), status=409)
        self.resume(approval, status=409)
        plan = self.review()
        with patch.object(self.api.service, 'clock', return_value=plan['expires_at']):
            self.resume(self.approval(plan), 'expired', 409)
        approval = self.approval()
        self.restart()
        self.resume(approval, 'restart', 409)
        self.assertEqual(self.store.job(self.job).state, 'paused')

    def test_release_must_be_current_through_commit_and_dispatch(self):
        first = self.pause()
        approval = self.approval()
        self.pin.write_text('0' * 64)
        self.review(409)
        self.resume(approval, status=409)
        self.pin.write_text(self.key)
        release = region_presets._latest(self.home / 'region-presets')
        original = release.read_bytes()
        release.write_bytes(original.replace(b'Review', b'Change'))
        self.review(409)
        release.write_bytes(original)
        with patch.object(time, 'time', return_value=self.now + 600):
            self.review(409)
        seal = private_find_resume.seal

        def change(*args):
            seal(*args)
            self.pin.write_text('0' * 64)

        approval = self.approval()
        with patch.object(private_find_resume, 'seal', change):
            self.resume(approval, status=409)
        self.assertEqual(self.store.job(self.job).state, 'paused')
        self.pin.write_text(self.key)
        self.resume(self.approval())
        self.install(8)
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), first)
        self.assertFalse(self.calls)

    def test_tampering_invalidates_the_review(self):
        self.pause()
        original = sqlite3.connect(':memory:')
        self.addCleanup(original.close)
        self.conn.backup(original)
        for sql in (
            "UPDATE membership SET origin='public'",
            "UPDATE job_item SET state='pending', observation_id=NULL WHERE state='done'",
            "UPDATE profiles SET config=json_set(config,'$.timeout',3)",
            "DELETE FROM checkpoint WHERE name='find_pause'",
            "UPDATE checkpoint SET state_json=json_set(state_json,'$.requests',0) WHERE name='execution'",
            "UPDATE job SET scope_json=json_set(scope_json,'$.budgets.max_bytes',999999)",
            "UPDATE job SET idempotency_key='other'",
            "UPDATE checkpoint SET state_json=json_remove(state_json,'$.operator') WHERE name='quick_plan'",
            'UPDATE collections SET revision=revision+1',
        ):
            with self.subTest(sql=sql):
                approval = self.approval()
                self.conn.execute(sql)
                self.conn.commit()
                self.resume(approval, status=409)
                self.review(409)
                self.assertEqual(self.store.job(self.job).state, 'paused')
                original.backup(self.conn)

    def test_loopback_replaying_a_receipt_during_io_does_not_interrupt_the_worker(self):
        apikeys.ensure_schema(self.conn)
        manager = apikeys.ApiKeyManager(self.conn)
        issued = manager.bootstrap_admin(
            local_trusted=True,
            scope={'collections': [self.group]},
            permissions=('jobs.read', 'jobs.submit', 'jobs.control', 'read.results'),
        )
        self.bearer, self.api.keys = issued.secret, apiv1.ApiKeyStore(manager)
        self.pause()
        self.calls.clear()
        entered, release = threading.Event(), threading.Event()

        async def hold():
            entered.set()
            while not release.is_set():
                await asyncio.sleep(0.005)
            return httpx.Response(200, content=b'ok')

        self.answer = lambda i, s: hold if not entered.is_set() else 200

        def post(path, body):
            headers = {
                'Authorization': 'Bearer ' + self.bearer,
                'Content-Type': 'application/json',
                'Idempotency-Key': 'lost-reply',
            }
            with closing(HTTPConnection('127.0.0.1', server.server_port, timeout=5)) as client:
                client.request('POST', f'/v1/jobs/{self.job}/{path}', json.dumps(body), headers)
                reply = client.getresponse()
                result = json.loads(reply.read())
                self.assertEqual(reply.status, 200, result)
                return result

        with api.make_api_server(self.home, host='127.0.0.1', port=0, execute_jobs=True) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
            thread.start()
            try:
                approval = self.approval(post('resume-plan', {}))
                receipt = post('resume-region', approval)
                self.assertTrue(entered.wait(5))
                self.assertEqual(post('resume-region', approval), receipt)
                release.set()
                until = time.monotonic() + 5
                while self.store.job(self.job).active and time.monotonic() < until:
                    time.sleep(0.02)
                self.assertEqual(self.store.job(self.job).state, 'partial')
                self.assertEqual(self.calls, [(i, s) for i in (1, 2) for s in (1, 2)])
            finally:
                release.set()
                server.shutdown()
                thread.join(5)

    def test_simultaneous_confirmations_wake_one_pass(self):
        self.pause()
        plans = [self.approval(), self.approval()]
        with patch.object(jobrunner, 'notify_queued') as wake, ThreadPoolExecutor(2) as pool:
            path = f'jobs/{self.job}/resume-region'
            responses = list(pool.map(lambda i: self.post(path, plans[i], f'confirm-{i}').status, range(2)))
        self.assertEqual(sorted(responses), [200, 409])
        wake.assert_called_once()
        self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(len(self.calls), 4)

    def test_unclean_exit_reservation_is_only_settled_once(self):
        self.start()
        program = """
import os, sys
from pathlib import Path
from proxy_workbench.proxies.jobs import runner as jobrunner; from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network
async def stopped(*args):
    os._exit(92)
with offline_network():
    proxytool.check_proxy = stopped
    jobrunner.JobRunner(Path(sys.argv[1])).run_pending()
"""
        crash = subprocess.run(
            [sys.executable, '-B', '-c', program, str(self.home)], capture_output=True, timeout=20, check=False
        )
        self.assertEqual(crash.returncode, 92, crash.stderr)
        self.assertEqual(self.store.recover(heartbeat_timeout_s=0).jobs, (self.job,))
        before = self.store.checkpoint(self.job)
        review = self.review()
        self.assertEqual(self.store.checkpoint(self.job), before)
        self.assertEqual(review['stop_reason'], jobs.CODE_INTERRUPTED)
        self.assertEqual((review['reservation']['requests'], review['reservation']['bytes']), (2, 4096))
        self.assertEqual(review['budget_remaining']['requests'], 30)
        self.assertTrue(review['conservative'])
        approval = self.approval(review)
        receipt = self.resume(approval)
        self.assertEqual(receipt['spent']['requests'], 2)
        self.assertNotIn('inflight_hold', self.store.checkpoint(self.job, 'execution')['state'])
        self.restart()
        self.assertEqual(self.resume(approval), receipt)
        final = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual((final['requests'], final['bytes']), (8, 4096 + 12))
        self.assertTrue(final['conservative'])
