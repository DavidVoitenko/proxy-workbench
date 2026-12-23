"""Synthetic guest TUN 256 KiB transfer receipts, preparation, cross-build, and shell parser checks."""
import base64
import gzip
import hashlib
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
from tests.project.test_vm_per_exit import PER_EXIT_RECORDS
from tests.project.test_vm_recovery import RECOVERY
from tests.project.test_vm_udp_check import UDP_CHECK

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


FULL_SHA = prepare.TRANSFER_FULL_SHA256.encode('ascii')
CUTOFF_SHA = prepare.TRANSFER_CUTOFF_SHA256.encode('ascii')
CORRUPT_SHA = prepare.TRANSFER_CORRUPT_SHA256.encode('ascii')

TRANSFER_CHECK = (
    b'arch aarch64',
    b'kernel 6.12.31-PRIVATE-virt',
    b'offline 1',
    b'tun_dev 1',
    b'experiment tun_transfer_check',
    b'direct_before unreachable',
    b'pid_start 43702',
    b'if_start 107',
    b'controller_start verified',
    b'auth 401',
    b'route_tun 1',
    b'no_direct_listener 1',
    # Window 1: full 256 KiB transfer
    b'rx_transfer_full_start 100',
    b'tx_transfer_full_start 200',
    b'rx_transfer_full_end 270100',
    b'tx_transfer_full_end 8200',
    b'transfer_full_outcome completed',
    b'transfer_full_client_http_tx 58',
    b'transfer_full_client_http_rx 262206',
    b'transfer_full_client_header_rx 62',
    b'transfer_full_client_declared_bytes 262144',
    b'transfer_full_client_body_rx 262144',
    b'transfer_full_client_sha256_match 1',
    b'transfer_full_client_elapsed_ms 412',
    b'transfer_full_client_sha256 ' + FULL_SHA,
    b'transfer_full_responder_conns 1',
    b'transfer_full_responder_proxy_rx 142',
    b'transfer_full_responder_proxy_tx 39',
    b'transfer_full_responder_http_rx 58',
    b'transfer_full_responder_http_tx 262206',
    b'transfer_full_responder_declared_bytes 262144',
    b'transfer_full_responder_body_tx 262144',
    b'transfer_full_responder_truncated 0',
    b'transfer_full_responder_sha256 ' + FULL_SHA,
    b'if_after_full 107',
    b'pid_after_full 43702',
    b'controller_full verified',
    # Window 2: 16 KiB cutoff negative control
    b'rx_transfer_cutoff_start 270100',
    b'tx_transfer_cutoff_start 8200',
    b'rx_transfer_cutoff_end 287100',
    b'tx_transfer_cutoff_end 9400',
    b'transfer_cutoff_outcome truncated',
    b'transfer_cutoff_client_http_tx 60',
    b'transfer_cutoff_client_http_rx 16446',
    b'transfer_cutoff_client_header_rx 62',
    b'transfer_cutoff_client_declared_bytes 262144',
    b'transfer_cutoff_client_body_rx 16384',
    b'transfer_cutoff_client_sha256_match 0',
    b'transfer_cutoff_client_elapsed_ms 85',
    b'transfer_cutoff_client_sha256 ' + CUTOFF_SHA,
    b'transfer_cutoff_responder_conns 1',
    b'transfer_cutoff_responder_proxy_rx 142',
    b'transfer_cutoff_responder_proxy_tx 39',
    b'transfer_cutoff_responder_http_rx 60',
    b'transfer_cutoff_responder_http_tx 16446',
    b'transfer_cutoff_responder_declared_bytes 262144',
    b'transfer_cutoff_responder_body_tx 16384',
    b'transfer_cutoff_responder_truncated 1',
    b'transfer_cutoff_responder_sha256 ' + CUTOFF_SHA,
    b'if_after_cutoff 107',
    b'pid_after_cutoff 43702',
    b'controller_cutoff verified',
    # Window 3: 1-bit tail corruption negative control
    b'rx_transfer_corrupt_start 287100',
    b'tx_transfer_corrupt_start 9400',
    b'rx_transfer_corrupt_end 557100',
    b'tx_transfer_corrupt_end 17400',
    b'transfer_corrupt_outcome corrupted',
    b'transfer_corrupt_client_http_tx 61',
    b'transfer_corrupt_client_http_rx 262206',
    b'transfer_corrupt_client_header_rx 62',
    b'transfer_corrupt_client_declared_bytes 262144',
    b'transfer_corrupt_client_body_rx 262144',
    b'transfer_corrupt_client_sha256_match 0',
    b'transfer_corrupt_client_elapsed_ms 390',
    b'transfer_corrupt_client_sha256 ' + CORRUPT_SHA,
    b'transfer_corrupt_responder_conns 1',
    b'transfer_corrupt_responder_proxy_rx 142',
    b'transfer_corrupt_responder_proxy_tx 39',
    b'transfer_corrupt_responder_http_rx 61',
    b'transfer_corrupt_responder_http_tx 262206',
    b'transfer_corrupt_responder_declared_bytes 262144',
    b'transfer_corrupt_responder_body_tx 262144',
    b'transfer_corrupt_responder_truncated 0',
    b'transfer_corrupt_responder_sha256 ' + CORRUPT_SHA,
    b'if_after_corrupt 107',
    b'pid_after_corrupt 43702',
    b'controller_corrupt verified',
    # Window 4: recovery 256 KiB transfer
    b'rx_transfer_recovery_start 557100',
    b'tx_transfer_recovery_start 17400',
    b'rx_transfer_recovery_end 827100',
    b'tx_transfer_recovery_end 25400',
    b'transfer_recovery_outcome completed',
    b'transfer_recovery_client_http_tx 62',
    b'transfer_recovery_client_http_rx 262206',
    b'transfer_recovery_client_header_rx 62',
    b'transfer_recovery_client_declared_bytes 262144',
    b'transfer_recovery_client_body_rx 262144',
    b'transfer_recovery_client_sha256_match 1',
    b'transfer_recovery_client_elapsed_ms 405',
    b'transfer_recovery_client_sha256 ' + FULL_SHA,
    b'transfer_recovery_responder_conns 1',
    b'transfer_recovery_responder_proxy_rx 142',
    b'transfer_recovery_responder_proxy_tx 39',
    b'transfer_recovery_responder_http_rx 62',
    b'transfer_recovery_responder_http_tx 262206',
    b'transfer_recovery_responder_declared_bytes 262144',
    b'transfer_recovery_responder_body_tx 262144',
    b'transfer_recovery_responder_truncated 0',
    b'transfer_recovery_responder_sha256 ' + FULL_SHA,
    b'if_after_recovery 107',
    b'pid_after_recovery 43702',
    b'controller_recovery verified',
    b'core_exit clean',
    b'cleanup_listeners none',
    b'direct_after unreachable',
    b'cleanup 1',
    b'done 1',
)

EXPECTED = {
    'code': 'transfer_check_verified',
    'experiment_complete': True,
    'transfer_check_verified': True,
    'scope': 'disposable_offline_guest_lab_not_host_vpn',
    'measurement_basis': 'synthetic_guest_transfer_not_vpn_billing',
    'tun_continuous': True,
    'process_continuous': True,
    'guest_controller_verified': True,
    'cleanup_confirmed': True,
    'guest_tun_rx_bytes': 827000,
    'guest_tun_tx_bytes': 25200,
    'non_window_tun_rx_bytes': 0,
    'non_window_tun_tx_bytes': 0,
    'payload_spec': {
        'target_bytes': 262144,
        'cutoff_bytes': 16384,
        'deadline_ms': 15000,
        'expected_sha256': prepare.TRANSFER_FULL_SHA256,
        'cutoff_sha256': prepare.TRANSFER_CUTOFF_SHA256,
        'corrupt_sha256': prepare.TRANSFER_CORRUPT_SHA256,
    },
    'direct_delivery_blocked': {
        'before_core': 'unreachable',
        'route_via_tun': True,
        'no_direct_listener': True,
        'after_cleanup': 'unreachable',
    },
    'windows': {
        'full': {
            'outcome': 'completed',
            'elapsed_ms': 412,
            'declared_bytes': 262144,
            'payload_rx_bytes': 262144,
            'payload_tx_bytes': 262144,
            'http_header_rx_bytes': 62,
            'http_header_tx_bytes': 58,
            'http_rx_bytes': 262206,
            'http_tx_bytes': 58,
            'proxy_overhead_rx_bytes': 142,
            'proxy_overhead_tx_bytes': 39,
            'responder_conns': 1,
            'responder_rx_bytes': 200,
            'responder_tx_bytes': 262245,
            'sha256': prepare.TRANSFER_FULL_SHA256,
            'sha256_match': True,
            'truncated': False,
            'tun_rx_bytes': 270000,
            'tun_tx_bytes': 8000,
            'tun_overhead_rx_bytes': 7794,
            'tun_overhead_tx_bytes': 7942,
        },
        'cutoff': {
            'outcome': 'truncated',
            'elapsed_ms': 85,
            'declared_bytes': 262144,
            'payload_rx_bytes': 16384,
            'payload_tx_bytes': 16384,
            'http_header_rx_bytes': 62,
            'http_header_tx_bytes': 60,
            'http_rx_bytes': 16446,
            'http_tx_bytes': 60,
            'proxy_overhead_rx_bytes': 142,
            'proxy_overhead_tx_bytes': 39,
            'responder_conns': 1,
            'responder_rx_bytes': 202,
            'responder_tx_bytes': 16485,
            'sha256': prepare.TRANSFER_CUTOFF_SHA256,
            'sha256_match': False,
            'truncated': True,
            'tun_rx_bytes': 17000,
            'tun_tx_bytes': 1200,
            'tun_overhead_rx_bytes': 554,
            'tun_overhead_tx_bytes': 1140,
        },
        'corrupt': {
            'outcome': 'corrupted',
            'elapsed_ms': 390,
            'declared_bytes': 262144,
            'payload_rx_bytes': 262144,
            'payload_tx_bytes': 262144,
            'http_header_rx_bytes': 62,
            'http_header_tx_bytes': 61,
            'http_rx_bytes': 262206,
            'http_tx_bytes': 61,
            'proxy_overhead_rx_bytes': 142,
            'proxy_overhead_tx_bytes': 39,
            'responder_conns': 1,
            'responder_rx_bytes': 203,
            'responder_tx_bytes': 262245,
            'sha256': prepare.TRANSFER_CORRUPT_SHA256,
            'sha256_match': False,
            'truncated': False,
            'tun_rx_bytes': 270000,
            'tun_tx_bytes': 8000,
            'tun_overhead_rx_bytes': 7794,
            'tun_overhead_tx_bytes': 7939,
        },
        'recovery': {
            'outcome': 'completed',
            'elapsed_ms': 405,
            'declared_bytes': 262144,
            'payload_rx_bytes': 262144,
            'payload_tx_bytes': 262144,
            'http_header_rx_bytes': 62,
            'http_header_tx_bytes': 62,
            'http_rx_bytes': 262206,
            'http_tx_bytes': 62,
            'proxy_overhead_rx_bytes': 142,
            'proxy_overhead_tx_bytes': 39,
            'responder_conns': 1,
            'responder_rx_bytes': 204,
            'responder_tx_bytes': 262245,
            'sha256': prepare.TRANSFER_FULL_SHA256,
            'sha256_match': True,
            'truncated': False,
            'tun_rx_bytes': 270000,
            'tun_tx_bytes': 8000,
            'tun_overhead_rx_bytes': 7794,
            'tun_overhead_tx_bytes': 7938,
        },
    },
    'totals': {
        'payload_rx_bytes': 802816,
        'verified_payload_rx_bytes': 524288,
        'http_rx_bytes': 803064,
        'http_tx_bytes': 241,
        'proxy_overhead_rx_bytes': 568,
        'proxy_overhead_tx_bytes': 156,
        'window_tun_rx_bytes': 827000,
        'window_tun_tx_bytes': 25200,
    },
}


class TransferCheckConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def assert_private(self, output):
        for marker in (
            'PRIVATE', NONCE, '43702', '107', '6.12.31',
            'PWBTEST', 'aarch64', '127.0.0.1', '192.0.2.1', '19885',
        ):
            self.assertNotIn(marker, output)

    def refused(self, raw, nonce=NONCE, *, code=None):
        report = console.verify_console(raw, nonce, transfer_check=True)
        self.assertIs(report['experiment_complete'], False)
        self.assertIs(report['transfer_check_verified'], False)
        self.assertIsNone(report['tun_continuous'])
        self.assertIsNone(report['process_continuous'])
        self.assertEqual(
            set(report),
            {'code', 'experiment_complete', 'transfer_check_verified', 'tun_continuous', 'process_continuous'},
        )
        self.assert_private(json.dumps(report))
        if code is not None:
            self.assertEqual(report['code'], code)
        return report

    def test_valid_receipt_noise_crlf_bounds_and_64bit_counters(self):
        noise = b'\xff\x00 PRIVATE login:\r\n'
        raw = noise + capture(TRANSFER_CHECK[:12]) + noise + capture(TRANSFER_CHECK[12:], b'\r\n') + noise
        report = console.verify_console(raw, NONCE, transfer_check=True)
        self.assertEqual(report, EXPECTED)
        self.assert_private(json.dumps(report))

        for proxy_rx in (118, 4096):
            modified = capture(TRANSFER_CHECK).replace(
                b'transfer_full_responder_proxy_rx 142',
                f'transfer_full_responder_proxy_rx {proxy_rx}'.encode(),
            )
            verified = console.verify_console(modified, NONCE, transfer_check=True)
            self.assertTrue(verified['transfer_check_verified'])
            self.assertEqual(verified['windows']['full']['proxy_overhead_rx_bytes'], proxy_rx)

        for elapsed in (0, 15000):
            modified = capture(TRANSFER_CHECK).replace(
                b'transfer_recovery_client_elapsed_ms 405',
                f'transfer_recovery_client_elapsed_ms {elapsed}'.encode(),
            )
            verified = console.verify_console(modified, NONCE, transfer_check=True)
            self.assertTrue(verified['transfer_check_verified'])
            self.assertEqual(verified['windows']['recovery']['elapsed_ms'], elapsed)

        # Unsigned 64-bit counter arithmetic near 2^64-1 without overflow.
        maximum = (1 << 64) - 1
        shifted = []
        for row in TRANSFER_CHECK:
            if row.startswith((b'rx_transfer_', b'tx_transfer_')):
                name, value = row.split()
                base = 100 if name.startswith(b'rx_') else 200
                final = 827100 if name.startswith(b'rx_') else 25400
                row = name + b' ' + str(maximum - (final - base) + (int(value) - base)).encode()
            shifted.append(row)
        self.assertEqual(console.verify_console(capture(shifted), NONCE, transfer_check=True), EXPECTED)

    def test_continuity_loss_marks_changed_without_verifying_transfer(self):
        for target, replacement, expected_tun, expected_proc in (
            (b'if_start 107', b'if_start 108', False, True),
            (b'if_after_full 107', b'if_after_full 108', False, True),
            (b'if_after_cutoff 107', b'if_after_cutoff 108', False, True),
            (b'if_after_corrupt 107', b'if_after_corrupt 108', False, True),
            (b'if_after_recovery 107', b'if_after_recovery 108', False, True),
            (b'pid_start 43702', b'pid_start 43709', True, False),
            (b'pid_after_full 43702', b'pid_after_full 43709', True, False),
            (b'pid_after_cutoff 43702', b'pid_after_cutoff 43709', True, False),
            (b'pid_after_corrupt 43702', b'pid_after_corrupt 43709', True, False),
            (b'pid_after_recovery 43702', b'pid_after_recovery 43709', True, False),
        ):
            report = console.verify_console(
                capture(TRANSFER_CHECK).replace(target, replacement), NONCE, transfer_check=True,
            )
            self.assertEqual(
                report,
                {
                    'code': 'changed',
                    'experiment_complete': True,
                    'transfer_check_verified': False,
                    'tun_continuous': expected_tun,
                    'process_continuous': expected_proc,
                },
            )

    def test_rejects_dropped_duplicated_reordered_and_unauthentic_records(self):
        self.refused(capture(()), code='incomplete')
        self.refused(capture(TRANSFER_CHECK[:-1]), code='incomplete')
        self.refused(capture(TRANSFER_CHECK) + capture(TRANSFER_CHECK[:1]), code='unexpected_metric')
        self.refused(capture(TRANSFER_CHECK).replace(NONCE.encode(), b'0' * 32), code='wrong_run')
        self.refused(capture(TRANSFER_CHECK) + PREFIX + b'fail PRIVATE\n', code='guest_failure')

        for index in range(len(TRANSFER_CHECK)):
            with self.subTest(index=index):
                self.refused(capture(TRANSFER_CHECK[:index] + TRANSFER_CHECK[index + 1:]))
                self.refused(capture(TRANSFER_CHECK[:index + 1] + TRANSFER_CHECK[index:]))
                if index:
                    swapped = list(TRANSFER_CHECK)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.refused(capture(swapped))

        # Deadline exceeded (> 15000 ms) must be rejected.
        for line in (
            b'transfer_full_client_elapsed_ms 412',
            b'transfer_recovery_client_elapsed_ms 405',
        ):
            prefix = line.split()[0]
            self.refused(
                capture(TRANSFER_CHECK).replace(line, prefix + b' 15001'),
                code='transfer_deadline_exceeded',
            )

        # Unauthentic truncated or corrupted SHA-256 readings must never pass.
        bad_sha = b'f' * 64
        for target, replacement, code in (
            # Truncated body claimed on full or recovery
            (b'transfer_full_client_body_rx 262144', b'transfer_full_client_body_rx 16384', 'transfer_side_mismatch'),
            (b'transfer_recovery_client_body_rx 262144', b'transfer_recovery_client_body_rx 262143', 'transfer_side_mismatch'),
            (b'transfer_full_client_sha256 ' + FULL_SHA, b'transfer_full_client_sha256 ' + CORRUPT_SHA, 'transfer_side_mismatch'),
            (b'transfer_full_responder_sha256 ' + FULL_SHA, b'transfer_full_responder_sha256 ' + bad_sha, 'transfer_side_mismatch'),
            (b'transfer_full_client_http_tx 58', b'transfer_full_client_http_tx 59', 'transfer_side_mismatch'),
            (b'transfer_full_responder_http_tx 262206', b'transfer_full_responder_http_tx 262205', 'transfer_side_mismatch'),
            # Both sides claim wrong SHA-256 or wrong length
            (b'transfer_cutoff_outcome truncated', b'transfer_cutoff_outcome completed', 'unexpected_value'),
            (b'transfer_cutoff_client_sha256_match 0', b'transfer_cutoff_client_sha256_match 1', 'unexpected_transfer_metric'),
            (b'transfer_cutoff_responder_truncated 1', b'transfer_cutoff_responder_truncated 0', 'unexpected_transfer_metric'),
            (b'transfer_corrupt_outcome corrupted', b'transfer_corrupt_outcome completed', 'unexpected_value'),
            (b'transfer_corrupt_client_sha256_match 0', b'transfer_corrupt_client_sha256_match 1', 'unexpected_transfer_metric'),
            (b'transfer_full_responder_conns 1', b'transfer_full_responder_conns 2', 'unexpected_transfer_metric'),
            (b'transfer_full_responder_proxy_rx 142', b'transfer_full_responder_proxy_rx 117', 'unexpected_transfer_metric'),
            (b'transfer_full_responder_proxy_rx 142', b'transfer_full_responder_proxy_rx 4097', 'unexpected_transfer_metric'),
            (b'transfer_full_responder_proxy_tx 39', b'transfer_full_responder_proxy_tx 38', 'unexpected_transfer_metric'),
            (b'transfer_full_client_header_rx 62', b'transfer_full_client_header_rx 61', 'unexpected_transfer_metric'),
            (b'transfer_full_client_sha256 ' + FULL_SHA, b'transfer_full_client_sha256 not_hex', 'invalid_transfer_sha256'),
            (b'direct_before unreachable', b'direct_before reachable', 'unexpected_value'),
            (b'direct_after unreachable', b'direct_after reachable', 'unexpected_value'),
            (b'route_tun 1', b'route_tun 0', 'unexpected_value'),
            (b'no_direct_listener 1', b'no_direct_listener 0', 'unexpected_value'),
            (b'cleanup_listeners none', b'cleanup_listeners active', 'unexpected_value'),
        ):
            self.refused(capture(TRANSFER_CHECK).replace(target, replacement), code=code)

        # Both client and responder reporting the corrupt SHA on full/recovery must fail SHA check.
        both_bad_full = [
            (b'transfer_full_client_sha256 ' + bad_sha if r == b'transfer_full_client_sha256 ' + FULL_SHA
             else b'transfer_full_responder_sha256 ' + bad_sha if r == b'transfer_full_responder_sha256 ' + FULL_SHA
             else r)
            for r in TRANSFER_CHECK
        ]
        self.refused(capture(both_bad_full), code='transfer_sha256_mismatch')

        both_bad_cutoff = [
            (b'transfer_cutoff_client_sha256 ' + bad_sha if r == b'transfer_cutoff_client_sha256 ' + CUTOFF_SHA
             else b'transfer_cutoff_responder_sha256 ' + bad_sha if r == b'transfer_cutoff_responder_sha256 ' + CUTOFF_SHA
             else r)
            for r in TRANSFER_CHECK
        ]
        self.refused(capture(both_bad_cutoff), code='transfer_sha256_mismatch')

        # TUN counters smaller than HTTP exchange + 40 B framing must fail.
        for target, replacement in (
            (b'rx_transfer_full_end 270100', b'rx_transfer_full_end 262345'),  # delta 262245 < 262206 + 40
            (b'tx_transfer_full_end 8200', b'tx_transfer_full_end 297'),       # delta 97 < 58 + 40
            (b'rx_transfer_cutoff_end 287100', b'rx_transfer_cutoff_end 286585'),  # delta 16485 < 16446 + 40
            (b'tx_transfer_recovery_end 25400', b'tx_transfer_recovery_end 17501'),  # delta 101 < 62 + 40
        ):
            self.refused(capture(TRANSFER_CHECK).replace(target, replacement), code='tun_below_http_exchange')

        # Stalled and decreased TUN counters must fail.
        self.refused(capture(TRANSFER_CHECK).replace(b'rx_transfer_full_end 270100', b'rx_transfer_full_end 100'),
                     code='counter_stalled')
        self.refused(capture(TRANSFER_CHECK).replace(b'tx_transfer_cutoff_end 9400', b'tx_transfer_cutoff_end 8200'),
                     code='counter_stalled')
        self.refused(capture(TRANSFER_CHECK).replace(b'rx_transfer_recovery_end 827100', b'rx_transfer_recovery_end 557099'),
                     code='counter_decreased')

    def test_both_peers_agreeing_cannot_override_payload_or_stage(self):
        raw = capture(TRANSFER_CHECK)
        for stage, digest, body in ((b'full', FULL_SHA, 262144), (b'cutoff', CUTOFF_SHA, 16384),
                                    (b'corrupt', CORRUPT_SHA, 262144), (b'recovery', FULL_SHA, 262144)):
            prefix = b'transfer_' + stage + b'_'
            replacement = CORRUPT_SHA if digest == FULL_SHA else FULL_SHA
            bad = raw
            for peer in (b'client_sha256 ', b'responder_sha256 '):
                bad = bad.replace(prefix + peer + digest, prefix + peer + replacement)
            self.refused(bad, code='transfer_sha256_mismatch')

            bad = raw
            for field, measured in ((b'client_body_rx ', body), (b'responder_body_tx ', body),
                                    (b'client_http_rx ', body + 62), (b'responder_http_tx ', body + 62)):
                bad = bad.replace(prefix + field + str(measured).encode(),
                                  prefix + field + str(measured - 1).encode())
            self.refused(bad, code='unexpected_transfer_metric')
            key = prefix + b'client_elapsed_ms '
            elapsed = next(line for line in TRANSFER_CHECK if line.startswith(key))
            self.refused(raw.replace(elapsed, key + b'15001'), code='transfer_deadline_exceeded')
            self.refused(raw.replace(elapsed, key + b'18446744073709551616'), code='invalid_transfer_metric')
            self.refused(raw.replace(elapsed, b'fail PRIVATE'), code='guest_failure')

    def test_prefixes_foreign_runs_and_late_errors_never_verify(self):
        for index in range(len(TRANSFER_CHECK)):
            self.refused(capture(TRANSFER_CHECK[:index]), code='incomplete')
        complete = capture(TRANSFER_CHECK)
        self.refused(complete[:-1], code='invalid_record')
        self.refused(complete + capture(TRANSFER_CHECK), code='unexpected_metric')
        self.refused(complete + PREFIX + b'fail PRIVATE\n', code='guest_failure')
        tail = capture(TRANSFER_CHECK[-1:]).replace(NONCE.encode(), b'0' * 32)
        self.refused(capture(TRANSFER_CHECK[:-1]) + tail, code='wrong_run')
        # A previous full response cannot serve as the final fresh request.
        bad = complete
        for field in (b'client_http_tx ', b'responder_http_rx '):
            key = b'transfer_recovery_' + field
            bad = bad.replace(key + b'62', key + b'58')
        self.refused(bad, code='unexpected_transfer_metric')

    def test_mode_isolation_and_cli_exit_codes(self):
        raw = capture(TRANSFER_CHECK)
        for kwargs in (
            {},
            {'firewall': True},
            {'firewall_ipv4_legacy': True},
            {'firewall_tcp_legacy': True},
            {'tun_legacy': True},
            {'recovery': True},
            {'udp_check': True},
            {'transfer_check': True, 'firewall': True},
            {'transfer_check': True, 'recovery': True},
            {'transfer_check': True, 'udp_check': True},
            {'transfer_check': 'true'},
        ):
            self.assertFalse(console.verify_console(raw, NONCE, **kwargs)['experiment_complete'])

        for foreign in (LEGACY_RECORDS, PER_EXIT_RECORDS, CRASH, FIREWALL_LEGACY, TCP_LEGACY, RECOVERY, UDP_CHECK):
            self.refused(capture(foreign))

        path = self.root / 'PRIVATE.bin'

        def run_cli(argv, expected_rc):
            proc = subprocess.run(
                [sys.executable, '-B', str(SCRIPT), *argv],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
            )
            self.assertEqual(proc.returncode, expected_rc)
            self.assertFalse(proc.stderr)
            self.assert_private(proc.stdout.decode('utf-8'))
            return json.loads(proc.stdout)

        path.write_bytes(raw)
        self.assertEqual(run_cli(['--transfer-check', '--nonce', NONCE, str(path)], 0), EXPECTED)
        self.assertFalse(run_cli(['--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--udp-check', '--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--recovery', '--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--firewall', '--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--transfer-check', '--udp-check', '--nonce', NONCE, str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--transfer-check', '--nonce', 'PRIVATE', str(path)], 2)['experiment_complete'])
        self.assertFalse(run_cli(['--transfer-check', '--nonce', NONCE, str(self.root / 'missing')], 2)['experiment_complete'])

        path.write_bytes(raw.replace(b'if_after_recovery 107', b'if_after_recovery 108'))
        changed = run_cli(['--transfer-check', '--nonce', NONCE, str(path)], 1)
        self.assertEqual(changed['code'], 'changed')
        self.assertIs(changed['experiment_complete'], True)
        self.assertIs(changed['transfer_check_verified'], False)
        self.assertIs(changed['tun_continuous'], False)


class TransferCheckPrepareAndBuildTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_deterministic_payload_digests_files_and_mutual_exclusion(self):
        full = prepare.transfer_payload_bytes()
        cutoff = prepare.transfer_payload_bytes(prepare.TRANSFER_CUTOFF_BYTES)
        corrupt = prepare.transfer_payload_bytes(corrupt_last_byte=True)
        self.assertEqual(len(full), 262144)
        self.assertEqual(len(cutoff), 16384)
        self.assertEqual(len(corrupt), 262144)
        self.assertEqual(full[:16384], cutoff)
        self.assertEqual(full[:-1], corrupt[:-1])
        self.assertEqual(full[-1] ^ 0x01, corrupt[-1])
        self.assertEqual(hashlib.sha256(full).hexdigest(), prepare.TRANSFER_FULL_SHA256)
        self.assertEqual(hashlib.sha256(cutoff).hexdigest(), prepare.TRANSFER_CUTOFF_SHA256)
        self.assertEqual(hashlib.sha256(corrupt).hexdigest(), prepare.TRANSFER_CORRUPT_SHA256)
        for bad_size in (-1, 262145, '262144'):
            with self.assertRaises(ValueError):
                prepare.transfer_payload_bytes(bad_size)

        token = 'a' * 32
        password = 'b' * 32
        files = prepare.transfer_check_files(token, password)
        self.assertEqual(
            set(files),
            {
                'config.json', 'provider-transfer.json', 'basic',
                'transfer-expected-sha256', 'transfer-check-lab',
            },
        )
        cfg = json.loads(files['config.json'])
        self.assertEqual(cfg['external-controller'], '127.0.0.1:0')
        self.assertEqual(cfg['secret'], token)
        self.assertEqual(cfg['tun']['device'], 'pwbtest0')
        self.assertIn('IP-CIDR,192.0.2.1/32,Personal,no-resolve', cfg['rules'])

        entry, = json.loads(files['provider-transfer.json'])['proxies']
        self.assertEqual(entry['name'], 'lab-transfer')
        self.assertEqual(entry['type'], 'http')
        self.assertEqual(entry['server'], '127.0.0.1')
        self.assertEqual(entry['port'], 19885)
        self.assertIs(entry['tls'], False)
        self.assertEqual(files['basic'], base64.b64encode(('fixture:' + password).encode('ascii')))
        self.assertEqual(len(files['basic']), 56)
        self.assertEqual(files['transfer-expected-sha256'], FULL_SHA)

        with self.assertRaisesRegex(ValueError, '^invalid_lab_credentials$'):
            prepare.transfer_check_files('bad', password)

        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, firewall=self.root, transfer_check=True)
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, recovery=self.root, transfer_check=True)
        with self.assertRaisesRegex(ValueError, 'mutually exclusive'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, udp_check=True, transfer_check=True)
        with self.assertRaisesRegex(ValueError, 'bool'):
            prepare.prepare(self.root, self.root / 'core.gz', self.root, transfer_check='yes')

        cli_err = subprocess.run(
            [
                sys.executable, '-B', str(SCRIPT.with_name('prepare.py')),
                '--boot', str(self.root), '--archive', str(self.root / 'core.gz'),
                '--parent', str(self.root), '--udp-check', '--transfer-check',
            ],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
        )
        self.assertNotEqual(cli_err.returncode, 0)
        self.assertIn(b'not allowed with argument', cli_err.stderr)

    @unittest.skipUnless(
        os.path.exists('/usr/bin/clang') and os.path.exists('/opt/homebrew/bin/ld.lld'),
        'cross-build tools required',
    )
    def test_cross_compiles_static_aarch64_elf_without_executing(self):
        binary = prepare.transfer_check_helper()
        self.assertGreater(len(binary), 64)
        self.assertEqual(binary[:4], b'\x7fELF')
        self.assertEqual(binary[4], 2)
        self.assertEqual(binary[5], 1)
        e_type, e_machine = struct.unpack_from('<HH', binary, 16)
        self.assertEqual(e_type, 2)
        self.assertEqual(e_machine, 183)
        self.assertNotIn(b'ld-musl', binary)

    @unittest.skipUnless(os.name == 'posix', 'guest packaging needs POSIX paths')
    def test_prepare_transfer_check_packages_overlay_with_executable_helper(self):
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

        pins = {
            'vmlinuz-virt': hashlib.sha256(kernel).hexdigest(),
            'initramfs-virt': hashlib.sha256(base_gz).hexdigest(),
            'modloop-virt': hashlib.sha256(modloop).hexdigest(),
            'Image': hashlib.sha256(image).hexdigest(),
        }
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

        captured = {}
        real_build = prepare.build

        def spy_build(base, files, executable=()):
            captured['files'] = dict(files)
            captured['executable'] = tuple(executable)
            return real_build(base, files, executable=executable)

        with (
            patch.object(prepare, 'PINS', pins),
            patch.object(prepare, 'transfer_check_helper', return_value=b'synthetic-transfer-check-helper'),
            patch.object(prepare, 'build', side_effect=spy_build),
            patch.object(Path, 'read_text', fake_read_text),
        ):
            folder = prepare.prepare(boot, archive, self.root, transfer_check=True)

        self.assertTrue((folder / 'Image').is_file())
        self.assertTrue((folder / 'tests.cpio.gz').is_file())
        self.assertEqual(len((folder / 'nonce').read_text()), 32)
        for key in (
            'run/pwb/transfer-check-lab',
            'run/pwb/transfer-check-helper',
            'run/pwb/provider-transfer.json',
            'run/pwb/basic',
            'run/pwb/transfer-expected-sha256',
        ):
            self.assertIn(key, captured['files'])
        for excluded in ('run/pwb/firewall-lab', 'run/pwb/recovery-lab', 'run/pwb/udp-check-lab'):
            self.assertNotIn(excluded, captured['files'])
        self.assertEqual(set(captured['executable']), {'init', 'run/pwb/core', 'run/pwb/transfer-check-helper'})

        blob = (folder / 'tests.cpio.gz').read_bytes()
        padded_len = len(base_gz) + (-len(base_gz) % 4)
        overlay = gzip.decompress(blob[padded_len:])
        self.assertIn(b'run/pwb/transfer-check-helper', overlay)
        self.assertIn(b'run/pwb/transfer-check-lab', overlay)


@unittest.skipUnless(os.name == 'posix', 'guest shell helpers require a POSIX shell')
class TransferCheckGuestScriptTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.init_src = SCRIPT.with_name('guest-init').read_text(encoding='ascii')
        self.lab_src = SCRIPT.with_name('transfer-check-lab').read_text(encoding='ascii')
        self.c_src = SCRIPT.with_name('transfer-check-helper.c').read_text(encoding='ascii')

    def test_shell_syntax_hooks_and_helper_source_invariants(self):
        for name in ('guest-init', 'transfer-check-lab'):
            proc = subprocess.run(
                ['/bin/sh', '-n', str(SCRIPT.with_name(name))],
                capture_output=True, stdin=subprocess.DEVNULL, timeout=5,
            )
            self.assertEqual(proc.returncode, 0, name)
            self.assertEqual(proc.stdout + proc.stderr, b'', name)

        rec_prep = self.init_src.index('if [ -f ./recovery-lab ]; then')
        fw_prep = self.init_src.index('elif [ -f ./firewall-lab ]; then')
        udp_prep = self.init_src.index('elif [ -f ./udp-check-lab ]; then')
        tr_prep = self.init_src.index('elif [ -f ./transfer-check-lab ]; then')
        tr_exec = self.init_src.index('if [ "$transfer_check_lab" = 1 ]; then\n    transfer_run')
        first_member = self.init_src.index('check_member a b || fail first')
        self.assertLess(rec_prep, fw_prep)
        self.assertLess(fw_prep, udp_prep)
        self.assertLess(udp_prep, tr_prep)
        self.assertLess(tr_exec, first_member)

        for marker in (
            'sys_getppid() != 1',
            '/run/pwb/transfer-check-lab',
            '127, 0, 0, 1',
            '192, 0, 2, 1',
            'CLOCK_MONOTONIC',
            'MSG_NOSIGNAL',
            'SO_REUSEADDR',
        ):
            self.assertIn(marker, self.c_src)

    def test_authorization_and_response_framing_are_bounded(self):
        # The mandatory CONNECT lines alone account for the parser's lower bound.
        credentials = base64.b64encode(b'fixture:' + b'a' * 32)
        header = b'Proxy-Authorization: Basic ' + credentials + b'\r\n'
        self.assertEqual(len(header), 85)
        self.assertEqual(len(b'CONNECT 192.0.2.1:80 HTTP/1.1\r\n' + header + b'\r\n'), 118)
        self.assertIn('proxy_auth[sizeof prefix - 1 + BASIC_LEN + 2]', self.c_src)
        self.assertIn('proxy_auth, sizeof proxy_auth)', self.c_src)
        self.assertNotIn('proxy_auth[pa_pos] =', self.c_src)
        self.assertIn('proto_err || !got_headers || !eof', self.c_src)
        self.assertNotIn('r == -ECONNRESET', self.c_src)

    def test_transfer_no_direct_target_and_no_listeners_parsers(self):
        fn_target = self.lab_src[
            self.lab_src.index('transfer_no_direct_target() {'):self.lab_src.index('transfer_no_listeners() {')
        ]
        fn_none = self.lab_src[
            self.lab_src.index('transfer_no_listeners() {'):self.lab_src.index('transfer_responder_listening() {')
        ]
        fn_target = fn_target.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6')
        fn_target = fn_target.replace('ip addr show', 'cat ./addrs')
        fn_none = fn_none.replace('/proc/net/tcp /proc/net/tcp6', './tcp ./tcp6')
        fn_none = fn_none.replace('/proc/net/udp /proc/net/udp6', './udp ./udp6')
        self.assertNotIn('/proc/', fn_target + fn_none)

        hdr = '  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt uid timeout inode\n'
        lo_tcp_listen = '  0: 0100007F:4DAD 00000000:0000 0A 0 0 0 0 0 100 1\n'
        lo_tcp_est = '  0: 0100007F:4DAD 0100007F:9999 01 0 0 0 0 0 100 1\n'
        target_sock = '  0: 010200C0:0050 00000000:0000 0A 0 0 0 0 0 101 1\n'
        any_port80 = '  0: 00000000:0050 00000000:0000 0A 0 0 0 0 0 101 1\n'
        udp_other = '  0: 0100007F:1234 00000000:0000 07 0 0 0 0 0 102 1\n'

        for addrs, tcp4, tcp6, accepted in (
            ('inet 127.0.0.1/8\n', hdr, hdr, True),
            ('inet 127.0.0.1/8\n', hdr + lo_tcp_listen, hdr, True),
            ('inet 192.0.2.1/32\n', hdr, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + target_sock, hdr, False),
            ('inet 127.0.0.1/8\n', hdr + any_port80, hdr, False),
            ('inet 127.0.0.1/8\n', hdr, hdr + target_sock, False),
            ('inet 127.0.0.1/8\n', 'corrupt\n', hdr, False),
        ):
            (self.root / 'addrs').write_text(addrs)
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(tcp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_target + '\ntransfer_no_direct_target\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(proc.returncode == 0, accepted)
            self.assertEqual(proc.stdout + proc.stderr, b'')

        for tcp4, tcp6, udp4, udp6, accepted in (
            (hdr, hdr, hdr, hdr, True),
            (hdr + lo_tcp_est, hdr, hdr, hdr, True),
            (hdr + lo_tcp_listen, hdr, hdr, hdr, False),
            (hdr, hdr + lo_tcp_listen, hdr, hdr, False),
            (hdr, hdr, hdr + udp_other, hdr, False),
            (hdr, hdr, hdr, hdr + udp_other, False),
        ):
            (self.root / 'tcp').write_text(tcp4)
            (self.root / 'tcp6').write_text(tcp6)
            (self.root / 'udp').write_text(udp4)
            (self.root / 'udp6').write_text(udp6)
            proc = subprocess.run(
                ['/bin/sh', '-c', fn_none + '\ntransfer_no_listeners\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(proc.returncode == 0, accepted)
            self.assertEqual(proc.stdout + proc.stderr, b'')

    def test_meter_parsers_reject_missing_non_numeric_bad_sha_and_multiline_files(self):
        meters = self.lab_src[
            self.lab_src.index('transfer_is_u64() {'):self.lab_src.index('transfer_prepare() {')
        ]
        good_sha = prepare.TRANSFER_FULL_SHA256
        for fn, valid, bad_list in (
            (
                'transfer_read_client_meter',
                f'completed 58 262206 62 262144 262144 1 412 {good_sha}\n',
                [
                    '',
                    f'bogus 58 262206 62 262144 262144 1 412 {good_sha}\n',
                    f'completed 58 262206 62 262144 262144 1 412\n',
                    f'completed 58 262206 62 262144 262144 1 412 {good_sha} extra\n',
                    f'completed 58 x 62 262144 262144 1 412 {good_sha}\n',
                    f'completed 58 262206 62 262144 262144 2 412 {good_sha}\n',
                    f'completed 58 262206 62 262144 262144 1 412 {good_sha[:-1]}\n',
                    f'completed 58 262206 62 262144 262144 1 412 {good_sha.upper()}\n',
                    f'completed 58 262206 62 262144 262144 1 412 {good_sha}\n' * 2,
                ],
            ),
            (
                'transfer_read_responder_meter',
                f'1 142 39 58 262206 262144 262144 0 {good_sha}\n',
                [
                    '',
                    f'1 142 39 58 262206 262144 262144 0\n',
                    f'1 142 39 58 262206 262144 262144 0 {good_sha} 9\n',
                    f'1 142 x 58 262206 262144 262144 0 {good_sha}\n',
                    f'1 142 39 58 262206 262144 262144 2 {good_sha}\n',
                    f'1 142 39 58 262206 262144 262144 0 {good_sha[:-1]}z\n',
                ],
            ),
        ):
            (self.root / 'meter').write_text(valid)
            ok = subprocess.run(
                ['/bin/sh', '-c', f'{meters}\n{fn} meter\n'],
                cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
            )
            self.assertEqual(ok.returncode, 0)
            for bad in bad_list:
                (self.root / 'meter').write_text(bad)
                fail_proc = subprocess.run(
                    ['/bin/sh', '-c', f'{meters}\n{fn} meter\n'],
                    cwd=self.root, capture_output=True, stdin=subprocess.DEVNULL,
                    timeout=SHELL_FIXTURE_TIMEOUT, env={'PATH': '/usr/bin:/bin'},
                )
                self.assertNotEqual(fail_proc.returncode, 0)
