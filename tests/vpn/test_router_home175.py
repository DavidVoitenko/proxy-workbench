"""Private, synthetic router file updates through the normal CLI dispatcher."""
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
from proxy_workbench.network import router_profile_refresh as refresh
from proxy_workbench.vpn.clients import devices as vpn_devices
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.support.offline_guard import offline_network


class HomeRefresh(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'secret-input.txt'
        self.out = self.home / 'secret-output.txt'
        self.state = self.home / '.secret-output.txt.refresh.json'
        self.measurements = self.home / 'secret-results.json'
        self.links = ['https://LOGIN:PASS@first.invalid:8888', 'socks5://[2001:db8::1]:1080',
                      'http://third.invalid:80']
        self.write_source(self.links)
        self.args = ['router-profile', '--input', str(self.source), '--output', str(self.out),
                     '--confirm-owner', '--target', 'homeproxy', '--input-format', 'links',
                     '--confirm-nodes-only']

    def write_source(self, links):
        self.source.write_bytes(('\n'.join(links) + '\n').encode())
        self.source.chmod(0o600)

    def results(self, latency=(100, 25, 30), **changes):
        now = time.time()
        rows = [dict(profile_id='a' * 24, checked_at=now, status='passed', checks=10,
                     success_rate=1.0, avg_latency_ms=value) for value in latency]
        rows[0].update(changes)
        data = dict(schema='homeproxy-checks/1', source_sha256=hashlib.sha256(self.source.read_bytes()).hexdigest(),
                    results=rows)
        self.measurements.write_text(json.dumps(data))
        self.measurements.chmod(0o600)

    def cli(self, *args, error=None, previous=()):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = __main__.main([*self.args, *args])
        messages = stdout.getvalue() + stderr.getvalue()
        if self.state.exists():
            messages += self.state.read_text()
        for value in ('secret-', '.invalid', '2001:db8', 'LOGIN', 'PASS', str(self.home)):
            self.assertNotIn(value, messages)
        self.assertEqual(code, 2 if error else 0, messages)
        if error:
            self.assertEqual(json.loads(stderr.getvalue()), dict(ok=False, code=error))
            self.assertEqual([json.loads(s)['code'] for s in stdout.getvalue().splitlines()], list(previous))
            return
        self.assertFalse(stderr.getvalue())
        return json.loads(stdout.getvalue())

    def preview(self):
        report = self.cli('--preview-refresh')
        self.assertFalse(self.out.exists())
        self.assertEqual(report['code'], 'preview')
        self.assertTrue(report['nodes_only'])
        self.assertFalse(report['rules_exported'])
        return report

    def enable(self):
        review = self.preview()
        result = self.cli('--enable-refresh', '--confirm-preview', review['preview_token'])
        self.assertEqual(result['code'], 'refresh_enabled')
        self.assertEqual(result['included_positions'], review['included_positions'])
        self.assertEqual(result['bytes'], self.out.stat().st_size)
        return review

    def ranked(self):
        self.args.extend(['--measurements', str(self.measurements), '--max-exits', '2'])
        self.results()

    def test_preview_required_single_use_replaced_expired_or_changed(self):
        self.cli('--enable-refresh', error='invalid_arguments')
        first = self.preview()
        self.cli('--refresh', error='confirmation_required')
        second = self.preview()
        self.cli('--enable-refresh', '--confirm-preview', first['preview_token'], error='preview_expired')
        token = second['preview_token']
        with patch.object(time, 'time', return_value=second['preview_expires_at']):
            self.cli('--enable-refresh', '--confirm-preview', token, error='preview_expired')
        self.cli('--enable-refresh', '--confirm-preview', token, '--max-bytes', '4096', error='preview_expired')
        self.write_source(self.links[::-1])
        self.cli('--enable-refresh', '--confirm-preview', token, error='preview_expired')
        review = self.enable()
        self.cli('--enable-refresh', '--confirm-preview', review['preview_token'], error='output_exists')
        with patch.object(time, 'time', return_value=review['expires_at']):
            self.cli('--refresh', error='approval_expired')

    def test_plain_file_reorder_credential_binding_and_output_replacement(self):
        self.enable()
        original = self.out.read_bytes()
        self.assertIn(b'https://first.invalid:8888#PWB%2001', original)
        self.assertNotIn(b'PASS', original)
        self.write_source([self.links[0].replace('PASS', 'changed'), *self.links[1:]])
        self.cli('--refresh', error='unapproved_exit')
        self.assertEqual(original, self.out.read_bytes())
        self.write_source(self.links[::-1])
        self.assertEqual(self.cli('--refresh')['code'], 'updated')
        self.assertTrue(self.out.read_bytes().startswith(b'http://third.invalid:80#PWB%2001'))
        self.cli('--refresh', '--input-format', 'clash', error='approval_mismatch')
        self.cli('--refresh', '--include-credentials', '--confirm-credentials', error='approval_mismatch')
        replacement = self.home / 'copy'
        replacement.write_bytes(self.out.read_bytes())
        replacement.chmod(0o600)
        replacement.replace(self.out)
        self.cli('--refresh', error='refresh_conflict')

    def test_watch_ranks_then_stops_on_revoke(self):
        self.ranked()
        review = self.enable()
        self.assertEqual(review['included_positions'], [1, 2])
        self.assertEqual(review['omitted_positions'], [0])
        self.assertIn(b'socks5://[2001:db8::1]:1080#PWB%2001', self.out.read_bytes())
        original = self.out.stat()

        def poll(seconds):
            self.assertEqual(seconds, 5)
            if os.path.samestat(original, self.out.stat()):
                self.results((10, 25, 30))
            else:
                self.assertIn(b'https://first.invalid:8888#PWB%2001', self.out.read_bytes())
                self.args = self.args[:8]
                self.assertEqual(self.cli('--revoke-refresh')['code'], 'refresh_revoked')

        with patch('proxy_workbench.network.router_profile.time.sleep', side_effect=poll):
            self.cli('--refresh', '--watch', '5', error='refresh_revoked', previous=('unchanged', 'updated'))
        self.assertTrue(self.out.is_file())

    def test_no_prefix_or_stale_incomparable_or_partial_fallback(self):
        self.cli('--preview-refresh', '--max-exits', '2', error='measurements_required')
        self.ranked()
        self.enable()
        original = self.out.read_bytes()
        for changes in (dict(status='failed'), dict(avg_latency_ms=None), dict(profile_id='b' * 24),
                        dict(avg_latency_ms=float('nan')), dict(checks=True), dict(checked_at=time.time() + 300)):
            self.results(**changes)
            self.cli('--refresh', error='incomparable_checks')
        self.results(checked_at=time.time() - 901)
        self.cli('--refresh', error='checks_expired')
        self.results()
        data = self.measurements.read_text().replace('a' * 24, 'b' * 24)
        self.measurements.write_text(data)
        self.cli('--refresh', error='policy_changed')
        self.write_source(self.links[:2])
        self.cli('--refresh', error='incomparable_checks')
        self.results((10, 20))
        self.cli('--refresh', error='incomplete_selection')
        self.assertEqual(self.out.read_bytes(), original)

    def test_excluded_protocol_duplicate_and_untrusted_paths(self):
        self.cli('--preview-refresh', '--input', 'https://secret-input.invalid', error='input_unavailable')
        self.cli('--preview-refresh', '--include-credentials', error='confirmation_required')
        for line, error in (('socks5h://bad.invalid:80', 'homeproxy_remote_dns_unsupported'),
                            ('socks4://bad.invalid:80', 'homeproxy_scheme_unsupported'),
                            (self.links[0], 'homeproxy_duplicate_node')):
            self.write_source([*self.links, line])
            self.cli('--preview-refresh', '--max-exits', '2', error=error)
        self.write_source(self.links)
        os.utime(self.source, (1, 1))
        self.cli('--preview-refresh', error='snapshot_expired')
        self.args.pop()
        self.cli('--preview-refresh', error='nodes_only_confirmation_required')
        self.assertFalse(self.out.exists())

    def test_clash_policy_and_target_binding(self):
        self.args[-2] = 'clash'
        pool = [parse_exit(link, source=Source.OWNER_APPROVED) for link in self.links]
        self.source.write_bytes(vpn_devices.render_clash(pool, destination_policy=dict(schema=1, rules=[])).to_bytes())
        self.cli('--preview-refresh', error='homeproxy_policy_not_representable')
        self.source.write_bytes(vpn_devices.render_clash(pool).to_bytes())
        self.enable()
        self.args = self.args[:6]
        self.cli('--refresh', error='approval_mismatch')

    def test_rank_by_bytes_and_refuse_longer_best_without_fallback(self):
        self.ranked()
        self.results((30, 40, 10))
        line = b'http://third.invalid:80#PWB%2001\n'
        self.args.extend(['--max-bytes', str(len(line)), '--include-credentials', '--confirm-credentials'])
        review = self.enable()
        self.assertEqual(review['limit_reason'], 'bytes')
        self.assertEqual(review['included_positions'], [2])
        self.assertEqual(self.out.read_bytes(), line)
        self.results((1, 5, 6))
        self.cli('--refresh', error='profile_too_large')
        self.assertEqual(self.out.read_bytes(), line)

    @unittest.skipUnless(os.name == 'posix', 'POSIX file modes')
    def test_private_measurements_and_confirmed_credentials(self):
        self.ranked()
        self.args.extend(['--include-credentials', '--confirm-credentials'])
        self.measurements.chmod(0o644)
        self.cli('--preview-refresh', error='unsafe_permissions')
        self.results((1, 5, 6))
        review = self.enable()
        self.assertEqual(review['credentials_included'], 1)
        self.assertIn(b'LOGIN:PASS@', self.out.read_bytes())
        for path in self.state, self.out:
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_measurement_change_before_publish_preserves_previous_profile(self):
        self.ranked()
        self.enable()
        original = self.out.read_bytes()
        self.results((1, 5, 6))
        save = refresh._save

        def race(*args):
            result = save(*args)
            self.results((10, 9, 8))
            return result

        with patch.object(refresh, '_save', side_effect=race):
            self.cli('--refresh', error='refresh_conflict')
        self.assertEqual(original, self.out.read_bytes())
