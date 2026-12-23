"""Read linked site checks in Chrome without starting another check."""
import json
import os
import unittest

from proxy_workbench.sites.regions import qa as region_qa, report as region_report
from tests.proxies.checks import test_personal_browser as browser
from tests.sites.regions import test_region_report as fixtures


def regional_example(count):
    codes = 'DE FR NL DK BE AT PL IT CZ IE GB FI ES NO JP AU NZ GR SE CA'.split()[:count]
    entries = [region_qa.PortEntry('test-' + str(i), 8900+i, code) for i, code in enumerate(codes)]
    geo = {}
    for i, code in enumerate(codes):
        ip = f'5.9.10.{10+i}'
        geo[8900+i] = dict(echo=(200, ip.encode()), geoip_ip=ip, geoip_country=code)
    if count > 2:
        geo[8902] = dict(open=False)
    _, rq = fixtures._make_region_qa(tuple(entries), geo)
    specs = {port:fixtures._ok_slot(300 if port % 2 == 0 else 3000) for port in geo if port != 8902}
    cfg, bc = fixtures._make_browser_check(list(specs), specs)
    run = region_report.RunAdapter(now=fixtures.NOW)
    run.bind_region_qa(rq)
    run.bind_browser_config(bc, cfg)
    return region_report.build_report(region_qa_doc=rq, browser_check_docs=[bc],
                                      link_docs=[run.link_manifest()], now=fixtures.NOW+10)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class RegionReportBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp

    def test_linked_country_report_boundaries_mismatches_and_reset(self):
        from playwright.sync_api import expect
        page = self.page
        page.locator('button.nav[data-tab=results]').click()
        panel = page.locator('#region-report-panel')
        panel.locator('summary').click()
        field = panel.get_by_label('Country report', exact=True)
        status = panel.get_by_role('status')
        table = panel.get_by_role('table')
        rows = table.locator('tbody tr')
        sent = []
        page.on('request', lambda r: sent.append(r.url) if 'PRIVATE' in str(r.post_data) else None)

        def upload(data):
            payload = data if type(data) is bytes else json.dumps(data).encode()
            field.set_input_files(dict(name='PRIVATE.json', mimeType='application/json', buffer=payload))

        for n in (2, 20):
            sample = regional_example(n)
            sample['run_id'] = 'PRIVATE'
            upload(sample)
            expect(rows).to_have_count(n)
            expect(rows.nth(0)).to_contain_text('DE')
            expect(rows.nth(0)).to_contain_text('Page ready')
            expect(rows.nth(1)).to_contain_text('Slow response')
            expect(rows.nth(1)).to_contain_text('3000')
            if n==20:
                expect(rows.nth(2)).to_contain_text('Country unverified')
            self.assertNotIn('PRIVATE', panel.inner_html())
            self.assertNotIn('8900', table.inner_text())
            self.assertEqual(field.input_value(), '')
            panel.get_by_role('button', name='Clear', exact=True).click()
            expect(rows).to_have_count(0)
            expect(field).to_be_focused()

        traced = regional_example(2)
        traced['sources']['viewport'] = 'phone'
        traced['ports'][0]['browser']['redirects'] = [
            dict(status=302, path='/start', location='/shop'), dict(status=301,path='/shop',location='/final')]
        traced['ports'][1]['browser']['redirects'] = []
        upload(traced)
        expect(rows.nth(0)).to_contain_text('/start → 302 → /shop → 301 → /final')
        expect(status).to_contain_text('390 × 844')
        traced['ports'][0]['browser']['redirects'][0]['location'] = 'https://other.invalid/private'
        upload(traced)
        expect(status).to_contain_text('region-report/1')
        expect(table).to_have_count(0)
        self.assertNotIn('other.invalid',panel.inner_html())
        inconsistent = regional_example(2)
        inconsistent['countries'][0]['latency_ms'] += 1
        duplicate = regional_example(2)
        duplicate['countries'][1]['country'] = 'DE'
        unlinked = regional_example(2)
        unlinked['sources']['linked'] = False
        for bad in [inconsistent, duplicate, unlinked, b'not-json', b' '*(256*1024+1)]:
            upload(bad)
            expect(status).to_contain_text('region-report/1')
            expect(table).to_have_count(0)
        upload(regional_example(2))
        expect(rows).to_have_count(2)
        page.locator('button.nav[data-tab=sources]').click()
        expect(rows).to_have_count(0)
        self.assertEqual(sent, [])
