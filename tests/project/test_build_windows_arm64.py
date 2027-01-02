"""Unit tests for native Windows ARM64 build, verification and staging."""
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging'))

import build_asset_wheel
import build_windows
import build_windows_arm64 as arm64
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery import release_provenance as origin
from windows_kit_format import PE_MACHINE_AMD64, PE_MACHINE_ARM64, pe_info


def make_pe(machine=PE_MACHINE_ARM64, subsystem=2, magic=0x20B, payload=b''):
    head = bytearray(0x200)
    head[:2] = b'MZ'
    struct.pack_into('<I', head, 0x3C, 0x80)
    head[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<H', head, 0x84, machine)
    struct.pack_into('<H', head, 0x80 + 0x18, magic)
    struct.pack_into('<H', head, 0x80 + 0x18 + 68, subsystem)
    return bytes(head) + payload


def write_pair(folder, version=PRODUCT_VERSION):
    installer, archive = arm64.names(version)
    sums = {}
    for name, body in ((installer, b'installer'), (archive, b'portable')):
        path = folder / name
        path.write_bytes(body)
        digest = hashlib.sha256(body).hexdigest()
        sums[name] = digest
        (folder / (name + '.sha256')).write_bytes(origin.checksum_bytes({name: digest}))
    pin = hashlib.sha256(origin.checksum_bytes(sums)).hexdigest()
    return (installer, archive), pin


class PeAndSubsystemTests(unittest.TestCase):
    def test_pe_info_accepts_arm64_pe32_plus_and_rejects_pe32(self):
        self.assertEqual(pe_info(make_pe(PE_MACHINE_ARM64, 2, 0x20B)), (PE_MACHINE_ARM64, 'windows-gui'))
        self.assertEqual(pe_info(make_pe(PE_MACHINE_ARM64, 3, 0x20B)), (PE_MACHINE_ARM64, 'windows-console'))
        self.assertIsNone(pe_info(make_pe(PE_MACHINE_ARM64, 2, 0x10B)))

    def test_check_subsystems_enforces_matching_architecture(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            gui_arm, cli_arm = folder / 'gui-arm.exe', folder / 'cli-arm.exe'
            gui_x64, cli_x64 = folder / 'gui-x64.exe', folder / 'cli-x64.exe'
            gui_arm.write_bytes(make_pe(PE_MACHINE_ARM64, 2))
            cli_arm.write_bytes(make_pe(PE_MACHINE_ARM64, 3))
            gui_x64.write_bytes(make_pe(PE_MACHINE_AMD64, 2))
            cli_x64.write_bytes(make_pe(PE_MACHINE_AMD64, 3))

            self.assertEqual(
                build_windows.check_subsystems(gui_arm, cli_arm, arm64=True),
                {build_windows.GUI_EXE: 'windows-gui', build_windows.CLI_EXE: 'windows-console'},
            )
            self.assertEqual(
                build_windows.check_subsystems(gui_x64, cli_x64, arm64=False),
                {build_windows.GUI_EXE: 'windows-gui', build_windows.CLI_EXE: 'windows-console'},
            )
            with self.assertRaisesRegex(build_windows.BuildError, 'arm64'):
                build_windows.check_subsystems(gui_x64, cli_arm, arm64=True)
            with self.assertRaisesRegex(build_windows.BuildError, 'x64'):
                build_windows.check_subsystems(gui_arm, cli_x64, arm64=False)


class InventoryAndStageTests(unittest.TestCase):
    def test_names_validates_version(self):
        installer, archive = arm64.names('4.6.0')
        self.assertEqual(installer, 'proxy-workbench-4.6.0-windows-arm64-setup.exe')
        self.assertEqual(archive, 'proxy-workbench-4.6.0-windows-arm64-portable.zip')
        with self.assertRaisesRegex(ValueError, 'Invalid release version'):
            arm64.names('4.6')

    def test_included_tracks_release_inventory(self):
        tag = 'v' + PRODUCT_VERSION
        pair = arm64.names(PRODUCT_VERSION)
        required = {*pair, *(n + '.sha256' for n in pair)}
        self.assertIs(arm64.included(tag), origin.includes_windows_arm(tag))
        self.assertFalse(arm64.included('v4.7.0'))
        self.assertTrue(arm64.included('v4.8.0'))
        with mock.patch.object(origin, 'asset_names', return_value=required | {'other'}):
            self.assertTrue(arm64.included(tag))
        with mock.patch.object(origin, 'asset_names', return_value={pair[0]}):
            with self.assertRaisesRegex(ValueError, 'Incomplete ARM64 release inventory'):
                arm64.included(tag)

    def test_verify_accepts_exact_pair_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / 'arm64'
            folder.mkdir()
            (installer, archive), pin = write_pair(folder)
            self.assertEqual(arm64.verify(folder, PRODUCT_VERSION), pin)

            (folder / 'extra.txt').write_text('no', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Expected only'):
                arm64.verify(folder, PRODUCT_VERSION)
            (folder / 'extra.txt').unlink()

            (folder / installer).write_bytes(b'tampered')
            with self.assertRaisesRegex(ValueError, 'Incorrect checksum'):
                arm64.verify(folder, PRODUCT_VERSION)

            with self.assertRaisesRegex(ValueError, 'Expected an ARM64 build folder'):
                arm64.verify(Path(temp) / 'missing', PRODUCT_VERSION)

            real = Path(temp) / 'real'
            real.mkdir()
            link = Path(temp) / 'link'
            link.symlink_to(real)
            with self.assertRaisesRegex(ValueError, 'Expected an ARM64 build folder'):
                arm64.verify(link, PRODUCT_VERSION)

    def test_verify_rejects_symlinked_file(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / 'arm64'
            folder.mkdir()
            (installer, _), _ = write_pair(folder)
            outside = Path(temp) / 'outside.exe'
            (folder / installer).rename(outside)
            (folder / installer).symlink_to(outside)
            with self.assertRaisesRegex(ValueError, 'Invalid ARM64 download'):
                arm64.verify(folder, PRODUCT_VERSION)

    def test_stage_copies_verified_files_and_refuses_bad_state(self):
        with tempfile.TemporaryDirectory() as temp:
            src = Path(temp) / 'src'
            dst = Path(temp) / 'dst'
            src.mkdir()
            dst.mkdir()
            pair, pin = write_pair(src)
            required = {*pair, *(n + '.sha256' for n in pair)}

            with mock.patch.object(origin, 'asset_names', return_value=set()):
                with self.assertRaisesRegex(ValueError, 'Unrecognized ARM64 release'):
                    arm64.stage(src, dst, pin, PRODUCT_VERSION)

            with mock.patch.object(origin, 'asset_names', return_value=required):
                with self.assertRaisesRegex(ValueError, 'changed after launch verification'):
                    arm64.stage(src, dst, '0' * 64, PRODUCT_VERSION)
                arm64.stage(src, dst, pin, PRODUCT_VERSION)
                self.assertEqual({p.name for p in dst.iterdir()}, required)
                with self.assertRaises(FileExistsError):
                    arm64.stage(src, dst, pin, PRODUCT_VERSION)


class BuildOrchestrationTests(unittest.TestCase):
    def test_build_calls_arm64_steps_and_writes_checksums(self):
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp) / 'ready'
            installer_name, archive_name = arm64.names(PRODUCT_VERSION)

            def fake_build_exec(root, work, spec, name):
                path = work / name
                path.write_bytes(make_pe(PE_MACHINE_ARM64, 2 if name == build_windows.GUI_EXE else 3))
                return path

            def fake_pack(target, core):
                self.assertEqual(target, 'windows-arm64')
                core.mkdir(parents=True, exist_ok=True)
                for fname in ('mihomo-windows-arm64-v1.19.35.zip', 'mihomo-LICENSE.txt', 'mihomo-SOURCE.txt'):
                    (core / fname).write_bytes(b'core')

            def fake_installer(root, work, version, *, arm64=False):
                self.assertTrue(arm64)
                setup = work / installer_name
                setup.write_bytes(b'arm64-setup')
                return setup, None

            def fake_zip(work, version, *, executables, component, out=None, readme=None):
                self.assertEqual(len(component), 3)
                Path(out).write_bytes(b'arm64-zip')
                return Path(out)

            with mock.patch.object(build_windows, 'require_windows'), \
                    mock.patch.object(arm64.sysconfig, 'get_platform', return_value='win-arm64'), \
                    mock.patch.object(build_windows.vpn_distribution, '_target', return_value='windows-arm64'), \
                    mock.patch.object(build_windows, 'build_executable', side_effect=fake_build_exec), \
                    mock.patch.object(build_windows.pack_core, 'pack', side_effect=fake_pack), \
                    mock.patch.object(build_windows, 'verify_launch') as launch_mock, \
                    mock.patch.object(build_windows, 'verify_portable_cli') as cli_mock, \
                    mock.patch.object(build_windows, 'build_installer', side_effect=fake_installer), \
                    mock.patch.object(build_windows, 'make_portable_zip', side_effect=fake_zip):
                pin = arm64.build(out)

            launch_mock.assert_called_once()
            cli_mock.assert_called_once()
            self.assertTrue(cli_mock.call_args.kwargs['arm64'])
            self.assertEqual(arm64.verify(out, PRODUCT_VERSION), pin)
            self.assertEqual(
                {p.name for p in out.iterdir()},
                {installer_name, archive_name, installer_name + '.sha256', archive_name + '.sha256'},
            )


class WorkflowAndPackagingConfigTests(unittest.TestCase):
    def test_arm64_installer_and_workflow_config(self):
        arm_iss = (ROOT / 'packaging/windows-arm64.iss').read_text(encoding='utf-8')
        self.assertIn('windows-arm64-setup', arm_iss)
        self.assertIn('ArchitecturesAllowed=arm64', arm_iss)
        main_iss = (ROOT / 'packaging/windows-installer.iss').read_text(encoding='utf-8')
        self.assertIn('#ifdef NativeArm64', main_iss)
        self.assertIn('#include "windows-arm64.iss"', main_iss)
        self.assertIn('packaging/build_windows_arm64.py', build_asset_wheel.DESKTOP_FILES)
        self.assertIn('packaging/windows-arm64.iss', build_asset_wheel.DESKTOP_FILES)

        wf = (ROOT / '.github/workflows/windows-arm64.yml').read_text(encoding='utf-8')
        self.assertIn('runs-on: windows-11-arm', wf)
        self.assertIn('architecture: arm64', wf)
        self.assertIn('shell: pwsh', wf)
        self.assertIn('build_windows_arm64.py', wf)

        rel = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        self.assertIn('build_windows_arm64.py --included', rel)
        self.assertIn('build_windows_arm64.py --stage arm64', rel)
        self.assertIn('uses: ./.github/workflows/windows-arm64.yml', rel)


if __name__ == '__main__':
    unittest.main()
