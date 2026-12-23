"""Check one download against a separately stored release list and saved proof."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery import release_provenance as origin
from tests.delivery import test_integrity216 as control, test_signing201 as signing


class DetachedListTests(unittest.TestCase):
    def setUp(self):
        # This fixture simulates gh, including the repository, workflow, tag,
        # commit and bundle checks. No network or real signing keys.
        self.ci = signing.OfflineReleaseTests()
        self.addCleanup(self.ci.doCleanups)
        self.ci.setUp()
        self.pin = self.ci.save()
        self.ci.action = 'check'
        self.ci.checked.clear()
        origin.gh.reset_mock()
        self.index = self.ci.home / origin.INDEX
        self.index.write_bytes(self.ci.assets[origin.INDEX])
        self.folder = self.ci.home / 'one download'
        self.folder.mkdir()
        self.package = self.folder / 'proxy-workbench-cli.exe'
        self.package.write_bytes(self.ci.assets[self.package.name])

    def args(self):
        return ['verify-release', 'check', signing.TAG, '--file', str(self.package),
                '--checksums', str(self.index), '--commit', signing.COMMIT,
                '--proof', str(self.ci.proof), '--proof-sha256', self.pin]

    def verify(self, *extra, success=False):
        with redirect_stdout(io.StringIO()) as output:
            code = entry.main([*self.args(), *extra, '--json'])
        self.assertEqual(code, 0 if success else 1, output.getvalue())
        self.assertNotIn(str(self.ci.home), output.getvalue())
        report = json.loads(output.getvalue())
        self.assertEqual(report['ok'], success)
        self.assertTrue(report['offline'])
        self.assertFalse(report['publisher_verified'])
        if not success:
            self.assertEqual(report['verified_files'], [])
            self.assertNotIn('proof_sha256', report)
            self.assertNotIn('digests', report)
        return report

    def test_only_selected_download_and_separate_list_are_attested(self):
        self.assertEqual(list(self.folder.iterdir()), [self.package])
        report = self.verify(success=True)
        self.assertEqual(report['checks'], dict(release='passed', sha256='passed', origin='passed'))
        self.assertEqual(report['repository'], origin.REPOSITORY)
        self.assertEqual(report['workflow'], origin.WORKFLOW)
        self.assertEqual(report['tag'], signing.TAG)
        self.assertEqual(report['commit'], signing.COMMIT)
        self.assertEqual(report['proof_sha256'], self.pin)
        self.assertEqual(report['verified_files'], [origin.INDEX, self.package.name])
        self.assertEqual(report['digests'], {p.name: signing.sha(p.read_bytes()) for p in (self.index, self.package)})
        self.assertEqual([Path(c.args[2]) for c in origin.gh.call_args_list], [self.index, self.package])
        self.assertEqual(list(self.folder.iterdir()), [self.package])

    def test_explicit_list_never_falls_back_to_matching_sibling(self):
        (self.folder / origin.INDEX).write_bytes(self.index.read_bytes())
        self.index.write_bytes(b'wrong list')
        report = self.verify()
        self.assertEqual(report['checks'], dict(release='passed', sha256='failed', origin='not_checked'))
        self.assertEqual(report['mismatched_files'], [origin.INDEX])
        self.index.unlink()
        self.assertEqual(self.verify()['missing_files'], [origin.INDEX])
        self.index.hardlink_to(self.folder / origin.INDEX)
        self.assertEqual(self.verify()['unsafe_files'], [origin.INDEX])
        origin.gh.assert_not_called()

    def test_wrong_pin_or_commit_and_modified_package_fail_at_different_steps(self):
        self.package.write_bytes(b'replaced')
        self.assertEqual(self.verify()['mismatched_files'], [self.package.name])
        original = json.loads(self.ci.proof.read_bytes())
        self.pin = '0' * 64
        self.assertEqual(self.verify()['code'], 'invalid_proof')
        for change in [dict(commit='0' * 40), dict(tag='v9.8.6')]:
            self.ci.proof.write_text(json.dumps(original | change))
            self.pin = signing.sha(self.ci.proof.read_bytes())
            self.assertEqual(self.verify()['checks'],
                             dict(release='failed', sha256='not_checked', origin='not_checked'))
        origin.gh.assert_not_called()

    def test_bad_package_attestation_is_distinct_from_good_hash(self):
        proof = json.loads(self.ci.proof.read_bytes())
        proof['bundles'][self.package.name] = proof['bundles'][origin.INDEX]
        self.ci.proof.write_text(json.dumps(proof))
        self.pin = signing.sha(self.ci.proof.read_bytes())
        report = self.verify()
        self.assertEqual(report['checks'], dict(release='passed', sha256='passed', origin='failed'))
        self.assertEqual(report['failed_file'], self.package.name)
        self.assertEqual(self.ci.checked, [origin.INDEX, self.package.name])

    def test_late_list_replacement_invalidates_all_results(self):
        def change():
            if len(self.ci.checked) == 2:
                self.index.write_bytes(b'changed after second check')
        self.ci.after_verify = change
        report = self.verify()
        self.assertEqual(report['code'], 'changed')
        self.assertEqual(set(report['checks'].values()), {'invalidated'})

    def test_change_between_attestations_invalidates_initial_hash(self):
        self.ci.after_verify = lambda: self.package.write_bytes(b'replaced')
        report = self.verify()
        self.assertEqual(report['code'], 'changed')
        self.assertEqual(set(report['checks'].values()), {'invalidated'})
        self.assertEqual(self.ci.checked, [origin.INDEX])

    def test_plain_output_includes_repository_and_three_checks(self):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(entry.main(self.args()), 0)
        text = output.getvalue()
        for name in [origin.REPOSITORY, signing.TAG, signing.COMMIT, self.package.name, 'SHA-256', 'GitHub Actions']:
            self.assertIn(name, text)
        self.assertEqual(text.count(' — '), 3)
        self.assertNotIn(str(self.ci.home), text)

    def test_several_downloads_share_one_explicit_list(self):
        other = self.folder / 'proxy-workbench-gui.exe'
        other.write_bytes(self.ci.assets[other.name])
        report = self.verify('--file', str(other), success=True)
        self.assertEqual(report['scope'], 'files')
        self.assertEqual(self.ci.checked, [origin.INDEX, self.package.name, other.name])

    def test_wrong_name_duplicate_and_directory_use_are_usage_errors(self):
        args = self.args()
        for bad in [args + args[5:7], args[:3] + [str(self.folder)] + args[5:],
                    args[:6] + [str(self.index.with_name('SHA256SUMS.sha256'))] + args[7:]]:
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                entry.main(bad)
            self.assertEqual(stopped.exception.code, 2)
        origin.gh.assert_not_called()


@unittest.skipUnless(control.FIXTURE, 'Set PWB_TEST_GH_ATTESTATION_DIR for real offline gh')
class ForeignReleaseTests(unittest.TestCase):
    def test_checkout_rejects_foreign_bundle_despite_matching_local_hashes(self):
        fx = control.GitHubAttestationTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        origin.verify_tagged_bundle(fx.artifact, fx.bundle, fx.root, **control.CONTROL)
        folder = fx.tmp / 'downloads'
        folder.mkdir()
        package = folder / 'proxy-workbench-cli.exe'
        package.write_bytes(package.name.encode())
        digests = {name: signing.sha(name.encode()) for name in origin.asset_names(control.TAG)}
        index = fx.tmp / origin.INDEX
        index.write_bytes(origin.checksum_bytes(digests))
        digests[origin.INDEX] = signing.sha(index.read_bytes())
        proof = fx.tmp / 'proof.json'
        proof.write_text(json.dumps(dict(
            format='release-attestations-v1', tag=control.TAG, commit=control.COMMIT, digests=digests,
            root=fx.root.read_text(encoding='utf-8'),
            bundles=dict.fromkeys(digests, fx.bundle.read_text(encoding='utf-8')))))
        result = subprocess.run([
            sys.executable, '-B', str(signing.SCRIPT), 'check', control.TAG, '--file', str(package),
            '--checksums', str(index), '--commit', control.COMMIT, '--proof', str(proof),
            '--proof-sha256', signing.sha(proof.read_bytes()), '--json',
        ], capture_output=True, timeout=90)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['checks'], dict(release='passed', sha256='passed', origin='failed'))
        self.assertEqual(report['code'], 'attestation')
        self.assertEqual(report['failed_file'], origin.INDEX)
        self.assertEqual(report['verified_files'], [])
