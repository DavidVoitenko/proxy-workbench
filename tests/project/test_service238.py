"""Follow up a saved queue via the offline service-evidence --batch command."""
import json
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.jobs import test_outages200 as jobs
from tests.proxies.health import test_pause236 as pauses
from tests.base.storage import test_target_health_peers as peers

_OK, _DOWN = peers.batch._OK, peers.batch._DOWN


class FollowUp(unittest.TestCase):
    setUp = jobs.Outages.setUp
    cli = jobs.Outages.cli
    seed = jobs.Outages.seed
    journal = jobs.Outages.journal
    series = jobs.Outages.series
    add = jobs.Outages.add
    insert = jobs.Outages.insert
    fill = jobs.Outages.fill
    direct = jobs.Outages.direct
    batch = jobs.Outages.batch

    def test_missing_conflicting_and_mixed_checks_including_omitted_intervals(self):
        self.journal(25)
        self.fill([(502, 502, 504), ((503, 200), 200, 200), _DOWN] + [_OK] * 22,
                  offsets=[i * 61 for i in range(25)],
                  change=lambda i, r: r['samples'][1].update(attempt=2) if i == 2 else None)
        self.conn.execute("UPDATE job_item SET observation_id=NULL WHERE observation_id=?", (self.ids[-1],))
        self.conn.execute("UPDATE observations SET verdict='PRIVATE' WHERE id=?", (self.ids[-2],))
        self.conn.commit()
        result = self.batch()
        self.assertEqual(result['omitted_windows'], 4)
        review = result['follow_up']
        self.assertEqual((review['items'], review['checks']), (5, 13))
        reasons = review['reasons']
        self.assertEqual(reasons['http_502'], dict(items=1, by_target=[1, 1, 0]))
        self.assertEqual(reasons['http_504'], dict(items=1, by_target=[0, 0, 1]))
        self.assertEqual(reasons['unstable']['by_target'], [1, 0, 0])
        self.assertEqual(reasons['incomplete']['by_target'], [0, 1, 0])
        self.assertEqual(reasons['connection']['by_target'], [1, 0, 1])
        for key in ('untimed', 'unavailable'):
            self.assertEqual(reasons[key], dict(items=1, by_target=[1, 1, 1]))
        self.assertEqual((review['next_step'], review['retry']), ('unknown', 'unknown'))

    def test_history_supports_advice_but_never_increases_counts(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.add(100, peers._NETWORK, 'offline')
        result = self.batch()
        self.assertEqual(result['diagnosis']['finding'], 'internet_connection')
        follow = result['follow_up']
        self.assertEqual((follow['next_step'], follow['items'], follow['checks']), ('check_network', 3, 9))
        self.assertEqual(follow['reasons'], dict(connection=dict(items=3, by_target=[3, 3, 3])))
        self.add(200, peers._PATH, 200, reverse=True)
        review = self.batch()
        self.assertEqual(review['diagnosis']['failed_item'], 3)
        follow = review['follow_up']
        self.assertEqual((follow['next_step'], follow['items'], follow['checks']), ('inspect_path', 1, 3))
        self.add(300, peers._OK, 200)
        self.assertEqual(self.batch()['follow_up'], dict(items=0, checks=0, reasons={},
                                                        next_step='none', retry='not_indicated'))

    def test_only_verified_diagnoses_supply_path_or_service_advice(self):
        self.journal()
        self.fill(peers._PATH)
        result = self.batch()['follow_up']
        self.assertEqual((result['next_step'], result['retry']), ('unknown', 'unknown'))
        self.direct(200, 10)
        self.fill([(200, 504, 200)] * 3)
        result = self.batch()['follow_up']
        self.assertEqual((result['next_step'], result['retry']), ('review_service', 'unknown'))
        self.assertEqual(result['reasons'], dict(http_504=dict(items=3, by_target=[0, 3, 0])))

    def test_control_window_and_duplicate_links_do_not_repeat_observations(self):
        self.journal(5)
        self.fill([_OK] + peers._SERVICE + [_OK], offsets=[0, 75, 76, 77, 140])
        self.direct(503, 80)
        result = self.batch()
        self.assertEqual(result['control_window']['rows'], 3)
        self.assertEqual(result['follow_up']['reasons'], dict(http_503=dict(items=3, by_target=[3, 0, 0])))
        self.conn.execute('''UPDATE job_item SET endpoint_id=(SELECT endpoint_id FROM observations WHERE id=?),
                             observation_id=? WHERE observation_id=?''', (self.ids[1], self.ids[1], self.ids[2]))
        self.conn.commit()
        review = self.batch()['follow_up']
        self.assertEqual(review['reasons']['http_503'], dict(items=2, by_target=[2, 0, 0]))
        self.assertEqual(review['reasons']['duplicate_observation'], dict(items=1, by_target=[1, 1, 1]))
        self.assertEqual((review['items'], review['checks'], review['next_step']), (3, 5, 'unknown'))


class Paused(unittest.TestCase):
    setUp = pauses.PausedBatch.setUp
    client = pauses.PausedBatch.client
    run_job = pauses.PausedBatch.run_job
    cli = pauses.PausedBatch.cli
    batch = pauses.PausedBatch.batch

    def test_a_pause_is_one_queue_gap_per_service_and_never_permission(self):
        self.config['attempts'] = 2
        self.config['targets'].append(dict(self.config['targets'][0], url='https://two.invalid/'))
        self.conn.execute('UPDATE profiles SET config=?', (json.dumps(self.config),))
        self.conn.commit()
        result = self.run_job(200, httpx.Response(503, headers={'Retry-After': '90'}), 200)
        until = result['result']['next_attempt_at']
        calls = len(self.calls)
        for delta, step, retry in ((-.1, 'wait_for_pause', 'after_pause_and_confirmation'),
                                   (0, 'confirm_before_retry', 'confirmation_required')):
            with patch('time.time', return_value=until + delta):
                report = self.batch()
            review = report['follow_up']
            self.assertEqual((review['next_step'], review['retry']), (step, retry))
            self.assertEqual((review['items'], review['checks']), (2, 4))
            self.assertEqual(review['reasons'], dict(pending=dict(items=2, by_target=[2, 2])))
            self.assertEqual(report['diagnosis']['finding'], 'unknown')
        self.assertEqual(len(self.calls), calls)

    def test_one_attempt_is_complete_but_lacks_repetition(self):
        result = self.run_job(200)
        follow = self.batch(result['job_id'])['follow_up']
        self.assertEqual(follow['reasons'], dict(insufficient_attempts=dict(items=1, by_target=[1])))
        self.assertEqual(follow['retry'], 'unknown')

    def test_no_countdown_without_verified_deadline(self):
        key = self.run_job(429)['job_id']
        review = self.batch(key)['follow_up']
        self.assertEqual((review['retry'], review['next_step']), ('unknown', 'confirm_before_retry'))
        self.conn.execute("UPDATE checkpoint SET state_json='{}' WHERE name='execution'")
        self.conn.commit()
        review = self.batch(key)['follow_up']
        self.assertEqual(review, dict(items=1, checks=1, reasons=dict(untimed=dict(items=1, by_target=[1])),
                                      next_step='unknown', retry='unknown'))
