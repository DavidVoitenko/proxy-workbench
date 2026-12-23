"""Compare saved public queues through the owner Desktop route, using synthetic observations."""
from contextlib import closing
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_target_health183 as saved
from tests.support import web_support


PATH = '/api/results/local-failures'


class BatchDesktop(unittest.TestCase):
    setUp = saved.Batch.setUp
    journal = saved.Batch.journal
    fill = saved.Batch.fill
    seed = saved.Batch.seed
    direct = saved.Batch.direct
    cli = saved.Batch.cli

    def desktop(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(patch.object(proxytool, 'request_once', side_effect=AssertionError('new request')))
        server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        server.app.personal._factory = lambda: None
        server.app.personal.schedule.background = False
        self.http = server.client
        self.body = dict(job_id=self.key, batch=True)

    def report(self):
        before = list(self.conn.iterdump())
        response = self.http.post(PATH, json=self.body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', 'job-', str(saved._START),
                       self.config['request_profile_digest'], 'ConnectTimeout'):
            self.assertNotIn(marker, response.text)
        self.assertEqual(response.json(), self.cli(*self.args))
        self.assertEqual(before, list(self.conn.iterdump()))
        return response.json()

    def test_entire_job_including_row_26_and_one_saved_control(self):
        self.journal(26)
        self.fill([saved._OK] * 25 + [saved._DOWN])
        self.desktop()
        window, = self.report()['windows']
        self.assertEqual((window['finding'], window['failed_item'], window['cause']),
                         ('single_address', 26, 'unknown'))
        self.direct(200, 30)
        self.assertEqual(self.report()['windows'][0]['cause'], 'path')

    def test_one_control_covers_only_first_service_and_gaps_are_visible(self):
        self.journal()
        self.fill([(503, 504, 200)] * 3)
        self.direct(503)
        self.desktop()
        window, = self.report()['windows']
        self.assertEqual((window['finding'], window['corroborated_target'], window['cause']),
                         ('multiple_targets', 0, 'unknown'))
        self.fill([saved._OK] * 3, offsets=[0, 61, 122])
        self.assertIn('insufficient_endpoint_hosts', self.report()['windows'][0]['reasons'])
        self.conn.execute('UPDATE job_item SET observation_id=NULL')
        self.conn.commit()
        missing = self.report()
        self.assertEqual((missing['untimed'], missing['windows']), (3, []))

    def test_strict_owner_only_request_and_eligible_job(self):
        self.journal()
        self.fill([saved._OK] * 3)
        self.desktop()
        post = self.http.post
        self.assertEqual(post(PATH, json=self.body, headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        for extra in ({'batch':1}, {'batch':False}, {'job_id':True}, {'job_id':'PRIVATE'}, {'quick':'blocked'},
                      {'item':1}, {'recovery':True}, {'controls':[]}, {'url':'PRIVATE'}, {'limit':1}):
            self.assertEqual(post(PATH, json=dict(self.body, **extra)).status_code, 400)
        self.assertEqual(post(PATH, json={'batch':True}).status_code, 400)
        self.assertEqual(post(PATH + '?data=PRIVATE', json=self.body).status_code, 400)
        self.assertEqual(post(PATH, content=b'{"batch":false,"batch":true}').status_code, 400)
        self.assertEqual(post(PATH, json=dict(self.body, job_id='job-ffffffffffffffff')).status_code, 409)
        self.conn.execute("UPDATE profiles SET config='{}'")
        self.conn.commit()
        self.assertEqual(post(PATH, json=self.body).json()['code'], 'batch_unavailable')
        self.conn.execute("UPDATE job SET state='paused' WHERE id=?", (self.key,))
        self.conn.commit()
        response = post(PATH, json=self.body)
        self.assertEqual((response.status_code, response.json()['code']), (409, 'job_unavailable'))

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_diagnosis_opens_original_row_beyond_page(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.journal(26)
        self.fill([saved._OK] * 25 + [saved._DOWN], offsets=list(reversed(range(26))))
        self.direct(200, 35)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('[data-reason="blocked"]').click()
        compare = dialog.locator('#compare-local-job')
        compare.click()
        detail = dialog.locator('#local-attempt-detail')
        cause = detail.locator('[data-diagnosis="path"]')
        expect(cause).to_contain_text('Row in job 26')
        cause.get_by_role('button', name='Check recovery').click()
        expect(detail).to_contain_text('Row 26 · Saved checks on this path')
        expect(detail).to_contain_text('Comparable')
        detail.get_by_role('button', name='Close', exact=True).click()
        expect(compare).to_be_focused()
        # A second control for a job must invalidate the inference.
        self.direct(503, 35)
        compare.click()
        expect(detail.locator('[data-diagnosis="unknown"]')).to_be_visible()
        expect(detail.locator('[data-recovery]')).to_have_count(0)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_diagnosis_identifies_target_without_suggesting_a_failed_proxy(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.journal()
        self.fill([(503, 200, 200)] * 3)
        self.direct(503)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-job').click()
        detail = page.locator('#local-attempt-detail')
        expect(detail.locator('[data-diagnosis="target"]')).to_contain_text('Service 1 · HTTP 503')
        expect(detail.locator('[data-recovery]')).to_have_count(0)

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_click_from_empty_filter_and_leave_detail(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.journal()
        self.fill([(503, 504, 200)] * 3)
        self.direct(503)
        page = chrome(self, 'results')
        calls = []
        page.on('request', lambda r: calls.append(r.post_data_json) if r.url.endswith(PATH) else None)
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('[data-reason="blocked"]').click()
        compare = dialog.get_by_role('button', name='Compare the whole job')
        expect(compare).to_be_enabled()
        self.assertFalse(any('batch' in call for call in calls))
        compare.click()
        detail = dialog.locator('#local-attempt-detail')
        expect(detail).to_contain_text('Service 1 · Same refusal on the direct path')
        expect(detail).to_contain_text('Cause unknown')
        expect(detail).to_contain_text('Service 2 · HTTP 504 × 3')
        self.assertEqual([call for call in calls if 'batch' in call], [dict(job_id=self.key, batch=True)])
        for marker in ('PRIVATE', '.invalid', '192.0.2.', 'workspace.', 'job-'):
            self.assertNotIn(marker, detail.inner_text())
        detail.get_by_role('button', name='Close', exact=True).click()
        expect(compare).to_be_focused()
        self.fill([saved._OK] * 3, offsets=[0, 61, 122])
        compare.click()
        expect(detail).to_contain_text('Fewer than three distinct proxy hosts')
        expect(detail.locator('details[data-batch-window]')).to_have_count(3)
        dialog.locator('[data-reason="http_5xx"]').click()
        expect(detail).to_be_hidden()
        expect(detail).to_be_empty()
