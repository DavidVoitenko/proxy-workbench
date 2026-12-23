"""Two paid accesses on one synthetic endpoint, each metered under its own grant."""
from datetime import date, datetime, timedelta
import os
import sys
import unittest

from tests.vpn import test_subscription_meter_flow as fixture


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class PaidSubscriptions(unittest.TestCase):
    setUp = fixture.SubscriptionMeterFlow.setUp
    check = fixture.SubscriptionMeterFlow.check
    connect = fixture.SubscriptionMeterFlow.connect
    transfer = fixture.SubscriptionMeterFlow.transfer
    request = fixture.SubscriptionMeterFlow.request
    issue = fixture.SubscriptionMeterFlow.issue
    cli = fixture.SubscriptionMeterFlow.cli
    denied = fixture.SubscriptionMeterFlow.denied

    def test_paid_expiry_per_exit_and_device_limit_follow_each_grant_independently(self):
        grants = [self.answer, self.subs.issue([dict(id=self.ids[1], revision=1, storage='session')],
                                              kind='links', ttl=600, confirm=True)]
        expires = []
        for pos, identifier in enumerate(self.ids):
            day = date.today() + timedelta(days=5 + pos)
            expires.append(int(datetime.combine(day + timedelta(days=1), datetime.min.time()).timestamp()))
            self.desk.handle('update', dict(ids=[identifier], provider='Synthetic', limit_mb=pos+1,
                                             expires=day.isoformat(), note=''))
        sent = {}

        def assert_header(pos):
            status, headers, _ = self.request(grants[pos]['url'])
            self.assertEqual(status, 200)
            up, down = sent.get(pos, (0, 0))
            remaining = (pos + 1) * 1_000_000 - (up + down)
            self.assertEqual(int(headers['X-PWB-Gateway-Remaining-Bytes']), remaining)
            expected = f'upload={up}; download={down}; total={4096 + pos}' if pos in sent else ''
            self.assertEqual(headers['subscription-userinfo'],
                             (expected + '; ' if expected else '') + f'expire={expires[pos]}')

        for pos in (0, 1):
            self.device = grants[pos]['grant']['id']
            if pos == 1:
                self.cli('set-limit', '--period', 'total', '--limit-bytes', '4097', '--confirm')
            assert_header(pos)
            self.connect(ids=[self.ids[pos]])
            sent[pos] = self.transfer(403 if pos else 200)
            self.desk.handle('disconnect', {})
            summary, = self.cli('summary')['devices']
            self.assertEqual(summary['budget']['accounted_bytes'], sum(sent[pos]))
            for i in (0, 1):
                assert_header(i)
        self.subs.revoke(grants[0]['grant']['id'])
        status, headers, content = self.request(grants[0]['url'])
        self.assertEqual((status, content), (404, b''))
        self.assertNotIn('subscription-userinfo', headers)
        self.assertNotIn('X-PWB-Gateway-Remaining-Bytes', headers)
        assert_header(1)
