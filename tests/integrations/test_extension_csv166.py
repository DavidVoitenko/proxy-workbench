"""Import actual Desktop downloads into a temporary local browser profile."""
import os
from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
import unittest

from tests.gateway import test_browser_extension_live as live
from tests.proxies.checks import test_personal_browser as browser


ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / 'integrations/browser/shared/contract.js'


@unittest.skipUnless(shutil.which('node'), 'Node.js required')
class LocalFiles(unittest.TestCase):
    def test_strict_columns_and_no_identity_claims(self):
        subprocess.run(['node', '-e', r"""
const assert = require('node:assert/strict');
const parse = require(process.argv[1]).parseGroupsImport;
for (const sep of [',',';','|','\t']) {
  const csv = '\ufeff' + ['Port','IP','Protocol','name','country'].join(sep) + '\r\n' +
    ['8911','127.0.0.1','http','Local 8911','DE'].join(sep) + '\r\n';
  const parsed = parse(csv);
  assert.equal(parsed.ok, true);
  assert.equal(parsed.exportedAt, null);
  assert.equal(parsed.localCSV, true);
  assert.deepEqual(parsed.groups, [{id:'csv-8911',host:'127.0.0.1',name:'Local 8911',port:8911,
       country:'DE',scheme:'http',exit_ip:null}]);
}
assert.equal(parse('host,port\n127.0.0.1,443').groups[0].country, '');
for (const csv of [
  '127.0.0.1,8901', 'host,port\n', 'host,port\nexample.test,8901', 'host,port\n127.0.0.2,8901',
  'host,port\n127.0.0.1,0', 'host,port\n127.0.0.1,08901', 'host,port\n127.0.0.1,65536',
  'host,port\n127.0.0.1,8901,secret', 'host,port\n127.0.0.1,8901\n\n',
  'host,port,name\n127.0.0.1,8901,=NOW()', 'host,port,name\n127.0.0.1,8901,Local 8902',
  'host,port,id\n127.0.0.1,8901,approved', 'host,port,pass\n127.0.0.1,8901,private',
  'host,port,ip\n127.0.0.1,8901,127.0.0.1', 'host,port\n127.0.0.1,8901\n127.0.0.1,8901',
  'host,port,scheme\n127.0.0.1,8901,socks5', 'host,port,country\n127.0.0.1,8901,us',
  'host,port\n'+Array.from({length:201},(_,i)=>'127.0.0.1,'+(8901+i)).join('\n')
]) assert.equal(parse(csv).ok,false);
""", str(CONTRACT)], timeout=30, check=True)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome and Playwright required')
class ExtensionCSV(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    package = live.BrowserExtensionLive.package
    chromium = live.BrowserExtensionLive.chromium
    chromium_popup = live.BrowserExtensionLive.chromium_popup

    def setUp(self):
        live.BrowserExtensionLive.setUp(self)
        browser.PersonalBrowser.setUp(self)

    def download(self, first, second):
        groups = self.server.app.groups()
        for code, port in [('DE', first), ('PL', second)]:
            groups.action(dict(action='save', name='Private ' + code, port=port, country=code))
        self.page.locator('button.nav[data-tab=gateway]').click()
        area = self.page.locator('#group-ports')
        self.button(area, 'Export local ports as CSV').click()
        dialog = area.get_by_role('dialog')
        for code, port in [('DE', first), ('PL', second)]:
            dialog.get_by_label(f'Private {code} · 127.0.0.1:{port}').check()
        dialog.get_by_role('combobox', name='Column 4', exact=True).select_option(value='country')
        with self.page.expect_download() as downloaded:
            self.button(dialog, 'Save CSV').click()
        payload = downloaded.value.path().read_bytes()
        file = self.root / 'workbench-group-ports.csv'
        downloaded.value.save_as(file)
        self.assertEqual(file.read_bytes(), payload)
        return file

    @unittest.skipUnless(os.environ.get('PWB_EXTENSION_FIREFOX'), 'Firefox required')
    def test_firefox_uses_the_exported_csv(self):
        firefox = live.BrowserExtensionLive()
        self.addCleanup(firefox.doCleanups)
        firefox.setUp()
        firefox.firefox_routes(echo=False, csv_download=self.download)

    @unittest.skipUnless(os.environ.get('PWB_EXTENSION_CHROMIUM'), 'Chromium with extension support required')
    def test_unedited_csv_two_ports_and_refusal_while_connected(self):
        from playwright.sync_api import expect

        folder = self.package('chrome')
        origin, first, second = [self.enterContext(live.listener()) for _ in range(3)]
        file = self.download(first, second)
        payload = file.read_bytes()
        context = self.chromium(SimpleNamespace(chromium=self.page.context.browser.browser_type), folder)
        popup = self.chromium_popup(context)
        field = popup.locator
        expect(field('#country-select option')).to_have_count(1)
        field('#import-input').set_input_files(file)
        expect(field('#group-select option')).to_have_count(2)
        expect(field('#status-badge')).to_have_text('Отключено')
        expect(field('#exit-ip-value')).to_have_text('Неизвестно')
        invalid = dict(name='invalid.csv', mimeType='text/csv', buffer=payload.replace(b'127.0.0.1', b'127.0.0.2'))
        field('#import-input').set_input_files(invalid)
        expect(field('#feedback')).to_contain_text('Нужен CSV')
        expect(field('#group-select option')).to_have_count(2)
        for country, port in [('PL', second), ('DE', first)]:
            field('#country-select').select_option(country)
            expect(field('#endpoint-value')).to_contain_text(str(port))
            field('#toggle-btn').click()
            expect(field('#status-badge')).to_have_text('Подключено')
            field('#import-input').set_input_files(file)
            expect(field('#feedback')).to_contain_text('Сначала отключите')
            with context.new_page() as tab:
                address = f'http://route.test:{origin}/check'
                tab.goto(address, timeout=10000)
                expect(tab.locator('body')).to_have_text(f'{port} {address}')
            field('#toggle-btn').click()
            expect(field('#status-badge')).to_have_text('Отключено')
        self.assertEqual(file.read_bytes(), payload)
