"""Package manager manifests come only from a verified local release.

Every release here is a synthetic folder in a temporary directory: tiny PE
headers instead of real executables, a zip built the way ``build_windows.py``
builds it, and build manifests written by ``release_manifest.build_manifest``.
Signature tools are replaced by injected runners, so nothing leaves the
process and no real signing identity is consulted.
"""
import hashlib
import io
import json
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging'))

import package_managers as pm
import release_manifest
from tests.support.offline_guard import offline_network

VERSION = '3.1.0'
AUTHORITY = 'Developer ID Application: Example Maker (TEAM123456)'


def pe_image(subsystem=2, machine=pm.PE_MACHINE_AMD64, payload=b''):
    """The smallest bytes ``pe_info`` reads as a PE image."""
    head = bytearray(0x200)
    head[:2] = b'MZ'
    struct.pack_into('<I', head, 0x3C, 0x80)
    head[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<H', head, 0x84, machine)
    struct.pack_into('<H', head, 0x80 + 0x18, 0x20B)
    struct.pack_into('<H', head, 0x80 + 0x18 + 68, subsystem)
    return bytes(head) + payload


def done(returncode=0, stdout='', stderr=''):
    return mock.Mock(returncode=returncode, stdout=stdout, stderr=stderr)


def mac_runner(signed=True, notarized=True):
    """codesign, stapler and ditto as a signed (or unsigned) macOS host would answer."""
    def run(command):
        target = str(command[-1])
        if command[0] == 'ditto':
            with zipfile.ZipFile(command[3]) as archive:
                archive.extractall(command[4])
            return done()
        if command[0] == 'codesign':
            if target.endswith('.zip') or not signed:
                return done(1)
            if '--display' in command:
                return done(stderr=f'Authority={AUTHORITY}\nAuthority=Developer ID Certification Authority\n')
            return done()
        if command[:2] == ['xcrun', 'stapler']:
            return done(0 if notarized else 1)
        return done(1)
    return run


def any_tool(tool):
    return f'/usr/bin/{tool}'


class Release:
    """A synthetic release folder written the way the build scripts write one."""

    def __init__(self):
        self.root = Path(tempfile.mkdtemp(prefix='pw-pm-'))
        self.dist = self.root / 'dist'
        self.dist.mkdir()
        self.out = self.root / 'out'

    def cleanup(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # Windows -----------------------------------------------------------------

    def windows(self, *, setup=True, zip_cli=None, cli_machine=pm.PE_MACHINE_AMD64, extra=None):
        gui = self.dist / pm.GUI_EXE
        cli = self.dist / pm.CLI_EXE
        gui.write_bytes(pe_image(2, payload=b'gui'))
        cli.write_bytes(pe_image(3, machine=cli_machine, payload=b'cli'))
        portable = self.dist / f'proxy-workbench-{VERSION}-windows-x64-portable.zip'
        with zipfile.ZipFile(portable, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(pm.GUI_EXE, gui.read_bytes())
            archive.writestr(pm.CLI_EXE, zip_cli if zip_cli is not None else cli.read_bytes())
            archive.writestr(pm.PORTABLE_README, 'portable build\n')
        artifacts = [gui, cli, portable]
        if setup:
            installer = self.dist / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
            installer.write_bytes(pe_image(2, machine=0x14C, payload=b'inno setup'))
            artifacts.append(installer)
        if extra:
            path = self.dist / extra
            path.write_bytes(b'unexpected')
            artifacts.append(path)
        manifest = release_manifest.build_manifest(artifacts, version=VERSION, platform='win32',
                                                   finder=lambda tool: None, released_at=0)
        manifest['subsystems'] = {pm.GUI_EXE: 'windows-gui', pm.CLI_EXE: 'windows-console'}
        manifest['installer'] = dict(built=setup, per_user=True, note='test')
        self.write(f'proxy-workbench-{VERSION}-windows-x64.manifest.json', manifest)
        return manifest

    # macOS -------------------------------------------------------------------

    def macos(self, arch='arm64', *, signed=True, notarized=True):
        zip_path = self.dist / f'proxy-workbench-{VERSION}-macos-{arch}.zip'
        with zipfile.ZipFile(zip_path, 'w') as archive:
            archive.writestr(f'{pm.APP_BUNDLE}/Contents/MacOS/{pm.APP_NAME}', f'app {arch}')
        dmg = self.dist / f'proxy-workbench-{VERSION}-macos-{arch}.dmg'
        dmg.write_bytes(f'disk image {arch}'.encode())
        runner = mac_runner(signed=signed, notarized=notarized)
        manifest = release_manifest.build_manifest([zip_path, dmg], version=VERSION, platform='darwin',
                                                   runner=runner, finder=any_tool, released_at=0)
        manifest['artifacts'][-1]['notarized'] = signed and notarized
        bundle_signature = dict(signed=signed, authority=AUTHORITY if signed else '',
                                kind='codesign' if signed else 'unsigned', reason='test')
        manifest['bundle'] = dict(name=pm.APP_BUNDLE, signature=bundle_signature,
                                  notarized=signed and notarized)
        manifest['arch'] = arch
        self.write(f'proxy-workbench-{VERSION}-macos-{arch}.manifest.json', manifest)
        return manifest

    def write(self, name, manifest):
        (self.dist / name).write_text(json.dumps(manifest), encoding='utf-8')

    def generate(self, targets, **kwargs):
        kwargs.setdefault('runner', mac_runner())
        kwargs.setdefault('finder', lambda tool: None if tool == 'signtool' else any_tool(tool))
        return pm.generate(self.dist, VERSION, targets=targets, **kwargs)


class PackageManagerTestCase(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(lambda: self.assertEqual(list(attempts), []))
        self.release = Release()
        self.addCleanup(self.release.cleanup)

    def sha(self, name):
        return hashlib.sha256((self.release.dist / name).read_bytes()).hexdigest()


class FactsTests(unittest.TestCase):
    def test_installer_facts_match_the_real_inno_script(self):
        facts = pm.installer_facts()
        self.assertEqual(facts['gui'], pm.GUI_EXE)
        self.assertEqual(facts['cli'], pm.CLI_EXE)
        self.assertEqual(facts['product_code'], '{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1')

    def test_a_changed_installer_name_stops_the_generator(self):
        text = pm.ISS_PATH.read_text(encoding='utf-8').replace('-windows-x64-setup', '-windows-arm64-setup')
        with tempfile.TemporaryDirectory() as folder:
            iss = Path(folder) / 'windows-installer.iss'
            iss.write_text(text, encoding='utf-8')
            with self.assertRaisesRegex(pm.PackageManagerError, 'output'):
                pm.installer_facts(iss)

    def test_a_machine_wide_installer_stops_the_generator(self):
        text = pm.ISS_PATH.read_text(encoding='utf-8').replace('PrivilegesRequired=lowest',
                                                               'PrivilegesRequired=admin')
        with tempfile.TemporaryDirectory() as folder:
            iss = Path(folder) / 'windows-installer.iss'
            iss.write_text(text, encoding='utf-8')
            with self.assertRaisesRegex(pm.PackageManagerError, 'privileges'):
                pm.installer_facts(iss)

    def test_project_facts_are_plain_text(self):
        facts = pm.project_facts()
        self.assertEqual(facts['license'], 'AGPL-3.0-only')
        self.assertTrue(facts['homepage'].startswith('https://github.com/'))
        self.assertNotIn(',', facts['short'])

    def test_release_url_follows_the_v_tag(self):
        self.assertEqual(pm.release_url('3.1.0', 'a.exe'),
                         'https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.1.0/a.exe')


class WindowsTests(PackageManagerTestCase):
    def test_winget_and_scoop_carry_the_verified_digests(self):
        self.release.windows()
        files, report = self.release.generate(('winget', 'scoop'))
        setup = f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        portable = f'proxy-workbench-{VERSION}-windows-x64-portable.zip'
        installer = files[f'winget/{pm.DEFAULT_PACKAGE_ID}/{VERSION}/{pm.DEFAULT_PACKAGE_ID}.installer.yaml']
        self.assertIn(f'InstallerSha256: "{self.sha(setup).upper()}"', installer)
        self.assertIn('InstallerType: "inno"', installer)
        self.assertIn('Scope: "user"', installer)
        self.assertIn('Architecture: "x64"', installer)
        self.assertIn(f'InstallerUrl: "{pm.release_url(VERSION, setup)}"', installer)
        self.assertIn('ProductCode: "{6C0B2F1E-6C3B-4E3E-9E2B-7C7B1D0E5A21}_is1"', installer)
        locale = files[f'winget/{pm.DEFAULT_PACKAGE_ID}/{VERSION}/{pm.DEFAULT_PACKAGE_ID}.locale.en-US.yaml']
        self.assertIn('License: "AGPL-3.0-only"', locale)
        scoop = json.loads(files['scoop/proxy-workbench.json'])
        self.assertEqual(scoop['version'], VERSION)
        self.assertEqual(scoop['architecture']['64bit'],
                         dict(url=pm.release_url(VERSION, portable), hash=self.sha(portable)))
        self.assertEqual(scoop['bin'], [[pm.CLI_EXE, 'proxy-workbench']])
        self.assertEqual(scoop['shortcuts'], [[pm.GUI_EXE, 'Proxy Workbench']])
        self.assertFalse(report['targets']['winget']['signed'])

    def test_a_replaced_setup_is_refused(self):
        self.release.windows()
        setup = self.release.dist / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        data = bytearray(setup.read_bytes())
        data[-1] ^= 0xFF                      # same size, one byte different
        setup.write_bytes(bytes(data))
        with self.assertRaisesRegex(pm.PackageManagerError, 'checksum'):
            self.release.generate(('winget',))

    def test_a_replaced_portable_zip_is_refused(self):
        self.release.windows()
        portable = self.release.dist / f'proxy-workbench-{VERSION}-windows-x64-portable.zip'
        portable.write_bytes(portable.read_bytes() + b'\0')
        with self.assertRaisesRegex(pm.PackageManagerError, 'did not verify'):
            self.release.generate(('scoop',))

    def test_a_zip_with_a_different_cli_inside_is_refused(self):
        self.release.windows(zip_cli=pe_image(3, payload=b'other cli'))
        with self.assertRaisesRegex(pm.PackageManagerError, 'differs from the verified'):
            self.release.generate(('scoop',))

    def test_a_32_bit_cli_is_refused(self):
        self.release.windows(cli_machine=0x14C)
        with self.assertRaisesRegex(pm.PackageManagerError, 'not an x64'):
            self.release.generate(('scoop',))

    def test_an_unexpected_artifact_name_is_refused(self):
        self.release.windows(extra=f'proxy-workbench-{VERSION}-windows-arm64-setup.exe')
        with self.assertRaisesRegex(pm.PackageManagerError, 'unexpected artifacts'):
            self.release.generate(('winget',))

    def test_a_manifest_for_another_version_is_refused(self):
        manifest = self.release.windows()
        manifest['version'] = '3.0.4'
        self.release.write(f'proxy-workbench-{VERSION}-windows-x64.manifest.json', manifest)
        with self.assertRaisesRegex(pm.PackageManagerError, 'not 3.1.0'):
            self.release.generate(('winget',))

    def test_winget_without_an_installer_is_refused(self):
        self.release.windows(setup=False)
        with self.assertRaisesRegex(pm.PackageManagerError, 'needs the per-user setup'):
            self.release.generate(('winget',))
        files, _ = self.release.generate(('scoop',))
        self.assertIn('scoop/proxy-workbench.json', files)

    def test_a_symlinked_artifact_is_refused(self):
        self.release.windows()
        setup = self.release.dist / f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        real = self.release.root / 'elsewhere.exe'
        setup.rename(real)
        setup.symlink_to(real)
        with self.assertRaisesRegex(pm.PackageManagerError, 'missing'):
            self.release.generate(('winget',))

    def test_an_unverifiable_signature_claim_is_refused(self):
        manifest = self.release.windows()
        for entry in manifest['artifacts']:
            entry['signature'] = dict(signed=True, authority='', kind='authenticode', reason='claimed')
        self.release.write(f'proxy-workbench-{VERSION}-windows-x64.manifest.json', manifest)
        with self.assertRaisesRegex(pm.PackageManagerError, 'could not be verified'):
            self.release.generate(('winget',))

    def test_a_file_swapped_after_verification_is_caught_before_writing(self):
        self.release.windows()
        setup = f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        verified = self.sha(setup)
        (self.release.dist / setup).write_bytes(b'swapped')
        with self.assertRaisesRegex(pm.PackageManagerError, 'changed after it was verified'):
            pm.confirm_unchanged(self.release.dist, {setup: verified})


class InjectionTests(PackageManagerTestCase):
    def test_a_package_id_cannot_carry_yaml(self):
        self.release.windows()
        for bad in ('Proxy.Workbench\nInstallerUrl: "https://evil.invalid"', 'Proxy."Workbench"',
                    'NoDot', '../x.y'):
            with self.assertRaisesRegex(pm.PackageManagerError, 'package identifier'):
                self.release.generate(('winget',), package_id=bad)

    def test_a_version_cannot_carry_anything_but_digits(self):
        for bad in ('3.1.0"\nurl "x', '3.1', '3.1.0-beta', '03.1.0', '3.1.0 '):
            with self.assertRaisesRegex(pm.PackageManagerError, 'version'):
                pm.generate(self.release.dist, bad, targets=('scoop',))

    def test_unknown_targets_are_refused(self):
        with self.assertRaisesRegex(pm.PackageManagerError, 'targets'):
            pm.generate(self.release.dist, VERSION, targets=('chocolatey',))

    def test_the_ruby_writer_has_its_own_lock(self):
        project = dict(short='ok', homepage='https://github.com/x/y')
        with self.assertRaisesRegex(pm.PackageManagerError, 'release URL'):
            pm.render_homebrew(VERSION, {'arm64': dict(name='a#{x}.dmg', sha256='0' * 64)}, project)
        with self.assertRaisesRegex(pm.PackageManagerError, 'unsafe'):
            pm.render_homebrew(VERSION, {'arm64': dict(name='a.dmg', sha256='0"; system "id')}, project)


class HomebrewTests(PackageManagerTestCase):
    def test_a_signed_notarized_release_gives_a_cask_draft_for_both_arches(self):
        self.release.macos('arm64')
        self.release.macos('x86_64')
        files, report = self.release.generate(('homebrew',))
        cask = files['homebrew/proxy-workbench.rb']
        arm = f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        intel = f'proxy-workbench-{VERSION}-macos-x86_64.dmg'
        self.assertIn('cask "proxy-workbench" do', cask)
        self.assertIn(f'  on_arm do\n    sha256 "{self.sha(arm)}"\n    url "{pm.release_url(VERSION, arm)}"', cask)
        self.assertIn(f'  on_intel do\n    sha256 "{self.sha(intel)}"\n    url "{pm.release_url(VERSION, intel)}"', cask)
        self.assertIn('app "Proxy Workbench.app"', cask)
        self.assertNotIn('depends_on arch', cask)
        self.assertTrue(report['targets']['homebrew']['draft'])

    def test_a_single_arch_cask_declares_its_architecture(self):
        self.release.macos('arm64')
        files, _ = self.release.generate(('homebrew',))
        self.assertIn('depends_on arch: :arm64', files['homebrew/proxy-workbench.rb'])

    def test_an_unsigned_mac_build_is_never_a_cask(self):
        self.release.macos('arm64', signed=False)
        with self.assertRaisesRegex(pm.PackageManagerError, 'signed, notarized release was required'):
            self.release.generate(('homebrew',), runner=mac_runner(signed=False))

    def test_a_signed_but_unnotarized_mac_build_is_never_a_cask(self):
        self.release.macos('arm64', notarized=False)
        with self.assertRaisesRegex(pm.PackageManagerError, 'notarized'):
            self.release.generate(('homebrew',), runner=mac_runner(notarized=False))

    def test_a_notarization_claim_the_ticket_does_not_back_is_refused(self):
        self.release.macos('arm64')
        with self.assertRaisesRegex(pm.PackageManagerError, 'notarization'):
            self.release.generate(('homebrew',), runner=mac_runner(notarized=False))

    def test_a_replaced_disk_image_is_refused(self):
        self.release.macos('arm64')
        dmg = self.release.dist / f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        dmg.write_bytes(dmg.read_bytes().replace(b'disk', b'DISK'))
        with self.assertRaisesRegex(pm.PackageManagerError, 'checksum'):
            self.release.generate(('homebrew',))

    def test_an_arch_mismatch_is_refused(self):
        manifest = self.release.macos('arm64')
        manifest['arch'] = 'x86_64'
        self.release.write(f'proxy-workbench-{VERSION}-macos-arm64.manifest.json', manifest)
        with self.assertRaisesRegex(pm.PackageManagerError, 'records arch'):
            self.release.generate(('homebrew',))

    def test_no_mac_manifest_means_no_cask(self):
        self.release.windows()
        with self.assertRaisesRegex(pm.PackageManagerError, 'macos-<arch>.manifest.json'):
            self.release.generate(('homebrew',))


class CommandLineTests(PackageManagerTestCase):
    def run_main(self, *argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr), \
                mock.patch.object(pm.desktop, '_which', lambda tool, finder=None: None):
            code = pm.main(['--dist', str(self.release.dist), '--out', str(self.release.out),
                            '--version', VERSION, *argv])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_writes_reviewable_files_and_a_summary(self):
        self.release.windows()
        code, stdout, stderr = self.run_main('--target', 'winget', '--target', 'scoop')
        self.assertEqual(code, 0, stderr)
        summary = json.loads((self.release.out / 'package-managers.json').read_text(encoding='utf-8'))
        self.assertFalse(summary['submitted'])
        for relative, digest in summary['files'].items():
            data = (self.release.out / relative).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
        self.assertEqual(len(summary['files']), 4)

    def test_an_unsigned_mac_build_fails_the_run_and_writes_nothing(self):
        self.release.windows()
        self.release.macos('arm64', signed=False)
        code, _, stderr = self.run_main()      # all targets, homebrew included
        self.assertEqual(code, 1)
        self.assertIn('not written', stderr)
        self.assertFalse(self.release.out.exists())

    def test_a_replaced_file_fails_the_run_and_writes_nothing(self):
        self.release.windows()
        (self.release.dist / pm.CLI_EXE).write_bytes(pe_image(3, payload=b'tampered'))
        code, _, stderr = self.run_main('--target', 'scoop')
        self.assertEqual(code, 1)
        self.assertIn('checksum', stderr)
        self.assertFalse(self.release.out.exists())

    def test_never_writes_over_an_earlier_result(self):
        self.release.windows()
        self.release.out.mkdir()
        (self.release.out / 'keep.txt').write_text('earlier', encoding='utf-8')
        code, _, stderr = self.run_main('--target', 'scoop')
        self.assertEqual(code, 1)
        self.assertIn('new or empty folder', stderr)
        self.assertEqual((self.release.out / 'keep.txt').read_text(encoding='utf-8'), 'earlier')


if __name__ == '__main__':
    unittest.main()
