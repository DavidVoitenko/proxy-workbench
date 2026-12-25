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

from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_n8n_results138 as results
from tests.proxies.export.test_n8n_node import NODE, ROOT
from tests.support.workbench_support import store_profile, store_result


NPM = shutil.which('npm')
PACKAGE = 'n8n-nodes-proxy-workbench'
CHECK = 'examples/private-check.json'
FIND = 'examples/private-find.json'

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
const operation = checks.description.properties.find(p => p.name === 'operation');
assert.equal(operation.default, 'progress');
assert.equal(operation.noDataExpression, true);
assert.deepEqual(operation.options.map(o => o.value),
  ['progress', 'start', 'pause', 'resume', 'cancel', 'takeOne', 'getList']);
for (const name of ['allowRun', 'allowResults', 'allowControl', 'confirmCancel', 'privateFind']) {
  const field = checks.description.properties.find(p => p.name === name);
  assert.equal(field.default, false);
  assert.equal(field.noDataExpression, true);
}
const workflow = require(pkg.name + '/' + input.workflow);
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
class InstalledFixture(unittest.TestCase):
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
                                  cwd=cwd, env=cls.env, capture_output=True, text=True, check=True, timeout=180)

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

    def finish_check(self, job):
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
        return rows

    def prepare_find(self):
        store_profile(self.conn, 'search', dict(targets=[dict(url='http://127.0.0.1:1/')]))
        row = dict(self.rows[2], min_target_reliability=1.0)
        self.conn.execute("INSERT INTO candidate_meta(proxy, country) VALUES (?, 'DE')", (row['proxy'],))
        self.conn.commit()
        return row

    def finish_find(self, job, row):
        store = self.work.jobs()
        store.start(job)
        endpoint = row['endpoint_id']
        oid = proxytool.record_observation(self.conn, dict(row, job_id=job), job_id=job, endpoint_id=endpoint,
                                           access=proxytool.PUBLIC_ACCESS, profile='search', profile_revision=1)
        store_result(self.conn, ('search', row['proxy'], dict(row, job_id=job)), job_id=job, collection_id=self.group)
        self.conn.execute('UPDATE results SET observation_id=? WHERE job_id=?', (oid, job))
        store.finish_scan_batch(job, [(endpoint, 'done', oid, None)])
        store.record_execution(job, dict(state='complete', checked=1, passed=1, found=1, pending=0))
        self.conn.commit()


class InstalledWorkflow(InstalledFixture):
    def action(self, step=None, *, workflow=CHECK, tool=False, key='observe', job=None, profile='fixture', **changes):
        config = dict(workflow=workflow, step=step, tool=tool, job=job, changes=changes, credential=dict(
            apiPort=self.server.server_port, apiKey=key, collectionId=self.group,
            profileId=profile, profileRevision=1, toolJobId=job))
        run = subprocess.run([NODE, '-e', HARNESS], cwd=self.root, env=self.env, input=json.dumps(config),
                             capture_output=True, text=True, timeout=15, check=True)
        self.assertEqual(run.stderr, '')
        return json.loads(run.stdout)

    def test_import_shape_and_installed_package(self):
        manifest = json.loads((self.package / 'package.json').read_bytes())
        expected = {'package.json', CHECK, FIND, 'README.md', 'LICENSE',
                    *manifest['n8n']['nodes'], *manifest['n8n']['credentials']}
        with tarfile.open(self.archive) as tar:
            self.assertTrue(all(member.isfile() for member in tar))
            self.assertEqual(set(tar.getnames()), {'package/' + f for f in expected})
        for workflow in (CHECK, FIND):
            with self.subTest(workflow=workflow):
                self.check_workflow(workflow)

    def check_workflow(self, workflow):
        raw = (self.package / workflow).read_bytes()
        self.assertEqual(raw, (ROOT / workflow).read_bytes())
        document = json.loads(raw)
        self.assertIs(document['active'], False)
        nodes = {n['name']: n for n in document['nodes']}
        self.assertEqual(len(nodes), len(document['nodes']))
        self.assertEqual(len(nodes), len({UUID(n['id']) for n in nodes.values()}))
        for node in nodes.values():
            self.assertNotIn('credentials', node)
            self.assertEqual(len(node['position']), 2)
            self.assertFalse(node.get('retryOnFail'))
        start = nodes['Check saved members']['parameters']
        read = nodes['Read fresh results']['parameters']
        self.assertIs(start['allowRun'], False)
        self.assertIs(read['allowResults'], False)
        self.assertEqual(start['operation'], 'start')
        self.assertEqual(read['operation'], 'getList')
        for params in (start, read):
            self.assertIs(params.get('privateFind', False), workflow == FIND)
            self.assertEqual(params.get('countries'), 'DE,NL' if workflow == FIND else None)
        finished = 'Search finished' if workflow == FIND else 'Succeeded'
        branches = {start: [[link['node'] for link in output] for output in ports['main']]
                    for start, ports in document['connections'].items()}
        self.assertEqual(branches, {
            'Manual start': [['Check saved members']], 'Check saved members': [['Wait five seconds']],
            'Wait five seconds': [['Read progress']], 'Read progress': [[finished]],
            finished: [['Read fresh results'], ['Still active and under twelve polls']],
            'Still active and under twelve polls': [['Wait five seconds'], []]})
        self.assertEqual(nodes['Wait five seconds']['parameters']['amount'], 5)
        condition, = nodes[finished]['parameters']['conditions']['conditions']
        if workflow == FIND:
            self.assertEqual(condition['leftValue'],
                             "={{ ['succeeded', 'partial', 'timed_out'].includes($json.state) }}")
            self.assertEqual(condition['operator'], dict(type='boolean', operation='true', singleValue=True))
        else:
            self.assertEqual(condition['rightValue'], 'succeeded')
        check = nodes['Still active and under twelve polls']['parameters']['conditions']['conditions'][0]
        self.assertIn('$runIndex < 11', check['leftValue'])

    def test_installed_actions_run_against_local_v1_without_network_worker(self):
        self.assertEqual(self.action('Check saved members'), {'uses': 0, 'error': 'start_disabled'})
        self.assertEqual(self.action('Read fresh results'), {'uses': 0, 'error': 'results_disabled'})
        launch = self.action('Check saved members', key='launch', allowRun=True)
        job = launch['result']['job_id']
        self.assertEqual(launch, self.action('Check saved members', key='launch', allowRun=True))
        self.assertEqual(self.action('Read progress', job=job)['result']['state'], 'queued')
        rows = self.finish_check(job)
        self.assertEqual(self.action('Read progress', job=job)['result']['state'], 'succeeded')
        result = self.action('Read fresh results', job=job, key='key-marker', allowResults=True)['result']
        self.assertEqual([r['proxy'] for r in result['items']], [r['proxy'] for r in rows])

    def test_installed_private_find(self):
        row = self.prepare_find()

        def launch(**changes):
            return self.action('Check saved members', workflow=FIND, profile='search', key='launch', **changes)

        def read(**changes):
            return self.action('Read fresh results', workflow=FIND, profile='search', key='key-marker', **changes)

        self.assertEqual(launch(), {'uses': 0, 'error': 'start_disabled'})
        self.assertEqual(read(), {'uses': 0, 'error': 'results_disabled'})
        submitted = launch(allowRun=True)
        self.assertIn('result', submitted)
        self.assertEqual(launch(allowRun=True), submitted)
        job = submitted['result']['job_id']
        self.assertEqual(self.action('Read progress', workflow=FIND, profile='search', job=job)['result']['state'], 'queued')
        self.assertEqual(read(job=job, allowResults=True)['error'], 'run_not_succeeded')
        self.assertEqual(read(job=job, allowResults=True, countries='DE')['error'], 'invalid_scope')
        self.assertEqual(read(job=job, allowResults=True, privateFind=False)['error'], 'invalid_scope')

        self.finish_find(job, row)
        reply = read(job=job, allowResults=True)
        self.assertIn('result', reply)
        item = dict(proxy=row['proxy'], country='DE', checked_at=row['checked_at'],
                    valid_until=row['valid_until'], reused=False)
        self.assertEqual(reply['result']['items'], [item])
        self.assertEqual(reply['result']['missing'], 1)
        single = read(job=job, allowResults=True, operation='takeOne', countries='nl,de')
        self.assertEqual({k: single['result'][k] for k in item}, item)

    def test_installed_controls(self):
        self.keys.principals['control'] = replace(self.identity, key_id='control',
            permissions=frozenset({'jobs.control', 'jobs.read', 'collections.read'}))
        job = self.action('Check saved members', key='launch', allowRun=True)['result']['job_id']
        for action, state in [('pause', 'paused'), ('resume', 'queued'), ('cancel', 'cancelled')]:
            params = dict(operation=action, controlJobId=job, requestId=action, key='control')
            disabled = {'uses': 0, 'error': 'control_disabled'}
            self.assertEqual(self.action('Check saved members', **params), disabled)
            params['allowControl'] = True
            if action == 'cancel':
                self.assertEqual(self.action('Check saved members', **params), disabled)
                params['confirmCancel'] = True
            reply = self.action('Check saved members', **params)
            self.assertIn('result', reply)
            self.assertEqual(reply['result']['state'], state)
            self.assertEqual(reply['result']['control'], dict(action=action, receipt_state=state, receipt_changed=True))
            self.assertEqual(self.action('Check saved members', **params), reply)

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
