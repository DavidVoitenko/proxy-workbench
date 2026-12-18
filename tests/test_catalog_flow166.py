"""Catalog actions through the regular Desktop interface, with no external requests."""
import os
import unittest

from tests import test_personal_browser as browser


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
                         dict(running=False, revision='7', added=3, changed=1, retired=0),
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
