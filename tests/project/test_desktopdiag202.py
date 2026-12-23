"""Saved direct-check intervals in Desktop over the real local queue and control journal."""
import os
import unittest

from tests.proxies.health import test_controls201 as saved
from tests.desktop.updates.test_inspection_browser import chrome


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class DesktopIntervals(unittest.TestCase):
    setUp = saved.Controls.setUp
    seed = saved.Controls.seed
    journal = saved.Controls.journal
    insert = saved.Controls.insert
    fill = saved.Controls.fill
    direct = saved.Controls.direct
    series = saved.Controls.series
    queue = saved.Controls.queue

    def open(self, ru=False):
        page = chrome(self, 'results')
        requests = []
        page.on('request', lambda req: requests.append(req.url) if '/api/results/' in req.url else None)
        if ru:
            page.locator('#lang-toggle').click()
            page.locator('#lang-menu [data-code=ru]').click()
        page.locator('#open-local-failures').click()
        self.dialog = page.locator('#local-failures-dialog')
        self.jobs = self.dialog.locator('select').first
        self.detail = self.dialog.locator('#local-attempt-detail')
        self.compare = self.dialog.locator('#compare-local-job')
        self.addCleanup(lambda: self.assertFalse(any('/direct-control' in url for url in requests)))

    def prior(self, key):
        self.jobs.select_option(key)
        self.compare.click()
        self.detail.get_by_role('button', name='Compare connectivity across saved jobs').click()
        return self.detail.locator('[data-control-history]')

    def test_live_control_and_russian_scope(self):
        from playwright.sync_api import expect

        saved.Controls.live(self)
        saved.Controls.control(self, 120)
        saved.Controls.finish(self)
        self.open(ru=True)
        self.compare.click()
        expect(self.detail.locator('[data-diagnosis="unknown"]')).to_contain_text('Причина неизвестна')
        scope = self.detail.locator('[data-control-window="target"]')
        expect(scope).to_contain_text('В интервале строк — 3 из 5. До интервала — 1, после — 1.')
        expect(scope).to_contain_text('+115 с')
        expect(scope).to_contain_text('HTTP 503')
        expect(self.detail.locator('[data-recovery]')).to_have_count(0)
        for marker in ('workspace.', 'PRIVATE', '192.0.2.', '.invalid', 'job-'):
            self.assertNotIn(marker, self.detail.inner_text())

    def test_partial_loss_repeated_then_recovered_with_complete_selected_job(self):
        from playwright.sync_api import expect

        self.series()
        self.queue([10, 65, 110, 125, 160], [saved._OK]*2 + [saved._DOWN]*3, at=170)
        loss = self.queue([205, 206, 207, 325, 360], [saved._DOWN]*3 + [saved._OK]*2, at=210)
        restored = self.queue([410, 411, 412, 413, 414], [saved._OK]*5, at=415, status=200)
        self.open()
        history = self.prior(loss)
        expect(history).to_contain_text('Check the device and network first')
        expect(history).to_contain_text('Partial coverage in jobs 1, 2')
        expect(history).to_contain_text('Failure repeated')
        expect(history).to_contain_text('Connection losses · 1 · Recoveries · 0')
        expect(self.detail.locator('[data-diagnosis="unknown"]')).to_be_visible()
        expect(self.detail.locator('[data-control-window]')).to_contain_text('0 before, 2 after')
        expect(self.detail.locator('[data-control-window]')).to_contain_text('Two independent direct checks')
        history = self.prior(restored)
        expect(history).to_contain_text('Connectivity returned after 300 s')
        expect(history).to_contain_text('Connection losses · 1 · Recoveries · 1')
        expect(history).to_contain_text('Successful check 300 s after the first failure')
        expect(self.detail.locator('[data-control-window]')).to_have_count(0)
        expect(self.detail.locator('[data-diagnosis="passed"]')).not_to_contain_text('Connectivity returned')

    def test_gap_and_overlap_do_not_confirm_a_connection_loss(self):
        from playwright.sync_api import expect

        self.series()
        self.queue([5, 10, 100, 101, 102], [saved._DOWN]*5, at=110)
        gap = self.queue([125, 200, 201, 202, 350], [saved._OK]+[saved._DOWN]*4, at=210)
        self.queue([360, 361, 362, 380, 381], [saved._DOWN]*3+[saved._OK]*2, at=365)
        overlap = self.queue([390, 391, 392, 520, 530], [saved._DOWN]*5, at=400)
        self.open()
        history = self.prior(gap)
        expect(history).to_contain_text('Rows outside coverage separate these intervals')
        expect(history).to_contain_text('Connection losses · 0')
        history = self.prior(overlap)
        expect(history).to_contain_text('This interval overlaps rows without a matching direct check')
        expect(history).to_contain_text('Connection losses · 0')
        self.assertNotIn('workspace.', self.detail.inner_text())

    def test_return_to_same_comparison_after_inspecting_original_row(self):
        from playwright.sync_api import expect

        self.series()
        self.queue([10, 11, 12, 13, 14], [saved._OK]*5, at=15, status=200)
        key = self.queue([350, 205, 206, 80, 207], [saved._OK]*4+[saved._DOWN], at=210, status=200)
        self.open()
        filtered = self.dialog.locator('[data-reason="blocked"]')
        filtered.click()
        self.compare.click()
        self.detail.get_by_role('button', name='Compare connectivity across saved jobs').click()
        history = self.detail.locator('[data-control-history="path"]')
        history.locator('summary').click()
        path = self.detail.locator('[data-control-window="path"] [data-recovery="5"]')
        path.click()
        expect(self.detail).to_contain_text('Row 5 · Saved checks on this path')
        expect(self.detail).to_contain_text('Comparable observations')
        self.detail.get_by_role('button', name='Back to comparison').click()
        expect(path).to_be_focused()
        expect(history.locator('details[open]')).to_have_count(0)
        expect(filtered).to_have_attribute('aria-pressed', 'true')
        expect(self.jobs).to_have_value(key)
        self.dialog.locator('[data-reason="http_5xx"]').click()
        expect(self.detail).to_be_empty()
