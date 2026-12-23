"""One explicit CLI control mid-queue and independent offline interval reports."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.health import history
from tests.proxies.checks import test_health_history171 as native
from tests.proxies.health import test_service_history178 as direct
from tests.proxies.jobs import test_outages200 as jobs
from tests.base.storage import test_target_health_peers as peers


_START = peers.batch._START
_OK = peers.batch._OK
_DOWN = peers.batch._DOWN
_SERVICE = peers._SERVICE[0]


class Controls(unittest.TestCase):
    setUp = direct.SavedControls.setUp
    cli = native.HealthHistory.cli
    seed = native.HealthHistory.seed
    insert = jobs.Outages.insert
    series = jobs.Outages.series
    direct = jobs.Outages.direct
    batch = jobs.Outages.batch

    def journal(self):
        peers.batch.Batch.journal(self, 5)

    def fill(self, outcomes, *, offsets, change):
        peers.batch.Batch.fill(self, outcomes, offsets=self.offsets, change=change)

    def queue(self, offsets, outcomes, *, at=None, status='offline', change=None):
        self.offsets = offsets
        key = jobs.Outages.add(self, 0, outcomes, status, delay=at, change=change)
        self.conn.execute('UPDATE job SET started_at=?, finished_at=? WHERE id=?',
                          (_START+self.number, _START+max(offsets)+2, key))
        self.conn.commit()
        return key

    def live(self):
        self.series()
        self.queue([5, 116, 117, 118, 205], [_OK, _SERVICE, _SERVICE, _SERVICE, _OK])
        self.conn.execute("UPDATE job SET state='running',finished_at=NULL WHERE id=?", (self.key,))
        self.conn.execute("UPDATE job_item SET state='pending',observation_id=NULL WHERE observation_id=?",
                          (self.ids[-1],))
        self.conn.commit()

    def control(self, at, status=503, *options):
        config = self.config
        self.config = self.home / 'PRIVATE.json'
        self.config.write_text(json.dumps(dict(targets=[dict(url=t['url']) for t in config['targets']])))
        with patch('time.time', return_value=_START+at):
            direct.SavedControls.control(self, status, '--profile-id', native.PROFILE, *options)
        self.config = config

    def checkpoint(self):
        return self.conn.execute('SELECT state_json FROM checkpoint WHERE name=?', (history._CONTROL,)).fetchall()

    def finish(self):
        self.conn.execute("UPDATE job_item SET state='done',observation_id=item_id WHERE job_id=?", (self.key,))
        self.conn.execute("UPDATE job SET state='succeeded',finished_at=? WHERE id=?", (_START+206, self.key))
        self.conn.commit()

    def test_explicit_control_during_a_check_survives_later_rows(self):
        self.live()
        self.control(120)
        (saved,), = self.checkpoint()
        self.assertTrue(json.loads(saved)['facts']['live'])
        for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', 'example.com', '1.1.1.1', 'job-'):
            self.assertNotIn(marker, saved)
        self.finish()
        result = self.batch()
        self.assertEqual(result['diagnosis']['finding'], 'unknown')
        observed = result['control_window']
        self.assertEqual([observed[k] for k in ('before', 'rows', 'after', 'control_offset_s')], [1, 3, 1, 115])
        self.assertEqual(observed['diagnosis']['finding'], 'target')
        self.assertEqual(observed['diagnosis']['status'], 503)
        self.assertEqual([m[0]['control'] for m in self.cli('--data', self.home)['measurements']],
                         ['missing', 'http_503', 'http_503', 'http_503', 'missing'])
        # An observation begun before the probe but finished afterwards
        # can no longer confirm this window.
        self.conn.execute('UPDATE observations SET finished_at=? WHERE id=?', (_START+121, self.ids[1]))
        self.conn.commit()
        self.assertEqual(self.batch()['control_window']['diagnosis']['finding'], 'unknown')

    def test_no_live_binding_to_expired_or_ambiguous_jobs_and_no_second_vote(self):
        self.live()
        self.control(190)
        self.control(120, 503, '--profile-revision', '2')
        self.assertFalse(self.checkpoint())
        self.insert('job', dict(self.job, id='job-5555555555555555', state='running',
                                created_at=_START, started_at=_START, finished_at=None))
        self.conn.commit()
        self.control(120)
        self.assertFalse(self.checkpoint())
        self.conn.execute("UPDATE job SET state='paused' WHERE id='job-5555555555555555'")
        self.conn.commit()
        self.control(120)
        self.control(121, 200)
        self.assertEqual(self.checkpoint()[0][0], '{}')
        self.finish()
        self.assertNotIn('control_window', self.batch())

    def test_independent_tail_and_head_confirm_only_the_observed_period(self):
        self.series()
        self.queue([10, 65, 110, 125, 160], [_OK, _OK, _DOWN, _DOWN, _DOWN], at=170)
        self.queue([205, 206, 207, 325, 360], [_DOWN]*3 + [_OK]*2, at=210)
        result = self.batch()
        self.assertEqual(result['diagnosis']['finding'], 'unknown')
        self.assertEqual(result['connectivity']['incidents'], 0)
        scoped = result['control_history']
        self.assertEqual(scoped['diagnosis']['finding'], 'internet_connection')
        self.assertEqual(scoped['diagnosis']['control_times'], 2)
        self.assertEqual(scoped['episodes'], [dict(first_failure_s=0, failure_span_s=95, time_to_recovery_s=None)])
        self.assertEqual([w['control_times'] for w in scoped['windows']], [1, 1])

    def test_rows_recorded_during_the_probe_are_outside_the_observed_period(self):
        self.live()
        scope, _ = history._profile(self.conn, self.key)
        value = peers.batch.control(503).to_dict()
        history.save_control(self.conn, self.config, scope['profile_id'], 1, value, _START+120, _START+125)
        self.finish()
        self.conn.execute("""UPDATE observations SET started_at=?,finished_at=?,
                          verdict=json_set(verdict, '$.checked_at', ?) WHERE id=?""",
                          (_START+122, _START+123, _START+122, self.ids[-1]))
        self.conn.commit()
        # Include an earlier job so the separate cross-job verdict must
        # account for an unpaired row during this control.
        selected = self.key
        prior = self.queue([2, 3, 4, 5, 6], [_OK]*5, at=8, status=200)
        self.conn.execute('UPDATE job SET created_at=? WHERE id=?', (_START, prior))
        self.conn.commit()
        result = self.batch(selected)
        window = result['control_window']
        self.assertEqual((window['rows'], window['after'], window['diagnosis']['finding']), (3, 1, 'target'))
        self.assertEqual(result['control_history']['diagnosis']['reason'], 'unpaired_observations')

    def test_uncovered_rows_between_controls_and_inside_a_merged_window(self):
        self.series()
        self.queue([5, 10, 100, 101, 102], [_DOWN]*5, at=110)
        self.queue([125, 200, 201, 202, 350], [_OK] + [_DOWN]*4, at=210)
        scoped = self.batch()['control_history']
        self.assertTrue(scoped['windows'][-1]['gap_before'])
        self.assertEqual(scoped['incidents'], 0)
        self.queue([360, 361, 362, 380, 381], [_DOWN]*3 + [_OK]*2, at=365)
        self.queue([390, 391, 392, 520, 530], [_DOWN]*5, at=400)
        scoped = self.batch()['control_history']
        self.assertEqual(scoped['windows'][-1]['reasons'], ['unpaired_observations'])
        self.assertEqual(scoped['incidents'], 0)

    def test_missing_data_limit_or_conflict_cannot_confirm_the_control_window(self):
        self.series()
        for bad in ((429, 200, 200), _OK, _SERVICE):
            self.queue([5, 110, 111, 112, 115], [_OK, _SERVICE, _SERVICE, _SERVICE, bad], at=120, status=503,
                       change=lambda i, r: r.update(budget_limited=True) if i == 4 and bad == _SERVICE else None)
            self.assertNotEqual(self.batch()['control_window']['diagnosis']['finding'], 'target')
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE observation_id=?', (self.ids[0],))
        self.conn.commit()
        self.assertNotIn('control_window', self.batch())
