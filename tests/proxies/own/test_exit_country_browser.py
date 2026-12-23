"""One saved HTTPS observation with conflicting country evidence, without a live check."""

from datetime import datetime, timezone
import json
import os
import time
import unittest

from proxy_workbench.proxies.own import exit_country, history as personal_history
from tests.proxies.checks import test_personal_browser as browser
from tests.support.web_support import datetime_input


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ExitCountryBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_conflict_visible_in_my_proxies_and_anonymous_purchase_report(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        entry = 'http://Private-Login:Private-Password@192.0.2.5:8080'
        ticket = desk.handle('preview', dict(text=entry))['ticket']
        saved = desk.handle('import', dict(ticket=ticket, storage='session', provider='Private-Supplier'))
        row, = saved['items']
        evidence = exit_country.Evidence('conflict', 'DE', 'NL')
        # Both timestamps precede the report form's whole-second UTC cutoffs.
        checked = int(time.time()) - 60
        conn = desk._db['session']
        with desk.lock, conn:
            conn.execute('UPDATE accesses SET created_at=? WHERE id=?', (checked - 60, row['id']))
            self.assertTrue(personal_history.record(
                conn, row['id'], row['revision'], 'https://observation.invalid/check', 'passed', 12, checked,
                family=4, country_evidence=evidence))
            conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=12 WHERE id=?",
                         (checked, row['id']))

        mine = self.page.locator('#personal-proxies')
        self.button(mine, 'My proxies').click()
        item = mine.locator('tbody tr').filter(has_text='192.0.2.5:8080')
        expect(item).to_be_visible()
        for text in ('Databases disagree', 'DE / NL'):
            expect(item).to_contain_text(text, use_inner_text=True)

        area = self.page.locator('#provider-comparison')
        self.button(area, 'Review a purchase').click()
        area.get_by_label('Expected country code, optional', exact=True).fill('DE')
        area.locator('input[name=acceptance_summary]').check()
        timeline = area.locator('input[name=include_timeline]')
        expect(timeline).not_to_be_checked()
        timeline.check()
        self.button(area, 'Build report').click()
        expect(area.get_by_role('region', name='Batch assessment', exact=True)).to_be_visible()
        for text in ('Databases disagree', 'DE / NL'):
            expect(area).to_contain_text(text, use_inner_text=True)

        with self.page.expect_download() as downloading:
            self.button(area, 'Save report as JSON').click()
        raw = downloading.value.path().read_text(encoding='utf-8')
        report = json.loads(raw)
        self.assertEqual(report['conditions']['country'], 'DE')
        result, = report['items']
        self.assertEqual(result['timeline'], [{'at': checked, 'status': 'passed'}])
        timeline.uncheck()
        expect(self.button(area, 'Save report as JSON')).to_have_count(0)
        self.button(area, 'Build report').click()
        with self.page.expect_download() as second:
            self.button(area, 'Save report as JSON').click()
        regular = json.loads(second.value.path().read_text(encoding='utf-8'))
        self.assertNotIn('timeline', regular['items'][0])
        self.assertNotIn('include_timeline', regular['conditions'])
        recorded = result['country_evidence']
        self.assertEqual({key: recorded[key] for key in evidence._fields}, evidence._asdict())
        self.assertEqual(recorded['counts']['conflict'], 1)
        self.assertEqual(recorded['last_conflict_at'], checked)
        assessment, = report['acceptance_summary']['items']
        self.assertEqual(assessment['checks']['country']['status'], 'disputed')
        for marker in ('private-login', 'private-password', 'private-supplier', '192.0.2.5',
                       'observation.invalid', row['id'], str(self.home)):
            self.assertNotIn(marker.casefold(), raw.casefold())

    def test_deadline_expires_in_place_without_contacting_the_provider_or_rewriting_the_report(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        ticket = desk.handle('preview', {'text': 'http://192.0.2.6:8080'})['ticket']
        desk.handle('import', dict(ticket=ticket, storage='session', provider='Local'))
        page = self.page
        page.clock.install()
        area = page.locator('#provider-comparison')
        self.button(area, 'Review a purchase').click()

        def stamp(t):
            return datetime_input(datetime.fromtimestamp(t, timezone.utc))

        now = time.time()
        area.get_by_label('Added through (UTC)', exact=True).fill(stamp(now + 4))
        area.get_by_label('Refund deadline (UTC)', exact=True).fill(stamp(now + 100))
        area.get_by_label('Traffic limit (MB)', exact=True).fill('1')
        area.locator('input[name=acceptance_summary]').check()
        self.button(area, 'Build report').click()
        timer = area.get_by_role('timer')
        expect(timer).to_be_visible()
        self.assertRegex(timer.inner_text(), r'^00:01:[0-5][0-9]$')
        expect(area).to_contain_text('Review these entries again before the refund deadline.')
        page.clock.fast_forward(120_000)
        expect(timer).to_contain_text('The refund deadline you entered has passed.')
        expect(area).to_contain_text('Do not repeat checks.')
        with page.expect_download() as downloaded:
            self.button(area, 'Save report as JSON').click()
        original = json.loads(downloaded.value.path().read_text(encoding='utf-8'))
        self.assertGreater(original['refund']['remaining_seconds'], 0)
        self.assertFalse(desk.running)

    def test_purchase_separates_saved_exit_time_and_local_labels_from_entry(self):
        from unittest.mock import patch
        from playwright.sync_api import expect
        from proxy_workbench.network import facts as network_facts

        desk = self.server.app.personal
        path = self.home / 'private-entry-types.csv'
        path.write_text('network,asn,as_name,network_type\n192.0.2.0/24,64496,Private-Company,hosting\n')
        self.enterContext(patch.dict(os.environ, {network_facts.ENV_NAME: str(path)}))
        self.addCleanup(network_facts._cached.cache_clear)
        data = '\n'.join(f'http://192.0.2.{n}:8080' for n in range(1, 5))
        ticket = desk.handle('preview', dict(text=data))['ticket']
        entries = desk.handle('import', dict(ticket=ticket, storage='session', provider='Local'))['items']
        checked = int(time.time()) - 60 + .125
        conn = desk._db['session']
        values = [('mobile', 'listed'), ('unknown', 'unknown'), ('isp', 'not_listed'), None]
        with desk.lock, conn:
            for index, (entry, labels) in enumerate(zip(entries, values, strict=True)):
                conn.execute('UPDATE accesses SET created_at=? WHERE id=?', (checked - 60 + index, entry['id']))
                self.assertTrue(personal_history.record(
                    conn, entry['id'], 1, 'https://owner.invalid/check', 'passed', 7, checked,
                    family=4, country_evidence=('single', 'DE', None), exit_quality=labels))

        area = self.page.locator('#provider-comparison')
        self.button(area, 'Review a purchase').click()
        self.button(area, 'Build report').click()
        table = area.get_by_role('region', name='Purchase report for the selected check period', exact=True)
        expect(table.get_by_role('columnheader', name='Observed exit IPs', exact=True)).to_be_visible()
        expect(area).to_contain_text('A missing match does not establish safety.')
        rows = table.locator('tbody tr')
        expect(rows).to_have_count(4)
        expect(rows.nth(0)).to_contain_text('Network type · Mobile')
        expect(rows.nth(0)).to_contain_text('Local denylist matches')
        stamp = datetime.fromtimestamp(checked, timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
        expect(rows.nth(0).locator('time')).to_have_attribute('datetime', stamp)
        expect(rows.nth(0)).to_contain_text('Last check · ' + stamp.replace('T', ' ').replace('Z', ' UTC'))
        expect(rows.nth(1)).to_contain_text('Network type · Unknown')
        expect(rows.nth(1)).to_contain_text('Local IP and CIDR matches · Unknown')
        expect(rows.nth(2)).to_contain_text('No match in this list')
        expect(rows.nth(3).locator('td').nth(1)).to_have_text('—')
        area.locator('select[name=network_type]').select_option('hosting')
        self.button(area, 'Build report').click()
        expect(table.get_by_role('columnheader', name='Proxy address network', exact=True)).to_be_visible()
        expect(rows.nth(0).locator('td').nth(1)).to_contain_text('Network type · Mobile')
        expect(rows.nth(0).locator('td').nth(2)).to_have_text('Hosting')
        with self.page.expect_download() as downloaded:
            self.button(area, 'Save report as JSON').click()
        raw = downloaded.value.path().read_text(encoding='utf-8')
        report = json.loads(raw)
        self.assertEqual(report['items'][0]['exit_quality'], dict(network='mobile', denylist='listed', at=checked))
        self.assertNotIn('exit_quality', report['items'][3])
        for marker in ('192.0.2.', 'owner.invalid', path.name, 'Private-Company'):
            self.assertNotIn(marker, raw + table.inner_text())
        self.assertFalse(desk.running)
