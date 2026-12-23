"""Crash real offline transfer processes against disposable Actions fixtures."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

from tests.native import test_packaging205 as fixture

# Fixture installs the local packaging directory on sys.path.
# isort: split
import package_managers_transfer as transfer

CLI = Path(transfer.__file__).with_name('package_managers_catalog.py')
# Exit at a filesystem boundary without Python unwinding or running cleanup.
CRASH = """
import os, runpy, sys
from pathlib import Path
point = sys.argv.pop(1)
sys.argv.pop(0)
sys.path.insert(0, str(Path(sys.argv[0]).parent))

def interrupt(event, args):
    if event == 'os.link' and point == 'apply':
        path = Path(args[1])
        if path.suffix == '.yaml' and list(path.parent.glob('*.yaml')):
            os._exit(71)
    if event == 'os.rename' and point == 'decision' and Path(args[1]).name.endswith('committed.json'):
        os._exit(71)
    if event == 'os.rename' and point == 'rollback' and Path(args[0]).name == 'old':
        os._exit(71)
    if event == 'os.remove' and point == 'cleanup' and Path(args[0]).name == 'old':
        os._exit(71)

sys.addaudithook(interrupt)
runpy.run_path(sys.argv[0], run_name='__main__')
"""


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        # The WinGet fixture replaces SystemRoot with a fake SDK folder.
        # A real child Python needs the host SystemRoot to initialize Winsock.
        self.system_root = os.environ.get('SystemRoot')
        self.fx = fixture.TransferTests()
        self.addCleanup(lambda: self.assertTrue(self.fx.doCleanups()))
        self.fx.setUp()
        self.fx.finish()
        self.fx.seed()
        self.before = self.fx.snapshot()
        self.pending = self.fx.tap / transfer.PENDING
        self.version = self.fx.winget / self.fx.job.folder.relative_to(self.fx.kits / 'winget')

    def cli(self, *flags, interrupt=None, failure=None):
        args = [sys.executable, '-B']
        if interrupt:
            args.extend(['-c', CRASH, interrupt])
        args.extend(map(str, [CLI, *self.fx.args, *self.fx.targets, *flags]))
        env = os.environ.copy()
        if self.system_root:
            env['SystemRoot'] = self.system_root
        with subprocess.Popen(args, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as child:
            out, err = child.communicate(timeout=30)
        self.assertEqual(child.returncode, 71 if interrupt else int(bool(failure)), err)
        if failure or interrupt:
            self.assertEqual(out, '')
            if failure:
                self.assertIn(failure, err)
            return
        return json.loads(out)

    def test_interruption_during_apply_and_again_during_rollback_then_restart(self):
        self.cli('--apply', interrupt='apply')
        self.assertTrue(self.pending.is_file())
        self.assertEqual(len(list(self.version.iterdir())), 1)
        interrupted = self.fx.snapshot()
        self.cli('--apply', failure='Conflict')
        plan = self.cli('--recover')
        self.assertFalse(plan['recovered'])
        self.assertEqual(plan['recovery'], 'rollback')
        self.assertEqual(sum(item['observed'] == item['after'] for item in plan['changes']), 3)
        self.assertEqual(self.fx.snapshot(), interrupted)
        self.cli('--recover', '--apply', interrupt='rollback')
        self.assertFalse(list(self.version.iterdir()))
        restored = self.cli('--recover', '--apply')
        self.assertTrue(restored['recovered'])
        self.assertFalse(restored['applied'])
        self.assertEqual(self.fx.snapshot(), self.before)
        self.assertFalse((self.fx.winget / 'manifests').exists())
        self.assertTrue(self.cli('--apply')['applied'])
        self.assertTrue(self.cli('--check-applied')['verified'])
        self.assertEqual(len(list(self.version.iterdir())), 3)
        for root in self.fx.roots:
            self.assertFalse(list(root.glob('.proxy-workbench-*')))

    def test_new_targets_with_preexisting_directories(self):
        for root, name in ((self.fx.tap, fixture.CASK), (self.fx.bucket, fixture.SCOOP)):
            (root / name).unlink()
        self.fx.targets = self.fx.targets[:-2]
        self.cli('--apply', interrupt='apply')
        self.cli('--recover', '--apply')
        for root, name in ((self.fx.tap, fixture.CASK), (self.fx.bucket, fixture.SCOOP)):
            self.assertTrue((root / name).parent.is_dir())
            self.assertFalse((root / name).exists())
        self.assertTrue(self.cli('--apply')['applied'])

    def test_complete_but_uncommitted_batch_rolls_back(self):
        self.cli('--apply', interrupt='decision')
        self.assertEqual(len(list(self.version.iterdir())), 3)
        self.cli('--check-applied', failure='Unfinished transfer')
        self.assertEqual(self.cli('--recover', '--apply')['recovery'], 'rollback')
        self.assertEqual(self.fx.snapshot(), self.before)

    def test_committed_cleanup_requires_complete_unchanged_batch(self):
        self.cli('--apply', interrupt='cleanup')
        self.assertEqual(self.cli('--recover')['recovery'], 'cleanup')
        self.cli('--check-applied', failure='Unfinished transfer')
        path = self.fx.bucket / fixture.SCOOP
        original = path.read_bytes()
        path.write_bytes(b'later edit')
        interrupted = self.fx.snapshot()
        self.cli('--recover', '--apply', failure='Conflict')
        self.assertEqual(self.fx.snapshot(), interrupted)
        path.write_bytes(original)
        self.assertTrue(self.cli('--recover', '--apply')['applied'])
        self.assertTrue(self.cli('--check-applied')['verified'])
        self.cli('--recover', failure='No recovery record')
        (self.version / 'extra.yaml').touch()
        self.cli('--check-applied', failure='Unexpected WinGet files')

    def test_preflight_rejects_different_plan_journal_and_backup_before_writes(self):
        self.cli('--apply', interrupt='apply')
        fx = self.fx
        before = fx.snapshot()
        fx.command('--tap', fx.tap, '--previous', fx.previous, '--recover', '--apply',
                   error='Recovery record differs')
        fx.command(*fx.targets, '--native-sha256', 'a' * 64, '--recover', '--apply', error='validated job')
        self.assertEqual(before, fx.snapshot())
        record = self.pending.read_bytes()
        corrupt = json.loads(record)
        corrupt['missing'].append(str(fx.kits))
        self.pending.write_bytes(transfer.pm.report_bytes(corrupt))
        self.cli('--recover', '--apply', failure='Recovery record differs')
        self.pending.write_bytes(record)
        backup = fx.tap / transfer.STAGE / 'old'
        backup.write_bytes(b'changed backup')
        before = fx.snapshot()
        self.cli('--recover', '--apply', failure='Changed recovery file')
        self.assertEqual(before, fx.snapshot())

    def test_identical_replaced_new_file_and_linked_scratch_are_preserved(self):
        self.cli('--apply', interrupt='apply')
        path, = self.version.iterdir()
        original = path.read_bytes()
        path.unlink()
        path.write_bytes(original)
        self.cli('--recover', '--apply', failure='Replaced after transfer')
        self.assertEqual(path.read_bytes(), original)
        stage = self.fx.tap / transfer.STAGE
        saved = stage.rename(self.fx.tap / 'moved')
        stage.symlink_to(saved, target_is_directory=True)
        self.cli('--recover', '--apply', failure='local_release_directory_required')
        self.assertTrue((saved / 'old').is_file())
        self.assertTrue(self.pending.is_file())
