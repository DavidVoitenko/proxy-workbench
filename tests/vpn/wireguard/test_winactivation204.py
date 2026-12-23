"""Offline Windows service handoff. No Windows binaries or real accounts required."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.vpn import distribution as dist
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('prepare_windows_tunnel', ROOT / 'packaging/prepare_windows_tunnel.py')
command = importlib.util.module_from_spec(spec)
spec.loader.exec_module(command)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def image(machine=0x8664, flags=0x22, signature=b'PE\0\0', magic=0x20B):
    raw = bytearray(1024)
    raw[:2] = b'MZ'
    struct.pack_into('<I4sHH12xHH', raw, 60, 64, signature, machine, 1, 240, flags)
    struct.pack_into('<H14xI48xH', raw, 88, magic, 4096, 3)
    struct.pack_into('<III12xI', raw, 340, 4096, 512, 512, 0x60000020)
    return bytes(raw)


_WINDOWS_PRIVATE = unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')


class WindowsTunnelKit(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        # This fixture models the target kit without an interactive login.
        # Check the real host rejection separately, then model that identity.
        if os.name == 'nt':
            from proxy_workbench.vpn.wireguard import port_windows as host
            import ctypes
            if ctypes.WinDLL('shell32.dll', winmode=0x800).IsUserAnAdmin():
                with self.assertRaisesRegex(ValueError, 'ordinary_user_required'):
                    host._identity()
                self.enterContext(patch.object(host, '_identity', return_value='fixture'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.output = self.home / 'kit'
        self.service = self.home / 'service.exe'
        self.service.write_bytes(image())
        self.profile = self.home / 'private.yaml'
        self.raw = (ROOT / 'native/windows-tun/testdata/login.json').read_bytes()
        self.profile.write_bytes(self.raw)
        self.approval = self.home / 'profile.sha256'
        self.approval.write_bytes((sha(self.raw) + '\n').encode())
        for path in (self.profile, self.approval):
            path.chmod(0o600)
        self.archive = self.home / 'mihomo-windows-amd64-v1.2.3.zip'
        self.manifest = self.home / 'pins.json'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.pin()
        self.options = dict(arch='amd64', service_sha256=sha(image()), approval=self.approval)

    def pin(self, core=image() + b'core', extra=False, arch='amd64'):
        member = f'mihomo-windows-{arch}.exe'
        with zipfile.ZipFile(self.archive, 'w') as archive:
            archive.writestr(member, core)
            if extra:
                archive.writestr('../outside.exe', 'other')
        record = dict(archive=self.archive.name, member=member, archive_size=self.archive.stat().st_size,
                      archive_sha256=sha(self.archive.read_bytes()), size=len(core), sha256=sha(core))
        section = 'compatible' if arch == 'amd64-compatible' else 'targets'
        self.manifest.write_text(json.dumps({'version': 'v1.2.3', section: {'windows-' + arch: record}}))

    def cli(self, operation='prepare', *, refused=False, confirm=True, guard=True, ipv6=False, **changes):
        args = [operation]
        if ipv6:
            args.append('--confirm-ipv6')
        options = self.options.copy()
        if operation == 'prepare':
            options.update(service=self.service, archive=self.archive, profile=self.profile, output=self.output)
            if confirm:
                args.append('--confirm-owner')
            if guard:
                args.append('--confirm-network-loss')
        else:
            options.update(kit=self.output)
        for key, value in (options | changes).items():
            args.extend(('--' + key.replace('_', '-'), str(value)))
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = command.main(args)
        result = out.getvalue() + err.getvalue()
        self.assertEqual(code, 2 if refused else 0, result)
        for secret in ('fixture', '93.184.', str(self.home)):
            self.assertNotIn(secret, result)
        parsed = json.loads(result)
        self.assertEqual(parsed['ok'], not refused)
        return parsed

    @_WINDOWS_PRIVATE
    def test_exact_private_payload_checksums_and_non_overwrite(self):
        prepared = self.cli(service_sha256=sha(image()).upper())
        self.assertFalse(prepared['installed'] or prepared['executed'])
        expected = {'service.exe', 'mihomo.exe', 'profile.json', 'profile.sha256', 'guard.approval',
                    'LICENSE', 'LICENSE-x-sys', 'LICENSE-netipx', 'LICENSE-wf', 'NOTICE.txt'}
        self.assertEqual({p.name for p in self.output.iterdir()}, expected | {'SHA256SUMS'})
        self.assertEqual((self.output / 'profile.json').read_bytes(), self.raw)
        self.assertEqual((self.output / 'guard.approval').read_bytes(),
                         b'pwb-wfp-v1 ' + self.approval.read_bytes())
        self.assertEqual((self.output / 'service.exe').read_bytes(), image())
        self.assertEqual((self.output / 'mihomo.exe').read_bytes(), image() + b'core')
        listing = ''.join(f'{sha((self.output / name).read_bytes())}  {name}\n' for name in sorted(expected))
        self.assertEqual((self.output / 'SHA256SUMS').read_bytes(), listing.encode())
        self.assertEqual(self.cli(refused=True)['error'], 'output_exists')
        self.assertEqual(self.cli('verify')['checksums_sha256'], prepared['checksums_sha256'])
        if os.name == 'posix':
            self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
            for path in self.output.iterdir():
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    @_WINDOWS_PRIVATE
    def test_ipv6_requires_separate_confirmations_for_prepare_and_verify(self):
        self.assertEqual(self.cli(ipv6=True, refused=True)['error'], 'invalid_default_tun')
        raw = (ROOT / 'native/windows-tun/testdata/ipv6.json').read_bytes()
        self.profile.write_bytes(raw)
        self.assertEqual(self.cli(ipv6=True, refused=True)['error'], 'profile_mismatch')
        self.approval.write_bytes((sha(raw) + '\n').encode())
        for arch, machine in (('amd64', 0x8664), ('arm64', 0xAA64)):
            with self.subTest(arch=arch):
                self.output = self.home / arch
                self.service.write_bytes(image(machine))
                self.archive = self.home / f'mihomo-windows-{arch}-v1.2.3.zip'
                self.pin(core=image(machine) + b'core', arch=arch)
                self.options.update(arch=arch, service_sha256=sha(image(machine)))
                self.assertEqual(self.cli(refused=True)['error'], 'invalid_default_tun')
                self.assertEqual(self.cli(ipv6=True, guard=False, refused=True)['error'],
                                 'network_loss_confirmation_required')
                self.assertFalse(self.output.exists())
                prepared = self.cli(ipv6=True)
                self.assertEqual(self.cli('verify', refused=True)['error'], 'invalid_default_tun')
                self.assertEqual(self.cli('verify', ipv6=True)['checksums_sha256'], prepared['checksums_sha256'])
                marker = self.output / 'guard.approval'
                self.assertEqual(marker.read_bytes(), b'pwb-wfp-v1 ' + self.approval.read_bytes())
                marker.write_bytes(b'pwb-wfp-v1 ' + (sha(self.raw) + '\n').encode())
                self.assertEqual(self.cli('verify', ipv6=True, refused=True)['error'], 'kit_mismatch')

    def test_guard_requires_explicit_consent_to_network_loss(self):
        self.assertEqual(self.cli(refused=True, guard=False)['error'], 'network_loss_confirmation_required')
        if os.name == 'nt' and sys.version_info < (3, 13):
            self.assertEqual(self.cli(refused=True)['error'], 'private_storage_unavailable')
        self.assertFalse(self.output.exists())

    @_WINDOWS_PRIVATE
    def test_x64_baseline_must_match_archive_approval_and_guard(self):
        standard = json.loads(self.manifest.read_text())
        normal_zip = self.archive
        self.archive = self.home / 'mihomo-windows-amd64-compatible-v1.2.3.zip'
        self.options.update(arch='amd64-compatible')
        core = image() + b'base'
        self.pin(core, arch='amd64-compatible')
        self.manifest.write_text(json.dumps(standard | json.loads(self.manifest.read_text())))
        self.assertEqual(self.cli(refused=True, archive=normal_zip)['error'], 'unexpected_filename')
        self.assertEqual(self.cli(refused=True)['error'], 'profile_mismatch')
        old = self.approval.read_bytes()
        bound = old + f'pwb-core-v1 windows-amd64-compatible {len(core)} {sha(core)}\n'.encode()
        self.approval.write_bytes(bound)
        self.assertEqual(self.cli(refused=True, arch='amd64', archive=normal_zip)['error'], 'profile_mismatch')
        self.assertEqual(self.cli(refused=True, guard=False)['error'], 'network_loss_confirmation_required')
        self.assertFalse(self.output.exists())
        result = self.cli()
        self.assertEqual((result['core_bytes'], result['core_sha256']), (len(core), sha(core)))
        self.assertEqual((self.output / 'guard.approval').read_bytes(), b'pwb-wfp-v1 ' + bound)
        self.assertEqual(self.cli('verify')['checksums_sha256'], result['checksums_sha256'])
        self.assertEqual(self.cli('verify', arch='amd64', refused=True)['error'], 'binary_mismatch')
        self.approval.write_bytes(old)
        self.assertEqual(self.cli('verify', refused=True)['error'], 'profile_mismatch')
        self.approval.write_bytes(bound)
        (self.output / 'guard.approval').write_bytes(b'pwb-wfp-v1 ' + old)
        self.assertEqual(self.cli('verify', refused=True)['error'], 'kit_mismatch')
        (self.output / 'mihomo.exe').write_bytes(image() + b'core')
        self.assertEqual(self.cli('verify', refused=True)['error'], 'binary_mismatch')

    @_WINDOWS_PRIVATE
    def test_service_requires_approval_executable_entry_arch_and_name(self):
        self.cli(refused=True, confirm=False)
        self.cli(refused=True, service_sha256='0'*64)
        self.cli(refused=True, service=self.profile)
        for service in (image(0xAA64), image(flags=0x2022), image(magic=0x10B), image(signature=b'fake'),
                        image()[:-1], image()[:364] + bytes(660)):
            self.service.write_bytes(service)
            self.assertEqual(self.cli(refused=True, service_sha256=sha(service))['error'],
                             'invalid_windows_executable')
        self.assertFalse(self.output.exists())

    @_WINDOWS_PRIVATE
    def test_core_name_pins_single_member_and_pe(self):
        renamed = self.home / 'untrusted.zip'
        renamed.write_bytes(self.archive.read_bytes())
        self.cli(refused=True, archive=renamed)
        self.archive.write_bytes(self.archive.read_bytes() + b'!')
        self.assertEqual(self.cli(refused=True)['error'], 'archive_mismatch')
        self.pin(extra=True)
        self.assertEqual(self.cli(refused=True)['error'], 'invalid_archive')
        self.pin(core=image(0xAA64))
        self.assertEqual(self.cli(refused=True)['error'], 'invalid_windows_executable')
        self.assertFalse(self.output.exists() or (self.home / 'outside.exe').exists())

    @_WINDOWS_PRIVATE
    def test_receipt_must_match_exact_canonical_windows_export(self):
        self.approval.write_bytes(b'a'*64 + b'\n')
        self.assertEqual(self.cli(refused=True)['error'], 'profile_mismatch')
        changed = self.raw.replace(b'MATCH,REJECT', b'MATCH,DIRECT')
        self.profile.write_bytes(changed)
        self.approval.write_bytes((sha(changed) + '\n').encode())
        self.assertEqual(self.cli(refused=True)['error'], 'invalid_default_tun')
        self.assertFalse(self.output.exists())

    @_WINDOWS_PRIVATE
    def test_recheck_external_approval_and_complete_unmodified_kit(self):
        self.cli()
        self.cli('verify', refused=True, approval=self.output / 'profile.sha256')
        self.cli('verify', refused=True, service_sha256='f'*64)
        for path in self.output.iterdir():
            original = path.read_bytes()
            path.write_bytes(b'!' + original[1:])
            self.cli('verify', refused=True)
            path.write_bytes(original)
        (self.output / 'extra.dll').touch()
        self.assertEqual(self.cli('verify', refused=True)['error'], 'unexpected_file')

    @unittest.skipUnless(os.name == 'posix', 'POSIX links and permissions')
    def test_reject_links_or_exposed_profile(self):
        linked = self.home / 'copy.yaml'
        linked.symlink_to(self.profile)
        self.cli(refused=True, profile=linked)
        self.profile.chmod(0o644)
        self.cli(refused=True)
        self.assertFalse(self.output.exists())
