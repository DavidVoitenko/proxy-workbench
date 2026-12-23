"""Synthetic guest TUN repeated start/stop lifecycle receipts, preparation, and shell helper checks."""
import base64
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
from tests.project.test_vm_console import SHELL_FIXTURE_TIMEOUT
from tests.project.test_vm_console import NONCE, PREFIX, RECORDS as LEGACY_RECORDS, SCRIPT, capture, console
from tests.project.test_vm_firewall import CRASH, LEGACY as FIREWALL_LEGACY, TCP_LEGACY
from tests.project.test_vm_per_exit import PER_EXIT_RECORDS
from tests.project.test_vm_recovery import RECOVERY
from tests.project.test_vm_transfer_check import TRANSFER_CHECK
from tests.project.test_vm_udp_check import UDP_CHECK

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


def _cycle_records(cycle, pid, ifindex, rx_start, tx_start, rx_end, tx_end, proxy_rx=142):
    c = str(cycle).encode('ascii')
    return (
        b'cycle_' + c + b'_pid ' + str(pid).encode('ascii'),
        b'cycle_' + c + b'_if ' + str(ifindex).encode('ascii'),
        b'controller_cycle_' + c + b'_start verified',
        b'cycle_' + c + b'_route_tun 1',
        b'cycle_' + c + b'_no_direct_listener 1',
        b'rx_cycle_' + c + b'_start ' + str(rx_start).encode('ascii'),
        b'tx_cycle_' + c + b'_start ' + str(tx_start).encode('ascii'),
        b'rx_cycle_' + c + b'_end ' + str(rx_end).encode('ascii'),
        b'tx_cycle_' + c + b'_end ' + str(tx_end).encode('ascii'),
        b'cycle_' + c + b'_marker matched',
        b'cycle_' + c + b'_proxy_rx ' + str(proxy_rx).encode('ascii'),
        b'cycle_' + c + b'_proxy_tx 39',
        b'cycle_' + c + b'_http_rx 61',
        b'cycle_' + c + b'_http_tx 74',
        b'cycle_' + c + b'_http_body_tx 16',
        b'cycle_' + c + b'_client_rx 74',
        b'cycle_' + c + b'_pid_after ' + str(pid).encode('ascii'),
        b'cycle_' + c + b'_if_after ' + str(ifindex).encode('ascii'),
        b'controller_cycle_' + c + b'_after verified',
        b'cycle_' + c + b'_core_exit clean',
        b'cycle_' + c + b'_tun_removed 1',
        b'cycle_' + c + b'_procs_after clean',
        b'cycle_' + c + b'_listeners_after none',
        b'cycle_' + c + b'_routes_restored 1',
        b'cycle_' + c + b'_dns_restored 1',
        b'cycle_' + c + b'_fds_after 4',
        b'cycle_' + c + b'_direct_after unreachable',
    )


LIFECYCLE_CHECK = (
    b'arch aarch64',
    b'kernel 6.12.31-PRIVATE-virt',
    b'offline 1',
    b'tun_dev 1',
    b'experiment tun_lifecycle_check',
    b'baseline_routes captured',
    b'baseline_dns captured',
    b'baseline_fds 4',
    b'baseline_listeners none',
    b'baseline_procs clean',
    b'baseline_direct unreachable',
    *_cycle_records(1, 43701, 107, 0, 0, 400, 300, proxy_rx=142),
    *_cycle_records(2, 43702, 108, 10, 20, 460, 350, proxy_rx=143),
    *_cycle_records(3, 43703, 109, 25, 35, 525, 415, proxy_rx=144),
    b'cycles_completed 3',
    b'cleanup 1',
    b'done 1',
)


def _expected_cycle(cycle, tun_rx, tun_tx, proxy_rx):
    return {
        'cycle': cycle,
        'controller_verified': True,
        'marker_matched': True,
        'core_exit': 'clean',
        'tun_removed': True,
        'routes_restored': True,
        'dns_restored': True,
        'fd_count_stable': True,
        'no_leftover_processes': True,
        'no_leftover_listeners': True,
        'direct_delivery_after': 'unreachable',
        'http_request_bytes': 61,
        'http_response_bytes': 74,
        'http_response_body_bytes': 16,
        'proxy_overhead_rx_bytes': proxy_rx,
        'proxy_overhead_tx_bytes': 39,
        'tun_rx_bytes': tun_rx,
        'tun_tx_bytes': tun_tx,
        'tun_overhead_rx_bytes': tun_rx - 74,
        'tun_overhead_tx_bytes': tun_tx - 61,
    }


EXPECTED = {
    'schema': 'proxy-workbench.vm-lifecycle-report',
    'schema_version': 1,
    'code': 'lifecycle_check_verified',
    'experiment_complete': True,
    'lifecycle_check_verified': True,
    'scope': 'disposable_offline_guest_lab_not_host_vpn',
    'measurement_basis': 'synthetic_guest_lifecycle_not_vpn_billing',
    'cycles_completed': 3,
    'minimum_cycles_required': 3,
    'process_recreated_each_cycle': True,
    'tun_recreated_each_cycle': True,
    'routes_restored_each_cycle': True,
    'dns_restored_each_cycle': True,
    'fd_count_stable_each_cycle': True,
    'no_leftover_processes_each_cycle': True,
    'no_leftover_listeners_each_cycle': True,
    'guest_controller_verified': True,
    'cleanup_confirmed': True,
    'guest_tun_rx_bytes': 1350,
    'guest_tun_tx_bytes': 1010,
    'cycles': [
        _expected_cycle(1, 400, 300, 142),
        _expected_cycle(2, 450, 330, 143),
        _expected_cycle(3, 500, 380, 144),
    ],
    'totals': {
        'payload_rx_bytes': 48,
        'http_rx_bytes': 222,
        'http_tx_bytes': 183,
        'proxy_overhead_rx_bytes': 429,
        'proxy_overhead_tx_bytes': 117,
        'tun_rx_bytes': 1350,
        'tun_tx_bytes': 1010,
    },
    'vpn_setup_handoff': {
        'report_kind': 'guest_tun_lifecycle_evidence',
        'can_enable_tunnel': False,
        'protection_confirmed': False,
        'opens_system_install': False,
        'contains_executable_parameters': False,
        'contains_personal_data': False,
        'isolated_guest_without_nic': True,
        'cycles_verified': 3,
        'minimum_cycles_required': 3,
    },
}


class LifecycleConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def assert_private(self, output):
        for marker in (
            'PRIVATE', NONCE, '43701', '43702', '43703', '107', '108', '109',
            '6.12.31', 'PWBTEST', 'aarch64', '192.0.2.1', '19886', '2001:db8',
            'pwbtest0', '/run/pwb', 'marker-',
        ):
            self.assertNotIn(marker, output)

    def rejected(self, raw, nonce=NONCE, *, expected_phase=None, expected_reason=None):
        report = console.verify_console(raw, nonce, lifecycle_check=True)
        self.assertEqual(report['schema'], 'proxy-workbench.vm-lifecycle-report')
        self.assertEqual(report['schema_version'], 1)
        self.assertIs(report['experiment_complete'], False)
        self.assertIs(report['lifecycle_check_verified'], False)
        self.assertEqual(report['scope'], 'disposable_offline_guest_lab_not_host_vpn')
        self.assertEqual(
            report['vpn_setup_handoff'],
            {
                'report_kind': 'guest_tun_lifecycle_evidence',
                'can_enable_tunnel': False,
                'protection_confirmed': False,
                'opens_system_install': False,
                'contains_executable_parameters': False,
                'contains_personal_data': False,
                'isolated_guest_without_nic': True,
                'cycles_verified': 0,
                'minimum_cycles_required': 3,
            },
        )
        self.assertEqual(
            set(report),
            {
                'schema', 'schema_version', 'code', 'experiment_complete',
                'lifecycle_check_verified', 'scope', 'failed_phase', 'failure_reason',
                'vpn_setup_handoff',
            },
        )
        if expected_phase is not None:
            self.assertEqual(report['failed_phase'], expected_phase)
        if expected_reason is not None:
            self.assertEqual(report['failure_reason'], expected_reason)
        self.assert_private(json.dumps(report))
        return report['code']

    def test_valid_lifecycle_report_noise_line_endings_and_handoff_invariants(self):
        noise = b'\xff\x00 PRIVATE boot noise\r\n'
        raw = noise + capture(LIFECYCLE_CHECK[:14]) + noise + capture(LIFECYCLE_CHECK[14:], b'\r\n') + noise
        report = console.verify_console(raw, NONCE, lifecycle_check=True)
        self.assertEqual(report, EXPECTED)
        self.assertIs(report['vpn_setup_handoff']['can_enable_tunnel'], False)
        self.assertIs(report['vpn_setup_handoff']['protection_confirmed'], False)
        self.assertIs(report['vpn_setup_handoff']['opens_system_install'], False)
        self.assertIs(report['vpn_setup_handoff']['contains_executable_parameters'], False)
        self.assertIs(report['vpn_setup_handoff']['contains_personal_data'], False)
        self.assert_private(json.dumps(report))

    def test_high_u64_counters_preserve_exact_per_cycle_deltas(self):
        maximum = (1 << 64) - 1
        base_rx = maximum - 600
        base_tx = maximum - 500
        records = list(LIFECYCLE_CHECK)
        for idx, row in enumerate(records):
            if row == b'rx_cycle_2_start 10':
                records[idx] = b'rx_cycle_2_start ' + str(base_rx).encode('ascii')
            elif row == b'tx_cycle_2_start 20':
                records[idx] = b'tx_cycle_2_start ' + str(base_tx).encode('ascii')
            elif row == b'rx_cycle_2_end 460':
                records[idx] = b'rx_cycle_2_end ' + str(base_rx + 450).encode('ascii')
            elif row == b'tx_cycle_2_end 350':
                records[idx] = b'tx_cycle_2_end ' + str(base_tx + 330).encode('ascii')
        self.assertEqual(console.verify_console(capture(records), NONCE, lifecycle_check=True), EXPECTED)

    def test_every_metric_required_exactly_once_and_in_order(self):
        for index in range(len(LIFECYCLE_CHECK)):
            with self.subTest(index=index):
                self.rejected(capture(LIFECYCLE_CHECK[:index]))
                self.rejected(capture(LIFECYCLE_CHECK[:index] + LIFECYCLE_CHECK[index + 1:]))
                self.rejected(capture(LIFECYCLE_CHECK[:index + 1] + LIFECYCLE_CHECK[index:]))
                if index:
                    swapped = list(LIFECYCLE_CHECK)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.rejected(capture(swapped))

    def test_reused_or_unstable_pid_and_ifindex_rejected(self):
        cases = (
            (b'cycle_2_pid 43702', b'cycle_2_pid 43701', b'cycle_2_pid_after 43702', b'cycle_2_pid_after 43701',
             'process_not_recreated', 'cycle_2'),
            (b'cycle_3_pid 43703', b'cycle_3_pid 43701', b'cycle_3_pid_after 43703', b'cycle_3_pid_after 43701',
             'process_not_recreated', 'cycle_3'),
            (b'cycle_2_if 108', b'cycle_2_if 107', b'cycle_2_if_after 108', b'cycle_2_if_after 107',
             'tun_not_recreated', 'cycle_2'),
            (b'cycle_3_if 109', b'cycle_3_if 108', b'cycle_3_if_after 109', b'cycle_3_if_after 108',
             'tun_not_recreated', 'cycle_3'),
            (b'cycle_1_pid_after 43701', b'cycle_1_pid_after 43799', None, None,
             'cycle_process_unstable', 'cycle_1'),
            (b'cycle_2_if_after 108', b'cycle_2_if_after 208', None, None,
             'cycle_tun_unstable', 'cycle_2'),
        )
        for old1, new1, old2, new2, expected_code, expected_phase in cases:
            with self.subTest(expected_code=expected_code, expected_phase=expected_phase):
                raw = capture(LIFECYCLE_CHECK).replace(old1, new1, 1)
                if old2 is not None:
                    raw = raw.replace(old2, new2, 1)
                self.assertEqual(
                    self.rejected(raw, expected_phase=expected_phase, expected_reason=expected_code),
                    expected_code,
                )

    def test_fd_leak_and_invalid_fd_count_rejected(self):
        for cycle, target, replacement in (
            ('cycle_1', b'cycle_1_fds_after 4', b'cycle_1_fds_after 5'),
            ('cycle_2', b'cycle_2_fds_after 4', b'cycle_2_fds_after 3'),
            ('cycle_3', b'cycle_3_fds_after 4', b'cycle_3_fds_after 6'),
        ):
            raw = capture(LIFECYCLE_CHECK).replace(target, replacement, 1)
            self.assertEqual(
                self.rejected(raw, expected_phase=cycle, expected_reason='fd_count_changed'),
                'fd_count_changed',
            )
        for target, bad, phase in (
            (b'baseline_fds 4', b'baseline_fds 0', 'setup'),
            (b'baseline_fds 4', b'baseline_fds 1025', 'setup'),
            (b'cycle_2_fds_after 4', b'cycle_2_fds_after 01', 'cycle_2'),
            (b'cycle_3_fds_after 4', b'cycle_3_fds_after PRIVATE', 'cycle_3'),
        ):
            raw = capture(LIFECYCLE_CHECK).replace(target, bad, 1)
            self.assertEqual(self.rejected(raw, expected_phase=phase), 'invalid_fd_count')

    def test_counter_corruption_and_tun_framing_violations_rejected(self):
        base = capture(LIFECYCLE_CHECK)
        self.assertEqual(
            self.rejected(base.replace(b'rx_cycle_2_end 460', b'rx_cycle_2_end 9'), expected_phase='cycle_2'),
            'counter_decreased',
        )
        self.assertEqual(
            self.rejected(base.replace(b'tx_cycle_3_end 415', b'tx_cycle_3_end 35'), expected_phase='cycle_3'),
            'counter_stalled',
        )
        self.assertEqual(
            self.rejected(base.replace(b'rx_cycle_1_end 400', b'rx_cycle_1_end 18446744073709551616'),
                          expected_phase='cycle_1'),
            'invalid_counter',
        )
        # 74 + 40 = 114 minimum rx; 113 must fail. 61 + 40 = 101 minimum tx; 100 must fail.
        self.assertEqual(
            self.rejected(base.replace(b'rx_cycle_1_end 400', b'rx_cycle_1_end 113'), expected_phase='cycle_1'),
            'tun_below_http_exchange',
        )
        self.assertEqual(
            self.rejected(base.replace(b'tx_cycle_2_end 350', b'tx_cycle_2_end 120'), expected_phase='cycle_2'),
            'tun_below_http_exchange',
        )
        # Boundary exact minimum (114 rx, 101 tx) passes.
        boundary = (
            base.replace(b'rx_cycle_1_end 400', b'rx_cycle_1_end 114')
                .replace(b'tx_cycle_1_end 300', b'tx_cycle_1_end 101')
        )
        self.assertTrue(console.verify_console(boundary, NONCE, lifecycle_check=True)['lifecycle_check_verified'])

    def test_corrupted_lifecycle_metrics_and_state_values_rejected(self):
        base = capture(LIFECYCLE_CHECK)
        for bad_line, expected_code, expected_phase in (
            (b'cycle_1_proxy_rx 117', 'unexpected_lifecycle_metric', 'cycle_1'),
            (b'cycle_2_proxy_rx 4097', 'unexpected_lifecycle_metric', 'cycle_2'),
            (b'cycle_1_proxy_tx 40', 'unexpected_lifecycle_metric', 'cycle_1'),
            (b'cycle_2_http_rx 60', 'unexpected_lifecycle_metric', 'cycle_2'),
            (b'cycle_3_http_tx 75', 'unexpected_lifecycle_metric', 'cycle_3'),
            (b'cycle_1_http_body_tx 1', 'unexpected_lifecycle_metric', 'cycle_1'),
            (b'cycle_3_client_rx 73', 'unexpected_lifecycle_metric', 'cycle_3'),
            (b'cycle_2_proxy_rx abc', 'invalid_lifecycle_metric', 'cycle_2'),
            (b'baseline_routes skipped', 'unexpected_value', 'setup'),
            (b'baseline_dns altered', 'unexpected_value', 'setup'),
            (b'cycle_1_marker mismatch', 'unexpected_value', 'cycle_1'),
            (b'cycle_2_routes_restored 0', 'unexpected_value', 'cycle_2'),
            (b'cycle_3_dns_restored 0', 'unexpected_value', 'cycle_3'),
            (b'cycle_1_procs_after dirty', 'unexpected_value', 'cycle_1'),
            (b'cycle_2_listeners_after open', 'unexpected_value', 'cycle_2'),
            (b'cycles_completed 2', 'unexpected_value', 'cleanup'),
        ):
            metric_name = bad_line.split()[0]
            mutated = b'\n'.join(
                PREFIX + bad_line if row.startswith(PREFIX + metric_name + b' ') else row
                for row in base.splitlines()
            ) + b'\n'
            self.assertEqual(self.rejected(mutated, expected_phase=expected_phase), expected_code)

    def test_guest_failure_reports_phase_and_sanitized_reason(self):
        base = capture(LIFECYCLE_CHECK[:7])
        report = self.rejected(
            base + PREFIX + b'fail baseline_routes\n',
            expected_phase='setup',
            expected_reason='baseline_routes',
        )
        self.assertEqual(report, 'guest_failure')

        prefix_cycle2 = capture(LIFECYCLE_CHECK[:11 + 27 + 5])
        self.assertEqual(
            self.rejected(
                prefix_cycle2 + PREFIX + b'fail cycle_2_route_drift\n',
                expected_phase='cycle_2',
                expected_reason='cycle_2_route_drift',
            ),
            'guest_failure',
        )
        self.assertEqual(
            self.rejected(
                prefix_cycle2 + PREFIX + b'fail PRIVATE_secret_reason\n',
                expected_phase='cycle_2',
                expected_reason='unknown_guest_failure',
            ),
            'guest_failure',
        )

    def test_cross_mode_rejection_and_malformed_inputs(self):
        raw = capture(LIFECYCLE_CHECK)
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

        for foreign in (PER_EXIT_RECORDS, LEGACY_RECORDS, CRASH, RECOVERY, UDP_CHECK, TRANSFER_CHECK):
            self.rejected(capture(foreign))
        for kwargs in (
            {},
            {'tun_legacy': True},
            {'firewall': True},
            {'recovery': True},
            {'udp_check': True},
            {'transfer_check': True},
            {'lifecycle_check': True, 'recovery': True},
            {'lifecycle_check': True, 'transfer_check': True},
            {'lifecycle_check': 'true'},
        ):
            report = console.verify_console(raw, NONCE, **kwargs)
            self.assertIs(report['experiment_complete'], False)

    def test_cli_lifecycle_check_status_and_redaction(self):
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

        run(['--lifecycle-check', '--nonce', NONCE, str(path)], 2)
        run(['--lifecycle-check', '--nonce', 'PRIVATE', str(path)], 2)
        run(['--lifecycle-check', '--firewall', '--nonce', NONCE, str(path)], 2)

        path.write_bytes(capture(LIFECYCLE_CHECK))
        self.assertEqual(run(['--lifecycle-check', '--nonce', NONCE, str(path)], 0), EXPECTED)
        self.assertEqual(run(['--nonce', NONCE, str(path)], 2)['experiment_complete'], False)

        corrupted = capture(LIFECYCLE_CHECK).replace(b'cycle_2_fds_after 4', b'cycle_2_fds_after 5')
        path.write_bytes(corrupted)
        bad = run(['--lifecycle-check', '--nonce', NONCE, str(path)], 2)
        self.assertEqual(bad['code'], 'fd_count_changed')
        self.assertEqual(bad['failed_phase'], 'cycle_2')
        self.assertIs(bad['vpn_setup_handoff']['can_enable_tunnel'], False)


class LifecyclePrepareTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_lifecycle_check_files_and_mutually_exclusive_modes(self):
        token = 'a' * 32
        password = 'b' * 32
        files = prepare.lifecycle_check_files(token, password)
        self.assertEqual(
            set(files),
            {'config.json', 'provider-lifecycle.json', 'basic', 'lifecycle-lab',
             'marker-1', 'marker-2', 'marker-3'},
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

        provider = json.loads(files['provider-lifecycle.json'])
        self.assertEqual(provider['proxies'][0]['server'], '127.0.0.1')
        self.assertEqual(provider['proxies'][0]['port'], prepare.LIFECYCLE_STUB_PORT)
        self.assertFalse(provider['proxies'][0]['tls'])
        self.assertEqual(files['basic'], base64.b64encode(('fixture:' + password).encode('ascii')))

        markers = [files[f'marker-{i}'] for i in (1, 2, 3)]
        self.assertEqual(len(set(markers)), 3)
        for marker in markers:
            self.assertRegex(marker.decode('ascii'), r'^[0-9a-f]{16}$')

        with self.assertRaisesRegex(ValueError, 'invalid_lab_credentials'):
            prepare.lifecycle_check_files('bad', password)
        for bad_kwargs in (
            {'firewall': self.root, 'lifecycle_check': True},
            {'recovery': self.root, 'lifecycle_check': True},
            {'udp_check': True, 'lifecycle_check': True},
            {'transfer_check': True, 'lifecycle_check': True},
        ):
            with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
                prepare.prepare(self.root, self.root / 'core.gz', self.root, **bad_kwargs)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, lifecycle_check='yes')

    def test_prepare_lifecycle_check_overlay_and_cli_parser(self):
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

        def spy_build(base, files, executable=()):
            captured['files'] = set(files)
            captured['executable'] = set(executable)
            return real_build(base, files, executable=executable)

        with patch.object(prepare, 'PINS', pins), \
             patch.object(prepare, 'build', side_effect=spy_build), \
             patch.object(prepare, '_cross_build_static_aarch64', side_effect=AssertionError('no compiler')), \
             patch.object(Path, 'read_text', return_value=core_manifest):
            out = io.StringIO()
            with patch.object(sys, 'stdout', out):
                rc = prepare.main([
                    '--boot', str(boot), '--archive', str(archive), '--parent', str(self.root),
                    '--lifecycle-check',
                ])
            self.assertEqual(rc, 0)
            folder = Path(out.getvalue().strip())

        self.assertTrue((folder / 'Image').is_file())
        self.assertTrue((folder / 'tests.cpio.gz').is_file())
        self.assertTrue((folder / 'nonce').is_file())
        self.assertEqual(captured['executable'], {'init', 'run/pwb/core'})
        for name in ('run/pwb/lifecycle-lab', 'run/pwb/marker-1', 'run/pwb/marker-2', 'run/pwb/marker-3'):
            self.assertIn(name, captured['files'])
        blob = (folder / 'tests.cpio.gz').read_bytes()
        padded_len = len(base_gz) + (-len(base_gz) % 4)
        overlay = gzip.decompress(blob[padded_len:])
        self.assertIn(b'run/pwb/lifecycle-lab', overlay)

        parser = prepare._parser()
        parsed = parser.parse_args([
            '--boot', str(boot), '--archive', str(archive), '--parent', str(self.root),
            '--lifecycle-check',
        ])
        self.assertTrue(parsed.lifecycle_check)
        with patch.object(sys, 'stderr', io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args([
                '--boot', str(boot), '--archive', str(archive), '--parent', str(self.root),
                '--lifecycle-check', '--udp-check',
            ])


@unittest.skipUnless(os.name == 'posix', 'guest shell helpers require a POSIX shell')
class LifecycleGuestScriptTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.init_src = SCRIPT.with_name('guest-init').read_text(encoding='ascii')
        self.lab_src = SCRIPT.with_name('lifecycle-lab').read_text(encoding='ascii')

    def test_shell_syntax_and_guest_init_hooks(self):
        for name in ('guest-init', 'lifecycle-lab'):
            proc = subprocess.run(
                ['/bin/sh', '-n', str(SCRIPT.with_name(name))],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
            )
            self.assertEqual(proc.returncode, 0, name)
            self.assertEqual(proc.stdout + proc.stderr, b'', name)

        tr_prep = self.init_src.index('elif [ -f ./transfer-check-lab ]; then')
        lc_prep = self.init_src.index('elif [ -f ./lifecycle-lab ]; then')
        lc_exec = self.init_src.index('if [ "$lifecycle_check_lab" = 1 ]; then\n    lifecycle_run')
        loop_idx = self.init_src.index('for n in $(seq 1 50); do')
        first_member = self.init_src.index('check_member a b || fail first')
        self.assertLess(tr_prep, lc_prep)
        self.assertLess(lc_exec, loop_idx)
        self.assertLess(loop_idx, first_member)
        self.assertIn('elif [ "$lifecycle_check_lab" = 1 ]; then\n        lifecycle_teardown', self.init_src)

    def test_lc_files_equal_and_network_listener_parsers(self):
        fn_eq = self.lab_src[self.lab_src.index('lc_files_equal() {'):self.lab_src.index('lc_no_direct_target() {')]
        fn_target = self.lab_src[self.lab_src.index('lc_no_direct_target() {'):self.lab_src.index('lc_no_listeners() {')]
        fn_none = self.lab_src[self.lab_src.index('lc_no_listeners() {'):self.lab_src.index('lc_stub_listening() {')]

        (self.root / 'a').write_bytes(b'abc\r\n')
        (self.root / 'b').write_bytes(b'abc\r\n')
        (self.root / 'c').write_bytes(b'abc\n')
        (self.root / 'e1').write_bytes(b'')
        (self.root / 'e2').write_bytes(b'')
        for left, right, ok in (('a', 'b', True), ('a', 'c', False), ('e1', 'e2', True), ('a', 'e1', False), ('a', 'missing', False)):
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_eq + '\nlc_files_equal "$1" "$2"\n', 'mock', left, right],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertEqual(proc.returncode == 0, ok)

        fn_target = fn_target.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6').replace('ip addr show', 'cat ./addrs')
        fn_none = fn_none.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6').replace('/proc/net/udp /proc/net/udp6', './udp ./udp6')
        self.assertNotIn('/proc/', fn_target + fn_none)

        hdr = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
        lo_listen = '  0: 0100007F:4DAE 00000000:0000 0A 0 0 0 0 0 100 1\n'
        lo_est = '  0: 0100007F:4DAE 0100007F:9999 01 0 0 0 0 0 100 1\n'
        target_sock = '  0: 010200C0:0050 00000000:0000 0A 0 0 0 0 0 101 1\n'
        any_80 = '  0: 00000000:0050 00000000:0000 0A 0 0 0 0 0 101 1\n'
        udp_entry = '  0: 0100007F:1234 00000000:0000 07 0 0 0 0 0 102 1\n'

        for addrs, tcp4, tcp6, ok in (
            ('inet 127.0.0.1/8\n', hdr, hdr, True),
            ('inet 127.0.0.1/8\n', hdr + lo_listen, hdr, True),
            ('inet 192.0.2.1/32\n', hdr, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + target_sock, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + any_80, hdr, False),
            ('inet 127.0.0.1/8\n', hdr, hdr + target_sock, False),
        ):
            (self.root / 'addrs').write_text(addrs)
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(tcp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_target + '\nlc_no_direct_target\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertEqual(proc.returncode == 0, ok)

        for tcp4, tcp6, udp4, udp6, ok in (
            (hdr, hdr, hdr, hdr, True),
            (hdr + lo_est, hdr, hdr, hdr, True),
            (hdr + lo_listen, hdr, hdr, hdr, False),
            (hdr, hdr + lo_listen, hdr, hdr, False),
            (hdr, hdr, hdr + udp_entry, hdr, False),
            (hdr, hdr, hdr, hdr + udp_entry, False),
        ):
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(tcp6)
            (self.root / 'udp').write_text(udp4)
            (self.root / 'udp6').write_text(udp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_none + '\nlc_no_listeners\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertEqual(proc.returncode == 0, ok)

    def test_lc_no_leftover_procs_and_lc_check_fds(self):
        fn_procs = self.lab_src[self.lab_src.index('lc_no_leftover_procs() {'):self.lab_src.index('lc_check_fds() {')]
        fn_fds = self.lab_src[self.lab_src.index('lc_check_fds() {'):self.lab_src.index('lc_snapshot_routes() {')]
        fn_procs = fn_procs.replace('/proc/[0-9]*', 'fake_proc/[0-9]*')
        fn_fds = fn_fds.replace('/proc/1/fd/*', 'fake_fd/*').replace('/proc/1/fd', 'fake_fd')
        self.assertNotIn('/proc/', fn_procs + fn_fds)

        proc_dir = self.root / 'fake_proc'
        for pid, status in (
            ('1', 'Name:\tinit\nPPid:\t0\n'),
            ('2', 'Name:\tkthreadd\nPPid:\t0\n'),
            ('12', 'Name:\tkworker/0:0\nPPid:\t2\nKthread:\t1\n'),
        ):
            p = proc_dir / pid
            p.mkdir(parents=True)
            (p / 'status').write_text(status)
        ok_proc = subprocess.run(
            ['/bin/sh', '-c', fn_procs + '\nlc_no_leftover_procs\n'],
            cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
        )
        self.assertEqual(ok_proc.returncode, 0)

        for bad_pid, status in (
            ('99', 'Name:\tcore\nPPid:\t1\n'),
            ('100', 'Name:\tnc\nState:\tZ (zombie)\nPPid:\t1\n'),
        ):
            p = proc_dir / bad_pid
            p.mkdir(parents=True)
            (p / 'status').write_text(status)
            bad_proc = subprocess.run(
                ['/bin/sh', '-c', fn_procs + '\nlc_no_leftover_procs\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertNotEqual(bad_proc.returncode, 0)
            (p / 'status').unlink()
            p.rmdir()

        fd_dir = self.root / 'fake_fd'
        fd_dir.mkdir()
        for name, target in (('0', '/dev/console'), ('1', '/dev/console'), ('2', '/dev/console')):
            (fd_dir / name).symlink_to(target)
        ok_fd = subprocess.run(
            ['/bin/sh', '-c', fn_fds + '\nlc_check_fds && echo "$lc_fd_count"\n'],
            cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
        )
        self.assertEqual(ok_fd.returncode, 0)
        self.assertEqual(ok_fd.stdout, b'3\n')

        for bad_target in ('socket:[1234]', 'pipe:[5678]', '/tmp/foo (deleted)', '/run/pwb/lc-fifo-1', '/run/pwb/api_input'):
            leak = fd_dir / '3'
            leak.symlink_to(bad_target)
            bad_fd = subprocess.run(
                ['/bin/sh', '-c', fn_fds + '\nlc_check_fds\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT,
            )
            self.assertNotEqual(bad_fd.returncode, 0)
            leak.unlink()

    def test_lc_snapshot_dns_and_respond_exchange(self):
        fn_dns = self.lab_src[self.lab_src.index('lc_snapshot_dns() {'):self.lab_src.index('lc_respond_exchange() {')]
        fn_resp = self.lab_src[self.lab_src.index('lc_respond_exchange() {'):self.lab_src.index('lc_respond() {')]
        for name in ('resolv.conf', 'hosts', 'nsswitch.conf'):
            fn_dns = fn_dns.replace('/etc/' + name, 'fake_etc/' + name)
        self.assertNotIn('/etc/', fn_dns)

        etc = self.root / 'fake_etc'
        etc.mkdir()
        (etc / 'resolv.conf').write_text('nameserver 192.0.2.53\n')
        (etc / 'hosts').write_text('127.0.0.1 localhost\n')
        subprocess.run(
            ['/bin/sh', '-c', fn_dns + '\nlc_snapshot_dns dns1\n'],
            cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT, check=True,
        )
        (etc / 'resolv.conf').write_text('nameserver 198.51.100.1\n')
        subprocess.run(
            ['/bin/sh', '-c', fn_dns + '\nlc_snapshot_dns dns2\n'],
            cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT, check=True,
        )
        self.assertNotEqual((self.root / 'dns1').read_bytes(), (self.root / 'dns2').read_bytes())

        basic = base64.b64encode(b'fixture:' + b'a' * 32).decode('ascii')
        (self.root / 'basic').write_text(basic)
        (self.root / 'marker-1').write_bytes(b'0123456789abcdef')
        req = (
            b'CONNECT 192.0.2.1:80 HTTP/1.1\r\n'
            b'Host: 192.0.2.1:80\r\n'
            b'Proxy-Authorization: Basic ' + basic.encode('ascii') + b'\r\n'
            b'\r\n'
            b'GET /cycle-1 HTTP/1.1\r\n'
            b'Host: 192.0.2.1\r\n'
            b'Connection: close\r\n'
            b'\r\n'
        )
        proc = subprocess.run(
            ['/bin/sh', '-c', fn_resp + '\nlc_respond_exchange 1 meter\n'],
            cwd=self.root, input=req, capture_output=True, timeout=SHELL_FIXTURE_TIMEOUT,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(
            proc.stdout,
            b'HTTP/1.1 200 Connection established\r\n\r\n'
            b'HTTP/1.1 200 OK\r\nContent-Length: 16\r\nConnection: close\r\n\r\n0123456789abcdef',
        )
        self.assertEqual((self.root / 'meter').read_text().strip(), '138 39 61 74 16')

        bad_req = req.replace(b'GET /cycle-1', b'GET /cycle-2')
        bad_proc = subprocess.run(
            ['/bin/sh', '-c', fn_resp + '\nlc_respond_exchange 1 meter_bad\n'],
            cwd=self.root, input=bad_req, capture_output=True, timeout=SHELL_FIXTURE_TIMEOUT,
        )
        self.assertNotEqual(bad_proc.returncode, 0)
