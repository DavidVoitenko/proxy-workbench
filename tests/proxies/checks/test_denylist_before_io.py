"""CLI and queued checks must apply local exclusions before any network work."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


EXACT = 'http://192.0.2.7:8080'
SUBNET = 'http://192.0.2.33:8080'
IPV6 = 'http://[2001:db8:20::42]:8080'
ALLOWED = 'http://192.0.2.48:8080'
PROXIES = (EXACT, SUBNET, IPV6, ALLOWED)
RULES = '192.0.2.7\n192.0.2.32/28\n2001:db8:20::/48\n'
DENIED = {EXACT: 'ip', SUBNET: 'cidr', IPV6: 'cidr'}
URL = 'https://service.invalid/health'
BODY = b'healthy'


class DenylistBeforeIO(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(os.umask, os.umask(0o077))
        self.rules = self.home / 'denylist.txt'
        self.rules.write_text(RULES, encoding='utf-8')
        wb = self.enterContext(p.Workbench(self.home))
        self.conn = wb.conn
        for proxy in PROXIES:
            add_candidate(self.conn, proxy)
        for profile, enabled in (('normal', True), ('disabled', False)):
            config = p.validate_targets([dict(url=URL, contains='healthy')],
                                        SimpleNamespace(attempts=1, timeout=1, max_bytes=1024),
                                        reputation={'local_enabled': enabled})
            store_profile(self.conn, profile, config)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.worker = jobrunner.JobRunner(self.home)
        self.http = []
        self.reachable = self.enterContext(patch.object(p, 'reachable', return_value=True))
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def answer(request):
            self.http.append(proxy)
            return httpx.Response(200, content=BODY)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def cli(self, *extra):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output), patch.object(p, 'scan', wraps=p.scan) as scan:
            code = p.main(['scan', '--recheck', '--data', str(self.home), '--url', URL, '--attempts', '1',
                           '--workers', '2', '--prefilter', '2', '--rate', '0', '--deadline', '3', *extra])
        self.assertEqual(code, 0, output.getvalue())
        scan.assert_awaited_once()
        options = scan.await_args.kwargs
        self.assertGreater(options['prefilter'], 0)
        return options['job_id'], options['run_state']

    def queued(self, operation, *, profile='normal', before_run=None):
        body = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id=profile, max_seconds=3)
        response = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(response.status_code, 202, response.json())
        if before_run is not None:
            self.rules.write_text(before_run, encoding='utf-8')
        report, = self.worker.run_pending()
        self.assertEqual(report['job_id'], response.json()['job_id'])
        self.assertEqual(report['state'], 'succeeded', report)
        return report['job_id'], report['result']

    def assert_checks(self, job_id, state, denied, *, prefilter=False):
        allowed = set(PROXIES) - set(denied)
        tcp = [call.args[0] for call in self.reachable.await_args_list]
        self.assertCountEqual(tcp, allowed if prefilter else [])
        self.assertCountEqual(self.http, allowed)
        self.assertEqual(state['local_denied'], len(denied))
        self.assertEqual((state['checked'], state['passed'], state['pending']), (len(PROXIES), len(allowed), 0))
        self.assertEqual((state['requests'], state['bytes']), (len(allowed), len(allowed) * len(BODY)))
        records = self.conn.execute(
            'SELECT r.proxy, r.payload, o.verdict FROM results r JOIN observations o '
            'ON o.id=r.observation_id AND o.job_id=r.job_id AND o.endpoint_id=r.endpoint_id WHERE r.job_id=?',
            (job_id,)).fetchall()
        self.assertCountEqual([row[0] for row in records], PROXIES)
        digest = p.make_policy({}, p.load_local_denylist(self.home))['digest']
        for proxy, payload, verdict in records:
            for raw in (payload, verdict):
                row = json.loads(raw)
                if proxy in denied:
                    self.assertEqual(row['reputation']['status'], 'local_denied')
                    self.assertEqual(row['reputation']['local_rule'], denied[proxy])
                    self.assertEqual(row['reputation']['policy_digest'], digest)
                    self.assertEqual((row['requests'], row['successes'], row['samples']), (0, 0, []))
                    self.assertFalse(row.get('is_working'))
                else:
                    self.assertEqual(row['successes'], 1)
                    self.assertNotEqual(row.get('reputation', {}).get('status'), 'local_denied')
        rows, _ = api.Exports(self.home / 'exports').load()
        self.assertCountEqual([row['proxy'] for row in rows], allowed)
        self.reachable.reset_mock()
        self.http.clear()

    def test_cli_recheck_blocks_before_tcp_prefilter_and_http(self):
        job, state = self.cli('--max-requests', '2', '--run-max-bytes', '16')
        self.assert_checks(job, state, DENIED, prefilter=True)

    def test_api_worker_reloads_rules_before_rechecking_the_same_profile(self):
        job, state = self.queued('check')
        self.assert_checks(job, state, DENIED)
        job, state = self.queued('recheck', before_run='192.0.2.48\n')
        self.assert_checks(job, state, {ALLOWED: 'ip'})

    def test_cli_explicit_disable_allows_prefilter_and_http(self):
        job, state = self.cli('--no-local-denylist')
        self.assert_checks(job, state, {}, prefilter=True)

    def test_api_explicit_local_disabled_profile_keeps_all_candidates(self):
        job, state = self.queued('check', profile='disabled')
        self.assert_checks(job, state, {})
