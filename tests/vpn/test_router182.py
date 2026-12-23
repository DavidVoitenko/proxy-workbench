"""Offline Passwall2 link import files through the public router-profile CLI."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network


class Passwall2(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network')))
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = root / 'private-input.txt'
        self.out = root / 'private-links.txt'
        self.state = root / '.private-links.txt.refresh.json'
        self.checks = root / 'private-checks.json'
        self.links = ['https://LOGIN%2B:PASS%3F%40%23%3A%25@first.invalid:9443',
                      'socks5://[2001:db8::1]:1080', 'http://third.invalid:80']
        self.write(self.links)
        self.args = ['router-profile', '--input', str(self.source), '--output', str(self.out),
                     '--target', 'passwall2', '--input-format', 'links', '--confirm-owner', '--confirm-nodes-only']

    def write(self, links):
        self.source.write_bytes(('\n'.join(links) + '\n').encode())
        self.source.chmod(0o600)

    def measure(self, delays, *, age=1, profile='a'):
        stamp = time.time() - age
        rows = [dict(profile_id=profile * 24, checked_at=stamp, status='passed', checks=5,
                     success_rate=1, avg_latency_ms=value) for value in delays]
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        self.checks.write_text(json.dumps(dict(schema='homeproxy-checks/1', source_sha256=digest, results=rows)))
        self.checks.chmod(0o600)

    def cli(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main([*self.args, *args])
        messages = out.getvalue() + err.getvalue()
        if self.state.exists():
            messages += self.state.read_text()
        for marker in ('private-', str(self.out.parent), 'LOGIN', 'PASS', '://', '.invalid', '2001:db8'):
            self.assertNotIn(marker, messages)
        self.assertEqual(code, 2 if error else 0, messages)
        self.assertFalse((out if error else err).getvalue())
        report = json.loads((err if error else out).getvalue())
        if error:
            self.assertEqual(report, dict(ok=False, code=error))
        return report

    def test_one_time_preview_private_save_and_no_refresh_grant(self):
        self.cli(error='confirmation_required')
        self.cli('--preview', '--include-credentials', error='confirmation_required')
        review = self.cli('--preview')
        self.assertEqual(review['target'], 'passwall2')
        self.assertEqual(review['credentials_omitted'], 1)
        self.assertTrue(review['nodes_only'])
        self.assertFalse(review['rules_exported'])
        self.assertEqual(review['included_positions'], [0, 1, 2])
        self.assertFalse(self.out.exists())
        token = review['preview_token']
        self.assertNotIn(token, self.state.read_text())
        self.cli('--enable-refresh', '--confirm-preview', token, error='preview_expired')
        self.cli('--save', '--confirm-preview', token, '--include-credentials', '--confirm-credentials',
                 error='preview_expired')
        with patch.object(time, 'time', return_value=review['preview_expires_at']):
            self.cli('--save', '--confirm-preview', token, error='preview_expired')
        saved = self.cli('--save', '--confirm-preview', token)
        self.assertEqual(saved['code'], 'saved')
        self.assertEqual(self.out.read_bytes(), b'https://first.invalid:9443?allowinsecure=0#PWB%2001\n'
                         b'socks5://[2001:db8::1]:1080#PWB%2002\nhttp://third.invalid:80#PWB%2003\n')
        self.assertEqual(self.out.stat().st_size, review['bytes'])
        self.assertFalse(self.state.exists())
        self.cli('--refresh', error='approval_unavailable')
        self.cli('--save', '--confirm-preview', token, error='output_exists')
        if os.name == 'posix':
            self.assertEqual(self.out.stat().st_mode & 0o777, 0o600)

    def test_rank_exact_desktop_pair_refresh_and_revoke(self):
        self.write([f'{link}#PWB%20{i:02}' for i, link in enumerate(self.links, 1)])
        self.measure([8, 1, 4])
        self.args.extend(['--measurements', str(self.checks), '--max-exits', '1',
                          '--include-credentials', '--confirm-credentials'])
        token = self.cli('--preview-refresh')['preview_token']
        self.cli('--enable-refresh', '--confirm-preview', token, '--target', 'homeproxy', error='approval_mismatch')
        self.cli('--save', '--confirm-preview', token, error='preview_expired')
        self.measure([9, 1, 4])
        self.cli('--enable-refresh', '--confirm-preview', token, error='preview_expired')
        review = self.cli('--preview-refresh')
        self.assertEqual(review['omitted_positions'], [0, 2])
        self.cli('--enable-refresh', '--confirm-preview', review['preview_token'])
        self.assertEqual(self.out.read_bytes(), b'socks5://[2001:db8::1]:1080#PWB%2001\n')
        self.measure([1, 9, 4])
        self.assertEqual(self.cli('--refresh')['credentials_included'], 1)
        expected = (self.links[0] + '?allowinsecure=0#PWB%2001\n').encode()
        self.assertEqual(self.out.read_bytes(), expected)
        self.measure([1, 9, 4], age=905)
        self.cli('--refresh', error='checks_expired')
        self.measure([1, 9, 4], profile='b')
        self.cli('--refresh', error='policy_changed')
        self.write([self.links[0].replace('PASS', 'changed'), *self.links[1:]])
        self.cli('--refresh', error='incomparable_checks')
        self.measure([1, 9, 4])
        self.cli('--refresh', error='unapproved_exit')
        self.args = self.args[:10]
        self.assertEqual(self.cli('--revoke-refresh')['code'], 'refresh_revoked')
        self.assertEqual(self.out.read_bytes(), expected)

    def test_byte_budget_includes_tls_parameter_and_no_fallback(self):
        line = b'https://first.invalid:9443?allowinsecure=0#PWB%2001\n'
        self.args.extend(['--max-bytes', str(len(line))])
        self.cli('--preview', error='measurements_required')
        self.measure([1, 2, 3])
        self.args.extend(['--measurements', str(self.checks)])
        self.cli('--preview', '--max-bytes', str(len(line) - 1), error='profile_too_large')
        review = self.cli('--preview')
        self.assertEqual(review['limit_reason'], 'bytes')
        self.assertEqual(review['included_positions'], [0])
        self.write(self.links[::-1])
        self.measure([3, 2, 1])
        self.cli('--save', '--confirm-preview', review['preview_token'], error='preview_expired')
        self.assertFalse(self.out.exists())

    def test_refuse_unsupported_nodes_even_when_excluded(self):
        for link, error in [('socks5h://dns.invalid:1080', 'passwall2_remote_dns_unsupported'),
                            ('socks4://old.invalid:1080', 'passwall2_scheme_unsupported'),
                            ('http://127.0.0.1:8123', 'passwall2_address_unsupported'),
                            ('https://first.invalid:9443', 'passwall2_duplicate_node'),
                            ('https://other.invalid:443?allowinsecure=1', 'invalid_profile')]:
            self.write([*self.links, link])
            self.cli('--preview', '--max-exits', '1', error=error)
        self.args.pop()
        self.cli('--preview', error='nodes_only_confirmation_required')
        self.args.pop()
        self.cli('--preview', error='confirmation_required')
        self.assertFalse(self.state.exists())
        self.assertFalse(self.out.exists())

    def test_reject_policy_or_ambiguous_clash_socks_dns(self):
        self.args[8] = 'clash'
        exits = [parse_exit(link, source=Source.OWNER_APPROVED) for link in self.links]
        self.source.write_bytes(vpn_devices.render_clash(exits, destination_policy=dict(schema=1, rules=[])).to_bytes())
        self.cli('--preview', error='passwall2_policy_not_representable')
        remote = parse_exit('socks5h://dns.invalid:1080', source=Source.OWNER_APPROVED)
        self.source.write_bytes(vpn_devices.render_clash([remote]).to_bytes())
        self.cli('--preview', error='passwall2_socks_dns_unproven')
        self.source.write_bytes(vpn_devices.render_clash(exits).to_bytes())
        self.assertEqual(self.cli('--preview')['exits'], len(exits))

    def test_refuse_nonprivate_input_and_replaced_destination(self):
        self.cli('--preview', '--input', 'https://remote.invalid/sub', error='input_unavailable')
        if os.name == 'posix':
            self.source.chmod(0o644)
            self.cli('--preview', error='unsafe_permissions')
            self.source.chmod(0o600)
        token = self.cli('--preview-refresh')['preview_token']
        self.cli('--enable-refresh', '--confirm-preview', token)
        self.cli('--refresh', '--target', 'homeproxy', error='approval_mismatch')
        other = self.out.with_suffix('.copy')
        other.write_bytes(self.out.read_bytes())
        other.chmod(0o600)
        other.replace(self.out)
        self.cli('--refresh', error='refresh_conflict')

    def test_snapshot_clock_tick_wait_windows_only(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from proxy_workbench.network import router_profile_home as home
        from proxy_workbench.vpn.exits import VpnError

        args = SimpleNamespace(target='passwall2', input_format='links', max_exits=1,
                               max_bytes=4096, include_credentials=False)
        raw = (self.links[0] + '\n').encode()
        entries, trim = home.candidates(args, raw, measured=False)

        def run(name, mtime, readings):
            clock = Mock()
            clock.time.side_effect = readings
            with patch.object(home, 'os', SimpleNamespace(name=name)), patch.object(home, 'time', clock):
                try:
                    info = SimpleNamespace(st_mtime=mtime)
                    return home.prepare(args, raw, info, entries, trim, None, None)
                finally:
                    self.assertEqual(clock.sleep.call_count, len(readings) - 1)
                    if clock.sleep.called:
                        self.assertLess(clock.sleep.call_args.args[0], .05)

        self.assertEqual(run('nt', 100.016, [100.0, 100.033])[1]['exits'], 1)
        for name, mtime, now in [('posix', 100.016, [100.0]), ('nt', 100.033, [100.0]),
                                 ('nt', 100.016, [100.0, 100.015]), ('nt', 100.0, [100.0 + home.MAX_AGE])]:
            with self.subTest(name=name, mtime=mtime), self.assertRaisesRegex(VpnError, '^snapshot_expired$'):
                run(name, mtime, now)
