"""Offline catalog handoff using the same synthetic builds as the manifest generator."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import shutil
from unittest import mock

from tests.project import test_package_managers as fixtures
import package_managers_catalog as catalog

CASK = 'Casks/proxy-workbench.rb'
SCOOP = 'bucket/proxy-workbench.json'
FIRST = '3.9.0'
NEXT = '3.10.0'


def contents(root):
    return {path.relative_to(root).as_posix(): path.read_bytes()
            for path in root.rglob('*') if path.is_file()}


class CatalogTests(fixtures.PackageManagerTestCase):
    def setUp(self):
        super().setUp()
        self.tap = self.release.root / 'tap'
        self.bucket = self.release.root / 'bucket'
        self.tap.mkdir()
        self.bucket.mkdir()
        self.first = self.release.root / 'first'
        self.next = self.release.root / 'next'
        self.both = ['--tap', self.tap, '--bucket', self.bucket]
        self.enterContext(mock.patch.object(fixtures.pm.desktop, '_which', return_value=True))
        self.probes = self.enterContext(mock.patch.object(fixtures.pm.desktop.subprocess, 'run'))
        self.build(FIRST)

    def build(self, version, *, signed=True, notarized=True):
        self.release.dist = self.release.root / version
        self.release.dist.mkdir()
        with mock.patch.object(fixtures, 'VERSION', version):
            self.release.windows()
            for arch in fixtures.pm.MAC_ARCHES:
                self.release.macos(arch, signed=signed, notarized=notarized)
        runner = fixtures.mac_runner(signed=signed, notarized=notarized)
        self.probes.side_effect = lambda command, **options: runner(command)

    def run_cli(self, out, version, *options, failure=None):
        args = ['--out', out, '--dist', self.release.dist, '--version', version, *options]
        with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
            code = catalog.main(list(map(str, args)))
        self.assertEqual(code, int(failure is not None), stderr.getvalue())
        if failure is not None:
            self.assertIn(failure, stderr.getvalue())
            return
        files = contents(out)
        sums = files.pop('SHA256SUMS')
        self.assertEqual(sums, catalog.origin.checksum_bytes({k: catalog.sha(v) for k, v in files.items()}))
        report = json.loads(files.pop('package-managers.json'))
        self.assertEqual(report, json.loads(stdout.getvalue()))
        self.assertEqual(report['files'], {k: catalog.sha(v) for k, v in files.items()})
        self.assertFalse(report['submitted'])
        return report

    def install_first(self):
        report = self.run_cli(self.first, FIRST, *self.both)
        shutil.copytree(self.first / 'homebrew-tap', self.tap, dirs_exist_ok=True)
        shutil.copytree(self.first / 'scoop-bucket', self.bucket, dirs_exist_ok=True)
        return report

    def test_create_and_upgrade_both_catalogs_reproducibly_without_editing_them(self):
        before = self.install_first()
        self.assertEqual(before['replaces'], {})
        self.assertIsNone(before['previous_version'])
        (self.bucket / 'other.txt').write_bytes(b'owner file')
        roots = (self.tap, self.bucket, self.first)
        original = list(map(contents, roots))
        self.build(NEXT)
        args = [*self.both, '--previous', self.first]
        report = self.run_cli(self.next, NEXT, *args)
        self.assertEqual(report['previous_version'], FIRST)
        self.assertEqual(report['replaces'], before['files'])
        self.assertTrue(report['targets']['homebrew']['draft'])
        self.assertFalse(report['targets']['scoop']['signed'])
        scoop = json.loads((self.next / 'scoop-bucket' / SCOOP).read_bytes())
        self.assertEqual(scoop['version'], NEXT)
        cask = (self.next / 'homebrew-tap' / CASK).read_text()
        self.assertIn(f'version "{NEXT}"', cask)
        self.assertIn(f'/releases/download/v{NEXT}/', cask)
        self.run_cli(self.release.out, NEXT, *args)
        self.assertEqual(contents(self.release.out), contents(self.next))
        self.assertEqual(original, list(map(contents, roots)))

    def test_foreign_edit_missing_file_or_untrusted_baseline_stops_the_whole_kit(self):
        self.install_first()
        self.build(NEXT)
        self.run_cli(self.next, NEXT, *self.both, failure='supply --previous')
        args = [*self.both, '--previous', self.first]
        path = self.bucket / SCOOP
        saved = path.read_bytes()
        path.write_bytes(saved.replace(b'3.9.0', b'3.9.1'))
        self.run_cli(self.next, NEXT, *args, failure='Conflict')
        self.assertIn(b'3.9.1', path.read_bytes())
        path.unlink()
        self.run_cli(self.next, NEXT, *args, failure='Conflict')
        path.write_bytes(saved)
        (self.first / 'homebrew-tap' / CASK).write_bytes(b'changed')
        self.run_cli(self.next, NEXT, *args, failure='checksums')
        self.assertFalse(self.next.exists())

    def test_reject_same_version_downgrade_and_prerelease(self):
        self.install_first()
        for version in (FIRST, '3.8.9', '3.10.0b1'):
            self.run_cli(self.next, version, *self.both, '--previous', self.first, failure='version')
        self.assertFalse(self.next.exists())

    def test_linked_catalog_subdirectory_and_output_inside_inputs_refused(self):
        other = self.release.root / 'other'
        other.mkdir()
        (self.bucket / 'bucket').symlink_to(other, target_is_directory=True)
        self.run_cli(self.first, FIRST, *self.both, failure='link')
        self.assertFalse(self.first.exists())
        for root in (self.tap, self.bucket, self.release.dist):
            self.run_cli(root / 'new', FIRST, *self.both, failure='outside')
            self.assertFalse((root / 'new').exists())
        self.run_cli(self.tap, FIRST, *self.both, failure='new directory')
        self.assertEqual(contents(other), {})

    def test_no_unsigned_cask_and_scoop_can_be_staged_alone(self):
        self.build(NEXT, signed=False, notarized=False)
        self.run_cli(self.first, NEXT, *self.both, failure='signed, notarized')
        self.assertFalse(self.first.exists())
        report = self.run_cli(self.next, NEXT, '--bucket', self.bucket)
        self.assertEqual(list(report['files']), [f'scoop-bucket/{SCOOP}'])
        self.assertFalse((self.next / 'homebrew-tap').exists())

    def test_unverified_ticket_cannot_enter_kit(self):
        runner = fixtures.mac_runner(notarized=False)
        self.probes.side_effect = lambda command, **options: runner(command)
        self.run_cli(self.first, FIRST, '--tap', self.tap, failure='notarization')
        self.assertFalse(self.first.exists())
