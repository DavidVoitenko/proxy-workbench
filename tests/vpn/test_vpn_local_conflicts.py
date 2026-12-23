"""The only routing data in these tests comes from temporary files and fake pipes."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path, PureWindowsPath
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn import conflicts as vc, local_routes as local
from proxy_workbench.vpn.windows import connections as ras
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_conflicts import LINUX_CLEAN, MACOS, PRIVATE, ROUTE_PRINT, codes


V4 = """\
Iface Destination Gateway Flags RefCnt Use Metric Mask MTU Window IRTT
lan-private 00000000 010200C0 0003 0 0 20 00000000 0 0 0
tun-private 00000000 00000000 0001 0 0 15 00000080 0 0 0
tun-private 00000080 00000000 0001 0 0 15 00000080 0 0 0
secret-value 00000000 00000000 0000 0 0 20 00000000 0 0 0
"""
ZERO = '0' * 32
V6 = f"""\
{ZERO} 00 {ZERO} 00 fe800000000000000000000000000001 00000064 00000000 00000000 00000003 lan-private
{ZERO} 00 {ZERO} 00 {ZERO} ffffffff 00000001 00000000 00200200 lo
{ZERO} 00 20010db8000000000000000000000000 40 {ZERO} 00000001 00000000 00000000 00000001 tun-private
"""


class LocalConflictsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(local, '_PROC', self.home))
        self.os = SimpleNamespace(platform='linux', byteorder='little')
        self.enterContext(patch.object(local, 'sys', self.os))
        self.capture = self.enterContext(patch.object(ras, 'capture', return_value=None))
        blocked = AssertionError('unexpected process')
        self.launch = self.enterContext(patch.object(subprocess, 'Popen', side_effect=blocked))
        self.system = self.enterContext(patch.object(local, '_windows_directory',
                                                    return_value=PureWindowsPath('D:/Windows/System32')))

    def cli(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            try:
                status = __main__.main(['vpn-conflicts', *args])
            except SystemExit as exc:
                status = exc.code
        text = stdout.getvalue()
        for marker in (*PRIVATE, str(self.home), 'route.exe', '/usr/sbin/netstat', '/proc/net'):
            self.assertNotIn(marker, text + stderr.getvalue())
        return status, text, stderr.getvalue()

    def report(self):
        status, text, errors = self.cli('--local', '--json')
        self.assertEqual(errors, '')
        report = json.loads(text)
        self.assertEqual(status, vc.EXIT_CODES[report['verdict']])
        if report['verdict'] == 'invalid_input':
            self.assertEqual(set(report), {'version', 'verdict', 'reason', 'line'})
            self.assertIn(report['reason'], vc.REASON_CODES)
        else:
            self.assertEqual(set(report), {'version', 'verdict', 'complete', 'os', 'format', 'counts', 'findings'})
            self.assertFalse(report['complete'])
            for row in report['findings']:
                self.assertEqual(set(row), {'code', 'severity', 'basis', 'count'})
                self.assertIn(row['code'], vc.FINDING_CODES)
            for value in report['counts'].values():
                self.assertTrue(value is None or type(value) is int)
        return report

    def fake_child(self, output, status=0):
        child = Mock(stdout=io.BytesIO(output))
        child.wait.return_value = child.poll.return_value = status
        self.launch.side_effect = None
        self.launch.return_value = child
        return child

    def test_linux_split_default_metrics_and_scoped_ipv6(self):
        (self.home / 'route').write_text(V4, encoding='ascii')
        (self.home / 'ipv6_route').write_text(V6, encoding='ascii')
        report = self.report()
        self.assertEqual((report['os'], report['format'], report['verdict']), ('linux', 'records', 'conflict_signal'))
        counts = report['counts']
        self.assertEqual((counts['ipv4_routes'], counts['ipv6_routes'], counts['ignored_routes']), (3, 1, 1))
        self.assertEqual(counts['interfaces'], 2)
        self.assertIn('ipv4_split_default', codes(report))
        self.assertNotIn('ipv6_multiple_defaults', codes(report))
        self.assertNotIn('ipv6_blocking_default', codes(report))
        self.assertIn('system_proxy_missing', codes(report))
        self.assertIn('plan_missing', codes(report))
        status, text, errors = self.cli('--local', '--lang', 'ru')
        self.assertEqual((status, errors), (1, ''))
        self.assertIn('ipv4_split_default', text)
        self.assertIn('Что сделать', text)
        self.launch.assert_not_called()

    def test_linux_ipv4_only_endianness_and_bad_rows(self):
        route = self.home / 'route'
        route.write_text('\n'.join(V4.splitlines()[:2]), encoding='ascii')
        report = self.report()
        self.assertEqual(report['verdict'], 'incomplete')
        self.assertIn('ipv6_routes_missing', codes(report))
        self.assertNotIn('ipv4_tunnel_like_capture', codes(report))
        self.os.byteorder = 'big'
        route.write_text(V4.replace('010200C0', 'C0000201').replace('00000080', '80000000'), encoding='ascii')
        self.assertIn('ipv4_split_default', codes(self.report()))
        route.write_text('secret-value corrupted\n', encoding='ascii')
        self.assertEqual(self.report()['reason'], 'invalid_route_row')
        route.write_text(V4.replace('00000080', 'ff00ff00'), encoding='ascii')
        self.assertEqual(self.report()['reason'], 'invalid_route_row')
        self.launch.assert_not_called()

    def test_linux_bounds_and_missing_files(self):
        self.assertEqual(self.report()['reason'], 'file_missing')
        status, message, errors = self.cli('--local', '--lang', 'en')
        self.assertEqual((status, errors), (3, ''))
        self.assertIn('Try a saved export', message)
        (self.home / 'route').write_text(V4, encoding='ascii')
        with patch.object(local, 'MAX_ROUTES', 2):
            self.assertEqual(self.report()['reason'], 'too_many_routes')
        (self.home / 'ipv6_route').write_text(V6, encoding='ascii')
        with patch.object(local, 'MAX_BYTES', len(V4) + len(V6) - 1):
            self.assertEqual(self.report()['reason'], 'invalid_size')
        (self.home / 'ipv6_route').write_text(V6.replace(' 40 ', ' ff '), encoding='ascii')
        self.assertEqual(self.report()['reason'], 'invalid_route_row')

    def test_fixed_system_commands_without_inherited_options_or_paths(self):
        for platform, output, expected, system in (
            ('darwin', MACOS.encode(), ['/usr/sbin/netstat', '-rn'], 'macos'),
            ('win32', ROUTE_PRINT.encode('cp866'), [r'D:\Windows\System32\route.exe', 'print'], 'windows'),
        ):
            with self.subTest(platform=platform):
                self.os.platform = platform
                child = self.fake_child(output)
                report = self.report()
                self.assertEqual(report['os'], system)
                old = vc.analyze_bytes(output)
                self.assertEqual(report['counts'], old['counts'])
                extra = {'windows_vpn_unknown'} if system == 'windows' else set()
                self.assertEqual(codes(report).keys(), codes(old).keys() | extra)
                self.assertTrue(extra.isdisjoint(codes(old)))
                self.assertEqual(self.launch.call_args.args, (expected,))
                options = self.launch.call_args.kwargs
                self.assertIs(options['shell'], False)
                self.assertIs(options['close_fds'], True)
                self.assertEqual(options['stdin'], subprocess.DEVNULL)
                self.assertEqual(options['stderr'], subprocess.DEVNULL)
                self.assertEqual(options['stdout'], subprocess.PIPE)
                env = {'LC_ALL': 'C'} if system == 'macos' else {'SystemRoot': r'D:\Windows'}
                self.assertEqual(options['env'], env)
                self.assertTrue(child.stdout.closed)
                child.kill.assert_not_called()

    def test_windows_connection_snapshot_and_guidance(self):
        self.os.platform = 'win32'
        active = {1: ({'v4:10.8.0.2'}, {'v6:12'}), 2: (None, None)}
        for snapshots, expected in ((({}, {}), 'none'), ((active, {}), 'unknown'), ((active, active), 'active')):
            with self.subTest(expected=expected):
                self.capture.side_effect = snapshots
                self.fake_child(ROUTE_PRINT.encode('cp866'))
                report = self.report()
                found = codes(report)
                self.assertEqual({key for key in found if key.startswith('windows_vpn_')},
                                 {'windows_vpn_' + expected})
                for family in (4, 6):
                    prefix = f'ipv{family}_windows_vpn_'
                    self.assertEqual({key for key in found if key.startswith(prefix)},
                                     {prefix + 'full', prefix + 'unmapped'} if expected == 'active' else set())
                for lang in ('ru', 'en'):
                    text = vc.render(report, lang)
                    for key in found:
                        info = vc.guidance(key, lang, 'windows')
                        self.assertIn(info['cause'], text)
                        self.assertIn(info['steps'][0], text)

    def test_windows_specific_and_absent_routes(self):
        self.os.platform = 'win32'
        self.capture.return_value = {1: ({'v4:10.8.0.2'}, {'v6:1'})}
        routes = '\n'.join(line for line in ROUTE_PRINT.splitlines() if not line.strip().startswith('0.0.0.0'))
        self.fake_child(routes.encode('cp866'))
        found = codes(self.report())
        self.assertIn('ipv4_windows_vpn_specific', found)
        self.assertIn('ipv6_windows_vpn_absent', found)

    def test_invalid_or_unavailable_system_queries_return_only_existing_reasons(self):
        self.os.platform = 'unsupported'
        self.assertEqual(self.report()['reason'], 'file_unreadable')
        self.os.platform = 'win32'
        self.system.return_value = PureWindowsPath('//host.invalid/share/System32')
        self.assertEqual(self.report()['reason'], 'unsafe_path')
        self.launch.assert_not_called()
        self.os.platform = 'darwin'
        self.launch.side_effect = OSError('secret-value')
        self.assertEqual(self.report()['reason'], 'file_unreadable')
        self.fake_child(MACOS.encode(), status=1)
        self.assertEqual(self.report()['reason'], 'file_unreadable')
        self.fake_child(b'bad secret-value')
        self.assertEqual(self.report()['reason'], 'netstat_row_outside_section')
        self.fake_child(MACOS.encode())
        with patch.object(local, 'MAX_BYTES', 32):
            self.assertEqual(self.report()['reason'], 'invalid_size')

    def test_command_timeout_stops_the_process_and_discards_partial_output(self):
        self.os.platform = 'darwin'
        released = threading.Event()
        child = self.fake_child(b'')
        child.poll.return_value = None
        child.kill.side_effect = released.set

        class Stalled(io.BytesIO):
            def read(self, size):
                released.wait(3)
                return MACOS.encode()

        child.stdout = Stalled()
        with patch.object(local, '_TIMEOUT', 0.02):
            self.assertEqual(self.report()['reason'], 'file_unreadable')
        child.kill.assert_called_once_with()
        child = self.fake_child(MACOS.encode())
        child.wait.side_effect = subprocess.TimeoutExpired('secret-value', 1)
        self.assertEqual(self.report()['reason'], 'file_unreadable')

    def test_every_other_cli_path_keeps_local_collection_off(self):
        path = self.home / 'routes.txt'
        path.write_text(LINUX_CLEAN, encoding='ascii')
        with patch.object(local, 'snapshot', side_effect=AssertionError('unexpected inspection')):
            for options in ([], ['--loc'], ['--local', str(path)], ['--local', '--format', 'auto'],
                            ['--local', '--data-dir', 'unused'], ['--local', '--guidance']):
                self.assertEqual(self.cli(*options)[0], 2)
            self.assertEqual(self.cli('--guidance')[0], 0)
            status, text, _ = self.cli('--help')
            self.assertEqual(status, 0)
            self.assertIn('--local', text)
            self.assertEqual(json.loads(self.cli(str(path), '--json')[1]), vc.analyze_bytes(LINUX_CLEAN.encode()))
