"""Offline cross-job comparisons through the public service-evidence command."""
import json
import unittest

from proxy_workbench.base.storage import db
from tests.proxies.checks import test_target_health183 as batch
from tests.native import test_health_recovery172 as recovery


_OK = [batch._OK] * 3
_SERVICE = [(503, 200, 200)] * 3
_NETWORK = [batch._DOWN] * 3
_PATH = [batch._DOWN, batch._OK, batch._OK]


class Peers(unittest.TestCase):
    journal = batch.Batch.journal
    fill = batch.Batch.fill
    direct = batch.Batch.direct
    cli = batch.Batch.cli
    seed = batch.Batch.seed
    insert = recovery.Recovery.insert

    def setUp(self):
        batch.Batch.setUp(self)
        self.recovery_args = ('--data', self.home, '--recovery', '--item', 1)

    def series(self):
        self.journal()
        self.job = dict(self.conn.execute("SELECT * FROM job").fetchone())
        self.conn.execute("UPDATE job SET created_at=1, profile_revision=2")
        self.records = [dict(self.conn.execute("SELECT * FROM observations WHERE id=?", (key,)).fetchone())
                        for key in self.ids]
        self.number = 0

    def add(self, offset, outcomes, status, *, delay=10, reverse=False, change=None):
        self.number += 1
        self.key = f'job-{self.number:016x}'
        self.insert('job', dict(self.job, id=self.key, created_at=batch._START + self.number))
        self.ids = [f'{self.key}-{i}' for i in range(len(self.records))]
        for key, record in zip(self.ids, self.records):
            self.original[key] = json.dumps(dict(json.loads(record['verdict']), job_id=self.key))
            self.insert('observations', dict(record, id=key, job_id=self.key))
        pairs = list(zip(self.ids, self.records))
        for key, record in reversed(pairs) if reverse else pairs:
            self.insert('job_item', dict(job_id=self.key, item_id=key, endpoint_id=record['endpoint_id'],
                                         state='done', access_id=db.PUBLIC_ACCESS_ID, access_revision=1,
                                         observation_id=key))
        self.fill(outcomes, offsets=[offset + i for i in range(3)], change=change)
        if delay is not None:
            self.direct(status, offset + delay)
        return self.key

    def report(self, *args):
        before = list(self.conn.iterdump())
        report = self.cli('--peers', *self.recovery_args, *args)
        self.assertEqual(before, list(self.conn.iterdump()))
        self.assertNotIn(str(batch._START), json.dumps(report))
        self.assertNotIn(self.config['request_profile_digest'], json.dumps(report))
        self.assertEqual(len(report['peers']['comparisons']), report['sampled'])
        return report['peers']

    def test_different_causes_and_recovery_with_reordered_queues(self):
        self.series()
        self.add(0, _PATH, 200, reverse=True)
        self.add(100, _NETWORK, None)
        self.add(200, _SERVICE, 503)
        self.add(300, _SERVICE, 503)
        self.add(400, _OK, 200, delay=None)
        self.add(500, _OK, 200)
        self.add(600, _PATH[::-1], 200, reverse=True)
        self.add(700, _PATH, 200)
        result = self.report()
        self.assertEqual([w['finding'] for w in result['windows']],
                         ['connection', 'device_network', 'http_503', 'http_503', 'unknown',
                          'passed', 'unknown', 'connection'])
        self.assertEqual([w['events'] for w in result['windows']],
                         [{'path': 'incident'}, {'device_network': 'incident'}, {'target': 'incident'},
                          {'target': 'repeated'}, {}, {k: 'recovery' for k in ('target', 'device_network', 'path')},
                          {}, {'path': 'recurrence'}])
        self.assertEqual(result['comparisons'][6]['signal'], 'other_address')
        self.assertEqual(result['causes']['target']['episodes'],
                         [dict(first_failure_s=200, failure_span_s=100, time_to_recovery_s=300)])
        self.assertEqual(result['causes']['device_network']['recoveries'], 1)
        self.assertEqual(result['causes']['path']['recurrences'], 1)

    def test_recurrences_stay_separate_and_existing_timelines_are_preserved(self):
        self.series()
        for i, (outcomes, status) in enumerate([(_NETWORK, None), (_SERVICE, 503), (_PATH, 200),
                                               (_OK, 200), (_SERVICE, 503), (_NETWORK, None), (_PATH, 200)]):
            self.add(i * 120, outcomes, status)
        previous = self.cli(*self.recovery_args)
        report = self.cli(*self.recovery_args, '--peers')
        peers = report.pop('peers')
        self.assertEqual(report, previous)
        for cause in ('path', 'target', 'device_network'):
            result = peers['causes'][cause]
            self.assertEqual((result['incidents'], result['recoveries'], result['recurrences']), (2, 1, 1))
            self.assertIsNone(result['episodes'][1]['time_to_recovery_s'])
        self.assertEqual([w['events'] for w in peers['windows'][-3:]],
                         [{'target': 'recurrence'}, {'device_network': 'recurrence'}, {'path': 'recurrence'}])

    def test_bad_evidence_does_not_close_or_create_episodes(self):
        self.series()
        self.add(0, _SERVICE, 503)
        self.add(120, _OK, 200, delay=61)
        self.add(240, _OK, 503)
        self.add(360, _PATH, 200, change=lambda i, r: r.update(network_id='PRIVATE') if i == 1 else None)
        self.add(480, _OK, 200, change=lambda i, r: r.update(network_id='PRIVATE') if i == 0 else None)
        self.add(600, _OK, 200)
        self.direct(200, 610)  # two records make this control ambiguous
        key = self.add(720, _SERVICE, 503)
        self.add(840, _OK, 200)
        result = self.report('--job-id', key)
        self.assertEqual([w['events'] for w in result['windows']],
                         [{'target': 'incident'}, {}, {}, {}, {}, {}, {'target': 'repeated'}])
        self.assertEqual(result['comparisons'][4]['signal'], 'unavailable')
        self.assertEqual(result['causes']['path']['incidents'], 0)
        self.assertEqual(result['causes']['target']['recoveries'], 0)

    def test_overlapping_jobs_and_conflicting_statuses(self):
        self.series()
        self.add(0, _SERVICE, 503)
        self.add(30, _OK, 200)
        self.add(120, _PATH, 200)
        self.add(180, _OK, 200)
        self.add(300, _SERVICE, 503)
        self.add(320, [(504, 200, 200)] * 3, 504)
        result = self.report()
        self.assertEqual([w['finding'] for w in result['windows']], ['unstable', 'unknown', 'unstable'])
        self.assertEqual(result['windows'][1]['reasons'], ['extended_window'])
        self.assertTrue(all(not w['events'] for w in result['windows']))

    def test_match_exact_batch_window_before_detail_limit_and_block_untimed_gaps(self):
        self.journal(25)
        self.fill(_PATH + [batch._OK] * 22, offsets=[0, 1, 2] + [120*i for i in range(1, 23)])
        self.direct(200)
        comparison, = self.report()['comparisons']
        self.assertEqual((comparison['signal'], comparison['rows']), ('connection', 3))
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.ids[-1],))
        self.conn.commit()
        self.assertEqual(self.report()['comparisons'][0]['signal'], 'untimed_items')

    def test_switches_reject_supplied_controls_and_require_recovery(self):
        for args in (('--file', 'PRIVATE'), ('--data', self.home), ('--data', self.home, '--batch'),
                     (*self.recovery_args, '--controls', 'PRIVATE'), (*self.recovery_args, '--peers'),
                     (*self.recovery_args, '--control', 'PRIVATE', '--job-id', 'PRIVATE', '--control-at', 10)):
            self.cli('--peers', *args, error='invalid_arguments')
