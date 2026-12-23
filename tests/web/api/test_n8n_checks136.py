"""n8n Checks executes with a fixed, private fixture and a stopped worker."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.export import test_n8n_node as node
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import store_profile


HARNESS = r"""
const config = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const { ProxyWorkbenchChecks } = require('./nodes/ProxyWorkbench/ProxyWorkbenchChecks.node.js');
const { ProxyWorkbenchJobsApi } = require('./credentials/ProxyWorkbenchJobsApi.credentials.js');
const instance = new ProxyWorkbenchChecks();
const credential = new ProxyWorkbenchJobsApi();
const asked = [];
if (config.nowMs !== null) {
  // Deliver the API snapshot in the same millisecond, then advance one tick.
  const { ProxyWorkbench } = require('./nodes/ProxyWorkbench/ProxyWorkbench.node.js');
  const request = ProxyWorkbench.jobRequest;
  ProxyWorkbench.jobRequest = async (...args) => {
    const data = await request(...args);
    if (data.matches) {
      Date.now = () => config.nowMs;
      setImmediate(() => { config.nowMs += config.tick; });
    }
    return data;
  };
}
const context = {
  getInputData: () => Array(config.count || 1).fill({json: {url: 'ignored.invalid', allowRun: true}}),
  getNodeParameter: name => config.params[name],
  getCredentials: async name => {
    if (name !== credential.name) throw Error('wrong credential');
    asked.push(name);
    return config.credentials;
  },
  getNode: () => ({id:'test-node'}),
  getWorkflow: () => ({id:'test-flow'}),
  continueOnFail: () => config.soft,
};
instance.execute.call(context).then(output => console.log(JSON.stringify({asked, result:output[0][0].json})),
  error => console.log(JSON.stringify({asked, error:error.message})));
"""


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, code=200):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Location', '/private-marker')
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.server.calls.append(self.path)
        if self.path.startswith('/v1/jobs?'):
            self.reply(dict(items=[], total=0), self.server.read_status)
        elif self.path.startswith('/v1/collections/'):
            self.reply(dict(id='col-mine', kind=self.server.kind, archived_at=None))
        else:
            self.reply(self.server.progress)

    def do_POST(self):
        self.server.calls.append(self.path)
        self.server.posts.append((self.headers['Idempotency-Key'], self.headers['Authorization'],
                                  json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
        self.reply(dict(job_id='job-0123456789abcdef', kind='run', collection_id='col-mine', state='queued',
                        no_sources=self.server.no_sources, extra='private-marker'), self.server.code)


@unittest.skipUnless(node.NODE, 'Node.js required')
class Checks(unittest.TestCase):
    setUp = node.N8nNodeTest.setUp
    start = node.N8nNodeTest.start
    stub = node.N8nNodeTest.stub
    reply = staticmethod(node.N8nNodeTest.reply)

    def run_checks(self, port, *, count=1, key='key-marker', soft=False, now_ms=None, tick=1, **changes):
        config = dict(credentials=dict(apiKey=key, apiPort=port, collectionId='col-mine', profileId='fixture',
                                       profileRevision=1), count=count, soft=soft, nowMs=now_ms, tick=tick,
                      params=dict(dict(operation='start', allowRun=True, requestId='order-17', maxItems=5,
                                       want=2, maxSeconds=15), **changes))
        child = subprocess.run([node.NODE, '-e', HARNESS], cwd=node.ROOT, input=json.dumps(config),
                               text=True, capture_output=True, timeout=15, env={k: v for k, v in os.environ.items() if k in ('PATH', 'SYSTEMROOT')})
        self.assertEqual(child.returncode, 0, child.stderr)
        for marker in ('private-marker', 'col-mine', 'key-marker', 'ignored.invalid'):
            self.assertNotIn(marker, child.stdout + child.stderr)
        return json.loads(child.stdout)

    def fixture(self):
        server = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Stub))
        server.calls, server.posts = [], []
        server.kind, server.no_sources, server.code, server.read_status = 'private', True, 202, 200
        return server

    def test_explicit_intent_fixed_body_and_stable_idempotency(self):
        server = self.fixture()
        for options in (dict(allowRun=False), dict(allowRun='true'), dict(count=2), dict(maxItems=101),
                        dict(maxSeconds=121), dict(requestId='../private-marker'), dict(want=6)):
            self.assertIn('error', self.run_checks(server.server_port, **options))
        self.assertFalse(server.calls)
        for _ in range(2):
            out = self.run_checks(server.server_port)
            self.assertEqual(out['asked'], ['proxyWorkbenchJobsApi'])
            self.assertEqual(out['result'], dict(job_id='job-0123456789abcdef', state='queued'))
        self.assertEqual(server.calls, ['/v1/jobs?compact=true&limit=1', '/v1/collections/col-mine',
                                        '/v1/checks/run'] * 2)
        self.assertEqual(server.posts[0], server.posts[1])
        request_key, auth, payload = server.posts[0]
        self.assertRegex(request_key, '^[0-9a-f]{64}$')
        self.assertEqual(auth, 'Bearer key-marker')
        self.assertEqual(payload, dict(collection_id='col-mine', profile_id='fixture', profile_revision=1,
                                       no_sources=True, reuse_fresh=False, workers=2, rate=2, max_per_host=1,
                                       want=2, cancel_on_goal=True, max_seconds=15,
                                       budget=dict(max_items=5, max_requests=20, max_bytes=4194304)))

    def test_no_submission_or_fallback_on_refusal(self):
        server = self.fixture()
        server.read_status = 403
        self.assertEqual(self.run_checks(server.server_port)['error'], 'access_denied')
        self.assertEqual(len(server.calls), 1)
        server.read_status, server.kind = 200, 'public'
        self.assertEqual(self.run_checks(server.server_port)['error'], 'invalid_scope')
        self.assertFalse(server.posts)
        server.kind = 'private'
        for status, error in [(400, 'incompatible_api'), (302, 'service_unavailable'), (429, 'service_limit'),
                              (409, 'request_conflict'), (503, 'service_unavailable'), (202, 'incompatible_api')]:
            before = len(server.posts)
            server.code, server.no_sources = status, False
            self.assertEqual(self.run_checks(server.server_port, soft=True)['result'], {'error': error})
            self.assertEqual(len(server.posts), before + 1)

    def test_progress_redaction_and_invalid_estimates(self):
        server = self.fixture()
        job = 'job-0123456789abcdef'
        params = dict(operation='progress', jobId=job)
        eta = dict(state='running', checked=10, pending=20, new_checks=9, reused_checks=1, requested=6,
                   found=4, remaining=2, eta_goal_s=2.5, eta_goal_reason=None, eta_queue_s=10, eta_queue_reason=None)
        server.progress = dict(id=job, kind='run', state='running', collection_id='col-mine',
                               profile_id='fixture', profile_revision=1, phase='check', eta=eta,
                               progress=dict(total=30, finished=10, unfinished=20), scope='private-marker')
        result = self.run_checks(server.server_port, **params)['result']
        self.assertEqual((result['eta']['eta_goal_s'], result['eta']['eta_queue_s']), (2.5, 10))
        self.assertEqual(server.calls, [f'/v1/jobs/{job}?progress=true&eta=true'])
        eta.update(eta_goal_s=None, eta_goal_reason='private-marker')
        self.assertEqual(self.run_checks(server.server_port, **params)['error'], 'invalid_response')
        self.assertEqual(self.run_checks(server.server_port, operation='progress', jobId='../bad')['error'], 'invalid_job')
        self.assertEqual(len(server.calls), 2)
        self.assertFalse(server.posts)

    def test_private_find_submillisecond_snapshot_and_expiry(self):
        server = self.fixture()
        job = 'job-0123456789abcdef'
        now = 1800000000
        pinned = dict(collection_id='col-mine', profile_id='fixture', profile_revision=1)
        filters = dict(no_sources=True, countries=['DE'], find_request='a' * 64, want=1)
        item = dict(proxy='http://192.0.2.1:8080', country='DE', checked_at=now - 1,
                    valid_until=now + 10, reused=False)
        matches = dict(as_of=now + 0.0005, found=1, missing=0, reused=0,
                       items=[dict(item, extra='private-marker')])
        server.progress = dict(pinned, id=job, kind='run', state='succeeded', no_sources=True,
                               scope=dict(pinned, filters=filters), matches=matches)

        def read(tick=1):
            return self.run_checks(server.server_port, operation='getList', jobId=job, privateFind=True,
                                   countries='DE', allowResults=True, resultLimit=1, now_ms=now * 1000, tick=tick)

        self.assertEqual(read()['result']['items'], [item])
        matches['items'][0]['valid_until'] = now + 0.001
        self.assertEqual(read()['result'], dict(state='succeeded', requested=1, found=0, missing=1,
                                                as_of=matches['as_of'], count=0, items=[]))
        matches['items'][0]['valid_until'] = now + 10
        matches['as_of'] = now + 0.001
        self.assertEqual(read()['error'], 'invalid_response')
        matches['as_of'] = now + 0.015
        before = len(server.calls)
        self.assertEqual(read(tick=32)['result']['items'], [item])
        self.assertEqual(len(server.calls) - before, 2)  # one collection and one result read
        self.assertEqual(read(tick=0)['error'], 'invalid_response')
        matches['as_of'] = now + 0.050
        self.assertEqual(read(tick=64)['error'], 'invalid_response')

    def test_real_v1_replay_and_read_only_progress(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        work = self.enterContext(proxytool.Workbench(home))
        db.create_collection(work.conn, 'private-marker', collection_id='col-mine', kind='private')
        store_profile(work.conn, 'fixture', dict(targets=[]))
        work.conn.commit()
        principal = apiv1.Principal('key-marker', permissions=frozenset({'collections.read','jobs.submit','jobs.read'}),
                                    collections=('col-mine',))
        with patch.object(api, 'LegacyKeyStore', return_value=FakeKeys([principal])):
            server = self.start(api.make_api_server(home, host='127.0.0.1', port=0, execute_jobs=False))
        first = self.run_checks(server.server_port)
        self.assertIn('result', first, first)
        self.assertEqual(self.run_checks(server.server_port), first)
        job, = work.jobs().jobs()
        self.assertEqual(job.id, first['result']['job_id'])
        self.assertIs(job.scope.filters['no_sources'], True)
        progress = self.run_checks(server.server_port, operation='progress', jobId=job.id)['result']
        self.assertEqual((progress['state'], progress['eta']['eta_queue_reason']), ('queued', 'not_running'))
        self.assertEqual(work.jobs().job(job.id).state, 'queued')
