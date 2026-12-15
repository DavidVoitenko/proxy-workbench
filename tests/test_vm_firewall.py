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

from tests.offline_guard import offline_network
from tests.test_vm_console import NONCE, PREFIX, RECORDS, SCRIPT, capture, console

with patch.object(sys, 'path', [str(SCRIPT.parent.parent), *sys.path]):
    from vm_lab import prepare


CRASH = (
    *RECORDS[:4], b'experiment firewall', b'local_before received', b'guard armed',
    *RECORDS[4:RECORDS.index(b'provider_before 1') + 1],
    b'core_exit killed', b'fallback loopback',
    b'drops_start 0', b'drops_first 2', b'drops_second 4',
    b'guard_removed 1', b'local_after received', b'cleanup 1', b'done 1',
)
EXPECTED = dict(code='firewall_verified', experiment_complete=True, guest_firewall_verified=True,
                blocked_probes=2, local_deliveries=2, cleanup_confirmed=True)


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
            elif name in (b'local_before', b'guard', b'core_exit', b'fallback', b'guard_removed',
                          b'local_after', b'cleanup', b'done', b'controller_start', b'provider_before'):
                self.refused(capture(CRASH).replace(row, name + b' PRIVATE'))
        for source, changed in ((b'drops_start 0', b'drops_start 2'), (b'drops_first 2', b'drops_first 0'),
                                (b'drops_second 4', b'drops_second 2'), (b'drops_second 4', b'drops_second 1'),
                                (b'rx_a 400', b'rx_a 100'), (b'tx_a 600', b'tx_a 100')):
            self.refused(capture(CRASH).replace(source, changed))

    def test_cli_separates_crash_and_normal_reports(self):
        path = self.root / 'PRIVATE.bin'
        path.write_bytes(capture(CRASH))
        for mode, status in ((['--firewall'], 0), ([], 2)):
            result = subprocess.run([sys.executable, '-B', str(SCRIPT), *mode, '--nonce', NONCE, path],
                                    stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
            self.assertEqual(result.returncode, status)
            self.assertFalse(result.stderr)
            if status == 0:
                self.assertEqual(json.loads(result.stdout), EXPECTED)
            for marker in ('PRIVATE', NONCE, '43702', '192.0.2.1', '107'):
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
    def test_counter_parser_rejects_missing_ambiguous_and_non_drop_results(self):
        # Only the parser runs against text. No guest or firewall commands.
        source = SCRIPT.with_name('firewall-lab').read_text(encoding='ascii')
        parser = source[source.index('fw_count() {'):source.index('fw_prepare() {')]
        self.assertNotIn('ip addr ', parser)
        shell = 'fw_nft() { cat; }\n' + parser + '\nfw_count\n'
        rule = b'ip daddr 192.0.2.1 oifname != "pwbtest0" counter packets 12 bytes 720 drop\n'
        for raw, accepted in ((rule, True), (b'', False), (rule + rule, False),
                              (rule.replace(b'12', b'-1'), False), (rule.replace(b'drop', b'accept'), False)):
            result = subprocess.run(['/bin/sh', '-c', shell], cwd=self.root, timeout=3,
                                    input=raw, capture_output=True, env={'PATH': '/bin:/usr/bin'})
            self.assertEqual(result.returncode == 0, accepted)
            if accepted:
                self.assertEqual(result.stdout, b'12\n')
