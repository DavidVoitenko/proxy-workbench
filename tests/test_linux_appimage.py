"""Offline AppDir startup and refusal paths. No mounted images or downloads."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / 'packaging/build_linux_appimage.py'
with patch.object(sys, 'path', [str(BUILDER.parent), *sys.path]):
    import build_linux_appimage as builder


@unittest.skipUnless(os.name == 'posix', 'AppDir requires POSIX file modes')
class LinuxAppImageTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.home = self.base / 'original home'
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), PYTHONPATH=str(ROOT / 'tests/fixtures/offline'),
                        PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ['PATH'])

    def invoke(self, *args, expected=0, **env):
        result = subprocess.run(args, cwd=self.base, env={**self.env, **env},
                                capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(list(self.home.iterdir()), [])
        return result

    def test_build_and_move_real_appdir(self):
        app = self.base / 'AppDir'
        made = self.invoke(sys.executable, '-B', BUILDER, '--appdir', app)
        self.assertEqual(json.loads(made.stdout)['format'], 'AppDir')
        self.invoke(sys.executable, '-B', BUILDER, '--appdir', app, expected=2)
        app = app.rename(self.base / 'Moved Proxy Workbench.AppDir')
        launcher = app / 'AppRun'
        self.assertTrue(os.access(launcher, os.X_OK))
        self.assertTrue((app / 'proxy-workbench.desktop').is_file())
        payload = app / 'usr/share/proxy-workbench'
        report = self.invoke(launcher, '--print-paths', APPIMAGE='')
        self.assertEqual(json.loads(report.stdout)['layout']['data'], str(payload / 'portable/data'))

    def test_mounted_layout_selects_the_outer_file_profile_only(self):
        # Exercise the actual launcher from this checkout before it enters HEAD.
        appdir = self.base / 'read only tree'
        payload = appdir / 'usr/share/proxy-workbench'
        (payload / 'packaging').mkdir(parents=True)
        launcher = payload / 'packaging/linux_portable.py'
        launcher.write_bytes((ROOT / 'packaging/linux_portable.py').read_bytes())
        (payload / 'proxy_workbench').symlink_to(ROOT / 'proxy_workbench', target_is_directory=True)
        outer = self.base / 'outer file'
        outer.touch()
        env = dict(APPDIR=str(appdir), APPIMAGE=str(outer))
        self.invoke(sys.executable, launcher, 'profile', 'list', **env)
        data = self.base / 'outer file.profile/data'
        self.assertTrue((data / 'proxies.sqlite3').is_file())
        self.assertFalse((payload / 'portable').exists())
        self.invoke(sys.executable, launcher, '--data', payload / 'portable/data', '--print-paths',
                    expected=2, **env)
        outer.unlink()
        self.invoke(sys.executable, launcher, '--print-paths', expected=2, **env)

    def test_freezer_receives_the_staged_ui_including_translations(self):
        # Capture the PyInstaller invocation after the real Git source build.
        stage = self.base / 'staging'
        stage.mkdir()
        folder = stage / 'Test.AppDir'
        payload = stage / 'source'
        original = subprocess.run

        def invoke(command, **kwargs):
            if 'PyInstaller' not in command:
                return original(command, **kwargs)
            data = [command[i + 1] for i, flag in enumerate(command) if flag == '--add-data']
            ui = payload / 'proxy_workbench/ui'
            self.assertIn(f'{ui}:proxy_workbench/ui', data)
            for name in ('index.html', 'app.js', 'style.css', 'i18n/uk.js'):
                self.assertTrue((ui / name).is_file(), name)
            raise InterruptedError('captured PyInstaller arguments')

        with patch.object(builder, 'freezer_available', return_value=True), \
                patch.object(builder.subprocess, 'run', side_effect=invoke):
            with self.assertRaisesRegex(InterruptedError, 'captured PyInstaller'):
                builder.frozen_appdir(folder, stage, 'aarch64')

    def test_missing_tools_or_bad_runtime_never_publish_an_image(self):
        empty = self.base / 'empty'
        empty.mkdir()
        checked = self.invoke(sys.executable, '-B', BUILDER, '--check', PATH=str(empty), expected=1)
        self.assertEqual(json.loads(checked.stdout)['tools'], {'mksquashfs': None, 'unsquashfs': None})
        self.assertEqual(set(json.loads(checked.stdout)['missing_build_tools']),
                         {'git', 'ldd', 'objdump', 'objcopy'})
        image = self.base / 'workbench.AppImage'
        runtime = self.base / 'wrong-runtime'
        runtime.write_bytes(b'PK' * 128)
        for digest in ('0' * 64, hashlib.sha256(runtime.read_bytes()).hexdigest()):
            self.invoke(sys.executable, '-B', BUILDER, '--appimage', image, '--runtime', runtime,
                        '--runtime-sha256', digest, expected=2)
            self.assertFalse(image.exists())
