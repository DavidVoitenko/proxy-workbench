"""Read local CPU hints without launching clients, changing a choice or reporting CPU details."""
import ctypes
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn import distribution as dist
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as preview
from tests.support.offline_guard import offline_network


class CpuReport(unittest.TestCase):
    def setUp(self):
        isolated = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, isolated, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError))
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'private-data'
        self.target = self.enterContext(patch.object(dist, '_target', return_value='linux-amd64'))

    def read(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            rc = __main__.main(['vpn', '--data', str(self.folder), '--inventory', *args])
        self.assertEqual((rc, err.getvalue()), (1, ''))
        self.assertNotIn(str(self.folder), out.getvalue())
        self.assertFalse(self.folder.exists())
        return json.loads(out.getvalue())

    def test_explicit_report_before_install_and_unchanged_ordinary_inventory(self):
        with patch.object(dist, '_avx2', side_effect=AssertionError):
            ordinary = self.read()
        expected_code = ('private_storage_unavailable'
                         if os.name == 'nt' and sys.version_info < (3, 13) else 'not_installed')
        self.assertEqual(ordinary['code'], expected_code)
        compatible_hint = 'compatible' if expected_code == 'not_installed' else None
        for signal, label, suggestion in ((True, 'reported', None), (False, 'not_reported', compatible_hint),
                                          (None, 'unknown', None)):
            with self.subTest(signal=signal), patch.object(dist, '_avx2', return_value=signal):
                result = self.read('--cpu-info')
                info = result.pop('cpu_info')
                self.assertEqual(info, {'avx2': label, 'suggestion': suggestion, 'selected': None})
                self.assertEqual(result, ordinary)
        with patch.object(dist, 'install', side_effect=AssertionError), redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                __main__.main(['vpn', '--data', str(self.folder), '--download', '--cpu-info'])
        self.assertFalse(self.folder.exists())

    def test_arm_and_unrecognized_host_never_probe_x86(self):
        with patch.object(dist, '_avx2', side_effect=AssertionError):
            for system in ('windows', 'darwin', 'linux'):
                self.target.return_value = system + '-arm64'
                info = self.read('--cpu-info')['cpu_info']
                self.assertEqual(info, {'selected': None, 'avx2': 'not_required', 'suggestion': 'arm64'})
            self.target.side_effect = dist.VpnError('unsupported_platform')
            self.assertEqual(self.read('--cpu-info')['cpu_info']['avx2'], 'unknown')

    def test_linux_reports_only_complete_consistent_flag_lines(self):
        cpu = b'processor : 0\nmodel name : PRIVATE avx2\nflags : fpu sse2 avx\n'
        newer = cpu.replace(b' avx\n', b' avx avx2\n')
        for data, signal in ((cpu, False), (newer, True), (newer + b'\n' + newer, True),
                             (cpu + b'\n' + newer, None), (cpu + b'flags : avx2\n', None),
                             (newer.rstrip(), None), (b'flags :\n', None), (b'other: info\n', None),
                             (newer + b'x' * (4 * 1024**2) + b'\n', None)):
            with patch('builtins.open', return_value=io.BytesIO(data)):
                self.assertIs(dist._linux_avx2(), signal)
        with patch.object(dist.sys, 'platform', 'linux'), patch('builtins.open', side_effect=PermissionError):
            self.assertIsNone(dist._avx2())

    def test_mac_sysctl_requires_a_boolean_integer(self):
        def answer(code, value, size):
            def query(name, out, length, *_):
                self.assertEqual(name, b'hw.optional.avx2_0')
                out._obj.value = value
                length._obj.value = size
                return code
            return Mock(side_effect=query)

        for code, value, size, signal in ((0, 0, 4, False), (0, 1, 4, True), (-1, 0, 4, None),
                                           (0, 2, 4, None), (0, 1, 1, None)):
            library = SimpleNamespace(sysctlbyname=answer(code, value, size))
            with patch.object(ctypes, 'CDLL', return_value=library):
                self.assertIs(dist._mac_avx2(), signal)

    def test_windows_uses_supported_build_and_feature_index_only(self):
        for release, supported, expected in ((18363, 0, None), (19041, 0, False), (22000, 1, True)):
            probe = Mock(return_value=supported)
            library = SimpleNamespace(IsProcessorFeaturePresent=probe)
            with (patch.object(ctypes, 'WinDLL', create=True, return_value=library),
                  patch.object(dist.sys, 'getwindowsversion', create=True, return_value=SimpleNamespace(build=release))):
                self.assertIs(dist._windows_avx2(), expected)
            if expected is None:
                probe.assert_not_called()
            else:
                probe.assert_called_once_with(40)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_check_files_only_on_explicit_action(self):
        from playwright.sync_api import expect

        panel = self.page.locator('#vpn-preview')
        with patch.object(dist, '_target', return_value='linux-amd64'), patch.object(dist, '_avx2', return_value=False) as read:
            self.button(panel, 'VPN setup').click()
            button = self.button(panel, 'Check component files')
            expect(button).to_be_visible()
            read.assert_not_called()
            with self.page.expect_response('**' + preview.URL) as report:
                button.click()
            self.assertEqual(report.value.json()['cpu_info']['suggestion'], 'compatible')
            expect(panel).to_contain_text('The system does not report AVX2')
            read.assert_called_once_with()
            read.return_value = True
            button.click()
            expect(panel).to_contain_text('Other v3 requirements')
            expect(panel).not_to_contain_text('The system does not report AVX2')
            self.assertFalse((self.home / 'vpn-core').exists())
