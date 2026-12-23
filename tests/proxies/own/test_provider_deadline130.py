"""Private provider retry deadlines, including previews before a key is saved."""
from email.utils import formatdate
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from tests.proxies.providers import test_provider_sync_recovery as fixture
from tests.proxies.providers.test_provider_sync_recovery import KEY, NEW_KEY, page, row


class ProviderDeadlineTests(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.account = fixture.RecoveryTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.call = self.account.call

    def limited(self, op, **args):
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.call(op, **args)

    def test_preview_pause_is_key_specific_and_does_not_slide_or_save_credentials(self):
        self.account.pages.extend([httpx.Response(429, headers={'Retry-After': '10800'}),
                                   page(row(2)), page(row(1))])
        self.limited('preview', key=KEY)
        self.call('preview', key=NEW_KEY)
        self.now += 10799
        self.limited('preview', key=KEY)
        self.assertEqual(len(self.account.requests), 2)
        self.assertFalse(self.account.vault.refs())
        self.account.assert_private((self.account.home / personal.PRIVATE_DB).read_bytes())
        self.now += 1
        self.assertEqual(self.call('preview', key=KEY)['added'], 1)
        self.assertEqual(len(self.account.requests), 3)

    def test_preview_in_another_storage_cannot_skip_connected_key_wait(self):
        self.account.connect()
        self.account.pages.extend([httpx.Response(429, headers={'Retry-After': '7200'}), page(row(1))])
        self.limited('refresh')
        self.now += 7199
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.account.desk.handle('provider-preview', dict(storage='session', key=KEY))
        self.assertEqual(len(self.account.requests), 1)
        self.now += 1
        self.assertEqual(self.account.desk.handle('provider-preview', dict(storage='session', key=KEY))['added'], 1)

    def test_malformed_zone_does_not_block_the_next_hourly_refresh(self):
        self.call('connect', confirm=True, ticket=self.account.preview(), automatic=True)
        invalid = formatdate(self.now + 86400, usegmt=True).replace('GMT', 'broken')
        self.account.pages.extend([httpx.Response(429, headers={'Retry-After': invalid}), page(row(1), row(2))])
        self.limited('refresh')
        self.assertEqual(self.call('status')['next_sync'], self.now + 3600)
        self.now += 3600
        self.assertEqual(self.call('refresh')['unchanged'], 2)

    def test_http_asctime_is_utc_and_schedule_toggle_does_not_reset_deadline(self):
        self.call('connect', confirm=True, ticket=self.account.preview(), automatic=True)
        self.account.requests.clear()
        until = self.now + 18000
        header = formatdate(until, usegmt=True)
        day, date, month, year, clock, _ = header.split()
        asctime = f'{day[:-1]} {month} {int(date):2d} {clock} {year}'
        self.account.pages.extend([httpx.Response(429, headers={'Retry-After': asctime}), page(row(1), row(2))])
        self.limited('refresh')
        self.call('configure', confirm=True, automatic=False)
        self.account.desk.close()
        self.account.open_desk()
        self.now = until - 1
        self.limited('refresh')
        self.assertEqual(self.call('configure', confirm=True, automatic=True)['next_sync'], until)
        self.assertIsNone(self.account.desk.sync._fetch('system', None, scheduled=True))
        self.assertEqual(len(self.account.requests), 1)
        self.now = until
        result = self.account.desk.sync._fetch('system', None, scheduled=True)
        self.assertEqual((result['unchanged'], result['next_sync']), (2, until + 3600))
        self.assertIsNotNone(self.account.desk.sync.timer)
        self.assertEqual(len(self.account.requests), 2)
