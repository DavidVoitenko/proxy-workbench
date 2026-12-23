"""Simulate the one-file console entry with synthetic Windows PEs and WinAPI."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_profile as profile
from tests.desktop.updates import test_upgrade226 as recovery, test_winportable209 as fixture
from tests.desktop.updates.test_portable_acceptance150 import ROOT, kit, pe, sha
from tests.desktop.test_portablerestore186 import untouched

PACKAGING = ROOT / 'packaging'
upgrade = fixture.upgrade


@unittest.skipUnless(os.name == 'posix', 'Offline frozen Windows simulation')
class ConsoleKit(unittest.TestCase):
    def setUp(self):
        self.sdk_runner = upgrade.signing.sdk_runner
        self.check_publisher = upgrade.signing.check_publisher
        recovery.WindowsRecovery.setUp(self)
        self.tool = self.root / 'Recovery tool'
        desktop.write_portable_marker(self.tool)
        self.exe = self.tool / kit.CLI_EXE
        self.exe.write_bytes(pe(3, filler=b'trusted console'))
        self.bundle = str(PACKAGING)
        self.kernel = self.enterContext(patch.object(upgrade.ctypes, 'WinDLL', create=True)).return_value
        self.kernel.CreateFileW.return_value = 123
        # The real no-replace rename still runs on the test host.
        self.enterContext(patch.object(upgrade.store, 'sys', SimpleNamespace(platform=sys.platform)))
        for module, name in ((profile, 'prepare_windows'), (profile, 'prepare'),
                             (desktop, 'resolve_layout'), (desktop, 'activate_portable'), (db, 'migrate'),
                             (kit, 'main'), (subprocess, 'Popen')):
            self.enterContext(patch.object(module, name, side_effect=AssertionError(name)))
        self.inherited = self.root / 'Inherited'
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_DATA=str(self.inherited)))

    def invoke(self, args, expected=0, *, paths=()):
        out, err = io.StringIO(), io.StringIO()
        with (patch.object(sys, 'platform', 'win32'), patch.object(sys, 'frozen', True, create=True),
              patch.object(sys, '_MEIPASS', self.bundle, create=True),
              patch.object(sys, 'path', [*paths, str(PACKAGING), *sys.path]),
              patch.object(sys, 'executable', str(self.exe)),
              patch.object(sys, 'argv', [str(self.exe), 'portable-kit', *args]),
              patch.dict(sys.modules, {'proxy_workbench.__main__': None}),
              redirect_stdout(out), redirect_stderr(err)):
            with self.assertRaises(SystemExit) as exit_code:
                runpy.run_path(str(PACKAGING / 'cli_launcher.py'), run_name='__main__')
            self.assertEqual(exit_code.exception.code, expected, err.getvalue())
            if self.bundle:
                self.assertEqual(set(sys.path), {self.bundle})
        self.assertNotIn('private-canary', out.getvalue() + err.getvalue())
        self.assertFalse(self.inherited.exists())
        self.assertFalse(list(self.root.glob('.pwb-upgrade-*')))
        self.assertEqual(out.getvalue() if expected else err.getvalue(), '')
        return err.getvalue() if expected else out.getvalue()

    def cli(self, plan=None, error=None):
        args = self.options + ([] if plan is None else ['--confirm', plan])
        report = json.loads(self.invoke(args, 2 if error else 0))
        if error:
            self.assertEqual(report, {'error': error})
        return report

    confirm = recovery.WindowsRecovery.confirm

    def test_backup_upgrade_then_restore_after_loss_and_verify_before_launch(self):
        source, tool = untouched(self.source), untouched(self.tool)
        receipt = self.confirm()
        self.assertEqual({call.args[0] for call in self.publisher.call_args_list},
                         {self.exe, self.source / kit.CLI_EXE, self.source / kit.GUI_EXE})
        self.assertEqual(self.publisher.call_args_list[0].args, (self.exe, 'F' * 40, sha(self.exe.read_bytes())))
        self.assertTrue(all(call.kwargs['timestamp'] for call in self.publisher.call_args_list))
        self.assertFalse((self.vault / 'data/workbench.lock').exists())
        self.options = fixture.WindowsUpgrade.args(self)
        ready = self.confirm()
        self.assertEqual((ready['previous_version'], ready['version']), ('3.1.0', '3.2.0'))
        self.assertEqual(ready['rollback'], str(self.source / kit.GUI_EXE))
        self.assertEqual(untouched(self.source), source)
        self.source.rename(self.root / 'Offline')
        self.old.rename(self.root / 'Lost.zip')
        backup = untouched(self.vault)
        recovery.WindowsRecovery.restore(self, receipt)
        result = self.confirm()
        self.assertEqual(result['backup_id'], receipt['backup_id'])
        self.assertEqual((self.destination / 'data/personal').read_bytes(), b'private-canary')
        self.assertEqual(untouched(self.vault), backup)
        self.publisher.reset_mock()
        self.sdk.reset_mock()
        self.options = ['verify-restored', str(self.vault / self.old.name), '--current', str(self.destination),
                        '--backup-id', receipt['backup_id'], *self.trust]
        before = untouched(self.root)
        report = self.cli()
        self.assertEqual(untouched(self.root), before)
        self.assertEqual(report['status'], 'verified')
        self.assertEqual(report['backup_id'], receipt['backup_id'])
        self.assertNotIn('plan_id', report)
        self.assertEqual(self.sdk.call_count, 3)
        self.assertEqual({call.args[0] for call in self.publisher.call_args_list},
                         {self.exe, self.destination / kit.GUI_EXE, self.destination / kit.CLI_EXE})
        self.assertTrue(self.kernel.CreateFileW.called)
        self.assertEqual(untouched(self.tool), tool)

    def test_refuse_an_unsigned_or_incomplete_tool_before_accessing_the_selected_profile(self):
        with patch.object(upgrade, '_prepare', side_effect=AssertionError):
            self.sdk.return_value = subprocess.CompletedProcess([], 1)
            self.cli(error='windows_signature_failed')
            self.sdk.return_value = subprocess.CompletedProcess([], 0)
            self.publisher.side_effect = upgrade.signing.SigningError('wrong publisher')
            self.cli(error='windows_signature_failed')
            self.publisher.side_effect = None
            self.exe.write_bytes(pe(2))
            self.cli(error='windows_signed_cli_required')
            self.exe.write_bytes(pe(3))
            pending = self.tool / profile.INCOMPLETE_PROFILE
            pending.touch()
            self.cli(error='incomplete_installation')
            pending.unlink()
            (self.tool / kit.MARKER).write_text('invalid', encoding='utf-8')
            self.cli(error='kit_verification_failed')
            with patch.dict(sys.modules, {'portable_windows_upgrade': None}):
                self.cli(error='windows_cli_bundle_required')
            self.bundle = None
            self.cli(error='windows_cli_bundle_required')
        self.assertFalse(self.vault.exists())

    def test_only_machine_tools_run_and_the_publisher_must_match(self):
        self.sdk.side_effect = self.sdk_runner
        self.publisher.side_effect = self.check_publisher
        system = self.root / 'System32'
        tool = self.root / 'SDK/x64/signtool.exe'
        calls = []

        def verify(command, **options):
            self.assertEqual(options['cwd'], str(system))
            self.assertEqual(options['env']['PATH'], str(system))
            self.assertEqual(options['stdin'], subprocess.DEVNULL)
            if command[0] == str(tool):
                self.assertEqual(command[1:3], ['verify', '/pa'])
                calls.append(Path(command[-1]))
                return subprocess.CompletedProcess(command, 0)
            self.assertEqual(Path(command[0]), system / 'WindowsPowerShell/v1.0/powershell.exe')
            self.assertEqual(command[1:4], ['-NoProfile', '-NonInteractive', '-Command'])
            self.assertEqual(options['env']['PWB_EXE'], str(calls[-1]))
            digest = sha(calls[-1].read_bytes()).upper()
            return subprocess.CompletedProcess(command, 0, f'{"F" * 40}\n{digest}\n1\n'.encode(), b'')

        with (patch.object(upgrade.signing, 'tools', return_value=(system, tool)),
              patch.object(subprocess, 'run', side_effect=verify)):
            self.assertEqual(self.cli()['status'], 'preview')
            self.assertEqual(calls, [self.exe, self.source / kit.GUI_EXE, self.source / kit.CLI_EXE])
            self.options[-1] = 'B' * 40
            self.cli(error='windows_signature_failed')
            self.assertEqual(calls[3:], [self.exe])

    def test_incomplete_bad_version_archive_or_stale_plan_never_published(self):
        (self.tool / kit.MARKER).unlink()
        self.options = fixture.WindowsUpgrade.args(self)
        plan = self.cli()['plan_id']
        self.private.write_bytes(b'changed')
        self.cli(plan, 'stale_plan')
        self.denied = self.private
        self.cli(error='portable_upgrade_failed')
        self.denied = None
        self.options[3] = '0' * 64
        self.cli(error='kit_verification_failed')
        for version, refusal in (('2.9.9', 'newer_marked_kit_required'), ('03.4.0', 'kit_verification_failed')):
            archive, digest = fixture.archive(self.root, version)
            self.options[1:4] = [str(archive), '--sha256', digest]
            self.cli(error=refusal)
        self.options = fixture.WindowsUpgrade.args(self)
        pending = self.source / profile.INCOMPLETE_PROFILE
        pending.touch()
        self.cli(error='incomplete_installation')
        pending.unlink()
        (self.source / kit.INSTALL_RECEIPT).write_text('{"product":"proxy-workbench","version":"broken"}')
        self.cli(error='kit_verification_failed')
        self.assertFalse(self.target.exists())

    def test_reject_failed_staged_signature_and_wrong_backup_before_copy(self):
        self.options = fixture.WindowsUpgrade.args(self)
        plan = self.cli()['plan_id']
        self.publisher.side_effect = [None, None, None, None, upgrade.signing.SigningError('timestamp missing')]
        with patch.object(upgrade, '_copy', side_effect=AssertionError):
            self.cli(plan, 'windows_signature_failed')
        self.publisher.side_effect = None
        self.assertFalse(self.target.exists())
        self.options = self.backup
        recovery.WindowsRecovery.restore(self, self.confirm())
        self.options[3] = '0' * 64
        self.cli(error='backup_id_mismatch')
        self.assertFalse(self.destination.exists())

    def test_only_the_four_actions_before_any_profile_or_sdk_use(self):
        before = untouched(self.root)
        output = self.invoke(['--help'])
        self.assertIn('Windows SDK', output)
        for action in ('upgrade', 'backup', 'restore', 'verify-restored'):
            self.assertIn(action, output)
            detail = self.invoke([action, '--help'])
            self.assertIn('--publisher', detail)
            self.assertEqual('--confirm' in detail, action != 'verify-restored')
        for args in ([], ['install'], ['build'], ['sign'], ['verify'], ['extract'], ['download'],
                     [*self.options, '--data', str(self.data)], [*self.options, '--into=elsewhere'],
                     [*self.options, '--conf', 'a' * 64], [*self.options, '--update']):
            with self.subTest(args=args):
                self.assertIn('usage:', self.invoke(args, 2))
        self.sdk.assert_not_called()
        self.assertEqual(untouched(self.root), before)

    def test_load_recovery_modules_only_from_bundle(self):
        # Drop the cached packaging modules so the real imports have to run.
        names = ('portable_windows_upgrade', 'build_portable', 'windows_kit_format', 'windows_signing')
        fail = 'raise AssertionError("unexpected external import")'
        shadow = self.root / 'shadow.zip'
        with zipfile.ZipFile(shadow, 'x') as out:
            for name in names:
                out.writestr(name + '.py', fail)
                (self.tool / (name + '.py')).write_text(fail, encoding='utf-8')
        with patch.dict(sys.modules, {'package_managers': None, 'verify_release': None}):
            for name in names:
                sys.modules.pop(name, None)
            help_text = self.invoke(['--help'], paths=('', str(shadow), str(self.tool)))
            self.assertIn('verify-restored', help_text)
