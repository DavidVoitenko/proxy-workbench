"""Consented tab reading in a disposable browser with an explicit synthetic time zone."""
import os
import unittest
from unittest.mock import patch

from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture


class TimeZoneRoute(unittest.TestCase):
    setUp = fixture.DesktopPreview.setUp
    start = fixture.DesktopPreview.start

    def test_timezone_requires_separate_consent_and_no_vault(self):
        self.start()
        request = dict(action='timezone', reading=dict(expected='Europe/Berlin', observed='Asia/Kathmandu',
                        captured_at=1773330000, offset_minutes=345))
        client = self.server.client
        self.assertEqual(client.post(fixture.URL, json=request).json()['code'], 'confirmation_required')
        request['reading']['consent'] = True
        response = client.post(fixture.URL, json=request)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json(), dict(verdict='mismatch', reason='zone_and_offset_mismatch',
                                               zone_matches=False, offset_matches=False))
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(client.post(fixture.URL, json={**request, 'export': True}).status_code, 400)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class TimeZoneTab(unittest.TestCase):
    def test_change_consent_and_zone_with_no_export_of_the_tab_identity(self):
        from playwright.sync_api import Browser, expect
        original = Browser.new_context

        def local_context(browser, **kwargs):
            return original(browser, timezone_id='Asia/Kathmandu', **kwargs)

        with patch.object(Browser, 'new_context', local_context):
            browser.PersonalBrowser.setUp(self)
        panel = self.page.locator('#vpn-preview')
        browser.PersonalBrowser.button(panel, 'VPN setup').click()
        field = panel.get_by_label('Expected time zone', exact=True)
        check = browser.PersonalBrowser.button(panel, 'Check this tab')
        notice = panel.locator('.vpn-timezone [role=status]')
        sent = []

        def observe(request):
            if request.url.endswith(fixture.URL) and request.method == 'POST':
                data = request.post_data_json
                if data and data.get('action') == 'timezone':
                    sent.append(data)

        self.page.on('request', observe)
        field.fill('Asia/Kathmandu')
        self.page.once('dialog', lambda d: d.dismiss())
        check.click()
        expect(notice).to_be_empty()
        self.assertFalse(sent)
        for turn, (expected, verdict) in enumerate((
            ('Asia/Kathmandu', 'Time zone and UTC offset match.'),
            ('Europe/Berlin', 'Time zone or UTC offset differs.'),
            ('unknown-zone', 'Enter a known IANA time zone'),
        ), 1):
            field.fill(expected)
            expect(notice).to_be_empty()
            self.page.once('dialog', lambda d: d.accept())
            with self.page.expect_response(lambda r: r.url.endswith(fixture.URL)
                    and r.request.post_data_json.get('action') == 'timezone') as response:
                check.click()
            expect(notice).to_contain_text(verdict)
            self.assertEqual(len(sent), turn)
            self.assertEqual(sent[-1]['reading']['offset_minutes'], 345)
            self.assertTrue(sent[-1]['reading']['consent'])
            self.assertNotIn('Kathmandu', response.value.text())
            self.assertNotIn('Berlin', response.value.text())
            self.assertNotIn('345', response.value.text())
