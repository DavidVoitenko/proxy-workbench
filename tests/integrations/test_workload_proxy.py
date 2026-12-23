"""Offline tests for workload_proxy generation, linting, manifest comparison, and Docker Compose config."""
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from proxy_workbench.integrations import workload_proxy as wp
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / 'examples' / 'workload-proxy'


class WorkloadProxyTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)

    def test_validation_rejects_credentials_external_hosts_cross_namespace_and_reserved_services(self):
        for bad_k8s_url in (
            'http://user:pass@gw.app-ns.svc.cluster.local:8899',
            'https://gw.app-ns.svc.cluster.local:8899',
            'socks5://gw.app-ns.svc.cluster.local:8899',
            'http://127.0.0.1:8899',
            'http://[::1]:8899',
            'http://localhost:8899',
            'http://gw.other-ns.svc.cluster.local:8899',
            'http://gw.other-ns.svc:8899',
            'http://proxy.example.com:8899',
            'http://169.254.169.254:80',
            'http://host.docker.internal:8899',
            'http://kubernetes.default.svc:443',
            'http://gw.app-ns.svc.cluster.local',
            'http://gw.app-ns.svc.cluster.local:8899/path',
            'http://$PROXY_HOST:8899',
        ):
            with self.assertRaises(wp.WorkloadProxyError, msg=bad_k8s_url):
                wp.validate_proxy_url(bad_k8s_url, mode='k8s', namespace='app-ns')

        self.assertEqual(
            wp.validate_proxy_url('http://workbench-gateway.app-ns.svc.cluster.local:8899', mode='k8s', namespace='app-ns'),
            ('http://workbench-gateway.app-ns.svc.cluster.local:8899', 'workbench-gateway.app-ns.svc.cluster.local', 8899),
        )

        for bad_compose_url in (
            'http://user:pass@gateway:8899',
            'http://proxy.example.com:8899',
            'http://10.0.0.5:8899',
            'http://169.254.169.254:80',
            'http://0.0.0.0:8899',
            'http://[::1:8899',
            'http://0xa9fea9fe:8899',
            'http://2852039166:8899',
            'http://host.docker.internal:8899',
            'http://localhost:8899',
            'http://${HOST}:8899',
        ):
            with self.assertRaises(wp.WorkloadProxyError, msg=bad_compose_url):
                wp.validate_proxy_url(bad_compose_url, mode='compose')

        self.assertEqual(
            wp.validate_proxy_url('http://127.0.0.1:8899', mode='compose'),
            ('http://127.0.0.1:8899', '127.0.0.1', 8899),
        )
        self.assertEqual(
            wp.validate_proxy_url('http://[::1]:8899', mode='compose'),
            ('http://[::1]:8899', '::1', 8899),
        )
        self.assertEqual(
            wp.validate_proxy_url('http://gateway:8899', mode='compose'),
            ('http://gateway:8899', 'gateway', 8899),
        )

        for ns in ('default', 'kube-system', 'kube-public', 'kube-node-lease', 'kyverno', 'Bad_NS', '*'):
            with self.assertRaises(wp.WorkloadProxyError, msg=ns):
                wp.validate_namespace(ns)

        for svc in wp.RESERVED_WORKBENCH_SERVICES:
            with self.assertRaises(wp.WorkloadProxyError, msg=svc):
                wp.validate_compose_services([svc])

        for bad_no_proxy in ('*', '*.internal', '169.254.169.254', 'host.docker.internal', 'http://localhost', 'user@host', '$VAR', '127.0.0.1;id'):
            with self.assertRaises(wp.WorkloadProxyError, msg=bad_no_proxy):
                wp.build_no_proxy(mode='compose', proxy_host='gateway', extra=[bad_no_proxy])

    def test_safe_file_io_rejects_symlinks_traversal_duplicate_keys_and_nan(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        real_file = home / 'real.json'
        real_file.write_text('{"a": 1}\n', encoding='utf-8')
        with self.assertRaises(wp.WorkloadProxyError) as existing:
            wp.write_yaml_json(real_file, {'a': 2})
        self.assertEqual(existing.exception.code, 'output_exists')
        self.assertEqual(wp.load_json_yaml(real_file), {'a': 1})
        symlink_file = home / 'link.json'
        symlink_file.symlink_to(real_file)

        with self.assertRaises(wp.WorkloadProxyError) as exc:
            wp.local_path(symlink_file)
        self.assertEqual(exc.exception.code, 'symlink_forbidden')

        with self.assertRaises(wp.WorkloadProxyError) as exc_trav:
            wp.local_path(str(home / '..' / home.name / 'real.json'))
        self.assertEqual(exc_trav.exception.code, 'invalid_path')

        dup_file = home / 'dup.yaml'
        dup_file.write_text('{"a": 1, "a": 2}\n', encoding='utf-8')
        with self.assertRaises(wp.WorkloadProxyError) as exc_dup:
            wp.load_json_yaml(dup_file)
        self.assertEqual(exc_dup.exception.code, 'duplicate_key')

        nan_file = home / 'nan.yaml'
        nan_file.write_text('{"a": NaN}\n', encoding='utf-8')
        with self.assertRaises(wp.WorkloadProxyError) as exc_nan:
            wp.load_json_yaml(nan_file)
        self.assertEqual(exc_nan.exception.code, 'invalid_json_constant')

    def test_kyverno_generation_and_lint_invariants(self):
        policy = wp.generate_kyverno_policy(
            namespace='team-apps',
            proxy_url='http://workbench-gw.team-apps.svc.cluster.local:8899',
            containers=['web', 'worker'],
            no_proxy=['.internal.local', '10.96.0.0/12'],
        )
        report = wp.lint_kyverno_policy(policy)
        self.assertTrue(report['ok'], report)
        self.assertEqual(report['errors'], [])
        self.assertEqual(report['warnings'], [])
        self.assertEqual(report['summary']['namespaces'], ['team-apps'])
        self.assertEqual(report['summary']['containers'], ['web', 'worker'])

        # Mutate individual safety invariants and verify the autonomous linter rejects each one.
        bad_cases = []

        p = copy.deepcopy(policy)
        p['spec']['background'] = True
        bad_cases.append(('background_must_be_false', p))

        p = copy.deepcopy(policy)
        p['spec']['mutateExistingOnPolicyUpdate'] = True
        bad_cases.append(('mutate_existing_must_be_false', p))

        p = copy.deepcopy(policy)
        p['metadata']['annotations'][wp.KYVERNO_AUTOGEN_ANNOTATION] = 'Deployment'
        bad_cases.append(('autogen_not_disabled', p))

        p = copy.deepcopy(policy)
        p['spec']['rules'][0]['match']['any'][0]['resources']['namespaces'] = ['*']
        bad_cases.append(('wildcard_namespace_forbidden', p))

        p = copy.deepcopy(policy)
        p['spec']['rules'][0]['match']['any'][0]['resources']['namespaceSelector'] = {}
        bad_cases.append(('missing_namespace_selector', p))

        p = copy.deepcopy(policy)
        p['spec']['rules'][0]['match']['any'][0]['resources']['selector'] = {}
        bad_cases.append(('missing_pod_selector', p))

        p = copy.deepcopy(policy)
        p['spec']['rules'][0]['mutate']['foreach'][0]['list'] = 'request.object.spec.initContainers'
        bad_cases.append(('forbidden_foreach_list', p))

        p = copy.deepcopy(policy)
        fe = p['spec']['rules'][0]['mutate']['foreach'][0]
        fe['patchesJson6902'] = fe['patchesJson6902'].replace('/env/-', '/image')
        bad_cases.append(('forbidden_container_mutation', p))

        p = copy.deepcopy(policy)
        fe = p['spec']['rules'][0]['mutate']['foreach'][0]
        fe['preconditions']['all'] = [
            item for item in fe['preconditions']['all'] if 'element.env[].name' not in item['key']
        ]
        bad_cases.append(('missing_existing_env_guard', p))

        p = copy.deepcopy(policy)
        fe = p['spec']['rules'][0]['mutate']['foreach'][0]
        patch = json.loads(fe['patchesJson6902'])
        patch[0]['value']['value'] = 'http://gw.other-ns.svc.cluster.local:8899'
        fe['patchesJson6902'] = json.dumps(patch)
        bad_cases.append(('cross_namespace_proxy_forbidden', p))

        p = copy.deepcopy(policy)
        fe = p['spec']['rules'][2]['mutate']['foreach'][0]
        patch = json.loads(fe['patchesJson6902'])
        patch[0]['value']['value'] = 'localhost'
        fe['patchesJson6902'] = json.dumps(patch)
        bad_cases.append(('missing_mandatory_no_proxy', p))

        p = copy.deepcopy(policy)
        fe = p['spec']['rules'][0]['mutate']['foreach'][1]
        fe['patchesJson6902'] = fe['patchesJson6902'].replace('/env', '/image')
        bad_cases.append(('unexpected_policy', p))

        p = copy.deepcopy(policy)
        p['spec']['rules'][0]['mutate']['foreach'][1]['preconditions']['all'].pop()
        bad_cases.append(('unexpected_policy', p))

        p = copy.deepcopy(policy)
        p['spec']['rules'] = p['spec']['rules'][:2]
        bad_cases.append(('missing_no_proxy_rule', p))

        p = copy.deepcopy(policy)
        p['spec']['rules'][0]['validate'] = {'message': 'nope'}
        bad_cases.append(('forbidden_rule_type', p))

        for expected_code, broken in bad_cases:
            res = wp.lint_kyverno_policy(broken)
            self.assertFalse(res['ok'], f'Expected failure {expected_code}')
            codes = {err['code'] for err in res['errors']}
            self.assertIn(expected_code, codes, f'Missing {expected_code} in {codes}')

    def test_compose_generation_and_lint_invariants(self):
        base = wp.load_json_yaml(EXAMPLES / 'compose.workloads.yaml')
        override = wp.generate_compose_override(
            proxy_url='http://gateway:8899',
            services=['app-clean', 'worker-partial', 'app-optout', 'app-already-set'],
            base_compose=base,
        )
        self.assertEqual(set(override['services'].keys()), {'app-clean', 'worker-partial'})
        self.assertEqual(
            set(override['services']['worker-partial']['environment'].keys()),
            {'HTTPS_PROXY', 'NO_PROXY'},
        )

        res = wp.lint_compose_override(override, base_compose=base)
        self.assertTrue(res['ok'], res)
        self.assertEqual(res['errors'], [])
        self.assertEqual(res['warnings'], [])

        # Standalone overrides cannot prove non-interference.
        standalone_no_noproxy = {'services': {'app-clean': {'environment': {'HTTP_PROXY': 'http://gateway:8899'}}}}
        standalone_lint = wp.lint_compose_override(standalone_no_noproxy)
        self.assertFalse(standalone_lint['ok'])
        self.assertEqual(standalone_lint['errors'][0]['code'], 'missing_base_compose')

        # Reserved Workbench services and interference checks must fail.
        for expected_code, broken, broken_base in (
            ('reserved_workbench_service', {'services': {'gateway': {'environment': {'HTTP_PROXY': 'http://gateway:8899', 'NO_PROXY': 'localhost,127.0.0.1,::1,gateway'}}}}, None),
            ('forbidden_service_keys', {'services': {'app-clean': {'ports': ['8080:8080'], 'environment': {'HTTP_PROXY': 'http://gateway:8899', 'NO_PROXY': 'localhost,127.0.0.1,::1,gateway'}}}}, base),
            ('unexpected_top_level_keys', {'networks': {}, 'services': {'app-clean': {'environment': {'HTTP_PROXY': 'http://gateway:8899', 'NO_PROXY': 'localhost,127.0.0.1,::1,gateway'}}}}, base),
            ('opted_out_service_targeted', {'services': {'app-optout': {'environment': {'HTTP_PROXY': 'http://gateway:8899', 'NO_PROXY': 'localhost,127.0.0.1,::1,gateway'}}}}, base),
            ('overwrites_existing_env', {'services': {'worker-partial': {'environment': {'HTTP_PROXY': 'http://gateway:8899', 'NO_PROXY': 'localhost,127.0.0.1,::1,gateway'}}}}, base),
        ):
            lint_res = wp.lint_compose_override(broken, base_compose=broken_base)
            self.assertFalse(lint_res['ok'], f'Expected {expected_code}')
            self.assertIn(expected_code, {e['code'] for e in lint_res['errors']})

    def test_docker_compose_config_quiet_and_workbench_compose_non_interference(self):
        docker_bin = shutil.which('docker')
        if not docker_bin:
            self.skipTest('Docker CLI unavailable')
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        base_file = EXAMPLES / 'compose.workloads.yaml'
        override_file = EXAMPLES / 'compose.proxy-override.yaml'
        env = {
            'PATH': os.environ['PATH'], 'HOME': str(home), 'DOCKER_CONFIG': str(home),
            'DOCKER_HOST': f'unix://{home}/absent.sock', 'COMPOSE_DISABLE_ENV_FILE': '1',
            'PROXY_WORKBENCH_API_TOKEN': 'fixture-api-token-for-config-check',
            'PROXY_WORKBENCH_GATEWAY_TOKEN': 'fixture-gateway-token-for-config-check',
        }
        plugin = shutil.which('docker-compose')
        if plugin:
            (home / 'config.json').write_text(json.dumps({'cliPluginsExtraDirs': [str(Path(plugin).parent)]}))
        cmd = [docker_bin, 'compose']
        if sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').exists():
            cmd[:0] = ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)']
        if subprocess.run([*cmd, 'version'], env=env, cwd=home, capture_output=True, check=False, timeout=20).returncode:
            self.skipTest('Docker Compose plugin unavailable')

        def config(*files, quiet=False):
            args = [arg for path in files for arg in ('-f', str(path))]
            flags = ['--quiet'] if quiet else ['--format', 'json']
            proc = subprocess.run([*cmd, *args, 'config', *flags], env=env, cwd=home, check=False,
                                  capture_output=True, text=True, timeout=20)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return proc

        config(base_file, override_file, quiet=True)
        merged_proc = config(base_file, override_file)
        merged = json.loads(merged_proc.stdout)
        svcs = merged['services']
        self.assertEqual(svcs['app-clean']['environment'], {
            'APP_MODE': 'demo',
            'HTTP_PROXY': 'http://gateway:8899',
            'HTTPS_PROXY': 'http://gateway:8899',
            'NO_PROXY': 'localhost,127.0.0.1,::1,gateway',
        })
        self.assertNotIn('environment', svcs['app-optout'])
        self.assertEqual(svcs['app-already-set']['environment'], {
            'HTTP_PROXY': 'http://custom-proxy:3128',
            'HTTPS_PROXY': 'http://custom-proxy:3128',
            'NO_PROXY': 'localhost,127.0.0.1,custom-proxy',
        })
        self.assertEqual(svcs['worker-partial']['environment'], {
            'HTTP_PROXY': 'http://custom-http:3128',
            'HTTPS_PROXY': 'http://gateway:8899',
            'NO_PROXY': 'localhost,127.0.0.1,::1,gateway',
        })

        # Verify joint merge with Proxy Workbench's own compose.yml leaves Workbench core services untouched.
        config(ROOT / 'compose.yml', base_file, override_file, quiet=True)
        wb_json = config(ROOT / 'compose.yml', base_file, override_file)
        wb_svcs = json.loads(wb_json.stdout)['services']
        for reserved in ('preflight', 'check', 'api', 'gateway'):
            env_map = wb_svcs[reserved].get('environment') or {}
            for proxy_key in ('HTTP_PROXY', 'HTTPS_PROXY', 'NO_PROXY', 'http_proxy', 'https_proxy', 'no_proxy'):
                self.assertNotIn(proxy_key, env_map)

        # Also validate a freshly generated temporary override via docker compose config --quiet.
        fresh_override = wp.generate_compose_override(
            proxy_url='http://127.0.0.1:8899',
            services=['app-clean', 'worker-partial'],
            base_compose=wp.load_json_yaml(base_file),
        )
        temp_override_path = home / 'compose.generated.yaml'
        wp.write_yaml_json(temp_override_path, fresh_override)
        config(base_file, temp_override_path, quiet=True)

    def test_compose_explicit_scope_and_opaque_inputs(self):
        opts = {'proxy_url': 'http://gateway:8899', 'services': ['app']}
        base = {'services': {'app': {}, 'other': {}}}
        override = wp.generate_compose_override(base_compose=base, **opts)
        self.assertEqual(list(override['services']), ['app'])
        for missing in (None, {'services': {'other': {}}}, dict(base, include=['unknown.yml']),
                        {'services': {'app': {}, 'other': {'extends': {'service': 'app'}}}}):
            with self.assertRaises(wp.WorkloadProxyError):
                wp.generate_compose_override(base_compose=missing, **opts)
            self.assertFalse(wp.lint_compose_override(override, base_compose=missing)['ok'])

        for opaque in ({'env_file': 'unknown.env'}, {'label_file': ['unknown.labels']},
                       {'labels': {wp.OPT_IN_KEY: '${OPT}'}}, {'environment': ['${ENV_VAR}=value']}):
            base['services']['app'] = opaque
            with self.assertRaises(wp.WorkloadProxyError):
                wp.generate_compose_override(base_compose=base, **opts)
            self.assertFalse(wp.lint_compose_override(override, base_compose=base)['ok'])
            partial = wp.generate_compose_override(base_compose=base, services=['other', 'app'], proxy_url=opts['proxy_url'])
            self.assertEqual(list(partial['services']), ['other'])
            result = wp.evaluate_compose(partial, base)['results'][0]
            self.assertEqual(result['classification'], 'opaque_service')
            self.assertFalse(result['injected'])

        for env in ({'http_proxy': None, 'APP_KEY': 'private-marker'}, ['HTTP_PROXY=private-marker', 'https_proxy']):
            base['services']['app'] = {'environment': env}
            partial = wp.generate_compose_override(base_compose=base, **opts)
            self.assertNotIn('HTTP_PROXY', partial['services']['app']['environment'])
            self.assertNotIn('private-marker', json.dumps(wp.evaluate_compose(partial, base)))
            self.assertFalse(wp.lint_compose_override(override, base_compose=base)['ok'])

    def test_legacy_kyverno_policies_remain_readable_with_warning(self):
        for selector in (None, {'app': 'gw'}):
            legacy = wp.generate_kyverno_policy(
                namespace='team-apps', proxy_url='http://gw.team-apps.svc:8899',
                containers=[] if selector else ['web'], gateway_selector=selector, _legacy=True,
            )
            report = wp.lint_kyverno_policy(legacy)
            self.assertTrue(report['ok'], report)
            self.assertEqual(report['warnings'][0]['code'], 'legacy_policy')
            pod = {'kind': 'Pod', 'metadata': {'namespace': 'team-apps'}}
            self.assertEqual(wp.evaluate_kyverno_pods(legacy, pod)['warnings'], report['warnings'])
            with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
                path = Path(folder) / 'legacy.yaml'
                wp.write_yaml_json(path, legacy)
                self.assertEqual(wp.main(['lint', '--strict', '--kyverno', str(path)]), 1)
            legacy['spec']['rules'][0]['mutate']['foreach'][0]['preconditions']['all'].pop()
            self.assertFalse(wp.lint_kyverno_policy(legacy)['ok'])

    def test_kyverno_static_scope_and_closed_template(self):
        policy = wp.load_json_yaml(EXAMPLES / 'kyverno-clusterpolicy.yaml')
        namespace = wp.load_json_yaml(EXAMPLES / 'k8s-namespace.yaml')
        _, ns_map = wp._collect_k8s_manifests(namespace)
        pod = wp.load_json_yaml(EXAMPLES / 'k8s-pods-comparison.yaml')['items'][0]
        self.assertEqual(wp.evaluate_kyverno_pods(policy, pod)['results'][0]['classification'], 'unmatched_namespace')
        container = pod['spec']['containers'][0]
        container['envFrom'] = [{'secretRef': {'name': 'opaque'}}]
        container['env'].append({'name': 'HTTP_PROXY', 'value': 'private-marker'})
        evaluation = wp.evaluate_kyverno_pods(policy, pod, namespaces_map=ns_map)
        self.assertNotIn('private-marker', json.dumps(evaluation))
        self.assertEqual(evaluation['results'][0]['classification'], 'env_from_skipped')
        self.assertFalse(evaluation['results'][0]['injected'])
        for rule in policy['spec']['rules']:
            self.assertEqual(rule['match']['any'][0]['resources']['operations'], ['CREATE'])
            conds = rule['mutate']['foreach'][0]['preconditions']['all']
            self.assertTrue(any('length(element.envFrom' in cond['key'] and cond['value'] == 0 for cond in conds))
            self.assertTrue(any('contains(split(' in cond['key'] for cond in conds))
        for change in ('annotation', 'envFrom', 'hostNetwork', 'extra_patch', 'allowlist'):
            broken = copy.deepcopy(policy)
            rule = broken['spec']['rules'][0]
            fe = rule['mutate']['foreach'][0]
            conditions = fe['preconditions']['all']
            if change == 'annotation':
                conditions[1]['key'] += ' || true'
            elif change == 'envFrom':
                del conditions[2]
            elif change == 'hostNetwork':
                rule['preconditions']['all'][0]['key'] = 'hostNetwork'
            elif change == 'extra_patch':
                fe['patchStrategicMerge'] = {'unexpected': True}
            else:
                conditions[0]['value'].append('other')
            self.assertFalse(wp.lint_kyverno_policy(broken)['ok'], change)
            with self.assertRaises(wp.WorkloadProxyError):
                wp.evaluate_kyverno_pods(broken, pod, namespaces_map=ns_map)

    def test_static_manifest_comparison_examples_and_host_network(self):
        policy = wp.load_json_yaml(EXAMPLES / 'kyverno-clusterpolicy.yaml')
        ns_doc = wp.load_json_yaml(EXAMPLES / 'k8s-namespace.yaml')
        pods_doc = wp.load_json_yaml(EXAMPLES / 'k8s-pods-comparison.yaml')
        _, ns_map = wp._collect_k8s_manifests(ns_doc)
        k8s_eval = wp.evaluate_kyverno_pods(policy, pods_doc, namespaces_map=ns_map)

        self.assertFalse(k8s_eval['namespace_label_assumed'])
        self.assertFalse(k8s_eval['engine_verification']['kyverno_cli_executed'])
        self.assertFalse(k8s_eval['engine_verification']['cluster_applied'])
        by_key = {(item['pod'], item['container']): item for item in k8s_eval['results']}
        self.assertEqual(by_key[('pod-clean', 'app')]['classification'], 'clean')
        self.assertEqual(by_key[('pod-clean', 'metrics')]['classification'], 'unmatched_container')
        self.assertEqual(by_key[('pod-opt-out', 'app')]['classification'], 'opt_out')
        self.assertEqual(by_key[('pod-unlabeled', 'app')]['classification'], 'opt_out')
        self.assertEqual(by_key[('pod-other-namespace', 'app')]['classification'], 'unmatched_namespace')
        self.assertEqual(by_key[('pod-already-set', 'app')]['classification'], 'already_set')
        self.assertEqual(by_key[('pod-partial-already-set', 'worker')]['classification'], 'partial_already_set')
        self.assertEqual(
            set(by_key[('pod-partial-already-set', 'worker')]['injected'].keys()),
            {'HTTPS_PROXY', 'NO_PROXY'},
        )

        # Verify hostNetwork pods are skipped even when labeled.
        host_pod = {
            'apiVersion': 'v1',
            'kind': 'Pod',
            'metadata': {
                'name': 'pod-hostnet',
                'namespace': 'workbench-workloads',
                'labels': {wp.OPT_IN_KEY: wp.OPT_IN_VALUE},
                'annotations': {wp.CONTAINERS_ANNOTATION: 'app'},
            },
            'spec': {'hostNetwork': True, 'containers': [{'name': 'app', 'image': 'alpine:3.20'}]},
        }
        host_eval = wp.evaluate_kyverno_pods(policy, host_pod, namespaces_map=ns_map)
        self.assertEqual(host_eval['results'][0]['classification'], 'host_network_skipped')

        base_compose = wp.load_json_yaml(EXAMPLES / 'compose.workloads.yaml')
        override_compose = wp.load_json_yaml(EXAMPLES / 'compose.proxy-override.yaml')
        compose_eval = wp.evaluate_compose(override_compose, base_compose)
        svc_map = {item['service']: item for item in compose_eval['results']}
        self.assertEqual(svc_map['app-clean']['classification'], 'clean')
        self.assertEqual(svc_map['app-optout']['classification'], 'opt_out')
        self.assertEqual(svc_map['app-already-set']['classification'], 'already_set')
        self.assertEqual(svc_map['worker-partial']['classification'], 'partial_already_set')

    def test_cli_parser_main_output_and_exit_codes(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        out_k8s = home / 'policy.yaml'
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            rc = wp.main([
                'k8s',
                '--namespace', 'workbench-workloads',
                '--proxy-url', 'http://workbench-gateway.workbench-workloads.svc.cluster.local:8899',
                '--container', 'app',
                '--container', 'worker',
                '--output', str(out_k8s),
            ])
        self.assertEqual(rc, 0, stderr.getvalue())
        receipt = json.loads(stdout.getvalue())
        self.assertTrue(receipt['ok'])
        self.assertEqual(out_k8s.read_text(encoding='utf-8'), (EXAMPLES / 'kyverno-clusterpolicy.yaml').read_text(encoding='utf-8'))

        # Standalone overrides are rejected, even when syntactically valid.
        warn_file = home / 'warn.yaml'
        warn_file.write_text(
            json.dumps({'services': {'app-clean': {'environment': {'HTTP_PROXY': 'http://gateway:8899'}}}}),
            encoding='utf-8',
        )
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            rc_strict = wp.main(['lint', '--strict', '--compose', str(warn_file)])
        self.assertEqual(rc_strict, 1)
        self.assertFalse(json.loads(stdout.getvalue())['ok'])

        # Validation error exits 2 without echoing secret tokens.
        stderr = io.StringIO()
        with redirect_stderr(stderr):
            rc_bad = wp.main(['compose', '--base-compose', str(EXAMPLES / 'compose.workloads.yaml'),
                              '--proxy-url', 'http://user:supersecret@gateway:8899', '--service', 'app-clean'])
        self.assertEqual(rc_bad, 2)
        self.assertNotIn('supersecret', stderr.getvalue())

        # Invalid CLI arguments exit 2 via custom _Parser without echoing arguments.
        stderr = io.StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit) as sys_exc:
            wp.main(['--unknown-secret-flag=secretvalue'])
        self.assertEqual(sys_exc.exception.code, 2)
        self.assertNotIn('secretvalue', stderr.getvalue())

    def test_shipped_examples_parity_and_no_personal_paths(self):
        expected_policy = wp.render_yaml_json(
            wp.generate_kyverno_policy(
                namespace='workbench-workloads',
                proxy_url='http://workbench-gateway.workbench-workloads.svc.cluster.local:8899',
                containers=['app', 'worker'],
            )
        )
        self.assertEqual((EXAMPLES / 'kyverno-clusterpolicy.yaml').read_text(encoding='utf-8'), expected_policy)

        base_compose = wp.load_json_yaml(EXAMPLES / 'compose.workloads.yaml')
        expected_override = wp.render_yaml_json(
            wp.generate_compose_override(
                proxy_url='http://gateway:8899',
                services=['app-clean', 'worker-partial', 'app-optout', 'app-already-set'],
                base_compose=base_compose,
            )
        )
        self.assertEqual((EXAMPLES / 'compose.proxy-override.yaml').read_text(encoding='utf-8'), expected_override)

        for path in [ROOT / 'proxy_workbench' / 'integrations/workload_proxy.py', ROOT / 'docs' / 'gateway/workload-proxy.md', *EXAMPLES.glob('*.yaml')]:
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('/Users/', text, f'Personal path leaked into {path}')
            self.assertNotIn('/home/', text, f'Personal path leaked into {path}')
