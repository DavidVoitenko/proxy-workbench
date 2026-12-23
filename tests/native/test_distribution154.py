"""Partial stable releases, private catalog imports and offline Windows validation."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tests.project import test_package_managers as fixtures
from tests.project import test_package_managers_catalog as kits
from tests.project import test_release228 as recovery
from tests.native import test_scoop188 as scoop_tests

# Fixtures add packaging/ to sys.path.
# isort: split
import package_managers_catalog as catalog
import package_managers_local as private
import package_managers_native as native

pm = fixtures.pm
VERSION = '3.2.0'


class LocalTests(fixtures.PackageManagerTestCase):
    def setUp(self):
        super().setUp()
        root = self.release.root
        self.tap, self.bucket, self.winget = [root / name for name in ('tap', 'bucket', 'winget')]
        for path in (self.tap, self.bucket, self.winget):
            path.mkdir()
        self.windows = ['--bucket', self.bucket, '--winget', self.winget]
        self.old = self.release.dist
        self.release.windows()
        self.first = self.flags(self.old, fixtures.VERSION)
        self.previous = [str(x).replace('--', '--previous-') if str(x).startswith('--') else x for x in self.first]
        self.dist = self.release.dist = root / '3.2.0'
        self.dist.mkdir()
        with mock.patch.object(fixtures, 'VERSION', VERSION):
            manifest = self.release.windows()
        setup = self.dist / manifest['artifacts'][-1]['name']
        setup.write_bytes(setup.read_bytes() + b'new')
        manifest['artifacts'][-1].update(bytes=setup.stat().st_size, sha256=catalog.sha(setup.read_bytes()))
        self.build = self.dist / f'{pm.PRODUCT}-{VERSION}-windows-x64.manifest.json'
        self.build.write_bytes(pm.report_bytes(manifest))
        self.current = self.flags(self.dist, VERSION)
        self.upgrade = [*self.current, *self.windows, *self.previous]

    def flags(self, dist, version):
        index = catalog.origin.checksum_bytes({file.name: catalog.sha(file.read_bytes())
                                               for file in dist.iterdir() if file.name != catalog.origin.INDEX})
        (dist / catalog.origin.INDEX).write_bytes(index)
        return ['--dist', dist, '--version', version, '--index-sha256', catalog.sha(index)]

    def cli(self, *args, error=None):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            result = catalog.main(['local', *map(str, args)])
        self.assertEqual(result, int(error is not None), err.getvalue())
        if error is not None:
            self.assertIn(error, err.getvalue())
            self.assertFalse(out.getvalue())
            return
        return json.loads(out.getvalue())

    def snapshot(self):
        return [kits.contents(root) for root in (self.tap, self.bucket, self.winget)]

    def test_partial_release_import_matches_both_native_install_templates(self):
        preview = self.cli(*self.current, *self.windows)
        self.assertEqual(self.snapshot(), [{}, {}, {}])
        self.assertFalse(preview['applied'])
        self.assertEqual(len(preview['changes']), 4)
        self.assertEqual(preview['native_validation'], 'not_checked')
        self.assertEqual(self.cli(*self.current, *self.windows, '--apply'), dict(preview, applied=True))
        result = self.cli(*self.current, *self.windows, '--check-applied')
        self.assertTrue(result['verified'])
        win = result['release']
        self.assertFalse(win['targets']['scoop']['signed'])
        local_copy, receipt, _ = native.winget.plan(win)
        self.assertEqual(len(local_copy), 3)
        self.assertEqual(receipt['payload'][pm.CLI_EXE], self.sha(pm.CLI_EXE))
        self.assertIn(b'https://127.0.0.1:1/', local_copy[pm.DEFAULT_PACKAGE_ID + '.installer.yaml'])
        raw = (self.bucket / kits.SCOOP).read_bytes()
        manifest, receipt = native.scoop.plan(win, win, {native.SCOOP: catalog.sha(raw)})
        self.assertEqual(manifest, raw)
        self.assertEqual(receipt['sha256'], self.sha(receipt['artifact']))
        (self.bucket / kits.SCOOP).write_bytes(raw.replace(b'github.com', b'other.test'))
        self.cli(*self.current, *self.windows, '--check-applied', error='Conflict')

    def test_source_pins_missing_files_duplicate_and_replaced_manifest(self):
        self.cli(*self.current[:-1], '0' * 64, *self.windows, '--apply', error='index SHA-256')
        index = self.dist / catalog.origin.INDEX
        raw = index.read_bytes()
        index.write_bytes(raw + raw)
        self.cli(*self.current[:-1], catalog.sha(raw + raw), *self.windows, '--apply', error='unique names')
        index.write_bytes(raw)
        original = self.build.read_bytes()
        self.build.write_bytes(original + b' ')
        self.cli(*self.current, *self.windows, '--apply', error='changed build manifest')
        self.build.write_bytes(original)
        (self.dist / pm.CLI_EXE).unlink()
        self.cli(*self.current, *self.windows, '--apply', error=pm.CLI_EXE)
        self.assertEqual(self.snapshot(), [{}, {}, {}])

    def test_scoop_without_setup_or_unrelated_indexed_files(self):
        with mock.patch.object(fixtures, 'VERSION', VERSION):
            self.release.windows(setup=False)
        args = self.flags(self.dist, VERSION)
        setup = next(self.dist.glob('*-setup.exe'))
        setup.unlink()
        self.cli(*args, *self.windows, '--apply', error='no installer')
        self.assertEqual(self.snapshot(), [{}, {}, {}])
        report = self.cli(*args, '--bucket', self.bucket, '--apply')
        self.assertNotIn(setup.name, report['release']['verified_files'])
        self.assertEqual(len(report['changes']), 1)
        self.assertTrue(self.cli(*args, '--bucket', self.bucket, '--check-applied')['verified'])

    def test_windows_upgrade_checks_verified_certificate_even_with_empty_authority(self):
        signing = pm.verify_release.windows_signing
        self.enterContext(mock.patch.object(signing, 'find_sdk', return_value='sdk'))
        self.enterContext(mock.patch.object(signing, 'sdk_runner', side_effect=lambda command:
                                            fixtures.done(0 if str(command[-1]).endswith('.exe') else 1)))
        publisher = self.enterContext(mock.patch.object(signing, 'check_publisher'))

        def signed(folder, version, thumbprint):
            path = next(folder.glob('*-windows-x64.manifest.json'))
            manifest = json.loads(path.read_bytes())
            records = {}
            for entry in manifest['artifacts']:
                if entry['name'].endswith('.exe'):
                    entry['signature'].update(signed=True, kind='authenticode', authority='')
                    records[entry['name']] = dict(entry['signature'], sha256=entry['sha256'])
            manifest['signing'] = {'thumbprint': thumbprint, 'timestamped': True, 'per_executable': records}
            path.write_bytes(pm.report_bytes(manifest))
            return self.flags(folder, version)

        first = signed(self.old, fixtures.VERSION, 'a' * 40)
        plan = self.cli(*first, *self.windows, '--apply')
        self.assertEqual(publisher.call_count, 3)
        self.assertEqual(plan['release']['publishers'], {'windows-x64': 'A' * 40})
        previous = [*self.previous[:-1], first[-1]]
        before = self.snapshot()
        self.cli(*self.current, *self.windows, *previous, '--apply', error='loses a signature')
        changed = signed(self.dist, VERSION, 'B' * 40)
        self.cli(*changed, *self.windows, *previous, '--apply', error='changes publisher')
        self.assertEqual(self.snapshot(), before)
        current = signed(self.dist, VERSION, 'A' * 40)
        self.assertTrue(self.cli(*current, *self.windows, *previous, '--apply')['applied'])

    def test_changed_release_source_and_aliases_are_refused(self):
        self.cli(*self.current, '--bucket', self.dist, '--apply', error='non-overlapping')
        manifest = json.loads(self.build.read_bytes())
        manifest['notes_url'] = 'https://other.example/releases/tag/v3.2.0'
        self.build.write_bytes(pm.report_bytes(manifest))
        self.cli(*self.flags(self.dist, VERSION), *self.windows, '--apply', error='release source')
        self.assertEqual(self.snapshot(), [{}, {}, {}])

    def test_signature_policy_and_single_architecture(self):
        self.enterContext(mock.patch.object(pm.desktop, '_which', return_value=True))
        probe = self.enterContext(mock.patch.object(pm.desktop.subprocess, 'run'))
        for signed in (False, True):
            with mock.patch.object(fixtures, 'VERSION', VERSION):
                self.release.macos(signed=signed)
            runner = fixtures.mac_runner(signed=signed)
            probe.side_effect = lambda command, run=runner, **opts: run(command)
            args = [*self.flags(self.dist, VERSION), '--tap', self.tap, *self.windows, '--apply']
            if not signed:
                self.cli(*args, error='notarized')
                self.assertEqual(self.snapshot(), [{}, {}, {}])
            else:
                self.cli(*args)
                self.assertIn('depends_on arch: :arm64', (self.tap / kits.CASK).read_text())

    def test_changed_source_during_update_rolls_back_both_catalogs(self):
        self.cli(*self.first, *self.windows, '--apply')
        before = self.snapshot()
        self.cli(*self.current, *self.windows, '--apply', error='Latest WinGet')
        self.cli(*self.upgrade[:-2], '--apply', error='together')
        original = private.transfer.Batch.verify

        def change_source(batch, committed):
            original(batch, committed)
            if committed:
                self.build.write_bytes(self.build.read_bytes() + b' ')

        with mock.patch.object(private.transfer.Batch, 'verify', change_source):
            self.cli(*self.upgrade, '--apply', error='changed_during_check')
        self.assertEqual(self.snapshot(), before)
        self.assertFalse(list(self.bucket.glob('.proxy-workbench-*')))

    def test_commit_rehashes_sources_even_with_unchanged_windows_file_times(self):
        original = private.transfer.Batch.verify

        def change_source(batch, committed):
            original(batch, committed)
            if committed:
                info = self.build.stat()
                self.build.write_bytes(self.build.read_bytes().replace(b'stable', b'edited'))
                os.utime(self.build, ns=(info.st_atime_ns, info.st_mtime_ns))

        with (mock.patch.object(private.transfer.Batch, 'verify', change_source),
              mock.patch.object(private.local, 'snapshot_time_ns', return_value=0)):
            self.cli(*self.current, *self.windows, '--apply', error='changed during transfer')
        self.assertEqual(self.snapshot(), [{}, {}, {}])

    def interrupt(self, point):
        command = [sys.executable, '-B', '-c', recovery.CRASH, point, catalog.__file__, 'local',
                   *map(str, self.upgrade), '--apply']
        proc = subprocess.run(command, capture_output=True, timeout=30, check=False)
        self.assertEqual(proc.returncode, 71, proc.stderr)

    def test_cleanup_rechecks_pins_and_preserves_committed_files(self):
        self.cli(*self.first, *self.windows, '--apply')
        self.interrupt('cleanup')
        interrupted = self.snapshot()
        self.cli(*self.upgrade[:-1], '0' * 64, '--recover', '--apply', error='SHA-256')
        self.assertEqual(self.cli(*self.upgrade, '--recover')['recovery'], 'cleanup')
        self.assertEqual(self.snapshot(), interrupted)
        self.assertTrue(self.cli(*self.upgrade, '--recover', '--apply')['applied'])
        self.assertTrue(self.cli(*self.upgrade, '--check-applied')['verified'])
        self.assertEqual(len(kits.contents(self.winget)), 6)

    def test_pinned_previous_release_and_interrupted_update(self):
        self.cli(*self.first, *self.windows, '--apply')
        before = self.snapshot()
        self.interrupt('apply')
        self.assertNotEqual(self.snapshot(), before)
        self.assertEqual(self.cli(*self.upgrade, '--recover')['recovery'], 'rollback')
        self.assertTrue(self.cli(*self.upgrade, '--recover', '--apply')['recovered'])
        self.assertEqual(self.snapshot(), before)
        self.assertTrue(self.cli(*self.upgrade, '--apply')['applied'])
        self.assertTrue(self.cli(*self.upgrade, '--check-applied')['verified'])
        self.assertEqual(len(kits.contents(self.winget)), 6)
        old_file = next(self.winget.rglob(f'{fixtures.VERSION}/*.installer.yaml'))
        old_file.write_bytes(old_file.read_bytes().replace(b'github.com', b'other.test'))
        self.cli(*self.upgrade, '--check-applied', error='differs')


class CachedScoopTests(unittest.TestCase):
    def test_cached_tool_is_pinned_and_never_uses_download_fallback(self):
        case = scoop_tests.ScoopTests()
        self.addCleanup(lambda: self.assertTrue(case.doCleanups()))
        case.setUp()
        win, tap, expected = native.checked_catalogs(case.kits)
        args = native.scoop.plan(win, tap, expected)
        tool = case.kits.parent / 'tool.zip'
        raw = case.download.side_effect().getvalue()
        case.download.side_effect = AssertionError('No transport allowed')
        tool.write_bytes(raw + b'!')
        with self.assertRaisesRegex(pm.PackageManagerError, 'archive SHA-256'):
            native.scoop.check(*args, archive_path=tool)
        case.invoke.assert_not_called()
        tool.write_bytes(raw)
        native.scoop.check(*args, archive_path=tool)
        case.download.assert_not_called()
        case.invoke.assert_called_once()


@unittest.skipUnless(sys.platform == 'win32' and os.environ.get('PWB_TEST_WINDOWS_CATALOG') == '1'
                     and os.environ.get('RUNNER_ENVIRONMENT') == 'github-hosted'
                     and os.environ.get('RUNNER_OS') == 'Windows', 'requires a clean disposable Windows runner')
class WindowsCatalogTests(unittest.TestCase):
    def test_cached_installs(self):
        dist = Path(os.environ['PWB_RELEASE'])
        tool = Path(os.environ['PWB_SCOOP_ARCHIVE'])
        with tempfile.TemporaryDirectory(dir=os.environ['RUNNER_TEMP']) as temp:
            root = Path(temp)
            winget, bucket = root / 'winget', root / 'bucket'
            winget.mkdir()
            bucket.mkdir()
            args = {'dist': dist, 'index_sha256': os.environ['PWB_INDEX_SHA256'], 'version': VERSION,
                    'bucket': bucket, 'winget': winget}
            private.prepare(**args, apply=True)
            win = private.prepare(**args, check_applied=True)['release']
            native.windows(root, win)
            source = (bucket / kits.SCOOP).read_bytes()
            scoop = native.scoop.plan(win, win, {native.SCOOP: catalog.sha(source)})
            plan = native.winget.plan(win)
            inputs = {}
            for key, target in [('WINGET_INPUT', 'winget'), ('SCOOP_INPUT', 'scoop')]:
                folder = root / target / 'input'
                folder.mkdir(parents=True)
                name = win['targets'][target]['artifact']
                shutil.copyfile(dist / name, folder / name)
                inputs[key] = str(folder)
            with mock.patch.dict(os.environ, inputs):
                native.scoop.check(*scoop, archive_path=tool)
                receipt = native.winget.check(win, plan, native.run_tool)
                self.assertEqual(receipt['status'], 'passed', receipt)
            self.assertTrue(private.prepare(**args, check_applied=True)['verified'])
