"""Static controls from the private desk, one owner echo and a changed file."""
import json
import os
import unittest
from unittest.mock import patch
import zipfile

import httpx

from proxy_workbench.proxies.own import check as personal_check
from tests.proxies.own import test_personal_reference_browser as base


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SiteFilesBrowser(unittest.TestCase):
    setUp = base.ReferenceBrowser.setUp
    button = staticmethod(base.ReferenceBrowser.button)
    imported = base.ReferenceBrowser.imported
    open_form = base.ReferenceBrowser.open_form
    requests_for = base.ReferenceBrowser.requests_for

    def test_create_zip_choose_javascript_and_filter_one_changed_access(self):
        from playwright.sync_api import expect

        self.imported(2)
        self.open_form()
        self.target.fill('http://owned.invalid/private-path?token=PRIVATE-VALUE')
        with self.page.expect_download() as downloaded:
            self.button(self.area, 'Download test files for my site').click()
        with zipfile.ZipFile(downloaded.value.path()) as files:
            config = json.loads(files.read('checks.json'))
            self.assertNotIn('private-path', str(config))
            url = next(t['url'] for t in config['targets'] if t['url'].endswith('.js'))
            body = files.read('public/.well-known/proxy-workbench/v1/check.js')
        self.assertEqual(self.requests_for('integrity-site'), [{'origin':'http://owned.invalid'}])
        self.assertNotIn('PRIVATE-VALUE', repr(self.payloads))
        self.assertFalse(self.requests_for('check'))
        self.button(self.area, url).click()
        expect(self.target).to_have_value(url)
        seen = []

        def client(endpoint, address, auth, config):
            def reply(request):
                seen.append(str(request.url))
                extra = b'/* test-only-marker */' if endpoint.host.startswith('sample-1.') else b''
                return httpx.Response(200, content=body + extra)
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        with patch.object(personal_check, 'resolve_address', return_value='192.0.2.1'), \
                patch.object(personal_check, 'private_client', client):
            self.check.click()
            expect(self.area).to_contain_text('2 / 2')
        self.assertEqual(seen, [url, url])
        rows = self.area.locator('tbody tr')
        expect(rows.filter(has_text='Matches reference')).to_have_count(1)
        expect(rows.filter(has_text='Differs from reference')).to_have_count(1)
        self.assertNotIn('test-only-marker', self.area.inner_html())
        choice = self.area.get_by_label('Filter by profile and latest result')
        changed = choice.locator('option[value$=":changed"]').first.get_attribute('value')
        choice.select_option(changed)
        expect(rows).to_have_count(1)
        expect(rows).to_contain_text('sample-1.invalid')
