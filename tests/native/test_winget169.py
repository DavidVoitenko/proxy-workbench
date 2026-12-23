"""Offline WinGet catalog transfer through both simulated native Actions jobs."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import unittest
from unittest import mock

from tests.delivery import test_package_manager_release147 as workflow
from tests.project import test_package_managers as fixtures
import package_managers_winget as winget


VERSION = fixtures.VERSION
ID = 'Example.ProxyWorkbench'
SETUP = f'proxy-workbench-{VERSION}-windows-x64-setup.exe'


class WinGetTests(unittest.TestCase):
    def setUp(self):
        ci = workflow.PublishedReleaseTests()
        self.addCleanup(lambda: self.assertTrue(ci.doCleanups()))
        ci.setUp()
        self.review = ci.release.out
        self.out = ci.release.root / 'catalog'
        self.dist = ci.release.dist
        # The Inno bootstrapper itself may be PE32. The packaged apps are x64.
        build = self.dist / f'proxy-workbench-{VERSION}-windows-x64.manifest.json'
        manifest = json.loads(build.read_bytes())
        setup = self.dist / SETUP
        data = bytearray(setup.read_bytes())
        data[0x80 + 22:0x80 + 26] = b'\x02\x00\x0b\x01'
        setup.write_bytes(data)
        manifest['artifacts'][-1]['sha256'] = workflow.sha(data)
        ci.release.write(build.name, manifest)
        ci.index_release()
        ci.first_stage()
        log = ci.run_stage('win32')
        self.assertIn(SETUP, ci.attested)
        self.pin = workflow.sha((self.review / winget.REPORT).read_bytes())
        self.assertIn('Review report SHA-256: ' + self.pin, log)
        (self.dist / 'SHA256SUMS').write_bytes(ci.data['SHA256SUMS'])
        self.options = dict(review=self.review, dist=self.dist, version=VERSION, commit=workflow.COMMIT,
                            arch='x64', package_id=ID, report_sha256=self.pin)
        self.enterContext(mock.patch.object(winget.origin, 'gh', side_effect=AssertionError('unexpected gh')))
        self.enterContext(mock.patch.object(winget.pm.desktop.subprocess, 'run',
                                            side_effect=AssertionError('unexpected subprocess')))

    def cli(self, *, check=False, fail=None, **options):
        mode = '--check' if check else '--out'
        args = [mode, str(options.pop('out', self.out))]
        for key, value in (self.options | options).items():
            args.extend(['--' + key.replace('_', '-'), str(value)])
        with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
            try:
                code = winget.main(args)
            except SystemExit as error:
                code = error.code
        if fail:
            self.assertNotEqual(code, 0)
            self.assertIn(fail, stderr.getvalue())
            return
        self.assertEqual(code, 0, stderr.getvalue())
        return json.loads(stdout.getvalue())

    def test_create_and_recheck_uses_tagged_metadata_and_candidate_id(self):
        report = self.cli()
        self.assertEqual(report, self.cli(check=True))
        self.assertFalse(report['submitted'])
        self.assertFalse(report['targets']['winget']['signed'])
        self.assertEqual(report['review_sha256'], self.pin)
        folder = self.out / 'manifests/e/Example/ProxyWorkbench' / VERSION
        self.assertEqual(report['manifest_dir'], folder.relative_to(self.out).as_posix())
        for suffix, kind in [('', 'version'), ('.installer', 'installer'), ('.locale.en-US', 'defaultLocale')]:
            path = folder / f'{ID}{suffix}.yaml'
            raw = path.read_bytes()
            self.assertEqual(report['files'][path.relative_to(self.out).as_posix()], workflow.sha(raw))
            text = raw.decode()
            for field, value in [('PackageIdentifier', ID), ('PackageVersion', VERSION), ('ManifestType', kind)]:
                self.assertIn(f'{field}: "{value}"', text)
            if kind == 'version':
                self.assertIn('DefaultLocale: "en-US"', text)
                self.assertNotIn('DefaultPackageLocale', text)
            if kind == 'defaultLocale':
                self.assertIn('Description: "Tagged build"', text)
                self.assertIn('PackageLocale: "en-US"', text)
            if kind == 'installer':
                self.assertIn('Architecture: "x64"', text)
                self.assertIn(winget.pm.release_url(VERSION, SETUP), text)
                self.assertIn(workflow.sha((self.dist / SETUP).read_bytes()).upper(), text)
        self.assertEqual(len(report['files']), 3)
        self.cli(fail='new local directory')
        self.assertEqual(report, self.cli(check=True))

    def test_wrong_release_architecture_and_identifier_cannot_write(self):
        self.cli(commit='1' * 40, fail='commit')
        self.cli(version='3.1.1', fail='version')
        self.cli(version='3.1.0rc1', fail='version')
        self.cli(arch='arm64', fail='--arch')
        self.cli(package_id='../A.B', fail='identifier')
        self.cli(package_id='Example.' + 'x' * 33, fail='identifier')
        self.cli(package_id='Example.NUL', fail='device')
        self.cli(report_sha256='1' * 64, fail='Actions log')
        self.cli(out=self.dist / 'new', fail='outside')
        self.assertFalse(self.out.exists())
        self.assertFalse((self.dist / 'new').exists())

    def test_local_draft_cannot_substitute_for_the_review_even_with_a_supplied_hash(self):
        path = self.review / winget.REPORT
        report = json.loads(path.read_bytes())
        del report['release']
        path.write_text(json.dumps(report))
        self.cli(report_sha256=workflow.sha(path.read_bytes()), fail='Actions review')
        self.assertFalse(self.out.exists())

    def test_catalog_file_edit_with_recalculated_hashes_is_not_trusted(self):
        report = self.cli()
        relative = report['manifest_dir'] + '/' + ID + '.installer.yaml'
        path = self.out / relative
        path.write_bytes(path.read_bytes().replace(b'github.com', b'example.com'))
        report['files'][relative] = workflow.sha(path.read_bytes())
        raw = (json.dumps(report, indent=2, sort_keys=True) + '\n').encode()
        (self.out / winget.REPORT).write_bytes(raw)
        digests = {winget.REPORT: workflow.sha(raw), **report['files']}
        (self.out / 'SHA256SUMS').write_bytes(winget.origin.checksum_bytes(digests))
        self.cli(check=True, fail='differs')
        self.assertIn(b'example.com', path.read_bytes())

    def test_rewritten_report_and_matching_bundle_checksums_still_fail(self):
        path = self.review / winget.REPORT
        report = json.loads(path.read_bytes())
        report['targets']['winget']['signed'] = True
        path.write_text(json.dumps(report))
        new_pin = workflow.sha(path.read_bytes())
        sums = self.review / 'SHA256SUMS'
        sums.write_bytes(sums.read_bytes().replace(self.pin.encode(), new_pin.encode()))
        self.cli(fail='Actions log')
        self.assertFalse(self.out.exists())

    def test_replaced_index_installer_or_review_stops_staging(self):
        for path, error in [(self.dist / SETUP, 'artifact_mismatch'),
                            (self.dist / 'SHA256SUMS', 'Release index'),
                            (self.review / 'SHA256SUMS', 'differs'),
                            (next(self.review.rglob('*.installer.yaml')), 'differs')]:
            original = path.read_bytes()
            path.write_bytes(original[:-1] + b'!')
            self.cli(fail=error)
            self.assertFalse(self.out.exists())
            path.write_bytes(original)

    def test_read_only_validation_detects_extra_missing_linked_and_changed_files(self):
        folder = self.out / self.cli()['manifest_dir']
        installer = folder / f'{ID}.installer.yaml'
        raw = installer.read_bytes()
        installer.write_bytes(raw.replace(b'"x64"', b'"arm64"'))
        self.cli(check=True, fail='differs')
        stray = folder / 'extra.yaml'
        installer.rename(stray)
        self.cli(check=True, fail='file set')
        installer.write_bytes(raw)
        self.cli(check=True, fail='file set')
        stray.unlink()
        installer.rename(self.dist / 'same.yaml')
        installer.symlink_to(self.dist / 'same.yaml')
        self.cli(check=True, fail='link')
        self.assertTrue(installer.is_symlink())

    def test_changed_setup_during_stage_discards_temporary_tree(self):
        original = winget.validate_tree

        def swap(root, expected):
            original(root, expected)
            if root != self.review:
                (self.dist / SETUP).write_bytes(b'changed')

        with mock.patch.object(winget, 'validate_tree', side_effect=swap):
            self.cli(fail='changed_during_check')
        self.assertFalse(self.out.exists())
