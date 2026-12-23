"""API protocol selection applies to the frozen queue, measurements and export."""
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
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile, store_result


PROFILE = 'mixed-protocols'
HTTP = ['http://192.0.2.10:80', 'http://192.0.2.11:80']
HTTPS = 'https://192.0.2.12:443'
SOCKS4 = 'socks4://192.0.2.13:1080'
SELECTED = ['socks5://192.0.2.21:1080', 'socks5h://192.0.2.22:1080']
MEMBERS = [*HTTP, HTTPS, SOCKS4, *SELECTED, 'socks5h://192.0.2.23:1080']


class ApiProtocolQueue(unittest.TestCase):
    def setUp(self):
        for obj, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(p.Workbench(self.home))
        self.conn = wb.conn
        self.store = wb.jobs()
        self.group = db.create_collection(self.conn, 'Mixed collection')
        self.config = p.validate_targets([dict(url='https://service.invalid/health', contains='healthy')],
                                         SimpleNamespace(attempts=1, timeout=1, max_bytes=1024))
        store_profile(self.conn, PROFILE, self.config)
        for proxy in reversed(MEMBERS):
            add_candidate(self.conn, proxy, collection_id=self.group)
        # This address sorts ahead of both selected proxies but only belongs to the public base.
        add_candidate(self.conn, 'socks5://192.0.2.1:1080')
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.worker = jobrunner.JobRunner(self.home)
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def answer(request):
            self.calls.append(proxy)
            return httpx.Response(200, content=b'healthy')
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def submit(self, operation, protocol, **options):
        body = dict(collection_id=self.group, profile_id=PROFILE, protocol=protocol, max_seconds=3, **options)
        return self.api.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': operation + '-' + protocol, 'Authorization': 'Bearer ' + ADMIN.key_id}))

    def assert_queue(self, response, wanted):
        self.assertEqual(response.status_code, 202, response.json())
        job_id = response.json()['job_id']
        self.assertEqual(response.json()['items'], len(wanted))
        self.assertEqual([item.endpoint_id for item in self.store.items(job_id)],
                         [db.endpoint_id(proxy) for proxy in wanted])
        return job_id

    def test_socks5_and_socks5h_are_selected_before_the_cap_and_published_without_http(self):
        previous = p.summarize(HTTP[0], [dict(target=0, attempt=1, ok=True, status=200, ms=5, bytes=7)], self.config)
        store_result(self.conn, (PROFILE, HTTP[0], previous), collection_id=self.group,
                     network_id=p.snapshot_network(self.config))
        self.conn.commit()
        for operation in ('check', 'recheck'):
            with self.subTest(operation=operation):
                self.calls.clear()
                response = self.submit(operation, 'socks5', budget={'max_items': 2})
                job_id = self.assert_queue(response, SELECTED)
                self.assertEqual(self.store.job(job_id).scope.filters['protocol'], 'socks5')
                report, = self.worker.run_pending()
                self.assertEqual((report['job_id'], report['state']), (job_id, 'succeeded'), report)
                self.assertCountEqual(self.calls, SELECTED)
                details = get(self.api, '/v1/jobs/' + job_id, key=ADMIN.key_id, query='progress=true')
                self.assertEqual(details.status_code, 200, details.json())
                progress = details.json()['progress']
                self.assertEqual((progress['total'], progress['finished'], progress['unfinished']), (2, 2, 0))
                self.assertEqual(report['result']['scope_candidates'], 2)
                for state in (report['result'], details.json()):
                    self.assertEqual((state['checked'], state['passed'], state['pending']), (2, 2, 0))
                    self.assertEqual((state['requests'], state['bytes']), (2, 14))
                rows, status = api.Exports(self.home / 'exports').load()
                self.assertEqual((status['protocol'], status['exported']), ('socks5', 2))
                self.assertCountEqual([row['proxy'] for row in rows], SELECTED)
                self.assertTrue(all(row['protocol'] == 'socks5' for row in rows))

    def test_other_protocol_filters_and_explicit_all_select_only_members(self):
        for protocol, wanted in (('http', HTTP), ('https', [HTTPS]), ('socks4', [SOCKS4]), ('all', MEMBERS)):
            with self.subTest(protocol=protocol):
                self.assert_queue(self.submit('check', protocol), wanted)

    def test_unsupported_protocol_and_unrelated_routes_reject_before_submission(self):
        for operation, protocol, extra in (('collect', 'http', {}), ('quick-test', 'http', {'endpoint': HTTP[0]}),
                                           ('check', 'unsupported', {})):
            with self.subTest(operation=operation):
                reply = self.submit(operation, protocol, **extra)
                self.assertEqual(reply.status_code, 400, reply.json())
        self.assertEqual(self.store.jobs(), [])
        self.assertEqual(self.calls, [])
