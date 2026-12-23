"""Offline Windows host, desktop and portable delivery contracts."""
import ctypes
import io
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch
import zipfile

from proxy_workbench import __main__ as app
from proxy_workbench.vpn import distribution as dist
from tests.desktop.test_build_portable import pe

PACKAGING = Path(__file__).resolve().parents[2] / 'packaging'
with patch.object(sys, 'path', [str(PACKAGING), *sys.path]):
    import build_windows as build
    import build_portable as kit
    import notices

AMD64, ARM64 = 0x8664, 0xAA64


class HostTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(sys, 'platform', 'win32'))
        self.enterContext(patch.object(dist.platform, 'machine', return_value='AMD64'))
        self.loader = self.enterContext(patch.object(ctypes, 'WinDLL', create=True))
        self.kernel = self.loader.return_value
        self.kernel.GetCurrentProcess.return_value = 123

    def host(self, machine, guest=0, success=True):
        def query(handle, process, native):
            self.assertEqual(handle, 123)
            pointer = ctypes.POINTER(ctypes.c_ushort)
            ctypes.cast(process, pointer)[0] = guest
            ctypes.cast(native, pointer)[0] = machine
            return success
        self.kernel.IsWow64Process2.side_effect = query

    def test_native_architecture_drives_pinned_selection_even_from_x64(self):
        for native, guest, target in ((AMD64, 0, 'windows-amd64'), (ARM64, AMD64, 'windows-arm64'),
                                      (ARM64, 0, 'windows-arm64')):
            with self.subTest(native=native, guest=guest):
                self.host(native, guest)
                self.assertEqual(dist._target(), target)
                self.assertEqual(next(iter(dist._pins(target).values())).member, f'mihomo-{target}.exe')
                output = io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(app.main(['vpn', '--status', '--data', str(self.home / 'unused')]), 1)
                self.assertEqual(json.loads(output.getvalue())['platform'], target)
                self.assertEqual(list(self.home.iterdir()), [])

    def test_unsupported_or_missing_api_cannot_fall_back_to_emulated_cpu(self):
        for native, success in ((0x14C, True), (AMD64, False)):
            self.host(native, success=success)
            self.assertEqual(dist.status(self.home)['code'], 'unsupported_platform')
        self.loader.side_effect = OSError
        self.assertEqual(dist.status(self.home)['code'], 'unsupported_platform')


class PayloadTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.gui, self.cli = self.folder / kit.GUI_EXE, self.folder / kit.CLI_EXE
        self.gui.write_bytes(pe(2))
        self.cli.write_bytes(pe(3))

    def test_reject_wrong_machine_bit_width_and_subsystem_before_launch(self):
        self.assertEqual(build.check_subsystems(self.gui, self.cli), kit.SUBSYSTEMS)
        for file, kind in ((self.gui, 2), (self.cli, 3)):
            narrow = bytearray(pe(kind))
            struct.pack_into('<H', narrow, 0x80 + 0x18, 0x10B)
            for bad in (pe(kind, ARM64), pe(kind, 0x14c), pe(5 - kind), narrow, pe(kind)[:0xa0]):
                file.write_bytes(bad)
                with self.assertRaisesRegex(build.BuildError, file.name):
                    build.check_subsystems(self.gui, self.cli)
            file.write_bytes(pe(kind))

    def test_specs_and_setup_keep_x64_compatibility_and_utf8(self):
        recovery = {'portable_windows_upgrade', 'build_portable', 'windows_signing', 'windows_kit_format'}
        staged = runpy.run_path(str(PACKAGING / 'build_asset_wheel.py'))['DESKTOP_FILES']
        self.assertTrue({f'packaging/{name}.py' for name in recovery} <= staged)
        for role in ('gui', 'cli'):
            exe, analysis = Mock(), Mock()
            analysis.return_value.datas = []
            listed = [('proxy_workbench/THIRD_PARTY_NOTICES.txt', 'list', 'DATA')]
            with patch.object(notices, 'frozen', return_value=listed):
                runpy.run_path(str(PACKAGING / f'proxy-workbench-windows-{role}.spec'),
                               init_globals=dict(SPECPATH=str(PACKAGING), Analysis=analysis, EXE=exe, PYZ=Mock()))
            self.assertEqual(analysis.return_value.datas, listed)
            self.assertIn([('X utf8', None, 'OPTION')], exe.call_args.args)
            self.assertIn((str(PACKAGING.parent / 'proxy_workbench/vpn-cores.json'), 'proxy_workbench'),
                          analysis.call_args.kwargs['datas'])
            if role == 'cli':
                self.assertIn(str(PACKAGING), analysis.call_args.kwargs['pathex'])
                self.assertTrue(recovery.issubset(analysis.call_args.kwargs['hiddenimports']))
                self.assertIn('package_managers', analysis.call_args.kwargs['excludes'])
            else:
                self.assertTrue(recovery.isdisjoint(analysis.call_args.kwargs['hiddenimports']))
        script = (PACKAGING / 'windows-installer.iss').read_text(encoding='utf-8')
        for key in ('ArchitecturesAllowed', 'ArchitecturesInstallIn64BitMode'):
            self.assertEqual([line for line in script.splitlines() if line.startswith(key + '=')],
                             [key + '=x64compatible'])

    def test_zip_staging_does_not_remove_or_disclose_the_unpacked_kit(self):
        _, top = kit.kit_names('3.1.0')
        saved = self.folder / top / 'data' / 'profile'
        saved.parent.mkdir(parents=True)
        saved.write_bytes(b'private')
        archive = build.make_portable_zip(self.folder, '3.1.0', executables=[self.gui, self.cli])
        kit.inspect_archive(archive, sha256=build.desktop.sha256_file(archive))
        self.assertEqual(saved.read_bytes(), b'private')
        with zipfile.ZipFile(archive) as source:
            self.assertCountEqual(source.namelist(), kit.LEGACY_MEMBERS)
            self.assertIn(b'x64 emulation', source.read(kit.PORTABLE_README))

    def test_cleanup_retries_only_temporary_windows_locks_and_still_fails_on_timeout(self):
        locked = PermissionError('busy')
        locked.winerror = 5
        with (patch.object(build.tempfile, 'TemporaryDirectory') as folder,
              patch.object(build.time, 'monotonic', side_effect=[0, 1, 0, 11]),
              patch.object(build.time, 'sleep') as sleep):
            cleanup = folder.return_value.cleanup
            cleanup.side_effect = [locked, None, locked]
            with build._portable_workspace():
                pass
            sleep.assert_called_once_with(0.2)
            with self.assertRaises(PermissionError), build._portable_workspace():
                pass
            self.assertEqual(cleanup.call_count, 3)

    def test_verification_rejects_mojibake_and_a_wrong_target(self):
        target = self.enterContext(patch.object(dist, '_target'))
        self.enterContext(patch.object(subprocess, 'run', side_effect=self.frozen))
        for arch, mode in (('windows-amd64', 'x64-native'), ('windows-arm64', 'x64-emulated')):
            target.return_value = self.arch = arch
            self.encoding = 'utf-8'
            self.assertEqual(build.verify_portable_cli(self.cli),
                             dict(core_target=arch, desktop_mode=mode, unicode_paths=True))
        # With the packed component beside the program, the CLI has to take it. The Arm core is another one.
        packed = self.folder / 'mihomo-LICENSE.txt'
        packed.write_text('GPL')
        self.downloads, self.spoiled = 0, False
        for arch, asked in (('windows-arm64', 0), ('windows-amd64', 1)):
            target.return_value = self.arch = arch
            self.assertEqual(build.verify_portable_cli(self.cli, [packed])['core_target'], arch)
            self.assertEqual(self.downloads, asked)
        self.spoiled = True
        with self.assertRaisesRegex(build.BuildError, 'failed vpn'):
            build.verify_portable_cli(self.cli, [packed])
        target.return_value = 'windows-arm64'
        with self.assertRaisesRegex(build.BuildError, 'windows-arm64'):
            build.verify_portable_cli(self.cli)
        self.encoding = 'cp1252'
        with self.assertRaisesRegex(build.BuildError, 'Unicode'):
            build.verify_portable_cli(self.cli)

    def test_verification_requires_all_actions_before_opening_a_profile(self):
        def broken_help(command, **kwargs):
            self.assertEqual(command[1:], ['portable-kit', '--help'])
            if writes:
                (Path(command[0]).parent / 'data').mkdir()
            return subprocess.CompletedProcess(command, 0, output)

        with (patch.object(dist, '_target', return_value='windows-amd64'),
              patch.object(subprocess, 'run', side_effect=broken_help)):
            for writes, output in ((False, b'upgrade backup verify-restored'),
                                   (True, b'upgrade backup restore verify-restored')):
                with self.assertRaisesRegex(build.BuildError, 'portable-kit'):
                    build.verify_portable_cli(self.cli)

    def frozen(self, command, **kwargs):
        program = Path(command[0])
        data = program.parent / 'data'
        self.assertTrue((program.parent / kit.MARKER).is_file())
        self.assertFalse(str(data).isascii())
        self.assertEqual(program.read_bytes(), self.cli.read_bytes())
        if command[1:] == ['portable-kit', '--help']:
            return subprocess.CompletedProcess(command, 0, b'upgrade backup restore verify-restored')
        if command[1:] == ['--print-paths']:
            result = dict(frozen=True, layout=dict(mode='portable', data=str(data)), executable=str(program))
            return subprocess.CompletedProcess(command, 0, json.dumps(result, ensure_ascii=False).encode(
                self.encoding, errors='replace'))
        if command[1:] == ['vpn', '--data', str(data), '--download']:
            self.downloads += 1
            packed = (program.parent / 'mihomo-LICENSE.txt').is_file() and not self.spoiled
            status = dict(ok=packed, code='ok' if packed else 'download_failed', platform=self.arch)
            return subprocess.CompletedProcess(command, 0 if packed else 1, json.dumps(status).encode())
        self.assertEqual(command[1:], ['vpn', '--data', str(data), '--status'])
        status = dict(ok=False, code='not_installed', platform=self.arch)
        return subprocess.CompletedProcess(command, 1, json.dumps(status).encode())
