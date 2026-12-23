"""Offline regression checks for reuse and replacement via the public CLI."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_platform_evidence import PRIVATE, document, leaks, run


class PlatformBindingTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'PRIVATE.json'
        self.now = datetime.now(timezone.utc)
        self.doc = document()
        for row in self.doc['runs']:
            row['collected_at'] = self.stamp(60)
        self.linux = next(r for r in self.doc['runs'] if r['id'] == 'linux-leak-channels')

    def stamp(self, minutes):
        return (self.now - timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')

    def cli(self, code, verdict):
        self.path.write_text(json.dumps(self.doc), encoding='utf-8')
        result = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'vpn-platform-evidence',
                                 '--file', self.path, '--json', '--max-age-days', '1'],
                                capture_output=True, timeout=15, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(result.stderr, b'')
        for marker in (*PRIVATE, 'ffff:', str(self.path.parent)):
            self.assertNotIn(marker, result.stdout.decode())
        report = json.loads(result.stdout)
        self.assertIs(report['can_enable_tunnel'], False)
        self.assertIs(report['protection_confirmed'], False)
        self.assertEqual((result.returncode, report['verdict']), (code, verdict))
        return report

    def test_equivalent_measurements_are_reused_even_with_new_allowlist(self):
        copy = self.linux['evidence'] = leaks('windows')
        copy['before']['ipv4'] = ['::ffff:11.1.1.1']
        copy['after']['ipv6'] = ['2600:0011:0:0:0:0:0:2']
        copy['after']['dns'].append('::ffff:0b01:0135')
        report = self.cli(2, 'gaps')
        self.assertEqual(report['runs']['reused'], 2)
        for os_name in ('windows', 'linux'):
            for channel in ('egress_ip', 'dns'):
                self.assertEqual(report['platforms'][os_name][channel]['reason'], 'reused_evidence')
        copy = self.linux['evidence'] = leaks('windows')
        copy['expected']['dns'].append('11.1.1.90')
        self.assertEqual(self.cli(2, 'gaps')['runs']['reused'], 2)
        copy['before']['dns'] = ['11.1.1.51']
        self.assertEqual(self.cli(0, 'baseline_closed')['runs']['reused'], 0)

    def test_supersedes_cannot_refresh_an_expired_snapshot(self):
        old = deepcopy(self.linux)
        old.update(id='old', collected_at=self.stamp(1500))
        self.doc['runs'].append(old)
        self.linux['supersedes'] = ['old']
        self.assertEqual(self.cli(2, 'gaps')['platforms']['linux']['dns']['reason'], 'reused_evidence')

    def test_rewriting_policy_on_same_pair_cannot_clear_a_dns_signal(self):
        old = deepcopy(self.linux)
        old.update(id='old', collected_at=self.stamp(90))
        old['evidence']['expected']['dns'] = ['13.1.1.90']
        self.doc['runs'].append(old)
        self.linux['supersedes'] = ['old']
        report = self.cli(1, 'failure_signal')
        self.assertEqual(report['runs']['superseded'], 0)
        self.assertEqual(report['platforms']['linux']['dns']['failed_runs'], 1)

    def test_excluded_replacement_cannot_erase_a_failure(self):
        failed = run('linux', 'kill_switch', id='failed', collected_at=self.stamp(45))
        failed['evidence']['requests_succeeded'] = 1
        self.doc['runs'].append(failed)
        replacement = run('linux', 'kill_switch', id='retry', collected_at=self.stamp(30),
                          supersedes=['failed'])
        self.doc['runs'].append(replacement)
        for change in (dict(source='synthetic'), dict(core_version='1.0.0'), dict(app_revision='123abcd'),
                       dict(os_release='other'), dict(status='not_run'), dict(status='error'),
                       dict(evidence=dict(replacement['evidence'], core_terminated='unknown'))):
            with self.subTest(change=change):
                retry = self.doc['runs'][-1] = dict(replacement, **change)
                if retry['status'] != 'measured':
                    del retry['evidence']
                report = self.cli(1, 'failure_signal')
                self.assertEqual(report['platforms']['linux']['kill_switch']['failed_runs'], 1)
        self.doc['runs'][-1] = replacement
        self.assertEqual(self.cli(0, 'baseline_closed')['runs']['superseded'], 1)
