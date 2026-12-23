"""Read-only period diagnosis via the Results dialog and owner HTTP route."""
import os
import unittest

from tests.proxies.checks import test_batch_desktop185 as desktop
from tests.native import test_diagnose233 as services
from tests.proxies.jobs import test_health210 as native, test_outages200 as jobs
from tests.base.storage import test_target_health_peers as peers
from tests.desktop.updates.test_inspection_browser import chrome


def _review(*keys, service=1):
    return dict(job_id=keys[0], batch=True, period='review', jobs=list(keys), service=service)


def _browser(case):
    page = chrome(case, 'results')
    requests = []
    page.on('request', lambda r: requests.append(r.url) if '/api/results/direct-control' in r.url else None)
    case.addCleanup(case.assertEqual, requests, [])
    page.locator('#open-local-failures').click()
    page.locator('#compare-local-period').click()
    return page, page.locator('#local-attempt-detail')


class PeriodDiagnosis(unittest.TestCase):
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
    desktop = desktop.BatchDesktop.desktop

    def post(self, payload, expected=200):
        before = list(self.conn.iterdump())
        response = self.http.post(desktop.PATH, json=payload)
        self.assertEqual(response.status_code, expected, response.text)
        self.assertEqual(response.headers['cache-control'], 'no-store')
        for marker in ('PRIVATE', '.invalid', '://', '192.0.2.', 'job-', str(peers.batch._START),
                       self.config['request_profile_digest'], 'preview_token', 'recovery_ms',
                       *(row['endpoint_id'] for row in self.records)):
            self.assertNotIn(marker, response.text)
        self.assertEqual(before, list(self.conn.iterdump()))
        return response.json()

    def test_select_whole_period_and_no_cherry_picking_across_gaps(self):
        self.series()
        start = self.add(0, peers._PATH, 200)
        gap = self.add(70, peers._PATH, 200, delay=None)
        before = self.add(100, peers._PATH, 200)
        end = self.add(200, peers._PATH, 200, reverse=True)
        self.add(300, peers._OK, 200)
        self.desktop()
        full = self.post(_review(end, before, gap, start))['service_review']
        self.assertEqual(full, self.batch(end)['service_review'])
        self.assertNotIn('event', full)
        self.assertNotIn('sequence', full)
        short = self.post(_review(end, before))['service_review']
        self.assertEqual((short['sequence']['finding'], short['failed_item']), ('repeated_path', 3))
        self.assertEqual(short['windows'][0]['start_offset_s'], 0)
        self.post(_review(end, before, start), 409)
        self.post(_review(end, start, gap, before), 409)
        self.post(_review(start, end), 409)

    def test_period_selection_is_strict_and_pinned_to_current_profile(self):
        self.series()
        start = self.add(0, peers._PATH, 200)
        other = self.add(80, peers._PATH, 200)
        end = self.add(100, peers._PATH, 200)
        with self.conn:
            self.conn.execute('UPDATE job SET profile_revision=2 WHERE id=?', (other,))
        self.desktop()
        keys = [job['job_id'] for job in self.http.post(desktop.PATH, json={}).json()['jobs']]
        request = dict(job_id=end, batch=True, jobs=keys, period='choices')
        self.assertEqual(self.post(request), dict(positions=[0, 2], services=3))
        self.post(dict(request, jobs=keys[:-1]), 409)
        self.post(dict(request, service=1), 400)
        self.post(_review(end, other), 409)
        body = _review(end, start)
        self.assertEqual(self.http.post(desktop.PATH, json=body,
                                        headers={'X-Workbench-Token':'wrong'}).status_code, 403)
        for extra in (dict(period=True), dict(batch=1), dict(job_id=start), dict(jobs=[end]),
                      dict(jobs=[end, end]), dict(jobs=[end, 'PRIVATE']), dict(jobs=10), dict(service=True),
                      dict(service=4), dict(service=0), dict(connectivity=True), dict(url='PRIVATE')):
            self.post(dict(body, **extra), 400)
        self.assertEqual(self.post(body)['service_review']['sequence']['finding'], 'repeated_path')
        with self.conn:
            self.conn.execute("UPDATE job SET state='running' WHERE id=?", (start,))
        self.post(body, 409)

    def test_controls_counts_recovery_and_unavailable_queue(self):
        self.series()
        a = self.add(0, peers._NETWORK, 'offline')
        b = self.add(100, peers._NETWORK, 'offline')
        c = self.add(200, peers._OK, 200)
        d = self.add(300, peers._SERVICE, 503)
        self.desktop()
        result = self.post(_review(d, c, b, a))['service_review']
        self.assertEqual([win['finding'] for win in result['windows']],
                         ['internet_connection','internet_connection','passed','target'])
        self.assertEqual(result['windows'][2]['event'], 'recovery')
        self.assertEqual(result['status'], 503)
        with self.conn:
            self.conn.execute('UPDATE job_item SET observation_id=NULL WHERE job_id=?', (b,))
        clipped = self.post(_review(d, c, b, a))['service_review']
        self.assertEqual((clipped['stopped_at'], len(clipped['windows'])), ('untimed_items', 2))
        self.assertNotIn('event', clipped['windows'][0])
        missing = self.post(_review(b, a))
        self.assertEqual((missing['service_review']['windows'], missing['service_windows']), ([], []))

    @unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
    def test_original_rows_repeat_recovery_change_range_and_close(self):
        from playwright.sync_api import expect

        self.series()
        first = self.add(0, peers._PATH, 200)
        second = self.add(100, peers._PATH, 200, reverse=True)
        self.add(200, peers._OK, 200)
        page, detail = _browser(self)
        run = detail.get_by_role('button', name='Compare saved data')
        run.click()
        report = detail.locator('[data-period-service="1"]')
        expect(report).to_contain_text('The same proxy path failed in 2 jobs.')
        expect(report.locator('[data-sequence="repeated_path"]')).to_contain_text('Job 2 · Row 3')
        expect(report.locator('[data-period-event="recovery"]')).to_contain_text('100 s after the previous window')
        report.get_by_text('Check job', exact=True).first.click()
        expect(report).to_contain_text('DNS ✓ · TCP ✓ · HTTP 200')
        for marker in ('PRIVATE', '192.0.2.', '.invalid', 'workspace.', 'job-'):
            self.assertNotIn(marker, report.inner_text())
        page.locator('#period-first-job').select_option(second)
        expect(report).to_have_count(0)
        run.click()
        expect(report).to_contain_text('Job 1 · Row 3')
        expect(report.locator('[data-sequence]')).to_have_count(0)
        page.locator('#local-failures-dialog select').first.select_option(second)
        expect(detail).to_be_empty()
        page.locator('#compare-local-period').click()
        run.click()
        expect(report).to_contain_text('Review the saved history')
        detail.get_by_role('button', name='Close', exact=True).click()
        expect(page.locator('#compare-local-period')).to_be_focused()
        page.locator('#local-failures-dialog select').first.select_option(first)
        page.locator('#compare-local-period').click()
        expect(detail).to_contain_text('No earlier job with the same profile revision')


class ChangedPeers(unittest.TestCase):
    setUp = native.EndpointFamilies.setUp
    job = native.EndpointFamilies.job
    desktop = desktop.BatchDesktop.desktop

    def test_changed_proxy_set_prevents_recovery(self):
        broken = native._V4[:1]
        different = native._BOTH[:-1] + ('http://[2001:db8::3]:8080',)
        start = self.job(broken)
        middle = self.job(broken, different)
        self.key = self.job((), different)
        self.desktop()
        report = self.http.post(desktop.PATH, json=_review(self.key, middle, start)).json()['service_review']
        self.assertEqual((report['event'], report['reason']), ('unconfirmed', 'paths_not_comparable'))
        self.assertEqual(report['windows'][1]['sequence']['finding'], 'paths_not_comparable')


@unittest.skipUnless(os.getenv('PROXY_WORKBENCH_TEST_CHROME') == '1', 'optional Chrome check')
class SelectedService(unittest.TestCase):
    setUp = services.ServiceReview.setUp
    job = services.ServiceReview.job
    second = services.ServiceReview.second
    args = services.ServiceReview.args
    cli = services.ServiceReview.cli

    def test_service_two_proxy_errors_without_its_own_control_stay_unconfirmed(self):
        from playwright.sync_api import expect

        self.job([200] * 3, 200)
        self.job([200] * 3, 200, sibling=500)
        page = chrome(self, 'results')
        page.locator('#sidebar-lang-toggle').click()
        page.locator('#lang-menu [data-code=ru]').click()
        expect(page.locator('html')).to_have_attribute('lang', 'ru')
        page.locator('#open-local-failures').click()
        page.locator('#compare-local-period').click()
        page.locator('#period-service').select_option('2')
        page.get_by_role('button', name='Сопоставить сохранённые данные').click()
        result = page.locator('[data-period-service="2"]')
        expect(result).to_contain_text('Для этого сервиса нет прямой проверки')
        expect(result).to_contain_text('HTTP 500')
        expect(result.locator('[data-period-finding="shared"], [data-period-event="recovery"]')).to_have_count(0)
        self.assertNotIn('workspace.', result.inner_text())
        self.get.assert_not_called()

    def test_second_service_direct_control_is_not_shared(self):
        from playwright.sync_api import expect

        self.second()
        self.job([200] * 3, 200)
        for mock in (self.dns, self.tcp, self.get):
            mock.reset_mock()
        page, detail = _browser(self)
        page.locator('#period-service').select_option('2')
        detail.get_by_role('button', name='Compare saved data').click()
        result = detail.locator('[data-period-service="2"]')
        expect(result).to_contain_text('Direct comparison for service 2')
        expect(result).to_contain_text('90 s after a shared HTTP 500 error')
        expect(result).to_contain_text('Direct recovery is unconfirmed')
        expect(result.locator('[data-period-finding="shared"]')).to_contain_text('HTTP 500')
        expect(result.locator('button')).to_have_count(0)
        page.locator('#period-service').select_option('1')
        expect(result).to_have_count(0)
        detail.get_by_role('button', name='Compare saved data').click()
        expect(detail.locator('[data-period-service="1"]')).not_to_contain_text('shared HTTP 500')
        for mock in (self.dns, self.tcp, self.get):
            mock.assert_not_called()
