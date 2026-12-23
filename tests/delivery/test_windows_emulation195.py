"""Offline Windows update selection with a signed fixture and simulated WinAPI."""
from contextlib import redirect_stdout
import ctypes
import io
import json
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.desktop import host as desktop
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.vpn import distribution as cores
from proxy_workbench.base.branding import PROJECT_URL
from tests.delivery.test_sign_update import pe
from tests.delivery.test_update_preflight import SignedFixture


AMD64, ARM64 = 0x8664, 0xAA64


class WindowsUpdate(SignedFixture):
    def setUp(self):
        super().setUp()
        version = self.fields['version']
        self.artifact = self.home / f'proxy-workbench-{version}-windows-x64-setup.exe'
        self.artifact.write_bytes(pe())
        self.sign(url=f'{PROJECT_URL}/releases/download/v{version}/{self.artifact.name}',
                  sha256=desktop.sha256_file(self.artifact), size=self.artifact.stat().st_size)
        self.enterContext(patch.object(check.sys, 'platform', 'win32'))
        self.enterContext(patch.object(check.platform, 'machine', return_value='AMD64'))
        self.kernel = self.enterContext(patch.object(ctypes, 'WinDLL', create=True)).return_value
        self.guest = self.kernel.IsWow64GuestMachineSupported
        self.kernel.GetMachineTypeAttributes = None

    def host(self, machine, process=0):
        def query(handle, current, native):
            pointer = ctypes.POINTER(ctypes.c_ushort)
            ctypes.cast(current, pointer)[0] = process
            ctypes.cast(native, pointer)[0] = machine
            return 1
        self.kernel.IsWow64Process2.side_effect = query

    def emulation(self, supported, status=0):
        def query(machine, output):
            self.assertEqual(machine, AMD64)
            ctypes.cast(output, ctypes.POINTER(ctypes.c_int))[0] = supported
            return status
        self.guest.side_effect = query

    def preview(self, allowed):
        with redirect_stdout(io.StringIO()) as out:
            status = __main__.main(['update-preflight', '--manifest', str(self.manifest),
                                    '--artifact', str(self.artifact), '--data', str(self.data),
                                    '--publisher-key', self.key])
        result = json.loads(out.getvalue())
        self.assertEqual(result['code'], 'preview_only' if allowed else 'unsupported_desktop_target')
        self.assertEqual(status, int(not allowed))
        self.assertEqual(result['package_verified'], allowed)
        self.assertFalse(result['applied'] or result['backup_created'])

    def test_native_x64_needs_no_guest_api(self):
        self.host(AMD64)
        del self.kernel.IsWow64GuestMachineSupported
        with patch.object(check.platform, 'machine', return_value='ARM64'):
            self.preview(True)
        self.guest.assert_not_called()

    def test_arm64_with_emulation_uses_x64_setup_but_native_core(self):
        self.emulation(True)
        for process, reported in ((AMD64, 'AMD64'), (0, 'ARM64')):
            with self.subTest(process=process), patch.object(check.platform, 'machine', return_value=reported):
                self.host(ARM64, process)
                self.preview(True)
                self.assertEqual(cores._target(), 'windows-arm64')
        self.assertEqual(self.guest.call_count, 2)

    def test_windows_11_requires_amd64_user_mode_support(self):
        self.host(ARM64, AMD64)
        self.emulation(True)
        for flags, status, allowed in ((0, 0, False), (6, 0, False), (1, 0, True),
                                       (5, 0, True), (1, -2147467259, False)):
            def query(machine, output):
                self.assertEqual(machine, AMD64)
                ctypes.cast(output, ctypes.POINTER(ctypes.c_uint32))[0] = flags
                return status
            with self.subTest(flags=flags, status=status):
                self.kernel.GetMachineTypeAttributes = query
                self.preview(allowed)
                self.assertEqual(cores._target(), 'windows-arm64')
        self.guest.assert_not_called()

    def test_arm64_requires_both_success_and_x64_support(self):
        self.host(ARM64)
        self.emulation(False)
        self.preview(False)
        self.emulation(True, status=-2147467259)  # E_FAIL, ignore the output parameter.
        self.preview(False)

    def test_arm64_guest_api_missing_or_failed(self):
        self.host(ARM64)
        for error in (OSError, ctypes.ArgumentError):
            with self.subTest(error=error):
                self.guest.side_effect = error
                self.preview(False)
        del self.kernel.IsWow64GuestMachineSupported
        self.preview(False)

    def test_unsupported_or_unknown_host_cannot_use_reported_cpu(self):
        self.host(0x014C)
        self.preview(False)
        self.kernel.IsWow64Process2.side_effect = ctypes.ArgumentError
        self.preview(False)
        self.guest.assert_not_called()
