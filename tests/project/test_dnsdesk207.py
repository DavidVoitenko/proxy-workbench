"""Saved DNS failures and age are visible in the ordinary Desktop job comparison."""
import os
import unittest

from tests.proxies.jobs import test_history207 as evidence


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class DesktopDNSHistory(unittest.TestCase):
    setUp = evidence.SavedDNS.setUp
    prepare = evidence.SavedDNS.prepare
    job = evidence.SavedDNS.job

    def test_compare_two_saved_jobs_without_requesting_a_new_probe(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.prepare()
        self.job(0)
        second = self.job(20, direct='DNS_TIMEOUT')
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        area = page.locator('#local-failures-dialog')
        area.locator('select').first.select_option(second)
        area.locator('#compare-local-job').click()
        detail = area.locator('#local-attempt-detail')
        detail.get_by_role('button', name='Compare connectivity across saved jobs').click()
        result = detail.locator('[data-diagnosis="dns_failure"]')
        expect(result).to_contain_text('The direct TCP check by IP succeeded')
        expect(result).to_contain_text('saved checks have expired')
        expect(detail).not_to_contain_text('workspace.batchHealth.')
        expect(detail).not_to_contain_text('PRIVATE')
