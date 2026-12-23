"""Authenticated desktop diagnostics never change the exported public set."""
from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.desktop.updates import version_notice
from tests.proxies.health import test_service_result_acceptance as services
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


LIVE = '/api/gateway/connections'
FAILURES = '/api/results/local-failures'


class ConnectionRoutes(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.server = self.enterContext(closing(ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))))
        self.http = self.server.client
        self.app = self.server.app
        self.app.personal._factory = lambda: None

    def test_explicit_confirmation_and_matching_target_required(self):
        token = '9' * 32
        body = dict(action='close', gateway='pool', id=token, confirm=True)
        for path in (LIVE, FAILURES):
            self.assertEqual(self.http.post(path, json={}, headers={'X-Workbench-Token':''}).status_code, 403)
            self.assertEqual(self.http.post(path+'?leak=1', json=body).status_code, 400)
            self.assertEqual(self.http.post(path,content=b'{"id":"a","id":"b"}').status_code, 400)
            self.assertEqual(self.http.post(path,content=b' ' * 1025).status_code, 413)
        self.assertEqual(self.http.post(FAILURES,json={}).json(), {'jobs':[]})
        self.assertEqual(self.http.post(LIVE,json=dict(action='groups')).json(), {'groups':[]})
        for extra in ({'confirm':1}, {'confirm':False}, {'id':token+'/'}, {'action':'close-all'},
                      {'gateway':'group'}, {'gateway':'unknown'}, {'group_id':'a'*16}):
            self.assertEqual(self.http.post(LIVE,json=dict(body,**extra)).status_code,400)
        self.assertFalse(self.http.post(LIVE,json=body).json()['closed'])
        listener = Mock()
        listener.close_connection.return_value = True
        listener.live_connections.return_value = []
        with patch.object(self.app.personal, 'listener', listener):
            answer = self.http.post(LIVE,json={'action':'list','gateway':'private'})
            self.assertEqual(answer.json(), {'connections':[]})
            self.assertIn('no-store',answer.headers['Cache-Control'])
            self.assertFalse(self.http.post(LIVE,json=body).json()['closed'])
            listener.close_connection.assert_not_called()
            self.assertTrue(self.http.post(LIVE,json=dict(body,gateway='private')).json()['closed'])
            listener.close_connection.assert_called_once_with(token)
            listener.live_connections.side_effect = TimeoutError('secret-marker')
            response = self.http.post(LIVE,json={'action':'list','gateway':'private'})
            self.assertEqual(response.status_code,503)
            self.assertNotIn('secret-marker',response.text)


class FailureRoutes(unittest.TestCase):
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job
    desktop = services.ServiceResults.desktop

    def test_saved_attempt_is_private_read_only_and_strict(self):
        job = self.run_job(407, services.ARTICLE)
        http = self.desktop(self.home)
        key = job['job_id']
        before = list(self.calls)
        report = http.post(FAILURES, json=dict(job_id=key, include_attempts=True)).json()
        row, = report['rows']
        self.assertEqual(row['attempt_numbers'], [1])
        request = dict(job_id=key, item=row['item'], attempt=1)
        result = http.post(FAILURES, json=request)
        self.assertEqual(result.status_code, 200)
        self.assertIn('no-store', result.headers['Cache-Control'])
        self.assertEqual(result.json()['kind'], 'proxy_auth')
        self.assertEqual(result.json()['owner'], 'proxy')
        self.assertEqual([x['stage'] for x in result.json()['stages']],
                         ['dns', 'connect', 'handshake', 'tls', 'response', 'transfer', 'checks'])
        for marker in ('192.0.2.', 'service.invalid', key, 'fixture-marker'):
            self.assertNotIn(marker, result.text)
        for extra in ({'attempt':True}, {'attempt':0}, {'item':-1}, {'quick':'blocked'}, {'include_attempts':True}):
            self.assertEqual(http.post(FAILURES, json=dict(request, **extra)).status_code, 400)
        for extra in ({'attempt':2}, {'item':2}, {'item':99}):
            missing = http.post(FAILURES, json=dict(request, **extra))
            self.assertEqual(missing.status_code, 409)
            self.assertEqual(missing.json()['code'], 'attempt_unavailable')
        self.assertEqual(before, self.calls)

    def test_unpublished_denials_visible_only_in_their_local_job(self):
        job = self.run_job(403, 407, services.ARTICLE)
        endpoint = self.desktop(self.home)
        visible = endpoint.get('/api/results?view=all').json()['total']
        before = len(self.calls)
        state = endpoint.post(FAILURES,json={}).json()
        self.assertEqual([j['job_id'] for j in state['jobs']], [job['job_id']])
        address = dict(job_id=job['job_id'], quick='blocked',limit=1)
        result = endpoint.post(FAILURES,json=address)
        self.assertIn('no-store', result.headers['Cache-Control'])
        self.assertEqual(result.status_code,200)
        report = result.json()
        self.assertEqual((report['total'],report['counts']['proxy_auth']), (1,1))
        self.assertEqual(report['rows'][0]['reasons'], ['blocked'])
        self.assertNotIn('192.0.2.', result.text)
        self.assertNotIn('service.invalid', result.text)
        self.assertEqual(endpoint.post(FAILURES,json=dict(address,offset=-1)).status_code,400)
        self.assertEqual(endpoint.post(FAILURES,json=dict(address,job_id='job-'+'f'*16)).status_code,409)
        self.assertEqual(endpoint.get('/api/results?view=all').json()['total'],visible)
        self.assertEqual(before,len(self.calls))
