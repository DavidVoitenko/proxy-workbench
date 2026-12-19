"""Private service retry over loopback HTTP, with a durable worker and simulated HTTPS."""

import json
import sqlite3
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from proxy_workbench import api, apiv1, db, jobs, outage_retry, proxytool
from tests.offline_guard import offline_network
from tests.workbench_support import add_candidate, store_profile


class OutageRetry(unittest.TestCase):
    permissions = ('jobs.submit', 'jobs.control', 'jobs.read', 'read.results', 'read.results.detail')

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.group = db.create_collection(self.conn, 'Local fixture')
        self.addresses = ['http://192.0.0.9:8080', 'http://192.0.0.10:8080']
        self.ids = [
            add_candidate(self.conn, address, collection_id=self.group, origin='manual')
            for address in self.addresses
        ]
        config = proxytool.validate_targets(
            [{'url': 'https://owner.invalid/check', 'statuses': [200]}],
            SimpleNamespace(attempts=1, timeout=1, max_bytes=1024),
        )
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.keys = api.key_manager(self.home)
        self.addCleanup(self.keys.conn.close)
        self.admin = self.keys.bootstrap_admin(local_trusted=True).key_id
        self.operator = self.key()
        self.calls = []
        self.answers = [503, 200]
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))
        self.enterContext(patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError))
        self.start_server()

    def key(self, *, grants=None, scope=None):
        return self.keys.create(
            actor=self.admin,
            name='fixture',
            permissions=grants or self.permissions,
            scope=scope or {'collections': [self.group]},
        )

    def client(self, address, _cfg):
        async def answer(request):
            self.assertEqual(str(request.url), 'https://owner.invalid/check')
            index = self.addresses.index(address)
            self.calls.append(index)
            return httpx.Response(self.answers[index], content=b'fixture')

        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def start_server(self, *, worker=True):
        self.server = api.make_api_server(self.home, port=0, execute_jobs=worker)
        thread = threading.Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.web = self.enterContext(
            httpx.Client(base_url=f'http://127.0.0.1:{self.server.server_port}/v1/', trust_env=False, timeout=10)
        )

    def post(self, path, status, body=None, *, idem=None, key=None, raw=None):
        headers = {'Authorization': 'Bearer ' + (key or self.operator).secret, 'Content-Type': 'application/json'}
        if idem is not None:
            headers['Idempotency-Key'] = idem
        response = self.web.post(path, headers=headers, content=raw if raw is not None else json.dumps(body or {}))
        self.assertEqual(response.status_code, status, response.text)
        self.assertNotIn('192.0.0.', response.text)
        self.assertNotIn('owner.invalid', response.text)
        self.assertNotIn(self.operator.secret, response.text)
        if status < 300 and '/outage-retry' in path:
            self.assertIn('no-store', response.headers['cache-control'])
            if status == 202:
                self.assertEqual(response.headers['location'], '/v1/jobs/' + response.json()['job_id'])
        return response.json()

    def wait(self, job):
        deadline = time.monotonic() + 8
        while not self.store.job(job).terminal and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue(self.store.job(job).terminal, self.store.job(job))
        return self.store.checkpoint(job, 'execution')['state']

    def original(self, *, cap=6, kind='check', **options):
        body = dict(
            profile_id='fixture',
            profile_revision=1,
            collection_id=self.group,
            workers=1,
            rate=100,
            budget={'max_requests': cap, 'max_bytes': 32768, 'max_seconds': 15},
            **options,
        )
        self.job = self.post('checks/' + kind, 202, body, idem='original')['job_id']
        self.retry = 'jobs/' + self.job + '/outage-retry'
        self.plan = self.retry + '-plan'
        saved = self.wait(self.job)
        self.calls.clear()
        self.answers = [200, 200]
        return saved

    def review(self):
        plan = self.post(self.plan, 200)
        self.body = {'approval': plan['approval'], 'confirm': True}
        return plan

    def test_exact_review_execution_and_durable_replay(self):
        saved = self.original(kind='recheck', min_host_interval_s=2)
        plan = self.review()
        self.assertEqual(plan['counts']['http_503'], 1)
        self.assertEqual(plan['counts']['passed'], 1)
        self.assertEqual(plan['positions'], [2])  # Canonical queue order puts .10 before .9.
        self.assertEqual(
            plan['limits'],
            {
                'max_items': 1,
                'workers': 1,
                'rate': 1,
                'max_requests': 1,
                'max_seconds': saved['budget_remaining']['seconds'],
                'max_bytes': saved['budget_remaining']['bytes'],
            },
        )
        self.assertEqual(plan['min_host_interval_s'], 2)
        self.assertEqual(self.calls, [])
        self.assertEqual(len(self.store.jobs()), 1)
        receipt = self.post(self.retry, 202, self.body, idem='confirm')
        child = receipt['job_id']
        self.assertEqual(self.wait(child)['passed'], 1)
        self.assertEqual(self.calls, [0])
        self.assertEqual(self.store.job(child).scope.filters['outage_parent'], self.job)
        self.assertEqual(self.store.checkpoint(self.job, 'execution')['state'], saved)
        result = self.web.get(
            'jobs/' + child + '?progress=true', headers={'Authorization': 'Bearer ' + self.operator.secret}
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['state'], 'partial')
        self.assertEqual(result.json()['passed'], 1)
        self.assertEqual(result.json()['progress']['finished'], 1)
        self.assertEqual(result.json()['progress']['unfinished'], 0)
        self.assertEqual(self.post(self.retry, 202, self.body, idem='confirm'), receipt)
        self.assertEqual(self.server.control_api.stats['jobs_submitted'], 2)
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM audit_log WHERE operation='jobs.outage_retry' AND result='ok'"
            ).fetchone()[0],
            1,
        )
        self.assertNotIn(self.body['approval'], '\n'.join(self.conn.iterdump()))
        self.server.shutdown()
        self.start_server(worker=False)
        self.assertEqual(self.post(self.retry, 202, self.body, idem='confirm'), receipt)
        self.post(self.retry, 409, self.body, idem='new')
        altered = dict(self.body, approval='api1.1.' + '0' * 64)
        self.assertEqual(
            self.post(self.retry, 409, altered, idem='confirm')['error']['code'], 'E_CONFLICT_IDEMPOTENCY'
        )
        self.assertEqual(self.calls, [0])
        self.assertEqual(len(self.store.jobs()), 2)

    def test_two_distinct_refusals_only_use_the_original_queue(self):
        self.answers = [502, 504]
        self.original()
        add_candidate(self.conn, 'http://192.0.0.9:8081', collection_id=self.group, origin='manual')
        plan = self.review()
        self.assertEqual(plan['positions'], [1, 2])
        self.assertEqual((plan['counts']['http_502'], plan['counts']['http_504']), (1, 1))
        self.assertEqual(plan['limits']['max_requests'], 2)
        child = self.post(self.retry, 202, self.body, idem='two')['job_id']
        self.assertEqual(self.wait(child)['passed'], 2)
        self.assertCountEqual(self.calls, [0, 1])

    def test_cannot_fit_whole_review_in_remaining_budget(self):
        self.answers = [502, 504]
        saved = self.original(cap=3)
        self.assertEqual(saved['budget_remaining']['requests'], 1)
        self.post(self.plan, 409)
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_only_local_operator_with_all_grants_and_no_pool_restrictions(self):
        self.original()
        self.assertEqual(self.web.post(self.plan).status_code, 401)
        for permission in self.permissions:
            with self.subTest(permission=permission):
                key = self.key(grants=[name for name in self.permissions if name != permission])
                self.post(self.plan, 403, key=key)
        self.post(self.plan, 403, key=self.key(scope={'collections': [self.group], 'pools': ['one']}))
        self.post(self.plan, 404, key=self.key(scope={'collections': ['elsewhere']}))
        self.post('jobs/job-0000000000000000/outage-retry-plan', 404)
        self.review()
        self.post(self.retry, 409, self.body, idem='same', key=self.key())
        control = self.server.control_api
        remote = apiv1.Request(
            'POST',
            '/v1/' + self.plan,
            client_host='192.0.2.1',
            headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + self.operator.secret},
        )
        self.assertEqual(control.handle(remote).status, 403)
        with patch.object(control, 'config', replace(control.config, allow_remote_bind=True)):
            self.post(self.plan, 403)
            self.post(self.retry, 403, self.body, idem='same')
        self.operator = self.keys.rotate(self.operator.key_id, actor=self.admin)
        self.post(self.retry, 409, self.body, idem='same')
        self.review()
        self.keys.disable(self.operator.key_id, actor=self.admin)
        self.post(self.retry, 401, self.body, idem='same')
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_explicit_closed_confirmation_and_separate_desktop_domain(self):
        self.original()
        self.review()
        for field in ('profile_id', 'collection_id', 'url', 'endpoints', 'positions', 'budget', 'pools'):
            self.post(self.plan, 400, {field: 'x'})
            self.post(self.retry, 400, dict(self.body, **{field: 'x'}), idem='same')
        self.post(self.plan + '?limit=1', 400)
        for value in (1, False, 'true', None):
            self.post(self.retry, 400, dict(self.body, confirm=value), idem='same')
        self.post(self.retry, 400, idem='same', raw='{"confirm":false,' + json.dumps(self.body)[1:])
        control = self.server.control_api
        with patch.object(control, 'config', replace(control.config, require_idempotency_key=False)):
            self.post(self.retry, 400, self.body)
        app = SimpleNamespace(
            data=self.home,
            _job_runner=True,
            _detail_key=b'desktop-fixture',
            read_connection=self.server.workbench_service.connection,
        )
        desktop = outage_retry.handler(app, {'action': 'review', 'job_id': self.job})
        self.post(self.retry, 400, dict(self.body, approval=desktop['approval']), idem='same')
        with self.assertRaises(outage_retry.RetryError):
            outage_retry.handler(app, dict(action='queue', job_id=self.job, **self.body))
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)
        result = outage_retry.handler(
            app, {'action': 'queue', 'job_id': self.job, 'approval': desktop['approval'], 'confirm': True}
        )
        self.wait(result['job_id'])
        self.post(self.retry, 409, self.body, idem='same')
        self.assertEqual(len(self.store.jobs()), 2)
        self.assertEqual(self.calls, [0])

    def test_invalidated_review_never_runs_a_changed_or_reduced_set(self):
        self.original()
        plan = self.review()
        with patch.object(self.server.workbench_service, 'clock', return_value=plan['expires_at'] + 1):
            self.post(self.retry, 409, self.body, idem='same')
        self.assertEqual(len(self.store.jobs()), 1)
        deny = self.home / 'denylist.txt'
        deny.write_text(self.addresses[0] + '\n')
        self.post(self.retry, 409, self.body, idem='same')
        deny.write_text('')
        self.review()
        # The URL stays the same, but even a profile option or a selected
        # measurement edit has to invalidate the displayed proposal.
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.timeout',3) WHERE id='fixture'")
        self.post(self.retry, 409, self.body, idem='same')
        self.review()
        self.conn.execute(
            "UPDATE observations SET verdict=json_set(verdict,'$.samples[0].ms',777) WHERE endpoint_id=?",
            (self.ids[0],),
        )
        self.post(self.retry, 409, self.body, idem='same')
        self.review()
        self.conn.execute("UPDATE results SET job_id='newer' WHERE endpoint_id=?", (self.ids[0],))
        self.post(self.retry, 409, self.body, idem='same')
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertEqual(self.calls, [])

    def test_unverifiable_unselected_access_and_removed_member_refuse_whole_queue(self):
        self.original()
        self.review()
        self.conn.execute("UPDATE accesses SET secret_ref='fixture' WHERE endpoint_id=?", (self.ids[1],))
        self.post(self.plan, 409)
        self.post(self.retry, 409, self.body, idem='same')
        self.conn.execute('UPDATE accesses SET secret_ref=NULL WHERE endpoint_id=?', (self.ids[1],))
        self.conn.execute('UPDATE membership SET added_at=? WHERE endpoint_id=?', (time.time(), self.ids[1]))
        self.post(self.plan, 409)
        self.post(self.retry, 409, self.body, idem='same')
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertFalse(self.calls)

    def test_rate_limit_and_active_service_wait(self):
        saved = self.original()
        self.review()
        for update in (
            {'stop_reason': 'RATE_LIMITED'},
            {'target_status': 429},
            {'next_attempt_at': time.time() + 500},
            {'interruption': {}},
        ):
            self.store.save_checkpoint(self.job, 'execution', dict(saved, **update), emit=False)
            self.post(self.plan, 409)
            self.post(self.retry, 409, self.body, idem='same')
        self.store.save_checkpoint(self.job, 'execution', saved, emit=False)
        self.conn.execute(
            "UPDATE observations SET verdict=json_set(verdict,'$.samples[0].status',429) WHERE endpoint_id=?",
            (self.ids[1],),
        )
        self.post(self.plan, 409)
        self.post(self.retry, 409, self.body, idem='same')
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_shared_delay_is_enforced_without_revealing_another_collection(self):
        self.original()
        self.review()
        other = db.create_collection(self.conn, 'Hidden')
        with self.store._write():
            hidden = self.store.submit('check', jobs.Scope(other, 'fixture', 1))
            self.store.cancel(hidden.id)
            self.store.save_checkpoint(hidden.id, 'execution', {'next_attempt_at': time.time() + 180}, emit=False)
        refusal = self.post(self.plan, 409)
        self.assertNotIn(other, json.dumps(refusal))
        self.assertNotIn('next_attempt_at', json.dumps(refusal))
        self.post(self.retry, 409, self.body, idem='same')
        self.assertFalse(self.calls)

    def test_exhausted_allowance_does_not_create_new_budget(self):
        saved = self.original(cap=2)
        self.assertEqual(saved['budget_remaining']['requests'], 0)
        self.post(self.plan, 409)
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertFalse(self.calls)

    def test_interrupted_retry_cannot_be_submitted_again_with_a_fresh_budget(self):
        self.original()
        self.review()
        self.answers = [429, 200]
        child = self.post(self.retry, 202, self.body, idem='same')['job_id']
        self.assertEqual(self.wait(child)['stop_reason'], 'RATE_LIMITED')
        self.assertEqual(self.store.unfinished(child), 1)
        self.post(f'jobs/{child}/retry', 409, idem='fresh')
        self.post(f'jobs/{child}/outage-retry-plan', 409)
        self.assertEqual(self.calls, [0])
        self.assertEqual(len(self.store.jobs()), 2)

    def test_stopped_by_real_rate_limit(self):
        self.answers = [429, 200]
        saved = self.original()
        self.assertEqual(saved['stop_reason'], 'RATE_LIMITED')
        self.post(self.plan, 409)
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)

    def test_paused_sibling_queue_capacity_and_unreadable_authorization(self):
        self.original()
        self.review()
        with self.store._write():
            paused = self.store.submit('check', jobs.Scope(self.group, 'fixture', 1))
            self.store.pause(paused.id)
        control = self.server.control_api
        with patch.object(control, 'config', replace(control.config, max_queue_depth=1)):
            self.post(self.retry, 429, self.body, idem='same')
        self.post(self.retry, 409, self.body, idem='same')
        self.store.cancel(paused.id)
        self.conn.execute(
            "UPDATE api_keys SET resource_scope_json='malformed' WHERE id=?", (self.operator.key_id,)
        )
        self.post(self.plan, 409)
        self.post(self.retry, 409, self.body, idem='same')
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 2)

    def test_failed_receipt_write_rolls_back_job_and_preserves_approval(self):
        self.original()
        self.review()
        save = jobs.JobStore.save_checkpoint

        def fail_receipt(store, job, name, *args, **kwargs):
            if name == 'api_outage_retry':
                raise sqlite3.OperationalError('unavailable')
            return save(store, job, name, *args, **kwargs)

        with patch.object(jobs.JobStore, 'save_checkpoint', fail_receipt):
            self.post(self.retry, 503, self.body, idem='same')
        self.assertFalse(self.calls)
        self.assertEqual(len(self.store.jobs()), 1)
        result = self.post(self.retry, 202, self.body, idem='same')
        self.wait(result['job_id'])
        self.assertEqual(self.calls, [0])

    def test_concurrent_confirmation_and_restart_replay_at_capacity_and_with_reduced_scope(self):
        self.original()
        self.review()
        first = self.web
        self.start_server()
        # The same approval is local to the API instance that issued it.
        self.post(self.retry, 409, self.body, idem='same')
        self.web, second = first, self.web
        with ThreadPoolExecutor(2) as pool:
            receipts = list(pool.map(lambda _: self.post(self.retry, 202, self.body, idem='same'), range(2)))
        self.assertEqual(receipts[0], receipts[1])
        self.wait(receipts[0]['job_id'])
        self.assertEqual(self.calls, [0])
        self.assertEqual(len(self.store.jobs()), 2)
        self.web = second
        control = self.server.control_api
        with self.store._write():
            paused = self.store.submit('check', jobs.Scope(self.group, 'fixture', 1))
            self.store.pause(paused.id)
        with patch.object(control, 'config', replace(control.config, max_queue_depth=1)):
            self.assertEqual(self.post(self.retry, 202, self.body, idem='same'), receipts[0])
        self.conn.execute(
            'UPDATE api_keys SET resource_scope_json=? WHERE id=?',
            (json.dumps({'collections': ['elsewhere'], 'pools': []}), self.operator.key_id),
        )
        self.post(self.retry, 404, self.body, idem='same')
        self.assertEqual(self.calls, [0])
