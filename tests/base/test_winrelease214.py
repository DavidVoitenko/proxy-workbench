"""Offline SignPath round trips. Only the Windows tools and launch probes are fake."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from tests.desktop.test_build_portable import COMPONENT, pack, pinned
from tests.project.test_package_managers import pe_image

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_windows as build
    import verify_release
    import windows_signing

BASE = f'proxy-workbench-{PRODUCT_VERSION}-windows-x64'
SETUP = BASE + '-setup.exe'
PIN = 'AB' * 20
OPT = 0x98


def program(kind, payload, *, narrow=False):
    data = bytearray(pe_image(kind, payload=payload))
    struct.pack_into('<H', data, OPT - 4, 224 if narrow else 240)
    struct.pack_into('<H', data, OPT, 0x10b if narrow else 0x20b)
    struct.pack_into('<I', data, OPT + (92 if narrow else 108), 16)
    return bytes(data)


def response(data):
    result = bytearray(data + bytes(-len(data) % 8))
    struct.pack_into('<I', result, OPT + 64, 234)
    cert = OPT + (128 if data[OPT + 1] == 1 else 144)
    struct.pack_into('<II', result, cert, len(result), 16)
    return bytes(result) + struct.pack('<IHH', 16, 0x200, 2) + b'fixture!'


class SignPathReleaseTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.apps = {build.GUI_EXE: program(2, b'gui'), build.CLI_EXE: program(3, b'cli!')}
        self.stage('apps', self.apps)
        self.signer, self.stamp = PIN, '1'
        self.enterContext(patch('builtins.print'))
        self.enterContext(patch.dict(os.environ, {build.THUMBPRINT_ENV: PIN}))
        self.enterContext(patch.object(build, 'require_windows'))
        self.enterContext(patch.object(build, 'build_executable', side_effect=AssertionError('unexpected rebuild')))
        self.launch = self.enterContext(patch.object(build, 'verify_launch', return_value={'second_launch': {}}))
        self.enterContext(patch.object(build, 'verify_portable_cli', return_value={}))
        self.enterContext(patch.object(build.pack_core, 'pack', side_effect=pack))
        pinned(self)
        self.enterContext(patch.object(windows_signing, 'tools', return_value=(self.home, self.home / 'signtool')))
        self.enterContext(patch.object(subprocess, 'run', side_effect=self.sdk))
        self.compiler = self.enterContext(patch.object(build, 'build_installer', side_effect=self.compile_setup))

    def stage(self, stage, sources):
        unsigned, signed = self.home / ('unsigned-' + stage), self.home / ('signed-' + stage)
        unsigned.mkdir()
        signed.mkdir()
        with zipfile.ZipFile(signed / 'returned.zip', 'w') as archive:
            for name, data in sources.items():
                (unsigned / name).write_bytes(data)
                archive.writestr(name, response(data))

    def sdk(self, command, **options):
        if Path(command[0]).name == 'signtool':
            self.assertEqual(command[1:3], ['verify', '/pa'])
            return subprocess.CompletedProcess(command, int(Path(command[-1]).suffix != '.exe'))
        self.assertEqual(Path(command[0]).name, 'powershell.exe')
        path = Path(options['env']['PWB_EXE'])
        digest = hashlib.sha256(path.read_bytes()).hexdigest().upper()
        report = f'{self.signer}\r\n{digest}\r\n{self.stamp}\r\n'.encode()
        return subprocess.CompletedProcess(command, 0, report, b'')

    def compile_setup(self, root, dist, version):
        self.assertEqual(version, PRODUCT_VERSION)
        payload = b''
        for name, data in self.apps.items():
            actual = (dist / name).read_bytes()
            self.assertEqual(actual, response(data))
            payload += actual
        setup = dist / SETUP
        setup.write_bytes(program(2, payload, narrow=True))
        return setup, None

    def build(self, step, folder):
        return build.main(['--installer', '--dist', str(self.home / folder), '--signpath-' + step, str(self.home)])

    def test_build_setup_then_verify_and_release_both_archives(self):
        self.assertEqual(self.build('setup', 'prepared'), 0)
        self.assertFalse(list((self.home / 'prepared').glob('*.manifest.json')))
        self.stage('setup', {SETUP: (self.home / 'prepared' / SETUP).read_bytes()})
        self.assertEqual(self.build('release', 'dist'), 0)
        self.compiler.assert_called_once()
        manifest = self.home / 'dist' / (BASE + '.manifest.json')
        self.assertEqual(verify_release.main([str(manifest), '--platform', 'win32',
                                              '--require-windows-publisher', PIN]), 0)
        with zipfile.ZipFile(self.home / 'dist' / (BASE + '-portable.zip')) as archive:
            for name, data in self.apps.items():
                self.assertEqual(archive.read(name), response(data))
            self.assertEqual({name: archive.read(name) for name in COMPONENT}, COMPONENT)

    def test_reject_substitution_even_if_system_would_trust_the_publisher(self):
        original = self.home / 'unsigned-apps' / build.GUI_EXE
        original.write_bytes(program(2, b'bad'))
        self.assertEqual(self.build('setup', 'wrong'), 2)
        self.launch.assert_not_called()
        original.write_bytes(self.apps[build.GUI_EXE])
        self.assertEqual(self.build('setup', 'prepared'), 0)
        setup = (self.home / 'prepared' / SETUP).read_bytes()
        self.stage('setup', {SETUP: setup})
        (self.home / 'unsigned-setup' / SETUP).write_bytes(setup[:-1] + b'x')
        self.assertEqual(self.build('release', 'dist'), 2)
        self.assertFalse(list((self.home / 'dist').glob('*.manifest.json')))

    def test_reject_unsigned_missing_timestamp_wrong_pin_or_invalid_response_before_launch(self):
        self.signer = 'CD' * 20
        self.assertEqual(self.build('setup', 'wrong-pin'), 2)
        self.signer, self.stamp = PIN, '0'
        self.assertEqual(self.build('setup', 'missing-time'), 2)
        self.stamp = '1'
        raw = self.home / 'signed-apps' / 'returned.zip'
        data = self.apps[build.GUI_EXE]
        signed = response(data)
        for i, bad in enumerate([data, signed + b'extra', signed[:-16] + bytes(16),
                                 signed[:len(data)] + b'x' + signed[len(data) + 1:]]):
            with zipfile.ZipFile(raw, 'w') as archive:
                archive.writestr(build.GUI_EXE, bad)
                archive.writestr(build.CLI_EXE, response(self.apps[build.CLI_EXE]))
            self.assertEqual(self.build('setup', str(i)), 2)
        with zipfile.ZipFile(raw, 'a') as archive:
            archive.writestr('../unexpected.exe', b'x')
        self.assertEqual(self.build('setup', 'unexpected'), 2)
        raw.write_bytes(b'not a zip')
        self.assertEqual(self.build('setup', 'invalid'), 2)
        self.launch.assert_not_called()
        self.compiler.assert_not_called()

    def test_version_resources_and_request_isolation(self):
        for name in self.apps:
            text = windows_signing.version_info(name)
            compile(text, 'version.txt', 'eval')
            for item in (PRODUCT_NAME, PRODUCT_VERSION, name):
                self.assertIn(item, text)
        workflow = (ROOT / '.github/workflows/release.yml').read_text()
        request = (ROOT / '.github/workflows/signpath-request.yml').read_text()
        self.assertNotIn('SIGNPATH_API_TOKEN', workflow)
        self.assertNotIn('checkout', request)
        self.assertNotIn(': write', request)
        self.assertIn('github.triggering_actor == github.repository_owner', request)
        self.assertIn('environment: windows-signpath', request)
        self.assertIn('skip-decompress: true', request)
        self.assertEqual(workflow.count('uses: ./.github/workflows/signpath-request.yml'), 2)
        self.assertLess(workflow.index('--signpath-setup'), workflow.index('--signpath-release'))
