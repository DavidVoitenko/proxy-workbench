"""Exercise timer races and recovery with a temporary index and no live provider."""
from email.utils import formatdate
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import adapters as providers
from tests.proxies.providers import test_provider_sync_recovery as fixture
from tests.proxies.providers.test_provider_sync_recovery import KEY, adapter_token, page, row


class ProviderResumeTests(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.account = fixture.RecoveryTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.call = self.account.call
        self.call('connect', confirm=True, ticket=self.account.preview(), automatic=True)
        self.account.requests.clear()
        self.before = self.account.snapshot()

    def scheduled(self):
        return self.account.desk.sync._fetch('system', None, scheduled=True)

    def test_second_page_rate_limit_survives_restart_then_restarts_at_page_one(self):
        self.now += 3600
        self.account.pages.extend([page(row(9), count=2, more='next'),
                                   httpx.Response(429, headers={'Retry-After': '7200'}, text=KEY)])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.scheduled()
        self.account.desk.close()
        self.account.open_desk()
        self.assertEqual(self.call('status')['next_sync'], self.now + 7200)
        self.now += 7199
        self.scheduled()
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.call('refresh')
        self.assertEqual(len(self.account.requests), 2)
        self.assertEqual(self.account.snapshot(), self.before)
        self.now += 1
        self.account.pages.append(page(row(1), row(2)))
        result = self.scheduled()
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '1'])
        self.assertEqual((result['unchanged'], result['error'], result['next_sync']), (2, '', self.now + 3600))
        self.assertEqual(self.account.snapshot()[:2], self.before[:2])

    def test_http_date_and_unusable_retry_after(self):
        for value, wait in ((formatdate(self.now + 9000, usegmt=True), 9000), ('300', 3600),
                            ('9' * 5000, 3600), (KEY, 3600)):
            with self.subTest(wait=wait):
                self.account.pages.append(httpx.Response(429, headers={'Retry-After': value}))
                with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
                    self.call('refresh')
                self.assertEqual(self.call('status')['next_sync'], self.now + wait)
                self.now += wait
        self.account.assert_private((self.account.home / personal.PRIVATE_DB).read_bytes())

    def test_rate_deadline_survives_interrupted_response_close_for_all_adapters(self):
        class BrokenStream(httpx.SyncByteStream):
            def close(self):
                raise httpx.ReadError(KEY)

        def limited(request):
            return httpx.Response(429, headers={'Retry-After': '10800'}, stream=BrokenStream())

        for source, adapter in providers.ADAPTERS.items():
            token = adapter_token(source)
            with self.subTest(source=source):
                with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as err:
                    adapter(token, transport=httpx.MockTransport(limited))
                self.assertEqual(err.exception.retry_at, self.now + 10800)

    def test_hourly_tick_cannot_invalidate_manual_review_after_timeout(self):
        def timeout():
            raise httpx.ReadTimeout(KEY)

        self.account.pages.extend([page(row(3), count=2, more='next'), timeout])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        self.assertEqual(self.account.snapshot(), self.before)

        def at_deadline():
            self.now += 1
            self.scheduled()
            return page(row(1))

        self.now += 3599
        self.account.pages.append(at_deadline)
        decision = self.call('refresh')
        self.assertTrue(decision['review'])
        self.assertGreater(self.account.desk.sync.timer.interval, personal.PREVIEW_SECONDS - 2)
        self.scheduled()
        self.assertEqual(self.account.snapshot(), self.before)
        self.assertEqual(self.call('apply', ticket=decision['ticket'], confirm=True)['count'], 1)
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '1'])

    def test_resume_rechecks_prefix_and_discards_a_changed_list(self):
        def offline():
            raise httpx.ConnectError(KEY)

        self.account.pages.extend([page(row(1), count=2, more='next'), offline])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        progress = self.call('status')['sync_progress']
        self.assertEqual((progress['state'], progress['page'], progress['records']), ('paused', 2, 1))
        self.assertEqual(self.account.snapshot(), self.before)
        self.account.pages.extend([page(row(2), count=2), page(row(1, password='changed'), count=2, more='next')])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_format$'):
            self.call('refresh')
        self.assertNotIn('sync_progress', self.call('status'))
        self.assertEqual(self.account.snapshot(), self.before)
        self.account.pages.append(page(row(1), row(2)))
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '2', '1', '1'])

    def test_temporary_refusal_resumes_and_stale_stop_cannot_cancel_the_new_request(self):
        self.account.pages.extend([page(row(1), count=2, more='next'), httpx.Response(503)])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        previous = self.call('status')['sync_progress']

        def second():
            with self.assertRaisesRegex(personal.PersonalError, '^preview_expired$'):
                self.call('reset-pages', source='webshare', progress_id=previous['progress_id'], confirm=True)
            return page(row(2), count=2)

        self.account.pages.extend([second, page(row(1), count=2, more='next')])
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '2', '1'])
        self.assertNotIn('sync_progress', self.call('status'))
        self.assertEqual(self.account.snapshot()[:2], self.before[:2])

    def test_stop_one_download_preserves_the_previous_list_and_does_not_clear_a_rate_limit(self):
        def stop():
            progress = self.call('status')['sync_progress']
            self.call('reset-pages', source='webshare', progress_id=progress['progress_id'], confirm=True)
            return page(row(9), count=2)

        self.account.pages.extend([page(row(8), count=2, more='next'), stop])
        self.assertTrue(self.call('refresh')['cancelled'])
        self.assertEqual(self.account.snapshot(), self.before)
        self.assertNotIn('sync_progress', self.call('status'))
        self.account.pages.extend([page(row(1), count=2, more='next'), httpx.Response(429)])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.call('refresh')
        progress = self.call('status')['sync_progress']
        self.call('reset-pages', source='webshare', progress_id=progress['progress_id'], confirm=True)
        self.assertNotIn('sync_progress', self.call('status'))
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.call('refresh')
        self.assertEqual(self.account.snapshot(), self.before)
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '1', '2'])
