"""A direct check of service one does not prove a service two outage."""
import os
import unittest

from tests.project import test_gatewayoutage208 as samples


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class ObservedResponse(unittest.TestCase):
    setUp = samples.GatewayHistory.setUp
    seed = samples.GatewayHistory.seed
    journal = samples.GatewayHistory.journal
    fill = samples.GatewayHistory.fill
    direct = samples.GatewayHistory.direct

    def test_desktop_reports_second_target_without_claiming_an_outage(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.journal()
        self.direct(200, 10)
        self.fill([samples._SECOND] * 3)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        area = page.locator('#local-failures-dialog')
        area.locator('select').first.select_option(self.key)
        area.locator('#compare-local-job').click()
        label = area.locator('[data-diagnosis="gateway_response"]')
        expect(label).to_contain_text('Service 2')
        expect(label).to_contain_text('HTTP 504')
        expect(label).to_contain_text('The cause is unknown')
