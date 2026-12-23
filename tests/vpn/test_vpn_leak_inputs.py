"""Offline edge cases for a policy and two separate leak observations."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

from proxy_workbench.vpn import leaks as vpn_leaks
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_leak_pair import documents, encode


class LeakInputTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def test_shortest_window_and_fractional_clock_at_phase_boundaries(self):
        start = 1_800_000_000
        before, after, policy = documents(start)
        before['captured_at'] = policy['valid_from'] = start
        after['captured_at'] = start + 1
        policy['valid_until'] = start + 2
        raw = encode(before, after, policy)
        for now, verdict in ((math.nextafter(start + 1, -math.inf), 'invalid_input'),
                             (start + 1, 'no_leak_observed'),
                             (math.nextafter(start + 2, -math.inf), 'no_leak_observed'),
                             (start + 2, 'incomplete')):
            with self.subTest(now=now):
                report = vpn_leaks.evaluate_pair(*raw, now=now)
                self.assertEqual(report['verdict'], verdict)
                if verdict == 'incomplete':
                    self.assertEqual({row['reason'] for row in report['checks'].values()}, {'stale_pair'})

    def test_file_pair_approved_dns_also_exposes_direct_ip_then_ipv6_signal(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        before, after, policy = documents(time.time())

        def check(code):
            args = []
            for name, raw in zip(('before', 'after', 'policy'), encode(before, after, policy)):
                path = folder / f'PRIVATE-{name}.json'
                path.write_bytes(raw)
                args.extend((f'--{name}', path))
            proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-leaks', *args],
                                  capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[2])
            self.assertEqual(proc.stderr, b'')
            for marker in (b'PRIVATE', b'192.0.', b'2001:', b'ffff:', b'203.0.', b'198.51.'):
                self.assertNotIn(marker, proc.stdout)
            self.assertEqual(proc.returncode, code)
            return json.loads(proc.stdout)

        # The approved resolver list includes the direct IPv4 address, even
        # though the original DNS measurement itself used another source.
        policy['expected']['dns'].append('192.0.2.1')
        after['channels']['dns'].append('::ffff:c000:201')
        dns = check(2)['checks']['dns']
        self.assertEqual((dns['reason'], dns['baseline_matches'], dns['outside_count']),
                         ('indistinguishable_from_baseline', 1, 0))

        # A partial DNS list cannot be silently reduced to its valid entries.
        after['channels']['dns'][-1] = 'unknown'
        self.assertEqual(check(3)['reason'], 'invalid_after_dns')
        after['channels']['dns'] = 'unknown'
        policy['expected']['ipv6'] = 'blocked'
        before['channels']['ipv6'] = 'unavailable'
        policy['valid_until'] = after['captured_at'] + 1
        checks = check(1)['checks']
        self.assertEqual(checks['dns']['reason'], 'missing_observation')
        self.assertEqual(checks['ipv6']['reason'], 'blocked_path_observed')
        self.assertEqual(checks['ipv4']['reason'], 'stale_pair')
        after['phase'] = 'before'
        self.assertEqual(check(3)['reason'], 'invalid_phase')
