// Test host for the installed examples. n8n-core supplies the loader, contexts,
// hooks, credentials and execution loop. The engine resolves all parameters.
'use strict';
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const { Socket } = require('node:net');
const { once } = require('node:events');
const [example, port, collectionId, profileId] = process.argv.slice(2);
const apiPort = Number(port);
const connect = Socket.prototype.connect;
Socket.prototype.connect = function (...args) {
  const options = Array.isArray(args[0]) ? args[0][0] : args[0];
  assert.equal(options.host, '127.0.0.1');
  assert.equal(Number(options.port), apiPort);
  return connect.apply(this, args);
};

require('reflect-metadata');
const { Credentials, ExecutionLifecycleHooks, PackageDirectoryLoader, WorkflowExecute } = require('n8n-core');
const { NodeHelpers, Workflow, jsonParse } = require('n8n-workflow');

async function run() {
  const base = new PackageDirectoryLoader(path.dirname(require.resolve('n8n-nodes-base/package.json')));
  for (const file of base.packageJson.n8n.nodes) {
    if (/\/(ManualTrigger|Wait|If)\.node\.js$/.test(file)) base.loadNodeFromFile(file);
  }
  const installed = new PackageDirectoryLoader(path.resolve('node_modules/n8n-nodes-proxy-workbench'));
  await installed.loadAll();
  const packages = new Map([base, installed].map(loader => [loader.packageName, loader]));
  const nodeTypes = {
    getByNameAndVersion(fullName, version) {
      const [pkg, name] = fullName.split('.');
      return NodeHelpers.getVersionedNodeType(packages.get(pkg).getNode(name).type, version);
    },
  };
  const flow = jsonParse(fs.readFileSync(installed.resolvePath(example), 'utf8'));
  assert.equal(flow.active, false);
  flow.id = 'isolated-workflow';
  const type = installed.getCredential('proxyWorkbenchJobsApi').type.name;
  const keys = { start: 'launch', progress: 'observe', getList: 'key-marker' };
  const records = new Map();
  for (const node of flow.nodes.filter(n => n.type.startsWith(installed.packageName + '.'))) {
    assert.equal(node.credentials, undefined);
    const id = node.parameters.operation;
    const ref = { id, name: id };
    const record = new Credentials(ref, type);
    record.setData({ apiKey: keys[id], apiPort, collectionId, profileId, profileRevision: 1 });
    records.set(id, record);
    node.credentials = { [type]: ref };
    if (id === 'start' || id === 'getList') {
      const flag = id === 'start' ? 'allowRun' : 'allowResults';
      assert.equal(node.parameters[flag], false);
      node.parameters[flag] = true;
    }
  }
  const credentialsHelper = {
    async getDecrypted(_, ref, credentialType) {
      assert.equal(credentialType, type);
      return records.get(ref.id).getData();
    },
  };
  const workflow = new Workflow({ ...flow, nodeTypes });
  const hooks = new ExecutionLifecycleHooks('manual', '1', flow);
  const polls = [];
  hooks.addHandler('nodeExecuteAfter', async (name, task) => {
    if (name !== 'Read progress' || task.error) return;
    const item = task.data.main[0][0].json;
    polls.push(item.state);
    if (polls.length === 1) {
      assert.equal(item.state, 'queued');
      console.log(JSON.stringify({ queued: item.job_id }));
      // The local test supplies observations instead of running a network worker.
      const [ack] = await once(process.stdin, 'data');
      assert.equal(ack.toString(), 'ready\n');
      process.stdin.pause();
    }
  });
  const engine = new WorkflowExecute({
    credentialsHelper, hooks, executionId: '1', currentNodeExecutionIndex: 0,
  }, 'manual');
  const result = await engine.run(workflow);
  const { runData, error, lastNodeExecuted } = result.data.resultData;
  if (error) throw new Error(lastNodeExecuted + ': ' + error.message);
  assert.equal(result.status, 'success');
  assert.equal(lastNodeExecuted, 'Read fresh results');
  assert.equal(runData['Manual start'].length, 1);
  assert.equal(runData['Check saved members'].length, 1);
  assert.equal(runData['Wait five seconds'].length, 2);
  assert.equal(runData['Still active and under twelve polls'].length, 1);
  assert.equal(polls.length, 2);
  assert.equal(runData[lastNodeExecuted].length, 1);
  assert.equal(runData[lastNodeExecuted][0].data.main[0].length, 1);
  const output = runData[lastNodeExecuted][0].data.main[0][0].json;
  // The embedded engine keeps background timers alive after a manual execution.
  process.stdout.write(JSON.stringify({ polls, output }) + '\n', () => process.exit(0));
}
run().catch(error => {
  console.error(error);
  process.exit(1);
});
