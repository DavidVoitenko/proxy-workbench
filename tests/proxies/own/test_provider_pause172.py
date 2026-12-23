"""Offline recovery from an explicit HTTP 503 provider pause."""
from email.utils import formatdate
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import adapters as providers
from tests.proxies.own import test_provider_restart171 as fixture
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_restart171 import ETAG, first, unchanged
from tests.proxies.providers.test_provider_sync_recovery import KEY, adapter_token, page, row


class ProviderPauseTests(unittest.TestCase):
    def setUp(self):
        self.file = fixture.FileResumeTests()
        self.addCleanup(lambda: self.assertTrue(self.file.doCleanups()))
        self.file.setUp()

    def test_outage_and_quota_during_revalidation_survive_restarts_and_require_review(self):
        account = self.file
        account.call('configure', automatic=True, confirm=True)
        until = account.now + 100000
        date = formatdate(until, usegmt=True)
        account.expect_failure(first(), httpx.Response(503, headers={'Retry-After': f'90, {date}, invalid'}),
                               code='provider_rate')
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as blocked:
            account.desk.handle('provider-preview', dict(storage='session', source='webshare', key=KEY))
        self.assertEqual(vars(blocked.exception), dict(code='provider_rate', retry_at=until))
        account.restart()
        status = account.call('configure', interval_minutes=15, confirm=True)
        account.now = until - 1
        self.assertEqual((status['next_sync'], status['rate_limited_until']), (until, until))
        progress = status['sync_progress']
        self.assertEqual((progress['page'], progress['pages'], progress['records']), (2, 1, 1))
        calendar = account.desk.handle('provider-calendar', {})
        self.assertEqual((calendar['next_manual_at'], calendar['paused'], calendar['overdue']), (until, 1, 0))
        self.assertIsNone(account.desk.sync._fetch('file', None, scheduled=True))
        account.expect_failure(code='provider_rate')
        self.assertEqual(account.requests, [(1, None), (2, None)])

        # A second, different hold interrupts the consistency pass.
        account.now = until
        account.expect_failure(page(row(3), count=2), httpx.Response(429, headers={'Retry-After': '5'}),
                               code='provider_rate')
        account.restart()
        status = account.call('status')
        self.assertEqual(status['rate_limited_until'], until + 3600)
        self.assertEqual(status['sync_progress']['pages'], 2)
        account.now += 3600
        account.responses.extend([unchanged(), page(row(3), count=2)])
        pending = account.call('refresh')
        self.assertEqual((pending['review'], pending['added'], pending['removed']), (True, 1, 1))
        self.assertEqual(account.requests, [(1, None), (2, None), (2, None), (1, ETAG), (1, ETAG), (2, None)])
        self.assertEqual(account.desk.handle('list', {})['items'], account.original)
        self.assertEqual(account.call('apply', ticket=pending['ticket'], confirm=True)['removed'], 1)

    def test_short_outage_preserves_default_schedule_and_allows_earlier_manual_retry(self):
        account = self.file
        account.call('configure', automatic=True, confirm=True)
        account.expect_failure(httpx.Response(503, headers={'Retry-After': '120'}), code='provider_rate')
        account.restart()
        status = account.call('status')
        self.assertEqual(status['rate_limited_until'], account.now + 120)
        self.assertEqual(status['next_sync'], account.now + 3600)
        account.now += 120
        self.assertIsNone(account.desk.sync._fetch('file', None, scheduled=True))
        account.responses.append(page(row(1), row(2)))
        self.assertEqual(account.call('refresh')['unchanged'], 2)
        self.assertEqual(account.requests, [(1, None), (1, None)])

    def test_no_future_deadline_does_not_impose_a_pause(self):
        account = self.file
        for value in ('0', 'invalid', formatdate(account.now - 1, usegmt=True)):
            with self.subTest(value=value):
                account.expect_failure(httpx.Response(503, headers={'Retry-After': value}))
                self.assertNotIn('rate_limited_until', account.call('status'))
        account.responses.append(page(row(1), row(2)))
        self.assertEqual(account.call('refresh')['unchanged'], 2)


class AdapterPauseTests(unittest.TestCase):
    def test_all_adapters_respect_a_503_deadline_even_when_response_close_fails(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

        class Interrupted(httpx.SyncByteStream):
            def __iter__(self):
                raise AssertionError('unexpected response body read')

            def close(self):
                raise httpx.ReadError(KEY)

        def unavailable(request):
            return httpx.Response(503, headers={'Retry-After': '7200'}, stream=Interrupted())

        for source, adapter in providers.ADAPTERS.items():
            with self.subTest(source=source):
                token = adapter_token(source)
                with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as error:
                    adapter(token, transport=httpx.MockTransport(unavailable))
                self.assertEqual(error.exception.retry_at, error.exception.received_at + 7200)
