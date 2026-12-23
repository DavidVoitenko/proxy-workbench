"""Offline recovery analysis, using a disposable native SQLite journal."""
from copy import deepcopy
import json
import unittest

from tests.proxies.checks import test_health_history171 as native
from tests.proxies.health.test_target_health_regression import control


START = 1_700_000_000


class Recovery(unittest.TestCase):
    # Reuse the native job writer, simulated HTTP transport, network guard
    # and CLI privacy checks without inheriting the other test methods.
    seed = native.HealthHistory.seed
    cli = native.HealthHistory.cli

    def setUp(self):
        native.HealthHistory.setUp(self)
        self.seed('cut', 200, 503, 'limit')
        rows = list(self.conn.execute("SELECT * FROM observations"))
        self.templates = {}
        for record in rows:
            row = json.loads(record['verdict'])
            index = int(row['proxy'].split('.')[-1].split(':')[0])
            self.templates[{1: 'cut', 2: 200, 3: 503, 4: 'limit'}[index]] = row
            if index == 1:
                self.saved = dict(record)
        self.conn.execute("UPDATE job SET created_at=1, profile_revision=2")
        self.job = dict(self.conn.execute("SELECT * FROM job").fetchone())
        self.keys = []
        self.controls = {}
        self.args = ['--data', self.home, '--recovery', '--item', 1]

    def insert(self, table, record):
        self.conn.execute(f"INSERT INTO {table} ({','.join(record)}) VALUES ({','.join('?'*len(record))})",
                          tuple(record.values()))

    def add(self, offset, kind, direct=None, *, delay=0, change=None, revision=1):
        key = f'job-{len(self.keys):016x}'
        at = START + offset
        self.keys.append(key)
        self.insert('job', dict(self.job, id=key, profile_revision=revision, created_at=START + len(self.keys)))
        row = deepcopy(self.templates[kind])
        anchor = self.templates['cut']
        row.update(proxy=anchor['proxy'], endpoint_id=anchor['endpoint_id'], job_id=key, checked_at=at,
                   valid_until=at+120, profile_revision=revision)
        if kind == 200:
            for sample in row['samples']:
                sample.update(bytes=128)
            row['probe_targets'][0].update(bytes=256)
        if change:
            change(row)
        self.insert('observations', dict(self.saved, id=key, job_id=key, started_at=at, finished_at=at+1,
                                         profile_revision=revision, verdict=json.dumps(row)))
        self.insert('job_item', dict(job_id=key, item_id=key, endpoint_id=anchor['endpoint_id'], state='done',
                                     access_id=row['access_id'], access_revision=1, observation_id=key))
        if direct:
            self.controls[key] = dict(control=control(direct).to_dict(), control_at=at+delay)
        return key

    def run_report(self, *args, error=None):
        self.conn.commit()
        before = list(self.conn.iterdump())
        path = self.home / 'PRIVATE-controls.json'
        if self.controls:
            path.write_text(json.dumps(self.controls))
            args = (*args, '--controls', path)
        report = self.cli(*self.args, *args, error=error)
        self.assertEqual(before, list(self.conn.iterdump()))
        if report:
            self.assertNotIn(str(START)[:8], json.dumps(report))
            self.assertNotIn(self.templates['cut']['network_id'], json.dumps(report))
        return report

    def test_interruption_windows_duration_recovery_and_recurrence_without_control(self):
        for offset, kind in [(0, 'cut'), (60, 'cut'), (120, 'cut'), (190, 'limit'), (260, 200), (330, 'cut')]:
            self.add(offset, kind)
        report = self.run_report()
        self.assertEqual((report['total'], report['sampled'], report['unavailable']), (6, 6, 0))
        target, = report['targets']
        self.assertEqual(target['service']['incidents'], 0)
        observed = target['observed']
        self.assertEqual([w['event'] for w in observed['windows']],
                         ['incident', 'repeated', None, 'recovery', 'recurrence'])
        self.assertEqual(observed['episodes'], [
            dict(first_failure_s=0, failure_span_s=120, time_to_recovery_s=260),
            dict(first_failure_s=330, failure_span_s=0, time_to_recovery_s=None)])
        self.assertEqual((observed['incidents'], observed['recurrences'], observed['recoveries']), (2, 1, 1))

    def test_partial_or_shorter_successes_do_not_show_progress_beyond_a_cut(self):
        def short(row):
            row['samples'][0].update(bytes=101)
            row['probe_targets'][0].update(bytes=229)
        self.add(0, 'cut')
        self.add(100, 200, change=short)
        self.add(200, 200, change=lambda row: row['probe_targets'][0].update(bytes=1))
        self.add(300, 200)
        series = self.run_report()['targets'][0]['observed']
        self.assertEqual(series['episodes'][0]['time_to_recovery_s'], 300)
        self.assertEqual(series['windows'][1]['reasons'], ['read_progress_unconfirmed'])
        self.assertEqual(series['windows'][2]['reasons'], ['conflict'])

    def test_separate_paired_service_incident_and_recovery(self):
        self.add(0, 503, 503, delay=60)
        self.add(120, 200, 503)
        self.add(240, 200, 200, delay=61)
        self.add(360, 200, 200, change=lambda row: row.update(valid_until=row['checked_at']+2), delay=2)
        self.add(480, 200, 200)
        key = self.add(600, 503, 503)
        target, = self.run_report('--job-id', key)['targets']
        service = target['service']
        self.assertEqual([w['reasons'] for w in service['windows']],
                         [[], ['conflict'], ['control_stale'], ['control_stale'], [], []])
        for series in (service, target['observed']):
            self.assertEqual(series['episodes'][0]['time_to_recovery_s'], 480)
            self.assertEqual(series['recurrences'], 1)

    def test_unreliable_pass_same_window_and_changed_scope_do_not_close_incident(self):
        self.add(0, 503, 503)
        self.add(120, 200, 200)
        self.add(180, 503, 503)
        self.add(240, 200, 200, change=lambda row: row.update(aborted=True))
        self.add(360, 200, 200, change=lambda row: row['samples'][0].update(wire={'status': 503}))
        self.add(480, 200, 200, change=lambda row: row['probe_targets'][0].update(successes=1))
        self.add(600, 200, change=lambda row: row.update(network_id='other'))
        self.add(720, 200, revision=2)
        key = self.add(840, 'limit')
        self.add(960, 200)
        result = self.run_report('--job-id', key)
        self.assertEqual((result['total'], result['unavailable']), (8, 1))
        for field in ('observed', 'service'):
            series = result['targets'][0][field]
            self.assertEqual((series['incidents'], series['recoveries']), (1, 0))
            self.assertEqual(series['windows'][1]['finding'], 'unstable')

    def test_direct_device_failure_and_path_failure_do_not_imply_target_failure(self):
        def connection(row):
            for sample in row['samples']:
                sample.update(status=None, error='ConnectTimeout', error_stage='tcp', error_code='TCP_TIMEOUT')
            row['probe_targets'][0].update(status=None, http_responses=0, code='TCP_TIMEOUT', stage='tcp')

        key = self.add(0, 'cut', 200, change=connection)
        device = self.controls[key]['control']
        device.update(state='device_network', checked=2, limit=2, code='DEVICE_NETWORK_DOWN')
        device['probes'].pop()
        device['probes'][1].update(ok=False, code='DEVICE_NETWORK_DOWN')
        self.add(100, 'cut', 200, change=connection)
        self.add(200, 200, 200)
        target, = self.run_report()['targets']
        self.assertEqual([w['finding'] for w in target['service']['windows']],
                         ['device_network', 'connection', 'passed'])
        self.assertEqual(target['service']['incidents'], 0)
        self.assertEqual(target['observed']['recoveries'], 1)

    def test_cap_ambiguous_control_and_bad_switches(self):
        first = self.add(0, 503, 503)
        for i in range(1, 21):
            self.add(i * 120, 200)
        self.run_report(error='history_unavailable')
        self.controls.clear()
        report = self.run_report()
        self.assertEqual(report['sampled'], 20)
        self.assertEqual(report['targets'][0]['observed']['incidents'], 0)
        self.run_report('--job-id', first, error='history_unavailable')
        self.cli('--data', self.home, '--recovery', error='invalid_arguments')
        self.cli('--data', self.home, '--controls', 'PRIVATE', error='invalid_arguments')
        self.cli(*self.args, '--recovery', error='invalid_arguments')
