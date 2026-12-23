"""Conflicting provider delays must not let an early retry through."""
from email.utils import formatdate
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import adapters as providers
from tests.proxies.providers import test_provider_sync_recovery as fixture
from tests.proxies.providers.test_provider_sync_recovery import KEY, adapter_token, page, row


class ProviderMultipleRetry(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000.25
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.account = fixture.RecoveryTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.call = self.account.call

    def assert_limited(self, deadline, operation='refresh', **options):
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as error:
            self.account.desk.handle('provider-' + operation, dict({'storage': 'system'}, **options))
        self.assertEqual(vars(error.exception), dict(code='provider_rate', retry_at=deadline))

    def test_second_page_interrupted_after_headers_and_retry_from_another_store(self):
        self.call('connect', confirm=True, ticket=self.account.preview(), automatic=True)
        self.account.requests.clear()
        before = self.account.snapshot()
        until = int(self.now) + 16200
        closed = []

        class BrokenStream(httpx.SyncByteStream):
            def __iter__(self):
                raise AssertionError('429 body should not be read')

            def close(self):
                closed.append(True)
                raise httpx.ReadError(KEY)

        headers = [('Retry-After', '7200'), ('retry-after', '9' * 5000),
                   ('RETRY-AFTER', formatdate(until, usegmt=True)), ('Retry-After', KEY),
                   ('Retry-After', '10800')]
        self.account.pages.extend([page(row(3), count=2, more='next'),
                                   httpx.Response(429, headers=headers, stream=BrokenStream()),
                                   page(row(1), row(2))])
        self.assert_limited(until)
        self.assertEqual(closed, [True])
        self.assertEqual(self.call('status')['rate_limited_until'], until)
        self.now += 10800
        self.assert_limited(until, 'preview', storage='session', key=KEY)
        self.account.desk.close()
        self.account.open_desk()
        self.now = until - .25
        self.assert_limited(until)
        self.assertIsNone(self.account.desk.sync._fetch('system', None, scheduled=True))
        self.assertEqual(len(self.account.requests), 2)
        self.assertEqual(self.account.snapshot(), before)
        self.now = until
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '1'])

    def test_numeric_and_http_dates_in_separate_or_combined_fields(self):
        date = formatdate(self.now + 9000, usegmt=True)
        for values, expected in ((['7200', '12000', '3600'], self.now + 12000),
                                 ([f'bad, {date}, 8000', '30'], int(self.now) + 9000),
                                 ([f'{date}, 12000, bad'], self.now + 12000),
                                 (['9' * 5000 + ', 13000', '0'], self.now + 13000)):
            def limited(request):
                return httpx.Response(429, headers=[('Retry-After', value) for value in values])
            for source, adapter in providers.ADAPTERS.items():
                with self.subTest(source=source, expected=expected):
                    key = adapter_token(source)
                    with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as caught:
                        adapter(key, transport=httpx.MockTransport(limited))
                    self.assertEqual(caught.exception.retry_at, expected)

    def test_rollback_during_cleanup_cannot_shorten_the_hourly_minimum(self):
        self.account.connect()
        until = self.now + 3600

        def rollback():
            self.now -= 1800

        class Interrupted(httpx.SyncByteStream):
            def close(self):
                rollback()
                raise httpx.ReadError(KEY)

        self.account.pages.append(httpx.Response(429, headers=[('Retry-After', KEY), ('Retry-After', '60')],
                                                 stream=Interrupted()))
        self.assert_limited(until)
        self.now = until - 1
        self.assert_limited(until)
        self.assertEqual(len(self.account.requests), 1)
