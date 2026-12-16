"""Install offline, inspect the import graph and call the installed actions via Node.
Built-in n8n nodes and the agent runtime are not emulated as product integration.
"""
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest
from uuid import UUID

from proxy_workbench import jobs, proxytool
from tests import test_n8n_results138 as results
from tests.test_n8n_node import NODE, ROOT


NPM = shutil.which('npm')
PACKAGE = 'n8n-nodes-proxy-workbench'
WORKFLOW = 'examples/private-check.json'

HARNESS = r"""
const assert = require('node:assert/strict');
const path = require('node:path');
const input = JSON.parse(require('node:fs').readFileSync(0, 'utf8'));
const pkg = require('n8n-nodes-proxy-workbench/package.json');
const load = file => {
  const name = path.basename(file).split('.')[0];
  const ctor = require(pkg.name + '/' + file)[name];
  return new ctor();
};
const nodes = pkg.n8n.nodes.map(load);
const credentials = pkg.n8n.credentials.map(load).map(c => c.name);
const checks = nodes.find(n => n.description.name === 'proxyWorkbenchChecks');
const tools = nodes.filter(n => n.description.usableAsTool);
assert.deepEqual(tools.map(t => t.description.name), ['proxyWorkbenchRunStatus']);
assert.deepEqual(tools[0].description.properties, []);
for (const node of nodes) {
  const info = node.description;
  for (const c of info.credentials ?? []) assert( credentials.includes(c.name) );
  assert.equal(typeof node[info.polling ? 'poll' : 'execute'], 'function');
}
for (const name of ['allowRun', 'allowResults']) {
  const field = checks.description.properties.find(p => p.name === name);
  assert.equal(field.default, false);
  assert.equal(field.noDataExpression, true);
}
const workflow = require(pkg.name + '/examples/private-check.json');
for (const n of workflow.nodes.filter(n => n.type.startsWith(pkg.name + '.'))) {
  assert.equal(n.type, pkg.name + '.' + checks.description.name);
  assert.equal(n.typeVersion, checks.description.version);
  for (const key of Object.keys(n.parameters)) assert(checks.description.properties.some(f => f.name === key));
}
const step = workflow.nodes.find(n => n.name === input.step);
const params = {...step?.parameters, ...input.changes};
let uses = 0;
const context = {
  getInputData: () => [{json:{operation:'start', jobId:'job-aaaaaaaaaaaaaaaa', profileId:'other',
                              allowRun:true, allowResults:true, apiPort:1, url:'never.invalid'}}],
  getNodeParameter: name => {
    assert(!input.tool, 'a pinned tool must never inspect supplied parameters');
    return params[name] === '={{ $json.job_id }}' ? input.job : params[name];
  },
  getCredentials: async name => {
    assert.equal(name, 'proxyWorkbenchJobsApi');
    uses++;
    return input.credential;
  },
  getNode: () => step,
  getWorkflow: () => ({id:'isolated-workflow'}),
  continueOnFail: () => false,
};
(input.tool ? tools[0] : checks).execute.call(context).then(
  output => console.log(JSON.stringify({uses, result:output[0][0].json})),
  error => console.log(JSON.stringify({uses, error:error.message})));
"""


@unittest.skipUnless(NODE and NPM, 'Node.js and npm required')
class InstalledWorkflow(unittest.TestCase):
    start = results.PrivateResults.start
    stub = results.PrivateResults.stub
    reply = staticmethod(results.PrivateResults.reply)
    record = results.PrivateResults.record

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT', 'COMSPEC') if k in os.environ}
        cls.env.update(HOME=temp.name, TMPDIR=temp.name, npm_config_cache=str(cls.root / 'cache'),
                       npm_config_update_notifier='false', npm_config_offline='true')

        def npm(*args, cwd):
            return subprocess.run([NPM, '--offline', '--no-audit', '--no-fund', '--ignore-scripts', *args],
                                  cwd=cwd, env=cls.env, capture_output=True, text=True, check=True, timeout=30)

        hashes = []
        for i in range(2):
            destination = cls.root / str(i)
            destination.mkdir()
            npm('pack', '--pack-destination', str(destination), cwd=ROOT)
            archive, = destination.glob('*.tgz')
            hashes.append(hashlib.sha256(archive.read_bytes()).digest())
        if hashes[0] != hashes[1]:
            raise AssertionError('archive bytes changed between builds')
        cls.archive = archive
        (cls.root / 'package.json').write_text('{"name":"fixture","private":true}', encoding='ascii')
        npm('install', '--no-package-lock', '--no-save', str(archive), cwd=cls.root)
        cls.package = cls.root / 'node_modules' / PACKAGE

    def setUp(self):
        results.PrivateResults.setUp(self)
        self.keys.principals['launch'] = replace(self.identity, key_id='launch',
                permissions=frozenset({'jobs.submit', 'jobs.read', 'collections.read'}))
        self.keys.principals['observe'] = replace(self.identity, key_id='observe',
                                                  permissions=frozenset({'jobs.read'}))

    def action(self, step=None, *, tool=False, key='observe', job=None, profile='fixture', **changes):
        config = dict(step=step, tool=tool, job=job, changes=changes, credential=dict(
            apiPort=self.server.server_port, apiKey=key, collectionId=self.group,
            profileId=profile, profileRevision=1, toolJobId=job))
        run = subprocess.run([NODE, '-e', HARNESS], cwd=self.root, env=self.env, input=json.dumps(config),
                             capture_output=True, text=True, timeout=15, check=True)
        self.assertEqual(run.stderr, '')
        return json.loads(run.stdout)

    def test_import_shape_and_installed_package(self):
        manifest = json.loads((self.package / 'package.json').read_bytes())
        expected = {'package.json', WORKFLOW, 'README.md', 'LICENSE',
                    *manifest['n8n']['nodes'], *manifest['n8n']['credentials']}
        with tarfile.open(self.archive) as tar:
            self.assertTrue(all(member.isfile() for member in tar))
            self.assertEqual(set(tar.getnames()), {'package/' + f for f in expected})
        raw = (self.package / WORKFLOW).read_bytes()
        self.assertEqual(raw, (ROOT / WORKFLOW).read_bytes())
        document = json.loads(raw)
        self.assertIs(document['active'], False)
        nodes = {n['name']: n for n in document['nodes']}
        self.assertEqual(len(nodes), len(document['nodes']))
        self.assertEqual(len(nodes), len({UUID(n['id']) for n in nodes.values()}))
        for node in nodes.values():
            self.assertNotIn('credentials', node)
            self.assertEqual(len(node['position']), 2)
            self.assertFalse(node.get('retryOnFail'))
        self.assertFalse(nodes['Check saved members']['parameters']['allowRun'])
        self.assertFalse(nodes['Read fresh results']['parameters']['allowResults'])
        branches = {start: [[link['node'] for link in output] for output in ports['main']]
                    for start, ports in document['connections'].items()}
        self.assertEqual(branches, {
            'Manual start': [['Check saved members']], 'Check saved members': [['Wait five seconds']],
            'Wait five seconds': [['Read progress']], 'Read progress': [['Succeeded']],
            'Succeeded': [['Read fresh results'], ['Still active and under twelve polls']],
            'Still active and under twelve polls': [['Wait five seconds'], []]})
        self.assertEqual(nodes['Wait five seconds']['parameters']['amount'], 5)
        self.assertEqual(nodes['Succeeded']['parameters']['conditions']['conditions'][0]['rightValue'], 'succeeded')
        check = nodes['Still active and under twelve polls']['parameters']['conditions']['conditions'][0]
        self.assertIn('$runIndex < 11', check['leftValue'])

    def test_installed_actions_run_against_local_v1_without_network_worker(self):
        self.assertEqual(self.action('Check saved members'), {'uses': 0, 'error': 'start_disabled'})
        self.assertEqual(self.action('Read fresh results'), {'uses': 0, 'error': 'results_disabled'})
        launch = self.action('Check saved members', key='launch', allowRun=True)
        job = launch['result']['job_id']
        self.assertEqual(launch, self.action('Check saved members', key='launch', allowRun=True))
        self.assertEqual(self.action('Read progress', job=job)['result']['state'], 'queued')
        store = self.work.jobs()
        self.assertTrue(store.job(job).scope.filters['no_sources'])
        store.start(job)
        rows = self.rows[2::2]
        store.freeze_run_queue(job, {}, lambda: [jobs.QueueItem(r['endpoint_id']) for r in rows])
        batch = []
        for row in rows:
            ep = row['endpoint_id']
            oid = proxytool.record_observation(self.conn, dict(row, job_id=job), job_id=job, endpoint_id=ep,
                                               access=proxytool.PUBLIC_ACCESS, profile='fixture', profile_revision=1)
            batch.append((ep, 'done', oid, None))
        store.finish_scan_batch(job, batch)
        store.record_execution(job, dict(state='complete', checked=2, passed=2, found=2, pending=0))
        self.conn.commit()
        self.assertEqual(self.action('Read progress', job=job)['result']['state'], 'succeeded')
        result = self.action('Read fresh results', job=job, key='key-marker', allowResults=True)['result']
        self.assertEqual([r['proxy'] for r in result['items']], [r['proxy'] for r in rows])

    def test_tool_uses_only_the_pinned_read_and_never_issues_or_exports(self):
        previous = len(self.work.jobs().jobs())
        self.assertEqual(self.action(tool=True)['error'], 'invalid_job')
        self.assertEqual(self.action(tool=True, job=self.job, profile='other')['error'], 'invalid_scope')
        report = self.action(tool=True, job=self.job, operation='getList', allowResults=True, allowRun=True)
        self.assertEqual(set(report['result']), {'state', 'phase', 'total', 'finished', 'unfinished', 'eta'})
        self.assertEqual(report['result']['state'], 'succeeded')
        for marker in ('192.0.2.', self.group, self.job, 'fixture', 'observe'):
            self.assertNotIn(marker, json.dumps(report))
        self.assertEqual(len(self.work.jobs().jobs()), previous)
        self.keys.principals['observe'] = replace(self.keys.principals['observe'], revoked_at=1)
        self.assertEqual(self.action(tool=True, job=self.job)['error'], 'access_denied')
