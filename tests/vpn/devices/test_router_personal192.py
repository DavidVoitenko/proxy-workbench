"""Public router CLI with a synthetic persisted personal desk and offline client checks."""
from contextlib import closing, redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.devices import bundle_check as device_bundle_check
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.base import secrets
from tests.vpn import test_router182 as router, test_vpn_personal as fixture


class PersonalRefresh(unittest.TestCase):
    write = router.Passwall2.write
    cli = router.Passwall2.cli

    def setUp(self):
        router.Passwall2.setUp(self)
        self.root = self.source.parent
        self.links[0] = 'https://first.invalid:9443'
        self.write(self.links)
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.root, system_vault_factory=secrets.MemoryVault)))
        rows = fixture.PoolTests.add(self, '\n'.join([*self.links, 'https://extra.invalid:8443']), 'system')
        self.rows = {row['proxy']: row for row in rows}
        self.db = self.desk._db['system']
        self.now = time.time()
        for i, delay in enumerate((2, 60, 100)):
            self.observe(i, delay)
        self.args[self.args.index('passwall2')] = 'podkop'
        self.live = ['--personal-checks', str(self.desk.path)]
        self.binary = self.root / 'private-client'
        self.binary.write_bytes(b'Not an executable')
        self.binary.chmod(0o700)
        self.pin = ['--check-client', 'sing-box@1.12.0', str(self.binary),
                    hashlib.sha256(self.binary.read_bytes()).hexdigest(), '--confirm-client-check']

    def observe(self, index, delay, *, age=3, status='passed', target=fixture.TARGET):
        row = self.rows[self.links[index]]
        stamp = self.now - age
        self.assertTrue(personal_history.record(self.db, row['id'], row['revision'], target, status, delay, stamp))
        self.db.execute('UPDATE personal SET checked_at=?,status=?,latency_ms=? WHERE id=?',
                        (stamp, status, delay, row['id']))

    def enable(self, *args):
        review = self.cli('--preview-refresh', *self.live, *args)
        self.assertEqual(review['check_source'], 'personal')
        self.assertEqual(review['included_positions'], [0])
        self.assertFalse(self.out.exists())
        self.cli('--enable-refresh', '--confirm-preview', review['preview_token'], *self.live, *args)

    def test_watch_uses_new_checks_without_another_export_then_honors_revoke(self):
        self.write([f'{link}#PWB%20{i:02}' for i, link in enumerate(self.links, 1)])
        old = self.now - 3600
        os.utime(self.source, (old, old))
        original = self.source.read_bytes()
        database = self.desk.path.read_bytes()
        self.enable()
        self.assertEqual(self.desk.path.read_bytes(), database)
        self.assertEqual(json.loads(self.out.read_bytes())['server'], 'first.invalid')
        first = self.out.stat()
        calls = []

        def poll(seconds):
            calls.append(seconds)
            if len(calls) == 1:
                self.assertTrue(os.path.samestat(first, self.out.stat()))
                self.observe(0, 400, age=2)
            else:
                self.assertEqual(len(calls), 2)
                self.assertEqual(json.loads(self.out.read_bytes()), dict(
                    type='socks', server='2001:db8::1', server_port=1080, version='5', network='tcp'))
                self.cli('--revoke-refresh')

        out, err = io.StringIO(), io.StringIO()
        with patch('proxy_workbench.network.router_profile.time.sleep', side_effect=poll), redirect_stdout(out), redirect_stderr(err):
            code = __main__.main([*self.args, *self.live, '--refresh', '--watch', '5'])
        self.assertEqual(calls, [5, 5])
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='refresh_revoked'))
        reports = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([(r['code'], r['included_positions']) for r in reports], [('unchanged', [0]), ('updated', [1])])
        self.assertEqual(self.source.read_bytes(), original)
        self.assertFalse(self.checks.exists())
        self.assertEqual(json.loads(self.out.read_bytes())['server'], '2001:db8::1')
        for marker in ('acc_', 'private-', '://', '.invalid', '2001:db8'):
            self.assertNotIn(marker, out.getvalue() + err.getvalue())

    def test_homeproxy_passwall2_rank_and_keep_last_on_omitted_failure(self):
        for target in ('homeproxy', 'passwall2'):
            self.out = self.root / (target + '.txt')
            self.state = self.root / ('.' + self.out.name + '.refresh.json')
            options = ['--output', str(self.out), '--target', target, '--max-exits', '1']
            self.enable(*options)
            suffix = '?allowinsecure=0' if target == 'passwall2' else ''
            self.assertEqual(self.out.read_text(), self.links[0] + suffix + '#PWB%2001\n')
        self.observe(0, 400, age=2)
        for target in ('homeproxy', 'passwall2'):
            path = self.root / (target + '.txt')
            options = ['--output', str(path), '--target', target, '--max-exits', '1']
            self.assertEqual(self.cli('--refresh', *self.live, *options)['code'], 'updated')
            self.assertEqual(path.read_text(), self.links[1] + '#PWB%2001\n')
        self.observe(2, None, status='proxy_error', age=1)
        self.cli('--refresh', *self.live, *options, error='personal_selection_unavailable')
        self.assertEqual(path.read_text(), self.links[1] + '#PWB%2001\n')

    def test_preview_and_subscription_bind_all_observations_and_identity(self):
        review = self.cli('--preview-refresh', *self.live)
        self.observe(2, 250, age=2)
        self.cli('--enable-refresh', '--confirm-preview', review['preview_token'], *self.live, error='preview_expired')
        self.enable()
        previous = self.out.read_bytes()
        self.cli('--refresh', error='approval_mismatch')
        self.cli('--refresh', '--measurements', str(self.desk.path), error='approval_mismatch')
        for rows in (self.links[::-1], self.links[:2], [*self.links[:2], 'https://extra.invalid:8443']):
            self.write(rows)
            with patch('proxy_workbench.network.router_profile_personal.snapshot', side_effect=AssertionError):
                self.cli('--refresh', *self.live, error='selection_changed')
        self.write(self.links)
        self.observe(2, 250, age=1, target='https://alternate.invalid/status')
        self.cli('--refresh', *self.live, error='incomparable_checks')
        for i in [0, 1]:
            self.observe(i, 50, age=1, target='https://alternate.invalid/status')
        self.cli('--refresh', *self.live, error='policy_changed')
        self.assertEqual(self.out.read_bytes(), previous)

    def test_replacing_a_personal_access_or_index_requires_review(self):
        self.enable()
        previous = self.out.read_bytes()
        last = self.links[2]
        self.desk.handle('delete', dict(ids=[self.rows[last]['id']]))
        self.cli('--refresh', *self.live, error='personal_selection_unavailable')
        rows = fixture.PoolTests.add(self, last, 'system')
        self.rows[last] = next(row for row in rows if row['proxy'] == last)
        self.observe(2, 1, age=0)
        self.cli('--refresh', *self.live, error='policy_changed')
        self.assertEqual(self.out.read_bytes(), previous)
        self.db.close()
        self.desk._db.clear()
        self.desk.path.rename(self.root / 'old.sqlite3')
        self.cli('--refresh', *self.live, error='personal_checks_unavailable')
        self.assertFalse(self.desk.path.exists())
        self.desk.path.write_bytes(b'Not a database')
        self.desk.path.chmod(0o600)
        self.cli('--refresh', *self.live, error='personal_checks_unavailable')
        self.assertEqual(self.out.read_bytes(), previous)

    def test_ineligible_checks_denylist_and_shared_account(self):
        self.enable()
        previous = self.out.read_bytes()
        with patch.object(time, 'time', return_value=self.now + 900):
            self.cli('--refresh', *self.live, error='checks_expired')
        deny = self.root / 'denylist.txt'
        deny.write_text(self.links[-1] + '\n')
        self.cli('--refresh', *self.live, error='personal_selection_unavailable')
        deny.write_text('')
        self.cli('--refresh', *self.live)
        fixture.PoolTests.add(self, 'http://LOGIN:PASS@third.invalid:80', 'system')
        self.cli('--refresh', *self.live, error='personal_selection_unavailable')
        self.assertEqual(self.out.read_bytes(), previous)

    def test_no_credential_guessing_or_invalid_inputs(self):
        self.cli('--preview-refresh', *self.live, '--measurements', str(self.checks), error='invalid_arguments')
        self.cli('--preview-refresh', *self.live, '--include-credentials', '--confirm-credentials', error='invalid_arguments')
        self.cli('--preview-refresh', *self.live, '--input-format', 'clash', error='invalid_arguments')
        self.cli('--preview-refresh', *self.live, '--output', str(self.root / 'denylist.txt'), error='invalid_arguments')
        self.cli('--preview-refresh', '--personal-checks', 'https://private-url.invalid', error='input_unavailable')
        self.write(['https://LOGIN:PASS@first.invalid:9443'])
        self.cli('--preview-refresh', *self.live, error='personal_selection_unavailable')
        self.write(['http://missing.invalid:80'])
        self.cli('--preview-refresh', *self.live, error='personal_selection_unavailable')
        self.write(self.links)
        if os.name == 'posix':
            self.desk.path.chmod(0o644)
            self.cli('--preview-refresh', *self.live, error='unsafe_permissions')
        self.assertFalse(self.state.exists())
        self.assertFalse(self.out.exists())

    def test_client_checks_exact_outbound_and_is_bound_to_approval(self):
        self.cli('--preview-refresh', *self.live, *self.pin[:-1], error='client_confirmation_required')
        self.cli('--preview-refresh', *self.live, *self.pin, '--target', 'passwall2', error='invalid_arguments')
        self.cli('--preview-refresh', *self.live, *self.pin, *self.pin, error='invalid_arguments')
        wrong = [*self.pin[:3], 'b' * 64, self.pin[-1]]
        seen = []

        def invoke(command, work, *, version):
            if version:
                return b'sing-box version 1.12.0\n'
            self.assertEqual(command[-3:], ['check', '-c', 'config.json'])
            document = json.loads((work / 'config.json').read_bytes())
            self.assertEqual(set(document), {'outbounds'})
            outbound, = document['outbounds']
            self.assertEqual(outbound.pop('tag'), 'podkop')
            seen.append(outbound)

        if os.name == 'nt':
            # The synthetic POSIX sandbox never runs a process on Windows.
            # Keep actual staged bytes, digest and client document checks.
            import shutil
            self.enterContext(patch.object(device_bundle_check.vpn_core, '_stage',
                                           side_effect=shutil.copyfile))
            self.enterContext(patch.object(device_bundle_check.vpn_core, '_new_file',
                                           side_effect=lambda path: path.open('xb')))
        with patch.object(device_bundle_check, '_isolation', return_value=['offline']), \
                patch.object(device_bundle_check, '_invoke', side_effect=invoke):
            self.cli('--preview-refresh', *self.live, *wrong, error='wrong_hash')
            self.enable(*self.pin)
            self.assertEqual(seen, [json.loads(self.out.read_bytes())] * 2)
            self.cli('--refresh', *self.live, error='approval_mismatch')
            self.cli('--refresh', *self.live, *wrong, error='approval_mismatch')
            self.observe(0, 400, age=2)
            result = self.cli('--refresh', *self.live, *self.pin)
            self.assertEqual(result['client_check'], dict(program='sing-box', installed_version='1.12.0', status='passed'))
            self.assertEqual(seen[-1], json.loads(self.out.read_bytes()))
            self.assertNotEqual(seen[0], seen[-1])
            self.binary.write_bytes(b'replaced')
            self.cli('--refresh', *self.live, *self.pin, error='wrong_hash')
            self.assertEqual(len(seen), 3)
            self.assertEqual(seen[-1], json.loads(self.out.read_bytes()))

    def test_one_time_validation_cannot_be_removed_on_save(self):
        self.write(['https://LOGIN:PASS@first.invalid:9443'])
        options = ['--include-credentials', '--confirm-credentials']
        passed = dict(status='passed', installed_version='1.12.0')
        with patch.object(device_bundle_check, 'check', return_value=passed) as check:
            preview = self.cli('--preview', *options, *self.pin)
            save = ['--save', '--confirm-preview', preview['preview_token'], *options]
            self.cli(*save, error='preview_expired')
            self.assertFalse(self.out.exists())
            self.cli(*save, *self.pin)
            self.assertEqual(check.call_count, 2)
            outbound = json.loads(self.out.read_bytes())
            self.assertEqual(outbound['password'], 'PASS')
            self.assertEqual(json.loads(check.call_args.args[3]), dict(outbounds=[dict(outbound, tag='podkop')]))
            self.assertFalse(self.state.exists())

    def test_failed_or_racing_client_check_keeps_previous_profile_and_allows_retry(self):
        passed = dict(status='passed', installed_version='1.12.0')
        with patch.object(device_bundle_check, 'check', return_value=passed) as check:
            self.enable(*self.pin)
            previous = self.out.read_bytes(), self.state.read_bytes()
            self.observe(0, 400, age=2)
            for reason in ('invalid_config', 'timeout', 'check_unavailable', 'version_mismatch'):
                check.return_value = dict(status=reason)
                self.cli('--refresh', *self.live, *self.pin, error=reason)
                self.assertEqual((self.out.read_bytes(), self.state.read_bytes()), previous)

            def race(*args):
                self.observe(2, 15, age=1)
                return passed

            check.side_effect = race
            self.cli('--refresh', *self.live, *self.pin, error='selection_changed')
            self.assertEqual((self.out.read_bytes(), self.state.read_bytes()), previous)
            check.side_effect, check.return_value = None, passed
            self.assertEqual(self.cli('--refresh', *self.live, *self.pin)['code'], 'updated')
            self.assertEqual(json.loads(self.out.read_bytes())['server'], 'third.invalid')
