"""Check owner status and CLI together without issuing links or opening listeners."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import vpn_subscription as subs, vpn_subscription_compat as compat


class SubscriptionCompatibility(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.devices = self.home / 'devices.json'
        self.server = self.home / 'server.json'
        self.rows = []
        self.store = dict(grants=self.rows, clock_rollback=False)
        self.owner = subs.Subscriptions(SimpleNamespace(path=self.home / 'desk'))
        self.owner._store = SimpleNamespace(status=lambda: self.store)
        self.policy = dict(schema=1, serverVersion='1.19.35',
                           minClientVer={'sing-box': '1.13.0', 'mihomo': '1.19.35'})
        self.save(self.server, self.policy)
        self.base = ['--devices', str(self.devices), '--server-requirements', str(self.server)]
        self.enterContext(patch('socket.socket', side_effect=AssertionError('socket opened')))
        self.enterContext(patch('socket.getaddrinfo', side_effect=AssertionError('name lookup')))

    @staticmethod
    def save(path, data):
        path.touch(mode=0o600)
        path.write_text(json.dumps(data), encoding='utf-8')

    def add(self, kind, *, scope='claimed', state='active', client=None):
        key = 'grt_' + f'{len(self.rows):024x}'
        grant = dict(id=key, state=state, selection=[], expires_at=int(time.time()) + 3600,
                     device_name='private label', secret='https://secret.invalid/')
        self.rows.append(grant)
        item = subs._Served(grant, kind, True, None, None, None)
        item.client = client
        self.owner._served[len(self.rows)] = item
        if scope != 'local':
            self.owner._https_only.add(key)
        if scope == 'claimed':
            self.owner._claimed(item)
        return item

    def snapshot(self):
        doc = self.owner.status()['client_requirements']
        self.save(self.devices, doc)
        return doc

    def cli(self, *args, rc=2):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch('subprocess.Popen', side_effect=AssertionError):
            self.assertEqual(compat.main([*self.base, *args]), rc)
        self.assertEqual(err.getvalue(), '')
        self.assertNotIn('secret', out.getvalue())
        self.assertNotIn(str(self.home), out.getvalue())
        return json.loads(out.getvalue())

    def test_owner_snapshot_to_module_cli_and_distinct_floors(self):
        self.add('sing-box', scope='pending')
        self.add('links', state='expired')
        self.add('clash', state='revoked')
        self.assertNotIn('client_requirements', self.owner.status())
        a = self.add('sing-box', client=subs.ClientVersion('1.14.0', '1.14.9'))
        b = self.add('clash')
        c = self.add('sing-box', scope='local')
        c.regional_dns = SimpleNamespace(measured=SimpleNamespace(revision=4), sing_box_version='1.13.0')
        self.assertEqual(self.snapshot()['count'], 3)
        self.assertNotIn('private label', self.devices.read_text())
        self.assertNotIn('secret', self.devices.read_text())
        before = self.devices.read_bytes(), self.server.read_bytes()
        command = [sys.executable, '-B', '-m', compat.__name__, *self.base,
                   '--client', c.grant_id, 'sing-box', '1.13.0', '--client', a.grant_id, 'sing-box', '1.14.9',
                   '--client', b.grant_id, 'mihomo', '1.19.35']
        completed = subprocess.run(command, text=True, capture_output=True, timeout=20)
        installed = subprocess.run([*command[:3], 'proxy_workbench', 'vpn-compat', *command[4:]],
                                   text=True, capture_output=True, timeout=20)
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(json.loads(installed.stdout), json.loads(completed.stdout))
        self.assertEqual(completed.stderr, '')
        self.assertEqual(completed.returncode, 0, completed.stdout)
        result = json.loads(completed.stdout)
        self.assertEqual(result['code'], 'versions_match')
        self.assertIs(result['import_verified'], False)
        rows = result['devices']
        self.assertEqual([r['minimum_version'] for r in rows], ['1.14.0', '1.19.35', '1.13.0'])
        self.assertEqual([r['format'] for r in rows], ['sing-box', 'clash', 'sing-box'])
        self.assertEqual(rows[2]['client']['profile_minimum_version'], '1.12.0')
        self.assertEqual(before, (self.devices.read_bytes(), self.server.read_bytes()))
        self.assertEqual(a.client, subs.ClientVersion('1.14.0', '1.14.9'))
        self.store['clock_rollback'] = True
        self.assertNotIn('client_requirements', self.owner.status())

    def test_missing_wrong_too_old_too_new_and_uri_all_reported(self):
        a, b, c, d = (self.add(kind) for kind in ('sing-box', 'sing-box', 'clash', 'clash'))
        self.add('links', scope='local')
        self.add('base64')
        self.snapshot()
        rows = self.cli('--client', a.grant_id, 'sing-box', '1.12.9',
                        '--client', b.grant_id, 'sing-box', '1.15.1',
                        '--client', c.grant_id, 'sing-box', '1.13.0')['devices']
        self.assertEqual([r['reasons'] for r in rows], [['version_too_old'], ['version_unverified'],
                          ['wrong_program'], ['missing_client'], ['unversioned_format'], ['unversioned_format']])
        self.assertEqual(rows[3]['id'], d.grant_id)
        del self.policy['minClientVer']['mihomo']
        self.save(self.server, self.policy)
        row = self.cli('--client', d.grant_id, 'mihomo', '1.19.35')['devices'][3]
        self.assertEqual(row['reasons'], ['missing_server_minimum'])
        self.assertIsNone(row['minimum_version'])

    def test_proposed_releases_cannot_replace_unknown_declaration_pin_or_dns_approval(self):
        a = self.add('sing-box', client=subs.ClientVersion('1.13.0', None))
        b = self.add('clash', client=subs.ClientVersion('1.19.35', '1.19.35'))
        b.binding = SimpleNamespace(version='1.19.35', pin='secret')
        c = self.add('sing-box', scope='local')
        c.regional_dns = SimpleNamespace(measured=SimpleNamespace(revision=3), sing_box_version='1.14.1')
        self.snapshot()
        rows = self.cli('--client', a.grant_id, 'sing-box', '1.14.9',
                        '--client', b.grant_id, 'mihomo', '1.19.36',
                        '--client', c.grant_id, 'sing-box', '1.15.0')['devices']
        self.assertEqual([r['reasons'] for r in rows], [['declaration_unknown'],
                         ['declaration_mismatch', 'pin_mismatch'], ['dns_approval_mismatch']])
        self.assertIsNone(a.client.version)
        self.assertEqual(b.binding.version, '1.19.35')
        self.assertEqual(c.regional_dns.sing_box_version, '1.14.1')

    def test_local_files_mix_with_manual_entries_and_preserve_every_limit(self):
        a = self.add('sing-box', client=subs.ClientVersion('1.13.0', '1.14.9'))
        a.binding = SimpleNamespace(version='1.14.9', pin='secret')
        b = self.add('sing-box', scope='local')
        b.regional_dns = SimpleNamespace(measured=SimpleNamespace(revision=3), sing_box_version='1.14.1')
        c = self.add('clash')
        self.snapshot()
        binary = self.home / 'secret-mihomo-1.19.35'
        binary.write_bytes(b'synthetic unpacked sing-box')
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        known = {digest: dict(program='sing-box', version='1.13.9', platform='linux-arm64')}
        self.enterContext(patch.object(compat.device_bundle_panel, '_releases', return_value=known))
        files = ['--client-file', a.grant_id, str(binary), '--client-file', b.grant_id, str(binary)]
        manual = ['--client', c.grant_id, 'mihomo', '1.19.35']
        self.policy['minClientVer']['sing-box'] = '1.14.0'
        self.save(self.server, self.policy)
        result = self.cli(*files, *manual)
        self.assertNotIn(digest, json.dumps(result))
        x, y, z = result['devices']
        self.assertEqual((x['proposed_program'], x['proposed_version'], x['proposed_platform']),
                         ('sing-box', '1.13.9', 'linux-arm64'))
        self.assertEqual(x['reasons'], ['version_too_old', 'declaration_mismatch', 'pin_mismatch'])
        self.assertEqual(y['reasons'], ['version_too_old', 'dns_approval_mismatch'])
        self.assertFalse(z['reasons'])
        self.assertNotIn('proposed_platform', z)
        self.assertEqual(self.cli('--client-file', c.grant_id, str(binary))['devices'][2]['reasons'],
                         ['wrong_program'])
        for extra in (files[:3], ['--client', a.grant_id, 'sing-box', '1.13.9']):
            self.assertEqual(self.cli(*files, *extra)['code'], 'invalid_client')

    def test_local_files_reject_unknown_changed_and_unsafe_input(self):
        item = self.add('sing-box')
        self.snapshot()
        binary = self.home / 'secret'
        raw = b'synthetic unpacked core'
        digest = hashlib.sha256(raw).hexdigest()
        known = {digest: dict(program='sing-box', version='1.14.9', platform='darwin-arm64')}
        self.enterContext(patch.object(compat.device_bundle_panel, '_releases', return_value=known))
        args = ['--client-file', item.grant_id, str(binary)]
        for data in (b'', raw + b'!', b'unknown'):
            binary.write_bytes(data)
            self.assertEqual(self.cli(*args)['code'], 'invalid_client_file')
        binary.write_bytes(raw)
        with patch.object(compat.vpn_core, '_MAX_BINARY', len(raw) - 1):
            self.assertEqual(self.cli(*args)['code'], 'invalid_client_file')
        self.assertTrue(self.cli(*args, rc=0)['ok'])
        if sys.platform != 'win32':
            link = self.home / 'link'
            link.symlink_to(binary)
            self.assertEqual(self.cli(*args[:-1], str(link))['code'], 'invalid_client_file')
        read = compat._client_file
        for path in (binary, self.devices, self.server):
            def replace(*values):
                release = read(*values)
                other = self.home / 'replacement'
                other.touch(mode=0o600)
                other.write_bytes(path.read_bytes())
                other.replace(path)
                return release

            with patch.object(compat, '_client_file', replace):
                self.assertEqual(self.cli(*args)['code'], 'selection_changed')

    def test_invalid_or_incomplete_input_never_echoed(self):
        a = self.add('sing-box')
        doc = self.snapshot()
        args = ['--client', a.grant_id, 'sing-box', '1.13.0']
        for invalid in (args * 2, [*args[:-1], 'https://secret.invalid/'], ['--client', 'secret', 'mihomo', '1.19.35']):
            self.assertEqual(self.cli(*invalid)['code'], 'invalid_client')
        self.assertEqual(self.cli('--secret')['code'], 'invalid_arguments')
        self.assertEqual(self.cli('--devices', 'secret')['code'], 'invalid_arguments')
        self.server.write_text('{"schema":1,"schema":1,"serverVersion":"1.1.0","minClientVer":{"sing-box":"1.11.0"}}')
        self.assertEqual(self.cli(*args)['code'], 'invalid_server_requirements')
        self.save(self.server, self.policy)
        row = doc['devices'][0]
        for changed in (dict(doc, count=2), dict(doc, devices=[row, row], count=2),
                        dict(doc, devices=[dict(row, url='secret')]),
                        dict(doc, devices=[dict(row, client=dict(row['client'], minimum='1.0.0'))]),
                        dict(doc, devices=[dict(row, client=None)])):
            self.save(self.devices, changed)
            self.assertEqual(self.cli(*args)['code'], 'invalid_subscription_requirements')
        row['expires_at'] = 1
        self.save(self.devices, doc)
        self.assertEqual(self.cli(*args)['devices'][0]['reasons'], ['expired'])

    def test_lower_server_floor_cannot_relax_profile_or_owner_policy(self):
        self.policy['minClientVer']['sing-box'] = '1.0.0'
        self.save(self.server, self.policy)
        a = self.add('sing-box', client=subs.ClientVersion('1.14.0', '1.13.9'))
        b = self.add('sing-box', scope='local')
        self.snapshot()
        rows = self.cli('--client', a.grant_id, 'sing-box', '1.13.9',
                        '--client', b.grant_id, 'sing-box', '1.10.9')['devices']
        self.assertEqual([r['minimum_version'] for r in rows], ['1.14.0', '1.11.0'])
        self.assertEqual(rows[0]['reasons'], ['declaration_old', 'version_too_old'])
        self.assertEqual(rows[1]['reasons'], ['version_too_old'])

    def test_complete_snapshot_cannot_reuse_saved_declarations_as_device_evidence(self):
        args = []
        for _ in range(32):
            item = self.add('sing-box', client=subs.ClientVersion('1.14.0', '1.14.9'))
            args.extend(['--client', item.grant_id, 'sing-box', '1.14.9'])
        self.snapshot()
        self.assertEqual(len(self.cli(*args, rc=0)['devices']), 32)
        rows = self.cli(*args[:-4])['devices']
        self.assertEqual(len(rows), 32)
        self.assertEqual(rows[-1]['reasons'], ['missing_client'])
        self.assertTrue(all(r['reasons'] == ['missing_client'] for r in self.cli()['devices']))
