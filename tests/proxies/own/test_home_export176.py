"""Synthetic personal history through the Desktop review and ranked CLI refresh."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn.preview import Preview
from tests.vpn import test_vpn_personal as fixture


class HomeChecks(unittest.TestCase):
    def setUp(self):
        fixture.PoolTests.setUp(self)
        self.enterContext(patch('socket.socket', side_effect=AssertionError('unexpected network')))
        self.desktop = Preview(self.desk)
        self.addCleanup(self.desktop.close)
        self.items = fixture.PoolTests.add(self, fixture.TEXT + '\nhttp://second.invalid:8080\nsocks5://last.invalid:1080')
        self.body = dict(action='router-export', target='homeproxy', step='preview', confirm=True,
                         selection=fixture.selection(self.items), max_exits=8, max_bytes=65536,
                         include_credentials=False, confirm_credentials=False, confirm_nodes_only=True,
                         include_measurements=True, delivery_revision=self.desktop.delivery.state()['revision'])

    def observe(self, index, latency, *, target=fixture.TARGET, age=2, status='passed'):
        conn = self.desk._db['session']
        row = self.items[index]
        at = self.now - age
        self.assertTrue(personal_history.record(conn, row['id'], row['revision'], target, status, latency, at))
        conn.execute('UPDATE personal SET checked_at=?,status=?,latency_ms=? WHERE id=?',
                     (at, status, latency, row['id']))

    def review(self):
        review = self.desktop.action(self.body)
        self.assertEqual(set(review), {'preview_token', 'report', 'expires_in'})
        return dict(self.body, step='save', confirm_export=True, preview_token=review['preview_token'])

    def cli(self, *args, error=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(['router-profile', '--target', 'homeproxy', '--input-format', 'links',
                                  '--input', str(self.source), '--output', str(self.destination),
                                  '--measurements', str(self.checks), '--confirm-owner', '--confirm-nodes-only',
                                  '--max-exits', '1', *args])
        self.assertEqual(code, 2 if error else 0, err.getvalue())
        report = json.loads((err if error else out).getvalue())
        if error:
            self.assertEqual(report['code'], error)
        return report

    def test_exact_files_reorder_and_ranking(self):
        self.observe(0, None, age=12, status='proxy_error')
        self.observe(0, 1)
        self.observe(1, 25, age=8)
        self.observe(1, 5)
        self.observe(2, 20)
        # A failed check matters even when the most recent attempt is fast.
        self.body.update(include_credentials=True, confirm_credentials=True)
        result = self.desktop.action(self.review())
        raw = result['content'].encode()
        self.assertIn(b'private-password', raw)
        evidence = result['measurements']
        for marker in ('private-', '.invalid', 'acc_', 'sec_', 'exit-', '://'):
            self.assertNotIn(marker, evidence)
        doc = json.loads(evidence)
        self.assertEqual(doc['source_sha256'], hashlib.sha256(raw).hexdigest())
        expected = [(2, .5, 1), (2, 1, 15), (1, 1, 20)]
        for line, pos, row in zip(raw.splitlines(), result['report']['included_positions'], doc['results'], strict=True):
            self.assertIn(self.items[pos]['proxy'].split('://')[1].encode(), line)
            checks, rate, latency = expected[pos]
            self.assertEqual(row, dict(checks=checks, success_rate=rate, avg_latency_ms=latency,
                                       profile_id=personal_history.profile_id(fixture.TARGET),
                                       checked_at=self.now - 2, status='passed'))
        self.source = self.home / result['filename']
        self.checks = self.home / 'checks.json'
        self.destination = self.home / 'ranked.txt'
        self.source.write_bytes(raw)
        self.checks.write_bytes(evidence.encode())
        for path in self.source, self.checks:
            path.chmod(0o600)
        token = self.cli('--preview-refresh')['preview_token']
        self.cli('--enable-refresh', '--confirm-preview', token)
        winner = self.items[1]['proxy'].encode() + b'#PWB%2001\n'
        self.assertEqual(self.destination.read_bytes(), winner)
        self.assertEqual(self.cli('--refresh')['code'], 'unchanged')
        self.source.write_bytes(raw.replace(b'%2001', b'%2099'))
        self.cli('--refresh', error='invalid_profile')
        lines = [line.partition(b'#')[0] for line in raw.splitlines()]
        self.source.write_bytes(b''.join(url + f'#PWB%20{i:02d}\n'.encode() for i, url in enumerate(lines[::-1], 1)))
        self.cli('--refresh', error='incomparable_checks')
        self.assertEqual(self.destination.read_bytes(), winner)

    def test_single_use_and_exact_observations_even_if_order_does_not_change(self):
        for i in range(3):
            self.observe(i, 30 - i)
        self.body['max_exits'] = 2
        save = self.review()
        self.observe(2, 28, age=1)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.desktop.action(save)
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.desktop.action(dict(self.review(), include_measurements=False))
        save = self.review()
        result = self.desktop.action(save)
        self.assertEqual(result['report']['included_positions'], [2, 1])
        rows = json.loads(result['measurements'])['results']
        self.assertEqual([row['checks'] for row in rows], [2, 1])
        self.assertNotIn('private-', result['content'])
        with self.assertRaisesRegex(personal.PersonalError, 'preview_expired'):
            self.desktop.action(save)

    def test_missing_latency_different_profiles_or_tied_times_keep_manual_save_available(self):
        self.observe(0, 15)
        self.observe(1, 20)
        self.observe(2, None)
        with self.assertRaisesRegex(personal.PersonalError, 'incomparable_checks'):
            self.review()
        self.observe(2, 10, age=1, target='https://other.invalid/')
        with self.assertRaisesRegex(personal.PersonalError, 'incomparable_checks'):
            self.review()
        self.observe(2, 10, age=1)
        with self.assertRaisesRegex(personal.PersonalError, 'incomparable_checks'):
            self.review()
        del self.body['include_measurements']
        manual = self.desktop.action(self.review())
        self.assertNotIn('measurements', manual)
        self.assertEqual(manual['report']['exits'], 3)
