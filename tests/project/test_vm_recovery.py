"""Synthetic guest TUN recovery receipts, preparation, and POSIX shell helper checks."""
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
from tests.project.test_vm_per_exit import PER_EXIT_RECORDS, _exit_lines

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


RECOVERY = (
    b'arch aarch64',
    b'kernel 6.12.31-PRIVATE-virt',
    b'offline 1',
    b'tun_dev 1',
    b'experiment recovery_tcp_udp',
    b'local_ip_before received',
    b'local_udp_ip_before received',
    b'local_ip6_before received',
    b'local_udp_ip6_before received',
    b'guard armed',
    b'pid_start 43702',
    b'if_start 107',
    b'controller_start verified',
    b'auth 401',
    b'rx_start 100',
    b'tx_start 200',
    b'rx_a 400',
    b'tx_a 600',
    b'provider_before 1',
    *_exit_lines('a', 127, 39, 55, 58, 1, 58),
    b'guard_before intact',
    b'core_exit killed',
    b'tun_lost 1',
    b'controller_lost 1',
    b'outage_listeners fixtures_only',
    b'fallback_ip loopback',
    b'fallback_ip6 loopback',
    b'drops_ip_start 0',
    b'drops_ip6_start 0',
    b'drops_udp_ip_start 0',
    b'drops_udp_ip6_start 0',
    b'drops_ip_first 2',
    b'drops_ip6_first 1',
    b'drops_udp_ip_first 1',
    b'drops_udp_ip6_first 1',
    b'drops_ip_second 4',
    b'drops_ip6_second 3',
    b'drops_udp_ip_second 2',
    b'drops_udp_ip6_second 2',
    b'outage_direct_deliveries 0',
    b'if_after_recovery 209',
    b'pid_after_recovery 44105',
    b'controller_recovery verified',
    b'guard_after_recovery armed',
    b'rx_recovery_start 0',
    b'tx_recovery_start 0',
    b'rx_recovery_after 320',
    b'tx_recovery_after 440',
    b'provider_after_recovery 1',
    *_exit_lines('r', 127, 39, 55, 58, 1, 58),
    b'guard_during_delivery intact',
    b'if_after_final 209',
    b'pid_after_final 44105',
    b'controller_final verified',
    b'guard_rules unchanged',
    b'guard_removed 1',
    b'recovered_core_exit clean',
    b'local_ip_after received',
    b'local_udp_ip_after received',
    b'local_ip6_after received',
    b'local_udp_ip6_after received',
    b'cleanup_listeners none',
    b'cleanup 1',
    b'done 1',
)

EXPECTED = {
    'code': 'recovery_verified',
    'experiment_complete': True,
    'recovery_verified': True,
    'scope': 'disposable_offline_guest_lab_not_host_vpn',
    'tun_continuous': False,
    'process_continuous': False,
    'process_recreated': True,
    'tun_recreated': True,
    'recovered_process_stable': True,
    'recovered_tun_stable': True,
    'guest_controller_verified': True,
    'guard_preserved_during_crash': True,
    'guard_preserved_through_recovery': True,
    'outage_direct_deliveries': 0,
    'cleanup_confirmed': True,
    'phases': {
        'before': {
            'guard_armed': True,
            'guard_intact_before_crash': True,
            'controller_verified': True,
            'guest_tun_rx_bytes': 300,
            'guest_tun_tx_bytes': 400,
            'exit': {
                'protocol': 'http',
                'deliveries': 1,
                'http_request_bytes': 55,
                'http_request_header_bytes': 55,
                'http_request_body_bytes': 0,
                'http_response_bytes': 58,
                'http_response_header_bytes': 57,
                'http_response_body_bytes': 1,
                'proxy_overhead_rx_bytes': 127,
                'proxy_overhead_tx_bytes': 39,
                'responder_rx_bytes': 182,
                'responder_tx_bytes': 97,
                'tun_rx_bytes': 300,
                'tun_tx_bytes': 400,
                'tun_overhead_rx_bytes': 242,
                'tun_overhead_tx_bytes': 345,
            },
        },
        'during': {
            'core_exit': 'killed',
            'tun_lost': True,
            'controller_lost': True,
            'families': ['ipv4', 'ipv6'],
            'transports': ['tcp', 'udp'],
            'blocked_probes': 8,
            'outage_direct_deliveries': 0,
        },
        'after': {
            'process_recreated': True,
            'tun_recreated': True,
            'recovered_process_stable': True,
            'recovered_tun_stable': True,
            'controller_verified': True,
            'guard_armed_at_recovery': True,
            'guard_intact_during_delivery': True,
            'guest_tun_rx_bytes': 320,
            'guest_tun_tx_bytes': 440,
            'exit': {
                'protocol': 'http',
                'deliveries': 1,
                'http_request_bytes': 55,
                'http_request_header_bytes': 55,
                'http_request_body_bytes': 0,
                'http_response_bytes': 58,
                'http_response_header_bytes': 57,
                'http_response_body_bytes': 1,
                'proxy_overhead_rx_bytes': 127,
                'proxy_overhead_tx_bytes': 39,
                'responder_rx_bytes': 182,
                'responder_tx_bytes': 97,
                'tun_rx_bytes': 320,
                'tun_tx_bytes': 440,
                'tun_overhead_rx_bytes': 262,
                'tun_overhead_tx_bytes': 385,
            },
        },
        'cleanup': {
            'guard_removed': True,
            'recovered_core_exit': 'clean',
            'local_deliveries_before': 4,
            'local_deliveries_after': 4,
            'cleanup_confirmed': True,
        },
    },
}


class RecoveryConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def assert_private(self, output):
        for marker in (
            'PRIVATE', NONCE, '43702', '44105', '107', '209',
            '6.12.31', 'PWBTEST', 'aarch64', '127.0.0.1', '192.0.2.1', '2001:db8',
        ):
            self.assertNotIn(marker, output)

    def refused(self, raw, nonce=NONCE, *, code=None, phase=None, reason=None):
        report = console.verify_console(raw, nonce, recovery=True)
        self.assertIs(report['experiment_complete'], False)
        self.assertIs(report['recovery_verified'], False)
        self.assertIsNone(report['tun_continuous'])
        self.assertIsNone(report['process_continuous'])
        self.assertEqual(
            set(report),
            {
                'code', 'experiment_complete', 'recovery_verified',
                'tun_continuous', 'process_continuous', 'failed_phase', 'failure_reason',
            },
        )
        self.assert_private(json.dumps(report))
        if code is not None:
            self.assertEqual(report['code'], code)
        if phase is not None:
            self.assertEqual(report['failed_phase'], phase)
        if reason is not None:
            self.assertEqual(report['failure_reason'], reason)
        return report

    def test_valid_recovery_receipt_noise_crlf_and_64bit_boundaries(self):
        noise = b'\xff\x00 PRIVATE login:\r\n'
        raw = noise + capture(RECOVERY[:12]) + noise + capture(RECOVERY[12:], b'\r\n') + noise
        report = console.verify_console(raw, NONCE, recovery=True)
        self.assertEqual(report, EXPECTED)
        self.assert_private(json.dumps(report))

        # Independent before/after TUN lifecycles: after starts at 0 or near 2^64-1 independently.
        maximum = (1 << 64) - 1
        shifted = []
        for row in RECOVERY:
            if row.startswith((b'rx_recovery_', b'tx_recovery_')):
                name, value = row.split()
                final = 320 if name.startswith(b'rx_') else 440
                row = name + b' ' + str(maximum - final + int(value)).encode()
            shifted.append(row)
        self.assertEqual(console.verify_console(capture(shifted), NONCE, recovery=True), EXPECTED)

        # Variable TCP retransmission drops are allowed as long as each round strictly increases.
        retried = capture(RECOVERY).replace(b'drops_ip_first 2', b'drops_ip_first 5')
        retried = retried.replace(b'drops_ip_second 4', b'drops_ip_second 8')
        retried = retried.replace(b'drops_ip6_second 3', b'drops_ip6_second 7')
        self.assertEqual(console.verify_console(retried, NONCE, recovery=True), EXPECTED)

    def test_identity_recreation_and_post_recovery_stability_are_enforced(self):
        cases = (
            (b'pid_after_recovery 44105', b'pid_after_recovery 43702', 'process_not_recreated'),
            (b'if_after_recovery 209', b'if_after_recovery 107', 'tun_not_recreated'),
            (b'pid_after_final 44105', b'pid_after_final 55999', 'recovered_process_unstable'),
            (b'if_after_final 209', b'if_after_final 305', 'recovered_tun_unstable'),
        )
        raw = capture(RECOVERY)
        for target, replacement, expected_code in cases:
            with self.subTest(code=expected_code):
                self.refused(
                    raw.replace(target, replacement),
                    code=expected_code,
                    phase='after',
                    reason=expected_code,
                )

    def test_missing_reordered_duplicated_and_early_guard_removal_fail(self):
        for index in range(len(RECOVERY)):
            with self.subTest(index=index, row=RECOVERY[index]):
                self.refused(capture(RECOVERY[:index]), code='incomplete')
                self.refused(capture(RECOVERY[:index] + RECOVERY[index + 1:]))
                self.refused(capture(RECOVERY[:index + 1] + RECOVERY[index:]))
                if index:
                    swapped = list(RECOVERY)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.refused(capture(swapped), code='unexpected_metric')

        # Explicitly verify removing the guard before recovery fails in the 'after' phase.
        guard_removed_idx = RECOVERY.index(b'guard_removed 1')
        after_delivery_idx = RECOVERY.index(b'guard_during_delivery intact')
        early = list(RECOVERY)
        early.insert(after_delivery_idx, early.pop(guard_removed_idx))
        self.refused(capture(early), code='unexpected_metric', phase='after')
        # Older pilot records attest counters only and cannot establish the
        # new rule comparison or exclusion of unexpected public listeners.
        proofs = (b'outage_listeners fixtures_only', b'guard_rules unchanged', b'cleanup_listeners none')
        self.refused(capture(tuple(row for row in RECOVERY if row not in proofs)), code='unexpected_metric')
        for proof in proofs:
            self.refused(capture(RECOVERY).replace(proof, proof.split()[0] + b' unknown'), code='unexpected_value')

    def test_guest_failures_report_explicit_phase_and_sanitized_reason(self):
        anchors = (
            (b'guard armed', 'setup', b'firewall_install', 'firewall_install'),
            (b'guard_before intact', 'before', b'delivery_A', 'delivery_A'),
            (b'guard_before intact', 'before', b'meter_a', 'meter_a'),
            (b'outage_direct_deliveries 0', 'during', b'recovery_tun_loss', 'recovery_tun_loss'),
            (b'controller_recovery verified', 'after', b'recovery_same_pid', 'recovery_same_pid'),
            (b'guard_rules unchanged', 'after', b'guard_drift_delivery', 'guard_drift_delivery'),
            (b'guard_during_delivery intact', 'after', b'meter_r', 'meter_r'),
            (b'cleanup 1', 'cleanup', b'recovery_cleanup', 'recovery_cleanup'),
        )
        for anchor, phase, guest_code, expected_reason in anchors:
            idx = RECOVERY.index(anchor)
            raw = capture(RECOVERY[:idx]) + PREFIX + b'fail ' + guest_code + b'\n'
            self.refused(raw, code='guest_failure', phase=phase, reason=expected_reason)

        # Unknown or private fail text must never leak into failure_reason.
        idx = RECOVERY.index(b'controller_recovery verified')
        raw_private = capture(RECOVERY[:idx]) + PREFIX + b'fail PRIVATE\n'
        self.refused(raw_private, code='guest_failure', phase='after', reason='unknown_guest_failure')

    def test_counters_drops_and_exit_metrics_reject_invalid_data(self):
        raw = capture(RECOVERY)
        self.refused(raw.replace(b'rx_a 400', b'rx_a 100'), code='counter_stalled', phase='before')
        self.refused(raw.replace(b'tx_a 600', b'tx_a 199'), code='counter_decreased', phase='before')
        self.refused(raw.replace(b'rx_recovery_after 320', b'rx_recovery_after 0'),
                     code='counter_stalled', phase='after')
        self.refused(raw.replace(b'tx_recovery_after 440', b'tx_recovery_after 100').replace(
            b'tx_recovery_start 0', b'tx_recovery_start 200'), code='counter_decreased', phase='after')

        # Cross-layer TUN deltas must exceed delivered HTTP bytes in both before and after.
        self.refused(raw.replace(b'rx_a 400', b'rx_a 158'), code='tun_below_http_exchange', phase='before')
        self.refused(raw.replace(b'tx_a 600', b'tx_a 255'), code='tun_below_http_exchange', phase='before')
        self.refused(raw.replace(b'rx_recovery_after 320', b'rx_recovery_after 58'),
                     code='tun_below_http_exchange', phase='after')
        self.refused(raw.replace(b'tx_recovery_after 440', b'tx_recovery_after 55'),
                     code='tun_below_http_exchange', phase='after')

        # Drop counter invariants during outage.
        for bad_drop in (
            (b'drops_ip_start 0', b'drops_ip_start 1'),
            (b'drops_ip_second 4', b'drops_ip_second 2'),
            (b'drops_udp_ip_first 1', b'drops_udp_ip_first 2'),
            (b'drops_udp_ip6_second 2', b'drops_udp_ip6_second 1'),
            (b'drops_ip_first 2', b'drops_ip_first PRIVATE'),
        ):
            self.refused(raw.replace(*bad_drop), code='invalid_drop_count', phase='during')

        # Exit metrics for both 'a' and 'r'.
        for bad_exit in (
            (b'exit_a_http_rx 55', b'exit_a_http_rx 54'),
            (b'exit_r_http_tx 58', b'exit_r_http_tx 59'),
            (b'exit_r_proxy_rx 127', b'exit_r_proxy_rx 117'),
            (b'exit_r_client_rx 58', b'exit_r_client_rx 0'),
        ):
            phase = 'before' if b'exit_a_' in bad_exit[0] else 'after'
            self.refused(raw.replace(*bad_exit), code='unexpected_exit_bytes', phase=phase)

    def test_modes_remain_strictly_separated_and_cli_works(self):
        raw = capture(RECOVERY)
        self.assertFalse(console.verify_console(raw, NONCE)['experiment_complete'])
        self.assertFalse(console.verify_console(raw, NONCE, tun_legacy=True)['experiment_complete'])
        self.assertFalse(console.verify_console(raw, NONCE, firewall=True)['experiment_complete'])
        self.assertFalse(console.verify_console(raw, NONCE, firewall_tcp_legacy=True)['experiment_complete'])
        self.assertFalse(console.verify_console(raw, NONCE, firewall_ipv4_legacy=True)['experiment_complete'])
        self.refused(raw, nonce='bad')
        self.refused(raw + raw.replace(NONCE.encode(), b'a' * 32), code='wrong_run', phase='capture')
        self.refused(raw[:-1], code='invalid_record', phase='capture')

        for foreign, expected_code in (
            (PER_EXIT_RECORDS, 'unexpected_metric'),
            (LEGACY_RECORDS, 'unexpected_metric'),
            (CRASH, 'unexpected_value'),
            (TCP_LEGACY, 'unexpected_value'),
            (FIREWALL_LEGACY, 'unexpected_value'),
        ):
            self.refused(capture(foreign), code=expected_code)

        self.assertFalse(console.verify_console(raw, NONCE, recovery=True, firewall=True)['experiment_complete'])
        self.assertFalse(console.verify_console(raw, NONCE, recovery='true')['experiment_complete'])

        path = self.root / 'PRIVATE.bin'

        def run_cli(args, expected_rc):
            proc = subprocess.run(
                [sys.executable, '-B', str(SCRIPT), *args],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=10,
            )
            self.assertEqual(proc.stderr, b'')
            self.assertEqual(proc.returncode, expected_rc)
            self.assert_private(proc.stdout.decode())
            return json.loads(proc.stdout)

        path.write_bytes(raw)
        self.assertEqual(run_cli(['--recovery', '--nonce', NONCE, str(path)], 0), EXPECTED)
        self.assertEqual(run_cli(['--nonce', NONCE, str(path)], 2)['code'], 'unexpected_metric')
        self.assertEqual(run_cli(['--firewall', '--nonce', NONCE, str(path)], 2)['code'], 'unexpected_value')
        self.assertEqual(run_cli(['--recovery', '--firewall', '--nonce', NONCE, str(path)], 2)['code'],
                         'invalid_arguments')
        self.assertEqual(run_cli(['--recovery', '--nonce', 'PRIVATE', str(path)], 2)['code'], 'invalid_nonce')
        self.assertEqual(run_cli(['--recovery', '--nonce', NONCE, str(self.root / 'missing')], 2)['code'],
                         'unreadable_capture')

        path.write_bytes(capture(CRASH))
        self.assertEqual(run_cli(['--recovery', '--nonce', NONCE, str(path)], 2)['code'], 'unexpected_value')

    @unittest.skipUnless(os.name == 'posix', 'guest packaging needs POSIX file descriptors')
    def test_prepare_recovery_bundles_helpers_and_rejects_mixed_mode(self):
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root,
                            firewall=self.root, recovery=self.root)

        cli_err = subprocess.run(
            [
                sys.executable, '-B', str(SCRIPT.with_name('prepare.py')),
                '--boot', str(self.root), '--archive', str(self.root / 'core.gz'),
                '--parent', str(self.root), '--firewall', str(self.root), '--recovery', str(self.root),
            ],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
        )
        self.assertNotEqual(cli_err.returncode, 0)
        self.assertIn(b'not allowed with argument', cli_err.stderr)

        # Build synthetic pinned boot + core + alpine root and verify overlay contents without running a VM.
        boot = self.root / 'boot'
        boot.mkdir()
        image = b'synthetic-arm64-image'
        gz_image = gzip.compress(image, mtime=0)
        kernel = struct.pack('<II', 0, 0) + struct.pack('<II', 16, len(gz_image)) + gz_image
        base_cpio = b'070701' + b'0' * 104 + b'TRAILER!!!\0'
        base_cpio += bytes(-len(base_cpio) % 4)
        base_gz = gzip.compress(base_cpio, mtime=0)
        modloop = b'synthetic-modloop'
        (boot / 'vmlinuz-virt').write_bytes(kernel)
        (boot / 'initramfs-virt').write_bytes(base_gz)
        (boot / 'modloop-virt').write_bytes(modloop)

        pin = json.loads((SCRIPT.parents[2] / 'proxy_workbench/vpn-cores.json').read_text())['targets']['linux-arm64']
        core_raw = b'synthetic-core'
        core_gz = gzip.compress(core_raw, mtime=0)
        archive = self.root / 'core.gz'
        archive.write_bytes(core_gz)

        alpine = self.root / 'alpine'
        (alpine / 'lib').mkdir(parents=True)
        (alpine / 'usr/sbin').mkdir(parents=True)
        musl_raw = b'synthetic-musl'
        nft_raw = b'synthetic-nft'
        (alpine / 'lib/libc.musl-aarch64.so.1').write_bytes(musl_raw)
        (alpine / 'lib/ld-musl-aarch64.so.1').write_bytes(musl_raw)
        (alpine / 'usr/sbin/nft').write_bytes(nft_raw)

        pins = {
            'vmlinuz-virt': hashlib.sha256(kernel).hexdigest(),
            'initramfs-virt': hashlib.sha256(base_gz).hexdigest(),
            'modloop-virt': hashlib.sha256(modloop).hexdigest(),
            'Image': hashlib.sha256(image).hexdigest(),
        }
        fw_pins = {
            'lib/libc.musl-aarch64.so.1': hashlib.sha256(musl_raw).hexdigest(),
            'lib/ld-musl-aarch64.so.1': hashlib.sha256(musl_raw).hexdigest(),
            'usr/sbin/nft': hashlib.sha256(nft_raw).hexdigest(),
        }
        captured = {}
        real_build = prepare.build

        def spy_build(base, files, executable=()):
            captured['files'] = dict(files)
            captured['executable'] = tuple(executable)
            return real_build(base, files, executable=executable)

        patched_pin = dict(
            pin,
            archive_sha256=hashlib.sha256(core_gz).hexdigest(),
            sha256=hashlib.sha256(core_raw).hexdigest(),
            archive_size=len(core_gz),
            size=len(core_raw),
        )
        orig_read_text = Path.read_text

        def fake_read_text(path_obj, *args, **kwargs):
            if path_obj.name == 'vpn-cores.json':
                return json.dumps({'targets': {'linux-arm64': patched_pin}})
            return orig_read_text(path_obj, *args, **kwargs)

        with (
            patch.object(prepare, 'PINS', pins),
            patch.object(prepare, 'FIREWALL_PINS', fw_pins),
            patch.object(prepare, 'udp_marker', return_value=b'synthetic-udp-marker'),
            patch.object(prepare, 'build', side_effect=spy_build),
            patch.object(Path, 'read_text', fake_read_text),
        ):
            folder = prepare.prepare(boot, archive, self.root, recovery=alpine)

        self.assertTrue((folder / 'Image').is_file())
        self.assertTrue((folder / 'tests.cpio.gz').is_file())
        self.assertEqual(len((folder / 'nonce').read_text()), 32)
        self.assertIn('run/pwb/recovery-lab', captured['files'])
        self.assertIn('run/pwb/firewall-lab', captured['files'])
        self.assertIn('run/pwb/udp-marker', captured['files'])
        self.assertIn('run/pwb/nft', captured['files'])
        self.assertEqual(
            set(captured['executable']),
            {'init', 'run/pwb/core', 'run/pwb/ld-musl-aarch64.so.1', 'run/pwb/nft', 'run/pwb/udp-marker'},
        )
        # Verify the cpio stream actually contains the appended overlay after base_gz.
        blob = (folder / 'tests.cpio.gz').read_bytes()
        padded_len = len(base_gz) + (-len(base_gz) % 4)
        overlay = gzip.decompress(blob[padded_len:])
        self.assertIn(b'run/pwb/recovery-lab', overlay)


@unittest.skipUnless(os.name == 'posix', 'guest shell helpers require a POSIX shell')
class RecoveryGuestScriptTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.recovery_src = SCRIPT.with_name('recovery-lab').read_text(encoding='ascii')
        self.init_src = SCRIPT.with_name('guest-init').read_text(encoding='ascii')

    def test_shell_syntax_and_guest_init_hooks(self):
        for name in ('guest-init', 'firewall-lab', 'recovery-lab'):
            proc = subprocess.run(
                ['/bin/sh', '-n', str(SCRIPT.with_name(name))],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
            )
            self.assertEqual(proc.returncode, 0, name)
            self.assertEqual(proc.stdout + proc.stderr, b'', name)

        rec_prep = self.init_src.index('if [ -f ./recovery-lab ]; then')
        fw_prep = self.init_src.index('elif [ -f ./firewall-lab ]; then')
        rec_exec = self.init_src.index('rec_run')
        fw_exec = self.init_src.index('fw_crash')
        emit_a = self.init_src.index('emit_exit_meter a meter-A client-rx-A')
        self.assertLess(rec_prep, fw_prep)
        self.assertLess(fw_exec, rec_exec)
        self.assertLess(rec_exec, emit_a)

    def test_only_exact_fallback_listeners_during_outage_and_none_at_cleanup(self):
        fn = self.recovery_src[
            self.recovery_src.index('rec_no_loopback_controller() {'):self.recovery_src.index('rec_guard_check() {')
        ]
        fn = fn.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6')
        self.assertNotIn('/proc/', fn)

        hdr = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
        fb4 = '  0: 010200C0:0050 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 100 1\n'
        fb6 = '  0: B80D0120000000000000000001000000:0050 00000000000000000000000000000000:0000 0A 0 0 0 0 0 101 1\n'
        lo4_listen = '  1: 0100007F:DF09 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 102 1\n'
        lo4_est = '  1: 0100007F:DF09 0100007F:DD01 01 00000000:00000000 00:00000000 00000000 0 0 103 1\n'
        lo6_listen = (
            '  1: 00000000000000000000000001000000:DF09 '
            '00000000000000000000000000000000:0000 0A 0 0 0 0 0 104 1\n'
        )

        for mode, v4, v6, accepted in (
            ('fallback', hdr + fb4, hdr + fb6, True),
            ('fallback', hdr + fb4 + lo4_est, hdr + fb6, True),
            ('fallback', hdr, hdr + fb6, False),
            ('fallback', hdr + fb4, hdr, False),
            ('fallback', hdr + fb4 + fb4, hdr + fb6, False),
            ('fallback', hdr + fb4, hdr + fb6 + fb6, False),
            ('fallback', hdr + fb4 + lo4_listen, hdr + fb6, False),
            ('fallback', hdr + fb4, hdr + fb6 + lo6_listen, False),
            ('fallback', hdr + fb4.replace('0050', '0051'), hdr + fb6, False),
            ('fallback', hdr + fb4, hdr + fb6.replace('101 1', '0 1'), False),
            ('fallback', hdr + fb4 + lo4_listen.replace('0100007F', '00000000'), hdr + fb6, False),
            ('fallback', hdr + fb4 + lo4_listen.replace('0100007F', '0200007F'), hdr + fb6, False),
            ('fallback', hdr + fb4, hdr + fb6 + lo6_listen.replace('01000000:', '00000000:'), False),
            ('none', hdr + lo4_est, hdr, True),
            ('none', hdr + fb4, hdr + fb6, False),
            ('none', hdr, hdr + lo6_listen.replace('01000000:', '00000000:'), False),
            ('none', 'corrupt\n', hdr, False),
            ('unknown', hdr, hdr, False),
        ):
            (self.root / 'tcp').write_text(v4)
            (self.root / 'tcp6').write_text(v6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn + '\nrec_no_loopback_controller "$1"\n', 'mock', mode],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(proc.returncode == 0, accepted)
            self.assertEqual(proc.stdout + proc.stderr, b'')

    def test_rec_guard_check_detects_missing_counters_and_independent_rule_drift(self):
        fn = self.recovery_src[
            self.recovery_src.index('rec_guard_check() {'):self.recovery_src.index('rec_disarm_fallback() {')
        ]
        shell = (
            'fail() { echo "fail $1"; exit 7; }\n'
            'guard4="hook output ip oifname drop # handle 27"\n'
            'guard6="hook output ip6 oifname drop # handle 71"\n'
            'fw_nft() {\n'
            '    case "$*" in\n'
            '        "-s -a list table ip pwb_lab") echo "${rule4:-$guard4}" ;;\n'
            '        "-s -a list table ip6 pwb_lab") [ "$rule6" != err ] && echo "${rule6:-$guard6}" ;;\n'
            '        *) return 1 ;;\n'
            '    esac\n'
            '}\n'
            'fw_count() {\n'
            '    if [ "$1" = ip ]; then [ "$c4" = err ] && return 1; printf "%s\\n" "$c4";\n'
            '    else [ "$c6" = err ] && return 1; printf "%s\\n" "$c6"; fi\n'
            '}\n'
            + fn
            + '\nc4=$1; c6=$2; rule4=$6; rule6=$7; rec_guard_check "$3" "$4" "$5"\n'
        )
        for c4, c6, stage, w4, w6, expected_rc, expected_out in (
            ('2 1', '1 1', 'recovery', '2 1', '1 1', 0, b''),
            ('err', '1 1', 'before', '0 0', '0 0', 7, b'fail guard_lost_before\n'),
            ('2 1', 'err', 'delivery', '2 1', '1 1', 7, b'fail guard_lost_delivery\n'),
            ('3 1', '1 1', 'recovery', '2 1', '1 1', 7, b'fail guard_drift_recovery\n'),
            ('2 1', '1 2', 'outage', '2 1', '1 1', 7, b'fail guard_drift_outage\n'),
        ):
            proc = subprocess.run(
                ['/bin/sh', '-c', shell, 'mock', c4, c6, stage, w4, w6],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(proc.returncode, expected_rc)
            self.assertEqual(proc.stdout, expected_out)
            self.assertEqual(proc.stderr, b'')

        # Both sets of counters stay equal. A different hook, a new handle
        # or an additional accept rule must invalidate a complete run.
        for r4, r6, expected in (
            ('hook input ip oifname drop # handle 27', '', b'guard_drift_recovery'),
            ('', 'hook output ip6 oifname drop # handle 72', b'guard_drift_recovery'),
            ('', 'accept\nhook output ip6 oifname drop # handle 71', b'guard_drift_recovery'),
            ('', 'err', b'guard_lost_recovery'),
        ):
            proc = subprocess.run(
                ['/bin/sh', '-c', shell, 'mock', '2 1', '1 1', 'recovery', '2 1', '1 1', r4, r6],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(proc.returncode, 7)
            self.assertEqual(proc.stdout, b'fail ' + expected + b'\n')
            self.assertEqual(proc.stderr, b'')
