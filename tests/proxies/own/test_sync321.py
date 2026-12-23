"""Partial failures from concurrent timer reads, through the offline desktop calendar."""
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from tests.proxies.own import test_sync245 as scheduled
from tests.proxies.providers.test_provider_lists import cheap, page, row
from tests.proxies.own.test_provider_restart171 import PHRASE


class ScheduleRetry(unittest.TestCase):
    setUp = scheduled.ScheduledReads.setUp
    start = scheduled.ScheduledReads.start
    response = scheduled.ScheduledReads.response
    private = scheduled.ScheduledReads.private
    call = scheduled.ScheduledReads.call
    connect = scheduled.ScheduledReads.connect
    approve = scheduled.ScheduledReads.approve
    wake = scheduled.ScheduledReads.wake
    tick = scheduled.ScheduledReads.tick
    finish = scheduled.ScheduledReads.finish
    wait_for_fast_commit = scheduled.ScheduledReads.wait_for_fast_commit

    def calendar(self):
        view = self.desk.handle('provider-calendar', {})
        self.private(view)
        self.assertNotIn('sec_', str(view))
        return view

    def retry(self, offer):
        return self.desk.handle('provider-retry-failed', dict(
            confirm=True, run=offer['run'], retry_id=offer['retry_id']))

    def completed(self):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            view = self.calendar()
            if not view['busy']:
                self.assertIsNotNone(view['batch'])
                return view['batch']
            time.sleep(.005)
        self.fail('retry did not finish')

    def test_only_interrupted_account_is_offered_after_both_reads_finish(self):
        self.approve()
        self.wake(httpx.Response(503), httpx.Response(200, json=page(row(1), row(2))))
        self.wait_for_fast_commit()
        self.assertIsNone(self.calendar()['retry'])
        self.finish()
        view = self.calendar()
        self.assertIsNone(view['batch'])
        self.assertEqual(view['overdue'], 0)
        failed = next(item for item in view['items'] if item['source'] == 'proxycheap')
        self.assertEqual(failed['error'], 'provider_unavailable')
        offer = view['retry']
        self.assertIsNotNone(offer)
        self.assertEqual(offer['account_ids'], [failed['account_id']])
        self.assertEqual(offer, self.calendar()['retry'])
        self.desk.sync.transport = httpx.MockTransport(self.response)
        self.pages.append([cheap(1), cheap(2)])
        run = self.retry(offer)
        self.assertGreater(run['run'], offer['run'])
        self.assertEqual(self.completed(), dict(run, state='completed', updated=1))
        self.assertEqual(self.call('status')['count'], 2)
        self.assertIsNone(self.calendar()['retry'])
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(offer)
        self.assertEqual(self.requests[2:], [('GET', 'api.proxy-cheap.com')])

    def test_encrypted_recovery_starts_at_failed_page_and_rechecks_earlier_page(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.approve('file')
        visits = []
        first = page(row(1), more='next', count=2)

        def stop(request):
            visits.append(request.url.params['page'])
            if len(visits) == 1:
                return httpx.Response(200, json=first, headers={'ETag': '"first"'})
            raise httpx.ReadError('offline')

        self.wake(httpx.Response(200, json=[cheap(1), cheap(2)]), stop)
        self.finish()
        offer = self.calendar()['retry']
        self.assertIsNotNone(offer)
        self.assertEqual(self.call('status', 'webshare', 'file')['count'], 1)

        def resume(request):
            visits.append(request.url.params['page'])
            if len(visits) == 3:
                return httpx.Response(200, json=page(row(2), count=2))
            self.assertEqual(request.headers.get('if-none-match'), '"first"')
            return httpx.Response(304, headers={'ETag': '"first"'})

        self.desk.sync.transport = httpx.MockTransport(resume)
        self.retry(offer)
        self.assertEqual(self.completed()['updated'], 1)
        self.assertEqual(visits, ['1', '2', '2', '1'])
        self.assertEqual(self.call('status', 'webshare', 'file')['count'], 2)
        self.assertEqual(self.call('status', storage='file')['count'], 2)

    def test_hold_survives_retry_of_other_provider_and_expires_before_automatic_floor(self):
        self.approve()
        self.wake(httpx.Response(503, headers={'Retry-After': '60'}), httpx.Response(503))
        self.finish()
        offer = self.calendar()['retry']
        self.assertIsNotNone(offer)
        self.assertEqual(len(offer['account_ids']), 1)
        self.desk.sync.transport = httpx.MockTransport(self.response)
        self.pages.append(page(row(1)))
        self.retry(offer)
        self.assertEqual(self.completed()['updated'], 1)
        self.assertIsNone(self.calendar()['retry'])
        self.now += 60
        after = self.calendar()
        self.assertEqual(after['overdue'], 0)
        self.assertIsNotNone(after['retry'])
        self.assertNotEqual(offer['account_ids'], after['retry']['account_ids'])
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(offer)
        self.pages.append([cheap(1)])
        self.retry(after['retry'])
        self.assertEqual(self.completed()['updated'], 1)
        self.assertEqual(self.requests[2:], [('GET', 'proxy.webshare.io'), ('GET', 'api.proxy-cheap.com')])

    def test_review_and_rejected_key_are_excluded(self):
        self.approve()
        self.wake(httpx.Response(200, json=[cheap(2)]), httpx.Response(403))
        self.finish()
        self.assertEqual(self.call('status')['error'], 'provider_reduced')
        self.assertEqual(self.call('status', 'webshare')['error'], 'provider_key')
        self.assertIsNone(self.calendar()['retry'])

    def test_schedule_edit_invalidates_confirmation_before_any_request(self):
        self.approve()
        self.wake(httpx.Response(503), httpx.Response(503))
        self.finish()
        offer = self.calendar()['retry']
        self.call('configure', confirm=True, interval_minutes=15)
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(offer)
        self.assertEqual(len(self.calendar()['retry']['account_ids']), 1)
        self.assertEqual(len(self.requests), 2)

    def test_scheduled_failure_preserves_other_store_and_serializes_shared_key(self):
        self.connect([cheap(1)], storage='session', auto=True)
        self.approve()
        view = self.calendar()
        other = next(item for item in view['items'] if item['storage'] == 'session')
        self.pages.append(httpx.Response(503))
        self.desk.handle('provider-refresh-selected', dict(
            confirm=True, account_ids=[other['account_id']], selection_id=view['selection_id']))
        previous = self.completed()
        offer = self.calendar()['retry']
        self.wake(httpx.Response(503), httpx.Response(200, json=page(row(1))))
        self.finish()
        view = self.calendar()
        self.assertEqual(view['batch'], previous)
        self.assertEqual(len(view['retry']['account_ids']), 2)
        self.assertIn(other['account_id'], view['retry']['account_ids'])
        with self.assertRaisesRegex(personal.PersonalError, '^invalid_selection$'):
            self.retry(offer)
        self.desk.sync.transport = httpx.MockTransport(self.response)
        self.pages.append(httpx.Response(429, headers={'Retry-After': '9900'}))
        self.retry(view['retry'])
        self.assertEqual(self.completed()['failed'], 2)
        self.assertEqual(self.requests[3:], [('GET', 'api.proxy-cheap.com')])
        for storage in ('session', 'system'):
            self.assertEqual(self.call('status', storage=storage)['rate_limited_until'], self.now + 9900)

    def test_cancel_stops_both_reads_without_losing_provider_hold(self):
        self.approve()
        self.wake(httpx.Response(503), httpx.Response(503))
        self.finish()
        self.release.clear()
        self.slow.clear()
        self.fast.clear()

        def reply(request):
            self.requests.append(request.url.host)
            cheap_list = request.url.host == 'api.proxy-cheap.com'
            (self.slow if cheap_list else self.fast).set()
            self.release.wait(6)
            if cheap_list:
                return httpx.Response(429, headers={'Retry-After': '9900'})
            return httpx.Response(200, json=page(row(1), count=2, more='next'))

        self.desk.sync.transport = httpx.MockTransport(reply)
        run = self.retry(self.calendar()['retry'])
        try:
            self.assertTrue(self.slow.wait(3))
            self.assertTrue(self.fast.wait(3))
            self.desk.handle('provider-cancel-overdue', dict(run=run['run']))
        finally:
            self.release.set()
        self.assertEqual(self.completed(), dict(run, state='cancelled', failed=1, skipped=1))
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 9900)
        self.assertEqual(self.call('status', 'webshare')['count'], 1)
        self.assertEqual(len(self.requests), 4)
        self.now += 9900
        self.assertIsNone(self.calendar()['retry'])

    def test_parallel_retry_publishes_fast_result_and_rejects_late_reply(self):
        self.approve()
        self.wake(httpx.Response(503), httpx.Response(503))
        self.finish()
        offer = self.calendar()['retry']
        self.assertIsNotNone(offer)
        self.assertEqual(len(offer['account_ids']), 2)
        self.release.clear()
        self.slow.clear()
        self.fast.clear()

        def reply(request):
            self.requests.append(request.url.host)
            if request.url.host == 'api.proxy-cheap.com':
                self.slow.set()
                self.release.wait(6)
                return httpx.Response(200, json=[cheap(1), cheap(2)])
            self.slow.wait(3)
            self.fast.set()
            return httpx.Response(200, json=page(row(1), row(2)))

        self.desk.sync.transport = httpx.MockTransport(reply)
        seconds = 0
        clock = SimpleNamespace(time=lambda: self.now, monotonic=lambda: seconds)
        with patch.object(provider_sync, 'time', clock):
            run = self.retry(offer)
            try:
                self.assertTrue(self.fast.wait(3))
                self.wait_for_fast_commit()
                with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
                    self.retry(offer)
                seconds = 30
            finally:
                self.release.set()
            self.assertEqual(self.completed(), dict(run, state='completed', updated=1, failed=1))
        self.assertEqual(self.call('status')['count'], 1)
        self.assertEqual(self.call('status', 'webshare')['count'], 2)
        self.assertEqual(len(self.calendar()['retry']['account_ids']), 1)
        self.assertCountEqual(self.requests[2:], ['api.proxy-cheap.com', 'proxy.webshare.io'])
