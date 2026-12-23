"""The terminal command against the real loopback service, with synthetic targets only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, keys as apikeys
from proxy_workbench.cli import completion
from proxy_workbench.proxies.own.search import signed_find
from tests.web.api import test_private_region179 as signed


class SignedClient(unittest.TestCase):
    client = signed.SignedPlan.client
    write = signed.SignedPlan.write
    payload = signed.SignedPlan.payload
    install = signed.SignedPlan.install
    segment = signed.SignedPlan.segment

    def setUp(self):
        # Includes offline_network, a mock HTTPS transport and an assertion against source collection.
        signed.SignedPlan.setUp(self)
        apikeys.ensure_schema(self.conn)
        self.bearer = apikeys.ApiKeyManager(self.conn).bootstrap_admin(
            local_trusted=True, scope={'collections': [self.group]},
            permissions=('jobs.read', 'jobs.submit', 'jobs.control', 'read.results')).secret
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_KEY=self.bearer,
                                     NO_PROXY='', HTTP_PROXY='http://unreachable.invalid'))
        self.server = self.enterContext(api.make_api_server(self.home, host='127.0.0.1', port=0))
        self.port = ['--api-port', str(self.server.server_port)]
        self.first = str(self.plan)
        self.next = str(self.plan.with_suffix('.next'))
        self.selection = ['plan', self.first, *self.port, '--collection', self.group, '--profile', 'fixture',
                          '--profile-revision', '1', '--region', 'de', '--region-revision', '7', '--want', '3',
                          '--max-items', '5', '--max-seconds', '15', '--max-requests', '32', '--max-bytes', '32768',
                          '--rate', '100', '--workers', '3']
        self.requests = []
        handle = self.server.control_api.handle

        def record(request):
            self.requests.append((request.path, request.body, request.headers.get('Idempotency-Key')))
            return handle(request)

        self.enterContext(patch.object(self.server.control_api, 'handle', record))
        thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': .01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.shutdown)

    def cli(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['signed-find', *args])
        for marker in (self.bearer, str(self.home), self.key, 'plan_id', 'request_id', '192.0.2.', 'owner1.'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())
        if error is not None:
            self.assertEqual((code, out.getvalue()), (2, ''))
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
        else:
            self.assertEqual((code, err.getvalue()), (0, ''))
            return json.loads(out.getvalue())

    def run_args(self, plan):
        return ['run', self.first, '--confirm-plan', plan['review_code'], '--confirm-region']

    def drop_reply(self, *args):
        handler = self.server.RequestHandlerClass
        with patch.object(handler, 'send', autospec=True) as dropped:
            self.cli(*args, error='api_unavailable')
        dropped.assert_called_once()
        self.assertIn(dropped.call_args.args[1], (200, 202))

    def test_disconnect_after_each_commit_and_recover_one_job(self):
        plan = self.cli(*self.selection)
        self.assertEqual((plan['selected'], plan['region']['effective']), (5, self.options))
        self.assertEqual(plan['region']['warning']['ru'], 'Проверьте лимиты.')
        self.assertEqual(plan['budget']['max_requests'], 32)
        self.assertFalse(self.calls or self.store.jobs())
        self.assertNotIn(self.bearer, self.plan.read_text())
        if os.name != 'nt':
            self.assertEqual(self.plan.stat().st_mode & 0o777, 0o600)
        self.drop_reply(*self.run_args(plan))
        receipt = self.cli('replay', self.first)
        self.job = receipt['job_id']
        self.assertEqual(receipt['budget'], plan['budget'])
        self.assertEqual(self.requests[1], self.requests[2])
        self.assertTrue(self.requests[1][2])
        body = json.loads(self.requests[1][1])
        self.assertEqual(body, dict(json.loads(self.requests[0][1]), plan_id=body['plan_id'],
                                    confirm_plan=True, confirm_region=True))
        self.assertIs(body['no_sources'], True)
        self.assertIs(body['private_find'], True)
        first = self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
        time.sleep(.04)
        plan = self.cli('resume-plan', self.next, *self.port, '--job', self.job)
        self.assertEqual(plan['pending_positions'], [2, 3, 4, 5])
        self.assertEqual(plan['budget_remaining'], first['budget_remaining'])
        self.assertEqual(plan['stop_reason'], 'NETWORK_UNCERTAIN')
        self.assertEqual(self.store.job(self.job).state, 'paused')
        self.drop_reply('resume', self.next, '--confirm-resume', plan['review_code'], '--confirm-region')
        result = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual(self.calls, [(i, s) for i in (1, 2) for s in (1, 2)])
        self.assertEqual(result['requests'], 12)
        with patch.object(signed_find, 'time') as clock:
            clock.time.return_value = plan['expires_at'] + 100
            receipt = self.cli('replay', self.next)
        self.assertIs(receipt['replay'], True)
        self.assertEqual(self.requests[4], self.requests[5])
        self.assertNotEqual(self.requests[4][2], self.requests[1][2])
        body = json.loads(self.requests[4][1])
        self.assertEqual(body, dict(plan_id=body['plan_id'], last_seq=plan['last_seq'],
                                    confirm_region=True, confirm_resume=True))
        self.assertEqual(receipt['job_id'], self.job)
        self.assertEqual(receipt['approved_seq'], plan['last_seq'] + 1)
        self.assertEqual(receipt['budget_remaining'], first['budget_remaining'])
        self.assertEqual(len(self.store.jobs()), 1)
        self.assertEqual(self.store.job(self.job).state, 'partial')
        self.assertEqual(self.cli('replay', self.first)['job_id'], self.job)
        out = io.StringIO()
        with redirect_stdout(out):
            status = __main__.main(['watch-jobs', *self.port, '--job', self.job, '--snapshot-recovery'])
        self.assertEqual(status, 0)
        self.assertEqual(json.loads(out.getvalue())['jobs'][0]['state'], 'partial')
        self.assertEqual(self.store.job(self.job).state, 'partial')

    def test_terminal_process_cannot_skip_approval_or_replace_preview(self):
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'signed-find', *self.selection],
                              capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn(self.bearer.encode(), proc.stdout + proc.stderr)
        review = json.loads(proc.stdout)
        args = self.run_args(review)
        self.cli(*self.selection, error='file_exists')
        self.cli(*args[:-1], error='invalid_arguments')
        self.cli(*args, '--want', '9', error='invalid_arguments')
        self.cli('resume', self.first, '--confirm-resume', review['review_code'], '--confirm-region', error='wrong_action')
        self.cli('replay', self.first, error='not_approved')
        self.cli('run', self.first, '--confirm-plan', 'other', '--confirm-region', error='review_mismatch')
        with patch.dict(os.environ, PROXY_WORKBENCH_KEY='other'):
            self.cli(*args, error='invalid_plan_or_key')
        with patch.object(time, 'time', return_value=review['expires_at']):
            self.cli(*args, error='plan_expired')
        saved = json.loads(self.plan.read_text())
        saved['selection']['no_sources'] = False
        self.plan.write_text(json.dumps(saved))
        self.cli(*args, error='invalid_plan_or_key')
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(self.calls or self.store.jobs())

    def test_limited_key_and_separate_selection_filter(self):
        reader = apikeys.ApiKeyManager(self.conn).bootstrap_admin(
            local_trusted=True, scope={'collections': [self.group]}, permissions=('jobs.read',))
        with patch.dict(os.environ, PROXY_WORKBENCH_KEY=reader.secret):
            self.cli(*self.selection, error='api_http_403')
        self.assertFalse(self.plan.exists() or self.store.jobs())
        self.conn.execute("INSERT INTO candidate_meta(proxy,country) VALUES (?,'NL')", (self.proxies[-1],))
        self.conn.commit()
        plan = self.cli(*self.selection, '--countries', 'nl', '--protocol', 'http')
        self.assertEqual((plan['selected'], plan['countries'], plan['region']['country']), (1, ['NL'], 'DE'))
        self.assertEqual(self.cli(*self.run_args(plan))['items'], 1)
        self.assertFalse(self.calls)

    def test_reject_shared_plan_file(self):
        if os.name == 'nt':
            self.skipTest('POSIX mode check')
        plan = self.cli(*self.selection)
        self.plan.chmod(0o644)
        self.cli(*self.run_args(plan), error='invalid_resume')
        self.assertEqual(len(self.requests), 1)
        self.assertFalse(self.store.jobs())

    def test_service_hold_has_no_confirmation(self):
        self.job = self.cli(*self.run_args(self.cli(*self.selection)))['job_id']
        paused = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        report = self.cli('resume-plan', self.next, *self.port, '--job', self.job)
        self.assertIs(report['can_resume'], False)
        self.assertEqual(paused['next_attempt_at'], report['next_attempt_at'])
        self.assertNotIn('review_code', report)
        self.cli('replay', self.next, error='plan_missing')
        self.assertEqual(self.store.job(self.job).state, 'paused')

    def test_stale_release_never_resubmits_unsigned(self):
        review = self.cli(*self.selection)
        self.install(8)
        self.cli(*self.run_args(review), error='api_http_409')
        self.cli('replay', self.first, error='api_http_409')
        self.assertEqual(self.requests[1], self.requests[2])
        self.assertFalse(self.calls or self.store.jobs())

    def test_input_and_transport_restrictions(self):
        for extra in (['--api-key', self.bearer], ['--host', 'external.invalid'], ['--no-sources', 'false']):
            self.cli(*self.selection, *extra, error='invalid_arguments')
        self.cli('resume-plan', self.next, '--job', '//external.invalid', error='invalid_job')
        with patch.dict(os.environ, PROXY_WORKBENCH_KEY=''):
            self.cli(*self.selection, error='key_required')
        self.cli(*self.selection, '--max-items', '501', error='invalid_arguments')
        self.cli(*self.selection, '--api-port', '65536', error='invalid_port')
        self.assertFalse(self.requests)
        handler = self.server.RequestHandlerClass

        def redirect(instance, *args):
            instance.send_response(307)
            instance.send_header('Location', 'http://external.invalid')
            instance.end_headers()

        with patch.object(handler, 'send', redirect):
            self.cli(*self.selection, error='redirect_refused')
        self.assertFalse(self.plan.exists())

    def test_invalid_or_private_responses_never_reach_output(self):
        handler = self.server.RequestHandlerClass
        send = handler.send

        def poison(instance, code, body, *args):
            data = json.loads(body)
            change(data)
            return send(instance, code, json.dumps(data).encode(), *args)

        for change in (lambda d: d['region'].update(revision=8),
                       lambda d: d['region']['warning'].update(en=self.bearer),
                       lambda d: d['budget'].update(max_bytes=50000),
                       lambda d: d.update(no_sources=False),
                       lambda d: d.update(plan_id='private')):
            with patch.object(handler, 'send', poison):
                self.cli(*self.selection, error='invalid_response')
        self.assertFalse(self.plan.exists() or self.calls or self.store.jobs())


class SignedEntry(unittest.TestCase):
    def test_completion_exposes_confirmation_only_on_corresponding_action(self):
        _, table = completion._grammar({})
        self.assertIn('signed-find', table['root'])
        self.assertEqual(set(table['after/signed-find']), {'plan', 'run', 'resume-plan', 'resume', 'replay'})
        for action in table['after/signed-find']:
            flags = table['flags/signed-find/' + action]
            self.assertEqual('--confirm-region' in flags, action in ('run', 'resume'))
            self.assertEqual('--confirm-plan' in flags, action == 'run')
            self.assertEqual('--confirm-resume' in flags, action == 'resume')
            self.assertEqual('--api-port' in flags, action in ('plan', 'resume-plan'))
