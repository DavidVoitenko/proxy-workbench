"""Offline batch diagnosis via the normal CLI, real queue and measurement writer."""
import json
from types import SimpleNamespace
import unittest

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.health import history
from tests.proxies.checks import test_health_history171 as native
from tests.proxies.health.test_target_health_regression import control


_START = 1_700_000_000
_OK = (200, 200, 200)
_DOWN = (None, None, None)


class Batch(unittest.TestCase):
    setUp = native.HealthHistory.setUp
    cli = native.HealthHistory.cli
    seed = native.HealthHistory.seed

    def journal(self, n=3):
        self.key = self.seed(*([200] * n))
        self.config = proxytool.validate_targets(
            [dict(url=url) for url in (native.URL, 'https://other.invalid/', 'https://third.invalid/')],
            SimpleNamespace(attempts=2, timeout=2, max_bytes=1024))
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(self.config), native.PROFILE))
        self.ids = [r[0] for r in self.conn.execute('SELECT observation_id FROM job_item ORDER BY rowid')]
        self.original = dict(self.conn.execute('SELECT id,verdict FROM observations'))
        self.args = ('--data', self.home, '--job-id', self.key, '--batch')

    def fill(self, outcomes, *, offsets=None, change=None):
        for i, (key, statuses) in enumerate(zip(self.ids, outcomes, strict=True)):
            at = _START + (offsets[i] if offsets else i)
            row = json.loads(self.original[key])
            samples = []
            for attempt in (1, 2):
                for target, status in enumerate(statuses):
                    if type(status) is tuple:
                        status = status[attempt-1]
                    s = dict(target=target, attempt=attempt, status=status, ok=status == 200, ms=1, bytes=0)
                    if status is None:
                        s.update(error='ConnectTimeout', error_code='TCP_TIMEOUT', error_stage='tcp')
                    elif status != 200:
                        s.update(error=f'HTTP_{status}', error_code='HTTP_5XX', error_stage='target')
                    samples.append(s)
            mode, _ = proxytool.probe_plan(self.config)
            summary = proxytool.plan_outcome_of(row['proxy'], self.config, mode, samples)
            row.update(proxytool.summarize(row['proxy'], samples, self.config))
            proxytool._stamp_evidence(row, summary)
            row.update(check_passed=summary.ok, checked_at=at, valid_until=at+120)
            if change:
                change(i, row)
            self.conn.execute('UPDATE observations SET started_at=?, finished_at=?, verdict=? WHERE id=?',
                              (at, at+1, json.dumps(row), key))
        self.conn.commit()

    def direct(self, status, delay=10):
        scope, _ = history._profile(self.conn, self.key)
        value = control(status).to_dict()
        if status is None:
            value.update(state='device_network', code='DEVICE_NETWORK_DOWN')
            value['probes'][1].update(ok=False, code='DEVICE_NETWORK_DOWN')
        facts = history._facts(self.config, value)
        facts['started'] = _START + delay
        history._write_control(self.conn, scope, self.config, _START + delay, facts)
        self.conn.commit()

    def window(self):
        before = list(self.conn.iterdump())
        report = self.cli(*self.args)
        self.assertEqual(before, list(self.conn.iterdump()))
        self.assertNotIn(str(_START), json.dumps(report))
        self.assertNotIn(self.config['request_profile_digest'], json.dumps(report))
        window, = report['windows']
        return window

    def test_one_control_cannot_confirm_other_services(self):
        self.journal()
        self.fill([(503, 200, 200)] * 3)
        w = self.window()
        self.assertEqual((w['finding'], w['cause'], w['failed_targets']), ('target', 'unknown', [0]))
        self.direct(503)
        self.assertEqual(self.window()['cause'], 'target')
        self.fill([(503, 504, 200)] * 3)
        w = self.window()
        self.assertEqual((w['finding'], w['cause']), ('multiple_targets', 'unknown'))
        self.assertEqual((w['failed_targets'], w['corroborated_target']), ([0, 1], 0))
        self.fill([(200, 504, 200)] * 3)
        w = self.window()
        self.assertEqual((w['failed_targets'], w['cause']), ([1], 'unknown'))
        self.assertNotIn('corroborated_target', w)

    def test_one_failed_path_beyond_default_sample_and_conflicting_control(self):
        self.journal(26)
        self.fill([_OK] * 25 + [_DOWN], offsets=list(reversed(range(26))))
        self.direct(200, 30)
        w = self.window()
        self.assertEqual((w['finding'], w['cause'], w['failed_item']), ('single_address', 'path', 26))
        self.assertEqual(w['first_target_pairs'], {'passed': 25, 'connection': 1})
        self.direct(200, 31)
        self.assertEqual(self.window()['cause'], 'unknown')

    def test_device_failure_and_mixed_attempts(self):
        self.journal()
        self.fill([_DOWN] * 3)
        self.assertEqual(self.window()['cause'], 'unknown')
        self.direct(None)
        w = self.window()
        self.assertEqual((w['finding'], w['cause']), ('shared_connection', 'device_network'))
        self.fill([_OK, ((503, 200), 200, 200), _OK])
        w = self.window()
        self.assertEqual((w['finding'], w['cause']), ('unstable', 'unknown'))
        self.fill([_DOWN, _DOWN, _OK])
        self.assertEqual(self.window()['finding'], 'unknown')

    def test_contradictions_cannot_turn_into_single_address(self):
        self.journal(4)
        self.direct(200)
        for change in (lambda row: row.update(network_id='PRIVATE'),
                       lambda row: row.update(aborted=True),
                       lambda row: row['samples'][0].update(proxy_status=503),
                       lambda row: row['samples'][0].update(wire={'status': 407}),
                       lambda row: row['samples'][0].update(attempt=2),
                       lambda row: row['probe_targets'][0].update(successes=1)):
            self.fill([_DOWN, _OK, _OK, _OK], change=lambda i, row: change(row) if i == 0 else None)
            self.assertEqual(self.window()['finding'], 'unknown')
        self.fill([_DOWN, _OK, _OK, _OK])
        self.conn.execute('UPDATE observations SET profile_revision=2 WHERE id=?', (self.ids[-1],))
        self.assertEqual(self.window()['finding'], 'unknown')
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.ids[-1],))
        report = self.cli(*self.args)
        self.assertEqual((report['total'], report['untimed'], report['unavailable']), (4, 1, 1))
        self.assertIn('untimed_items', report['windows'][0]['reasons'])

    def test_time_boundary_stale_pair_and_bounded_details(self):
        self.journal(24)
        self.fill([(503, 200, 200)] * 24, offsets=[0, 1, 60] + [120 + 61*i for i in range(21)])
        self.direct(503, 61)
        report = self.cli(*self.args)
        self.assertEqual((report['findings'], report['omitted_windows']), ({'target': 1, 'unknown': 21}, 2))
        self.assertEqual(len(report['windows']), 20)
        self.assertEqual(report['windows'][0]['start_offset_s'], 181)
        self.fill([(503, 200, 200)] * 24, offsets=[0, 1, 60] * 8)
        self.assertEqual(self.window()['cause'], 'unknown')

    def test_repeated_endpoints_or_targets_do_not_increase_scope(self):
        self.journal()
        self.fill([_OK] * 3)
        self.assertEqual(self.window()['finding'], 'passed')
        self.config['targets'][1]['url'] = native.URL + '/second'
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(self.config), native.PROFILE))
        self.fill([_DOWN, _OK, _OK])
        self.assertIn('repeated_target_host', self.window()['reasons'])
        self.conn.execute('''UPDATE job_item SET endpoint_id=(SELECT endpoint_id FROM observations WHERE id=?),
                             observation_id=? WHERE observation_id=?''', (self.ids[1], self.ids[1], self.ids[2]))
        self.assertIn('insufficient_endpoint_hosts', self.window()['reasons'])

    def test_switches(self):
        for args in (('--file', 'PRIVATE'), ('--data', self.home, '--item', 1),
                     ('--data', self.home, '--batch'), ('--data', self.home, '--recovery'),
                     ('--data', self.home, '--controls', 'PRIVATE')):
            self.cli('--batch', *args, error='invalid_arguments')
        self.cli('--batch', '--data', self.home, error='history_unavailable')
