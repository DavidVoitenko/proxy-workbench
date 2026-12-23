"""Synthetic guest records, local input validation and counter parsing only."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.support.offline_guard import offline_network
from tests.project.test_vm_console import SHELL_FIXTURE_TIMEOUT
from tests.project.test_vm_console import NONCE, PREFIX, RECORDS, SCRIPT, capture, console

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


LEGACY = (
    *RECORDS[:4], b'experiment firewall', b'local_before received', b'guard armed',
    *RECORDS[4:RECORDS.index(b'provider_before 1') + 1],
    b'core_exit killed', b'fallback loopback',
    b'drops_start 0', b'drops_first 2', b'drops_second 4',
    b'guard_removed 1', b'local_after received', b'cleanup 1', b'done 1',
)
TCP_LEGACY = (
    *RECORDS[:4], b'experiment firewall_dual', b'local_ip_before received',
    b'local_ip6_before received', b'guard armed',
    *RECORDS[4:RECORDS.index(b'provider_before 1') + 1],
    b'core_exit killed', b'fallback_ip loopback', b'fallback_ip6 loopback',
    b'drops_ip_start 0', b'drops_ip6_start 0',
    b'drops_ip_first 2', b'drops_ip6_first 1', b'drops_ip_second 4', b'drops_ip6_second 3',
    b'guard_removed 1', b'local_ip_after received', b'local_ip6_after received', b'cleanup 1', b'done 1',
)
CRASH = (
    *RECORDS[:4], b'experiment firewall_tcp_udp',
    b'local_ip_before received', b'local_udp_ip_before received',
    b'local_ip6_before received', b'local_udp_ip6_before received', b'guard armed',
    *RECORDS[4:RECORDS.index(b'provider_before 1') + 1],
    b'core_exit killed', b'fallback_ip loopback', b'fallback_ip6 loopback',
    b'drops_ip_start 0', b'drops_ip6_start 0', b'drops_udp_ip_start 0', b'drops_udp_ip6_start 0',
    b'drops_ip_first 2', b'drops_ip6_first 1', b'drops_udp_ip_first 1', b'drops_udp_ip6_first 1',
    b'drops_ip_second 4', b'drops_ip6_second 3', b'drops_udp_ip_second 2', b'drops_udp_ip6_second 2',
    b'guard_removed 1', b'local_ip_after received', b'local_udp_ip_after received',
    b'local_ip6_after received', b'local_udp_ip6_after received', b'cleanup 1', b'done 1',
)
OLD_RECEIPT = dict(code='firewall_verified', experiment_complete=True, guest_firewall_verified=True,
                   blocked_probes=2, local_deliveries=2, cleanup_confirmed=True)
TCP_RECEIPT = dict(OLD_RECEIPT, families=['ipv4', 'ipv6'], blocked_probes=4, local_deliveries=4)
EXPECTED = dict(TCP_RECEIPT, transports=['tcp', 'udp'], blocked_probes=8, local_deliveries=8)


class FirewallTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def refused(self, raw):
        report = console.verify_console(raw, NONCE, firewall=True)
        self.assertFalse(report['experiment_complete'])
        self.assertNotIn('guest_firewall_verified', report)
        self.assertNotIn('PRIVATE', json.dumps(report))

    def test_receipt_requires_explicit_mode_and_all_observations(self):
        self.assertEqual(console.verify_console(capture(CRASH), NONCE, firewall=True), EXPECTED)
        self.assertFalse(console.verify_console(capture(CRASH), NONCE)['experiment_complete'])
        self.assertFalse(console.verify_console(capture(CRASH), NONCE, firewall='false')['experiment_complete'])
        self.refused(capture())
        self.refused(capture(CRASH) + capture())
        self.refused(capture(CRASH).replace(NONCE.encode(), b'0' * 32))
        self.refused(capture(CRASH) + PREFIX + b'fail PRIVATE\n')
        for index in range(len(CRASH)):
            with self.subTest(index=index):
                self.refused(capture(CRASH[:index] + CRASH[index + 1:]))
                self.refused(capture(CRASH[:index + 1] + CRASH[index:]))
                if index:
                    swapped = list(CRASH)
                    swapped[index - 1], swapped[index] = swapped[index], swapped[index - 1]
                    self.refused(capture(swapped))

    def test_each_probe_requires_a_fresh_increase_and_real_controls(self):
        for row in CRASH:
            name, _ = row.split()
            if name.startswith(b'drops_'):
                for value in (b'-1', b'+1', b'00', b'9' * 10, b'1.3', b'1e2', b'PRIVATE'):
                    self.refused(capture(CRASH).replace(row, name + b' ' + value))
            elif name.startswith((b'local_', b'fallback_')) or name in (
                    b'guard', b'core_exit', b'guard_removed', b'cleanup', b'done', b'controller_start', b'provider_before'):
                self.refused(capture(CRASH).replace(row, name + b' PRIVATE'))
        for source, changed in ((b'rx_a 400', b'rx_a 100'), (b'tx_a 600', b'tx_a 100')):
            self.refused(capture(CRASH).replace(source, changed))
        for family in (b'ip', b'ip6', b'udp_ip', b'udp_ip6'):
            for stage, replacement in ((b'start', b'2'), (b'first', b'0'), (b'second', b'1'), (b'second', b'0')):
                name = b'drops_' + family + b'_' + stage
                modified = tuple(name + b' ' + replacement if row.startswith(name + b' ') else row for row in CRASH)
                self.refused(capture(modified))

    def test_legacy_requires_explicit_mode_and_cannot_verify_dual_stack(self):
        self.refused(capture(LEGACY))
        self.refused(capture(LEGACY) + capture(CRASH))
        self.assertEqual(console.verify_console(capture(LEGACY), NONCE, firewall_ipv4_legacy=True), OLD_RECEIPT)
        for raw in (capture(), capture(CRASH), capture(LEGACY).replace(b'drops_second 4', b'drops_second 2')):
            self.assertFalse(console.verify_console(raw, NONCE, firewall_ipv4_legacy=True)['experiment_complete'])
        self.assertFalse(console.verify_console(capture(LEGACY), NONCE, firewall=True,
                                                firewall_ipv4_legacy=True)['experiment_complete'])

    def test_tcp_legacy_never_verifies_udp(self):
        self.refused(capture(TCP_LEGACY))
        self.assertEqual(console.verify_console(capture(TCP_LEGACY), NONCE, firewall_tcp_legacy=True), TCP_RECEIPT)
        for raw in (capture(), capture(CRASH), capture(LEGACY), capture(TCP_LEGACY) + capture(CRASH),
                    capture(TCP_LEGACY).replace(b'drops_ip6_second 3', b'drops_ip6_second 1')):
            self.assertFalse(console.verify_console(raw, NONCE, firewall_tcp_legacy=True)['experiment_complete'])
        self.assertFalse(console.verify_console(capture(CRASH), NONCE, firewall=True,
                                                firewall_tcp_legacy=True)['experiment_complete'])
        self.assertFalse(console.verify_console(capture(TCP_LEGACY), NONCE, firewall_tcp_legacy=True,
                                                firewall_ipv4_legacy=True)['experiment_complete'])

    def test_one_datagram_per_attempt_and_family(self):
        for prefix in (b'drops_udp_ip_', b'drops_udp_ip6_'):
            for stage, expected in ((b'start', 0), (b'first', 1), (b'second', 2)):
                for bad in (expected + 1, expected + 5, max(0, expected - 1)):
                    if bad != expected:
                        key = prefix + stage + b' '
                        self.refused(capture(CRASH).replace(key + str(expected).encode(), key + str(bad).encode()))

    def test_zero_baselines_and_tcp_retransmissions_are_independent(self):
        # A retry can increase a family's counter more than once for one probe.
        raw = capture(CRASH).replace(b'drops_ip_first 2', b'drops_ip_first 1')
        raw = raw.replace(b'drops_ip_second 4', b'drops_ip_second 3')
        raw = raw.replace(b'drops_ip6_second 3', b'drops_ip6_second 2')
        self.assertEqual(console.verify_console(raw, NONCE, firewall=True), EXPECTED)
        for family in (b'ip', b'ip6'):
            prefix = b'drops_' + family + b'_'
            increasing = raw.replace(prefix + b'first 1', prefix + b'first 7')
            increasing = increasing.replace(prefix + b'second 3', prefix + b'second 9')
            increasing = increasing.replace(prefix + b'second 2', prefix + b'second 9')
            self.assertEqual(console.verify_console(increasing, NONCE, firewall=True), EXPECTED)
            self.refused(increasing.replace(prefix + b'start 0', prefix + b'start 1'))
            self.refused(increasing.replace(prefix + b'second 9', prefix + b'second 7'))
            self.refused(increasing.replace(prefix + b'second 9', prefix + b'second 6'))

    def test_cli_separates_crash_and_normal_reports(self):
        path = self.root / 'PRIVATE.bin'
        new, old, tcp = ['--firewall'], ['--firewall-ipv4-legacy'], ['--firewall-tcp-legacy']
        for records, mode, status in ((CRASH, new, 0), (CRASH, old, 2), (CRASH, [], 2), (CRASH, tcp, 2),
                                      (TCP_LEGACY, tcp, 0), (TCP_LEGACY, new, 2), (TCP_LEGACY, new + tcp, 2),
                                      (LEGACY, old, 0), (LEGACY, new, 2), (LEGACY, new + old, 2)):
            path.write_bytes(capture(records))
            result = subprocess.run([sys.executable, '-B', str(SCRIPT), *mode, '--nonce', NONCE, path],
                                    stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, status)
            self.assertFalse(result.stderr)
            if status == 0:
                expected = EXPECTED if mode == new else TCP_RECEIPT if mode == tcp else OLD_RECEIPT
                self.assertEqual(json.loads(result.stdout), expected)
            for marker in ('PRIVATE', NONCE, '43702', '192.0.2.1', '2001:db8', '107'):
                self.assertNotIn(marker.encode(), result.stdout)

    @unittest.skipUnless(os.name == 'posix', 'guest preparation requires POSIX directories')
    def test_guest_binary_inputs_are_pinned_and_cannot_follow_links(self):
        raw = b'PRIVATE-simulated-ELF'
        pin = {'usr/sbin/nft': hashlib.sha256(raw).hexdigest()}
        path = self.root / 'usr/sbin/nft'
        path.parent.mkdir(parents=True)
        path.write_bytes(raw)
        (self.root / 'extra').write_bytes(raw)
        with patch.object(prepare, 'FIREWALL_PINS', pin):
            files = prepare.firewall_files(self.root)
            self.assertEqual(set(files), {'nft', 'firewall-lab'})
            self.assertEqual(files['nft'], raw)
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                prepare.firewall_files(self.root)
            path.unlink()
            path.symlink_to(self.root / 'extra')
            with self.assertRaises(OSError):
                prepare.firewall_files(self.root)
            path.unlink()
            os.mkfifo(path)
            with self.assertRaises((ValueError, OSError)):
                prepare.firewall_files(self.root)
            path.unlink()
            path.write_bytes(raw)
            path.parent.rename(self.root / 'real')
            path.parent.symlink_to(self.root / 'real', target_is_directory=True)
            with self.assertRaises(OSError):
                prepare.firewall_files(self.root)

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_guest_send_checks_permission_error_and_success_separately(self):
        source = SCRIPT.with_name('firewall-lab').read_text(encoding='ascii')
        body = source[source.index('fw_send() {'):source.index('fw_positive() {')]
        body = body.replace('./udp-marker', 'mock_sender')
        self.assertNotIn('./udp-marker', body)
        harness = body + """
fail() { exit 1; }
nc() { exit 1; }
timeout() { exit 1; }
mock_sender() { cat >>sent; return "$result"; }
result=$2
fw_send "$1" udp
"""
        for marker in ('udp_ip_before', 'udp_ip6_after', 'blocked_ip_udp_first', 'blocked_ip6_udp_second'):
            for result in ('0', '42', '64', '65', '66', '127'):
                (self.root / 'sent').write_bytes(b'')
                proc = subprocess.run(['/bin/sh', '-c', harness, 'mock', marker, result], cwd=self.root,
                                      capture_output=True, timeout=SHELL_FIXTURE_TIMEOUT, stdin=subprocess.DEVNULL,
                                      env={'PATH': '/bin:/usr/bin'})
                expected = '42' if marker.startswith('blocked_') else '0'
                self.assertEqual(proc.returncode == 0, expected == result)
                self.assertEqual((self.root / 'sent').read_text(), marker)
                self.assertEqual(proc.stdout + proc.stderr, b'')

    def test_marker_build_requires_pinned_musl_and_never_invokes_output(self):
        calls = []

        def fake_build(args, *, cwd, **options):
            calls.append(args[0])
            self.assertTrue(options['check'])
            self.assertEqual((cwd / 'libc.musl-aarch64.so.1').read_bytes(), b'synthetic')
            if args[0] == '/opt/homebrew/bin/ld.lld':
                self.assertIn('--dynamic-linker=/run/pwb/ld-musl-aarch64.so.1', args)
                (cwd / 'udp-marker').write_bytes(b'guest-only')
            else:
                self.assertIn('--target=aarch64-linux-musl', args)

        pin = {'lib/libc.musl-aarch64.so.1': hashlib.sha256(b'synthetic').hexdigest()}
        with patch.object(prepare, 'FIREWALL_PINS', pin), patch.object(prepare.subprocess, 'run', fake_build):
            with self.assertRaises(ValueError):
                prepare.udp_marker(b'changed')
            self.assertEqual(calls, [])
            self.assertEqual(prepare.udp_marker(b'synthetic'), b'guest-only')
        self.assertEqual(calls, ['/usr/bin/clang', '/opt/homebrew/bin/ld.lld'])

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_counter_parser_rejects_missing_ambiguous_and_non_drop_results(self):
        # Only the parser runs against text. No guest or firewall commands.
        source = SCRIPT.with_name('firewall-lab').read_text(encoding='ascii')
        parser = source[source.index('fw_count() {'):source.index('fw_prepare() {')]
        self.assertNotIn('ip addr ', parser)
        shell = 'fw_nft() { cat; }\n' + parser + '\nfw_count "$1"\n'
        rule = (b'ip daddr 192.0.2.1 oifname != "pwbtest0" tcp dport 80 counter packets 12 bytes 720 drop\n'
                b'ip daddr 192.0.2.1 oifname != "pwbtest0" udp dport 443 counter packets 2 bytes 90 drop\n')
        ipv6 = rule.replace(b'ip daddr 192.0.2.1', b'ip6 daddr 2001:db8::1')
        for family, raw, accepted in (
                ('ip', rule, True), ('ip6', ipv6, True), ('ip', ipv6, False), ('ip6', rule, False),
                ('ip', b'', False), ('ip', rule + rule, False), ('ip6', ipv6 + rule, False),
                ('ip', rule.splitlines()[0], False), ('ip6', ipv6.splitlines()[1], False),
                ('ip', rule.replace(b'443', b'53'), False), ('ip6', ipv6.replace(b'udp', b'tcp'), False),
                ('ip6', ipv6.replace(b'::1', b'::2'), False), ('ip', rule.replace(b'12', b'-1'), False),
                ('ip6', ipv6.replace(b'drop', b'accept'), False)):
            result = subprocess.run(['/bin/sh', '-c', shell, 'parser', family], cwd=self.root, timeout=SHELL_FIXTURE_TIMEOUT,
                                    input=raw, capture_output=True, env={'PATH': '/bin:/usr/bin'})
            self.assertEqual(result.returncode == 0, accepted)
            if accepted:
                self.assertEqual(result.stdout, b'12 2\n')

    @unittest.skipUnless(os.name == 'posix', 'requires a POSIX shell')
    def test_guest_requires_a_drop_only_in_the_probed_family_and_no_marker(self):
        source = SCRIPT.with_name('firewall-lab').read_text(encoding='ascii')
        body = source[source.index('fw_blocked() {'):source.index('fw_crash() {')]
        body = body.replace('kill -0 "$receiver"', 'true').replace('kill -0 "$datagram"', 'true')
        for forbidden in ('kill ', 'nc ', 'ip addr', 'fw_nft', '/proc/'):
            self.assertNotIn(forbidden, body)
        shell = body + """
hits4="3 0"
hits6="8 1"
target4=$3
target6=$4
marker=$5
sent=no
fw_target() { :; }
fw_route() { :; }
fw_listening() { :; }
fw_send() { sent=yes; }
fw_snapshot() {
    if [ "$sent" = yes ]; then
        counts4=$target4
        counts6=$target6
    else
        counts4=$hits4
        counts6=$hits6
    fi
}
note() { echo "$1 $2"; }
fail() { exit 1; }
printf '%s' "$marker" >"fw_$6_$1"
fw_blocked "$1" "$2" first
"""
        for family, proto, v4, v6, marker, accepted in (
                ('ip', 'tcp', '4 0', '8 1', '', True), ('ip6', 'tcp', '3 0', '9 1', '', True),
                ('ip', 'udp', '3 1', '8 1', '', True), ('ip6', 'udp', '3 0', '8 2', '', True),
                ('ip6', 'tcp', '4 0', '8 1', '', False), ('ip', 'tcp', '4 0', '9 1', '', False),
                ('ip6', 'udp', '3 1', '8 1', '', False), ('ip', 'udp', '3 1', '8 2', '', False),
                ('ip', 'udp', '4 1', '8 1', '', False), ('ip6', 'tcp', '3 0', '9 2', '', False),
                ('ip', 'udp', '3 2', '8 1', '', False), ('ip6', 'udp', '3 0', '8 1', '', False),
                ('ip', 'tcp', '4 0', '8 1', 'x', False), ('ip6', 'udp', '3 0', '8 2', 'x', False)):
            file_tag = 'udp' if proto == 'udp' else 'receipt'
            result = subprocess.run(['/bin/sh', '-c', shell, 'mock', family, proto, v4, v6, marker, file_tag],
                                    cwd=self.root,
                                    capture_output=True, timeout=SHELL_FIXTURE_TIMEOUT, stdin=subprocess.DEVNULL,
                                    env={'PATH': '/bin:/usr/bin'})
            self.assertEqual(result.returncode == 0, accepted)
            self.assertEqual(result.stderr, b'')
            self.assertEqual(bool(result.stdout), accepted)
