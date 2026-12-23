"""Offline checks for the gateway crash-loop acceptance probe and reviewed units."""
import os
from pathlib import Path
import socket
import struct
import sys
import unittest
from unittest.mock import Mock, patch

from tests.vpn import test_linux_guard193 as manual

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
    from vm_lab import kill_switch


class CaptureFilter(unittest.TestCase):
    def test_only_exact_tcp_endpoint_counts_as_exit_traffic(self):
        packet = bytearray(40)
        packet[0] = 0x45
        packet[9] = 6
        packet[16:20] = socket.inet_aton('93.184.216.34')
        packet[22:24] = (8443).to_bytes(2, 'big')
        self.assertTrue(kill_switch.exit_packet(packet))
        self.assertFalse(kill_switch.exit_packet(packet[:24]))
        # IPv6, invalid IHL, truncated options, fragments, UDP, origin and wrong port.
        for index, value in [(0, 0x65), (0, 0x44), (0, 0x46), (6, 32), (7, 1),
                             (9, 17), (19, 36), (23, 0)]:
            changed = packet.copy()
            changed[index] = value
            with self.subTest(index=index, value=value):
                self.assertFalse(kill_switch.exit_packet(changed))

    def test_capture_drops_invalidate_a_clean_trace(self):
        capture = Mock()
        capture.recvfrom.side_effect = BlockingIOError
        capture.getsockopt.return_value = struct.pack('II', 4, 1)
        with self.assertRaises(AssertionError):
            kill_switch.drain(capture)

    def test_never_run_on_developer_machine(self):
        with patch.object(sys, 'platform', 'darwin'):
            with self.assertRaisesRegex(RuntimeError, 'disposable'):
                kill_switch.exercise(None, None, None)


@unittest.skipUnless(os.name == 'posix', 'Private POSIX output directories')
class GuardLifetime(unittest.TestCase):
    setUp = manual.Guard.setUp
    cli = manual.Guard.cli

    def test_generated_service_keeps_the_guard_independent_of_restart_exhaustion(self):
        options = ('--systemd', 'arm64', '--always-on', '--confirm-network-loss',
                   '--home-link', 'homewan0', '--home-address', '192.168.65.1/24',
                   '--home-client', '192.168.65.10@02:05:04:03:02:01', '--confirm-home')
        review = self.cli(*options)
        self.cli(*options, '--confirm', review['confirmation'])
        core = (self.target / kill_switch.CORE).read_text().splitlines()
        guard = (self.target / kill_switch.GUARD).read_text().splitlines()
        for rule in ('StartLimitIntervalSec=120', 'StartLimitBurst=5', 'Restart=on-failure',
                     'RestartSec=1s', 'RestartSteps=3', 'RestartMaxDelaySec=8s',
                     'Requires=' + kill_switch.GUARD):
            self.assertIn(rule, core)
        self.assertIn('RemainAfterExit=yes', guard)
        for rule in ('PartOf=', 'BindsTo=', 'StopWhenUnneeded=yes'):
            self.assertFalse(any(line.startswith(rule) for line in guard))
        self.assertFalse(any('remove.nft' in line for line in core))
