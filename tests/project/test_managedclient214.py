"""Desktop group CSV round trip with real loopback API and disposable Chrome downloads."""
import csv
import io
import os
import unittest

from tests.proxies.checks import test_personal_browser as browser


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LocalClientCSV(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        browser.PersonalBrowser.setUp(self)
        self.groups = self.server.app.groups()
        for port, country in [(8901, 'DE'), (8902, ''), (8903, 'FR')]:
            self.groups.action(dict(action='save', name=f'Private label {port}', port=port,
                                    country=country, protocol='socks5', tag='hidden'))
        self.page.locator('button.nav[data-tab=gateway]').click()
        area = self.page.locator('#group-ports')
        self.opener = self.button(area, 'Export local ports as CSV')
        self.opener.click()
        self.dialog = area.get_by_role('dialog')
        self.save = self.button(self.dialog, 'Save CSV')
        self.dialog.get_by_role('combobox', name='Column 1', exact=True).wait_for()

    def choose(self, port):
        self.dialog.get_by_label(f'Private label {port} · 127.0.0.1:{port}').check()

    def column(self, index, name):
        self.dialog.get_by_role('combobox', name=f'Column {index}', exact=True).select_option(value=name)

    def download(self, separator, expected):
        from playwright.sync_api import expect
        with self.page.expect_request('**/api/browser-groups') as request, self.page.expect_download() as downloaded:
            self.save.click()
        payload = request.value.post_data_json
        self.assertEqual(set(payload), {'action', 'selection'})
        self.assertEqual(payload['action'], 'export')
        self.assertEqual(downloaded.value.suggested_filename, 'workbench-group-ports.csv')
        raw = downloaded.value.path().read_bytes()
        self.assertEqual(raw.count(b'\r\n'), len(expected))
        self.assertEqual(list(csv.reader(io.StringIO(raw.decode('utf-8'), newline=''),
                                         delimiter=separator, strict=True)), expected)
        self.assertEqual(self.groups._listeners, {})
        expect(self.opener).to_be_focused()

    def test_select_order_check_compatibility_and_round_trip(self):
        from playwright.sync_api import expect
        expect(self.save).to_be_disabled()
        expect(self.dialog.locator('input[name=include_exit]')).to_have_count(0)
        self.choose(8901)
        self.choose(8902)
        self.choose(8903)
        self.column(1, 'port')
        expect(self.save).to_be_disabled()
        self.column(2, 'host')
        self.column(5, 'country')
        expect(self.save).to_be_disabled()  # gap
        self.column(4, 'name')
        expect(self.dialog.get_by_role('status')).to_contain_text('8902')
        expect(self.save).to_be_disabled()  # no country for second row
        self.dialog.get_by_label('Private label 8902 · 127.0.0.1:8902').uncheck()
        self.dialog.get_by_role('combobox', name='Delimiter', exact=True).select_option(value=';')
        expect(self.dialog.locator('pre')).to_contain_text('8901;127.0.0.1;http;Local 8901;DE')
        self.download(';', [['port', 'host', 'scheme', 'name', 'country'],
                            ['8901', '127.0.0.1', 'http', 'Local 8901', 'DE'],
                            ['8903', '127.0.0.1', 'http', 'Local 8903', 'FR']])
        for delimiter in [',', '|', '\t']:
            self.opener.click()
            self.choose(8902)
            self.column(3, '')
            self.dialog.get_by_role('combobox', name='Delimiter', exact=True).select_option(value=delimiter)
            self.dialog.get_by_label('Include column names').uncheck()
            self.download(delimiter, [['127.0.0.1', '8902']])

    def test_stale_preview_cannot_be_saved(self):
        from playwright.sync_api import expect
        # The table is older than the export revision. Both API requests
        # succeed, but the reviewed filter differs from the returned one.
        self.dialog.press('Escape')
        first = self.groups.status()['groups'][0]
        self.groups.action(dict(action='save', id=first['id'], country='PL'))
        downloads = []
        self.page.on('download', lambda item: downloads.append(item))
        self.opener.click()
        self.choose(first['port'])
        self.column(4, 'country')
        expect(self.dialog.locator('pre')).to_contain_text(first['country'])
        self.save.click()
        expect(self.dialog.get_by_role('status')).to_contain_text('Data changed')
        expect(self.save).to_be_disabled()
        self.assertFalse(downloads)
