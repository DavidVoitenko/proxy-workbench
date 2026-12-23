"""Private queue interruption through the real worker and simulated HTTPS."""
import errno
import json
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.health import outage_retry
from proxy_workbench.proxies.checks import engine as proxytool
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


class Recovery(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.conn, self.store = wb.conn, wb.jobs()
        self.app = SimpleNamespace(data=self.home, mutex=threading.Lock(), _job_runner=True)
        self.app.read_connection = lambda: gui.App.read_connection(self.app)
        self.group = db.create_collection(self.conn, 'Owners')
        self.proxies = [f'http://192.0.2.{i}:8080' for i in range(1, 7)]
        self.keys = [add_candidate(self.conn, proxy, collection_id=self.group, origin='manual')
                     for proxy in self.proxies]
        config = proxytool.validate_targets([dict(url=f'https://owner{i}.invalid/check', statuses=[200])
                                             for i in (1, 2)],
                                            SimpleNamespace(attempts=1, timeout=1, max_bytes=1024))
        store_profile(self.conn, 'fixture', config)
        self.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.calls = []
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))

    def client(self, proxy, config):
        async def answer(request):
            index = self.proxies.index(proxy)
            service = int(request.url.host[5])
            self.calls.append((index, service))
            outcome = self.answer(index, service)
            if isinstance(outcome, Exception):
                raise outcome
            if callable(outcome):
                return await outcome()
            if isinstance(outcome, int):
                return httpx.Response(outcome, content=b'ok')
            return outcome
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    def start(self, *, workers=1, protect=True, cap=32, **kwargs):
        if protect:
            self.assertTrue(outage_retry.handler(self.app, dict(action='protection', enabled=True))['enabled'])
        body = dict(profile_id='fixture', collection_id=self.group, workers=workers, rate=100,
                    max_seconds=15, budget=dict(max_requests=cap, max_bytes=32768), **kwargs)
        reply = self.api.handle(apiv1.Request(
            'POST', '/v1/checks/check', body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': 'check-' + str(len(self.store.jobs())), 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 202, reply.json())
        self.job = reply.json()['job_id']
        return self.job

    def segment(self, answer, expected):
        self.calls.clear()
        self.answer = answer
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(1) as pool:
            result, = pool.submit(jobrunner.JobRunner(self.home).run_pending).result(timeout=10)
        self.assertEqual(result['state'], expected, result)
        self.assertEqual(result['job_id'], self.job)
        return self.store.checkpoint(self.job, 'execution')['state']

    def review(self):
        return outage_retry.handler(self.app, dict(action='review', job_id=self.job))

    def test_outage_and_recurrence_keep_costs_and_finished_measurements(self):
        key = self.start()
        self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
        self.assertEqual(len(self.calls), 8)
        time.sleep(.025)
        row = self.review()
        self.assertEqual((row['finished'], row['remaining']['requests']), (1, 24))
        self.assertEqual(row['windows'][0]['reason'], 'NETWORK_UNCERTAIN')
        self.assertEqual(row['windows'][0]['services'][1]['silence'], 3)
        self.assertEqual(self.store.unfinished(key), 5)
        self.store.resume(key, expected_seq=row['resume_seq'])
        self.segment(lambda i, s: 503 if i >= 2 and s == 2 else 200, 'paused')
        self.assertEqual(len(self.calls), 8)
        self.assertNotIn((0, 1), self.calls)
        time.sleep(.025)
        row = self.review()
        self.assertEqual((row['finished'], row['remaining']['requests']), (2, 16))
        self.assertEqual(row['windows'][1]['target'], 1)
        self.assertEqual(row['windows'][1]['services'][1]['service'], 3)
        self.store.resume(key, expected_seq=row['resume_seq'])
        state = self.segment(lambda i, s: 200, 'succeeded')
        self.assertCountEqual(self.calls, [(i, s) for i in range(2, 6) for s in (1, 2)])
        self.assertEqual((state['checked'], state['requests'], state['bytes']), (6, 24, 30))
        self.assertEqual(self.store.unfinished(key), 0)
        time.sleep(.025)
        row = self.review()
        self.assertEqual([x['reason'] for x in row['windows']], ['NETWORK_UNCERTAIN', 'TARGET_UNAVAILABLE', 'complete'])
        self.assertNotIn('resume_seq', row)
        for marker in ('192.0.2.', 'owner1.', 'owner2.', 'private', '://'):
            self.assertNotIn(marker, json.dumps(row))

    def test_device_offline_preserves_held_and_earlier_results(self):
        self.start()
        self.segment(lambda i, s: 200, 'succeeded')
        original = list(self.conn.execute('SELECT proxy,observation_id FROM results ORDER BY proxy'))
        key = self.start()
        failure = httpx.ConnectError('no network')
        failure.__cause__ = OSError(errno.ENETDOWN, 'offline')
        state = self.segment(lambda i, s: httpx.ReadTimeout('fixture') if i < 2 else failure, 'paused')
        self.assertEqual((state['checked'], state['requests'], self.store.unfinished(key)), (0, 5, 6))
        self.assertEqual(original, list(self.conn.execute('SELECT proxy,observation_id FROM results ORDER BY proxy')))
        self.assertEqual(self.review()['windows'][0]['reason'], 'LOCAL_NETWORK_UNAVAILABLE')
        time.sleep(.025)
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'succeeded')
        self.assertEqual(len(self.calls), 12)

    def test_prior_success_then_silence_but_no_assumption_on_cold_start(self):
        self.start()
        self.segment(lambda i, s: httpx.ConnectTimeout('fixture'), 'succeeded')
        self.assertEqual(len(self.calls), 12)
        self.start()
        self.segment(lambda i, s: 200, 'succeeded')
        self.start()
        state = self.segment(lambda i, s: httpx.ReadTimeout('fixture'), 'paused')
        self.assertEqual((state['stop_reason'], state['checked'], len(self.calls)), ('NETWORK_UNCERTAIN', 0, 6))

    def test_isolated_path_and_conflicting_replies(self):
        self.start()
        self.segment(lambda i, s: 200 if i != 3 else httpx.ProxyError('407 fixture'), 'succeeded')
        segment, = self.review()['windows']
        self.assertEqual(segment['failed_item'], 4)
        self.assertEqual(segment['services'][0]['transport'], 1)
        self.start()
        state = self.segment(lambda i, s: 200 if i != 3 or s == 2 else httpx.ConnectTimeout('fixture'), 'succeeded')
        self.assertNotIn('interruption', state)

    def test_retry_after_is_checked_again_during_dispatch_and_429_is_not_resumed(self):
        key = self.start()
        state = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        self.assertEqual(self.review()['reason'], 'wait')
        self.store.resume(key)
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), state)
        self.assertFalse(self.calls)
        with patch.object(time, 'time', return_value=state['next_attempt_at'] + 1):
            self.store.resume(key, expected_seq=self.review()['resume_seq'])
            self.segment(lambda i, s: 429, 'partial')
            self.assertEqual(len(self.calls), 1)
            row = self.review()
            self.assertEqual(row['reason'], 'rate')
            self.assertNotIn('resume_seq', row)

    def test_spent_requests_cannot_be_renewed(self):
        key = self.start(cap=8)
        state = self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('fixture'), 'partial')
        self.assertEqual((state['requests'], self.store.unfinished(key)), (8, 5))
        self.assertEqual(self.review()['reason'], 'spent')
        self.assertNotIn('resume_seq', self.review())

    def test_default_preserves_legacy_partial_contract(self):
        self.start(protect=False)
        state = self.segment(lambda i, s: 503 if s == 1 else 200, 'partial')
        self.assertNotIn('interruption', state)
        self.assertEqual(self.review()['stop_status'], 503)

    def test_simultaneous_service_refusals_do_not_replace_results(self):
        key = self.start()
        state = self.segment(lambda i, s: 502 if s == 1 else 504, 'paused')
        self.assertEqual((state['checked'], state['requests'], self.store.unfinished(key)), (0, 6, 6))
        window, = self.review()['windows']
        self.assertEqual([s['service'] for s in window['services']], [3, 3])
        self.assertFalse(list(self.conn.execute('SELECT 1 FROM observations')))

    def test_two_remaining_hosts_still_silent_after_an_explicit_disconnect(self):
        key = self.start()
        failure = httpx.ConnectError('network')
        failure.__cause__ = OSError(errno.ENETDOWN, 'offline')
        self.segment(lambda i, s: 200 if i < 4 else failure, 'paused')
        time.sleep(.025)
        self.store.resume(key, expected_seq=self.review()['resume_seq'])
        state = self.segment(lambda i, s: httpx.ConnectTimeout('fixture'), 'paused')
        self.assertEqual((state['stop_reason'], state['checked'], self.store.unfinished(key)),
                         ('INCONCLUSIVE', 4, 2))
        time.sleep(.025)
        self.store.resume(key, expected_seq=self.review()['resume_seq'])
        self.segment(lambda i, s: 200, 'succeeded')
        self.assertCountEqual(self.calls, [(i, s) for i in (4, 5) for s in (1, 2)])

    def test_first_target_success_is_counted_even_if_the_second_defers(self):
        self.start()
        self.segment(lambda i, s: 200 if s == 1 else httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        window, = self.review()['windows']
        self.assertEqual((window['services'][0]['passed'], window['services'][1]['service']), (1, 1))
        self.assertEqual(window['checked'], 0)

    def test_removed_and_readded_member_cannot_resume(self):
        key = self.start()
        state = self.segment(lambda i, s: 503 if s == 2 else 200, 'paused')
        self.conn.execute('DELETE FROM membership WHERE endpoint_id=? AND collection_id=?',
                          (self.keys[0], self.group))
        db.add_member(self.conn, self.group, self.keys[0])
        self.conn.commit()
        self.store.resume(key)
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), state)
        self.assertFalse(self.calls)

    def test_early_resume_enforces_interval_and_after_resume_does_not_restore_budget(self):
        key = self.start(cap=10, min_host_interval_s=1, max_per_host=1)
        state = self.segment(lambda i, s: 503 if s == 1 else 200, 'paused')
        row = self.review()
        self.assertEqual(row['reason'], 'wait')
        self.store.resume(key)
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), state)
        self.assertFalse(self.calls)
        with patch.object(time, 'time', return_value=row['until'] + 1):
            self.store.resume(key, expected_seq=self.review()['resume_seq'])
            final = self.segment(lambda i, s: 200, 'partial')
        self.assertEqual((len(self.calls), final['requests']), (4, 10))
        self.assertEqual(self.review()['reason'], 'spent')

    def test_changed_profile_while_paused_is_not_dispatched(self):
        key = self.start()
        state = self.segment(lambda i, s: 502 if s == 2 else 200, 'paused')
        self.conn.execute("UPDATE profiles SET config=json_set(config,'$.targets[0].url','https://new.invalid/')")
        self.conn.commit()
        self.store.resume(key)
        self.assertEqual(self.segment(lambda i, s: 200, 'paused'), state)
        self.assertFalse(self.calls)

    def test_late_answer_after_silence_remains_complete(self):
        import asyncio
        released = asyncio.Event()

        async def late_success():
            await asyncio.wait_for(released.wait(), 2)
            return httpx.Response(200)

        async def timeout():
            released.set()
            raise httpx.ConnectTimeout('fixture')

        def answer(i, s):
            if i == 0 or i == 1 and s == 1:
                return 200
            if i == 1:
                return late_success
            if i == 4 and s == 2:
                return timeout
            return httpx.ConnectTimeout('fixture')

        self.start(workers=3)
        state = self.segment(answer, 'paused')
        self.assertEqual(state['stop_reason'], 'NETWORK_UNCERTAIN')
        self.assertEqual(state['requests'], len(self.calls))
        self.assertEqual(state['checked'], 2)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_desktop_opt_in_and_confirm_exact_remainder(self):
        from unittest.mock import Mock
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome
        create = gui.make_server

        def local(*args, **kwargs):
            server = create(*args, **kwargs)
            server.app._job_runner = Mock()
            return server

        self.enterContext(patch.object(gui, 'make_server', local))
        page = chrome(self, 'results')
        page.locator('#open-outage-retry').click()
        with page.expect_response('**/api/outage-retry'):
            page.locator('#outage-protection').check()
        key = self.start(protect=False)
        self.segment(lambda i, s: 200 if i < 2 else httpx.ConnectTimeout('fixture'), 'paused')
        time.sleep(.025)
        page.locator('#outage-refresh').click()
        dialog = page.locator('#outage-retry-dialog')
        expect(dialog).to_contain_text('three different proxy hosts')
        expect(dialog).to_contain_text('Service 2')
        expect(dialog).not_to_contain_text('workspace.')
        expect(dialog).not_to_contain_text('192.0.2.')
        page.once('dialog', lambda d: d.dismiss())
        page.locator('#outage-queue').click()
        self.assertEqual(self.store.job(key).state, 'paused')
        page.once('dialog', lambda d: d.accept())
        page.locator('#outage-queue').click()
        expect(page.locator('#outage-status')).to_contain_text('queued')
        self.segment(lambda i, s: 200, 'succeeded')
        self.assertCountEqual(self.calls, [(i, s) for i in range(2, 6) for s in (1, 2)])
        page.locator('#outage-refresh').click()
        expect(dialog).to_contain_text('finished 6 of 6')
        expect(dialog.locator('details')).to_have_count(2)
        expect(dialog.locator('#outage-queue')).to_be_hidden()
