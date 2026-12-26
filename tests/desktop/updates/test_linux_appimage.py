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


ROOT = Path(__file__).resolve().parents[3]
BUILDER = ROOT / 'packaging/build_linux_appimage.py'
with patch.object(sys, 'path', [str(BUILDER.parent), *sys.path]):
    import build_linux_appimage as builder
    import linux_portable


@unittest.skipUnless(os.name == 'posix', 'AppDir requires POSIX file modes')
class LinuxAppImageTests(unittest.TestCase):
    def test_release_image_keeps_only_the_explicit_proxy_choice_for_plasma(self):
        image = self.base / 'mounted'
        from proxy_workbench.desktop.updates import portable_profile
        for desktop, choice, expected in (('KDE', '1', '1'), ('KDE', '0', '0'), ('KDE', 'other', None),
                                          ('GNOME', '0', '0'), ('other', '1', None)):
            with (self.subTest(desktop=desktop, choice=choice),
                  patch.object(sys, 'executable', str(image / 'usr/bin/proxy-workbench')),
                  patch.object(os, 'geteuid', return_value=1000), patch.object(os, 'umask'),
                  patch.dict(os.environ, dict(APPDIR=str(image), XDG_CURRENT_DESKTOP=desktop,
                             PROXY_WORKBENCH_SYSTEM_PROXY=choice, PROXY_WORKBENCH_DATA='other'), clear=True),
                  patch.object(portable_profile, 'prepare', side_effect=lambda *a, **k: portable_profile._clear_inherited_settings()),
                  patch('proxy_workbench.__main__.main', return_value=0)):
                self.assertEqual(linux_portable.frozen_main(['--system-proxy-watch']), 0)
                self.assertEqual(os.environ.get('PROXY_WORKBENCH_SYSTEM_PROXY'), expected)
                self.assertNotIn('PROXY_WORKBENCH_DATA', os.environ)

    def test_wireguard_worker_only_runs_in_its_own_image_without_a_second_profile(self):
        image = self.base / 'mounted'
        binary = image / 'usr/bin/proxy-workbench'
        args = ['--wireguard-guard', '11']
        with (patch.object(sys, 'executable', str(binary)),
              patch.object(sys, 'frozen', True, create=True),
              patch.object(os, 'geteuid', return_value=1000),
              patch.dict(os.environ, {'APPDIR': str(image)}, clear=True),
              patch.object(os, 'umask'),
              patch('proxy_workbench.desktop.updates.portable_profile.prepare') as prepare,
              patch('proxy_workbench.desktop.updates.portable_profile.failure', return_value=2),
              patch('proxy_workbench.vpn.wireguard.port_guard.main', return_value=0) as guard):
            self.assertEqual(linux_portable.frozen_main(args), 0)
            guard.assert_called_once_with(['11'])
            os.environ['APPDIR'] = str(self.base / 'other')
            self.assertEqual(linux_portable.frozen_main(args), 2)
            self.assertEqual(guard.call_count, 1)
            prepare.assert_not_called()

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
            packed = {Path(entry.rpartition(':')[0]).relative_to(payload).as_posix() for entry in data}
            files = {path.relative_to(payload).as_posix() for path in (payload / 'proxy_workbench').rglob('*.json')}
            self.assertEqual(files - packed, set())
            self.assertLessEqual(set(builder.package_files.SCRIPTS), packed)
            # Some modules are only loaded by name, so the freezer has to be told about each one.
            modules = {command[i + 1] for i, flag in enumerate(command) if flag == '--hidden-import'}
            wanted = {'.'.join(path.relative_to(payload).with_suffix('').parts).removesuffix('.__init__')
                      for path in (payload / 'proxy_workbench').rglob('*.py')}
            self.assertGreater(len(wanted), 700)
            self.assertEqual({*wanted, 'h11', 'socksio', 'keyring.backends.null'} - modules, set())
            raise InterruptedError('captured PyInstaller arguments')

        with patch.object(builder, 'freezer_available', return_value=True), \
                patch.object(builder.subprocess, 'run', side_effect=invoke):
            with self.assertRaisesRegex(InterruptedError, 'captured PyInstaller'):
                builder.frozen_appdir(folder, stage, 'aarch64')

    def test_browser_uses_login_environment_without_changing_the_app(self):
        url = 'http://127.0.0.1:12345/'
        login = dict(HOME=str(self.home), DISPLAY=':55', XDG_CONFIG_HOME='/session/config',
                     BROWSER='missing:example-browser --target "%s" &',
                     LD_LIBRARY_PATH_ORIG='/system/libraries', LD_LIBRARY_PATH='/tmp/_MEI',
                     APPIMAGE='/copy/image', APPDIR='/mount', _PYI_APPLICATION_HOME_DIR='/tmp/_MEI',
                     PROXY_WORKBENCH_DATA='/unrelated')
        with patch.dict(os.environ, login, clear=True), patch('subprocess.Popen') as spawn:
            browser = linux_portable.DesktopBrowser()
            os.environ.update(HOME='/portable/home', XDG_CONFIG_HOME='/portable/home/.config')
            spawn.side_effect = [FileNotFoundError(), object()]
            self.assertTrue(browser.open(url))
            self.assertEqual(spawn.call_args_list[0].args[0], ['missing', url])
            self.assertEqual(spawn.call_args.args[0], ['example-browser', '--target', url])
            self.assertEqual(spawn.call_args.kwargs['env'], dict(
                HOME=str(self.home), DISPLAY=':55', XDG_CONFIG_HOME='/session/config',
                LD_LIBRARY_PATH='/system/libraries', BROWSER=login['BROWSER']))
            self.assertEqual(os.environ['HOME'], '/portable/home')
            self.assertEqual(os.environ['LD_LIBRARY_PATH'], '/tmp/_MEI')

    def test_default_browser_does_not_inherit_the_freezer_library_directory(self):
        with patch.dict(os.environ, {'WAYLAND_DISPLAY': 'wayland-0', 'LD_LIBRARY_PATH': '/tmp/_MEI'},
                        clear=True), patch('subprocess.Popen') as spawn:
            url = 'http://127.0.0.1:12345/'
            self.assertTrue(linux_portable.DesktopBrowser().open(url))
            self.assertEqual(spawn.call_args.args[0], ['xdg-open', url])
            self.assertEqual(spawn.call_args.kwargs['env'], {'WAYLAND_DISPLAY': 'wayland-0'})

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
