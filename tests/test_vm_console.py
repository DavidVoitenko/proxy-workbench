"""Synthetic console transcripts only. No virtual machine or guest tools required."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.offline_guard import offline_network


SCRIPT = Path(__file__).resolve().parents[1] / 'packaging' / 'vm_lab' / 'verify_console.py'
spec = importlib.util.spec_from_file_location('verify_console', SCRIPT)
console = importlib.util.module_from_spec(spec)
spec.loader.exec_module(console)

NONCE = '0123456789abcdef' * 2
PREFIX = b'PWBTEST/1 ' + NONCE.encode() + b' '
RECORDS = (
    b'arch aarch64', b'kernel 6.12.31-PRIVATE-virt', b'offline 1', b'tun_dev 1',
    b'pid_start 43702', b'if_start 107', b'auth 401', b'provider_before 1', b'provider_after 1',
    b'if_after_provider 107', b'pid_after_provider 43702', b'if_after_reload 107',
    b'pid_after_reload 43702', b'udp_dns_reject 1', b'udp_443_reject 1',
    b'tcp_dns_reject 1', b'provider_attempts 0', b'ipv6 rejected', b'delivered 3',
    b'socks_bad_password rejected', b'socks_auth accepted', b'socks_delivered 1',
    b'cleanup 1', b'done 1',
)


def capture(records=RECORDS, end=b'\n'):
    return b''.join(PREFIX + record + end for record in records)


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def rejected(self, raw, nonce=NONCE):
        report = console.verify_console(raw, nonce)
        self.assertIs(report['experiment_complete'], False)
        self.assertIsNone(report['tun_continuous'])
        self.assertIsNone(report['process_continuous'])
        self.assert_private(json.dumps(report))

    def assert_private(self, output):
        for marker in ('PRIVATE', NONCE, '43702', '107', '6.12.31', 'PWBTEST', 'aarch64'):
            self.assertNotIn(marker, output)

    def test_console_noise_and_both_line_endings(self):
        noise = b'\xff\x00 PRIVATE login:\r\n'
        raw = noise + capture(RECORDS[:6]) + noise + capture(RECORDS[6:], b'\r\n') + noise
        self.assertEqual(console.verify_console(raw, NONCE),
                         dict(code='stable', experiment_complete=True,
                              tun_continuous=True, process_continuous=True))

    def test_independent_continuity_at_each_checkpoint(self):
        for name in (b'if_start', b'pid_start', b'if_after_provider', b'pid_after_provider',
                     b'if_after_reload', b'pid_after_reload'):
            with self.subTest(name=name):
                lines = [name + b' 23' if row.startswith(name + b' ') else row for row in RECORDS]
                report = console.verify_console(capture(lines), NONCE)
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
            elif name == b'provider_attempts':
                invalid = (b'-1', b'1', b'2', b'00', b'not_checked')
            elif name == b'kernel':
                invalid = (b'', b'unknown', b'6.12.0/PRIVATE', b'6.12.0' + b'x' * 65)
            else:
                invalid = (b'0', b'true', b'200', b'PRIVATE')
            for value in invalid:
                with self.subTest(metric=name, value=value):
                    self.rejected(capture().replace(PREFIX + row, PREFIX + name + b' ' + value))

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

        args = ['--nonce', NONCE, path]
        run(args, 2)
        run(['--nonce', NONCE, directory], 2)
        run(['--nonce', 'PRIVATE', path], 2)
        run(['--PRIVATE', *args], 2)
        changed = capture().replace(b'if_after_reload 107', b'if_after_reload 9')
        changed = changed.replace(b'pid_after_provider 43702', b'pid_after_provider 51')
        for raw, status in ((capture(), 0), (changed, 1),
                            (capture(RECORDS[:-1]), 2), (PREFIX + b'fail PRIVATE\n', 2)):
            path.write_bytes(raw)
            self.assertEqual(run(args, status), console.verify_console(raw, NONCE))
