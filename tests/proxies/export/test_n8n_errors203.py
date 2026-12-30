"""Errors inside n8n carry a short code as the message and a plain next step as the description.

n8n is not installed here. A stand-in `n8n-workflow` module supplies only
`NodeOperationError`, the one class the nodes take from it.
"""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

from tests.proxies.export.test_n8n_node import NODE, NODE_FILE, ROOT

CHECKS_FILE = NODE_FILE.with_name('ProxyWorkbenchChecks.node.js')
TRIGGER_FILE = NODE_FILE.with_name('ProxyWorkbenchTrigger.node.js')
RUN_STATUS_FILE = NODE_FILE.with_name('ProxyWorkbenchRunStatus.node.js')

STAND_IN = """
class NodeOperationError extends Error {
  constructor(node, message, options = {}) {
    super(message);
    this.name = 'NodeOperationError';
    this.node = node;
    this.options = options;
  }
}
module.exports = { NodeOperationError };
"""

HARNESS = r"""
const [which, mode] = process.argv.slice(1);
const { ProxyWorkbench } = require(%r);
const { ProxyWorkbenchChecks } = require(%r);
const { ProxyWorkbenchTrigger } = require(%r);
const { ProxyWorkbenchRunStatus } = require(%r);
const node = { name: 'Proxy Workbench', type: 'proxyWorkbench' };
const base = { getNode: () => node, getWorkflow: () => ({ id: 'wf' }), continueOnFail: () => false };
(async () => {
  if (mode === 'hints') {
    process.stdout.write(JSON.stringify(ProxyWorkbench.hints));
    return;
  }
  if (mode === 'protoHint') {
    const err = ProxyWorkbench.nodeError(base, 'toString', 0, new Error('toString'));
    process.stdout.write(JSON.stringify({ thrown: err.name, message: err.message, options: err.options || null }));
    return;
  }
  let context, run;
  if (which === 'main') {
    // The port check fails before any connection is made.
    context = { ...base, getInputData: () => [{ json: {} }],
                getNodeParameter: name => name === 'operation' ? 'pool' : 70000 };
    run = () => new ProxyWorkbench().execute.call(context);
  } else if (which === 'gatewayCredThrow' || which === 'gatewayCredContinue') {
    context = {
      ...base,
      continueOnFail: () => which === 'gatewayCredContinue',
      getInputData: () => [{ json: {} }],
      getNodeParameter: name => name === 'operation' ? 'gateway'
        : name === 'authentication' ? 'gatewayPassword' : 8899,
      getCredentials: async () => { throw new Error('internal-secret-marker'); },
    };
    run = () => new ProxyWorkbench().execute.call(context);
  } else if (which === 'trigger') {
    context = { ...base, getMode: () => 'trigger',
                getNodeParameter: name => name === 'apiPort' ? 70000 : 5 };
    run = () => new ProxyWorkbenchTrigger().poll.call(context);
  } else if (which === 'runStatus') {
    context = { ...base, getCredentials: async () => ({
      apiPort: 8765, apiKey: 'test-key', collectionId: 'col', profileId: 'prof', profileRevision: 1, toolJobId: ''
    }) };
    run = () => new ProxyWorkbenchRunStatus().execute.call(context);
  } else {
    context = { ...base, getInputData: () => [{ json: {} }, { json: {} }], getNodeParameter: () => 'progress' };
    run = () => new ProxyWorkbenchChecks().execute.call(context);
  }
  try {
    const result = await run();
    process.stdout.write(JSON.stringify({ thrown: null, result }));
  } catch (error) {
    process.stdout.write(JSON.stringify({ thrown: error.name, message: error.message, options: error.options || null,
                                          node: error.node || null }));
  }
})();
""" % (str(NODE_FILE), str(CHECKS_FILE), str(TRIGGER_FILE), str(RUN_STATUS_FILE))


@unittest.skipUnless(NODE, 'Node.js is not installed')
class ErrorHints(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        module = Path(temp.name) / 'node_modules' / 'n8n-workflow'
        module.mkdir(parents=True)
        (module / 'index.js').write_text(STAND_IN, encoding='utf-8')
        cls.env = {k: os.environ[k] for k in ('PATH', 'SYSTEMROOT') if k in os.environ}
        cls.with_n8n = dict(cls.env, NODE_PATH=str(Path(temp.name) / 'node_modules'))

    def run_node(self, *args, env=None):
        process = subprocess.run([NODE, '-e', HARNESS, *args], capture_output=True, text=True, timeout=30,
                                 cwd=str(ROOT), env=env or self.with_n8n)
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def hints(self):
        return self.run_node('main', 'hints')

    def test_every_code_the_nodes_can_throw_has_a_hint(self):
        main, checks = NODE_FILE.read_text(encoding='utf-8'), CHECKS_FILE.read_text(encoding='utf-8')
        listed = re.search(r'const ERRORS = new Set\(\[(.*?)\]\);', main, re.S).group(1)
        codes = set(re.findall(r"'([a-z_]+)'", listed))
        codes |= set(re.findall(r"CheckError\('([a-z_]+)'", checks))
        codes |= {'invalid_transition', 'control_refused'}  # chosen by a conditional, not by a literal call
        self.assertGreater(len(codes), 25)
        hints = self.hints()
        self.assertEqual(sorted(codes - set(hints)), [])
        for code, text in hints.items():
            with self.subTest(code):
                self.assertTrue(text.endswith('.'), text)
                self.assertTrue(20 < len(text) <= 260, text)
                self.assertIn(code, codes)

    def test_main_node_throws_a_node_error_with_the_hint(self):
        result = self.run_node('main', 'run')
        self.assertEqual(result['thrown'], 'NodeOperationError')
        self.assertEqual(result['message'], 'invalid_port')
        self.assertEqual(result['options']['itemIndex'], 0)
        self.assertEqual(result['options']['description'], self.hints()['invalid_port'])
        self.assertEqual(result['node']['name'], 'Proxy Workbench')

    def test_checks_node_throws_a_node_error_with_the_hint(self):
        result = self.run_node('checks', 'run')
        self.assertEqual(result['thrown'], 'NodeOperationError')
        self.assertEqual(result['message'], 'single_item_required')
        self.assertEqual(result['options']['description'], self.hints()['single_item_required'])

    def test_trigger_node_throws_a_node_error_without_item_index(self):
        result = self.run_node('trigger', 'run')
        self.assertEqual(result['thrown'], 'NodeOperationError')
        self.assertEqual(result['message'], 'invalid_port')
        self.assertNotIn('itemIndex', result['options'])
        self.assertEqual(result['options']['description'], self.hints()['invalid_port'])
        self.assertEqual(result['node']['name'], 'Proxy Workbench')

    def test_run_status_tool_throws_a_node_error_with_the_hint(self):
        result = self.run_node('runStatus', 'run')
        self.assertEqual(result['thrown'], 'NodeOperationError')
        self.assertEqual(result['message'], 'invalid_job')
        self.assertEqual(result['options']['itemIndex'], 0)
        self.assertEqual(result['options']['description'], self.hints()['invalid_job'])

    def test_without_n8n_the_plain_code_is_still_the_message(self):
        main = self.run_node('main', 'run', env=self.env)
        checks = self.run_node('checks', 'run', env=self.env)
        trigger = self.run_node('trigger', 'run', env=self.env)
        run_status = self.run_node('runStatus', 'run', env=self.env)
        self.assertEqual((main['thrown'], main['message']), ('MonitorError', 'invalid_port'))
        self.assertEqual((checks['thrown'], checks['message']), ('Error', 'single_item_required'))
        self.assertEqual((trigger['thrown'], trigger['message']), ('MonitorError', 'invalid_port'))
        self.assertEqual((run_status['thrown'], run_status['message']), ('Error', 'invalid_job'))

    def test_credentials_point_at_the_guide(self):
        for name in ('ProxyWorkbenchGatewayApi', 'ProxyWorkbenchJobsApi'):
            source = (ROOT / 'credentials' / f'{name}.credentials.js').read_text(encoding='utf-8')
            self.assertRegex(source, r"documentationUrl = 'https://github\.com/DavidVoitenko/proxy-workbench/blob/main/docs/automation/n8n\.md'")

    def test_gateway_credential_failure_becomes_access_denied(self):
        failed = self.run_node('gatewayCredThrow', 'run')
        self.assertEqual(failed['thrown'], 'NodeOperationError')
        self.assertEqual(failed['message'], 'access_denied')
        self.assertEqual(failed['options']['itemIndex'], 0)
        self.assertEqual(failed['options']['description'], self.hints()['access_denied'])
        self.assertNotIn('internal-secret-marker', json.dumps(failed))

        continued = self.run_node('gatewayCredContinue', 'run')
        self.assertIsNone(continued['thrown'])
        self.assertEqual(continued['result'], [[{'json': {'error': 'access_denied'}, 'pairedItem': {'item': 0}}]])
        self.assertNotIn('internal-secret-marker', json.dumps(continued))

    def test_prototype_keys_never_leak_into_hint_description(self):
        result = self.run_node('main', 'protoHint')
        self.assertEqual(result['thrown'], 'NodeOperationError')
        self.assertEqual(result['message'], 'toString')
        self.assertNotIn('description', result['options'])
        self.assertEqual(result['options']['itemIndex'], 0)


if __name__ == '__main__':
    unittest.main()
