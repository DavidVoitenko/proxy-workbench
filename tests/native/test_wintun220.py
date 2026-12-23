"""Offline Windows tunnel preflight. Native host calls are simulated explicitly."""
from contextlib import redirect_stderr, redirect_stdout
import ctypes
import importlib.util
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tests.support.offline_guard import offline_network
from tests.vpn.wireguard.test_winactivation204 import command, image, sha

HERE = Path(__file__).resolve().parents[2] / 'native/windows-tun'
SCRIPT = HERE / 'Test-WindowsTunnel.ps1'
spec = importlib.util.spec_from_file_location('tunnel_preflight', HERE / 'preflight.py')
probe = importlib.util.module_from_spec(spec)
# Restore only the alias. Restoring a snapshot of all sys.modules drops
# preflight's imports while their parent packages still reference them.
_missing = object()
_previous = sys.modules.get('prepare_windows_tunnel', _missing)
sys.modules['prepare_windows_tunnel'] = command
try:
    spec.loader.exec_module(probe)
finally:
    if _previous is _missing:
        sys.modules.pop('prepare_windows_tunnel', None)
    else:
        sys.modules['prepare_windows_tunnel'] = _previous


def wintun(machine):
    return image(machine=machine, flags=0x2022) + b'wintun.dll\0WintunCreateAdapter\0WintunStartSession\0'


class Preflight(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.kit = self.folder / 'kit'
        self.kit.mkdir(mode=0o700)
        self.approval = self.folder / 'profile.sha256'
        self.enterContext(patch.object(probe, 'sys', SimpleNamespace(platform='win32', version_info=(3, 13))))
        self.identity = self.enterContext(patch.object(probe.local, '_identity'))
        self.paths = self.enterContext(patch.object(probe.local, '_local_paths'))
        self.native = self.enterContext(patch.object(command.dist, '_windows_machine'))
        self.pins = self.enterContext(patch.object(command.dist, '_pins'))
        self.slices = self.enterContext(patch.dict(probe._WINTUN, clear=True))
        self.api = Mock()
        self.api.OpenSCManagerW.return_value = 42
        self.api.OpenServiceW.return_value = 0
        self.enterContext(patch.object(probe.service, '_bind', return_value=self.api))
        self.last = self.enterContext(patch.object(ctypes, 'GetLastError', create=True, return_value=1060))
        self.enterContext(patch.object(probe.ip, '_api', return_value=(Mock(), Mock())))
        self.adapter = self.enterContext(patch.object(probe.ip, '_adapter', return_value=probe.ip._Link('missing')))
        self.route = self.enterContext(patch.object(probe.ip, '_route', return_value=8))

    def fixture(self, arch='amd64', *, ipv6=False):
        self.native.return_value = 'amd64' if arch == 'amd64-compatible' else arch
        machine = command._MACHINES[arch]
        dll = wintun(machine)
        service = image(machine)
        core = image(machine) + dll
        self.slices[arch] = (len(service), len(dll), sha(dll))
        pin = SimpleNamespace(version='v1.2.3', target='windows-' + arch, size=len(core), sha256=sha(core),
                              archive='test.zip', archive_sha256='f'*64)
        self.pins.return_value = {pin.version: pin}
        raw = (HERE / 'testdata' / ('ipv6.json' if ipv6 else 'login.json')).read_bytes()
        receipt = probe.service.approval_bytes(sha(raw), pin)
        self.approval.write_bytes(receipt)
        self.approval.chmod(0o600)
        files = command._files(SimpleNamespace(arch=arch, service_sha256=sha(service), confirm_ipv6=ipv6),
                               pin, service, core, raw, receipt)
        for name, data in files.items():
            target = self.kit / name
            target.write_bytes(data)
            target.chmod(0o600)
        self.args = [arch, str(self.kit), str(self.approval), sha(service), sha(files['SHA256SUMS'])]

    def run_check(self, expected='verified'):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = probe.main(self.args)
        self.assertEqual(out.getvalue(), expected + '\n')
        self.assertEqual(status, 0 if expected == 'verified' else 2)
        self.api.StartServiceW.assert_not_called()
        self.api.ControlService.assert_not_called()

    def test_native_targets_read_only_and_no_kit_execution(self):
        for arch in ('amd64', 'arm64', 'amd64-compatible'):
            self.fixture(arch)
            before = {p: p.read_bytes() for p in self.folder.rglob('*') if p.is_file()}
            self.run_check()
            self.assertEqual(before, {p: p.read_bytes() for p in self.folder.rglob('*') if p.is_file()})
            self.pins.assert_called_with('windows-' + arch)
            self.paths.assert_called_with(self.kit, self.approval)
            self.api.OpenServiceW.assert_called_with(42, 'ProxyWorkbenchTunnel', 4)
            self.api.CloseServiceHandle.assert_called_with(42)

    def test_preflight_requires_matching_ipv6_choice_before_host_queries(self):
        self.fixture()
        self.args.append('--confirm-ipv6')
        self.run_check('invalid_default_tun')
        for arch in ('amd64', 'arm64', 'amd64-compatible'):
            self.fixture(arch, ipv6=True)
            self.api.OpenSCManagerW.reset_mock()
            self.run_check('invalid_default_tun')
            self.args.append('--confirm-ipv')
            self.run_check('preflight_unavailable')
            self.api.OpenSCManagerW.assert_not_called()
            self.args[-1] = '--confirm-ipv6'
            self.run_check()
            self.api.OpenSCManagerW.assert_called_once()

    def test_no_arch_fallback_or_unsafe_paths(self):
        self.fixture('amd64-compatible')
        self.native.return_value = 'arm64'
        self.run_check('windows_arch_mismatch')
        self.args[0] = 'arm64-compatible'
        self.run_check('windows_arch_mismatch')
        self.fixture()
        self.native.return_value = 'arm64'
        self.run_check('windows_arch_mismatch')
        self.native.return_value = None
        self.run_check('unsupported_windows_arch')
        self.native.return_value = 'amd64'
        self.paths.side_effect = probe.VpnError('unsafe_path')
        self.run_check('unsafe_path')
        self.identity.side_effect = probe.VpnError('ordinary_user_required')
        self.run_check('ordinary_user_required')
        self.pins.assert_not_called()

    def test_receipts_kit_changes_and_privacy(self):
        self.fixture()
        self.args[4] = 'A'*64
        self.run_check('checksums_mismatch')
        self.args[3] = '0'*64
        self.run_check('service_mismatch')
        self.fixture()
        self.args[2] = str(self.kit / 'profile.sha256')
        self.run_check('external_approval_required')
        self.fixture()
        profile = self.kit / 'profile.json'
        raw = profile.read_bytes().replace(b'MATCH,REJECT', b'MATCH,DIRECT')
        profile.write_bytes(raw)
        self.run_check('profile_mismatch')
        self.approval.write_bytes((sha(raw) + '\n').encode())
        self.run_check('invalid_default_tun')
        self.fixture()
        (self.kit / 'guard.approval').write_bytes(b'secret')
        self.run_check('kit_mismatch')
        self.fixture()
        (self.kit / 'mihomo.exe').write_bytes(bytes(8192))
        self.run_check('invalid_kit_file_size')
        self.fixture()
        (self.kit / 'wintun.dll').touch()
        self.run_check('unexpected_file')
        self.api.OpenSCManagerW.assert_not_called()

    def test_wrong_embedded_image_or_substituted_payload(self):
        self.fixture()
        offset, length, digest = probe._WINTUN['amd64']
        self.slices['amd64'] = (offset + 1, length, digest)
        self.run_check('wintun_mismatch')
        for dll in (wintun(0xAA64), image(0x8664), wintun(0x8664).replace(b'WintunStart', b'BogusMethod')):
            self.slices['amd64'] = (0, len(dll), sha(dll))
            with self.assertRaisesRegex(probe.VpnError, 'invalid_wintun_image'):
                probe._wintun(dll, 'amd64')

    def test_conflicts_and_inconclusive_observations_block(self):
        self.fixture()
        self.api.OpenServiceW.return_value = 77
        self.run_check('service_exists')
        self.api.CloseServiceHandle.assert_any_call(77)
        self.api.OpenServiceW.return_value = 0
        self.last.return_value = 5
        self.run_check('service_query_failed')
        self.last.return_value = 1060
        for state in ('up', 'inactive', 'unknown'):
            self.adapter.return_value = probe.ip._Link(state)
            self.run_check('adapter_query_failed' if state == 'unknown' else 'adapter_exists')
        self.adapter.return_value = probe.ip._Link('missing')
        for values, code in (([8, 7, 8, 7], 'conflicting_ipv4_routes'), ([7]*3 + [8], 'network_changed'),
                             (['unknown']*4, 'route_query_failed'), (['no_route']*4, 'missing_ipv4_route')):
            self.route.side_effect = values
            self.run_check(code)
        self.route.side_effect = OSError('sensitive host data')
        self.run_check('preflight_unavailable')


class PinnedWintun(unittest.TestCase):
    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_MIHOMO_COMPATIBLE_DIR'), 'requires the baseline ZIP')
    def test_baseline_embedded_wintun_without_execution(self):
        arch = 'amd64-compatible'
        root = Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_COMPATIBLE_DIR'])
        pin = next(iter(command.dist._pins('windows-' + arch).values()))
        with command.dist._local_archive(root / pin.archive, pin) as archive, io.BytesIO() as unpacked:
            command.dist._unpack(archive, pin, unpacked)
            core = unpacked.getvalue()
            command._check_pe(core, arch)
            probe._wintun(core, arch)
            self.assertEqual(probe._WINTUN[arch][1:], probe._WINTUN['amd64'][1:])


class PowerShellEntry(unittest.TestCase):
    @unittest.skipUnless(shutil.which('pwsh'), 'PowerShell not installed')
    def test_missing_arguments_or_non_windows_refusal(self):
        env = dict(os.environ, POWERSHELL_TELEMETRY_OPTOUT='1', POWERSHELL_UPDATECHECK='Off')
        result = subprocess.run(['pwsh', '-NoLogo', '-NoProfile', '-NonInteractive', '-File', str(SCRIPT),
                                 '-Kit', 'secret'], env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 2)
        self.assertRegex(result.stdout.strip(), r'^preflight=blocked reason=(windows_64bit_required|invalid_arguments)$')
        self.assertEqual(result.stderr, '')
