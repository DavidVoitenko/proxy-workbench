"""The n8n community node, run by Node.js with a stand-in execute context on loopback.

n8n itself is not required: the harness below supplies the parts of
`IExecuteFunctions` the node uses. Without a `node` binary the tests are skipped.
"""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest

from proxy_workbench.web.api import server as api
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import events as export_events, service as exportsvc
from proxy_workbench.gateway import server as gateway
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3] / 'integrations' / 'n8n'
NODE_FILE = ROOT / 'nodes' / 'ProxyWorkbench' / 'ProxyWorkbench.node.js'
CREDENTIAL_FILE = ROOT / 'credentials' / 'ProxyWorkbenchGatewayApi.credentials.js'
NODE = shutil.which('node')

HARNESS = r"""
const [modulePath, credentialPath, raw] = process.argv.slice(1);
const config = JSON.parse(raw);
(async () => {
  const { ProxyWorkbench } = require(modulePath);
  const { ProxyWorkbenchTrigger } = require(modulePath.replace('.node.js', 'Trigger.node.js'));
  const { ProxyWorkbenchGatewayApi } = require(credentialPath);
  if (config.describe) {
    const node = new ProxyWorkbench();
    process.stdout.write(JSON.stringify({ description: node.description,
                                          credential: new ProxyWorkbenchGatewayApi() }));
    return;
  }
  const asked = [];
  const state = config.state || {};
  const context = {
    getInputData: () => (config.input || Array(config.items || 1).fill({})).map(json => ({json})),
    getWorkflowStaticData: (scope) => { if (scope !== 'node') throw new Error('bad scope'); return state; },
    getMode: () => config.mode || 'trigger',
    getNodeParameter: (name, index) => {
      if (!(name in config.params)) throw new Error('unknown parameter ' + name);
      return config.params[name];
    },
    getCredentials: async (name, index) => {
      asked.push(name);
      if (!config.credentials) throw new Error('no credentials set');
      return config.credentials;
    },
    continueOnFail: () => Boolean(config.continueOnFail),
    getNode: () => ({ name: 'Proxy Workbench', type: 'proxyWorkbench' }),
    getWorkflow: () => ({ id: 'test-workflow' }),
    helpers: {},
  };
  if (config.runs) {
    let release;
    const gate = new Promise(resolve => { release = resolve; });
    const read = ProxyWorkbench.currentPool;
    let reads = 0;
    if (config.parallel) ProxyWorkbench.currentPool = async (...args) => {
      const first = reads++ === 0;
      const pool = await read(...args);
      if (first) await gate;
      return pool;
    };
    const run = async (item, index) => {
      const copy = config.parallel ? {...state} : state;
      const execution = {...context, getWorkflowStaticData: () => copy,
        getInputData: () => item.input.map(json => ({json})),
        getNodeParameter: name => name === 'apiPort' ? item.port : config.params[name]};
      try {
        const [rows] = await new ProxyWorkbench().execute.call(execution);
        return {items: rows.map(row => row.json), state: {...copy}};
      } catch (error) {
        return {error: error.message, state: {...copy}};
      } finally {
        if (index === 1) release();
      }
    };
    const results = [];
    if (config.parallel) results.push(...await Promise.all(config.runs.map(run)));
    else for (const [i, item] of config.runs.entries()) results.push(await run(item, i));
    process.stdout.write(JSON.stringify(results));
    return;
  }
  try {
    const result = config.poll ? await new ProxyWorkbenchTrigger().poll.call(context)
                               : await new ProxyWorkbench().execute.call(context);
    process.stdout.write(JSON.stringify({ result, asked, state: config.poll ? state : undefined }));
  } catch (error) {
    process.stdout.write(JSON.stringify({ thrown: error.message, asked, state: config.poll ? state : undefined }));
  }
})();
"""


class Stub(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.command, self.path, self.headers.get('Authorization'),
                                  self.headers.get('Proxy-Authorization')))
        code, data, length = self.server.response
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        if length is not None:
            self.send_header('Content-Length', str(length))
        self.send_header('Location', 'http://127.0.0.1:%d/redirected' % self.server.trap_port)
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(data)
        self.close_connection = True


@unittest.skipUnless(NODE, 'Node.js is not installed')
class N8nNodeTest(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.trap = self.stub()
        self.trap.trap_port = self.trap.server_port

    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def stub(self, payload=None):
        server = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Stub))
        server.calls = []
        server.trap_port = getattr(getattr(self, 'trap', None), 'server_port', 0)
        self.reply(server, 200, payload if payload is not None else {})
        return server

    @staticmethod
    def reply(server, code, payload, length=True):
        data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        server.response = code, data, (len(data) if length is True else length)

    def run_node(self, config, env=None):
        child_env = {key: value for key, value in os.environ.items()
                     if key in ('PATH', 'HOME', 'TMPDIR', 'SYSTEMROOT')}
        child_env.update(env or {})
        process = subprocess.run([NODE, '-e', HARNESS, str(NODE_FILE), str(CREDENTIAL_FILE), json.dumps(config)],
                                 capture_output=True, text=True, timeout=30, env=child_env, cwd=str(ROOT))
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def pool(self, port, **extra):
        return self.run_node(dict(params=dict(operation='pool', apiPort=port), **extra))

    def gateway(self, port, credentials=None, **extra):
        params = dict(operation='gateway', gatewayPort=port,
                      authentication='gatewayPassword' if credentials is not None else 'none')
        return self.run_node(dict(params=params, credentials=credentials, **extra))

    def test_pool_health_is_reduced_to_the_allowlist(self):
        server = self.stub(dict(state='ok', available=2, proxies=3, endpoint='never-forward-me',
                                top=[{'proxy': 'never-forward-me'}], __proto__={'available': 9}))
        out = self.pool(server.server_port)
        self.assertEqual(out['result'], [[{'json': {'available': 2, 'state': 'ok'}, 'pairedItem': {'item': 0}}]])
        self.assertEqual(out['asked'], [])
        self.assertEqual(server.calls, [('GET', '/v1/health', None, None)])
        self.assertNotIn('never-forward-me', json.dumps(out))

    def test_gateway_counters_with_and_without_n8n_credentials(self):
        snapshot = dict(available=4, resting=1, connections=10, failed=2, retries=-1, active=1.5,
                        proxies=True, top=[{'proxy': '10.0.0.1:8080', 'user': 'never-forward-me'}],
                        clients=['127.0.0.9'])
        server = self.stub(snapshot)
        out = self.gateway(server.server_port, credentials={'password': 'local-fixture'})
        self.assertEqual(out['result'][0][0]['json'], dict(available=4, resting=1, connections=10, failed=2))
        self.assertEqual(out['asked'], ['proxyWorkbenchGatewayApi'])
        expected = 'Basic ' + base64.b64encode(b'workbench:local-fixture').decode()
        self.assertEqual(server.calls[-1], ('GET', '/status', None, expected))
        self.assertNotIn('10.0.0.1', json.dumps(out))
        self.assertNotIn('local-fixture', json.dumps(out))

        out = self.gateway(server.server_port)
        self.assertEqual(out['asked'], [])
        self.assertEqual(server.calls[-1], ('GET', '/status', None, None))

        out = self.gateway(server.server_port, credentials={'password': ''})
        self.assertEqual(out['thrown'], 'access_denied')
        self.assertEqual(len(server.calls), 2)

    def test_errors_become_short_codes_and_redirects_are_not_followed(self):
        server = self.stub()
        cases = [
            ((302, b''), 'service_unavailable'),
            ((407, b'private response'), 'access_denied'),
            ((403, b'private response'), 'access_denied'),
            ((429, b''), 'service_limit'),
            ((500, b'Traceback secret'), 'service_unavailable'),
            ((200, b'[1, 2]'), 'invalid_response'),
            ((200, b'not json secret'), 'invalid_response'),
            ((200, {'state': 'weird', 'available': 1}), 'invalid_response'),
            ((200, {'state': 'ok', 'available': -1}), 'invalid_response'),
            ((200, {'error': 'untrusted-data'}), 'invalid_response'),
        ]
        for (code, payload), expected in cases:
            with self.subTest(code=code, payload=payload):
                self.reply(server, code, payload)
                out = self.pool(server.server_port)
                self.assertEqual(out['thrown'], expected)
                self.assertNotIn('secret', json.dumps(out))
                out = self.pool(server.server_port, continueOnFail=True)
                self.assertEqual(out['result'], [[{'json': {'error': expected}, 'pairedItem': {'item': 0}}]])
        self.assertEqual(len(server.calls), 2 * len(cases))
        self.assertEqual(self.trap.calls, [])

    def test_body_size_must_be_declared_and_bounded(self):
        server = self.stub()
        self.reply(server, 200, {'state': 'ok', 'available': 1}, length=None)
        self.assertEqual(self.pool(server.server_port)['thrown'], 'response_limit')
        self.reply(server, 200, b'{"state":"ok","available":1}' + b' ' * (256 * 1024))
        self.assertEqual(self.pool(server.server_port)['thrown'], 'response_limit')
        self.reply(server, 200, b'', length=0)
        self.assertEqual(self.pool(server.server_port)['thrown'], 'response_limit')

    def test_ports_are_validated_before_any_connection(self):
        for port in (0, 65536, -1, 1.5, '8765', None, '127.0.0.1:8765'):
            with self.subTest(port=port):
                self.assertEqual(self.pool(port)['thrown'], 'invalid_port')
                self.assertEqual(self.gateway(port)['thrown'], 'invalid_port')
        self.assertEqual(self.trap.calls, [])

    def test_closed_port_and_request_budget(self):
        probe = ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        closed = probe.server_port
        probe.server_close()
        self.assertEqual(self.pool(closed)['thrown'], 'unavailable')
        server = self.stub({'state': 'ok', 'available': 1})
        out = self.pool(server.server_port, items=31, continueOnFail=True)
        codes = [item['json'].get('error') for item in out['result'][0]]
        self.assertEqual(codes, [None] * 30 + ['monitor_limit'])
        self.assertEqual(len(server.calls), 30)

    def test_environment_proxy_is_not_used(self):
        server = self.stub({'state': 'ok', 'available': 1})
        proxy = 'http://127.0.0.1:%d' % self.trap.server_port
        out = self.run_node(dict(params=dict(operation='pool', apiPort=server.server_port)),
                            env=dict(NODE_USE_ENV_PROXY='1', HTTP_PROXY=proxy, http_proxy=proxy, NO_PROXY=''))
        self.assertEqual(out['result'][0][0]['json'], {'available': 1, 'state': 'ok'})
        self.assertEqual(self.trap.calls, [])
        self.assertEqual(len(server.calls), 1)

    def test_production_handlers_in_temporary_directory(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        control = self.start(api.make_api_server(home, port=0))
        runner = gateway.Background(home, port=0, token='local-fixture')
        self.addCleanup(runner.close)
        self.assertEqual(self.pool(control.server_port)['result'][0][0]['json'], {'available': 0, 'state': 'ok'})
        out = self.gateway(runner.port, credentials={'password': 'local-fixture'})
        self.assertEqual(out['result'][0][0]['json']['available'], 0)
        self.assertEqual(self.gateway(runner.port)['thrown'], 'access_denied')
        self.assertEqual(self.gateway(runner.port, credentials={'password': 'wrong'})['thrown'], 'access_denied')

    def test_publication_event_uses_current_generation_and_fresh_count(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        root = home / 'exports'
        now = time.time()
        scope = exportsvc.ExportScope(core.Scope('fixture', 'fixture', 1))
        rows = [dict(proxy=f'http://192.0.2.{i}:8080', checked_at=now - 60, valid_until=now + ttl)
                for i, ttl in enumerate((-5, 600), 1)]

        def publish():
            artifact = exportsvc.write_snapshot(root, rows, scope=scope, now=now,
                                                options=exportsvc.ExportOptions(readonly=False))
            exportsvc.publish(artifact, root, confirm=True)
            return dict(headers={'idempotency-key': export_events._event_id(artifact.generation),
                                 'authorization': 'private-marker'},
                        body=export_events._event(root, export_events._pointer(root)))

        older, active = publish(), publish()
        self.assertEqual(older['body'], active['body'])
        self.assertEqual(active['body']['exported'], 2)
        server = self.start(api.make_api_server(home, host='127.0.0.1', port=0))
        config = dict(params=dict(operation='publication', apiPort=server.server_port, minimum=2),
                      input=[older, active, older, active])
        out = self.run_node(config)
        self.assertEqual(out['asked'], [])
        stale = dict(current=False, firstSeen=False)
        current = dict(current=True, firstSeen=True, available=1, minimum=2, below=True)
        self.assertEqual(out['result'][0], [
            dict(json=row, pairedItem=dict(item=i))
            for i, row in enumerate((stale, current, stale, dict(current, firstSeen=False)))])

    def test_publication_rejects_bad_inputs_and_unverified_readers(self):
        server = self.stub()
        generation = '.generation-abcdefgh'
        event = dict(headers={'idempotency-key': hashlib.sha256(generation.encode()).hexdigest()},
                     body=dict(published_at=123, scope_candidates=2, checked=2, passed=1, exported=1))
        config = dict(params=dict(operation='publication', apiPort=server.server_port, minimum=1),
                      continueOnFail=True)
        invalid = [dict(event, headers={}), dict(event, body=dict(event['body'], checked=True)),
                   dict(event, body=dict(event['body'], passed=3))]
        self.assertEqual([x['json'] for x in self.run_node(dict(config, input=invalid))['result'][0]],
                         [dict(error='invalid_event')] * len(invalid))
        self.assertEqual(server.calls, [])
        self.reply(server, 200, dict(state='ok', reader_state='missing', available=0, generation=generation))
        out = self.run_node(dict(config, input=[event]))
        self.assertEqual(out['result'][0][0]['json'], dict(error='unavailable'))
        self.assertEqual(server.calls, [('GET', '/v1/health', None, None)])

    def test_overlapping_receipts_rollback_and_retry_after_failed_batch(self):
        def fixture(suffix):
            name = '.generation-' + suffix
            server = self.stub(dict(state='ok', reader_state='ok', available=3, generation=name))
            key = hashlib.sha256(name.encode()).hexdigest()
            event = dict(headers={'idempotency-key': key},
                         body=dict(published_at=123, scope_candidates=2, checked=2, passed=1, exported=1))
            return dict(port=server.server_port, input=[event]), key

        a, key_a = fixture('abcdefgh')
        b, key_b = fixture('ijklmnop')
        params = dict(operation='publication', minimum=2)
        pair = self.run_node(dict(params=params, runs=[a, a], parallel=True))
        self.assertEqual([r['items'][0]['firstSeen'] for r in pair], [False, True])
        late, newer = self.run_node(dict(params=params, runs=[a, b], parallel=True))
        self.assertEqual(late['items'], [dict(current=False, firstSeen=False)])
        self.assertTrue(newer['items'][0]['firstSeen'])
        self.assertEqual(late['state']['lastPublication'], key_b)
        failed = dict(a, input=a['input'] + [{}])
        error, retry, second, rollback = self.run_node(dict(params=params, runs=[failed, a, b, a]))
        self.assertEqual(error, dict(error='invalid_event', state={}))
        self.assertEqual([row['items'][0]['firstSeen'] for row in (retry, second, rollback)], [True, True, False])
        old = self.run_node(dict(params=params, state=dict(lastPublication=key_a), runs=[b, a]))
        self.assertFalse(old[-1]['items'][0]['firstSeen'])

    def test_poll_crossings_survive_errors_without_leaking_state(self):
        server = self.stub()
        state = {}

        def poll(available, *, code=200, mode='trigger', minimum=5):
            self.reply(server, code, dict(state='ok', reader_state='ok', available=available,
                                          generation='.generation-private-marker', secret='private-marker'))
            out = self.run_node(dict(poll=True, params=dict(apiPort=server.server_port, minimum=minimum),
                                     state=state, mode=mode))
            self.assertNotIn('private-marker', json.dumps(out))
            self.assertEqual(out['asked'], [])
            state.update(out['state'])
            return out.get('thrown') or out['result']

        self.assertIsNone(poll(5))
        self.assertEqual(poll(1, mode='manual')[0][0]['json']['event'], 'sample')
        self.assertEqual(poll(4), [[dict(json=dict(event='below', available=4, minimum=5, below=True))]])
        self.assertEqual(poll(9, code=302), 'service_unavailable')
        self.assertEqual(poll(9, code=403), 'access_denied')
        self.assertEqual(poll(-1), 'invalid_response')
        self.assertIsNone(poll(0))
        self.assertEqual(poll(5)[0][0]['json']['event'], 'recovered')
        self.assertIsNone(poll(6))
        self.assertEqual(poll(2)[0][0]['json']['event'], 'below')
        self.assertEqual(poll(1, minimum=0), 'invalid_minimum')
        self.assertEqual(server.calls, [('GET', '/v1/health', None, None)] * 10)
        self.assertEqual(self.trap.calls, [])


class PackageTest(unittest.TestCase):
    def test_manifest_points_at_loadable_commonjs_files(self):
        manifest = json.loads((ROOT / 'package.json').read_text(encoding='utf-8'))
        self.assertTrue(manifest['name'].startswith('n8n-nodes-'))
        self.assertIn('n8n-community-node-package', manifest['keywords'])
        self.assertIs(manifest['private'], True)
        self.assertNotIn('type', manifest)
        for key in ('dependencies', 'peerDependencies', 'scripts', 'bin'):
            self.assertNotIn(key, manifest)
        self.assertEqual(manifest['n8n']['n8nNodesApiVersion'], 1)
        for kind, suffix in (('nodes', '.node.js'), ('credentials', '.credentials.js')):
            for relative in manifest['n8n'][kind]:
                path = ROOT / relative
                self.assertTrue(path.is_file(), relative)
                class_name = path.name[:-len(suffix)]
                self.assertIn('module.exports = { %s }' % class_name, path.read_text(encoding='utf-8'))

    def test_source_has_no_other_network_or_process_access(self):
        doc_line = "\t\tthis.documentationUrl = 'https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/automation/n8n.md';\n"
        nodes = (NODE_FILE.read_text(encoding='utf-8')
                 + NODE_FILE.with_name('ProxyWorkbenchTrigger.node.js').read_text(encoding='utf-8')
                 + NODE_FILE.with_name('ProxyWorkbenchChecks.node.js').read_text(encoding='utf-8')
                 + NODE_FILE.with_name('ProxyWorkbenchRunStatus.node.js').read_text(encoding='utf-8'))
        creds = [CREDENTIAL_FILE.read_text(encoding='utf-8'),
                 CREDENTIAL_FILE.with_name('ProxyWorkbenchJobsApi.credentials.js').read_text(encoding='utf-8')]
        for text in creds:
            self.assertEqual(text.count(doc_line), 1)
        source = nodes + ''.join(text.replace(doc_line, '', 1) for text in creds)
        self.assertEqual(sorted(set(re.findall(r"require\('([^']+)'\)", source))),
                         ['./ProxyWorkbench.node.js', './ProxyWorkbenchChecks.node.js', 'n8n-workflow', 'node:crypto', 'node:http'])
        for word in ('https', 'fetch(', 'httpRequest', 'child_process', 'eval(', 'process.env', 'writeFile'):
            self.assertNotIn(word, source)
        self.assertEqual(re.findall(r"\bhost:\s*(\w+)", source), ['HOST'])
        self.assertIn("const HOST = '127.0.0.1';", source)

    @unittest.skipUnless(NODE, 'Node.js is not installed')
    def test_description_offers_no_free_form_target(self):
        process = subprocess.run([NODE, '-e', HARNESS, str(NODE_FILE), str(CREDENTIAL_FILE), '{"describe": true}'],
                                 capture_output=True, text=True, timeout=30, cwd=str(ROOT),
                                 env={k: v for k, v in os.environ.items() if k in ('PATH', 'SYSTEMROOT')})
        self.assertEqual(process.returncode, 0, process.stderr)
        data = json.loads(process.stdout)
        description, credential = data['description'], data['credential']
        self.assertEqual(description['name'], 'proxyWorkbench')
        self.assertEqual({p['name']: p['type'] for p in description['properties']},
                         dict(operation='options', apiPort='number', gatewayPort='number',
                              authentication='options', minimum='number'))
        operation = next(p for p in description['properties'] if p['name'] == 'operation')
        self.assertEqual([o['value'] for o in operation['options']], ['pool', 'gateway', 'publication'])
        self.assertEqual([c['name'] for c in description['credentials']], [credential['name']])
        self.assertEqual([(p['name'], p['type'], p['typeOptions']) for p in credential['properties']],
                         [('password', 'string', {'password': True})])
        self.assertNotIn('authenticate', credential)
        self.assertNotIn('test', credential)


if __name__ == '__main__':
    unittest.main()
