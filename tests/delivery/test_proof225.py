"""An offline recipient can verify a selection as one unit."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery import release_provenance as origin
from tests.delivery import test_signing201 as signing


class SelectedAssetTests(unittest.TestCase):
    def setUp(self):
        # The gh double enforces offline mode, workflow, tag, root, commit and
        # a matching saved bundle for every file passed to attestation verify.
        self.ci = signing.OfflineReleaseTests()
        self.addCleanup(self.ci.doCleanups)
        self.ci.setUp()
        self.pin = self.ci.save()
        self.ci.action = 'check'
        self.ci.checked.clear()
        origin.gh.reset_mock()
        self.folder = self.ci.home / 'recipient downloads'
        self.folder.mkdir()
        self.paths = [self.folder / ('proxy-workbench-9.8.7-' + name) for name in (
            'windows-x64-setup.exe', 'windows-x64-portable.zip',
            'macos-arm64.dmg', 'macos-arm64.manifest.json')]
        self.index = self.folder / origin.INDEX
        for path in [*self.paths, self.index]:
            path.write_bytes(self.ci.assets[path.name])

    def args(self, paths=None):
        flags = [flag for path in paths or self.paths for flag in ('--file', str(path))]
        return ['verify-release', 'check', signing.TAG, *flags, '--commit', signing.COMMIT,
                '--proof', str(self.ci.proof), '--proof-sha256', self.pin]

    def check(self, paths=None, *, code=1):
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(entry.main([*self.args(paths), '--json']), code, output.getvalue())
        self.assertNotIn(str(self.ci.home), output.getvalue())
        report = json.loads(output.getvalue())
        self.assertEqual(report['scope'], 'files')
        self.assertTrue(report['offline'])
        self.assertEqual(report['ok'], code == 0)
        if code:
            self.assertEqual(report['verified_files'], [])
            self.assertNotIn('proof_sha256', report)
        return report

    def test_one_directory_read_and_one_attestation_per_checked_file(self):
        (self.folder / 'proxy-workbench-cli.exe').write_bytes(b'ignored')
        original = Path.iterdir
        with patch.object(Path, 'iterdir', autospec=True, side_effect=original) as listing:
            report = self.check(code=0)
        self.assertEqual(sum(call.args == (self.folder,) for call in listing.call_args_list), 1)
        names = sorted([origin.INDEX, *(path.name for path in self.paths)])
        self.assertEqual(report['verified_files'], names)
        self.assertEqual(report['proof_sha256'], self.pin)
        self.assertEqual(self.ci.checked, names)
        self.assertEqual(origin.gh.call_count, len(names))
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(entry.main(self.args(self.paths[:2])), 0)
        self.assertNotIn(str(self.folder), output.getvalue())
        for path in [self.index, *self.paths[:2]]:
            self.assertEqual(output.getvalue().count(path.name), 1)
        self.assertNotIn(self.paths[-1].name, output.getvalue())

    def test_duplicate_paths_and_directory_mixing_are_usage_errors(self):
        for extra in (['--file', str(self.paths[0])], [str(self.folder)]):
            with (self.subTest(extra=extra), redirect_stderr(io.StringIO()),
                  self.assertRaises(SystemExit) as result):
                entry.main(self.args() + extra)
            self.assertEqual(result.exception.code, 2)
        origin.gh.assert_not_called()

    def test_different_folder_release_or_reserved_names_fail_before_gh(self):
        # The correct same-named sibling exists. It must never be used in
        # place of a file requested from another directory.
        for path in [self.ci.folder / self.paths[1].name, self.ci.folder / self.paths[0].name,
                     self.folder / self.paths[1].name.replace('9.8.7', '9.8.6'),
                     self.index, self.folder / origin.CATALOG]:
            with self.subTest(path=path):
                if not path.exists():
                    path.write_bytes(b'unexpected')
                self.check([self.paths[0], path])
        self.paths[-1].unlink()
        self.check()
        origin.gh.assert_not_called()

    def test_all_digests_and_complete_proof_required_before_gh(self):
        self.paths[0].write_bytes(b'replaced')
        self.assertEqual(self.check()['failed_file'], self.paths[0].name)
        self.paths[0].write_bytes(self.ci.assets[self.paths[0].name])
        self.index.write_bytes(b'replaced')
        self.assertEqual(self.check()['failed_file'], origin.INDEX)
        self.index.write_bytes(self.ci.assets[origin.INDEX])
        self.pin = '0' * 64
        self.check()
        proof = json.loads(self.ci.proof.read_bytes())
        del proof['bundles']['proxy-workbench-cli.exe']
        self.ci.proof.write_bytes(json.dumps(proof).encode())
        self.pin = signing.sha(self.ci.proof.read_bytes())
        self.assertEqual(self.check()['code'], 'invalid_proof')
        origin.gh.assert_not_called()

    def test_last_attestation_failure_never_reports_partial_success(self):
        proof = json.loads(self.ci.proof.read_bytes())
        last = max(path.name for path in self.paths)
        proof['bundles'][last] = proof['bundles'][origin.INDEX]
        self.ci.proof.write_bytes(json.dumps(proof).encode())
        self.pin = signing.sha(self.ci.proof.read_bytes())
        report = self.check()
        self.assertEqual(report['code'], 'attestation')
        self.assertEqual(report['failed_file'], last)
        self.assertEqual(len(self.ci.checked), len(self.paths) + 1)
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(entry.main(self.args()), 1)
        self.assertFalse(out.getvalue())
        self.assertIn(last, err.getvalue())

    def test_change_to_earlier_file_during_last_verification_fails(self):
        def replace():
            if len(self.ci.checked) == len(self.paths) + 1:
                self.paths[-1].write_bytes(b'changed')

        self.ci.after_verify = replace
        self.check()
        self.assertEqual(len(self.ci.checked), len(self.paths) + 1)
