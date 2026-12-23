"""Private HTTPS history through the authenticated Desktop action, with simulated checks."""
from contextlib import closing
import json
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.health import digest as target_health_digest
from tests.proxies.health import test_digest_desktop165 as desktop
from tests.proxies.jobs import test_service_history169 as history
from tests.web.api.test_apiv1_service import ADMIN, get
from tests.desktop.updates.test_inspection_browser import chrome
from tests.support.web_support import ServerFixture


def timeout(index, service):
    return httpx.ConnectTimeout('PRIVATE') if (index, service) == (3, 2) else 200


class Episodes(unittest.TestCase):
    setUp = history.History.setUp
    client = history.History.client
    start = history.History.start
    segment = history.History.segment
    check = history.History.check

    def series(self):
        first = self.check(timeout)
        passed = self.check(lambda i, s: 200)
        return first, passed, self.check(timeout, reverse=True)

    def test_strict_request_no_ids_and_unchanged_default(self):
        _, _, key = self.series()
        client = self.enterContext(closing(ServerFixture(self.home))).client
        selection = dict(digest=True, job_id=key, collection_id=self.group)
        request = dict(selection, recurrence=True)
        other = db.create_collection(self.conn, 'Different')
        self.conn.commit()
        calls = self.calls[:]
        before = list(self.conn.iterdump())
        path = desktop.PATH
        self.assertEqual(client.post(path, json=request, headers={'X-Workbench-Token': ''}).status_code, 403)
        for invalid in (dict(selection, recurrence=1), dict(selection, recurrence=False),
                        dict(request, url='PRIVATE'), dict(request, batch=True),
                        dict(request, digest=False), {'recurrence': True}, dict(request, job_id='')):
            self.assertEqual(client.post(path, json=invalid).status_code, 400, invalid)
        duplicate = json.dumps(request)[:-1] + ', "recurrence": true}'
        self.assertEqual(client.post(path, content=duplicate).status_code, 400)
        for collection in (db.PUBLIC_COLLECTION_ID, other):
            self.assertEqual(client.post(path, json=dict(request, collection_id=collection)).status_code, 409)
        legacy = client.post(path, json=selection).json()
        self.assertNotIn('fresh_ms', legacy['history'])
        self.assertNotIn('recurrence', legacy['services'][0]['history'])
        response = client.post(path, json=request)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('summary', 'recommendation', 'PRIVATE', 'TCP_TIMEOUT', 'ConnectTimeout', self.group,
                       'job-', 'fixture', '192.0.2.', 'owner1.', '://', *self.keys):
            self.assertNotIn(marker, response.text)
        data = response.json()
        self.assertEqual((data['finding'], data['service']), ('timeout', 2))
        self.assertFalse(data['history']['direct_confirmed'])
        self.assertTrue(0 < data['history']['fresh_ms'] < data['fresh_ms'])
        first, second = [s['history']['recurrence'] for s in data['services']]
        self.assertEqual((first['finding'], first['episodes']), ('passed', []))
        self.assertEqual((second['finding'], second['recoveries'], second['recurrences']), ('recurrence', 1, 1))
        self.assertEqual(second['episodes'][1], dict(first_job=3, last_job=3, failed_item=3, failed_paths=1,
                                                     scope='path', stage='connection', timeout=True, returned_from=1))
        old = target_health_digest.read(self.home, key, time.time() + 8000, collection_id=self.group, recurrence=True)
        self.assertEqual(old['history']['fresh_ms'], 0)
        self.assertEqual(old['services'][1]['history']['recurrence']['evidence'], 'historical')
        self.assertEqual(before, list(self.conn.iterdump()))
        self.assertEqual(self.calls, calls)
        api = get(self.api, '/v1/jobs/' + key, key=ADMIN.key_id, query='digest=true')
        self.assertEqual(api.status_code, 200)
        self.assertNotIn('recurrence', api.json()['digest']['services'][1]['history'])
        self.conn.execute('UPDATE collections SET archived_at=? WHERE id=?', (time.time(), self.group))
        self.conn.commit()
        self.assertEqual(client.post(path, json=request).status_code, 409)

    @desktop.browser
    def test_private_button_timeout_expiry_and_reselection(self):
        from playwright.sync_api import expect

        first, passed, key = self.series()
        page = chrome(self, 'pools')
        page.clock.install()
        sent = []
        calls = self.calls[:]
        page.on('request', lambda r: sent.append(r.post_data_json) if r.url.endswith(desktop.PATH) else None)
        panel = page.locator('#https-digest-dialog')
        action = panel.get_by_role('button', name='Failures after recovery')
        page.locator(f'[data-job-digest="{key}"]').click()
        expect(panel.locator('[data-digest-finding="timeout"]')).to_contain_text('All other services passed')
        expect(panel.locator('[data-digest-recurrence]')).to_have_count(0)
        action.click()
        expect(panel.locator('[data-digest-service="1"] [data-digest-recurrence="passed"]')).to_be_visible()
        report = panel.locator('[data-digest-service="2"] [data-digest-recurrence="recurrence"]')
        expect(report).to_contain_text('The same failure returned')
        expect(report).to_contain_text('Recoveries · 1 · Recurrences · 1')
        expect(report.locator('li').first).to_contain_text('All paths passed in job 2')
        expect(report.locator('li').last).to_contain_text('position 3 · Timeout · Same failure as in job 1')
        expect(panel).to_contain_text('1 → 0 → 1')
        expect(panel).to_contain_text('cannot confirm a direct outage')
        for marker in ('PRIVATE', 'job-', '192.0.2.', self.group, 'workspace.', 'undefined', '{'):
            self.assertNotIn(marker, panel.inner_text())
        expect(panel).not_to_contain_text('This comparison describes the past only')
        page.clock.fast_forward(61000)
        expect(panel).to_contain_text('This comparison describes the past only')
        selection = dict(digest=True, job_id=key, collection_id=self.group)
        self.assertEqual(sent, [selection, dict(selection, recurrence=True)])
        page.keyboard.press('Escape')
        page.locator(f'[data-job-digest="{passed}"]').click()
        action.click()
        recovered = panel.locator('[data-digest-recurrence="recovered"]')
        expect(recovered).to_contain_text('position 4')
        expect(recovered).to_contain_text('Recurrences · 0')
        expect(report).to_have_count(0)
        self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE job_id=?', (first,))
        self.conn.commit()
        panel.get_by_role('button', name='Refresh').click()
        expect(panel.locator('[data-digest-recurrence="unknown"]')).to_have_count(2)
        expect(panel).to_contain_text('At least two comparable jobs')
        expect(recovered).to_have_count(0)
        self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
        self.conn.commit()
        panel.get_by_role('button', name='Refresh').click()
        expect(panel).to_contain_text('This queue is unavailable')
        expect(panel.locator('[data-digest-recurrence]')).to_have_count(0)
        self.assertEqual(self.calls, calls)

    @desktop.browser
    def test_late_history_does_not_replace_another_queue(self):
        from playwright.sync_api import expect

        _, passed, key = self.series()
        page = chrome(self, 'pools')
        panel = page.locator('#https-digest-dialog')
        button = panel.get_by_role('button', name='Failures after recovery')
        ready, release = threading.Event(), threading.Event()
        self.addCleanup(release.set)
        read = target_health_digest.desktop

        def delayed(directory, body):
            report = read(directory, body)
            if body.get('recurrence') and body['job_id'] == key:
                ready.set()
                release.wait(timeout=15)
            return report

        with patch.object(target_health_digest, 'desktop', delayed):
            page.locator(f'[data-job-digest="{key}"]').click()
            button.click()
            self.assertTrue(ready.wait(5))
            page.keyboard.press('Escape')
            page.locator(f'[data-job-digest="{passed}"]').click()
            button.click()
            expect(panel.locator('[data-digest-recurrence="recovered"]')).to_be_visible()
            with page.expect_response('**' + desktop.PATH) as late:
                release.set()
            self.assertEqual(late.value.status, 200)
        expect(panel.locator('[data-digest-recurrence="recurrence"]')).to_have_count(0)
        expect(panel.locator('[data-digest-recurrence="recovered"]')).to_be_visible()

    @desktop.browser
    def test_changed_scope_paths_and_result_then_mixed_interval(self):
        from playwright.sync_api import expect

        self.check(lambda i, s: 500)
        self.check(lambda i, s: 200)
        changed = self.check(lambda i, s: 400 if i < 2 and s == 2 else 200)
        self.check(lambda i, s: 400 if i < 3 and s == 2 else 200)
        mixed = self.check(lambda i, s: 200)
        last = self.check(lambda i, s: 500)
        page = chrome(self, 'pools')
        page.evaluate("setLang('ru')")
        panel = page.locator('#https-digest-dialog')

        def compare(key):
            page.locator(f'[data-job-digest="{key}"]').click()
            panel.get_by_role('button', name='Сбои после восстановления').click()
            return panel.locator('[data-digest-service="2"] [data-digest-recurrence]')

        result = compare(changed)
        expect(result).to_have_attribute('data-digest-recurrence', 'different_failure')
        expect(result.locator('li').first).to_contain_text('HTTP 500')
        for text in ('Только этот сервис', 'HTTP 400', 'Изменился охват', 'другие пути', 'тип сбоя или ответ'):
            expect(result.locator('li').last).to_contain_text(text)
        page.keyboard.press('Escape')
        result = compare(mixed)
        expect(result).to_have_attribute('data-digest-recurrence', 'unknown')
        expect(result.locator('li').last).to_contain_text('3–4 · Сбои различаются')
        page.keyboard.press('Escape')
        result = compare(last)
        expect(result).to_have_attribute('data-digest-recurrence', 'first_failure')
        expect(result).to_contain_text('Повторов · 0')
        expect(result).not_to_contain_text('Повтор сбоя из задания')
        expect(panel).not_to_contain_text('workspace.')


class Public(unittest.TestCase):
    job = desktop.Public.job
    setUp = desktop.Public.setUp

    @desktop.browser
    def test_no_private_history_on_public_queue(self):
        from playwright.sync_api import expect

        key = self.job([500] * 3, 500)
        body = dict(digest=True, recurrence=True, job_id=key, collection_id=db.PUBLIC_COLLECTION_ID)
        with closing(ServerFixture(self.home)) as server:
            self.assertEqual(server.client.post(desktop.PATH, json=body).status_code, 409)
        page = chrome(self, 'pools')
        page.locator(f'[data-job-digest="{key}"]').click()
        panel = page.locator('#https-digest-dialog')
        expect(panel.locator('[data-digest-service]').first).to_be_visible()
        expect(panel.get_by_role('button', name='Failures after recovery')).to_have_count(0)
