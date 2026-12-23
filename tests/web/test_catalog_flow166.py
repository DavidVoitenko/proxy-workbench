"""Catalog actions through the regular Desktop interface, with no external requests."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from tests.proxies.checks import test_personal_browser as browser


class WorkerStartup(unittest.TestCase):
    def test_same_id_cannot_restart_a_completed_download(self):
        from proxy_workbench.web import app as gui
        from proxy_workbench.proxies.checks import engine as proxytool
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app = gui.App(home)
        self.addCleanup(app.close)
        request = {'request_id':'a'*32}
        with patch.object(proxytool, 'fetch_catalog', return_value={'state':'not_modified'}) as fetch, \
                patch.object(gui.threading.Thread, 'start', lambda thread: thread.run()):
            first = app.refresh_catalog(request)
            self.assertTrue(first['not_modified'])
            self.assertEqual(app.refresh_catalog(request), first)
            self.assertEqual(fetch.await_count, 1)
            with self.assertRaises(ValueError):
                app.refresh_catalog({'request_id':'invalid'})
            app.refresh_catalog({'request_id':'b'*32})
            self.assertEqual(fetch.await_count, 2)

    def test_refused_worker_is_not_reported_as_running(self):
        from proxy_workbench.web import app as gui
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        app = gui.App(home)
        self.addCleanup(app.close)
        with patch.object(gui.threading.Thread, 'start', side_effect=RuntimeError('test failure')) as start:
            for _ in range(2):
                failed = app.refresh_catalog()
                self.assertEqual(failed, app.catalog_update_status())
                self.assertFalse(failed['running'])
                self.assertEqual(failed['error'], 'RuntimeError')
            self.assertEqual(start.call_count, 2)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class CatalogActions(unittest.TestCase):
    def setUp(self):
        browser.PersonalBrowser.setUp(self)

    def test_select_individual_services_compare_cost_and_load_a_named_set(self):
        from playwright.sync_api import expect

        page = self.page
        looked_up = []
        page.on('request', lambda request: looked_up.append(request.url) if '/api/service-catalog/set?' in request.url else None)
        page.locator('button.nav[data-tab=scan]').click()
        page.locator('#svc-toggle').click()
        page.locator('[data-svc-details="google-204"]').click()
        panel = page.locator('#svc-detail')
        expect(panel.locator('.svc-detail-preset')).to_have_count(1)
        expect(panel).to_contain_text('HTTP 204')
        expect(panel.locator('code').first).to_contain_text('https://')
        control = page.locator('[data-svc-check="google-204"]')
        expect(control).not_to_be_checked()
        control.check()
        estimate = page.locator('#svc-selected-cost')
        expect(estimate).to_contain_text('Requests per pass 1')
        page.locator('#svc-q').fill('telegram')
        expect(control).to_have_count(0)
        expect(panel).to_be_hidden()
        page.locator('[data-svc-check="telegram-home"]').check()
        expect(estimate).to_contain_text('Requests per pass 2')
        page.locator('[data-svc-details="telegram-home"]').click()
        expect(panel).to_contain_text('https://telegram.org/')
        page.evaluate("setLang('ru')")
        expect(estimate).to_contain_text('Запросов за проход 2')
        expect(panel).to_contain_text('Не доказывает')
        self.assertEqual(looked_up, [])
        panel.locator('[data-svc-close]').click()
        page.locator('[data-svc-set-details="basic"]').click()
        expect(panel.locator('.catalog-detail-grid')).to_be_visible()
        self.assertEqual([url.split('?', 1)[1] for url in looked_up], ['set=basic'])
        page.locator('#svc-clear').click()
        expect(estimate).to_have_text('')

    def test_finished_refresh_keeps_the_correct_message(self):
        from playwright.sync_api import expect

        page = self.page
        statuses = iter([dict(running=True, stage='downloading'),
                         dict(running=False, not_modified=True),
                         dict(running=False, revision='7', added=['a', 'b', 'c'], changed=['d'], retired=[]),
                         dict(running=False, error='Unavailable', code='source_unavailable')])
        page.route('**/api/sources/refresh', lambda route: route.fulfill(json={'running':True}))
        page.route('**/api/sources/update-status', lambda route: route.fulfill(json=next(statuses)))
        for text in ('The published catalog did not change.', '3 new, 1 changed', 'The catalog was not updated'):
            refresh = page.locator('#catalog-refresh')
            refresh.click()
            note = page.locator('#catalog-update-note')
            expect(note).to_contain_text(text)
            expect(refresh).to_be_enabled()
            expect(note).to_contain_text(text)

    def test_reload_recovers_only_the_local_status_after_a_failed_read(self):
        from playwright.sync_api import expect

        page = self.page
        starts = []
        reads = []
        finished = False

        def begin(route):
            starts.append(route.request.method)
            route.fulfill(json={'running':True})

        def progress(route):
            reads.append(route.request.method)
            if len(reads) == 1:
                return route.abort()
            return route.fulfill(json=dict(running=not finished, stage='downloading', not_modified=finished))

        page.route('**/api/sources/refresh', begin)
        page.route('**/api/sources/update-status', progress)
        page.locator('#catalog-refresh').click()
        expect(page.locator('#catalog-update-note')).to_contain_text('Downloading')
        expect(page.locator('#catalog-refresh')).to_be_disabled()
        page.locator('button.nav[data-tab=scan]').click()
        finished = True
        page.reload()
        page.locator('button.nav[data-tab=sources]').click()
        expect(page.locator('#catalog-update-note')).to_contain_text('The published catalog did not change.')
        expect(page.locator('#catalog-refresh')).to_be_enabled()
        self.assertEqual(starts, ['POST'])
        self.assertGreaterEqual(len(reads), 3)
        self.assertEqual(set(reads), {'GET'})

    def test_lost_start_reply_reads_the_same_job_without_reposting(self):
        from playwright.sync_api import expect

        page = self.page
        jobs = []

        def lost_reply(route):
            jobs.append(route.request.post_data_json['request_id'])
            route.abort()

        page.route('**/api/sources/refresh', lost_reply)
        page.route('**/api/sources/update-status', lambda route: route.fulfill(json=dict(
            request_id=jobs[0], running=False, stage='done', not_modified=True)))
        page.locator('#catalog-refresh').click()
        expect(page.locator('#catalog-update-note')).to_contain_text('The published catalog did not change.')
        expect(page.locator('#catalog-refresh')).to_be_enabled()
        self.assertRegex(jobs[0], r'^[0-9a-f]{32}$')
        self.assertEqual(len(jobs), 1)
