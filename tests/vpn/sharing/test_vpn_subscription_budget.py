"""Private allowance and paid-term headers over a synthetic loopback subscription."""
from datetime import date, datetime, timedelta
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import meter as device_meter, usage as device_usage, grants as vpn_grants
from tests.vpn import test_subscription_renew as renew
from tests.vpn.sharing import test_vpn_subscription as base


REMAINING = 'X-PWB-Gateway-Remaining-Bytes'
INFO = 'subscription-userinfo'


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class SubscriptionBudget(unittest.TestCase):
    setUp = renew.SubscriptionRenewTests.setUp
    instance = renew.SubscriptionRenewTests.instance
    add_accesses = renew.SubscriptionRenewTests.add_accesses
    record = renew.SubscriptionRenewTests.record
    issue = renew.SubscriptionRenewTests.issue
    request = base.SubscriptionTests.request

    def terms(self, index, *, mb=0, days=None, provider='Demo'):
        day = date.today() + timedelta(days=days) if days is not None else None
        self.desk.handle('update', dict(ids=[self.rows[index]['id']], provider=provider, limit_mb=mb,
                                         expires=day.isoformat() if day else '', note='Private-Note'))
        if day:
            return int(datetime.combine(day + timedelta(days=1), datetime.min.time()).timestamp())

    def headers(self, answer, expected=200):
        code, headers, body = self.request(answer['url'])
        self.assertEqual(code, expected)
        if expected != 200:
            self.assertFalse(body)
            self.assertNotIn(INFO, headers)
            self.assertNotIn(REMAINING, headers)
        for marker in ('Demo', base.HOST, *base.SECRETS, 'Private-Note', answer['grant']['id'], 'pwg_',
                       '/sub/', '127.0.0.1', *(row['id'] for row in self.rows)):
            self.assertNotIn(marker, json.dumps(headers))
        return headers

    def test_partial_inputs_are_independent_and_every_read_rechecks(self):
        answer = self.issue()
        self.assertNotIn(INFO, self.headers(answer))
        self.terms(0, mb=2, days=4)
        partial = self.headers(answer)
        self.assertNotIn(INFO, partial)
        self.assertNotIn(REMAINING, partial)
        earlier = self.terms(1, days=1)
        self.assertEqual(self.headers(answer)[INFO], f'expire={earlier}')
        self.terms(1, mb=3)
        conn = self.desk._db['session']
        conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY,bytes INTEGER NOT NULL)')
        conn.executemany('INSERT INTO private_traffic VALUES(?,?)',
                         [(self.rows[0]['id'], 200), (self.rows[1]['id'], 800)])
        updated = self.headers(answer)
        self.assertNotIn(INFO, updated)
        self.assertEqual(updated[REMAINING], '4999000')
        due = self.terms(1, mb=1, days=2)
        self.subs.renew(answer['grant']['id'], ttl=300, confirm=True)
        changed = self.headers(answer)
        self.assertEqual(changed[INFO], f'expire={due}')
        self.assertEqual(changed[REMAINING], '2999000')
        self.subs.revoke(answer['grant']['id'])
        self.headers(answer, 404)
        self.assertEqual(self.headers(self.issue())[REMAINING], '2999000')

    def test_shared_provider_ceiling_once_and_unconfirmed_reservation(self):
        self.terms(0, mb=2, provider='Demo')
        self.terms(1, mb=3, provider='DEMO')
        self.desk.handle('provider-budget', dict(storage='session', provider='Demo', limit_bytes=4000000,
                                                period='day', confirm=True))
        answer = self.issue()
        self.assertEqual(self.headers(answer)[REMAINING], '4000000')
        conn = self.desk._db['session']
        conn.execute('UPDATE private_provider_budget SET used_bytes=100')
        self.assertEqual(self.headers(answer)[REMAINING], '3999900')
        conn.execute('UPDATE private_provider_budget SET hold=zeroblob(16)')
        self.assertNotIn(REMAINING, self.headers(answer))
        conn.execute('UPDATE private_provider_budget SET hold=NULL')
        conn.execute('CREATE TABLE private_holds(id TEXT PRIMARY KEY,ceiling INTEGER)')
        conn.execute('INSERT INTO private_holds VALUES(?,?)', (self.rows[0]['id'], 15000))
        self.assertNotIn(REMAINING, self.headers(answer))

    def test_complete_directional_measurements_only_for_this_grant(self):
        answer = self.issue()
        grant = answer['grant']['id']
        store = device_usage.DeviceUsageStore(self.home, clock=lambda: self.now)
        store.set_policy(grant, limit_bytes=5000, period='total', confirm=True)
        self.assertNotIn(INFO, self.headers(answer))
        meter = device_meter.DeviceSessionMeter(store, grant, 'ses_subscription_01', clock=lambda: self.now)
        meter.start()
        self.now += 2
        meter.end(device_meter.MeterReading(123, 456, requests=1))
        self.assertEqual(self.headers(answer)[INFO], 'upload=123; download=456; total=5000')
        self.assertNotIn(INFO, self.headers(self.issue()))
        store.renew_device(grant, ttl=600, limit_bytes=6000, confirm=True)
        self.assertEqual(self.headers(answer)[INFO], 'upload=123; download=456; total=6000')
        store.start_session(grant, 'ses_subscription_02')
        self.assertNotIn(INFO, self.headers(answer))

    def test_revocation_during_metadata_lookup_has_no_usable_headers(self):
        self.terms(0, mb=1, days=1)
        self.terms(1, mb=1, days=1)
        answer = self.issue()
        current = self.subs._pool.subscription_metadata
        store = vpn_grants.GrantStore(self.home, clock=lambda: self.now)

        def revoke(identities):
            result = current(identities)
            store.revoke(answer['grant']['id'])
            return result

        with patch.object(self.subs._pool, 'subscription_metadata', revoke):
            self.headers(answer, 404)
        self.assertEqual(self.subs.status()['served'], [])

    def test_only_selected_access_contributes_and_malformed_usage_is_not_zero(self):
        day = self.terms(1, mb=2, days=0)
        answer = self.subs.issue([self.rows[1]], kind='clash', ttl=600, confirm=True)
        headers = self.headers(answer)
        self.assertEqual(headers[INFO], f'expire={day}')
        self.assertEqual(headers[REMAINING], '2000000')
        self.assertFalse((self.home / 'vpn-device-usage').exists())
        conn = self.desk._db['session']
        conn.execute('CREATE TABLE private_traffic(id TEXT PRIMARY KEY,bytes INTEGER NOT NULL)')
        conn.execute('INSERT INTO private_traffic VALUES(?,?)', (self.rows[1]['id'], -5))
        self.assertNotIn(REMAINING, self.headers(answer))
        conn.execute('UPDATE private_traffic SET bytes=2000000')
        self.headers(answer, 404)
        conn.execute('UPDATE private_traffic SET bytes=0')
        self.headers(answer, 404)
