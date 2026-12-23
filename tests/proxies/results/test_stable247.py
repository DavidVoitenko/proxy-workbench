"""Bound the work of a cold rating without relaxing its evidence or read limits."""
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.results import quality
from proxy_workbench.proxies.health import summary as target_health
from tests.web.api import test_stable245 as stable


class ColdStability(unittest.TestCase):
    setUp = stable.StableResults.setUp
    add = stable.StableResults.add
    observe = stable.StableResults.observe
    publish = stable.StableResults.publish
    request = stable.StableResults.request

    def test_validate_profile_once_per_batch_but_every_slot_in_each_verdict(self):
        passed = dict(target=0, attempt=1, ok=True, status=200)
        invalid = (
            dict(samples=[passed, passed]),
            dict(samples=[passed, dict(passed, attempt=4)]),
            dict(samples=[passed, dict(passed, target=2)]),
            dict(samples=[passed, dict(passed, target=True)]),
            dict(samples=[passed, dict(passed, target=1, ok=1)]),
            dict(samples=[passed, dict(passed, target=1, mode='tcp')]),
            dict(mode='tcp'),
        )
        for n, change in enumerate(invalid):
            row = self.add(n, '++++')
            self.observe(row, self.now - 10, **change)
        good = self.add(8, '++++')
        self.observe(good, self.now - 10, samples=[dict(passed, target=1), passed])
        self.publish()
        with patch.object(target_health, 'checks_transfer', wraps=target_health.checks_transfer) as mode:
            self.assertEqual([r['proxy'] for r in self.request().json()['items']], [good['proxy']])
            self.assertLessEqual(mode.call_count, 2)

    def test_tenth_confirmed_timestamp_still_rejects_ties_but_older_bytes_count(self):
        row = self.add(1, '++++++++--' + '+' * 30)
        self.publish()
        with patch.object(quality, '_observation', wraps=quality._observation) as decode:
            response = self.request()
            self.assertEqual(response.json()['total'], 1)
            self.assertEqual(decode.call_count, 10)
        with self.conn:
            self.observe(row, self.now - 11, '?')  # inconclusive at the tenth timestamp
        self.request(tag=response.headers['etag'], status=304)
        with self.conn:
            self.observe(row, self.now - 11, '+')
        self.assertEqual(self.request(tag=response.headers['etag']).json()['total'], 0)
        with self.conn:
            self.conn.execute('DELETE FROM observations WHERE started_at=?', (self.now - 11,))
        self.assertEqual(self.request().json()['total'], 1)
        total, = self.conn.execute('SELECT sum(length(CAST(verdict AS BLOB))) FROM observations').fetchone()
        with patch.object(quality, 'BYTE_LIMIT', total - 1):
            self.publish()
            self.assertEqual(self.request().json()['total'], 0)
        with patch.object(quality, 'BYTE_LIMIT', total):
            self.publish()
            self.assertEqual(self.request().json()['total'], 1)
        with self.conn:
            self.conn.execute('UPDATE observations SET verdict=zeroblob(?) WHERE started_at=?',
                              (quality.VERDICT_LIMIT + 1, self.now - 41))
        self.assertEqual(self.request().json()['total'], 0)

    def test_rejected_histories_do_not_hide_the_next_endpoint(self):
        self.add(1, '-' + '+' * 20)
        self.add(2, '+---' + '+' * 20)
        self.add(3, '++++++++++', oldest=self.now - 10)
        good = self.add(4, '+--+++++++')
        self.publish()
        with patch.object(quality, '_observation', wraps=quality._observation) as decode:
            self.assertEqual([r['proxy'] for r in self.request().json()['items']], [good['proxy']])
            self.assertEqual(decode.call_count, 1 + 4 + 10 + 10)
