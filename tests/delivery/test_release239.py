"""Offline discovery of arbitrary release downloads through the installed CLI."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery import release_provenance as origin
from tests.delivery import test_signing201 as signing


class DownloadSubsetTests(unittest.TestCase):
    def setUp(self):
        # The gh double validates offline mode, policy flags, root and each bundle.
        self.ci = signing.OfflineReleaseTests()
        self.addCleanup(self.ci.doCleanups)
        self.ci.setUp()
        self.pin = self.ci.save()
        self.ci.action = 'check'
        self.ci.checked.clear()
        origin.gh.reset_mock()
        self.folder = self.ci.home / 'partial release'
        self.folder.mkdir()
        self.index, self.mac, self.cli, self.gui = [
            self.folder / name for name in (origin.INDEX, 'proxy-workbench-9.8.7-macos-arm64.dmg',
                                            'proxy-workbench-cli.exe', 'proxy-workbench-gui.exe')]
        for path in self.index, self.mac, self.cli, self.gui:
            path.write_bytes(self.ci.assets[path.name])

    def args(self):
        return ['verify-release', 'check', signing.TAG, str(self.folder), '--subset', '--commit',
                signing.COMMIT, '--proof', str(self.ci.proof), '--proof-sha256', self.pin]

    def check(self, success=False, strict=False):
        args = self.args()
        if strict:
            args.remove('--subset')
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(entry.main([*args, '--json']), 0 if success else 1, out.getvalue())
        self.assertNotIn(str(self.ci.home), out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report['scope'], 'release' if strict else 'subset')
        self.assertTrue(report['offline'])
        self.assertEqual(report['ok'], success)
        if not success:
            self.assertEqual(report['verified_files'], [])
            self.assertNotIn('digests', report)
            self.assertNotIn('proof_sha256', report)
            self.assertFalse(report.get('complete_release'))
        return report

    def change_proof(self, change):
        proof = json.loads(self.ci.proof.read_bytes())
        change(proof)
        self.ci.proof.write_bytes(json.dumps(proof).encode())
        self.pin = signing.sha(self.ci.proof.read_bytes())

    def test_arbitrary_folder_and_strict_default(self):
        self.assertIn('SHA256SUMS-macos-arm64', self.check(strict=True)['missing_files'])
        origin.gh.assert_not_called()
        names = sorted(p.name for p in self.folder.iterdir())
        report = self.check(success=True)
        self.assertEqual(report['verified_files'], names)
        self.assertEqual(self.ci.checked, names)
        self.assertEqual(report['file_checks'], dict.fromkeys(names, dict(sha256='passed', origin='passed')))
        self.assertFalse(report['complete_release'])
        self.folder = self.ci.folder
        self.assertTrue(self.check(success=True)['complete_release'])
        self.assertEqual(self.check(success=True, strict=True)['verified_files'], sorted(self.ci.assets))

    def test_hash_and_bundle_failures_do_not_hide_other_results(self):
        self.mac.write_bytes(b'replaced')
        self.change_proof(lambda data: data['bundles'].update({self.cli.name: data['bundles'][origin.INDEX]}))
        report = self.check()
        self.assertEqual(report['mismatched_files'], [self.mac.name])
        self.assertEqual(self.ci.checked, [origin.INDEX, self.cli.name, self.gui.name])
        rows = report['file_checks']
        self.assertEqual(rows[self.mac.name], dict(sha256='failed', origin='not_checked'))
        self.assertEqual(rows[self.cli.name], dict(sha256='passed', origin='failed'))
        self.assertEqual(rows[self.gui.name], dict(sha256='passed', origin='passed'))
        self.assertEqual(report['checks'], dict(release='passed', sha256='failed', origin='failed'))
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(entry.main(self.args()), 1)
        self.assertFalse(out.getvalue())
        for name in rows:
            self.assertIn(name, err.getvalue())
        self.assertNotIn(str(self.folder), err.getvalue())

    def test_bad_attestations_recorded_individually(self):
        self.change_proof(lambda d: d['bundles'].update(dict.fromkeys(
            [self.mac.name, self.gui.name], d['bundles'][origin.INDEX])))
        report = self.check()
        self.assertEqual(report['code'], 'attestation')
        self.assertEqual(report['checks']['sha256'], 'passed')
        self.assertEqual([n for n, row in report['file_checks'].items() if row['origin'] == 'failed'],
                         [self.mac.name, self.gui.name])

    def test_shared_index_and_complete_proof_are_mandatory(self):
        self.index.unlink()
        self.assertEqual(self.check()['missing_files'], [origin.INDEX])
        self.index.write_bytes(self.ci.assets[origin.INDEX].replace(b'\n', b'\r\n'))
        self.assertEqual(self.check()['mismatched_files'], [origin.INDEX])
        self.index.write_bytes(self.ci.assets[origin.INDEX])
        self.change_proof(lambda d: d['bundles'].pop('SHA256SUMS-macos-arm64'))
        self.assertEqual(self.check()['code'], 'invalid_proof')
        origin.gh.assert_not_called()

    def test_bad_index_bundle_blocks_every_download(self):
        self.change_proof(lambda d: d['bundles'].update({origin.INDEX: d['bundles'][self.mac.name]}))
        report = self.check()
        self.assertEqual(self.ci.checked, [origin.INDEX])
        self.assertEqual(report['file_checks'][self.cli.name]['origin'], 'not_checked')

    def test_extras_links_and_index_alone_fail_before_gh(self):
        extra = self.folder / 'SHA256SUMS (1)'
        extra.write_bytes(self.index.read_bytes())
        self.cli.unlink()
        self.cli.hardlink_to(self.ci.folder / self.cli.name)
        report = self.check()
        self.assertEqual(report['extra_files'], [extra.name])
        self.assertEqual(report['unsafe_files'], [self.cli.name])
        for path in extra, self.cli, self.gui, self.mac:
            path.unlink()
        self.assertEqual(self.check()['code'], 'local_files')
        self.index.unlink()
        self.assertEqual(self.check()['missing_files'], [origin.INDEX])
        origin.gh.assert_not_called()

    def test_symbolic_link_to_valid_file_is_unsafe(self):
        self.mac.unlink()
        try:
            self.mac.symlink_to(self.ci.folder / self.mac.name)
        except OSError as error:
            self.skipTest(str(error))
        self.assertEqual(self.check()['unsafe_files'], [self.mac.name])
        origin.gh.assert_not_called()

    def test_late_change_invalidates_even_previously_verified_rows(self):
        def replace():
            if self.ci.checked[-1] == self.gui.name:
                self.index.write_bytes(b'replaced')
        self.ci.after_verify = replace
        report = self.check()
        self.assertEqual(report['code'], 'changed')
        for row in report['file_checks'].values():
            self.assertEqual(set(row.values()), {'invalidated'})

    def test_late_extra_rejects_even_a_previously_missing_allowed_name(self):
        def add():
            if self.ci.checked[-1] == self.gui.name:
                name = 'SHA256SUMS-macos-arm64'
                (self.folder / name).write_bytes(self.ci.assets[name])
        self.ci.after_verify = add
        report = self.check()
        self.assertEqual(set(report['checks'].values()), {'invalidated'})
        for row in report['file_checks'].values():
            self.assertEqual(set(row.values()), {'invalidated'})

    def test_original_case_and_no_catalog_or_hidden_extras(self):
        self.index.rename(self.folder / 'wrong')
        (self.folder / 'wrong').rename(self.folder / 'sha256sums')
        (self.folder / origin.CATALOG).write_text('{}')
        (self.folder / '.hidden').mkdir()
        report = self.check()
        self.assertEqual(report['missing_files'], [origin.INDEX])
        self.assertEqual(report['extra_files'], ['.hidden', 'sha256sums', origin.CATALOG])
        origin.gh.assert_not_called()

    def test_mixed_scopes_are_usage_errors(self):
        args = self.args()
        for bad in [args + ['--platform', 'linux'], args + ['--checksums', str(self.index)],
                    [*args[:3], '--file', str(self.mac), *args[4:]], [args[0], 'save', *args[2:-2]]]:
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stopped:
                entry.main(bad)
            self.assertEqual(stopped.exception.code, 2)
        origin.gh.assert_not_called()
