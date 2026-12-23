"""Small owner profiles produced offline from synthetic Workbench Clash exports."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.vpn import country_route_review, country_routes as vpn_country_routes
from proxy_workbench.vpn.clients import policy_review as device_policy_review, devices as vpn_devices
from proxy_workbench.network import router_profile
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network
from tests.vpn.clients.test_vpn_devices import CONSENT, PRIVATE, URIS


RULES = dict(schema=1, rules=[dict(match='private-site.invalid', action='allow'),
                              dict(match='restricted.invalid', action='block')])


class RouterProfile(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'private-input.yaml'
        self.out = self.home / 'private-output.yaml'
        self.pool = [parse_exit(uri, source=Source.OWNER_APPROVED) for uri in URIS]
        self.original = vpn_devices.render_clash(self.pool, destination_policy=RULES, **CONSENT).to_bytes()
        self.source.write_bytes(self.original)
        if os.name == 'posix':
            self.source.chmod(0o600)
        self.args = ['--input', str(self.source), '--output', str(self.out)]

    def assert_private(self, messages):
        for marker in (*PRIVATE, 'private-site.invalid', self.source.name, self.out.name,
                       str(self.home), 'exit-', 'secret-marker'):
            self.assertNotIn(marker, messages)

    def cli(self, *args, ok=False, confirm=True):
        stdout, stderr = io.StringIO(), io.StringIO()
        command = [*self.args, *(['--confirm-owner'] if confirm else []), *args]
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = router_profile.main(command)
        self.assert_private(stdout.getvalue() + stderr.getvalue())
        self.assertEqual(code, 0 if ok else 2)
        self.assertEqual((stderr if ok else stdout).getvalue(), '')
        report = json.loads((stdout if ok else stderr).getvalue())
        self.assertEqual(report['ok'], ok)
        return report

    def test_module_entry_to_private_file_preserves_rule_order_and_default(self):
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.router_profile',
                                 *self.args, '--confirm-owner', '--max-exits', '2'],
                                timeout=15, capture_output=True, text=True, check=False)
        self.assert_private(result.stdout + result.stderr)
        self.assertEqual((result.returncode, result.stderr), (0, ''))
        data = self.out.read_bytes()
        self.assertEqual(json.loads(result.stdout), dict(ok=True, exits=2, source_exits=4,
                                                         bytes=len(data), credentials=False))
        self.assertTrue(device_policy_review.verify(data, 'clash', RULES))
        expected = json.loads(vpn_devices.render_clash(self.pool, destination_policy=RULES).to_bytes())
        expected['proxies'] = expected['proxies'][:2]
        expected['proxy-groups'][0]['proxies'] = expected['proxy-groups'][0]['proxies'][:2]
        self.assertEqual(json.loads(data), expected)
        self.assertEqual(self.source.read_bytes(), self.original)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(self.out.stat().st_mode), 0o600)

    def test_credential_consent_no_overwrite_and_invalid_arguments_do_not_leak(self):
        self.cli(confirm=False)
        self.cli('--include-credentials')
        self.cli('--confirm-credentials')
        self.cli('--secret-marker', 'secret-marker')
        self.cli('--max-bytes', '0')
        self.cli('--max-exits', '31')
        self.assertFalse(self.out.exists())
        self.assertTrue(self.cli('--include-credentials', '--confirm-credentials', ok=True)['credentials'])
        self.assertEqual(self.out.read_bytes(), self.original)
        self.assertEqual(self.cli()['code'], 'output_exists')
        self.assertEqual(self.out.read_bytes(), self.original)
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertEqual(set(self.home.iterdir()), {self.source, self.out})

    def test_unrestricted_and_empty_policy_stay_distinct_even_with_byte_cap(self):
        for index, policy in enumerate((None, dict(schema=1, rules=[]))):
            original = vpn_devices.render_clash(self.pool, destination_policy=policy).to_bytes()
            self.source.write_bytes(original)
            self.out = self.home / f'out-{index}.yaml'
            self.args[-1] = str(self.out)
            self.cli('--max-bytes', '1')
            self.assertFalse(self.out.exists())
            result = self.cli('--max-bytes', str(len(original)-1), ok=True)
            data = self.out.read_bytes()
            self.assertLess(len(data), len(original))
            self.assertEqual(result['exits'], len(self.pool) - 1)
            self.assertEqual(json.loads(data)['rules'], json.loads(original)['rules'])

    def test_pinned_routes_keep_every_binding_or_refuse(self):
        routes = [(f'host{i}.invalid', member.id) for i, member in enumerate(self.pool)]
        data = vpn_country_routes.render('clash', self.pool, routes, **CONSENT).to_bytes()
        self.source.write_bytes(data)
        self.assertEqual(self.cli('--max-exits', '3')['code'], 'pinned_routes_exceed_limit')
        self.cli('--max-bytes', '1')
        self.assertFalse(self.out.exists())
        self.cli(ok=True)
        self.assertTrue(country_route_review.verify(self.out.read_bytes(), 'clash', self.pool, routes))
        self.assertEqual(self.source.read_bytes(), data)

    def test_extra_sources_and_routing_or_tls_changes_are_rejected(self):
        original = json.loads(self.original)
        for modify in (
            lambda doc: doc.update({'proxy-providers': {'remote': {'url': 'https://secret-marker.invalid'}}}),
            lambda doc: doc.update({'allow-lan': True}),
            lambda doc: doc['rules'].append('MATCH,DIRECT'),
            lambda doc: doc['rules'].insert(1, 'DOMAIN,example.invalid,DIRECT'),
            lambda doc: doc['proxy-groups'][0].update(type='url-test'),
            lambda doc: doc['proxies'][-1].update({'skip-cert-verify': True}),
            lambda doc: doc['proxies'][-1].update({'udp': True}),
        ):
            doc = deepcopy(original)
            modify(doc)
            self.source.write_text(json.dumps(doc))
            self.cli('--max-exits', '1')
            self.assertFalse(self.out.exists())
        self.source.write_bytes(b'{"mode":"rule",' + self.original[1:])
        self.cli()
        self.assertFalse(self.out.exists())

    def test_path_guards_and_failed_publish_do_not_modify_the_source(self):
        with patch.object(corporate_bundle, '_publish', side_effect=OSError('secret-marker')):
            self.cli()
        self.assertEqual(set(self.home.iterdir()), {self.source})
        self.args[-1] = str(self.source)
        self.cli()
        self.assertEqual(self.source.read_bytes(), self.original)
        if os.name == 'posix':
            self.out.symlink_to(self.source)
            self.args[-1] = str(self.out)
            self.cli()
            self.args[1] = str(self.out)
            self.args[-1] = str(self.home / 'unused.yaml')
            self.cli()
            self.assertFalse((self.home / 'unused.yaml').exists())
            self.assertEqual(self.source.read_bytes(), self.original)
