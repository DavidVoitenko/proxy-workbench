"""Approved synthetic PAC to destination-only group JSON, without network I/O."""
import hashlib
import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from proxy_workbench.gateway import group_ports
from proxy_workbench.base import maintenance, route_policy
from tests.support.offline_guard import offline_network

SOURCE = '''const P = "PROXY proxy.example:8080";
function FindProxyForURL(u, h) {
    const ONE = "one.example";
    if (ONE === h || h == "other.example") return P;
    else if (dnsDomainIs(h, "Apps.Example")) return P;
    if (dnsDomainIs(h, ".docs.example")) return P;
    if (shExpMatch(h, "*.web.example")) return P;
}
'''
URLS = '''https://ONE.example:9443/secret-path

http://other.example/
https://apps.example/
https://nested.a.apps.example/
https://notapps.example/
https://docs.example/
https://a.docs.example/
https://web.example/
https://a.web.example/
https://a.web.example/
'''


class PACDestinationTests(unittest.TestCase):
    def setUp(self):
        self.guard = self.enterContext(offline_network())
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.home / 'source.pac'
        self.urls = self.home / 'urls.txt'
        self.output = self.home / 'rules.json'
        self.urls.write_text(URLS, encoding='utf-8')
        self.args = self.prepare(SOURCE)

    def tearDown(self):
        self.guard.collect_children()
        self.assertEqual(self.guard, [])

    def prepare(self, source, proxy='http://proxy.example:8080'):
        self.source.write_bytes(source.encode())
        return ['from-pac', '--pac', str(self.source), '--urls-file', str(self.urls),
                '--approved-proxy', proxy, '--confirm-sha256', hashlib.sha256(source.encode()).hexdigest()]

    def cli(self, *args, error=False):
        result = subprocess.run([sys.executable, '-m', 'proxy_workbench.route_policy', *map(str, args)],
                                cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, timeout=15, check=False)
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr)
        self.assertEqual(result.stdout if error else result.stderr, '')
        return json.loads(result.stderr if error else result.stdout)

    def local(self, args, error=None):
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected socket')), \
                patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')), \
                redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = route_policy.main(list(map(str, args)))
        self.assertEqual(status, 2 if error else 0, err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            self.assertEqual(json.loads(err.getvalue()), {'error': error})
            self.assertFalse(self.output.exists())
        else:
            return json.loads(out.getvalue())

    def test_preview_save_and_import_only_reviewed_bytes_on_stopped_group(self):
        manager = group_ports.GroupPorts(self.home)
        self.addCleanup(manager.close)
        group_id = manager.action({'action': 'save', 'name': 'Test', 'port': 8981})['groups'][0]['id']
        before = manager.path.read_bytes()
        group = ['--data', self.home, '--group', group_id]
        preview = self.cli(*self.args)
        self.assertFalse(self.output.exists())
        self.assertFalse(preview['applied'] or preview['saved'] or preview['upstream_pinned'])
        for marker in ('example', 'secret-path', str(self.home), 'PROXY'):
            self.assertNotIn(marker, json.dumps(preview))
        self.assertEqual([row['input_line'] for row in preview['rows']], [1, *range(3, 12)])
        self.assertEqual([row['rule'] for row in preview['rows']], [1, 2, 3, 4, None, None, 5, None, 6, 6])
        self.assertEqual([row['pac_rule_line'] for row in preview['rows']], [4, 4, 5, 5, None, None, 6, None, 7, 7])
        pin = ['--confirm-policy-sha256', preview['policy_sha256']]
        save = [*self.args, '--save-destinations', self.output, *pin]
        self.assertEqual(self.cli(*save), dict(preview, saved=True))
        raw = self.output.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), preview['policy_sha256'])
        names = ('one.example', 'other.example', 'apps.example', '*.apps.example', '*.docs.example', '*.web.example')
        expected = {'schema': 1, 'rules': [{'match': name, 'action': 'allow'} for name in names]}
        self.assertEqual(json.loads(raw), expected)
        self.assertEqual(self.cli(*save, error=True)['error'], 'file_error')
        self.assertEqual(self.output.read_bytes(), raw)
        apply = ['import', self.output, *group, *pin]
        self.output.write_bytes(raw + b' ')
        self.assertEqual(self.cli(*apply, error=True)['error'], 'policy_pin_mismatch')
        self.output.write_bytes(raw)
        with maintenance.exclusive_lock(self.home / 'gui-instance.lock'):
            self.assertEqual(self.cli(*apply, error=True)['error'], 'gui_or_manager_busy')
        self.assertEqual(manager.path.read_bytes(), before)
        self.assertEqual(self.cli(*apply), {'saved': True, 'rule_count': 6})
        self.assertEqual(self.cli('dry-run', 'nested.a.apps.example', *group)['action'], 'allow')
        self.assertEqual(self.cli('dry-run', 'docs.example', *group)['reason'], 'default_block')
        reopened = group_ports.GroupPorts(self.home)
        self.addCleanup(reopened.close)
        self.assertFalse(reopened.status()['groups'][0]['running'])
        self.assertEqual(reopened.action({'action': 'policy-get', 'id': group_id})['policy'], expected)

    def test_refuse_changed_pac_or_unconfirmed_json_before_save(self):
        pin = self.local(self.args)['policy_sha256']
        save = [*self.args, '--save-destinations', self.output]
        self.local(save, 'policy_pin_required')
        self.local([*save, '--confirm-policy-sha256', '0' * 64], 'policy_pin_mismatch')
        self.source.write_bytes(SOURCE.encode() + b' ')
        self.local([*save, '--confirm-policy-sha256', pin], 'pac_pin_mismatch')

    def test_entire_program_must_be_representable_including_unsampled_branches(self):
        for clause, error in (
            ('if (h === "never.example") return "DIRECT";', 'direct_not_allowed'),
            ('return "DIRECT";', 'direct_not_allowed'),
            ('if (false) { if (false) return "DIRECT"; }', 'direct_not_allowed'),
            ('return P;', 'unconditional_proxy_not_representable'),
            ('if (h === "never.example") return "HTTPS proxy.example:8080";', 'proxy_not_approved'),
            ('if (h === "never.example") return "PROXY other.example:80";', 'proxy_not_approved'),
            ('if (h === "never.example") return "PROXY p.example:80; DIRECT";', 'multiple_routes_forbidden'),
            ('if (shExpMatch(u, "https://one.example/*")) return P;', 'unsupported_destination_condition'),
            ('if (h !== "one.example") return P;', 'unsupported_destination_condition'),
            ('if (h === u) return P;', 'unsupported_destination_condition'),
            ('if (isPlainHostName(h)) return P;', 'unsupported_destination_condition'),
            ('if (dnsResolve(h)) return P;', 'unsupported_function'),
            ('if (shExpMatch(h, "*one.example")) return P;', 'unsupported_destination_name'),
            ('if (dnsDomainIs(h, "azure.com")) return P;', 'unsupported_destination_name'),
            ('if (h === "never.example") {if (h === "a.example") return P;}', 'unsupported_destination_branch'),
        ):
            with self.subTest(clause=clause):
                args = self.prepare(SOURCE.rsplit('}', 1)[0] + clause + '}')
                self.local([*args, '--save-destinations', self.output], error)

    def test_no_normalization_broadening_or_local_targets(self):
        for name in ('ONE.example', 'one.example.', '127.0.0.1', 'intranet', 'host.local', 'foo.internal',
                     'metadata.azure.com', 'single', '*.wild.example', 'foo.svc', '172.16.0.1', '::1'):
            with self.subTest(name=name):
                self.local(self.prepare(SOURCE.replace('one.example', name)), 'unsupported_destination_name')
        self.local(self.prepare(SOURCE, 'http://localhost:8080'), 'unsupported_proxy_name')
        self.local(self.prepare(SOURCE, 'http://name:secret@proxy.example:8080'), 'proxy_credentials_forbidden')
        for url, code in [('https://user:secret@one.example/', 'url_credentials_forbidden'),
                          ('https://host.local/', 'unsupported_destination_name'),
                          ('https://one.example/?secret', 'invalid_target')]:
            self.urls.write_text(URLS + url, encoding='utf-8')
            self.local(self.args, code)

    def test_group_sensitive_floor_applies_even_to_approved_match(self):
        args = self.prepare(SOURCE.replace('one.example', 'gmail.com').replace('PROXY', 'HTTPS'),
                            'https://proxy.example:8080')
        self.urls.write_text('https://gmail.com/', encoding='utf-8')
        self.assertEqual(self.local(args)['rows'], [
            {'input_line': 1, 'pac_rule_line': 4, 'action': 'block', 'rule': None, 'reason': 'personal_only'}])

    def test_refuse_duplicate_options_and_preserve_redaction(self):
        for args in (['--approved-proxy', 'http://user:secret@proxy.example:8080'],
                     ['--confirm-sha256', 'secret'], ['--unknown', 'secret']):
            with self.subTest(option=args[0]), redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
                route_policy.main([*self.args, *args])
            self.assertNotIn('secret', err.getvalue())
            self.assertNotIn(str(self.home), err.getvalue())

    def test_new_file_must_be_local(self):
        pin = self.local(self.args)['policy_sha256']
        for target in ('relative.json', 'https://secret.example/data', self.home / '..' / self.home.name / 'out'):
            self.local([*self.args, '--save-destinations', target, '--confirm-policy-sha256', pin],
                       'local_output_required')

    def test_rule_limit_applies_after_suffix_expansion(self):
        source = 'function FindProxyForURL(u,h) {\n' + ''.join(
            f'if (dnsDomainIs(h, "a{i}.example")) return "PROXY proxy.example:8080";\n'
            for i in range(129)) + '}'
        self.local(self.prepare(source), 'invalid_policy')
