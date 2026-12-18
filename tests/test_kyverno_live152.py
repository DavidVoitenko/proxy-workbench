"""Opt-in local Kyverno CLI integration. No registry, cluster, kubeconfig or YAML library."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples' / 'workload-proxy'
KYVERNO = os.environ.get('PROXY_WORKBENCH_TEST_KYVERNO')
NS = 'workbench-workloads'
GATEWAY = 'http://workbench-gateway.workbench-workloads.svc:8899'
OPT_IN = 'proxy-workbench.local/workload-proxy'
NAMES = 'proxy-workbench.local/proxy-containers'


def example(name):
    return json.loads((EXAMPLES / name).read_text(encoding='utf-8'))


@unittest.skipUnless(KYVERNO, 'Set PROXY_WORKBENCH_TEST_KYVERNO to a verified local Kyverno CLI')
class KyvernoCliTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(Path(KYVERNO).is_absolute())
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        home = self.folder / 'home'
        home.mkdir()
        self.env = {'HOME': str(home), 'TMPDIR': str(self.folder), 'PYTHONDONTWRITEBYTECODE': '1',
                    'PYTHONUTF8': '1', 'PROXY_WORKBENCH_SYSTEM_PROXY': '0'}
        self.maxDiff = None

    def execute(self, command, expected=0):
        if sys.platform == 'darwin':
            command = ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)', *command]
        result = subprocess.run(command, cwd=ROOT, env=self.env, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
        return result

    def workbench(self, *args, expected=0):
        return self.execute([sys.executable, '-m', 'proxy_workbench', 'workload-proxy', *args], expected)

    def verify(self, pods, *scope, enabled=True):
        policy = self.folder / 'policy.yaml'
        create = ['k8s', '--namespace', NS, '--proxy-url', GATEWAY, '--output', policy, *scope]
        self.workbench(*create)
        self.workbench('lint', '--strict', '--kyverno', policy)
        original = policy.read_bytes()
        conflict = self.workbench(*create, '--no-proxy', 'other', expected=2)
        self.assertEqual(json.loads(conflict.stderr)['code'], 'output_exists')
        self.assertEqual(policy.read_bytes(), original)

        namespace = example('k8s-namespace.yaml')
        if not enabled:
            namespace['metadata']['labels'][OPT_IN] = 'disabled'
        ns_file = self.folder / 'namespace.yaml'
        ns_file.write_text(json.dumps(namespace), encoding='utf-8')
        values = self.folder / 'values.yaml'
        values.write_text(json.dumps({
            'apiVersion': 'cli.kyverno.io/v1alpha1', 'kind': 'Values', 'metadata': {'name': 'inputs'},
            'namespaceSelector': [namespace['metadata']],
        }), encoding='utf-8')
        source = self.folder / 'pods'
        source.mkdir()
        resources = []
        for pod in pods:
            path = source / (pod['metadata']['name'] + '.yaml')
            path.write_text(json.dumps(pod), encoding='utf-8')
            resources.extend(['--pods', path])
        report = self.workbench('evaluate', '--kyverno', policy, '--namespace-manifest', ns_file, *resources)
        injected = {(row['pod'], row['container']): row['injected']
                    for row in json.loads(report.stdout)['results']}

        first, second = self.folder / 'first', self.folder / 'second'
        for inputs, outputs in ((source, first), (first, second)):
            outputs.mkdir()
            self.execute([KYVERNO, 'apply', policy, '-r', inputs, '-f', values, '-o', outputs])
            self.assertEqual(len(list(outputs.glob('*.yaml'))), len(pods))
        for pod in pods:
            name = pod['metadata']['name']
            file = name + '-mutated.yaml'
            with self.subTest(pod=name):
                self.assertEqual((first / file).read_bytes(), (second / file).read_bytes())
                # Use Kyverno itself to read the YAML emitted by apply.
                out = self.execute([KYVERNO, 'jp', 'query', '-i', first / file, '-c', '@'])
                actual = json.loads(out.stdout.splitlines()[-1])
                expected = copy.deepcopy(pod)
                for container in expected['spec']['containers']:
                    for key, value in injected[name, container['name']].items():
                        container.setdefault('env', []).append({'name': key, 'value': value})
                self.assertEqual(actual, expected)
        return {key: set(value) for key, value in injected.items() if value}

    def test_explicit_scope(self):
        pods = example('k8s-pods-comparison.yaml')['items']
        mixed = copy.deepcopy(pods[0])
        mixed['metadata'].update(name='mixed', annotations={NAMES: 'app,worker,metrics'})
        app, metrics = mixed['spec']['containers']
        app['env'].append({'name': '*', 'value': 'literal'})
        mixed['spec']['containers'] = [metrics, app, {
            'name': 'worker', 'image': 'alpine:3.20', 'envFrom': [{'configMapRef': {'name': 'local'}}],
        }]
        mixed['spec']['initContainers'] = [{'name': 'setup', 'image': 'alpine:3.20'}]
        host = copy.deepcopy(mixed)
        host['metadata']['name'] = 'host'
        host['spec']['hostNetwork'] = True
        variables = {'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY'}
        self.assertEqual(self.verify([*pods, mixed, host], '--container', 'app', '--container', 'worker'), {
            ('pod-clean', 'app'): variables, ('mixed', 'app'): variables,
            ('pod-partial-already-set', 'worker'): {'HTTPS_PROXY', 'NO_PROXY'},
        })

    def test_namespace_scope(self):
        reports, gateway = example('k8s-namespace-pods.yaml')['items']
        partial = copy.deepcopy(reports)
        partial['metadata'].update(name='partial', annotations={NAMES: 'metrics'})
        partial['spec']['containers'][1]['env'].extend([
            {'name': 'HTTP_PROXY', 'value': 'custom'}, {'name': 'http_proxy', 'value': 'other'},
        ])
        disabled = copy.deepcopy(reports)
        disabled['metadata'].update(name='disabled', labels={OPT_IN: 'disabled'})
        scope = ['--namespace-wide', '--gateway-service', EXAMPLES / 'k8s-gateway-service.yaml']
        conflict = self.folder / 'conflict.yaml'
        mismatch = self.workbench('k8s', '--namespace', NS, '--proxy-url', GATEWAY.replace('8899', '8898'),
                                  '--output', conflict, *scope, expected=2)
        self.assertEqual(json.loads(mismatch.stderr)['code'], 'invalid_gateway_service')
        self.assertFalse(conflict.exists())
        self.assertEqual(self.verify([reports, gateway, partial, disabled], *scope), {
            ('reports', 'worker'): {'HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY'},
            ('reports', 'metrics'): {'HTTP_PROXY', 'HTTPS_PROXY'},
            ('partial', 'metrics'): {'HTTPS_PROXY'},
        })

    def test_disabled_namespace(self):
        pods = example('k8s-namespace-pods.yaml')['items']
        self.assertEqual(self.verify(pods, '--namespace-wide', '--gateway-service',
                                     EXAMPLES / 'k8s-gateway-service.yaml', enabled=False), {})
