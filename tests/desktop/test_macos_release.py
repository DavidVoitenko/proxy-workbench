"""Offline release checks. No real Apple tools, keychains or network calls."""
import base64
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))

import build_macos as build
import macos_ci
import release_manifest
import verify_release
from proxy_workbench.desktop import host as desktop

IDENTITY = 'Developer ID Application: Example (TEST)'


class MacReleaseTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.bundle = self.home / 'Proxy Workbench.app'
        self.bundle.mkdir()
        self.run = self.enterContext(patch.object(subprocess, 'run', side_effect=AssertionError('unexpected command')))
        # Python 3.11 on Windows starts a program to learn the processor, and
        # remembers the answer only if an earlier test has already asked.
        self.enterContext(patch.object(build.platform, 'machine', return_value='arm64'))
        self.enterContext(patch('builtins.print'))

    def test_partial_or_legacy_ci_configuration_stops_before_import(self):
        self.assertFalse(macos_ci.prepare({}))
        for name in ('MACOS_CERTIFICATE', 'MACOS_SIGNING_IDENTITY', 'MACOS_CERTIFICATE_PASSWORD',
                     'MACOS_KEYCHAIN_PASSWORD', 'NOTARYTOOL_PROFILE', 'LEGACY_APPLE_AUTH'):
            with self.subTest(name=name), self.assertRaises(SystemExit):
                macos_ci.prepare({name: 'set'})
        self.run.assert_not_called()

    def test_import_never_places_secrets_in_arguments_or_child_environment(self):
        env = dict(MACOS_CERTIFICATE=base64.b64encode(b'fixture').decode(),
                   MACOS_CERTIFICATE_PASSWORD='synthetic cert', MACOS_KEYCHAIN_PASSWORD='synthetic chain',
                   NOTARYTOOL_PROFILE='fixture-profile', RUNNER_TEMP=str(self.home))
        self.run.side_effect = None
        self.run.return_value = subprocess.CompletedProcess([], 1)
        with self.assertRaisesRegex(SystemExit, 'notarytool profile'):
            macos_ci.prepare(env)
        self.run.assert_called_once()
        self.run.return_value = subprocess.CompletedProcess([], 0)
        self.assertTrue(macos_ci.prepare(env))
        for call in self.run.call_args_list:
            for field in ('MACOS_CERTIFICATE', 'MACOS_KEYCHAIN_PASSWORD', 'MACOS_CERTIFICATE_PASSWORD'):
                self.assertNotIn(env[field], str(call.args))
                self.assertNotIn(field, call.kwargs['env'])
            if 'input' in call.kwargs:
                self.assertTrue(call.kwargs['capture_output'])
        self.assertFalse(list(self.home.rglob('*.p12')))

    def test_notarize_requires_sign_and_a_distribution_identity(self):
        with patch.object(desktop, 'signing_status') as signing:
            self.assertEqual(build.main(['--notarize']), 3)
            signing.assert_not_called()
            signing.return_value = desktop.SigningStatus('darwin', 'codesign', True, 'Apple Development: Test')
            self.assertEqual(build.main(['--sign']), 3)

    def test_explicit_unsigned_build_does_not_inspect_the_keychain(self):
        with patch.object(desktop, 'signing_status', side_effect=AssertionError('keychain')), \
                patch.object(desktop, 'notarization_status', side_effect=AssertionError('notary')), \
                patch.object(build, 'build_tray_helper', return_value=(None, 'fixture')), \
                patch.object(build, 'build_app', side_effect=build.BuildError('fixture')) as app:
            self.assertEqual(build.main(['--no-sign']), 2)
            self.assertIsNone(app.call_args.kwargs['identity'])

    def test_only_accepted_submissions_with_valid_staples_can_pass(self):
        self.run.side_effect = None
        for response in ('', '[]', '{}', '{"status":"Accepted"}', '{"status":"Invalid","id":"fixture"}'):
            self.run.reset_mock()
            self.run.return_value = subprocess.CompletedProcess([], 0, stdout=response)
            with self.assertRaises(build.BuildError):
                build.notarize(self.bundle, 'test-profile')
            self.assertEqual(len(self.run.call_args_list), 2)
        accepted = subprocess.CompletedProcess([], 0, stdout='{"id":"fixture","status":"Accepted"}')
        for target in (self.bundle, self.home / 'setup.dmg'):
            self.run.reset_mock()
            self.run.return_value = accepted
            self.assertTrue(build.notarize(target, 'test-profile'))
            commands = [call.args[0] for call in self.run.call_args_list]
            submit, staple, validate = commands[-3:]
            self.assertEqual(submit[4:6], ['--keychain-profile', 'test-profile'])
            if target == self.bundle:
                self.assertTrue(submit[3].endswith('.zip'))
                self.assertIn('--keepParent', commands[0])
            else:
                self.assertEqual(submit[3], str(target))
            self.assertEqual(staple, ['xcrun', 'stapler', 'staple', str(target)])
            self.assertEqual(validate, ['xcrun', 'stapler', 'validate', str(target)])
        self.run.side_effect = [accepted, accepted, subprocess.CompletedProcess([], 1)]
        with self.assertRaises(build.BuildError):
            build.notarize(self.home / 'setup.dmg', 'test-profile')

    def test_final_archives_are_built_after_stapling_and_checked_independently(self):
        signing = desktop.SigningStatus('darwin', 'codesign', True, IDENTITY)
        notary = desktop.NotarizationStatus('darwin', 'xcrun', True, 'fixture')
        self.enterContext(patch.object(desktop, 'signing_status', return_value=signing))
        self.enterContext(patch.object(desktop, 'notarization_status', return_value=notary))
        self.enterContext(patch.object(build, 'build_tray_helper', return_value=(None, 'fixture')))
        app = self.enterContext(patch.object(build, 'build_app', return_value=self.bundle))
        self.enterContext(patch.object(build, 'verify_bundle'))
        self.enterContext(patch.object(Path, 'symlink_to'))
        self.enterContext(patch.object(build.tray_helper, 'in_bundle', return_value=self.bundle / 'helper'))
        self.enterContext(patch.object(build.links_helper, 'in_bundle', return_value=self.bundle / 'links'))
        self.enterContext(patch.object(desktop.shutil, 'which', side_effect=lambda name: name))
        commands = []

        def simulate(command, **kwargs):
            commands.append(command)
            if command[0] == 'hdiutil' or command[:2] == ['ditto', '-c']:
                Path(command[-1]).write_bytes(b'archive')
            if command[:2] == ['codesign', '--display'] and command[-1].endswith('.zip'):
                return subprocess.CompletedProcess(command, 1)
            return subprocess.CompletedProcess(command, 0, stdout='{"status":"Accepted","id":"fixture"}',
                                               stderr=f'Authority={IDENTITY}\n')
        self.run.side_effect = simulate
        code = build.main(['--dist', str(self.home), '--arch', 'arm64', '--sign', '--notarize', '--no-verify'])
        self.assertEqual(code, 0)
        self.assertEqual(app.call_args.kwargs['identity'], IDENTITY)
        manifest = release_manifest.read_manifest(next(self.home.glob('*.manifest.json')))
        self.assertIn('--no-verify', manifest['menu_bar']['reason'])
        self.assertTrue(manifest['bundle']['notarized'])
        archive, disk = manifest['artifacts']
        self.assertFalse(archive['signature']['signed'])
        self.assertTrue(disk['signature']['signed'])
        self.assertTrue(disk['notarized'])
        image_sign, = [c for c in commands if '--sign' in c and c[-1].endswith('.dmg')]
        self.assertEqual(image_sign[image_sign.index('--identifier') + 1], disk['name'])
        validation = commands.index(['xcrun', 'stapler', 'validate', str(self.bundle)])
        self.assertGreater(next(i for i, c in enumerate(commands) if c[-1].endswith(archive['name'])), validation)
        self.assertEqual(sum('--sign' in cmd and IDENTITY in cmd for cmd in commands), 3)

    def test_downloaded_archive_must_contain_verified_app_and_ticket(self):
        path = self.home / 'app.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr(self.bundle.name + '/Contents/Info.plist', b'fixture')
        manifest = release_manifest.build_manifest([path], platform='linux', version='3.1.0')
        expected = desktop.SignatureInfo(True, IDENTITY, 'codesign')
        manifest['bundle'] = dict(name=self.bundle.name, signature=expected.as_dict(), notarized=True)

        def runner(command):
            if command[0] == 'ditto':
                (Path(command[-1]) / self.bundle.name).mkdir()
            if command[-1].endswith('.zip'):
                return subprocess.CompletedProcess(command, 1)
            return subprocess.CompletedProcess(command, int(command[1] == 'stapler' and not valid),
                                               stderr=f'Authority={signer}\n')
        for valid, signer, success in ((True, IDENTITY, True), (False, IDENTITY, False),
                                       (True, IDENTITY + ' changed', False)):
            report = verify_release.verify_manifest(manifest, self.home, platform='darwin',
                                                     runner=runner, finder=lambda name: name, require_notarized=True)
            self.assertEqual(report['ok'], success, report)
        self.assertFalse(verify_release.verify_manifest(manifest, self.home, platform='linux')['ok'])

    def test_invalid_mac_archive_never_reaches_ditto(self):
        path = self.home / 'app.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr(self.bundle.name + '/../outside', b'fixture')
        self.assertFalse(verify_release._check_archive(path, self.bundle.name))
        self.run.assert_not_called()

    def test_empty_duplicate_and_unsafe_manifest_entries_are_rejected(self):
        path = self.home / 'app.dmg'
        path.write_bytes(b'artifact')
        manifest = release_manifest.build_manifest([path], platform='linux', version='3.1.0')
        entry, = manifest['artifacts']
        for entries in ([], [entry, entry], [None], [dict(entry, signature={})],
                        [dict(entry, name='../app.dmg')], [dict(entry, name=str(path.resolve()))]):
            with self.subTest(entries=entries):
                bad = dict(manifest, artifacts=entries)
                self.assertFalse(verify_release.verify_manifest(bad, self.home, platform='linux')['ok'])
        entry['signature'] = dict(signed=True, kind='codesign', authority=IDENTITY + ' other')
        report = verify_release.verify_manifest(
            manifest, self.home, platform='darwin', finder=lambda name: name,
            runner=lambda command: subprocess.CompletedProcess(command, 0, stderr=f'Authority={IDENTITY}'))
        self.assertFalse(report['ok'])
