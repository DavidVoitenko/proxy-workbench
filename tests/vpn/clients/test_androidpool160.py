"""Protected Android transfers via the owner CLI. No real nodes or subscription requests."""
from contextlib import nullcontext
import getpass
import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import warnings

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from proxy_workbench.vpn.clients import android_pool, node_port
from proxy_workbench.vpn import core as vpn_core
from proxy_workbench.workspace import transfer as workspace_transfer
from tests.vpn.clients import test_androidpool219 as pool, test_mix238 as mixed, test_nodes201 as nodes


FLAG = '--encrypt-android-pool'
GRANTS = ('--confirm-owner', '--confirm-credentials', '--confirm-device-pool')
POSIX = sys.platform in ('darwin', 'linux') and os.geteuid() != 0


def decrypt(data, password):
    key = hashlib.pbkdf2_hmac('sha256', password.encode(), data[8:24], 600_000, dklen=32)
    return AESGCM(key).decrypt(data[24:36], data[36:], data[:36])


@unittest.skipUnless(POSIX, 'non-root POSIX')
class ProtectedPool(unittest.TestCase):
    cli = nodes.Commands.cli

    def setUp(self):
        pool.Commands.setUp(self)
        self.listener = self.enterContext(patch.object(node_port, '_listener',
            side_effect=lambda *a: nullcontext((SimpleNamespace(poll=lambda: None), 12345))))
        self.password = 'Фраза 🔒 ' + secrets.token_urlsafe(18)
        self.prompt = self.enterContext(patch.object(getpass, 'getpass', return_value=self.password))

    def export(self, plan, *, protected=True, expected=0):
        return self.cli(*self.flags, *([FLAG] if protected else []), '--confirm', plan['confirm'],
                        *GRANTS, expected=expected)

    def test_preview_binds_format_and_permissions_before_prompt(self):
        plain, plan = self.cli(*self.flags), self.cli(*self.flags, FLAG)
        self.assertEqual((plain['filename'], plain['encrypted']), ('pool.txt', False))
        self.assertEqual((plan['filename'], plan['encrypted']), ('pool.pwb', True))
        self.assertEqual(self.export(plain, expected=2)['code'], 'review_changed')
        self.assertEqual(self.export(plan, protected=False, expected=2)['code'], 'review_changed')
        self.assertEqual(self.cli(FLAG, expected=2)['code'], 'invalid_android_selection')
        self.assertEqual(self.cli(*self.flags, FLAG, '--password-stdin', expected=2)['code'],
                         'invalid_android_selection')
        for omitted in GRANTS:
            response = self.cli(*self.flags, FLAG, '--confirm', plan['confirm'],
                                *(g for g in GRANTS if g != omitted), expected=2)
            self.assertEqual(response['code'], 'confirmation_required')
        self.prompt.assert_not_called()
        self.listener.assert_not_called()

    def test_hidden_input_required_and_failures_leave_nothing(self):
        def fallback(prompt):
            warnings.warn('terminal unavailable', getpass.GetPassWarning)
            raise AssertionError('unsafe terminal fallback')

        plan = self.cli(*self.flags, FLAG)
        for inputs, expected in ((fallback, 'passphrase_unavailable'), (EOFError, 'passphrase_unavailable'),
                                 ([self.password, 'other'], 'passphrase_mismatch')):
            self.prompt.side_effect = inputs
            self.assertEqual(self.export(plan, expected=2), dict(ok=False, code=expected))
        for invalid in ('', 'x' * 15, ' ' * 16, 'x' * 129, 'x' * 16 + '\n'):
            self.prompt.side_effect = [invalid, invalid]
            self.assertEqual(self.export(plan, expected=2), dict(ok=False, code='invalid_passphrase'))
        self.listener.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_failure_after_first_check_never_publishes_any_file(self):
        plan = self.cli(*self.flags, FLAG)
        self.probe.side_effect = [self.probe.return_value, dict(result='target_refused', http_status=429)]
        reply = self.export(plan, expected=1)
        self.assertEqual(reply['state'], 'checked')
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.home.glob('.pwb-device-*')))

    def test_encryption_failure_stops_before_checks_or_staging(self):
        plan = self.cli(*self.flags, FLAG)
        with patch.object(android_pool, 'encrypt', side_effect=ValueError(self.password)):
            self.assertEqual(self.export(plan, expected=2), dict(ok=False, code='local_runtime_error'))
        self.listener.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_only_ciphertext_is_staged_and_fresh_on_each_export(self):
        plan = self.cli(*self.flags, FLAG)
        with patch.object(workspace_transfer, '_write_exclusive', wraps=workspace_transfer._write_exclusive) as stage:
            reply = self.export(plan)
        self.assertEqual(self.prompt.call_count, 2)
        self.assertNotIn(self.password, str(reply))
        self.assertEqual((reply['state'], reply['filename'], reply['encrypted']), ('exported', 'pool.pwb', True))
        file = self.out / 'pool.pwb'
        self.assertEqual(list(self.out.iterdir()), [file])
        self.assertEqual((file.stat().st_mode & 0o777, self.out.stat().st_mode & 0o777), (0o600, 0o700))
        data = file.read_bytes()
        self.assertEqual(stage.call_count, 1)
        self.assertEqual(stage.call_args.args[2:4], ('pool.pwb', data))
        self.assertEqual(data[:8], b'PWBPOOL\x01')
        self.assertEqual(len(data), len(pool.EXPORT) + 52)
        for value in (nodes._USER, nodes._SERVER, self.password, 'owner.invalid'):
            self.assertNotIn(value.encode(), data)
        self.assertEqual(decrypt(data, self.password), pool.EXPORT)
        self.flags[-1] = str(self.home / 'again')
        self.export(self.cli(*self.flags, FLAG))
        second = (self.home / 'again' / 'pool.pwb').read_bytes()
        self.assertNotEqual(data[8:24], second[8:24])
        self.assertNotEqual(data[24:36], second[24:36])

    @unittest.skipUnless(os.getenv('JAVA_HOME'), 'set JAVA_HOME to run the Android reader on a JDK')
    def test_android_reader_accepts_cli_file_and_rejects_tampering(self):
        self.export(self.cli(*self.flags, FLAG))
        duplicate = vpn_core.PrivateConfig(pool.EXPORT * 2)
        invalid = self.home / 'duplicate.pwb'
        invalid.write_bytes(android_pool.encrypt(duplicate, self.password).to_bytes())
        src = Path(__file__).resolve().parents[3] / 'native' / 'android-vpn'
        bin_dir = Path(os.environ['JAVA_HOME']) / 'bin'
        subprocess.run([bin_dir / 'javac', '-encoding', 'UTF-8', '-d', self.home, src / 'src/state/Lang.java', src / 'src/servers/Pool.java',
                        src / 'src/servers/PoolFile.java', src / 'tests/unit/servers/PoolFileTest.java'], check=True, timeout=60)
        subprocess.run([bin_dir / 'java', '-cp', self.home, 'org.proxyworkbench.vpn.servers.PoolFileTest',
                        self.out / 'pool.pwb', invalid], input=self.password.encode() + b'\n' + pool.EXPORT,
                       check=True, timeout=60)


@unittest.skipUnless(POSIX, 'non-root POSIX')
class MixedPool(unittest.TestCase):
    setUp = mixed.MixedPool.setUp
    prepare = mixed.MixedPool.prepare
    select = mixed.MixedPool.select
    cli = mixed.MixedPool.cli
    apply = mixed.MixedPool.apply
    checked = mixed.MixedPool.checked
    export = mixed.MixedPool.export

    def test_both_approvals_bind_format_before_any_download(self):
        self.checked()
        self.mode.append(FLAG)
        password = secrets.token_urlsafe(24)
        with patch.object(getpass, 'getpass', return_value=password) as prompt:
            first = self.cli()
            plan = self.apply(first)
            self.mode.pop()
            self.get.reset_mock()
            for preview in (first, plan):
                self.assertTrue(preview['encrypted'])
                self.assertEqual(self.export(preview, expected=2)['code'], 'review_changed')
            self.get.assert_not_called()
            prompt.assert_not_called()
            self.mode.append(FLAG)
            result = self.export(plan)
        self.assertEqual((result['filename'], prompt.call_count, self.probe.call_count), ('pool.pwb', 2, 2))
        self.assertEqual(decrypt((self.out / 'pool.pwb').read_bytes(), password), pool.EXPORT)
