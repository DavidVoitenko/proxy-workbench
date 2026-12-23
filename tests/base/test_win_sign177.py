"""Exercise the actual builder, manifest, ZIP and verifier with inert bytes and fake OS tools."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'packaging'))

import build_windows as build
from proxy_workbench.base.branding import PRODUCT_VERSION
from tests.desktop.test_build_portable import pack
from tests.project.test_package_managers import pe_image
import verify_release
import windows_signing


PIN = 'AB' * 20
OTHER = 'CD' * 20
BASE = f'proxy-workbench-{PRODUCT_VERSION}-windows-x64'


class WindowsSigningTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / "build's files [1]"
        self.home.mkdir()
        self.gui = self.home / build.GUI_EXE
        self.cli = self.home / build.CLI_EXE
        self.setup = self.home / (BASE + '-setup.exe')
        self.archive = self.home / (BASE + '-portable.zip')
        self.manifest = self.home / (BASE + '.manifest.json')
        self.gui.write_bytes(pe_image(2))
        self.cli.write_bytes(pe_image(3))
        self.setup.write_bytes(b'installer fixture')
        self.signed = {}
        self.probes = []
        self.after_packaging = None
        self.enterContext(patch('builtins.print'))
        self.enterContext(patch.dict(os.environ, {build.THUMBPRINT_ENV: PIN.lower()}))
        self.enterContext(patch.object(build, 'require_windows'))
        self.enterContext(patch.object(build, 'build_executable', side_effect=[self.gui, self.cli]))
        self.enterContext(patch.object(build, 'build_installer', return_value=(self.setup, None)))
        self.enterContext(patch.object(build.pack_core, 'pack', side_effect=pack))
        self.tool = self.home / 'sdk' / 'signtool.exe'
        self.enterContext(patch.object(windows_signing, 'tools', return_value=(self.home, self.tool)))
        self.enterContext(patch.object(subprocess, 'run', side_effect=self.fake_run))
        self.enterContext(patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected process')))
        self.enterContext(patch.object(build.shutil, 'which', return_value=None))

    def fake_run(self, command, **options):
        if command[0] == str(self.tool):
            target = Path(command[-1])
            if command[1] == 'sign':
                self.assertEqual(command[2:6], ['/sha1', PIN, '/fd', 'SHA256'])
                self.assertNotIn('/p', command)
                self.assertNotIn('/f', command)
                self.signed[target] = '/tr' in command
                target.write_bytes(target.read_bytes() + b'signed')
                return subprocess.CompletedProcess(command, 0)
            self.assertEqual(command[1:3], ['verify', '/pa'])
            return subprocess.CompletedProcess(command, int(target not in self.signed))
        self.assertEqual(Path(command[0]).name, 'powershell.exe')
        self.assertIn('Get-AuthenticodeSignature -LiteralPath', command[-1])
        self.assertNotIn(str(self.home), command[-1])
        path = Path(options['env']['PWB_EXE'])
        self.probes.append(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest().upper()
        result = [PIN, digest, str(int(self.signed[path]))]
        if len(self.probes) > 3 and self.after_packaging:
            self.after_packaging(path, result)
        return subprocess.CompletedProcess(command, 0, '\r\n'.join(result).encode('ascii'), b'')

    def build(self, *flags):
        return build.main(['--dist', str(self.home), '--no-verify', '--installer', *flags])

    def verify(self, *flags):
        return verify_release.main([str(self.manifest), '--platform', 'win32', *flags])

    def test_strict_verification_rechecks_all_executables_and_external_pin(self):
        self.assertEqual(self.build('--sign'), 0)
        self.assertEqual(self.signed, {self.gui: True, self.cli: True, self.setup: True})
        self.assertEqual(self.verify('--require-windows-publisher', PIN.lower()), 0)
        self.assertEqual(self.probes, [self.gui, self.cli, self.setup] * 3)
        self.assertEqual(self.verify('--require-windows-publisher', OTHER), 1)
        data = json.loads(self.manifest.read_text())
        data['artifacts'] = [row for row in data['artifacts'] if row['name'] != self.setup.name]
        self.manifest.write_text(json.dumps(data))
        self.assertEqual(self.verify('--require-windows-publisher', PIN), 1)

    def test_wrong_installer_publisher_after_packaging_stops_build(self):
        def replace(path, response):
            if path == self.setup:
                response[0] = OTHER
        self.after_packaging = replace
        self.assertEqual(self.build('--sign'), 2)
        self.assertEqual(self.probes[-1], self.setup)
        self.assertFalse(self.manifest.exists())

    def test_signature_policy_does_not_accept_missing_timestamp_or_changed_bytes(self):
        self.assertEqual(self.build('--sign'), 0)
        for field, value in [(0, OTHER), (1, '0' * 64), (2, '0')]:
            with self.subTest(field=field):
                self.after_packaging = lambda path, response: response.__setitem__(field, value)
                self.assertEqual(self.verify(), 1)
        self.after_packaging = None
        del self.signed[self.setup]
        self.assertEqual(self.verify('--require-windows-publisher', PIN), 1)

    def test_repacked_zip_with_new_checksum_cannot_substitute_cli(self):
        self.assertEqual(self.build('--sign'), 0)
        with zipfile.ZipFile(self.archive, 'w') as archive:
            archive.write(self.gui, self.gui.name)
            archive.writestr(self.cli.name, pe_image(3, payload=b'replaced'))
            archive.writestr(build.PORTABLE_README_NAME, build.PORTABLE_README)
        data = json.loads(self.manifest.read_text())
        item = next(row for row in data['artifacts'] if row['name'] == self.archive.name)
        item.update(bytes=self.archive.stat().st_size, sha256=hashlib.sha256(self.archive.read_bytes()).hexdigest())
        self.manifest.write_text(json.dumps(data))
        self.assertEqual(self.verify('--require-windows-publisher', PIN), 1)

    def test_local_signatures_never_satisfy_public_release_policy(self):
        self.assertEqual(self.build('--sign-local'), 0)
        self.assertEqual(self.signed, {self.gui: False, self.cli: False, self.setup: False})
        self.assertEqual(self.verify(), 0)
        self.assertEqual(self.verify('--require-windows-publisher', PIN), 1)

    def test_configured_thumbprint_alone_never_signs(self):
        self.assertEqual(self.build(), 0)
        self.assertFalse(self.signed)
        self.assertFalse(self.probes)
        self.assertEqual(self.verify('--require-windows-publisher', PIN), 1)

    def test_malformed_selector_cannot_reach_signtool(self):
        with patch.dict(os.environ, {build.THUMBPRINT_ENV: PIN + '\n'}):
            self.assertEqual(self.build('--sign'), 2)
        self.assertFalse(self.signed)
        self.assertFalse(self.manifest.exists())

    def test_missing_tools_or_installer_cannot_downgrade_to_unsigned(self):
        with patch.object(windows_signing, 'tools', side_effect=windows_signing.SigningError('no SDK')):
            self.assertEqual(self.build('--sign'), 3)
        self.assertFalse(self.signed)
        with patch.object(build, 'build_installer', return_value=(None, 'no compiler')):
            self.assertEqual(self.build('--sign'), 2)
        self.assertFalse(self.manifest.exists())
