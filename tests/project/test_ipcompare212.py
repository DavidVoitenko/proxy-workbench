"""Saved IPv4/IPv6 proxy comparisons in the Desktop job report."""
import os
import unittest

from tests.proxies.checks import test_batch_desktop185 as desktop
from tests.proxies.jobs import test_health210 as checks


class DesktopFamilies(unittest.TestCase):
    setUp = checks.EndpointFamilies.setUp
    job = checks.EndpointFamilies.job

    def test_selected_job_and_only_matching_prior_hosts(self):
        self.key = self.job(checks._V4)
        same = self.job(())
        self.job(checks._V6)
        changed = self.job((), checks._V4 + (checks._V6[0], 'http://[2001:db8::3]:8080'))
        missing = self.job(checks._V4, direct=False)
        desktop.BatchDesktop.desktop(self)
        before = list(self.conn.iterdump())

        def report(key, **extra):
            response = self.http.post(desktop.PATH, json=dict(job_id=key, batch=True, **extra))
            self.assertEqual(response.status_code, 200)
            for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', '2001:db8', 'job-'):
                self.assertNotIn(marker, response.text)
            return response.json()

        first = report(self.key)
        self.assertNotIn('connectivity', first)
        self.assertEqual(first['diagnosis']['finding'], 'unknown')
        family = first['endpoint_families']
        self.assertEqual((family['finding'], family['failed_family'], family['passed_family']),
                         ('asymmetry', 4, 6))
        self.assertNotIn('endpoint_families', report(same))
        recovered = report(same, connectivity=True)
        self.assertEqual(recovered['endpoint_families']['recovered_family'], 4)
        self.assertEqual(recovered['connectivity']['recoveries'], 0)
        self.assertNotIn('endpoint_families', report(changed, connectivity=True))
        self.assertNotIn('endpoint_families', report(missing))
        self.assertEqual(before, list(self.conn.iterdump()))

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_results_show_split_and_recovery_even_with_no_failed_rows(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        first = self.job(checks._V6)
        recovered = self.job(())
        self.job(checks._V4)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        jobs = dialog.locator('select').first
        compare = dialog.locator('#compare-local-job')
        detail = dialog.locator('#local-attempt-detail')
        split = detail.locator('[data-endpoint-families="asymmetry"]')
        compare.click()
        expect(split).to_contain_text('Every TCP connection to an IPv4 proxy failed')
        expect(split).to_contain_text('All services passed through every IPv6 proxy')
        expect(split).to_contain_text('IPv4 × 2 · IPv6 × 2')
        expect(detail).to_contain_text('These saved checks have expired')
        jobs.select_option(recovered)
        compare.click()
        expect(detail.locator('[data-diagnosis="passed"]')).to_be_visible()
        expect(detail.locator('[data-endpoint-families]')).to_have_count(0)
        detail.get_by_role('button', name='Compare connectivity across saved jobs').click()
        back = detail.locator('[data-endpoint-families="recovery"]')
        expect(back).to_contain_text('The same IPv6 proxies that failed in the previous check connected again')
        expect(back).to_contain_text('The direct check of the first service passed')
        page.keyboard.press('Escape')
        page.locator('#lang-toggle').click()
        page.locator('#lang-menu [data-code=ru]').click()
        expect(page.locator('html')).to_have_attribute('lang', 'ru')
        page.locator('#open-local-failures').click()
        jobs.select_option(first)
        compare.click()
        expect(split).to_contain_text('Ни с одним прокси IPv6 не удалось установить TCP-соединение')
        expect(split).to_contain_text('Через каждый прокси IPv4 все сервисы прошли проверку')
        expect(split).to_contain_text('Проверьте журналы подключений к прокси IPv6')
        for marker in ('workspace.', '192.0.2.', '2001:db8', 'PRIVATE', 'job-'):
            self.assertNotIn(marker, detail.inner_text())
