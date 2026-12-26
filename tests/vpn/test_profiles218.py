"""Profile consumption, including an opt-in three-client Linux interoperability test."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.vpn.devices import bundle_check as checker
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn import distribution as vpn_distribution, exits as vpn_exits
from tests.project import test_mobileclient215 as mobile


class Imports(unittest.TestCase):
    def cli(self, *args, error=False):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main([*self.base, *args])
        self.assertEqual(err.getvalue(), '')
        for marker in ('PRIVATE', '.invalid', str(self.home)):
            self.assertNotIn(marker, out.getvalue())
        reply = json.loads(out.getvalue())
        self.assertEqual(code, 2 if error else 0, reply)
        return reply

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.output = self.home / 'bundle'
        self.source = self.home / 'PRIVATE-file'
        self.source.write_text('https://PRIVATE-login:PRIVATE-password@private-host.invalid:8443\n'
                               'http://other.invalid:80\nsocks5://third.invalid:1080\n', newline='\n')
        self.source.chmod(0o600)
        self.base = ['device-bundle', '--input', str(self.source), '--input-format', 'links',
                     '--output', str(self.output), '--confirm-owner', '--include-credentials',
                     '--confirm-credentials']

    def test_structured_policy_and_remote_dns_blocked_before_launch(self):
        args = ['--client', 'hiddify']
        self.assertEqual(self.cli(*args, error=True)['code'], 'missing_client_pin')
        args.extend(['--check-client', 'hiddify', str(self.home / 'absent'), '0' * 64, '--confirm-client-check'])
        for flag in ('--confirm-running-exchange', '--confirm-loopback-check'):
            self.assertEqual(self.cli(*args, flag, error=True)['code'], 'hiddify_exchange_unsupported')
        if os.name == 'nt' and sys.version_info < (3, 13):
            self.assertEqual(self.cli(*args, error=True)['code'], 'private_storage_unavailable')
            return
        self.source.write_bytes(b'socks5h://host.invalid:1080\n')
        node = vpn_exits.parse_exit('https://private-host.invalid:8443', source=vpn_exits.Source.OWNER_APPROVED)
        for kind, reason in [('links', 'remote_dns_marker_not_representable'),
                             ('clash', 'udp_policy_not_representable'), ('sing-box', 'unsupported_policy')]:
            if kind != 'links':
                policy = dict(schema=1, rules=[]) if kind == 'sing-box' else None
                self.source.write_bytes(vpn_devices.RENDERERS[kind]([node], destination_policy=policy).to_bytes())
                self.base[4] = kind
            plan = self.cli(*args)
            row, = plan['clients']
            self.assertEqual(row['rejected'], {reason: [1]})
            self.assertEqual(row['client_check']['status'], 'not_run')
            self.assertIsNone(plan['confirmation'])

    def test_import_must_preserve_exact_records_and_tls(self):
        row = dict(tag='one', type='http', server='private-host.invalid', server_port=8443,
                   username='PRIVATE-login', password='PRIVATE-password', tls=dict(enabled=True))
        data = self.source.read_bytes().splitlines(keepends=True)[0]
        self.source.write_text(json.dumps(dict(outbounds=[row])))
        checker._verify_hiddify(self.source, data)
        for records in [[], [row, row], [dict(row, server_port=443)], [dict(row, password='other')],
                        [dict(row, tls={})], [dict(row, tls=dict(enabled=1))],
                        [dict(row, tls=dict(enabled=True, insecure=True))], [dict(row, detour='other')]]:
            self.source.write_text(json.dumps(dict(outbounds=records)))
            with self.assertRaisesRegex(vpn_exits.VpnError, '^import_mismatch$'):
                checker._verify_hiddify(self.source, data)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_HIDDIFY_600')
                         and os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX_BETA'),
                         'requires the old and prerelease Linux ARM64 executables')
    def test_pinned_old_and_beta_clients_do_not_receive_profile(self):
        if sys.platform != 'linux' or os.geteuid() == 0 or os.listdir('/sys/class/net') != ['lo']:
            self.fail('requires an isolated loopback-only Linux guest')
        plan = self.cli('--confirm-client-check', '--client', 'hiddify', '--check-client', 'hiddify',
                        os.environ['PROXY_WORKBENCH_TEST_HIDDIFY_600'],
                        '2d9a3ff1892ac22a72317db986e38cdce081cbb086e85d9e87467aaaaf6fddbb',
                        '--client', 'sing-box@1.15.0', '--check-client', 'sing-box@1.15.0',
                        os.environ['PROXY_WORKBENCH_TEST_SING_BOX_BETA'],
                        'cb1cd0268c4f82f391a159b100d1afa2c24b67729d756ee6f199d430e4f2e320')
        old, beta = [row['client_check'] for row in plan['clients']]
        self.assertEqual((old['installed_version'], old['status'], old['compatibility']),
                         ('6.0.0', 'version_too_old', 'incompatible'))
        self.assertEqual((beta['installed_version'], beta['status'], beta['compatibility']),
                         (None, 'invalid_version', 'unverified'))
        self.assertIsNone(plan['confirmation'])
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(mobile._HIDDIFY and os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
                         and os.environ.get('PROXY_WORKBENCH_TEST_SING_BOX'),
                         'requires the three pinned clients in a loopback-only Linux guest')
    def test_pinned_clients_publish_recheck_and_refuse_policy_loss(self):
        mobile.HiddifySubscriptions.setUpClass()
        server = self.home / 'core'
        vpn_distribution.install(server, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, digest, release = vpn_distribution.resolve_pinned(server)
        self.assertEqual(release, 'v1.19.36')
        programs = [('clash', 'mihomo', '1.19.36', str(binary), digest),
                    ('hiddify', 'hiddify-core', '6.1.0', mobile._HIDDIFY, mobile._SHA256),
                    ('sing-box@1.14.11', 'sing-box', '1.14.11', os.environ['PROXY_WORKBENCH_TEST_SING_BOX'],
                     'c7abde4741ec364851f78105efdc369a9abc3f5cd91fb726ee26ae165ae412ef')]
        checks = ['--confirm-client-check', '--server-data', str(server)]
        export = ['--with-manifest']
        for target, name, minimum, path, sha in programs:
            export.extend(['--client', target])
            checks.extend(['--check-client', target, path, sha, '--minimum-client', target, minimum,
                           '--server-minimum', name, minimum])
        plan = self.cli(*export, *checks)
        self.assertEqual([row['client_check']['status'] for row in plan['clients']], ['passed'] * 3)
        self.assertEqual(plan['server_source'], 'installed_core')
        self.assertTrue(self.cli(*export, *checks, '--confirm', plan['confirmation'])['written'])
        saved = self.output / 'hiddify.txt'
        self.assertCountEqual(saved.read_bytes().splitlines(), self.source.read_bytes().splitlines())
        # Reproduce the upstream false positive on the exact approved structured files.
        for filename in ('sing-box-1.14.11.json', 'personal-device.yaml'):
            result = subprocess.run([mobile._HIDDIFY, 'parse', str(self.output / filename), '-o', 'import.json'],
                                    cwd=self.home, env={'HOME': str(self.home), 'TMPDIR': str(self.home)},
                                    capture_output=True, timeout=10, umask=0o077)
            self.assertEqual(result.returncode, 0)
            parsed = json.loads((self.home / 'import.json').read_bytes())
            self.assertFalse(parsed.get('route', {}).get('rules'))
            (self.home / 'import.json').unlink()
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials', '--reissue', str(self.home / 'new')]
        stale = checks.copy()
        stale[stale.index('hiddify-core') + 1] = '6.1.1'
        denied = self.cli(*stale, error=True)
        self.assertEqual(denied['code'], 'client_incompatible')
        self.assertEqual(denied['clients'][1]['client_check']['status'], 'version_too_old')
        self.assertFalse((self.home / 'new').exists())
        reissue = self.cli(*checks)
        self.assertTrue(self.cli(*checks, '--confirm', reissue['confirmation'])['written'])
        self.assertEqual(saved.read_bytes(), (self.home / 'new' / 'hiddify.txt').read_bytes())
