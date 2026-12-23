"""A full online proof can authenticate two local files without a live lookup."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import runpy
import sys
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.delivery import release_provenance as origin
from tests.delivery import test_signing201 as signing


class SingleAssetTests(unittest.TestCase):
    def setUp(self):
        # The existing gh double checks the workflow, tag ref, repository,
        # commit, predicate, trusted root and digest of each actual file.
        self.ci = signing.OfflineReleaseTests()
        self.addCleanup(self.ci.doCleanups)
        self.ci.setUp()
        self.pin = self.ci.save()
        self.ci.action = 'check'
        self.ci.checked.clear()
        origin.gh.reset_mock()
        self.folder = self.ci.home / 'offline downloads'
        self.folder.mkdir()
        self.setup = self.folder / 'proxy-workbench-9.8.7-windows-x64-setup.exe'
        self.index = self.folder / origin.INDEX
        for path in self.setup, self.index:
            path.write_bytes(self.ci.assets[path.name])

    def args(self, path=None, *, pin=None, commit=signing.COMMIT):
        return ['check', signing.TAG, '--file', str(path or self.setup), '--commit', commit,
                '--proof', str(self.ci.proof), '--proof-sha256', pin or self.pin]

    def check(self, path=None, *, code=0, **options):
        self.ci.checked.clear()
        args = ['verify-release', *self.args(path, **options), '--json']
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(entry.main(args), code, output.getvalue())
        self.assertNotIn(str(self.folder), output.getvalue())
        report = json.loads(output.getvalue())
        self.assertEqual(report['ok'], code == 0)
        self.assertTrue(report['offline'])
        self.assertEqual(report['scope'], 'file')
        self.assertFalse(report['publisher_verified'])
        self.assertFalse(report['malware_scan_performed'])
        if code:
            self.assertEqual(report['verified_files'], [])
            self.assertNotIn('proof_sha256', report)
        else:
            expected = sorted([origin.INDEX, (path or self.setup).name])
            self.assertEqual(report['verified_files'], expected)
            self.assertEqual(self.ci.checked, expected)
            self.assertEqual(report['proof_sha256'], self.pin)
        return report

    def test_only_selected_package_and_index_are_checked(self):
        self.check(pin=self.pin.upper(), commit=signing.COMMIT.upper())
        self.assertEqual([Path(call.args[2]) for call in origin.gh.call_args_list], [self.index, self.setup])
        mac = self.folder / 'proxy-workbench-9.8.7-macos-arm64.dmg'
        mac.write_bytes(self.ci.assets[mac.name])
        self.setup.write_bytes(b'unrelated corrupt file')
        self.check(mac)
        with redirect_stdout(io.StringIO()) as output:
            args = self.args()
            args[2:4] = [str(self.folder)]
            self.assertEqual(entry.main(['verify-release', *args, '--json']), 1)
        report = json.loads(output.getvalue())
        self.assertEqual(report['scope'], 'release')
        self.assertEqual(report['verified_files'], [])

    def test_wrapper_names_both_files_in_plain_output(self):
        with (patch.object(sys, 'argv', [str(signing.SCRIPT), *self.args()]),
              patch.object(sys, 'path', sys.path.copy()), redirect_stdout(io.StringIO()) as output,
              self.assertRaises(SystemExit) as result):
            runpy.run_path(str(signing.SCRIPT), run_name='__main__')
        self.assertEqual(result.exception.code, 0)
        for name in [origin.INDEX, self.setup.name]:
            self.assertIn(name, output.getvalue())
        self.assertNotIn(str(self.folder), output.getvalue())

    def test_unknown_names_missing_list_and_bad_pins_fail_before_gh(self):
        for name in ['setup.exe', origin.CATALOG, origin.INDEX, self.setup.name.upper()]:
            with self.subTest(name=name):
                path = self.folder / name
                if not path.exists():
                    path.write_bytes(self.setup.read_bytes())
                self.check(path, code=1)
        self.check(commit='1' * 40, code=1)
        self.check(pin='0' * 64, code=1)
        self.index.unlink()
        self.check(code=1)
        origin.gh.assert_not_called()

    def test_cannot_select_an_alias(self):
        self.setup.unlink()
        try:
            self.setup.symlink_to(self.ci.folder / self.setup.name)
        except OSError as exc:
            self.skipTest(str(exc))
        self.check(code=1)
        origin.gh.assert_not_called()

    def test_changed_installer_list_or_both_fail_before_gh(self):
        self.setup.write_bytes(b'changed')
        self.assertEqual(self.check(code=1)['failed_file'], self.setup.name)
        digests = json.loads(self.ci.proof.read_bytes())['digests']
        digests[self.setup.name] = signing.sha(self.setup.read_bytes())
        self.index.write_bytes(origin.checksum_bytes(digests))
        self.assertEqual(self.check(code=1)['failed_file'], origin.INDEX)
        self.setup.write_bytes(self.ci.assets[self.setup.name])
        self.assertEqual(self.check(code=1)['failed_file'], origin.INDEX)
        origin.gh.assert_not_called()

    def test_entire_proof_required_and_index_reconstructed_even_for_unselected_assets(self):
        raw = self.ci.proof.read_bytes()
        unused = 'proxy-workbench-cli.exe'
        for key, value in [('digests', None), ('bundles', None), ('bundles', ' '),
                           ('digests', '0' * 64), ('digests', 'not a digest')]:
            with self.subTest(key=key, value=value):
                proof = json.loads(raw)
                if value is None:
                    del proof[key][unused]
                else:
                    proof[key][unused] = value
                if value == 'not a digest':
                    self.index.write_bytes(origin.checksum_bytes(proof['digests']))
                    proof['digests'][origin.INDEX] = signing.sha(self.index.read_bytes())
                self.ci.proof.write_bytes(json.dumps(proof).encode())
                self.check(pin=signing.sha(self.ci.proof.read_bytes()), code=1)
        origin.gh.assert_not_called()

    def test_both_attestations_required_no_online_fallback(self):
        raw = self.ci.proof.read_bytes()
        for name in [self.setup.name, origin.INDEX]:
            with self.subTest(name=name):
                proof = json.loads(raw)
                proof['bundles'][name] = proof['bundles']['proxy-workbench-cli.exe']
                self.ci.proof.write_bytes(json.dumps(proof).encode())
                report = self.check(pin=signing.sha(self.ci.proof.read_bytes()), code=1)
                self.assertEqual(report['code'], 'attestation')
                self.assertEqual(report['failed_file'], name)

    def test_mutation_after_last_attestation_invalidates_result(self):
        for path in [self.index, self.setup, self.ci.proof]:
            with self.subTest(name=path.name):
                original = path.read_bytes()

                def change():
                    if len(self.ci.checked) == 2:
                        path.write_bytes(b'changed after verification')

                self.ci.after_verify = change
                self.check(code=1)
                self.assertEqual(len(self.ci.checked), 2)
                path.write_bytes(original)

    def test_ambiguous_missing_or_online_selection_is_a_usage_error(self):
        args = self.args()
        for options in [args + args[2:4], args + [str(self.folder)], args[:2] + args[4:],
                        args[:-2], ['save', *args[1:-2], str(self.folder)]]:
            with (self.subTest(options=options), redirect_stderr(io.StringIO()),
                  self.assertRaises(SystemExit) as result):
                entry.main(['verify-release', *options])
            self.assertEqual(result.exception.code, 2)
        origin.gh.assert_not_called()
