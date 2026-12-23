"""Opt-in desktop checks for the local failure and provider usage reports."""
from contextlib import closing
from datetime import datetime, timezone
import json
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.desktop.updates import version_notice
from tests.proxies.own import test_provider_usage as usage
from tests.proxies.health import test_service_result_acceptance as services
from tests.support.web_support import ServerFixture, datetime_input, unfold


def chrome(case, tab):
    from playwright.sync_api import sync_playwright
    case.enterContext(patch.object(version_notice.VersionNotice, 'start'))
    server = case.enterContext(closing(ServerFixture(case.home)))
    server.app.personal._factory = lambda: None
    server.app.personal.schedule.background = False
    url = f'http://127.0.0.1:{server.server.server_port}/'
    pw = case.enterContext(sync_playwright())
    browser = case.enterContext(closing(pw.chromium.launch(channel='chrome',headless=True,args=[
        '--disable-background-networking','--disable-sync','--disable-component-update',
        '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--no-proxy-server'])))
    context = case.enterContext(closing(browser.new_context(locale='en-US',timezone_id='Asia/Tokyo',
                                                           service_workers='block',accept_downloads=True)))
    context.route('**/*',lambda route: route.continue_() if route.request.url.startswith(url) else route.abort())
    page = context.new_page()
    page.set_default_timeout(20000)
    errors = []
    page.on('pageerror', lambda error: errors.append(type(error).__name__))
    case.addCleanup(case.assertEqual,errors,[])
    page.goto(url + '#' + tab)
    return page


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class FailureBrowser(unittest.TestCase):
    setUp = services.ServiceResults.setUp
    client = services.ServiceResults.client
    run_job = services.ServiceResults.run_job

    def test_closing_one_result_does_not_clear_a_reopened_measurement(self):
        from playwright.sync_api import expect
        self.run_job(services.ARTICLE, services.ARTICLE)
        page = chrome(self, 'results')
        page.locator('#results-view-tabs [data-view="all"]').click()
        rows = page.locator('#result-rows [data-details]')
        expect(rows).to_have_count(2)
        second = page.locator('#result-rows [data-proxy]').nth(1).get_attribute('data-proxy')
        rows.first.click()
        expect(page.locator('#attempt-report-open')).to_be_visible()
        # Select the next row after the native close and before the browser
        # delivers its queued close event. The previous row must not erase it.
        page.evaluate("""() => {
            const card = document.querySelector('#details-dialog')
            const observer = new MutationObserver(() => {
              if (card.open) return
              observer.disconnect()
              document.querySelectorAll('#result-rows [data-details]')[1].click()
            })
            observer.observe(card, {attributes:true, attributeFilter:['open']})
        }""")
        page.keyboard.press('Escape')
        expect(page.locator('#details-title')).to_have_text(second)
        expect(page.locator('#attempt-report-open')).to_be_visible()
        page.locator('#attempt-report-open').click()
        expect(page.locator('#attempt-report-body tbody tr')).to_have_count(7)
        self.assertEqual(len(self.calls),2)

    def test_only_stable_download_after_five_real_queue_runs_and_clear(self):
        from playwright.sync_api import expect
        # The second address first appears on the final run. Its successful
        # response alone must not qualify it for a stability-based export.
        for _ in range(4):
            self.run_job(services.ARTICLE)
        self.run_job(services.ARTICLE, services.ARTICLE)
        page = chrome(self, 'results')
        page.locator('#results-view-tabs [data-view="fresh"]').click()
        rows = page.locator('#result-rows [data-details]')
        expect(rows).to_have_count(2)
        choice = page.locator('#result-stable-only')
        choice.select_option('1')
        expect(rows).to_have_count(1)
        expect(page.locator('#result-stability-notice')).to_contain_text('80%')
        rows.first.click()
        expect(page.locator('#details-dialog')).to_contain_text('Meets the stability filter')
        page.keyboard.press('Escape')
        page.locator('#fresh-file-format').select_option('json')
        with page.expect_download() as downloaded:
            page.locator('#fresh-file-save').click()
        records = json.loads(downloaded.value.path().read_bytes())
        self.assertEqual([r['proxy'] for r in records], [services.address(1)])
        page.locator('#result-filter-summary [data-result-filter="stable_only"]').click()
        expect(choice).to_have_value('')
        expect(rows).to_have_count(2)
        expect(page.locator('#result-stability-notice')).to_be_hidden()
        page.locator('#result-filter-summary [data-result-filter="undo"]').click()
        expect(choice).to_have_value('1')
        expect(rows).to_have_count(1)
        self.assertEqual(len(self.calls), 6)

    def test_explain_one_attempt_then_change_scope_and_close(self):
        from playwright.sync_api import expect
        self.run_job(407, 403, services.ARTICLE)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('[data-reason="proxy_auth"]').click()
        dialog.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
        detail = dialog.locator('#local-attempt-detail')
        expect(detail.locator('li')).to_have_count(7)
        expect(detail).to_contain_text('Proxy authentication required')
        expect(detail).to_contain_text('407')
        expect(detail).to_contain_text('TCP connection to proxy')
        for marker in ['192.0.2.', 'service.invalid', 'fixture-marker', 'workspace.attempt']:
            self.assertNotIn(marker, detail.inner_html())
        detail.get_by_role('button', name='Close', exact=True).click()
        expect(detail).to_be_hidden()
        expect(dialog.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])')).to_be_focused()
        dialog.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
        dialog.locator('[data-reason="blocked"]').click()
        expect(detail).to_be_hidden()
        expect(detail).to_be_empty()
        page.keyboard.press('Escape')
        expect(dialog).to_be_empty()
        self.assertEqual(len(self.calls), 3)

    def test_saved_attempt_length_difference_and_history_in_the_browser(self):
        from playwright.sync_api import expect
        size = len(services.ARTICLE)
        self.config['targets'][0].update(min_body_bytes=size, max_body_bytes=size)
        self.conn.execute('UPDATE profiles SET config=? WHERE id=?', (json.dumps(self.config), services.PROFILE))
        self.run_job(services.ARTICLE + b'private-text', services.ARTICLE)
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        dialog.locator('tbody button[aria-controls="local-attempt-detail"]:not([data-recovery])').click()
        detail = dialog.locator('#local-attempt-detail')
        expect(detail).to_contain_text('The response is longer than expected.')
        expect(dialog).not_to_contain_text('private-text')
        page.keyboard.press('Escape')
        page.locator('#results-view-tabs [data-view="all"]').click()
        page.locator('#result-rows [data-details]').first.click()
        card = page.locator('#details-dialog')
        expect(card).to_contain_text('First confirmed check')
        expect(card).to_contain_text('Mean latency over 24 hours')
        expect(card).to_contain_text('Mean latency over 7 days')
        expect(card).to_contain_text('Consecutive confirmed proxy failures')
        expect(card).not_to_contain_text('workspace.stability')
        self.assertEqual(len(self.calls), 2)

    def test_offline_address_type_filter_column_and_clear(self):
        from playwright.sync_api import expect
        self.run_job(services.ARTICLE, services.ARTICLE, services.ARTICLE)
        facts = self.home / 'network-test.csv'
        facts.write_text('network,asn,as_name,network_type,as_type\n'
                         '192.0.2.1/32,AS64496,Fixture,residential,isp\n'
                         '192.0.2.2/32,AS64496,Fixture,,isp\n')
        self.enterContext(patch.dict(os.environ, {'PROXY_WORKBENCH_NETWORK_FACTS': str(facts)}))
        page = chrome(self, 'results')
        page.locator('#results-view-tabs [data-view="all"]').click()
        rows = page.locator('#result-table tbody tr [data-col="col-network_type"]')
        expect(rows).to_have_count(3)
        page.locator('#columns-toggle').click()
        page.locator('#columns-menu [data-column="network_type"]').check()
        page.locator('#columns-toggle').click()
        expect(rows.first).to_be_visible()
        selector = page.locator('#result-network-type')
        for kind, label in [('residential', 'Residential'), ('isp', 'Internet provider'), ('unknown', 'Unknown')]:
            selector.select_option(kind)
            expect(rows).to_have_count(1)
            expect(rows).to_have_text(label)
        page.locator('#results-view-tabs [data-view="fresh"]').click()
        selector.select_option('residential')
        expect(rows).to_have_text('Residential')
        page.locator('#fresh-file-format').select_option('json')
        with page.expect_download() as downloaded:
            page.locator('#fresh-file-save').click()
        exported = json.loads(downloaded.value.path().read_bytes())
        self.assertEqual([r['proxy'] for r in exported], [services.address(1)])
        page.locator('#result-filter-summary [data-result-filter="network_type"]').click()
        expect(selector).to_have_value('')
        expect(rows).to_have_count(3)
        self.assertEqual(len(self.calls), 3)

    def test_interrupted_429_and_saved_rate_limit_are_distinct(self):
        from playwright.sync_api import expect
        completed = self.run_job(403)['job_id']
        record = json.loads(self.conn.execute(
            'SELECT verdict FROM observations WHERE job_id=?', (completed,)).fetchone()[0])
        record['samples'] = [dict(target=0, attempt=1, ok=False, status=429)]
        with self.conn:
            self.conn.execute('UPDATE observations SET verdict=? WHERE job_id=?',
                              (json.dumps(record), completed))
        interrupted = self.run_job(429)
        self.assertEqual(interrupted['result']['stop_reason'], 'RATE_LIMITED')
        page = chrome(self, 'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        limit = dialog.locator('[data-reason="rate_limit"]')
        expect(dialog).to_contain_text('The service requested a pause')
        expect(limit).to_contain_text('· 0')
        expect(dialog.locator('tbody tr')).to_contain_text('No conclusive result')
        dialog.locator('select').select_option(completed)
        expect(limit).to_contain_text('· 1')
        expect(dialog).not_to_contain_text('The service requested a pause')
        dialog.locator('[data-reason="blocked"]').click()
        expect(dialog.locator('tbody tr')).to_contain_text('Rate limit (429)')
        self.assertEqual(len(self.calls), 2)

    def test_denials_are_visible_in_a_separate_dialog_without_a_network_retry(self):
        from playwright.sync_api import expect
        challenge = httpx.Response(200, headers={'cf-mitigated':'challenge', 'Content-Type':'text/html'},
                                   content=b'fixture-marker')
        self.run_job(403, 407, services.FORM, httpx.ConnectTimeout('private-token'), services.ARTICLE, challenge)
        page = chrome(self,'results')
        page.locator('#open-local-failures').click()
        dialog = page.locator('#local-failures-dialog')
        rows = dialog.locator('tbody tr')
        expect(rows).to_have_count(5)
        for key, count in [('blocked',3), ('proxy_auth',1), ('transport_error',1), ('rate_limit',0)]:
            control = dialog.locator(f'[data-reason="{key}"]')
            control.click()
            expect(control).to_have_attribute('aria-pressed','true')
            expect(rows).to_have_count(count)
            expect(control).to_contain_text('· ' + str(count))
        for needle in ['192.0.2.', 'service.invalid', 'private-token', 'fixture-marker']:
            self.assertNotIn(needle, dialog.inner_html())
        page.keyboard.press('Escape')
        expect(dialog).to_be_hidden()
        self.assertEqual(len(self.calls),6)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class SchedulePauseBrowser(unittest.TestCase):
    def test_failed_calendar_occurrence_shows_the_count_and_earliest_retry_in_pools(self):
        from playwright.sync_api import expect
        from tests.proxies.jobs import test_schedule_quarantine as calendar

        scenario = calendar.ScheduleQuarantine()
        self.addCleanup(scenario.doCleanups)
        scenario.setUp()
        self.home = scenario.home
        scenario.history(calendar.A)
        scenario.schedule()
        job = scenario.tick()
        result = scenario.execute(job)
        self.assertEqual(result['state'], 'partial')
        page = chrome(self, 'pools')
        schedule = page.locator('#sched-list')
        expect(schedule).to_contain_text('Skipped due to repeated proxy failures on the last run 1')
        expect(schedule).to_contain_text('Earliest retry')
        expect(schedule).not_to_contain_text(calendar.A)
        listing = page.locator('#jobs-list')
        expect(listing).to_contain_text('Skipped due to confirmed proxy failures 1')
        listing.locator('[data-job-select]').first.click()
        expect(page.locator('#jobs-progress')).to_contain_text('Earliest retry')
        expect(page.locator('#jobs-progress')).not_to_contain_text(calendar.A)
        self.assertEqual(scenario.calls, [])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class UsageBrowser(unittest.TestCase):
    setUp = usage.ProviderUsage.setUp
    add = usage.ProviderUsage.add
    check = usage.ProviderUsage.check
    client = usage.ProviderUsage.client
    wait = usage.ProviderUsage.wait
    connect = usage.ProviderUsage.connect
    disconnect = usage.ProviderUsage.disconnect
    relay = usage.ProviderUsage.relay
    saved = usage.ProviderUsage.saved

    def test_invoice_uses_only_complete_sessions_and_redacts_download(self):
        from playwright.sync_api import expect
        self.desk._factory = usage.secrets.MemoryVault
        self.connect(self.saved('system'))
        total = sum(self.relay())
        failed = sum(self.relay(403))
        self.disconnect()
        self.desk.close()
        page = chrome(self, 'sources')
        unfold(page, 'sources')
        area = page.locator('#provider-comparison')
        area.get_by_role('button',name='Check provider usage').click()
        area.locator('select').select_option('system')
        area.locator('input[type=text]').first.fill(usage.LABEL)

        def date(ts):
            return datetime_input(datetime.fromtimestamp(ts, timezone.utc))

        def download_report():
            with page.expect_download() as downloaded:
                area.get_by_role('button', name='Save report as JSON').click()
            content = downloaded.value.path().read_text()
            for value in ('private.invalid', 'private-password', 'alpha', 'visited-path'):
                self.assertNotIn(value, content.lower())
            return json.loads(content)

        dates = area.locator('input[type=datetime-local]')
        dates.first.fill(date(usage.START-60))
        dates.last.fill(date(self.now))
        area.locator('input[inputmode=numeric]').fill(str(total + failed + 17))
        build = area.locator('button[type=submit]')
        build.click()
        expect(area).to_contain_text('Incomplete coverage')
        expect(area).not_to_contain_text('Billed minus')
        area.get_by_role('button',name='Usage history starts').click()
        expect(area.locator('table')).to_have_count(0)
        build.click()
        expect(area.locator('tr').filter(has_text='Billed minus').locator('td')).to_have_text('17')
        report = download_report()
        self.assertEqual((report['start'], report['end']), (usage.START, self.now))
        self.assertEqual(report['state'], 'complete')
        self.assertEqual(report['gateway_bytes'], total+failed)
        self.assertEqual(report['failed_bytes'],failed)
        self.assertEqual(report['billed_bytes'], total + failed + 17)
        self.assertEqual(report['billed_minus_gateway_bytes'],17)
        dates.last.fill(date(self.now-2))
        expect(area.locator('table')).to_have_count(0)
        build.click()
        expect(area).to_contain_text('Incomplete coverage')
        expect(area).not_to_contain_text('Billed minus')
        partial = download_report()
        self.assertEqual(partial['state'], 'partial')
        self.assertIn('session_overlap', partial['reasons'])
        self.assertEqual((partial['sessions'], partial['gateway_bytes'], partial['failed_bytes']), (0, 0, 0))
        self.assertNotIn('billed_bytes', partial)
        self.assertNotIn('billed_minus_gateway_bytes', partial)
