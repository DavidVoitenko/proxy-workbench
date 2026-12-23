"""Owner Desktop recovery after a shared 5xx, with loopback UI and synthetic probes."""
from contextlib import closing
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.health import history
from proxy_workbench.desktop.updates import version_notice
from tests.native import test_diagnose233 as native
from tests.support import web_support
from tests.proxies.health.test_control179 import HISTORY, PATH
from tests.desktop.updates.test_inspection_browser import chrome


class DesktopRecovery(unittest.TestCase):
    setUp = native.ServiceReview.setUp
    job = native.ServiceReview.job
    second = native.ServiceReview.second
    args = native.ServiceReview.args
    cli = native.ServiceReview.cli

    def prepare(self, *, direct=None, first=False, age=5):
        self.at = int(time.time()) - 90 - age
        self.previous = self.job([500] * 3, 500) if first else self.second()
        self.key = self.job([200] * 3, direct)
        self.get.reset_mock()
        self.get.return_value = httpx.Response(200)
        self.dns.reset_mock()
        self.tcp.reset_mock()
        self.selection = dict(job_id=self.key, item=1, service=1 if first else 2)
        self.preview = dict(self.selection, action='preview_recovery')

    def desktop(self):
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        self.server = self.enterContext(closing(web_support.ServerFixture(self.home)))
        self.client = self.server.client

    def post(self, data):
        return self.client.post(PATH, json=data)

    def services(self, earlier=True):
        body = dict(job_id=self.key, batch=True)
        if earlier:
            body['connectivity'] = True
        result = self.client.post(HISTORY, json=body)
        self.assertEqual(result.status_code, 200, result.text)
        for text in ('PRIVATE', '.invalid', '://', 'job-', '192.0.2.', 'preview_token'):
            self.assertNotIn(text, result.text)
        return result.json()['https_comparisons']

    def consent(self):
        response = self.post(self.preview)
        self.assertEqual(response.status_code, 200, response.text)
        preview = response.json()
        self.assertEqual(preview['service'], self.selection['service'])
        self.assertNotIn('limit_bytes', preview)
        return dict(self.selection, action='run_recovery', owner=True, confirm=True,
                    confirm_recovery=True, preview_token=preview['preview_token'])

    def test_strict_approval_offline_preview_and_single_use_on_first_service(self):
        self.prepare(first=True)
        self.desktop()
        initial = list(self.conn.iterdump())
        self.assertNotIn('recovery_ms', self.services(False)[0])
        one, two = self.services()
        self.assertEqual(one['review']['event'], 'paths_recovered')
        self.assertTrue(0 < one['recovery_ms'] <= 60000)
        self.assertNotIn('recovery_ms', two)
        self.assertEqual(self.post(dict(self.preview, action='preview')).json()['code'], 'control_first')
        self.assertEqual(self.post(dict(self.preview, service=2)).json()['code'], 'control_recovery')
        for change in (dict(url='PRIVATE'), dict(service=True), dict(confirm_recovery=True), dict(limit_bytes=32)):
            self.assertEqual(self.post(dict(self.preview, **change)).status_code, 400)
        for key in ('service', 'item'):
            self.assertEqual(self.post({k:v for k,v in self.preview.items() if k != key}).status_code, 400)
        approve = self.consent()
        for field in ('owner', 'confirm', 'confirm_recovery', 'service', 'preview_token'):
            self.assertEqual(self.post({k:v for k,v in approve.items() if k != field}).status_code, 400)
        for change in (dict(owner=False), dict(confirm=1), dict(confirm_recovery=False),
                       dict(confirm_recovery=1), dict(confirm_body=True), dict(action='run_body')):
            self.assertEqual(self.post(dict(approve, **change)).status_code, 400)
        plain = dict(approve, action='run')
        del plain['confirm_recovery']
        self.assertEqual(self.post(plain).json()['code'], 'control_preview')
        self.assertEqual(self.post(approve).json()['code'], 'control_preview')
        self.assertEqual(self.post(dict(self.consent(), item=2)).json()['code'], 'control_changed')
        approve = self.consent()
        self.assertEqual(initial, list(self.conn.iterdump()))
        self.dns.assert_not_called()
        with patch('proxy_workbench.proxies.health.direct.count_response') as count:
            self.assertEqual(self.post(approve).json(), dict(saved=True, service=1, status=200))
            count.assert_not_called()
        self.assertEqual(self.post(approve).json()['code'], 'control_preview')
        self.assertEqual(self.post(self.preview).json()['code'], 'control_exists')
        self.get.assert_awaited_once()
        one = self.services()[0]
        self.assertEqual(one['review']['event'], 'recovery')
        self.assertNotIn('recovery_ms', one)

    def test_slot_already_taken_is_not_offered(self):
        self.prepare(direct=200)
        self.desktop()
        second = self.services()[1]
        self.assertEqual(second['review']['event'], 'paths_recovered')
        self.assertNotIn('recovery_ms', second)
        self.assertEqual(self.post(self.preview).json()['code'], 'control_exists')
        self.dns.assert_not_called()

    def test_expired_or_superseded_measurements_cannot_be_used(self):
        self.prepare()
        self.desktop()
        approve = self.consent()
        with patch('time.time', return_value=self.at):
            self.assertNotIn('recovery_ms', self.services()[1])
            self.assertEqual(self.post(approve).json()['code'], 'control_preview')
            self.assertEqual(self.post(self.preview).json()['code'], 'control_expired')
        approve = self.consent()
        self.at -= 88
        self.job([200] * 3, None)
        self.assertNotIn('recovery_ms', self.services()[1])
        self.assertEqual(self.post(approve).json()['code'], 'control_recovery')
        self.dns.assert_not_called()
        self.get.assert_not_called()

    def test_revalidate_evidence_after_device_checks(self):
        self.prepare()
        self.desktop()
        approve = self.consent()

        def invalidate(*_):
            with self.server.app.collection_write() as conn, conn:
                conn.execute('DELETE FROM checkpoint WHERE job_id=? AND name=?',
                             (self.previous, history._CONTROL))
            return dict(ok=True)

        self.tcp.side_effect = invalidate
        self.assertEqual(self.post(approve).json()['code'], 'control_recovery')
        self.assertEqual(self.post(approve).json()['code'], 'control_preview')
        self.get.assert_not_called()

    def test_changed_service_or_missing_shared_failure_before_dns(self):
        self.prepare()
        self.desktop()
        approve = self.consent()
        self.assertEqual(self.post(dict(approve, service=1)).json()['code'], 'control_recovery')
        self.assertEqual(self.post(approve).json()['code'], 'control_preview')
        with self.conn:
            self.conn.execute('DELETE FROM checkpoint WHERE job_id=? AND name=?',
                              (self.previous, history._CONTROL))
        self.assertNotIn('recovery_ms', self.services()[1])
        self.assertEqual(self.post(self.preview).json()['code'], 'control_recovery')
        self.dns.assert_not_called()
        self.get.assert_not_called()

    def test_evidence_changed_during_get_prevents_saving(self):
        self.prepare()
        self.desktop()

        def invalidate(request):
            with self.server.app.collection_write() as conn, conn:
                conn.execute('DELETE FROM checkpoint WHERE job_id=? AND name=?',
                             (self.previous, history._CONTROL))
            return httpx.Response(200)

        self.get.side_effect = invalidate
        approve = self.consent()
        self.assertEqual(self.post(approve).json()['code'], 'control_unsaved')
        self.assertEqual(self.post(approve).json()['code'], 'control_preview')
        self.get.assert_awaited_once()
        self.assertFalse(self.conn.execute('SELECT 1 FROM checkpoint WHERE job_id=? AND name=?',
                                           (self.key, history._CONTROL)).fetchone())

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_browser_recovery_without_failed_rows(self):
        from playwright.sync_api import expect

        self.prepare()
        page = chrome(self, 'results')
        calls = []
        page.on('request', lambda req: calls.append(req.post_data_json) if req.url.endswith(PATH) else None)
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-job').click()
        detail = page.locator('#local-attempt-detail')
        detail.get_by_role('button', name='Compare connectivity across saved jobs').click()
        one = detail.locator('[data-proxy-service="1"]')
        two = detail.locator('[data-proxy-service="2"]')
        expect(two).to_contain_text('90 s after a shared HTTP 500')
        expect(two).to_contain_text('Direct recovery is unconfirmed')
        expect(one.locator('button')).to_have_count(0)
        expect(detail).not_to_contain_text('.invalid')
        self.assertEqual(calls, [])
        preview = two.get_by_role('button', name='Preview a direct recovery check')
        preview.click()
        expect(two.get_by_text('https://two.invalid/', exact=True)).to_be_visible()
        expect(two).to_contain_text('direct IP')
        expect(two).not_to_contain_text('body check')
        run = two.get_by_role('button', name='Check recovery directly once')
        check = two.get_by_role('checkbox')
        expect(run).to_be_disabled()
        check.first.check()
        expect(run).to_be_disabled()
        check.last.check()
        expect(run).to_be_enabled()
        preview.click()
        expect(check.first).not_to_be_checked()
        expect(check.last).not_to_be_checked()
        self.dns.assert_not_called()
        check.last.check()
        expect(run).to_be_disabled()
        check.first.check()
        self.get.assert_not_called()
        run.click()
        expect(detail).to_contain_text('Service 2 · HTTP 200 · Direct result saved')
        expect(two.locator('[data-service-event="recovery"]')).to_contain_text('Recovery confirmed')
        expect(preview).to_have_count(0)
        for marker in ('workspace.', '.invalid', 'PRIVATE', 'job-', '192.0.2.'):
            expect(detail).not_to_contain_text(marker)
        self.assertEqual([call['action'] for call in calls], ['preview_recovery'] * 2 + ['run_recovery'])
        self.get.assert_awaited_once()
        request, = self.get.await_args.args
        self.assertEqual((request.method, request.headers['host']), ('GET', 'two.invalid'))

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_browser_failed_direct_check_stays_unconfirmed_in_russian(self):
        from playwright.sync_api import expect

        self.prepare(first=True)
        self.get.return_value = httpx.Response(503)
        page = chrome(self, 'results')
        page.locator('#lang-toggle').click()
        page.locator('#lang-menu [data-code=ru]').click()
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-job').click()
        detail = page.locator('#local-attempt-detail')
        detail.get_by_role('button', name='Сравнить подключение в сохранённых заданиях').click()
        one = detail.locator('[data-proxy-service="1"]')
        one.get_by_role('button', name='Посмотреть условия проверки восстановления').click()
        expect(one).to_contain_text('прямой IP')
        expect(one).to_contain_text('https://one.invalid/')
        self.dns.assert_not_called()
        one.get_by_role('checkbox').first.check()
        one.get_by_role('checkbox').last.check()
        one.get_by_role('button', name='Проверить восстановление напрямую один раз').click()
        expect(detail).to_contain_text('Сервис 1 · HTTP 503')
        expect(one.locator('[data-service-review="direct_only"]')).to_contain_text('только прямая проверка')
        expect(one.locator('button')).to_have_count(0)
        expect(detail).not_to_contain_text('Восстановление подтверждено')
        expect(detail).not_to_contain_text('workspace.')
        self.get.assert_awaited_once()
