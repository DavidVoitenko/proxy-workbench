"""Offline checks for the native macOS explanation helper, without signing or loading a model."""
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))

import build_macos as build
import notices
import pack_core
from proxy_workbench.desktop import host as desktop
from proxy_workbench.reports import local_explanation


class ExplanationBuildTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.bundle = build.app_bundle(self.home)
        self.frameworks = self.bundle / 'Contents' / 'Frameworks'
        self.tray = self.frameworks / 'tray' / desktop.TRAY_HELPER_NAME
        self.helper = build.bundle_executable(self.bundle).parent / 'local-explanation' / 'proxy-workbench-local-explanation'
        self.links = self.frameworks / 'server-links' / 'server-links'
        for path in (self.tray, self.links, build.bundle_executable(self.bundle)):
            path.parent.mkdir(parents=True)
            path.touch(mode=0o755)
        (self.bundle / 'Contents' / 'Info.plist').write_text(
            'CFBundleIdentifier CFBundleShortVersionString CFBundleExecutable', encoding='utf-8')
        self.enterContext(patch.object(build, '_bundled_resource', return_value=True))
        self.enterContext(patch.object(subprocess, 'run', side_effect=AssertionError('unexpected command')))

    def test_spec_compiles_and_collects_for_requested_arch(self):
        branding = self.home / 'proxy_workbench' / 'base/branding.py'
        branding.parent.mkdir(parents=True)
        branding.write_text('PRODUCT_VERSION = "1.0"', encoding='utf-8')
        spec = ROOT / 'packaging' / 'proxy-workbench-macos.spec'
        steps = {name: Mock() for name in ('Analysis', 'PYZ', 'EXE', 'COLLECT', 'BUNDLE')}
        steps['Analysis'].return_value.datas, steps['Analysis'].return_value.binaries = [], []
        listed = [('proxy_workbench/THIRD_PARTY_NOTICES.txt', 'list', 'DATA')]

        def compile_swift(command, *, check, timeout):
            self.assertTrue(check)
            self.assertGreater(timeout, 0)
            output = Path(command[command.index('-o') + 1])
            output.touch()

        core = self.home / 'build' / 'core' / 'x86_64'
        archive = core / 'mihomo-darwin-amd64-v1.0.0.gz'
        with patch.object(sys, 'path', sys.path.copy()), \
                patch.object(build.tray_helper, 'stage', return_value=(self.tray, 'fixture')), \
                patch.object(pack_core, 'pack') as pack, \
                patch.object(pack_core, 'packed_files', return_value=[archive]), \
                patch.object(notices, 'frozen', return_value=listed), \
                patch.dict(os.environ, PROXY_WORKBENCH_BUILD_ARCH='x86_64'), \
                patch.object(subprocess, 'run', side_effect=compile_swift) as compiler:
            runpy.run_path(str(spec), init_globals=dict(steps, SPECPATH=str(self.home / 'packaging')))
        pack.assert_called_once_with('darwin-amd64', core)
        self.assertEqual(steps['Analysis'].return_value.datas, listed)
        self.assertIn((str(archive), 'proxy_workbench/core'), steps['Analysis'].call_args.kwargs['datas'])
        (command,), (links,) = (call.args for call in compiler.call_args_list)
        self.assertEqual(links[:4], ['swiftc', '-O', '-target', 'x86_64-apple-macosx11.0'])
        self.assertTrue((ROOT / links[-1].relative_to(self.home)).is_file())
        self.assertIn((str(links[5]), 'server-links'), steps['Analysis'].call_args.kwargs['datas'])
        self.assertEqual(command[:4], ['swiftc', '-O', '-target', 'x86_64-apple-macosx11.0'])
        self.assertEqual(command[-1], self.home / 'native' / 'local-explanation' / 'main.swift')
        self.assertTrue((ROOT / command[-1].relative_to(self.home)).is_file())
        binary = command[command.index('-o') + 1]
        self.assertEqual(binary.name, self.helper.name)
        self.assertNotIn((str(binary), self.helper.parent.name), steps['Analysis'].call_args.kwargs['datas'])
        entry = (str(Path(self.helper.parent.name) / self.helper.name), str(binary), 'EXECUTABLE')
        self.assertIn([entry], steps['COLLECT'].call_args.args)
        self.assertEqual(steps['EXE'].call_args.kwargs['target_arch'], 'x86_64')

    def test_unsigned_headless_build_still_requires_the_helper(self):
        with patch.object(build, 'build_app', return_value=self.bundle), \
                patch.object(build, 'build_tray_helper', return_value=(self.tray, 'fixture')), \
                patch.object(build, 'verify_launch') as launch, patch('builtins.print') as report:
            self.assertEqual(build.main(['--no-sign', '--no-dmg', '--no-tray']), 2)
        launch.assert_not_called()
        self.assertIn('local explanation helper', report.call_args.args[0])

    @unittest.skipUnless(os.name == 'posix', 'macOS executable permissions and symlinks')
    def test_frozen_lookup_uses_real_helper_next_to_launcher(self):
        self.helper.parent.mkdir()
        self.helper.touch(mode=0o644)
        with self.assertRaisesRegex(build.BuildError, 'not executable'):
            build.verify_bundle(self.bundle)
        self.helper.chmod(0o755)
        self.assertTrue(build.verify_bundle(self.bundle))
        self.links.unlink()
        with self.assertRaisesRegex(build.BuildError, 'clicked links'):
            build.verify_bundle(self.bundle)
        with patch.object(sys, 'executable', str(build.bundle_executable(self.bundle))), \
                patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'platform', 'darwin'):
            verified, reason = local_explanation.resolve_helper()
        self.assertIsNone(reason)
        self.assertEqual(verified.path, self.helper)

    @unittest.skipUnless(os.name == 'posix', 'macOS symlinks')
    def test_rejects_redirected_helper_directory(self):
        (self.home / self.helper.name).touch(mode=0o755)
        self.helper.parent.symlink_to(self.home, target_is_directory=True)
        with self.assertRaisesRegex(build.BuildError, 'redirected'):
            build.verify_bundle(self.bundle)

    def test_packaging_refuses_a_helper_that_crashes_or_returns_no_status(self):
        for result in (subprocess.CalledProcessError(-11, 'helper'), Mock(stdout=b'{}')):
            with patch.object(subprocess, 'run', side_effect=[result]), self.assertRaises(build.BuildError):
                build.verify_local_explanation(self.bundle)

    @unittest.skipUnless(os.name == 'posix', 'macOS bundle symlinks')
    def test_only_the_empty_pyinstaller_cross_link_is_removed(self):
        self.helper.parent.mkdir()
        self.helper.touch(mode=0o755)
        link = self.frameworks / self.helper.parent.name
        target = self.bundle / 'Contents' / 'Resources' / link.name
        with patch.object(build, 'run') as command:
            link.symlink_to('../Resources/' + link.name)
            self.assertTrue(build.remove_empty_helper_link(self.bundle))
            self.assertFalse(link.is_symlink())
            self.assertTrue(self.helper.is_file())
            self.assertFalse(build.remove_empty_helper_link(self.bundle))
            target.mkdir(parents=True)
            link.symlink_to('../Resources/' + link.name)
            self.assertFalse(build.remove_empty_helper_link(self.bundle))
            self.assertTrue(link.samefile(target))
            link.unlink()
            link.symlink_to('../Resources/unexpected')
            with self.assertRaises(build.BuildError):
                build.remove_empty_helper_link(self.bundle)
            self.assertTrue(link.is_symlink())
            command.assert_not_called()

    def test_sign_the_tools_before_the_bundle(self):
        identity = 'Developer ID Application: Example (TEST)'
        self.helper.parent.mkdir()
        self.helper.touch(mode=0o755)
        with patch.object(build, 'run') as run, patch.object(build, 'require_signature') as verify:
            build.sign_app(self.bundle, identity)
        command = ['codesign', '--force', '--options', 'runtime', '--timestamp', '--sign', identity]
        self.assertEqual(run.call_args_list, [call([*command, self.tray, self.helper, self.links]), call([*command, self.bundle])])
        verify.assert_called_once_with(self.bundle, identity)
