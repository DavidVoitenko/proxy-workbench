"""Strict offline directory checks at the installed command boundary."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import subprocess
import sys
import unittest

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery import release_provenance as origin
from tests.delivery import test_integrity216 as control, test_signing201 as signing


class DirectoryProofTests(unittest.TestCase):
    def setUp(self):
        # Only gh is simulated. Its double validates all policy arguments and
        # compares each bundle with the actual bytes opened by the CLI.
        self.ci = signing.OfflineReleaseTests()
        self.addCleanup(self.ci.doCleanups)
        self.ci.setUp()
        self.pin = self.ci.save()
        self.ci.action = 'check'
        self.ci.checked.clear()
        origin.gh.reset_mock()
        self.folder = self.ci.home / 'offline batch'
        self.folder.mkdir()
        self.proof = self.ci.proof

    def populate(self, *platforms):
        names = {origin.INDEX}
        for name in self.ci.assets:
            if (('linux' in platforms and ('.tar.gz' in name or '.whl' in name or '.AppImage' in name
                                             or '.deb' in name or '.rpm' in name))
                    or ('windows-x64' in platforms and ('windows-x64' in name or name.startswith(('proxy-workbench-gui.', 'proxy-workbench-cli.'))))
                    or ('windows-arm64' in platforms and 'windows-arm64' in name)
                    or any(p in name for p in platforms if p.startswith('android-'))
                    or any(p in name for p in platforms if p.startswith('macos-'))):
                names.add(name)
        for name in names:
            (self.folder / name).write_bytes(self.ci.assets[name])
        return sorted(names)

    def args(self, *platforms):
        return ['verify-release', 'check', signing.TAG, str(self.folder), '--commit', signing.COMMIT,
                '--proof', str(self.proof), '--proof-sha256', self.pin,
                *(arg for platform in platforms for arg in ('--platform', platform))]

    def check(self, *platforms, success=False):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(entry.main([*self.args(*platforms), '--json']), 0 if success else 1, out.getvalue())
        self.assertNotIn(str(self.ci.home), out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report['scope'], 'platforms' if platforms else 'release')
        self.assertEqual(report.get('platforms', []), sorted(platforms))
        self.assertTrue(report['offline'])
        self.assertFalse(report['publisher_verified'])
        self.assertFalse(report['malware_scan_performed'])
        self.assertEqual(report['ok'], success)
        if not success:
            self.assertEqual(report['verified_files'], [])
            self.assertNotIn('proof_sha256', report)
        return report

    def test_each_platform_and_mixed_sets_share_one_proof_and_index(self):
        apk = f'workbench-vpn-{signing.TAG[1:]}-android-arm64.apk'
        for batch, count in [(('windows-x64',), 13), (('windows-arm64',), 5), (('macos-arm64',), 5), (('macos-x86_64',), 5),
                             (('linux',), 17), (('android-arm64',), 3), (('android-armv7',), 3), (('android-x86_64',), 3), (('linux', 'android-arm64'), 19),
                             (('windows-x64', 'linux', 'macos-arm64'), 33)]:
            with self.subTest(batch=batch):
                names = self.populate(*batch)
                self.assertEqual(len(names), count)
                if 'android-arm64' in batch:
                    self.assertTrue({apk, apk + '.sha256'} <= set(names))
                self.ci.checked.clear()
                report = self.check(*batch, success=True)
                self.assertEqual(report['proof_sha256'], self.pin)
                self.assertEqual(self.ci.checked, names)
                self.assertEqual(report['verified_files'], names)
                for name in names:
                    (self.folder / name).unlink()

    def test_default_still_requires_all_files_and_reports_all_differences(self):
        self.folder = self.ci.folder
        verified = self.check(success=True)['verified_files']
        self.assertEqual(len(verified), 47)
        apk = f'workbench-vpn-{signing.TAG[1:]}-android-arm64.apk'
        self.assertTrue({apk, apk + '.sha256'} <= set(verified))
        origin.gh.reset_mock()
        (self.folder / origin.INDEX).unlink()
        (self.folder / 'proxy-workbench-cli.exe').write_bytes(b'replaced')
        (self.folder / 'proxy-workbench-gui.exe').write_bytes(b'replaced too')
        (self.folder / 'updates.json').write_text('{}')
        (self.folder / 'subdir').mkdir()
        report = self.check()
        self.assertEqual(report['missing_files'], [origin.INDEX])
        self.assertEqual(report['mismatched_files'], ['proxy-workbench-cli.exe', 'proxy-workbench-gui.exe'])
        self.assertEqual(report['extra_files'], ['subdir', 'updates.json'])
        origin.gh.assert_not_called()

    def test_missing_and_replaced_files_unsafe_links_and_extras_reported_together(self):
        names = self.populate('linux')
        (self.folder / names[1]).unlink()
        (self.folder / names[2]).write_bytes(b'not the original')
        linked = self.folder / names[3]
        linked.unlink()
        linked.hardlink_to(self.ci.folder / linked.name)
        extra = 'other.exe' if os.name == 'nt' else 'other\n\x1b[31m.exe'
        (self.folder / extra).write_bytes(b'extra')
        report = self.check('linux')
        self.assertEqual(report['missing_files'], names[1:2])
        self.assertEqual(report['mismatched_files'], names[2:3])
        self.assertEqual(report['unsafe_files'], names[3:4])
        self.assertEqual(report['extra_files'], [extra])
        with redirect_stderr(io.StringIO()) as err, redirect_stdout(io.StringIO()) as out:
            self.assertEqual(entry.main(self.args('linux')), 1)
        self.assertFalse(out.getvalue())
        for name in [*names[1:4], extra]:
            self.assertIn(ascii(name), err.getvalue())
        self.assertNotIn('\x1b', err.getvalue())
        origin.gh.assert_not_called()

    def test_links_to_matching_bytes_and_parent_directory_rejected(self):
        name = self.populate('linux')[1]
        path = self.folder / name
        path.unlink()
        alias = self.ci.home / 'alias'
        try:
            path.symlink_to(self.ci.folder / name)
            alias.symlink_to(self.ci.home, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        self.assertEqual(self.check('linux')['unsafe_files'], [name])
        path.unlink()
        path.write_bytes(self.ci.assets[name])
        self.folder = alias / self.folder.name
        self.check('linux')
        self.folder = self.ci.home / self.folder.name
        self.proof = alias / self.ci.proof.name
        self.check('linux')
        origin.gh.assert_not_called()

    def test_unselected_bundles_required_wrong_pin_rejected(self):
        self.populate('linux')
        data = json.loads(self.proof.read_bytes())
        del data['bundles']['proxy-workbench-gui.exe']
        self.proof.write_text(json.dumps(data))
        self.assertEqual(self.check('linux')['code'], 'invalid_proof')
        self.pin = signing.sha(self.proof.read_bytes())
        self.assertEqual(self.check('linux')['code'], 'invalid_proof')
        origin.gh.assert_not_called()

    def test_last_bad_bundle_or_late_extra_invalidates_every_file(self):
        names = self.populate('macos-arm64')
        original = self.proof.read_bytes()
        data = json.loads(original)
        data['bundles'][names[-1]] = data['bundles'][origin.INDEX]
        self.proof.write_text(json.dumps(data))
        self.pin = signing.sha(self.proof.read_bytes())
        report = self.check('macos-arm64')
        self.assertEqual(report['code'], 'attestation')
        self.assertEqual(report['failed_file'], names[-1])
        self.proof.write_bytes(original)
        self.pin = signing.sha(original)
        self.ci.checked.clear()

        def add_extra():
            if len(self.ci.checked) == len(names):
                (self.folder / 'late').write_bytes(b'new')

        self.ci.after_verify = add_extra
        self.check('macos-arm64')
        self.assertEqual(self.ci.checked, names)

    def test_ambiguous_platforms_refused(self):
        mixed = self.args('linux')
        mixed[3:4] = ['--file', str(self.folder / 'file.whl')]
        for argv in [mixed, self.args('linux', 'linux'), self.args('unknown')]:
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                entry.main(argv)
            self.assertEqual(err.exception.code, 2)
        origin.gh.assert_not_called()


@unittest.skipUnless(control.FIXTURE, 'Set PWB_TEST_GH_ATTESTATION_DIR for offline gh verification')
class RealOfflineCheckTests(unittest.TestCase):
    def test_real_gh_rejects_foreign_signed_bundle_for_platform_directory(self):
        fixture = control.GitHubAttestationTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        origin.verify_tagged_bundle(fixture.artifact, fixture.bundle, fixture.root, **control.CONTROL)
        folder = fixture.tmp / 'linux'
        folder.mkdir()
        digests = {name: signing.sha(name.encode()) for name in origin.asset_names(control.TAG)}
        index = origin.checksum_bytes(digests)
        digests[origin.INDEX] = signing.sha(index)
        for name in origin.asset_names(control.TAG, ['linux']):
            (folder / name).write_bytes(name.encode())
        (folder / origin.INDEX).write_bytes(index)
        proof = fixture.tmp / 'proof.json'
        proof.write_bytes(json.dumps(dict(
            format='release-attestations-v1', tag=control.TAG, commit=control.COMMIT, digests=digests,
            root=fixture.root.read_text(encoding='utf-8'),
            bundles=dict.fromkeys(digests, fixture.bundle.read_text(encoding='utf-8')),
        )).encode())
        result = subprocess.run([
            sys.executable, '-m', 'proxy_workbench', 'verify-release', 'check', control.TAG, str(folder),
            '--platform', 'linux', '--commit', control.COMMIT, '--proof', str(proof),
            '--proof-sha256', signing.sha(proof.read_bytes()), '--json',
        ], capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['code'], 'attestation')
        self.assertEqual(report['failed_file'], origin.INDEX)
        self.assertEqual(report['verified_files'], [])
