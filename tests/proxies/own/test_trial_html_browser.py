"""Opt-in offline Chrome test for the downloaded anonymous provider comparison."""

import base64
import gzip
import hashlib
import re
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.own import history as personal_history, trial_exit_quality
from tests.proxies.own import test_trial_cost_browser as fixture


# Parse the download without navigating to it or inserting it into the running page.
READ_REPORT = r"""source => {
  const doc = new DOMParser().parseFromString(source, 'text/html');
  const unsafe = doc.querySelector('a, link, base, script, iframe, frame, object, embed, form, ' +
    'img, audio, video, source, [src], [srcset], [href], [action], meta[http-equiv="refresh" i]');
  const handlers = Array.from(doc.querySelectorAll('*')).some(node =>
    node.getAttributeNames().some(name => /^on/i.test(name)));
  const text = cell => cell.textContent.trim().replace(/\s+/g, ' ');
  const tables = Array.from(doc.querySelectorAll('table'), table => Array.from(table.rows, row => Array.from(row.cells, text)));
  return {unsafe: unsafe?.tagName || null, handlers, tables};
}"""


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TrialHTMLBrowser(unittest.TestCase):
    setUp = fixture.TrialCostBrowserTest.setUp
    control = fixture.TrialCostBrowserTest.control
    assert_private = fixture.TrialCostBrowserTest.assert_private
    button = staticmethod(fixture.TrialCostBrowserTest.button)

    def test_anonymous_download_uses_current_rates_and_rejects_private_exit_details(self):
        from playwright.sync_api import expect

        # These echo values are response bytes in the fixture's MockTransport only.
        countries = geoip.default_path(self.home)
        countries.parent.mkdir(exist_ok=True)
        countries.write_bytes(gzip.compress(b'11.22.33.1,11.22.33.3,DE\n'))
        facts = self.home / 'Private-Network.csv'
        facts.write_text('network,asn,as_name,network_type\n'
                         '11.22.33.1/32,64496,Private-Org,mobile\n'
                         '11.22.33.2/32,64497,Private-Org,hosting\n')
        rules = self.home / 'Private-Rules.txt'
        rules.write_text('11.22.33.1\n')
        self.enterContext(patch.dict(os.environ, {network_facts.ENV_NAME: str(facts),
                                                  trial_exit_quality.DENYLIST_ENV: str(rules)}))
        target = 'https://owner.invalid/echo'
        self.desk.handle('profile-save', dict(storage='session', name='Local echo', target=target, exit_lookup=True))
        self.profile = personal_history.profile_id(target)
        replies = (b'11.22.33.1', b'11.22.33.1', b'11.22.33.2', b'11.22.33.3')
        self.port_replies = {port: (200, body) for port, body in zip(sorted(self.port_replies), replies)}
        self.control('Plan a comparison').click()
        self.area.get_by_role('combobox', name='Saved HTTPS profile', exact=True).select_option(self.profile)
        providers = ('AlphaSecret', 'BetaSecret')
        for provider in providers:
            self.area.get_by_role('checkbox', name=provider, exact=True).check()
        self.area.get_by_label('Distinct accesses per provider', exact=True).fill('2')
        self.control('Preview checks').click()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.control('Start comparison').click()
        expect(self.area).to_contain_text('Checks completed · 4 / 4')
        self.assertEqual(len(self.called), 4)

        expect(self.area).to_contain_text('Observed exit IPs')
        expect(self.area).to_contain_text('Local denylist matches')
        self.assertNotIn('Private-Org', self.area.inner_html())
        save = self.control('Save anonymized HTML')
        downloads = []
        self.page.on('download', lambda download: downloads.append(download))
        for prices in (('1000', '2000'), ('3000', '4000')):
            for provider, price in zip(providers, prices):
                self.area.get_by_label(provider + ' · USD per GB (optional)', exact=True).fill(price)
            with self.page.expect_response(fixture.TRIAL) as response, self.page.expect_download() as downloaded:
                save.click()
            request = response.value.request.post_data_json
            self.assertEqual(request['action'], 'export')
            self.assertNotIn('include_period', request)
            self.assertEqual(request['rates'], dict(zip(providers, prices)))
            payload = response.value.json()
            export = payload['export']
            self.assertEqual(export['schema'], 'provider-trial-export/1')
            self.assertNotIn('trial_period', export)
            self.assertEqual(downloaded.value.suggested_filename, 'provider-trial.html')
            raw = downloaded.value.path().read_text(encoding='utf-8')
            self.assert_private(raw, forbid_providers=True)
            css, = re.findall(r'<style>(.*?)</style>', raw, re.S)
            digest = base64.b64encode(hashlib.sha256(css.encode()).digest()).decode()
            self.assertIn("style-src 'sha256-" + digest + "'", raw)
            self.assertNotIn('unsafe-inline', raw)
            for marker in ('11.22.33.', '192.0.2.', 'Local echo', payload['trial_id'], 'trial_period', 'duration_ms'):
                self.assertNotIn(marker, raw)
            self.assertNotRegex(raw, r'(?i)@import\b|url\s*\(|https?://')
            parsed = self.page.evaluate(READ_REPORT, raw)
            self.assertNotIn('Private-', raw)
            self.assertIsNone(parsed['unsafe'])
            networks = next(t for t in parsed['tables'] if 'Mobile' in t[0])
            self.assertEqual(networks[1][1:], ['1', '0', '0', '0', '0'])
            self.assertEqual(networks[2][1:], ['0', '1', '0', '0', '1'])
            denylist = next(t for t in parsed['tables'] if 'Local denylist matches' in t[0])
            self.assertEqual(denylist[1][1:], ['1', '0', '0'])
            self.assertEqual(denylist[2][1:], ['0', '2', '0'])
            self.assertFalse(parsed['handlers'])
            headings, *rows = next(table for table in parsed['tables'] if table and 'Unique exit IPs' in table[0])
            self.assertEqual(len(rows), 2)
            for title in ('Unique exit IPs', 'Repeat exits', 'Success rate', 'Est. cost, USD'):
                self.assertIn(title, headings)
            for i, alias in enumerate(('provider-1', 'provider-2')):
                cells, = [row for row in rows if alias in row]
                columns = dict(zip(headings, cells))
                self.assertEqual(columns['Unique exit IPs'], str(i + 1))
                self.assertEqual(columns['Repeat exits'], str(1 - i))
                self.assertEqual(columns['Success rate'].replace(' ', ''), '100%')
                exported = export['providers'][i]
                self.assertEqual(exported['alias'], alias)
                self.assertEqual(exported['rate_usd_per_gb'], int(prices[i]))
                self.assertEqual(float(columns['Est. cost, USD']), exported['cost_usd'])
            self.assertEqual(len(self.called), 4)

        # Only the nested extra field differs from the last successful export.
        payload['export']['providers'][0]['exit_diversity']['address'] = 'private-leak.invalid'
        self.page.route(fixture.TRIAL, lambda route: route.fulfill(json=payload), times=1)
        save.click()
        expect(self.area).to_contain_text('Could not complete the operation')
        expect(save).to_be_enabled()
        self.assertNotIn('private-leak.invalid', self.area.inner_html())
        self.assertEqual(len(downloads), 2)
        self.assertEqual(len(self.called), 4)
