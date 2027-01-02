"""Public checks account for transient transport failures and interrupted responses."""
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
import errno
import gzip
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base import local_network
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate


A, B, C, D = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
OK = b'healthy'
PREFIX = b'healthy:'
BROKEN = object()


class NetworkStability(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wb = self.enterContext(p.Workbench(self.home))
        self.conn = self.wb.conn
        self.calls = Counter()
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def answer(request):
            self.calls[proxy] += 1
            reply = self.replies[proxy][self.calls[proxy] - 1]
            if reply is BROKEN:
                # The decoded prefix already matches the target. Missing the end
                # of the stream still invalidates the response, but costs bytes.
                async def interrupted():
                    yield gzip.compress(PREFIX, mtime=0)[:-8]
                    raise httpx.RemoteProtocolError('stream interrupted', request=request)
                return httpx.Response(200, headers={'Content-Encoding': 'gzip'}, content=interrupted())
            if isinstance(reply, bytes):
                return httpx.Response(200, content=reply)
            raise reply('transport failure', request=request)

        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def scan(self, replies):
        self.replies = replies
        for proxy in replies:
            add_candidate(self.conn, proxy)
        self.conn.commit()
        targets = self.home / 'target.json'
        targets.write_text(json.dumps({'targets': [{'url': 'https://service.invalid/', 'contains': 'healthy'}]}))
        progress = self.home / 'progress.json'
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = __main__.main([
                'scan', '--data', str(self.home), '--config', str(targets), '--attempts', '3',
                '--min-success', '0.6', '--workers', '1', '--rate', '0', '--prefilter', '0',
                '--progress-file', str(progress)])
        self.assertEqual(code, 0, output.getvalue())
        report = json.loads(progress.read_bytes())
        self.assertEqual(report['requests'], sum(self.calls.values()))
        results = {proxy: json.loads(raw) for proxy, raw in self.conn.execute('SELECT proxy,payload FROM results')}
        self.assertCountEqual(results, replies)
        return report, results

    def test_one_transient_error_recovers_but_repeated_failure_stops_early(self):
        transient = {A: httpx.ReadTimeout, B: httpx.ConnectTimeout, C: httpx.ReadError}
        replies = {proxy: [error, OK, OK] for proxy, error in transient.items()}
        replies[D] = [httpx.ReadError, httpx.ReadError]
        report, results = self.scan(replies)
        self.assertEqual(self.calls, {A: 3, B: 3, C: 3, D: 2})
        self.assertEqual((report['checked'], report['passed'], report['exported']), (4, 3, 3))
        self.assertEqual((report['requests'], report['bytes']), (11, 6 * len(OK)))
        for proxy, error in transient.items():
            row = results[proxy]
            self.assertEqual([s['error'] for s in row['samples']], [error.__name__, None, None])
            self.assertEqual((row['successes'], row['min_target_reliability'], row['is_working']), (2, 2 / 3, True))
        failed = results[D]
        self.assertTrue(failed['aborted'])
        self.assertFalse(failed['is_working'])
        self.assertEqual((failed['successes'], failed['history']['passes']), (0, 0))

    def test_interrupted_response_charges_decoded_bytes_without_accepting_its_prefix(self):
        report, results = self.scan({A: [BROKEN, OK, OK]})
        self.assertEqual((report['requests'], report['bytes']), (3, len(PREFIX) + 2 * len(OK)))
        row = results[A]
        self.assertEqual((report['passed'], row['successes']), (1, 2))
        first = row['samples'][0]
        self.assertEqual((first['status'], first['ok'], first['error'], first['bytes']),
                         (200, False, 'RemoteProtocolError', len(PREFIX)))

    def assert_incomplete_recheck(self, old, replies, limit):
        before = dict(self.conn.execute('SELECT id,verdict FROM observations'))
        self.assertEqual(len(before), 1)
        self.calls.clear()
        self.replies = {A: replies}
        service = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        body = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id=old[A]['profile_id'],
                    workers=1, want=1, budget=dict(max_bytes=limit, max_requests=4))
        reply = service.handle(apiv1.Request(
            'POST', '/v1/checks/recheck', body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': 'recheck', 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())
        job_id = reply.json()['job_id']
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual((report['job_id'], report['state']), (job_id, 'partial'), report)
        reply = get(service, '/v1/jobs/' + job_id, key=ADMIN.key_id, query='progress=true')
        self.assertEqual(reply.status_code, 200, reply.json())
        detail = reply.json()
        self.assertEqual(self.calls, {A: 3})
        self.assertEqual((detail['stop_reason'], detail['min_success']), ('E_LIMIT_BUDGET', 0.6))
        self.assertEqual((detail['requests'], detail['bytes']), (3, limit))
        remaining = detail['budget_remaining']
        self.assertEqual((remaining['requests'], remaining['bytes']), (1, 0))
        self.assertEqual((detail['checked'], detail['passed'], detail['pending']), (0, 0, 1))
        self.assertEqual((detail['found'], detail['goal_met'], detail['progress']['unfinished']), (0, False, 1))
        item = self.wb.jobs().item(job_id, db.endpoint_id(A))
        self.assertEqual((item.state, item.observation_id, item.error_code), ('pending', None, None))
        self.assertEqual(dict(self.conn.execute('SELECT id,verdict FROM observations')), before)
        current, = self.conn.execute('SELECT payload FROM results')
        self.assertEqual(json.loads(current[0]), old[A])

    def test_byte_limited_recheck_keeps_previous_verdict_even_after_two_good_replies(self):
        _, old = self.scan({A: [httpx.ConnectTimeout, httpx.ConnectTimeout]})
        self.assertFalse(old[A]['is_working'])
        # All three prefixes match, but the third body extends beyond the cap.
        self.assert_incomplete_recheck(old, [OK, OK, OK + b'-more'], 3 * len(OK))

    def test_lost_stream_bytes_cannot_fund_an_extra_successful_sample(self):
        _, old = self.scan({A: [OK, OK, OK]})
        self.assertTrue(old[A]['is_working'])
        # Ignoring the interrupted prefix would allow two full replies and
        # incorrectly turn this unfinished recheck into a fresh passing row.
        self.assert_incomplete_recheck(old, [BROKEN, OK, OK], len(PREFIX) + len(OK) + 4)

    def test_os_network_down_defers_the_job_without_erasing_previous_results(self):
        _, old = self.scan({A: [OK, OK, OK], B: [OK, OK, OK]})
        before = dict(self.conn.execute('SELECT proxy,payload FROM results'))
        publication = self.home / 'exports' / 'current.json'
        pointer = publication.read_bytes()
        service = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        body = dict(collection_id=db.PUBLIC_COLLECTION_ID, profile_id=old[A]['profile_id'], workers=1)
        reply = service.handle(apiv1.Request(
            'POST', '/v1/checks/recheck', body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': 'disconnected', 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())

        def disconnected(proxy, config):
            def answer(request):
                raise httpx.ConnectError('private detail', request=request) from OSError(errno.ENETDOWN, 'offline')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(p, 'proxy_client', disconnected):
            report, = jobrunner.JobRunner(self.home).run_pending()
        detail = get(service, '/v1/jobs/' + report['job_id'], key=ADMIN.key_id, query='progress=true').json()
        self.assertEqual((detail['state'], detail['stop_reason']), ('partial', 'LOCAL_NETWORK_UNAVAILABLE'))
        self.assertEqual((detail['requests'], detail['checked'], detail['pending']), (1, 0, 2))
        self.assertNotIn('private detail', json.dumps(detail))
        self.assertNotIn('target_status', detail)
        self.assertEqual(dict(self.conn.execute('SELECT proxy,payload FROM results')), before)
        self.assertEqual(publication.read_bytes(), pointer)

    def scan_without_network(self, addresses):
        add_candidate(self.conn, A)
        self.conn.commit()
        path = self.home / 'progress.json'
        with (patch.object(p.asyncio, 'open_connection', side_effect=OSError(errno.ENETUNREACH, 'unreachable')),
              patch.object(local_network, 'route_addresses', return_value=addresses),
              redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            __main__.main(['scan', '--data', str(self.home), '--url', 'https://service.invalid/ok',
                           '--prefilter', '1', '--rate', '0', '--progress-file', str(path)])
        return json.loads(path.read_bytes()), self.conn.execute('SELECT count(*) FROM observations').fetchone()[0]

    def test_switched_off_wifi_is_no_verdict_about_the_proxies(self):
        state, observed = self.scan_without_network(())
        self.assertEqual((state['stop_reason'], observed), ('LOCAL_NETWORK_UNAVAILABLE', 0))

    def test_an_address_without_a_route_on_a_working_network_stays_unreachable(self):
        # An IPv6 proxy on a network with IPv4 only, for example.
        state, observed = self.scan_without_network(('192.168.1.5',))
        self.assertNotEqual(state.get('stop_reason'), 'LOCAL_NETWORK_UNAVAILABLE')
        self.assertEqual(observed, 1)

    def test_tcp_prefilter_detects_disconnected_network_before_http(self):
        add_candidate(self.conn, A)
        self.conn.commit()
        path = self.home / 'progress.json'
        with patch.object(p.asyncio, 'open_connection', side_effect=OSError(errno.ENETDOWN, 'offline')), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            code = __main__.main(['scan', '--data', str(self.home), '--url', 'https://service.invalid/ok',
                                  '--prefilter', '1', '--rate', '0', '--progress-file', str(path)])
        state = json.loads(path.read_bytes())
        self.assertEqual((code, state['stop_reason'], state['requests']), (1, 'LOCAL_NETWORK_UNAVAILABLE', 0))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 0)
