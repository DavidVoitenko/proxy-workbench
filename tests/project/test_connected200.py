"""Desktop integration for comparing saved connectivity and paired HTTPS observations."""
import os
import unittest

from tests.proxies.jobs import test_outages200 as jobs
from tests.proxies.own import test_pairdesk198 as pairs
from tests.base.storage import test_target_health_peers as peers
from tests.proxies.checks import test_batch_desktop185 as batch


class SavedJobs(unittest.TestCase):
    setUp = jobs.Outages.setUp
    cli = jobs.Outages.cli
    seed = jobs.Outages.seed
    journal = jobs.Outages.journal
    series = jobs.Outages.series
    add = jobs.Outages.add
    insert = jobs.Outages.insert
    fill = jobs.Outages.fill
    direct = jobs.Outages.direct
    batch = jobs.Outages.batch

    def history(self):
        self.series()
        self.add(0, peers._NETWORK, 'offline')
        self.loss = self.add(100, peers._NETWORK, 'offline')
        self.restored = self.add(200, peers._OK, 200)

    def test_strict_scope_and_same_result_as_cli(self):
        self.history()
        batch.BatchDesktop.desktop(self)
        for key in (self.loss, self.restored):
            body = dict(job_id=key, batch=True, connectivity=True)
            response = self.http.post(batch.PATH, json=body)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), self.batch(key))
            self.assertNotIn('job-', response.text)
        for v in (0, 1, None, False, 'yes', ['yes']):
            self.assertEqual(self.http.post(batch.PATH, json=dict(body, connectivity=v)).status_code, 400)
        self.assertNotIn('connectivity', self.http.post(batch.PATH, json=self.body).json())

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
    def test_explicit_comparison_uses_no_later_measurements(self):
        from playwright.sync_api import expect
        from tests.desktop.updates.test_inspection_browser import chrome

        self.history()
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        area = page.locator('#local-failures-dialog')
        job = area.locator('select').first
        detail = area.locator('#local-attempt-detail')
        for key, finding, text in ((self.loss, 'internet_connection', 'Check the device and network first'),
                                   (self.restored, 'passed', 'Connectivity returned after 200 s')):
            job.select_option(key)
            area.locator('#compare-local-job').click()
            detail.get_by_role('button', name='Compare connectivity across saved jobs').click()
            expect(detail.locator('[data-diagnosis="' + finding + '"]')).to_contain_text(text)
            expect(detail).to_contain_text('Independent direct checks · ' + ('2' if key == self.loss else '3'))
            detail.get_by_role('button', name='Close', exact=True).click()


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class Family(unittest.TestCase):
    setUp = pairs.DesktopPair.setUp
    _serve = pairs.DesktopPair._serve
    access = pairs.DesktopPair.access

    def test_explicit_echo_selection_and_filter_in_history(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        v4, v6 = pairs.V4.encode(), pairs.V6.encode()
        server = self._serve([(200,v4), (200,v6), (200,v6), (200,v4)])
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        self.access(server.server_port, count=2)
        area = self.page.locator('#personal-proxies')

        def click(text):
            PersonalBrowser.button(area, text).click()

        click('My proxies')
        for index in ('1', '2'):
            area.get_by_label(index, exact=True).check()
        click('Check both families')
        for field, value in (('HTTPS URL',pairs.URL), ('IPv4',pairs.V4), ('IPv6',pairs.V6)):
            area.get_by_label(field, exact=True).fill(value)
        click('Preview both checks')
        area.get_by_role('checkbox', name='My HTTPS service returns the caller').check()
        expect(PersonalBrowser.button(area, 'Start both checks')).to_have_count(0)
        self.assertFalse(server.tunnels)
        click('Preview both checks')
        area.get_by_label('I control this domain').check()
        click('Start both checks')
        expect(area).to_contain_text('The exit and destination use different IP families.')
        for attempt in range(2):
            if attempt:
                click('Check both families')
                click('Paired check history')
            picker = area.get_by_role('combobox', name='Compare IPv4 and IPv6')
            picker.select_option('4-6')
            table = picker.locator('xpath=../following-sibling::div[.//tbody][1]//tbody')
            expect(table.locator('tr:visible')).to_have_count(1)
            expect(table.locator('tr:visible td').first).to_have_text('2')
            picker.select_option('')
            expect(table.locator('tr:visible')).to_have_count(2)
        self.assertEqual(len(server.tunnels), 4)
