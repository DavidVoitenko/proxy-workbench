"""Drive the catalog CLI on simulated Actions output and isolated checkouts."""
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from tests.native import test_winget197 as workflow
from tests.project.test_package_managers_catalog import CASK, SCOOP, contents

# Fixtures add packaging/ to sys.path.
# isort: split
import package_managers_catalog as catalog
import package_managers_native as native


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.job = workflow.WinGetInstallTests()
        self.addCleanup(lambda: self.assertTrue(self.job.doCleanups()))
        self.job.setUp()
        self.kits = self.job.kits
        self.roots = [self.kits.parent / name for name in ('tap', 'bucket', 'winget')]
        self.tap, self.bucket, self.winget = self.roots
        for root in self.roots:
            root.mkdir()
            (root / 'unrelated').write_text('keep me')
        self.targets = ['--tap', self.tap, '--bucket', self.bucket, '--winget', self.winget]
        self.previous = self.kits.parent / 'previous'

    def finish(self, enabled=True):
        self.job.enabled = enabled
        self.job.command()
        # The fixture simulates native tools. Preserve the actual Homebrew receipt shape.
        with mock.patch.object(native, 'homebrew', side_effect=lambda *args: native.homebrew_plan(*args)[2]):
            self.job.finish()
        self.report = self.kits / native.REPORT
        self.args = ['transfer', '--validated', self.kits, '--version', self.job.version,
                     '--commit', workflow.distribution.workflow.COMMIT,
                     '--native-sha256', catalog.sha(self.report.read_bytes())]

    def command(self, *args, error=None):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = catalog.main(list(map(str, [*self.args, *args])))
        self.assertEqual(status, int(error is not None), err.getvalue())
        if error is not None:
            self.assertIn(error, err.getvalue())
            self.assertFalse(out.getvalue())
            return
        return json.loads(out.getvalue())

    def seed(self):
        files = {}
        for source, root, name in [(native.SCOOP, self.bucket, SCOOP), (native.CASK, self.tap, CASK)]:
            data = (self.kits / source).read_text().replace(self.job.version, '3.0.9')
            files[source.removeprefix('tap-and-bucket/')] = data
            (root / name).parent.mkdir()
            (root / name).write_bytes(data.encode())
        catalog.write_bundle(self.previous, files, {'version': '3.0.9'})
        self.targets += ['--previous', self.previous]

    def snapshot(self):
        return [contents(root) for root in self.roots]

    def test_preview_and_apply_exact_files_from_native_report(self):
        self.finish()
        before = self.snapshot()
        preview = self.command(*self.targets)
        self.assertFalse(preview['applied'])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(preview['changes']), 5)
        result = self.command(*self.targets, '--apply')
        self.assertEqual(result, dict(preview, applied=True))
        self.assertFalse(result['submitted'])
        self.assertEqual((self.tap / CASK).read_bytes(), (self.kits / native.CASK).read_bytes())
        self.assertEqual((self.bucket / SCOOP).read_bytes(), (self.kits / native.SCOOP).read_bytes())
        self.assertEqual(contents(self.winget / 'manifests'), contents(self.kits / 'winget/manifests'))
        for root in self.roots:
            self.assertEqual((root / 'unrelated').read_text(), 'keep me')
        self.command(*self.targets, '--apply', error='Conflict')

    def test_upgrade_requires_clean_baseline_preserves_older_yaml(self):
        self.finish()
        self.seed()
        old = self.winget / self.job.folder.parent.relative_to(self.kits / 'winget') / '3.0.9'
        old.mkdir(parents=True)
        (old / 'prior.yaml').write_bytes(b'old')
        path = self.bucket / SCOOP
        saved = path.read_bytes()
        path.write_bytes(b'local edit')
        before = self.snapshot()
        self.command(*self.targets, '--apply', error='Conflict')
        self.assertEqual(before, self.snapshot())
        path.write_bytes(saved)
        result = self.command(*self.targets, '--apply')
        self.assertEqual(result['previous_version'], '3.0.9')
        self.assertEqual(result['changes'][1]['before'], catalog.sha(saved))
        self.assertEqual(path.read_bytes(), (self.kits / native.SCOOP).read_bytes())
        self.assertEqual((old / 'prior.yaml').read_bytes(), b'old')

    def test_late_write_failure_restores_both_replacements_and_new_files(self):
        self.finish()
        self.seed()
        before = self.snapshot()
        link = os.link

        def fail(source, target, **kwargs):
            if target.name.endswith('.yaml') and list(target.parent.glob('*.yaml')):
                raise OSError('simulated disk full')
            link(source, target, **kwargs)

        with mock.patch.object(os, 'link', side_effect=fail):
            self.command(*self.targets, '--apply', error='simulated disk full')
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.winget / 'manifests').exists())
        self.assertFalse(any(list(root.rglob('.proxy-workbench-*')) for root in self.roots))

    def test_rollback_preserves_later_edit_and_keeps_recovery_copy(self):
        self.finish()
        self.seed()
        before = self.snapshot()
        link = os.link

        def edit(source, target, **kwargs):
            if target.name.endswith('.yaml'):
                (self.tap / CASK).write_bytes(b'later edit')
                raise OSError('simulated disk full')
            link(source, target, **kwargs)

        with mock.patch.object(os, 'link', side_effect=edit):
            self.command(*self.targets, '--apply', error='Incomplete rollback')
        self.assertEqual((self.tap / CASK).read_bytes(), b'later edit')
        self.assertEqual(self.snapshot()[1:], before[1:])
        backup, = self.tap.rglob('.proxy-workbench-*/old')
        self.assertEqual(backup.read_bytes(), before[0][CASK])

    def test_bad_log_pin_commit_changed_or_extra_file_stops_entire_batch(self):
        self.finish()
        before = self.snapshot()
        self.command(*self.targets, '--native-sha256', '0' * 64, '--apply', error='validated job')
        self.command(*self.targets, '--commit', '0' * 40, '--apply', error='Wrong release')
        extra = self.kits / 'unexpected'
        extra.touch()
        self.command(*self.targets, '--apply', error='Unexpected file set')
        extra.unlink()
        (self.kits / native.CASK).write_bytes(b'unreviewed')
        self.command(*self.targets, '--apply', error='differs')
        self.assertEqual(self.snapshot(), before)

    def test_skipped_install_never_masquerades_as_a_pass(self):
        self.finish(enabled=False)
        before = self.snapshot()
        self.command(*self.targets, '--apply', error='installation was not checked')
        self.assertEqual(before, self.snapshot())
        result = self.command('--bucket', self.bucket, '--apply')
        self.assertEqual(result['checks']['winget_install']['status'], 'not_checked')
        self.assertEqual(len(result['changes']), 1)

    def test_disjoint_roots_unlinked_parents_and_newer_winget_versions(self):
        self.finish()
        self.command('--bucket', self.tap, '--tap', self.tap, '--apply', error='non-overlapping')
        outside = self.kits.parent / 'outside'
        outside.mkdir()
        link = self.winget / 'manifests'
        link.symlink_to(outside, target_is_directory=True)
        self.command(*self.targets, '--apply', error='Catalog transfer failed')
        self.assertFalse(any(outside.iterdir()))
        link.unlink()
        newer = self.winget / self.job.folder.parent.relative_to(self.kits / 'winget') / '3.10.0'
        newer.mkdir(parents=True)
        self.command(*self.targets, '--apply', error='non-older')
        self.assertFalse((self.tap / CASK).exists())
