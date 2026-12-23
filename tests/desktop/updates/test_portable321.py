"""Interrupt local kit updates. Only Python launchers and synthetic PEs are used."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import portable_profile as profile
from tests.desktop.updates import test_winportable209 as fixture
from tests.desktop.updates.test_portable_acceptance150 import BOOT, ROOT, kit, pe, sha, snapshot


# End the actual updater process after publishing the first EXE, skipping
# Python's exception handler just as a forced termination would.
INTERRUPT = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import build_portable as kit
rename = os.rename
def stop(source, target):
    rename(source, target)
    if Path(target).name == kit.CLI_EXE:
        os._exit(73)
os.rename = stop
raise SystemExit(kit.main(sys.argv[2:]))
"""


@unittest.skipUnless(os.name == 'posix', 'Offline Windows launcher and ACL simulation on POSIX')
class InterruptedKit(unittest.TestCase):
    launch = fixture.WindowsUpgrade.launch
    args = fixture.WindowsUpgrade.args
    cli = fixture.WindowsUpgrade.cli

    def setUp(self):
        fixture.WindowsUpgrade.setUp(self)
        db.migrate(self.data)
        self.home = self.root / 'Host'
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), LOCALAPPDATA=str(self.home),
                        PROXY_WORKBENCH_LANG='en', PROXY_WORKBENCH_DATA=str(self.home),
                        PYTHONPATH=os.pathsep.join([str(ROOT / 'tests/fixtures/offline'), str(ROOT)]))

    def refused(self, folder, *args):
        launcher, program = (('cli_launcher.py', kit.CLI_EXE) if args else ('desktop_launcher.py', kit.GUI_EXE))
        before = snapshot(folder)
        result = subprocess.run([sys.executable, '-B', '-c', BOOT, ROOT / 'packaging' / launcher,
                                 folder / program, *args], cwd=self.root, env=self.env,
                                capture_output=True, encoding='utf-8', timeout=40)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertIn('update is incomplete', result.stderr)
        self.assertNotIn('private-canary', result.stderr)
        self.assertEqual(snapshot(folder), before)
        self.assertEqual(list(self.home.iterdir()), [])

    def interrupt(self, folder, *args):
        result = subprocess.run([sys.executable, '-B', '-c', INTERRUPT, ROOT / 'packaging',
                                 'install', self.new, '--into', folder, '--sha256', self.new_sha, *args],
                                cwd=self.root, env=self.env, capture_output=True, timeout=40)
        self.assertEqual(result.returncode, 73, result.stderr)
        self.assertEqual((folder / kit.CLI_EXE).read_bytes(), pe(3, filler=b'3.2.0'))

    def test_interrupted_update_move_and_recover_with_clean_kit(self):
        gallery = ROOT / 'examples/gallery/service-basic.json'
        saved = self.launch(self.source, 'profile-gallery', 'install', gallery, '--db', self.data,
                            '--confirm-sha256', sha(gallery.read_bytes()), '--json')['result']
        before = snapshot(self.data)
        self.interrupt(self.source, '--update')
        self.assertEqual((self.source / kit.GUI_EXE).read_bytes(), pe(2, filler=b'3.1.0'))
        moved = self.source.rename(self.root / 'Другая папка')
        self.refused(moved)
        self.refused(moved, 'profile', 'list', '--json')
        self.refused(moved, profile.ADOPT)
        self.refused(moved, '--portable-export', self.home / 'output')
        self.assertEqual(snapshot(moved / 'data'), before)

        kit.install_kit(self.new, self.target, sha256=self.new_sha)
        for name in kit.DATA_DIRS:
            shutil.copytree(moved / name, self.target / name)
        row, = self.launch(self.target, 'profile', 'list', '--json')
        self.assertEqual({key: row[key] for key in saved}, saved)
        self.assertEqual((self.target / 'data/personal').read_bytes(), b'private-canary')
        self.assertEqual(snapshot(moved / 'data'), before)

    def test_first_install_stopped_before_marker(self):
        self.interrupt(self.target)
        self.assertFalse((self.target / kit.MARKER).exists())
        self.refused(self.target, '--print-paths')

    def test_upgrade_stage_even_after_move_and_retry(self):
        before = snapshot(self.source)
        moved = self.root / 'Moved stage'
        plan = self.cli()['plan_id']

        def interrupt(source, stage, trees):
            shutil.copytree(stage, moved)
            raise OSError('interrupted copy')

        with patch.object(fixture.upgrade, '_copy', interrupt):
            self.cli(plan, 'portable_upgrade_failed')
        self.refused(moved, '--print-paths')
        self.assertEqual(snapshot(self.source), before)
        self.assertFalse(self.target.exists())
        self.cli(self.cli()['plan_id'])
        self.assertFalse((self.target / profile.INCOMPLETE_PROFILE).exists())
        layout = self.launch(self.target, '--print-paths')['layout']
        self.assertEqual(Path(layout['data']), self.target / 'data')

    def test_old_signed_stage_without_flag(self):
        stage = self.root / 'Old' / '.pwb-upgrade-example' / 'copy'
        shutil.copytree(self.source, stage)
        self.refused(stage)
        self.source = stage
        self.cli(error='incomplete_installation')

    def test_native_error_for_windowed_launch(self):
        (self.source / '.PW-INSTALL-private-canary').touch()
        with (patch.object(sys, 'stderr', None),
              patch.object(profile.desktop, 'portable_root', return_value=self.source),
              patch('proxy_workbench.base.startup_help.show_native') as show):
            self.assertEqual(profile.prepare_windows([]), 2)
        show.assert_called_once()
        self.assertIn(str(self.source), show.call_args.args[1])
        self.assertNotIn('private-canary', show.call_args.args[1])

    def test_failed_rollback_and_leftover_backup_are_reported(self):
        rename = os.rename

        def fail(source, target):
            if Path(target).name == kit.GUI_EXE:
                raise PermissionError('replacement and restore failed')
            rename(source, target)

        with patch.object(os, 'rename', fail), self.assertRaisesRegex(kit.PortableError, 'rollback incomplete'):
            kit.install_kit(self.new, self.source, sha256=self.new_sha, update=True)
        self.refused(self.source, '--print-paths')
        kit.install_kit(self.old, self.target, sha256=self.old_sha)
        with patch.object(kit, '_remove_own'), self.assertRaisesRegex(kit.PortableError, 'cleanup incomplete'):
            kit.install_kit(self.new, self.target, sha256=self.new_sha, update=True)
        self.refused(self.target)
