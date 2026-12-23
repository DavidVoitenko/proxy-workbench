"""Archived aggregate TUN transcripts. Per-exit receipts live in test_vm_per_exit."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.support.offline_guard import offline_network


# Guard shell fixtures against hangs. These start several local POSIX utilities
# per invocation and do not measure protocol or production VM time limits.
SHELL_FIXTURE_TIMEOUT = 30
SCRIPT = Path(__file__).resolve().parents[2] / 'packaging' / 'vm_lab' / 'verify_console.py'
spec = importlib.util.spec_from_file_location('verify_console', SCRIPT)
console = importlib.util.module_from_spec(spec)
spec.loader.exec_module(console)

NONCE = '0123456789abcdef' * 2
PREFIX = b'PWBTEST/1 ' + NONCE.encode() + b' '
RECORDS = (
    b'arch aarch64', b'kernel 6.12.31-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'pid_start 43702', b'if_start 107', b'controller_start verified', b'auth 401',
    b'rx_start 100', b'tx_start 200', b'rx_a 400', b'tx_a 600', b'provider_before 1',
    b'rx_provider 400', b'tx_provider 600', b'rx_b 720', b'tx_b 950', b'provider_after 1',
    b'if_after_provider 107', b'pid_after_provider 43702', b'controller_provider verified',
    b'rx_reload 720', b'tx_reload 950', b'rx_probes 720', b'tx_probes 2800',
    b'rx_c 1200', b'tx_c 3200', b'if_after_reload 107',
    b'pid_after_reload 43702', b'controller_reload verified', b'udp_dns_reject 1', b'udp_443_reject 1',
    b'tcp_dns_reject 1', b'provider_attempts 0', b'ipv6 rejected', b'delivered 3',
    b'rx_socks_bad_start 1200', b'tx_socks_bad_start 3200',
    b'rx_socks_bad_end 1200', b'tx_socks_bad_end 3400', b'socks_bad_password rejected',
    b'rx_socks_good_start 1200', b'tx_socks_good_start 3400',
    b'rx_socks_good_end 1567', b'tx_socks_good_end 3889', b'socks_auth accepted', b'socks_delivered 1',
    b'if_after_socks 107', b'pid_after_socks 43702', b'controller_socks verified', b'cleanup 1', b'done 1',
)


def capture(records=RECORDS, end=b'\n'):
    return b''.join(PREFIX + record + end for record in records)


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def rejected(self, raw, nonce=NONCE):
        report = console.verify_console(raw, nonce, tun_legacy=True)
        self.assertIs(report['experiment_complete'], False)
        self.assertIsNone(report['tun_continuous'])
        self.assertIsNone(report['process_continuous'])
        self.assertEqual(set(report), {'code', 'experiment_complete', 'tun_continuous', 'process_continuous'})
        self.assert_private(json.dumps(report))
        return report['code']

    def assert_private(self, output):
        for marker in ('PRIVATE', NONCE, '43702', '107', '6.12.31', 'PWBTEST', 'aarch64'):
            self.assertNotIn(marker, output)

    def test_console_noise_and_both_line_endings(self):
        noise = b'\xff\x00 PRIVATE login:\r\n'
        raw = noise + capture(RECORDS[:6]) + noise + capture(RECORDS[6:], b'\r\n') + noise
        self.assertEqual(console.verify_console(raw, NONCE, tun_legacy=True),
                         dict(code='stable', experiment_complete=True,
                              tun_continuous=True, process_continuous=True, guest_controller_verified=True,
                              guest_tun_rx_bytes=1467, guest_tun_tx_bytes=3689))

    def test_independent_continuity_at_each_checkpoint(self):
        for name in (b'if_start', b'pid_start', b'if_after_provider', b'pid_after_provider',
                     b'if_after_reload', b'pid_after_reload', b'if_after_socks', b'pid_after_socks'):
            with self.subTest(name=name):
                lines = [name + b' 23' if row.startswith(name + b' ') else row for row in RECORDS]
                report = console.verify_console(capture(lines), NONCE, tun_legacy=True)
                self.assertEqual(report, dict(code='changed', experiment_complete=True,
                                              tun_continuous=name.startswith(b'pid_'),
                                              process_continuous=name.startswith(b'if_')))

    def test_every_metric_required_exactly_once_and_in_order(self):
        for index in range(len(RECORDS)):
            with self.subTest(index=index):
                self.rejected(capture(RECORDS[:index]))
                self.rejected(capture(RECORDS[:index] + RECORDS[index + 1:]))
                self.rejected(capture(RECORDS[:index + 1] + RECORDS[index:]))
                if index:
                    swapped = list(RECORDS)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.rejected(capture(swapped))

    def test_wrong_nonce_ambiguous_interrupted_and_failed_runs(self):
        raw = capture()
        other = raw.replace(NONCE.encode(), b'0' * 32)
        for malformed in (raw + other, other + raw, raw + raw, raw[:-1], raw + PREFIX,
                          raw + PREFIX + b'fail PRIVATE\n', PREFIX + b'fail PRIVATE\n' + raw,
                          raw + PREFIX + b'passed 1\n', raw.replace(b'PWBTEST/1', b'PWBTEST/2', 1),
                          raw.replace(PREFIX, PREFIX + b' ', 1), b'PRIVATE ' + raw,
                          raw.replace(b'\n', b'\r'), raw.replace(b'\n', b'\r\r\n'),
                          raw.replace(b'\n', b'\x00\n', 1), raw.replace(b' ', b'\t', 1)):
            self.rejected(malformed)
        for nonce in (None, '', NONCE.upper(), NONCE[:-1], 'z' * 32, NONCE + '\n'):
            self.rejected(raw, nonce)
        self.rejected(raw + b'\n' * console.MAX_BYTES)
        self.rejected('PRIVATE')

    def test_guest_must_report_the_expected_experiment(self):
        for row in RECORDS:
            name, _ = row.split()
            if name.startswith((b'if_', b'pid_')):
                invalid = (b'-1', b'+1', b'0', b'01', b'1.0', b'2147483648', b'5' * 200)
            elif name.startswith((b'rx_', b'tx_')):
                invalid = (b'', b'-1', b'+1', b'00', b'01', b'1.0', b'1e9', b'1_000', b'PRIVATE',
                           b'18446744073709551616', b'9' * 20, b'1' * 21, b'5' * 200)
            elif name == b'provider_attempts':
                invalid = (b'-1', b'1', b'2', b'00', b'not_checked')
            elif name == b'kernel':
                invalid = (b'', b'unknown', b'6.12.0/PRIVATE', b'6.12.0' + b'x' * 65)
            else:
                invalid = (b'0', b'true', b'200', b'PRIVATE')
            for value in invalid:
                with self.subTest(metric=name, value=value):
                    self.rejected(capture().replace(PREFIX + row, PREFIX + name + b' ' + value))

    def test_counter_reset_and_missing_traffic_in_either_direction(self):
        for direction in (b'rx_', b'tx_'):
            last = None
            for record in RECORDS:
                if not record.startswith(direction):
                    continue
                name, value = record.split()
                stage = name[len(direction):]
                if last is not None:
                    rollback = capture().replace(record, name + b' ' + str(last - 1).encode())
                    self.assertEqual(self.rejected(rollback), 'counter_decreased')
                    if (stage in (b'a', b'b', b'c', b'socks_good_end')
                            or direction == b'tx_' and stage in (b'probes', b'socks_bad_end')):
                        stalled = capture().replace(record, name + b' ' + str(last).encode())
                        self.assertEqual(self.rejected(stalled), 'counter_stalled')
                last = int(value)

    def test_unsigned_range_and_exact_integer_deltas(self):
        zero = capture().replace(b'rx_start 100', b'rx_start 0').replace(b'tx_start 200', b'tx_start 0')
        report = console.verify_console(zero, NONCE, tun_legacy=True)
        self.assertEqual((report['guest_tun_rx_bytes'], report['guest_tun_tx_bytes']), (1567, 3889))
        maximum = (1 << 64) - 1
        records = []
        for record in RECORDS:
            if record.startswith((b'rx_', b'tx_')):
                name, value = record.split()
                final = 1567 if name.startswith(b'rx_') else 3889
                record = name + b' ' + str(maximum - final + int(value)).encode()
            records.append(record)
        self.assertEqual(console.verify_console(capture(records), NONCE, tun_legacy=True),
                         console.verify_console(capture(), NONCE, tun_legacy=True))
        for invalid in (b'18446744073709551616', b'0x10', b'99999999999999999999999'):
            self.assertEqual(self.rejected(capture().replace(b'tx_start 200', b'tx_start ' + invalid)),
                             'invalid_counter')

    @unittest.skipUnless(os.name == 'posix', 'guest byte reader requires a POSIX shell')
    def test_guest_reader_uses_decimal_text_and_rejects_broken_samples(self):
        # Exercise only the reader with synthetic counter files in a private folder.
        source = SCRIPT.with_name('guest-init').read_text(encoding='ascii')
        reader = source[source.index('sample_bytes() {'):source.index('api() {')]
        reader = reader.replace('/sys/class/net/pwbtest0/statistics/', './')
        self.assertNotIn('/sys/', reader)
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        command = 'note() { echo "$1 $2"; }\nfail() { exit 7; }\n' + reader + 'sample_bytes start\n'

        def run():
            return subprocess.run(['/bin/sh', '-c', command], cwd=directory, capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=SHELL_FIXTURE_TIMEOUT)

        (directory / 'rx_bytes').write_bytes(b'0\n')
        self.assertEqual(run().returncode, 7)
        (directory / 'tx_bytes').write_bytes(b'18446744073709551615\n')
        success = run()
        self.assertEqual(success.returncode, 0)
        self.assertEqual(success.stdout, b'rx_start 0\ntx_start 18446744073709551615\n')
        for malformed in (b'', b'\n', b'10', b'PRIVATE\n', b'-1\n'):
            (directory / 'rx_bytes').write_bytes(malformed)
            failure = run()
            self.assertEqual(failure.returncode, 7)
            self.assertEqual(failure.stdout, b'')

    def test_cli_status_and_redaction(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        path = directory / 'PRIVATE.bin'

        def run(args, expected):
            proc = subprocess.run([sys.executable, '-B', str(SCRIPT), *args], capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=10)
            self.assertEqual(proc.stderr, b'')
            self.assertEqual(proc.returncode, expected)
            self.assert_private(proc.stdout.decode())
            return json.loads(proc.stdout)

        args = ['--tun-legacy', '--nonce', NONCE, path]
        run(args, 2)
        run(['--nonce', NONCE, directory], 2)
        run(['--nonce', 'PRIVATE', path], 2)
        run(['--PRIVATE', *args], 2)
        changed = capture().replace(b'if_after_reload 107', b'if_after_reload 9')
        changed = changed.replace(b'pid_after_provider 43702', b'pid_after_provider 51')
        for raw, status in ((capture(), 0), (changed, 1),
                            (capture().replace(b'rx_provider 400', b'rx_provider 0'), 2),
                            (capture().replace(b'tx_socks_good_end 3889', b'tx_socks_good_end 3400'), 2),
                            (capture(RECORDS[:-1]), 2), (PREFIX + b'fail PRIVATE\n', 2)):
            path.write_bytes(raw)
            run(args[1:], 2)  # A legacy receipt must never pass the current verifier.
            self.assertEqual(run(args, status), console.verify_console(raw, NONCE, tun_legacy=True))
