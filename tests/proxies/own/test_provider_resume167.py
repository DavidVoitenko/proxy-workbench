"""Offline recovery through the personal desk, using only synthetic lists."""
from contextlib import closing
import sqlite3
import unittest

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import lists as provider_lists
from tests.proxies.own import test_provider_overdue136 as fixture
from tests.proxies.providers.test_provider_lists import cheap
from tests.proxies.providers.test_provider_sync_recovery import page, row
from tests.proxies.own.test_proxyseller import account, record


class ResumeTests(unittest.TestCase):
    setUp = fixture.OverdueTests.setUp
    batch = fixture.OverdueTests.batch
    finish = fixture.OverdueTests.finish

    def request_review(self):
        self.now += 3601
        self.account.pages.append(page(row(1), row(3)))
        self.batch()
        self.assertEqual(self.finish()['review'], 1)

    def test_interruption_and_rate_limit_cannot_authorize_missing_id_after_restart(self):
        original = self.account.snapshot()
        self.request_review()
        self.account.pages.extend([page(row(1), count=2, more='next'), httpx.Response(503),
                                   httpx.Response(429, headers={'Retry-After': '7200'})])
        for code in ('provider_unavailable', 'provider_rate'):
            with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
                self.call('refresh')
            self.assertEqual(self.call('status')['error'], code)
            self.assertEqual(self.account.snapshot(), original)
        self.desk.close()
        self.account.open_desk()
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 7200)
        self.now += 7200
        self.account.pages.append(page(row(1), row(3)))
        pending = self.call('refresh')
        self.assertEqual((pending.get('review'), pending['removed'], pending['added']), (True, 1, 1))
        self.assertEqual(self.account.snapshot(), original)
        self.call('apply', ticket=pending['ticket'], confirm=True)
        self.account.pages.append(page(row(1), row(4)))
        self.assertEqual(self.call('refresh')['count'], 2)

    def test_pending_review_excluded_from_repeated_batch_failures_until_restored(self):
        original = self.account.snapshot()
        self.request_review()
        for _ in range(2):
            self.now += 3601
            self.account.pages.append(httpx.Response(503))
            self.batch()
            self.assertEqual(self.finish()['failed'], 1)
            self.assertIsNone(self.desk.handle('provider-calendar', {})['retry'])
            self.assertEqual(self.account.snapshot(), original)
        self.account.pages.append(page(row(1), row(2)))
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.account.pages.append(page(row(1), row(4)))
        self.assertEqual(self.call('refresh')['count'], 2)

    def test_resumed_identical_list_writes_only_schedule_and_keeps_country_updates(self):
        original = self.account.snapshot()
        self.account.pages.extend([page(row(1), count=2, more='next'), httpx.Response(503),
                                   page(row(2), count=2), page(row(1), count=2, more='next')])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        self.now += 30
        conn = self.desk._db['system']
        changes = conn.total_changes
        result = self.call('refresh')
        self.assertEqual([p for _, p in self.account.requests], ['1', '2', '2', '1'])
        self.assertEqual((result['last_sync'], result['error'], result['unchanged']), (self.now, '', 2))
        self.assertEqual(conn.total_changes - changes, 1)
        self.assertEqual(self.account.snapshot()[:2], original[:2])
        for country in (None, 'PL'):
            changes = conn.total_changes
            self.account.pages.append(page(row(2), row(1, country_code=country)))
            self.assertEqual(self.call('refresh')['unchanged'], 2)
            self.assertEqual(conn.total_changes - changes, 2)
            items, refs, _ = self.account.snapshot()
            self.assertEqual([i['id'] for i in items], [i['id'] for i in original[0]])
            self.assertCountEqual([i.get('provider_country') for i in items], [country, 'DE'])
            self.assertEqual(refs, original[1])

    def test_late_network_error_cannot_erase_another_writers_wait_with_the_same_deadline(self):
        original = self.account.snapshot()
        deadline = self.call('status')['next_sync']

        def concurrent_update():
            with closing(sqlite3.connect(self.desk.path)) as writer, writer:
                writer.execute("UPDATE provider_account SET failure='provider_rate'")
            return httpx.Response(503)

        self.account.pages.append(concurrent_update)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        self.assertEqual(self.call('status')['rate_limited_until'], deadline)
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
            self.call('refresh')
        self.assertEqual(len(self.account.requests), 1)
        self.assertEqual(self.account.snapshot(), original)

    def test_partial_range_is_never_a_complete_single_response_list(self):
        for adapter, token, body in (
                (provider_lists.proxycheap, 'fixture\nsecond', [cheap(1)]),
                (provider_lists.proxyseller, 'fixture', account(record(1)))):
            with self.subTest(adapter=adapter.__name__):
                reply = httpx.Response(200, json=body, headers={'Content-Range': 'items 0-0/2'})
                with self.assertRaisesRegex(personal.PersonalError, '^provider_format$'):
                    adapter(token, transport=httpx.MockTransport(lambda request: reply))
