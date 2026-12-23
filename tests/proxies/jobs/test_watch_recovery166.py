"""Scoped, read-only recovery reports over a real loopback Workbench API."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.proxies.jobs import store as jobs, watch as watch_jobs
from proxy_workbench.proxies.health import outage_retry
from tests.web.api import test_outage323 as check
from tests.proxies.health import test_private_pause163 as search
from tests.proxies.checks import test_stored_pause161 as stored


class WatchRecovery(unittest.TestCase):
    client = search.SearchInterruption.client
    start = search.SearchInterruption.start
    send = search.SearchInterruption.send
    segment = search.SearchInterruption.segment

    def setUp(self):
        # The fixture blocks non-loopback sockets and simulates worker replies.
        search.SearchInterruption.setUp(self)
        self.manager = api.key_manager(self.home)
        self.addCleanup(self.manager.conn.close)
        self.admin = self.manager.bootstrap_admin(local_trusted=True).key_id
        self.reader = self.manager.create(actor=self.admin, name='watch', permissions=['jobs.read'],
                                          scope={'collections': [self.group], 'pools': ['one']})
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_KEY=self.reader.secret))
        server = api.make_api_server(self.home, port=0)
        self.port = server.server_port
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.web = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{self.port}/v1/', trust_env=False,
                                                  headers={'Authorization': 'Bearer ' + self.reader.secret}))

    def cli(self, ids, *args, expected=0):
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['watch-jobs', '--api-port', str(self.port),
                                  *(arg for key in ids for arg in ('--job', key)), *args])
        for private in (self.reader.secret, '192.0.2.', 'owner1.', 'digest', 'profile_id', 'resume_seq'):
            self.assertNotIn(private, out.getvalue() + err.getvalue())
        self.assertEqual(code, expected, err.getvalue())
        if expected:
            self.assertEqual(out.getvalue(), '')
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return list(map(json.loads, out.getvalue().splitlines()))

    def test_cli_snapshot_uses_one_request_for_a_private_search_and_manual_pause(self):
        key = self.start()
        state = self.segment(lambda i, s: 200 if not i else httpx.ConnectTimeout('private'), 'paused')
        manual = self.store.submit('recheck', jobs.Scope(self.group, 'fixture', 1)).id
        self.store.pause(manual, reason_code='paused_by_user')
        calls = self.calls.copy()
        with patch.object(time, 'time', return_value=state['interruption']['earliest'] + 1):
            report, = self.cli([manual, key], '--snapshot-recovery', '--max-requests', '1')
        self.assertEqual(report['type'], 'recovery.snapshot')
        user, row = report['jobs']
        self.assertEqual((user['job_id'], user['pause_reason']), (manual, 'paused_by_user'))
        self.assertEqual(user['recovery'], dict(status='not_recorded', can_resume=None))
        self.assertEqual((row['job_id'], row['state'], row['unfinished']), (key, 'paused', 4))
        evidence = row['recovery']
        self.assertEqual((evidence['status'], evidence['can_resume']), ('eligible', True))
        self.assertEqual(evidence['stop_reason'], 'NETWORK_UNCERTAIN')
        self.assertEqual(evidence['remaining']['requests'], 24)
        self.assertEqual(len(evidence['services']), 2)
        self.assertEqual(self.calls, calls)
        self.assertEqual(self.store.job(key).state, 'paused')
        self.assertEqual(self.store.checkpoint(key, 'execution')['state'], state)

    def test_python_watch_rechecks_wait_on_304_and_clock_change_without_a_queue_write(self):
        key = stored.StoredInterruption.start(self)
        state = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        now = time.time()
        sent, versions, out = [], [], StringIO()
        send = httpx.AsyncClient.send

        async def watch(client, request, **kwargs):
            nonlocal now
            self.assertEqual((request.method, request.url.path), ('GET', '/v1/jobs/progress'))
            self.assertEqual(request.headers.get('authorization'), 'Bearer ' + self.reader.secret)
            self.assertEqual(request.url.params['recovery'], 'true')
            self.assertEqual(request.url.params['ids'], key)
            if sent:
                self.assertEqual(request.headers['if-none-match'], sent[-1].headers['etag'])
            reply = await send(client, request, **kwargs)
            self.assertIn('no-store', reply.headers['cache-control'])
            sent.append(reply)
            versions.append(self.conn.execute('PRAGMA data_version').fetchone())
            if len(sent) == 2:
                now = state['next_attempt_at'] + 1
            return reply

        with (patch('proxy_workbench.web.api.job_reads.time', time=lambda: now, monotonic=time.monotonic),
              patch.object(httpx.AsyncClient, 'send', watch)):
            with self.assertRaisesRegex(watch_jobs.WatchError, '^request_limit$'):
                asyncio.run(watch_jobs.watch_jobs([key], recovery=True, wait_s=1, api_port=self.port,
                                                  output=out, max_requests=3))
        self.assertEqual([r.status_code for r in sent], [200, 304, 200])
        self.assertEqual(versions[1], versions[2])
        before, after = map(json.loads, out.getvalue().splitlines())
        self.assertEqual(before['last_seq'], after['last_seq'])
        wait = before['recovery']
        self.assertEqual((wait['status'], wait['until'], wait['can_resume']), ('wait', state['next_attempt_at'], False))
        self.assertEqual(wait['services'][0]['windows'][0]['finding'], 'http_503')
        self.assertEqual(after['recovery']['status'], 'eligible')
        self.assertEqual(self.store.job(key).state, 'paused')

    def test_other_collection_can_delay_but_cannot_supply_a_deadline(self):
        key = check.Recovery.start(self)
        state = self.segment(lambda i, s: 503, 'paused')
        other = self.store.submit('check', jobs.Scope('other', 'fixture', 1)).id
        foreign_until = time.time() + 100
        self.store.save_checkpoint(other, 'execution', dict(next_attempt_at=foreign_until))
        with patch.object(time, 'time', return_value=state['interruption']['earliest'] + 1):
            report, = self.cli([key], '--snapshot-recovery')
            detail = self.web.get('jobs/' + key + '?recovery=true').json()
        result = report['jobs'][0]['recovery']
        self.assertFalse(result.pop('can_resume'))
        self.assertEqual(result, detail['recovery'])
        self.assertEqual(result['status'], 'wait')
        self.assertNotIn('until', result)
        self.assertNotIn(other, json.dumps(report))
        self.assertNotIn(str(foreign_until), json.dumps(detail))

    def test_scoped_snapshot_and_unchanged_default_contract(self):
        key = self.start()
        hidden = self.store.submit('check', jobs.Scope(self.group, 'fixture', 1, filters={'pool_id': 'two'})).id
        other = self.store.submit('check', jobs.Scope('other', 'fixture', 1)).id
        ids = [key, hidden, 'missing', other]
        path = 'jobs/progress?ids=' + ','.join(ids)
        plain = self.web.get(path)
        self.assertEqual(self.web.get(path + '&recovery=false').content, plain.content)
        with patch.object(outage_retry, 'recovery_summary', wraps=outage_retry.recovery_summary) as read:
            batch = self.web.get(path + '&recovery=true').json()
        self.assertEqual(read.call_count, 1)
        self.assertEqual(batch['items'][0].pop('recovery'), dict(status='not_recorded'))
        self.assertEqual(batch, plain.json())
        self.assertEqual(batch['visible'], 1)
        self.assertEqual(self.cli(ids, '--snapshot-recovery', expected=2), 'job_unavailable')
        for bad in ('invalid', 'true&recovery=true', 'true&eta=true', 'true&matches=true', 'true&sort=latency'):
            self.assertEqual(self.web.get(path + '&recovery=' + bad).status_code, 400)
        spec = apiv1.openapi_document()['paths']['/v1/jobs/progress']['get']
        self.assertEqual(spec, json.loads(apiv1.openapi_path().read_text())['paths']['/v1/jobs/progress']['get'])
        self.assertIn('recovery', [p['name'] for p in spec['parameters']])

    def test_revocation_during_read_prevents_output(self):
        key = self.start()
        read = outage_retry.recovery_summary

        def revoke(*args, **kwargs):
            result = read(*args, **kwargs)
            self.manager.revoke(self.reader.key_id, actor=self.admin)
            return result

        with patch.object(outage_retry, 'recovery_summary', revoke):
            self.assertEqual(self.cli([key], '--snapshot-recovery', expected=2), 'access_denied')

    def test_snapshot_rejects_a_key_change_during_delivery(self):
        key = self.start()
        send = httpx.AsyncClient.send

        async def change(client, request, **kwargs):
            result = await send(client, request, **kwargs)
            os.environ['PROXY_WORKBENCH_KEY'] = 'another-test-key'
            return result

        with patch.object(httpx.AsyncClient, 'send', change):
            self.assertEqual(self.cli([key], '--snapshot-recovery', expected=2), 'access_denied')

    def test_single_transaction_preserves_the_pause_across_a_racing_edit(self):
        key = self.start()
        state = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        read = jobs.JobStore.progress_many

        def remove_receipt(store, ids, **kwargs):
            rows = read(store, ids, **kwargs)
            with self.manager.conn as writer:
                writer.execute("DELETE FROM checkpoint WHERE job_id=? AND name='find_pause'", (key,))
            return rows

        with patch.object(jobs.JobStore, 'progress_many', remove_receipt):
            snapshot, = self.cli([key], '--snapshot-recovery')
        self.assertEqual(snapshot['jobs'][0]['recovery']['until'], state['next_attempt_at'])
        changed, = self.cli([key], '--snapshot-recovery')
        self.assertEqual(changed['jobs'][0]['recovery'], dict(status='changed', can_resume=False))

    def test_exhausted_budget(self):
        key = check.Recovery.start(self, cap=8)
        self.segment(lambda i, s: 200 if not i else httpx.ConnectTimeout('private'), 'partial')
        out = StringIO()
        asyncio.run(watch_jobs.watch_jobs([key], snapshot_recovery=True, api_port=self.port, output=out))
        info = json.loads(out.getvalue())['jobs'][0]['recovery']
        self.assertEqual((info['status'], info['can_resume'], info['remaining']['requests']), ('spent', False, 0))

    def test_terminal_rate_and_invalid_inputs(self):
        key = self.start()
        self.segment(lambda i, s: 429, 'partial')
        row, = self.cli([key], '--recovery', '--max-requests', '1')
        self.assertEqual(row['type'], 'progress')
        info = row['recovery']
        self.assertEqual((info['status'], info['can_resume']), ('rate', False))
        info['services'][0]['windows'][0]['url'] = 'private'
        self.assertNotIn('private', json.dumps(watch_jobs._recovery(info, row)))
        for bad in (dict(status='eligible'), dict(until=17), dict(stop_reason='private'),
                    dict(remaining=dict(seconds=float('nan'))), dict(total=True), dict(services=[])):
            with self.assertRaisesRegex(watch_jobs.WatchError, '^invalid_response$'):
                watch_jobs._recovery(dict(info, **bad), row)
        for option in (dict(snapshot_recovery=True), dict(eta=True), dict(matches=True),
                       dict(resume='cursor'), dict(format='jsonl'), dict(stable_only=True)):
            with self.assertRaisesRegex(watch_jobs.WatchError, '^invalid_arguments$'):
                asyncio.run(watch_jobs.watch_jobs([key], api_port=self.port, recovery=True, **option))
