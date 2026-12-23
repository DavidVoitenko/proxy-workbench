"""Synthetic guest TUN negative SOCKS5 exit-authorization receipts, preparation, and shell checks."""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import (
    NONCE, PREFIX, RECORDS as LEGACY_RECORDS, SCRIPT, SHELL_FIXTURE_TIMEOUT, capture, console,
)
from tests.project.test_vm_firewall import CRASH, LEGACY as FIREWALL_LEGACY, TCP_LEGACY
from tests.project.test_vm_lifecycle import LIFECYCLE_CHECK
from tests.project.test_vm_per_exit import PER_EXIT_RECORDS
from tests.project.test_vm_recovery import RECOVERY
from tests.project.test_vm_transfer_check import TRANSFER_CHECK
from tests.project.test_vm_udp_check import UDP_CHECK

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


AUTH_CHECK = (
    b'arch aarch64',
    b'kernel 6.12.31-PRIVATE-virt',
    b'offline 1',
    b'tun_dev 1',
    b'experiment tun_auth_check',
    b'baseline_routes captured',
    b'baseline_dns captured',
    b'baseline_fds 4',
    b'baseline_listeners none',
    b'baseline_procs clean',
    b'baseline_direct unreachable',
    b'pid_start 43701',
    b'if_start 107',
    b'controller_start verified',
    b'auth 401',
    b'route_tun 1',
    b'no_direct_listener 1',
    b'rx_auth_before_start 100',
    b'tx_auth_before_start 200',
    b'rx_auth_before_end 420',
    b'tx_auth_before_end 510',
    b'auth_before_outcome delivered',
    b'auth_before_rfc1929_status 0',
    b'auth_before_marker matched',
    b'auth_before_proxy_rx 55',
    b'auth_before_proxy_tx 14',
    b'auth_before_http_rx 65',
    b'auth_before_http_tx 74',
    b'auth_before_http_body_tx 16',
    b'auth_before_client_rx 74',
    b'if_after_before 107',
    b'pid_after_before 43701',
    b'controller_before verified',
    b'rx_auth_deny_start 420',
    b'tx_auth_deny_start 510',
    b'rx_auth_deny_end 420',
    b'tx_auth_deny_end 650',
    b'auth_deny_outcome rejected',
    b'auth_deny_rfc1929_status 1',
    b'auth_deny_direct_blocked 1',
    b'auth_deny_proxy_rx 45',
    b'auth_deny_proxy_tx 4',
    b'auth_deny_http_rx 0',
    b'auth_deny_http_tx 0',
    b'auth_deny_http_body_tx 0',
    b'auth_deny_client_rx 0',
    b'if_after_deny 107',
    b'pid_after_deny 43701',
    b'controller_deny verified',
    b'rx_auth_restore_start 420',
    b'tx_auth_restore_start 650',
    b'rx_auth_restore_end 760',
    b'tx_auth_restore_end 980',
    b'auth_restore_outcome delivered',
    b'auth_restore_rfc1929_status 0',
    b'auth_restore_marker matched',
    b'auth_restore_proxy_rx 56',
    b'auth_restore_proxy_tx 14',
    b'auth_restore_http_rx 66',
    b'auth_restore_http_tx 74',
    b'auth_restore_http_body_tx 16',
    b'auth_restore_client_rx 74',
    b'if_after_restore 107',
    b'pid_after_restore 43701',
    b'controller_restore verified',
    b'core_exit clean',
    b'tun_removed 1',
    b'procs_after clean',
    b'listeners_after none',
    b'routes_restored 1',
    b'dns_restored 1',
    b'fds_after 4',
    b'direct_after unreachable',
    b'cleanup 1',
    b'done 1',
)


EXPECTED = {
    'schema': 'proxy-workbench.vm-auth-report',
    'schema_version': 1,
    'code': 'auth_check_verified',
    'experiment_complete': True,
    'auth_check_verified': True,
    'scope': 'disposable_offline_guest_lab_not_host_vpn',
    'measurement_basis': 'synthetic_guest_auth_not_vpn_billing',
    'tun_continuous': True,
    'process_continuous': True,
    'guest_controller_verified': True,
    'tun_removed': True,
    'routes_restored': True,
    'dns_restored': True,
    'fd_count_stable': True,
    'no_leftover_processes': True,
    'no_leftover_listeners': True,
    'cleanup_confirmed': True,
    'guest_tun_rx_bytes': 660,
    'guest_tun_tx_bytes': 780,
    'direct_delivery_blocked': {
        'before_core': 'unreachable',
        'route_via_tun': True,
        'no_direct_listener': True,
        'during_deny': True,
        'after_cleanup': 'unreachable',
    },
    'stages': {
        'allow_before': {
            'outcome': 'delivered',
            'rfc1929_status': 0,
            'marker_delivered': True,
            'controller_verified': True,
            'http_request_bytes': 65,
            'http_response_bytes': 74,
            'http_response_body_bytes': 16,
            'proxy_overhead_rx_bytes': 55,
            'proxy_overhead_tx_bytes': 14,
            'responder_rx_bytes': 120,
            'responder_tx_bytes': 88,
            'tun_rx_bytes': 320,
            'tun_tx_bytes': 310,
            'tun_overhead_rx_bytes': 246,
            'tun_overhead_tx_bytes': 245,
        },
        'deny': {
            'outcome': 'rejected',
            'rfc1929_status': 1,
            'marker_delivered': False,
            'direct_delivery_blocked': True,
            'controller_verified': True,
            'http_request_bytes': 0,
            'http_response_bytes': 0,
            'http_response_body_bytes': 0,
            'proxy_overhead_rx_bytes': 45,
            'proxy_overhead_tx_bytes': 4,
            'responder_rx_bytes': 45,
            'responder_tx_bytes': 4,
            'tun_rx_bytes': 0,
            'tun_tx_bytes': 140,
        },
        'allow_restore': {
            'outcome': 'delivered',
            'rfc1929_status': 0,
            'marker_delivered': True,
            'controller_verified': True,
            'http_request_bytes': 66,
            'http_response_bytes': 74,
            'http_response_body_bytes': 16,
            'proxy_overhead_rx_bytes': 56,
            'proxy_overhead_tx_bytes': 14,
            'responder_rx_bytes': 122,
            'responder_tx_bytes': 88,
            'tun_rx_bytes': 340,
            'tun_tx_bytes': 330,
            'tun_overhead_rx_bytes': 266,
            'tun_overhead_tx_bytes': 264,
        },
    },
    'totals': {
        'payload_rx_bytes': 32,
        'http_rx_bytes': 148,
        'http_tx_bytes': 131,
        'proxy_overhead_rx_bytes': 156,
        'proxy_overhead_tx_bytes': 32,
        'tun_rx_bytes': 660,
        'tun_tx_bytes': 780,
    },
    'vpn_setup_handoff': {
        'report_kind': 'guest_tun_auth_evidence',
        'can_enable_tunnel': False,
        'protection_confirmed': False,
        'opens_system_install': False,
        'contains_executable_parameters': False,
        'contains_personal_data': False,
        'isolated_guest_without_nic': True,
        'host_state_changed': False,
        'auth_transition_verified': True,
    },
}


class AuthCheckConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def assert_private(self, output):
        for marker in (
            'PRIVATE', NONCE, '43701', '107', '6.12.31', 'PWBTEST', 'aarch64',
            '192.0.2.1', '19887', '2001:db8', 'pwbtest0', '/run/pwb',
            prepare.AUTH_FIXTURE_USERNAME,
            prepare.AUTH_FIXTURE_ALLOW_PASSWORD,
            prepare.AUTH_FIXTURE_DENY_PASSWORD,
            prepare.AUTH_MARKER_BEFORE.decode('ascii'),
            prepare.AUTH_MARKER_RESTORE.decode('ascii'),
        ):
            self.assertNotIn(marker, output)

    def rejected(self, raw, nonce=NONCE, *, expected_phase=None, expected_reason=None):
        report = console.verify_console(raw, nonce, auth_check=True)
        self.assertEqual(report['schema'], 'proxy-workbench.vm-auth-report')
        self.assertEqual(report['schema_version'], 1)
        self.assertIs(report['experiment_complete'], False)
        self.assertIs(report['auth_check_verified'], False)
        self.assertIsNone(report['tun_continuous'])
        self.assertIsNone(report['process_continuous'])
        self.assertEqual(report['scope'], 'disposable_offline_guest_lab_not_host_vpn')
        self.assertEqual(
            report['vpn_setup_handoff'],
            {
                'report_kind': 'guest_tun_auth_evidence',
                'can_enable_tunnel': False,
                'protection_confirmed': False,
                'opens_system_install': False,
                'contains_executable_parameters': False,
                'contains_personal_data': False,
                'isolated_guest_without_nic': True,
                'host_state_changed': False,
                'auth_transition_verified': False,
            },
        )
        self.assertEqual(
            set(report),
            {
                'schema', 'schema_version', 'code', 'experiment_complete',
                'auth_check_verified', 'scope', 'tun_continuous', 'process_continuous',
                'failed_phase', 'failure_reason', 'vpn_setup_handoff',
            },
        )
        if expected_phase is not None:
            self.assertEqual(report['failed_phase'], expected_phase)
        if expected_reason is not None:
            self.assertEqual(report['failure_reason'], expected_reason)
        self.assert_private(json.dumps(report))
        return report['code']

    def test_valid_auth_report_noise_line_endings_and_handoff_invariants(self):
        noise = b'\xff\x00 PRIVATE boot noise\r\n'
        raw = noise + capture(AUTH_CHECK[:14]) + noise + capture(AUTH_CHECK[14:], b'\r\n') + noise
        report = console.verify_console(raw, NONCE, auth_check=True)
        self.assertEqual(report, EXPECTED)
        self.assertIs(report['vpn_setup_handoff']['can_enable_tunnel'], False)
        self.assertIs(report['vpn_setup_handoff']['protection_confirmed'], False)
        self.assertIs(report['vpn_setup_handoff']['host_state_changed'], False)
        self.assertIs(report['vpn_setup_handoff']['opens_system_install'], False)
        self.assertIs(report['vpn_setup_handoff']['contains_executable_parameters'], False)
        self.assertIs(report['vpn_setup_handoff']['contains_personal_data'], False)
        self.assert_private(json.dumps(report))

    def test_high_u64_counters_preserve_exact_deltas(self):
        maximum = (1 << 64) - 1
        base_rx = maximum - 1000
        base_tx = maximum - 1200
        records = []
        for row in AUTH_CHECK:
            name, value = row.split()
            if name.startswith(b'rx_'):
                row = name + b' ' + str(base_rx + (int(value) - 100)).encode('ascii')
            elif name.startswith(b'tx_'):
                row = name + b' ' + str(base_tx + (int(value) - 200)).encode('ascii')
            records.append(row)
        self.assertEqual(console.verify_console(capture(records), NONCE, auth_check=True), EXPECTED)

    def test_every_metric_required_exactly_once_and_in_order(self):
        for index in range(len(AUTH_CHECK)):
            with self.subTest(index=index):
                self.rejected(capture(AUTH_CHECK[:index]))
                self.rejected(capture(AUTH_CHECK[:index] + AUTH_CHECK[index + 1:]))
                self.rejected(capture(AUTH_CHECK[:index + 1] + AUTH_CHECK[index:]))
                if index:
                    swapped = list(AUTH_CHECK)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.rejected(capture(swapped))

    def test_continuity_loss_marks_changed_without_verifying_auth_check(self):
        for name in (
            b'if_start', b'pid_start',
            b'if_after_before', b'pid_after_before',
            b'if_after_deny', b'pid_after_deny',
            b'if_after_restore', b'pid_after_restore',
        ):
            with self.subTest(name=name):
                lines = [name + b' 23' if row.startswith(name + b' ') else row for row in AUTH_CHECK]
                report = console.verify_console(capture(lines), NONCE, auth_check=True)
                self.assertEqual(
                    report,
                    {
                        'schema': 'proxy-workbench.vm-auth-report',
                        'schema_version': 1,
                        'code': 'changed',
                        'experiment_complete': True,
                        'auth_check_verified': False,
                        'scope': 'disposable_offline_guest_lab_not_host_vpn',
                        'tun_continuous': name.startswith(b'pid_'),
                        'process_continuous': name.startswith(b'if_'),
                        'vpn_setup_handoff': {
                            'report_kind': 'guest_tun_auth_evidence',
                            'can_enable_tunnel': False,
                            'protection_confirmed': False,
                            'opens_system_install': False,
                            'contains_executable_parameters': False,
                            'contains_personal_data': False,
                            'isolated_guest_without_nic': True,
                            'host_state_changed': False,
                            'auth_transition_verified': False,
                        },
                    },
                )

    def test_fd_leak_and_invalid_fd_count_rejected(self):
        raw = capture(AUTH_CHECK).replace(b'fds_after 4', b'fds_after 5')
        self.assertEqual(
            self.rejected(raw, expected_phase='cleanup', expected_reason='fd_count_changed'),
            'fd_count_changed',
        )
        for target, bad, phase in (
            (b'baseline_fds 4', b'baseline_fds 0', 'setup'),
            (b'baseline_fds 4', b'baseline_fds 1025', 'setup'),
            (b'fds_after 4', b'fds_after 01', 'cleanup'),
            (b'fds_after 4', b'fds_after PRIVATE', 'cleanup'),
        ):
            self.assertEqual(
                self.rejected(capture(AUTH_CHECK).replace(target, bad, 1), expected_phase=phase),
                'invalid_fd_count',
            )

    def test_counter_corruption_and_tun_framing_violations_rejected(self):
        base = capture(AUTH_CHECK)
        self.assertEqual(
            self.rejected(base.replace(b'rx_auth_before_end 420', b'rx_auth_before_end 99'), expected_phase='allow_before'),
            'counter_decreased',
        )
        self.assertEqual(
            self.rejected(base.replace(b'tx_auth_deny_end 650', b'tx_auth_deny_end 510'), expected_phase='deny'),
            'counter_stalled',
        )
        self.assertEqual(
            self.rejected(base.replace(b'rx_auth_restore_end 760', b'rx_auth_restore_end 420'), expected_phase='allow_restore'),
            'counter_stalled',
        )
        # Before: min rx = 100 + 74 + 40 = 214, min tx = 200 + 65 + 40 = 305.
        self.assertEqual(
            self.rejected(base.replace(b'rx_auth_before_end 420', b'rx_auth_before_end 213'), expected_phase='allow_before'),
            'tun_below_http_exchange',
        )
        self.assertEqual(
            self.rejected(base.replace(b'tx_auth_before_end 510', b'tx_auth_before_end 304'), expected_phase='allow_before'),
            'tun_below_http_exchange',
        )
        # Restore: min rx = 420 + 74 + 40 = 534, min tx = 650 + 66 + 40 = 756.
        self.assertEqual(
            self.rejected(base.replace(b'rx_auth_restore_end 760', b'rx_auth_restore_end 533'), expected_phase='allow_restore'),
            'tun_below_http_exchange',
        )
        self.assertEqual(
            self.rejected(base.replace(b'tx_auth_restore_end 980', b'tx_auth_restore_end 755'), expected_phase='allow_restore'),
            'tun_below_http_exchange',
        )
        boundary = (
            base.replace(b'rx_auth_before_end 420', b'rx_auth_before_end 214')
                .replace(b'tx_auth_before_end 510', b'tx_auth_before_end 305')
                .replace(b'rx_auth_before_start 100', b'rx_auth_before_start 100')
                .replace(b'rx_auth_deny_start 420', b'rx_auth_deny_start 214')
                .replace(b'tx_auth_deny_start 510', b'tx_auth_deny_start 305')
                .replace(b'rx_auth_deny_end 420', b'rx_auth_deny_end 214')
                .replace(b'tx_auth_deny_end 650', b'tx_auth_deny_end 350')
                .replace(b'rx_auth_restore_start 420', b'rx_auth_restore_start 214')
                .replace(b'tx_auth_restore_start 650', b'tx_auth_restore_start 350')
                .replace(b'rx_auth_restore_end 760', b'rx_auth_restore_end 328')
                .replace(b'tx_auth_restore_end 980', b'tx_auth_restore_end 456')
        )
        self.assertTrue(console.verify_console(boundary, NONCE, auth_check=True)['auth_check_verified'])

    def test_corrupted_metrics_and_state_values_rejected(self):
        base = capture(AUTH_CHECK)
        for bad_line, expected_code, expected_phase in (
            (b'auth_before_proxy_rx 54', 'unexpected_auth_metric', 'allow_before'),
            (b'auth_before_proxy_tx 15', 'unexpected_auth_metric', 'allow_before'),
            (b'auth_before_http_rx 66', 'unexpected_auth_metric', 'allow_before'),
            (b'auth_before_http_body_tx 1', 'unexpected_auth_metric', 'allow_before'),
            (b'auth_deny_proxy_rx 47', 'unexpected_auth_metric', 'deny'),
            (b'auth_deny_proxy_tx 14', 'unexpected_auth_metric', 'deny'),
            (b'auth_deny_http_rx 1', 'unexpected_auth_metric', 'deny'),
            (b'auth_deny_http_tx 1', 'unexpected_auth_metric', 'deny'),
            (b'auth_deny_http_body_tx 1', 'unexpected_auth_metric', 'deny'),
            (b'auth_deny_client_rx 1', 'unexpected_auth_metric', 'deny'),
            (b'auth_restore_http_rx 65', 'unexpected_auth_metric', 'allow_restore'),
            (b'auth_restore_client_rx 73', 'unexpected_auth_metric', 'allow_restore'),
            (b'auth_deny_proxy_rx abc', 'invalid_auth_metric', 'deny'),
            (b'auth_before_outcome rejected', 'unexpected_value', 'allow_before'),
            (b'auth_before_rfc1929_status 1', 'unexpected_value', 'allow_before'),
            (b'auth_deny_outcome delivered', 'unexpected_value', 'deny'),
            (b'auth_deny_rfc1929_status 0', 'unexpected_value', 'deny'),
            (b'auth_deny_direct_blocked 0', 'unexpected_value', 'deny'),
            (b'auth_restore_outcome rejected', 'unexpected_value', 'allow_restore'),
            (b'routes_restored 0', 'unexpected_value', 'cleanup'),
            (b'dns_restored 0', 'unexpected_value', 'cleanup'),
            (b'direct_after reachable', 'unexpected_value', 'cleanup'),
        ):
            metric_name = bad_line.split()[0]
            mutated = b'\n'.join(
                PREFIX + bad_line if row.startswith(PREFIX + metric_name + b' ') else row
                for row in base.splitlines()
            ) + b'\n'
            self.assertEqual(self.rejected(mutated, expected_phase=expected_phase), expected_code)

    def test_guest_failure_reports_phase_and_sanitized_reason(self):
        self.assertEqual(
            self.rejected(
                capture(AUTH_CHECK[:7]) + PREFIX + b'fail baseline_routes\n',
                expected_phase='setup',
                expected_reason='baseline_routes',
            ),
            'guest_failure',
        )
        self.assertEqual(
            self.rejected(
                capture(AUTH_CHECK[:38]) + PREFIX + b'fail auth_deny_not_rejected\n',
                expected_phase='deny',
                expected_reason='auth_deny_not_rejected',
            ),
            'guest_failure',
        )
        self.assertEqual(
            self.rejected(
                capture(AUTH_CHECK[:38]) + PREFIX + b'fail PRIVATE_secret_reason\n',
                expected_phase='deny',
                expected_reason='unknown_guest_failure',
            ),
            'guest_failure',
        )

    def test_cross_mode_rejection_and_malformed_inputs(self):
        raw = capture(AUTH_CHECK)
        other = raw.replace(NONCE.encode(), b'0' * 32)
        for malformed in (
            raw + other, other + raw, raw + raw, raw[:-1], raw + PREFIX,
            raw.replace(b'PWBTEST/1', b'PWBTEST/2', 1),
            raw.replace(b'\n', b'\r'),
            raw.replace(b'\n', b'\r\r\n'),
        ):
            self.rejected(malformed)
        for bad_nonce in (None, '', NONCE.upper(), NONCE[:-1], 'z' * 32):
            self.assertEqual(self.rejected(raw, bad_nonce), 'invalid_nonce')

        for foreign in (
            PER_EXIT_RECORDS, LEGACY_RECORDS, CRASH, RECOVERY,
            UDP_CHECK, TRANSFER_CHECK, LIFECYCLE_CHECK,
        ):
            self.rejected(capture(foreign))
        for kwargs in (
            {},
            {'tun_legacy': True},
            {'firewall': True},
            {'recovery': True},
            {'udp_check': True},
            {'transfer_check': True},
            {'lifecycle_check': True},
            {'auth_check': True, 'lifecycle_check': True},
            {'auth_check': True, 'recovery': True},
            {'auth_check': 'true'},
        ):
            report = console.verify_console(raw, NONCE, **kwargs)
            self.assertIs(report['experiment_complete'], False)

    def test_cli_auth_check_status_and_redaction(self):
        path = self.root / 'PRIVATE.bin'

        def run(args, expected_rc):
            proc = subprocess.run(
                [sys.executable, '-B', str(SCRIPT), *args],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=10,
            )
            self.assertEqual(proc.stderr, b'')
            self.assertEqual(proc.returncode, expected_rc)
            self.assert_private(proc.stdout.decode())
            return json.loads(proc.stdout)

        run(['--auth-check', '--nonce', NONCE, str(path)], 2)
        run(['--auth-check', '--nonce', 'PRIVATE', str(path)], 2)
        run(['--auth-check', '--lifecycle-check', '--nonce', NONCE, str(path)], 2)

        path.write_bytes(capture(AUTH_CHECK))
        self.assertEqual(run(['--auth-check', '--nonce', NONCE, str(path)], 0), EXPECTED)
        self.assertEqual(run(['--nonce', NONCE, str(path)], 2)['experiment_complete'], False)

        changed = capture(AUTH_CHECK).replace(b'if_after_deny 107', b'if_after_deny 108')
        path.write_bytes(changed)
        self.assertEqual(run(['--auth-check', '--nonce', NONCE, str(path)], 1)['code'], 'changed')

        corrupted = capture(AUTH_CHECK).replace(b'routes_restored 1', b'routes_restored 0')
        path.write_bytes(corrupted)
        bad = run(['--auth-check', '--nonce', NONCE, str(path)], 2)
        self.assertEqual(bad['code'], 'unexpected_value')
        self.assertEqual(bad['failed_phase'], 'cleanup')
        self.assertIs(bad['vpn_setup_handoff']['can_enable_tunnel'], False)


class AuthCheckPrepareTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_auth_check_files_fixed_credentials_and_mutually_exclusive_modes(self):
        token = 'a' * 32
        files = prepare.auth_check_files(token)
        self.assertEqual(
            set(files),
            {
                'config.json', 'provider-auth-allow.json', 'provider-auth-deny.json',
                'auth-allow', 'auth-deny', 'marker-before', 'marker-restore', 'auth-check-lab',
            },
        )
        cfg = json.loads(files['config.json'])
        self.assertFalse(cfg['allow-lan'])
        self.assertEqual(cfg['bind-address'], '127.0.0.1')
        self.assertEqual(cfg['external-controller'], '127.0.0.1:0')
        self.assertFalse(cfg['dns']['enable'])
        self.assertEqual(cfg['tun']['device'], 'pwbtest0')
        self.assertEqual(cfg['tun']['dns-hijack'], [])
        self.assertEqual(cfg['tun']['route-address'], ['192.0.2.1/32', '2001:db8::1/128'])
        self.assertEqual(cfg['rules'][-1], 'MATCH,REJECT')

        allow_p = json.loads(files['provider-auth-allow.json'])['proxies'][0]
        deny_p = json.loads(files['provider-auth-deny.json'])['proxies'][0]
        self.assertEqual(allow_p['type'], 'socks5')
        self.assertEqual(deny_p['type'], 'socks5')
        self.assertEqual(allow_p['server'], '127.0.0.1')
        self.assertEqual(deny_p['server'], '127.0.0.1')
        self.assertEqual(allow_p['port'], prepare.AUTH_STUB_PORT)
        self.assertEqual(deny_p['port'], prepare.AUTH_STUB_PORT)
        self.assertEqual(allow_p['username'], prepare.AUTH_FIXTURE_USERNAME)
        self.assertEqual(deny_p['username'], prepare.AUTH_FIXTURE_USERNAME)
        self.assertEqual(allow_p['password'], prepare.AUTH_FIXTURE_ALLOW_PASSWORD)
        self.assertEqual(deny_p['password'], prepare.AUTH_FIXTURE_DENY_PASSWORD)
        self.assertFalse(allow_p['udp'])
        self.assertFalse(deny_p['udp'])

        allow_frame = bytes.fromhex(files['auth-allow'].decode('ascii'))
        deny_frame = bytes.fromhex(files['auth-deny'].decode('ascii'))
        self.assertEqual(len(allow_frame), 42)
        self.assertEqual(len(deny_frame), 42)
        self.assertNotEqual(allow_frame, deny_frame)
        self.assertEqual(files['marker-before'], prepare.AUTH_MARKER_BEFORE)
        self.assertEqual(files['marker-restore'], prepare.AUTH_MARKER_RESTORE)
        self.assertNotEqual(files['marker-before'], files['marker-restore'])
        self.assertEqual(len(files['marker-before']), 16)
        self.assertEqual(len(files['marker-restore']), 16)

        with self.assertRaisesRegex(ValueError, 'invalid_lab_credentials'):
            prepare.auth_check_files('bad')
        for bad_kwargs in (
            {'firewall': self.root, 'auth_check': True},
            {'recovery': self.root, 'auth_check': True},
            {'udp_check': True, 'auth_check': True},
            {'transfer_check': True, 'auth_check': True},
            {'lifecycle_check': True, 'auth_check': True},
        ):
            with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
                prepare.prepare(self.root, self.root / 'core.gz', self.root, **bad_kwargs)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, auth_check='yes')

    def test_prepare_auth_check_overlay_and_no_password_generation(self):
        boot = self.root / 'boot'
        boot.mkdir()
        image = b'synthetic-arm64-kernel-image'
        gz_image = gzip.compress(image)
        vmlinuz = b'\x00' * 8 + struct.pack('<II', 16, len(gz_image)) + gz_image
        buf = io.BytesIO()
        with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as gzf:
            gzf.write(b'070701' + b'0' * 104 + b'TRAILER!!!\0\0')
        base_gz = buf.getvalue()
        modloop = b'synthetic-modloop'
        core_raw = b'synthetic-core-binary'
        core_gz = gzip.compress(core_raw)
        archive = self.root / 'core.gz'
        archive.write_bytes(core_gz)

        pins = {
            'vmlinuz-virt': hashlib.sha256(vmlinuz).hexdigest(),
            'initramfs-virt': hashlib.sha256(base_gz).hexdigest(),
            'modloop-virt': hashlib.sha256(modloop).hexdigest(),
            'Image': hashlib.sha256(image).hexdigest(),
        }
        for name, raw in (('vmlinuz-virt', vmlinuz), ('initramfs-virt', base_gz), ('modloop-virt', modloop)):
            (boot / name).write_bytes(raw)

        core_manifest = json.dumps({
            'targets': {
                'linux-arm64': {
                    'archive_sha256': hashlib.sha256(core_gz).hexdigest(),
                    'archive_size': len(core_gz),
                    'sha256': hashlib.sha256(core_raw).hexdigest(),
                    'size': len(core_raw),
                }
            }
        })

        captured = {}
        real_build = prepare.build
        token_calls = []

        def spy_build(base, files, executable=()):
            captured['files'] = set(files)
            captured['executable'] = set(executable)
            return real_build(base, files, executable=executable)

        def fake_token_hex(nbytes=32):
            token_calls.append(nbytes)
            return f'{len(token_calls):02x}' * nbytes

        with patch.object(prepare, 'PINS', pins), \
             patch.object(prepare, 'build', side_effect=spy_build), \
             patch.object(prepare.secrets, 'token_hex', side_effect=fake_token_hex), \
             patch.object(prepare, '_cross_build_static_aarch64', side_effect=AssertionError('no compiler')), \
             patch.object(Path, 'read_text', return_value=core_manifest):
            out = io.StringIO()
            with patch.object(sys, 'stdout', out):
                rc = prepare.main([
                    '--boot', str(boot), '--archive', str(archive), '--parent', str(self.root),
                    '--auth-check',
                ])
            self.assertEqual(rc, 0)
            folder = Path(out.getvalue().strip())

        # Only nonce and controller token use secrets.token_hex; fixture passwords stay fixed.
        self.assertEqual(token_calls, [16, 16])
        self.assertTrue((folder / 'Image').is_file())
        self.assertTrue((folder / 'tests.cpio.gz').is_file())
        self.assertTrue((folder / 'nonce').is_file())
        self.assertEqual(captured['executable'], {'init', 'run/pwb/core'})
        for name in (
            'run/pwb/auth-check-lab', 'run/pwb/provider-auth-allow.json',
            'run/pwb/provider-auth-deny.json', 'run/pwb/auth-allow', 'run/pwb/auth-deny',
            'run/pwb/marker-before', 'run/pwb/marker-restore',
        ):
            self.assertIn(name, captured['files'])
        blob = (folder / 'tests.cpio.gz').read_bytes()
        padded_len = len(base_gz) + (-len(base_gz) % 4)
        overlay = gzip.decompress(blob[padded_len:])
        self.assertIn(b'run/pwb/auth-check-lab', overlay)

        parser = prepare._parser()
        parsed = parser.parse_args([
            '--boot', str(boot), '--archive', str(archive), '--parent', str(self.root),
            '--auth-check',
        ])
        self.assertTrue(parsed.auth_check)
        with patch.object(sys, 'stderr', io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args([
                '--boot', str(boot), '--archive', str(archive), '--parent', str(self.root),
                '--auth-check', '--lifecycle-check',
            ])


@unittest.skipUnless(os.name == 'posix', 'guest shell helpers require a POSIX shell')
class AuthCheckGuestScriptTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.init_src = SCRIPT.with_name('guest-init').read_text(encoding='ascii')
        self.lab_src = SCRIPT.with_name('auth-check-lab').read_text(encoding='ascii')
        self.files = prepare.auth_check_files('a' * 32)
        for name in ('auth-allow', 'auth-deny', 'marker-before', 'marker-restore'):
            (self.root / name).write_bytes(self.files[name])
        self.connect = bytes.fromhex('05 01 00 01 c0 00 02 01 00 50')

    def _auth_frame(self, kind):
        key = 'provider-auth-allow.json' if kind == 'allow' else 'provider-auth-deny.json'
        entry, = json.loads(self.files[key])['proxies']
        user, password = entry['username'].encode('ascii'), entry['password'].encode('ascii')
        return bytes([1, len(user)]) + user + bytes([len(password)]) + password

    def _socks_fragment(self):
        read_hex_fn = self.init_src[self.init_src.index('read_hex() {'):self.init_src.index('socks_exchange() {')]
        exchange_fn = self.lab_src[self.lab_src.index('auth_socks_exchange() {'):self.lab_src.index('auth_socks_serve() {')]
        fragment = read_hex_fn + '\n' + exchange_fn
        self.assertNotIn('nc ', fragment)
        self.assertNotIn('/run/', fragment)
        return fragment

    def _run_exchange(self, stage, wire, expected_rc, meter_name=''):
        cmd = self._socks_fragment() + f'\nauth_socks_exchange {stage} {meter_name}\n'
        proc = subprocess.run(
            ['/bin/sh', '-c', cmd],
            cwd=self.root, input=wire, capture_output=True, timeout=SHELL_FIXTURE_TIMEOUT,
            env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'},
        )
        self.assertEqual(proc.returncode, expected_rc)
        self.assertEqual(proc.stderr, b'')
        return proc.stdout

    def test_shell_syntax_and_guest_init_hooks(self):
        for name in ('guest-init', 'auth-check-lab'):
            proc = subprocess.run(
                ['/bin/sh', '-n', str(SCRIPT.with_name(name))],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertEqual(proc.returncode, 0, name)
            self.assertEqual(proc.stdout + proc.stderr, b'', name)

        lc_prep = self.init_src.index('elif [ -f ./lifecycle-lab ]; then')
        auth_prep = self.init_src.index('elif [ -f ./auth-check-lab ]; then')
        auth_exec = self.init_src.index('if [ "$auth_check_lab" = 1 ]; then\n    auth_run')
        first_member = self.init_src.index('check_member a b || fail first')
        self.assertLess(lc_prep, auth_prep)
        self.assertLess(auth_exec, first_member)
        self.assertIn('elif [ "$auth_check_lab" = 1 ]; then\n        auth_teardown', self.init_src)

    def test_auth_socks_exchange_allow_deny_restore_and_negative_controls(self):
        allow_reply = bytes.fromhex('05 02 01 00 05 00 00 01 7f 00 00 01 4d af')
        allow_frame = self._auth_frame('allow')
        deny_frame = self._auth_frame('deny')

        for stage, marker_bytes, expected_http_rx in (
            ('before', prepare.AUTH_MARKER_BEFORE, 65),
            ('restore', prepare.AUTH_MARKER_RESTORE, 66),
        ):
            req = (
                f'GET /auth-{stage} HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n'
            ).encode('ascii')
            expected_http = (
                b'HTTP/1.1 200 OK\r\nContent-Length: 16\r\nConnection: close\r\n\r\n' + marker_bytes
            )
            for hello, expected_proxy_rx in (('050102', 55), ('05020002', 56), ('05020200', 56)):
                wire = bytes.fromhex(hello) + allow_frame + self.connect + req
                out = self._run_exchange(stage, wire, 0, f'meter-{stage}')
                self.assertEqual(out, allow_reply + expected_http)
                self.assertEqual(
                    (self.root / f'meter-{stage}').read_text().strip(),
                    f'{expected_proxy_rx} 14 {expected_http_rx} 74 16',
                )

        # Deny stage with deny fixture returns status 13, \x05\x02\x01\x01, zero HTTP bytes.
        req_deny = b'GET /auth-deny HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n'
        deny_out = self._run_exchange('deny', bytes.fromhex('050102') + deny_frame + self.connect + req_deny, 13, 'meter-deny')
        self.assertEqual(deny_out, bytes.fromhex('05 02 01 01'))
        self.assertEqual((self.root / 'meter-deny').read_text().strip(), '45 4 0 0 0')

        # Even if allow credentials appear during deny stage, responder refuses (18).
        self.assertEqual(
            self._run_exchange('deny', bytes.fromhex('050102') + allow_frame, 18),
            bytes.fromhex('05 02 01 01'),
        )

        # Mutated/truncated credentials return 14 with failure reply.
        for bad_frame in (
            allow_frame.replace(b'fixture', b'invalid'),
            allow_frame[:-1],
            allow_frame[:-1] + b'9',
        ):
            self.assertEqual(
                self._run_exchange('before', bytes.fromhex('050102') + bad_frame, 14),
                bytes.fromhex('05 02 01 01'),
            )

        # Unsupported greeting returns 11.
        self.assertEqual(self._run_exchange('before', bytes.fromhex('050100'), 11), bytes.fromhex('05 ff'))

        # Wrong CONNECT target/cmd/port returns 15 without HTTP marker.
        prefix = bytes.fromhex('050102') + allow_frame
        req_before = b'GET /auth-before HTTP/1.1\r\nHost: 192.0.2.1\r\nConnection: close\r\n\r\n'
        for index, value in ((1, 3), (3, 4), (7, 2), (9, 53)):
            cmd = bytearray(self.connect)
            cmd[index] = value
            self.assertEqual(self._run_exchange('before', prefix + cmd + req_before, 15), bytes.fromhex('05 02 01 00'))

        # Wrong HTTP request path returns 16 without 200 OK.
        self.assertNotIn(
            b'200 OK',
            self._run_exchange('before', prefix + self.connect + req_before.replace(b'/auth-before', b'/auth-wrong'), 16),
        )

    def test_auth_network_proc_fd_and_dns_parsers(self):
        fn_target = self.lab_src[self.lab_src.index('auth_no_direct_target() {'):self.lab_src.index('auth_no_listeners() {')]
        fn_none = self.lab_src[self.lab_src.index('auth_no_listeners() {'):self.lab_src.index('auth_stub_listening() {')]
        fn_procs = self.lab_src[self.lab_src.index('auth_no_leftover_procs() {'):self.lab_src.index('auth_check_fds() {')]
        fn_fds = self.lab_src[self.lab_src.index('auth_check_fds() {'):self.lab_src.index('auth_snapshot_routes() {')]
        fn_dns = self.lab_src[self.lab_src.index('auth_snapshot_dns() {'):self.lab_src.index('auth_direct_unreachable() {')]

        fn_target = fn_target.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6').replace('ip addr show', 'cat ./addrs')
        fn_none = fn_none.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6').replace('/proc/net/udp /proc/net/udp6', './udp ./udp6')
        fn_procs = fn_procs.replace('/proc/[0-9]*', 'fake_proc/[0-9]*')
        fn_fds = fn_fds.replace('/proc/1/fd/*', 'fake_fd/*').replace('/proc/1/fd', 'fake_fd')
        for name in ('resolv.conf', 'hosts', 'nsswitch.conf'):
            fn_dns = fn_dns.replace('/etc/' + name, 'fake_etc/' + name)
        self.assertNotIn('/proc/', fn_target + fn_none + fn_procs + fn_fds)
        self.assertNotIn('/etc/', fn_dns)

        hdr = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
        lo_listen = '  0: 0100007F:4DAF 00000000:0000 0A 0 0 0 0 0 100 1\n'
        lo_est = '  0: 0100007F:4DAF 0100007F:9999 01 0 0 0 0 0 100 1\n'
        target_sock = '  0: 010200C0:0050 00000000:0000 0A 0 0 0 0 0 101 1\n'

        for addrs, tcp4, tcp6, ok in (
            ('inet 127.0.0.1/8\n', hdr, hdr, True),
            ('inet 127.0.0.1/8\n', hdr + lo_listen, hdr, True),
            ('inet 192.0.2.1/32\n', hdr, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + target_sock, hdr, False),
        ):
            (self.root / 'addrs').write_text(addrs)
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(tcp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_target + '\nauth_no_direct_target\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertEqual(proc.returncode == 0, ok)

        for tcp4, tcp6, udp4, udp6, ok in (
            (hdr, hdr, hdr, hdr, True),
            (hdr + lo_est, hdr, hdr, hdr, True),
            (hdr + lo_listen, hdr, hdr, hdr, False),
        ):
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(tcp6)
            (self.root / 'udp').write_text(udp4)
            (self.root / 'udp6').write_text(udp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_none + '\nauth_no_listeners\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertEqual(proc.returncode == 0, ok)

        proc_dir = self.root / 'fake_proc'
        for pid, status in (('1', 'Name:\tinit\nPPid:\t0\n'), ('12', 'Name:\tkworker\nPPid:\t2\nKthread:\t1\n')):
            p = proc_dir / pid
            p.mkdir(parents=True)
            (p / 'status').write_text(status)
        self.assertEqual(
            subprocess.run(['/bin/sh', '-c', fn_procs + '\nauth_no_leftover_procs\n'],
                           cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT).returncode,
            0,
        )
        p99 = proc_dir / '99'
        p99.mkdir(parents=True)
        (p99 / 'status').write_text('Name:\tcore\nPPid:\t1\n')
        self.assertNotEqual(
            subprocess.run(['/bin/sh', '-c', fn_procs + '\nauth_no_leftover_procs\n'],
                           cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT).returncode,
            0,
        )

        fd_dir = self.root / 'fake_fd'
        fd_dir.mkdir()
        for name, target in (('0', '/dev/console'), ('1', '/dev/console'), ('2', '/dev/console')):
            (fd_dir / name).symlink_to(target)
        ok_fd = subprocess.run(
            ['/bin/sh', '-c', fn_fds + '\nauth_check_fds && echo "$auth_fd_count"\n'],
            cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
        )
        self.assertEqual(ok_fd.returncode, 0)
        self.assertEqual(ok_fd.stdout, b'3\n')
        (fd_dir / '3').symlink_to('/run/pwb/auth-fifo-deny')
        self.assertNotEqual(
            subprocess.run(['/bin/sh', '-c', fn_fds + '\nauth_check_fds\n'],
                           cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT).returncode,
            0,
        )

        etc = self.root / 'fake_etc'
        etc.mkdir()
        (etc / 'resolv.conf').write_text('nameserver 192.0.2.53\n')
        subprocess.run(['/bin/sh', '-c', fn_dns + '\nauth_snapshot_dns dns1\n'],
                       cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT, check=True)
        (etc / 'resolv.conf').write_text('nameserver 198.51.100.1\n')
        subprocess.run(['/bin/sh', '-c', fn_dns + '\nauth_snapshot_dns dns2\n'],
                       cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT, check=True)
        self.assertNotEqual((self.root / 'dns1').read_bytes(), (self.root / 'dns2').read_bytes())
