"""Authenticated, read-only HTTPS queue explanations through Jobs and Results."""
from contextlib import closing
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import keys as apikeys
from proxy_workbench.base.storage import db
from proxy_workbench.desktop.updates import desktop as desktop_updates, version_notice
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.health import outage_retry, digest as target_health_digest
from tests.proxies.jobs import test_history228 as https
from tests.web.api import test_outage323 as private
from tests.support.offline_guard import offline_network
from tests.desktop.updates.test_inspection_browser import chrome
from tests.support.web_support import ServerFixture


PATH = '/api/results/local-failures'
browser = unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')


def offline(case):
    guard = case.enterContext(offline_network())
    case.addCleanup(case.assertEqual, guard, [])
    case.enterContext(patch.object(desktop_updates.DesktopUpdates, 'start'))
    case.enterContext(patch.object(version_notice.VersionNotice, 'start'))


class Private(unittest.TestCase):
    client = private.Recovery.client
    start = private.Recovery.start
    segment = private.Recovery.segment
    review = private.Recovery.review

    def setUp(self):
        offline(self)
        private.Recovery.setUp(self)

    def test_owner_selects_exact_queue_and_collection(self):
        key = self.start(protect=False)
        self.segment(lambda i, s: 200, 'succeeded')
        client = self.enterContext(closing(ServerFixture(self.home))).client
        body = dict(digest=True, job_id=key, collection_id=self.group)
        self.assertEqual(client.post(PATH, json=body, headers={'X-Workbench-Token': ''}).status_code, 403)
        for payload in ({'digest': True}, {'digest': True, 'job_id': key}, dict(body, digest=1),
                        dict(body, batch=True), dict(body, job_id=''), dict(body, collection_id=None),
                        dict(body, action='queue'), dict(body, url='PRIVATE')):
            self.assertEqual(client.post(PATH, json=payload).status_code, 400)
        self.assertEqual(client.post(PATH + '?x', json=body).status_code, 400)
        duplicate = json.dumps(body)[:-1] + ', "digest":true}'
        self.assertEqual(client.post(PATH, content=duplicate).status_code, 400)
        self.assertEqual(client.post(PATH, json={}).json()['jobs'], [])
        self.assertEqual(client.post(PATH, json=dict(job_id=key, batch=True)).status_code, 409)
        before = list(self.conn.iterdump())
        reply = client.post(PATH, json=body)
        self.assertEqual(reply.status_code, 200, reply.text)
        self.assertEqual(reply.headers['cache-control'], 'no-store')
        report = reply.json()
        self.assertEqual((report['scope'], report['queue']['confirmed'], report['finding']),
                         ('private', 6, 'unknown'))
        self.assertNotIn('runs', report)
        self.assertEqual(before, list(self.conn.iterdump()))
        for marker in ('192.0.2.', '://', 'owner1.', 'Owners', 'fixture', 'job-', self.group,
                       'summary"', 'recommendation', 'resume_seq', str(self.store.job(key).created_at)):
            self.assertNotIn(marker, reply.text)
        other = db.create_collection(self.conn, 'Different')
        self.conn.commit()
        for request in (dict(body, collection_id=other), dict(body, collection_id=db.PUBLIC_COLLECTION_ID),
                        dict(body, job_id='job-0000000000000000')):
            refused = client.post(PATH, json=request)
            self.assertEqual(refused.status_code, 409)
            self.assertEqual(refused.json()['code'], 'job_unavailable')
        self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
        self.conn.commit()
        self.assertEqual(client.post(PATH, json=body).status_code, 409)

    def test_another_collection_delay_only_affects_dispatch(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        time.sleep(.025)
        before = target_health_digest.read(self.home, key, time.time())
        self.assertNotIn('wait_s', before)
        self.app.conn = self.conn
        checkpoint = self.store.checkpoint(key, 'execution')['state']
        self.assertTrue(outage_retry.resume_ready(self.app, self.store.job(key), checkpoint))
        other = db.create_collection(self.conn, 'Different')
        self.conn.commit()
        extra = self.store.submit('check', jobs.Scope(other, 'fixture', 1))
        self.store.save_checkpoint(extra.id, 'execution', dict(next_attempt_at=time.time() + 180))
        self.assertNotIn('wait_s', target_health_digest.read(self.home, key, time.time()))
        report = target_health_digest.desktop(self.home, dict(digest=True, job_id=key, collection_id=self.group))
        self.assertNotIn('wait_s', report)
        self.assertEqual((report['service'], report['http_status']), (1, 503))
        self.assertEqual(self.review()['reason'], 'wait')
        self.assertFalse(outage_retry.resume_ready(self.app, self.store.job(key), checkpoint))

    @browser
    def test_switch_queues_while_first_read_is_in_flight(self):
        from playwright.sync_api import expect

        first = self.start(protect=False)
        self.segment(lambda i, s: 200, 'succeeded')
        second = self.start()
        self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('PRIVATE'), 'paused')
        page = chrome(self, 'pools')
        panel = page.locator('#https-digest-dialog')
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        read = target_health_digest.desktop

        def delayed(directory, body):
            report = read(directory, body)
            if body['job_id'] == first:
                ready.set()
                release.wait(timeout=15)
            return report

        with patch.object(target_health_digest, 'desktop', delayed):
            page.locator(f'[data-job-digest="{first}"]').click()
            self.assertTrue(ready.wait(5))
            expect(panel).to_have_accessible_name('Explain HTTPS queue')
            page.keyboard.press('Escape')
            page.locator(f'[data-job-digest="{second}"]').click()
            expect(panel.locator('[data-digest-finding="timeout"]')).to_contain_text('Check the device connection')
            with page.expect_response('**' + PATH) as late:
                release.set()
            self.assertEqual(late.value.status, 200)
        expect(panel).to_contain_text('Unexpired passes · 1 of 6 (16.67%)')
        expect(panel).to_contain_text('Pending without a verdict · 5')
        expect(panel).to_contain_text('No reply 3')
        page.evaluate("setLang('ru')")
        expect(panel).to_be_empty()
        self.assertIsNone(panel.get_attribute('aria-labelledby'))
        action = page.locator(f'[data-job-digest="{first}"]')
        expect(action).to_have_text('Разобрать очередь HTTPS')
        action.click()
        expect(panel).to_contain_text('6 из 6 (100%)')
        expect(panel).not_to_contain_text('workspace.')
        expect(panel).not_to_contain_text('PRIVATE')
        self.assertEqual(self.store.job(second).state, 'paused')

    @browser
    def test_jobs_private_pause_recovery_and_revocation(self):
        from playwright.sync_api import expect

        key = self.start()
        self.segment(lambda i, s: 503 if s == 2 else 200, 'paused')
        # Pools also opens the API key panel, which upgrades its table on first load.
        apikeys.ensure_schema(self.conn)
        self.conn.commit()
        page = chrome(self, 'pools')
        sent = []
        page.on('request', lambda r: sent.append(r.post_data_json) if r.url.endswith(PATH) else None)
        before = list(self.conn.iterdump())
        calls = self.calls[:]
        action = page.locator(f'[data-job-digest="{key}"]')
        action.click()
        panel = page.locator('#https-digest-dialog')
        expect(panel.locator('[data-digest-finding="service_pause"]')).to_contain_text('HTTP 503')
        expect(panel).to_contain_text('Pending without a verdict · 6')
        expect(panel).to_contain_text('Unexpired passes · 0 of 6')
        service = panel.locator('[data-digest-service="2"]')
        expect(service).to_contain_text('Service refusals 3')
        expect(service).to_contain_text('No valid attempts')
        self.assertEqual(sent, [dict(digest=True, job_id=key, collection_id=self.group)])
        self.assertEqual(calls, self.calls)
        self.assertEqual(before, list(self.conn.iterdump()))
        self.store.resume(key)
        self.segment(lambda i, s: 200, 'succeeded')
        before = list(self.conn.iterdump())
        refresh = panel.get_by_role('button', name='Refresh')
        refresh.click()
        expect(panel).to_contain_text('Unexpired passes · 6 of 6 (100%)')
        expect(service).to_contain_text('Successful check after a failure')
        expect(service).to_contain_text('Passed × 6')
        expect(panel).to_contain_text('Runs · 2')
        self.assertEqual(before, list(self.conn.iterdump()))
        for marker in ('192.0.2.', '.invalid', 'Owners', 'workspace.', 'undefined', 'job-', '{'):
            self.assertNotIn(marker, panel.inner_text())
        self.conn.execute('UPDATE job_item SET access_revision=2')
        self.conn.commit()
        refresh.click()
        expect(panel).to_contain_text('This queue is unavailable')
        expect(service).to_have_count(0)
        page.keyboard.press('Escape')
        expect(panel).to_be_empty()


class Public(unittest.TestCase):
    job = https.HttpsComparison.job

    def setUp(self):
        offline(self)
        https.HttpsComparison.setUp(self)
        self.at = time.time() - 300

    @browser
    def test_fresh_comparison_ages_without_a_new_request(self):
        from playwright.sync_api import expect

        self.at = time.time() - 10
        key = self.job([200, 'cert', 200], 200)
        page = chrome(self, 'pools')
        page.clock.install()
        sent = []
        page.on('request', lambda r: sent.append(r.post_data_json) if r.url.endswith(PATH) else None)
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        expect(panel.locator('[data-digest-finding="path"]')).to_contain_text('Keep verification enabled')
        stale = 'These saved observations cannot confirm the current state'
        expect(panel).not_to_contain_text(stale)
        page.clock.fast_forward(61000)
        expect(panel).to_contain_text(stale)
        self.assertEqual(sent, [dict(digest=True, job_id=key, collection_id=db.PUBLIC_COLLECTION_ID)])

    @browser
    def test_results_choose_exact_job_and_clear_stale_finding(self):
        from playwright.sync_api import expect

        first = self.job([500] * 3, 500)
        self.job([200] * 3, 200)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        button = dialog.locator('#compare-local-digest')
        button.click()
        result = dialog.locator('#local-attempt-detail')
        expect(result).to_contain_text('Recovery confirmed')
        expect(result).to_contain_text('90 s after a shared HTTP 500')
        expect(result).to_contain_text('These saved observations cannot confirm the current state')
        expect(result).to_contain_text('including 3 repeats')
        dialog.locator('select').first.select_option(first)
        expect(result).to_be_empty()
        button.click()
        expect(result.locator('[data-digest-finding="shared"]')).to_contain_text('HTTP 500')
        expect(result).to_contain_text('Check service and gateway logs')
        for marker in ('Recovery confirmed', 'PRIVATE', '192.0.2.', '.invalid', 'workspace.', 'undefined', '{'):
            self.assertNotIn(marker, result.inner_text())
        page.keyboard.press('Escape')
        expect(dialog).to_be_empty()
