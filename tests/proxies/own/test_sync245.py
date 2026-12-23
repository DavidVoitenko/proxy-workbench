"""Wake an offline PersonalDesk with several already-approved schedules."""
from contextlib import closing
import sqlite3
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from tests.proxies.own import test_decodo196 as decodo, test_iproyal197 as local
from tests.proxies.providers import test_provider_lists as lists
from tests.proxies.own import test_oxy246 as oxy, test_proxyseller as seller, test_royal241 as royal
from tests.proxies.providers.test_provider_lists import cheap, page, row
from tests.proxies.own.test_provider_restart171 import PHRASE


class ScheduledReads(unittest.TestCase):
    start = lists.ProviderListTests.start
    response = lists.ProviderListTests.response
    private = lists.ProviderListTests.private
    call = lists.ProviderListTests.call
    connect = lists.ProviderListTests.connect
    records = lists.ProviderListTests.records

    def setUp(self):
        self.now = 1800000000
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        lists.ProviderListTests.setUp(self)
        self.release = threading.Event()
        self.slow = threading.Event()
        self.fast = threading.Event()

    def approve(self, storage='system'):
        self.connect([cheap(1)], storage=storage, auto=True)
        self.connect(page(row(1)), 'webshare', storage, auto=True)
        self.requests.clear()
        self.now += 3601

    def wake(self, slow_reply, fast_reply, *, real_timer=False):
        def reply(request):
            self.requests.append(request.url.host)
            if request.url.host == 'api.proxy-cheap.com':
                self.slow.set()
                if not self.release.wait(8):
                    raise AssertionError('test did not release request')
                return slow_reply
            if request.url.host != 'proxy.webshare.io' or not self.slow.wait(4):
                raise AssertionError('expected a concurrent Webshare request')
            self.fast.set()
            return fast_reply(request) if callable(fast_reply) else fast_reply

        self.desk.sync.transport = httpx.MockTransport(reply)
        self.tick(real_timer)
        self.assertTrue(self.slow.wait(5))
        self.assertTrue(self.fast.wait(3), 'a slow provider held up an independent read')

    def tick(self, real_timer=False):
        # Advance to the deadline through the actual timer callback. Use
        # a real timer once, then skip just the initial delay in race tests.
        self.desk.sync.start()
        self.timer = self.desk.sync.timer
        if not real_timer:
            self.timer.cancel()
            self.timer.join()
            self.timer = threading.Timer(0, self.timer.function, args=self.timer.args)
            self.desk.sync.timer = self.timer
            self.timer.start()
        self.addCleanup(self.finish)

    def finish(self):
        self.release.set()
        self.timer.join(6)
        self.assertFalse(self.timer.is_alive())

    def wait_for_fast_commit(self, storage='system'):
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            status = self.call('status', 'webshare', storage)
            if status['last_sync'] == self.now:
                self.assertTrue(status['busy'])
                self.assertFalse(self.release.is_set())
                self.assertIsNone(self.desk.sync.timer)
                return
            time.sleep(.005)
        self.fail('Webshare must commit while Proxy-Cheap is blocked')

    def test_waking_timer_commits_both_lists_independently_in_one_store(self):
        self.approve()
        self.wake(httpx.Response(200, json=[cheap(1), cheap(2)]),
                  httpx.Response(200, json=page(row(1), row(2))), real_timer=True)
        self.wait_for_fast_commit()
        self.assertEqual(len(self.records()), 3)
        with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
            self.call('refresh')
        self.finish()
        self.assertEqual(len(self.records()), 4)
        self.assertEqual(self.call('status')['last_sync'], self.now)
        self.assertFalse(self.desk.handle('provider-calendar', {})['busy'])
        self.assertEqual(self.desk.sync.timer.interval, 3600)

    def test_same_key_in_two_stores_waits_for_first_rate_limit(self):
        self.connect([cheap(1)], storage='session', auto=True)
        self.approve()
        self.wake(httpx.Response(429, headers={'Retry-After': '7000'}),
                  httpx.Response(200, json=page(row(1))))
        self.wait_for_fast_commit()
        self.finish()
        self.assertEqual(self.call('status', storage='session')['rate_limited_until'], self.now + 7000)
        self.tick()
        self.finish()
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 7000)
        self.assertCountEqual(self.requests, ['api.proxy-cheap.com', 'proxy.webshare.io'])

    def test_removal_waits_for_manual_review_after_faster_success(self):
        self.approve()
        before = self.records()
        self.wake(httpx.Response(200, json=[cheap(2)]), httpx.Response(200, json=page(row(1))))
        self.wait_for_fast_commit()
        self.finish()
        self.assertEqual(self.call('status')['error'], 'provider_reduced')
        self.assertEqual(self.records(), before)
        self.desk.sync.transport = httpx.MockTransport(self.response)
        self.pages.append([cheap(2)])
        plan = self.call('refresh')
        self.assertTrue(plan['review'])
        self.assertEqual(self.records(), before)
        self.call('apply', ticket=plan['ticket'], confirm=True)
        self.assertNotEqual(self.records(), before)

    def test_parallel_success_does_not_hide_an_external_schedule_change(self):
        self.approve()
        self.wake(httpx.Response(200, json=[cheap(1), cheap(2)]), httpx.Response(200, json=page(row(1))))
        self.wait_for_fast_commit()
        with closing(sqlite3.connect(self.desk.path)) as writer, writer:
            writer.execute("""UPDATE provider_account SET next_sync=?, failure='provider_rate'
                              WHERE source='proxycheap'""", (self.now + 11000,))
        self.finish()
        self.assertEqual(self.call('status')['rate_limited_until'], self.now + 11000)
        self.assertEqual(len(self.records()), 2)

    def test_late_reply_cannot_commit_after_shared_deadline(self):
        self.approve()
        clock = SimpleNamespace(time=lambda: self.now, monotonic=lambda: seconds)
        seconds = 0
        with patch.object(provider_sync, 'time', clock):
            self.wake(httpx.Response(200, json=[cheap(1), cheap(2)]), httpx.Response(200, json=page(row(1))))
            self.wait_for_fast_commit()
            seconds = 30
            self.finish()
        self.assertEqual(self.call('status')['error'], 'provider_unavailable')
        self.assertEqual(self.call('status')['next_sync'], self.now + 3600)
        self.assertEqual(len(self.records()), 2)

    def test_close_during_both_downloads_prevents_next_page_and_all_writes(self):
        self.approve()
        before = self.records()

        def first(request):
            self.release.wait(8)
            return httpx.Response(200, json=page(row(1), more='next', count=2))

        self.wake(httpx.Response(200, json=[cheap(1), cheap(2)]), first)
        self.desk.close()
        self.finish()
        self.assertIsNone(self.desk.sync.timer)
        self.assertCountEqual(self.requests, ['api.proxy-cheap.com', 'proxy.webshare.io'])
        self.start()
        self.assertEqual(self.records(), before)
        self.assertEqual(self.desk.handle('provider-calendar', {})['overdue'], 2)

    def test_sealed_checkpoint_and_other_list_both_survive_restart(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.approve('file')

        def pages(request):
            if request.url.params['page'] == '1':
                return httpx.Response(200, json=page(row(1), more='next', count=2))
            return httpx.Response(503, headers={'Retry-After': '7500'})

        self.wake(httpx.Response(200, json=[cheap(1), cheap(2)]), pages)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            if self.call('status', 'webshare', 'file')['error'] == 'provider_rate':
                break
            time.sleep(.005)
        else:
            self.fail('expected an independent provider hold')
        self.finish()
        self.desk.close()
        self.start()
        self.assertIsNone(self.desk.sync.timer)
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        status = self.call('status', 'webshare', 'file')
        self.assertEqual(status['rate_limited_until'], self.now + 7500)
        self.assertEqual(status['sync_progress']['page'], 2)
        self.assertEqual(self.call('status', storage='file')['count'], 2)
        self.assertEqual(self.call('status', storage='file')['next_sync'], self.now + 3600)
        self.private((self.home / 'personal.pwv').read_bytes())

    def test_all_remote_providers_meet_at_barrier_and_local_file_also_refreshes(self):
        local.export(self.home, local.A)
        forms = dict(proxycheap=dict(key=lists.KEY, secret=lists.SECRET), webshare=dict(key=lists.WEB),
                     proxyseller=dict(key=seller.KEY), decodo=decodo.FORM,
                     iproyalresi=dict(key=royal.TOKEN, protocol='http'), oxylabs=oxy.FORM, iproyal=dict(protocol='http'))
        bodies = {'api.proxy-cheap.com': [cheap(1)], 'proxy.webshare.io': page(row(1)),
                  'proxy-seller.com': seller.account(seller.record(1)),
                  'api.oxylabs.io': oxy.index(), 'api.decodo.com': [decodo.USER], 'resi-api.iproyal.com': royal.page(royal.row(1))}
        barrier = None

        def reply(request):
            host = request.url.host
            self.requests.append(host)
            if request.url.path == oxy.PATHS[1]:
                return httpx.Response(200, json=[oxy.row()])
            if request.url.path == '/v2/endpoints/random':
                return httpx.Response(200, json=[decodo.GATE])
            if barrier:
                barrier.wait(timeout=5)
            return httpx.Response(200, json=bodies[host])

        self.desk.sync.transport = httpx.MockTransport(reply)
        for source, form in forms.items():
            preview = self.call('preview', source, 'session', **form)
            self.call('connect', source, 'session', ticket=preview['ticket'], confirm=True, automatic=True)
        self.requests.clear()
        self.now += 3601
        barrier = threading.Barrier(len(bodies))
        self.tick()
        self.finish()
        self.assertFalse(barrier.broken)
        self.assertCountEqual(self.requests, [*bodies, 'api.decodo.com', 'api.oxylabs.io'])
        accounts = self.desk.handle('provider-calendar', {})['items']
        self.assertCountEqual([item['source'] for item in accounts if item['last_sync'] == self.now], forms)
        self.assertEqual(len(self.records()), len(forms))

    def test_locked_system_credentials_do_not_prevent_session_refresh(self):
        self.connect([cheap(1)], auto=True)
        self.connect(page(row(1)), 'webshare', storage='session', auto=True)
        self.vault.lock()
        self.addCleanup(self.vault.unlock)
        self.requests.clear()
        self.pages.append(page(row(1), row(2)))
        self.now += 3601
        self.tick()
        self.finish()
        self.assertEqual(self.requests, [('GET', 'proxy.webshare.io')])
        self.assertEqual(self.call('status')['error'], 'vault_unavailable')
        self.assertEqual(self.call('status', 'webshare', 'session')['count'], 2)

    def test_stop_one_paged_download_does_not_invalidate_the_other_provider(self):
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.approve('file')
        stopped = threading.Event()

        def pages(request):
            if request.url.params['page'] == '1':
                return httpx.Response(200, json=page(row(1), more='next', count=2))
            progress = self.call('status', 'webshare', 'file')['sync_progress']
            self.call('reset-pages', 'webshare', 'file', progress_id=progress['progress_id'], confirm=True)
            stopped.set()
            return httpx.Response(200, json=page(row(2), count=2))

        self.wake(httpx.Response(200, json=[cheap(1), cheap(2)]), pages)
        self.assertTrue(stopped.wait(3))
        self.finish()
        status = self.call('status', 'webshare', 'file')
        self.assertEqual(status['count'], 1)
        self.assertNotIn('sync_progress', status)
        self.assertEqual(self.call('status', storage='file')['count'], 2)
