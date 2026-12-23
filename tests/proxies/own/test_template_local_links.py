"""Private per-entry link values exist only in the browser's final download."""
import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import unquote

from proxy_workbench.proxies.own import desk as personal
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.own import test_personal_templates as templates
from tests.support.offline_guard import offline_network

PATTERN = '{host}|{change_url}|{note}'


class LocalLinkContract(unittest.TestCase):
    export = templates.ExportTemplateTest.export

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        templates.ExportTemplateTest.setUp(self)

    def test_fragment_export_requires_consent_and_never_resolves_unrequested_passwords(self):
        with patch.object(self.desk._session, 'get', side_effect=AssertionError):
            for flags in ({}, {'confirm':True}, {'local_change_urls':True},
                          {'local_change_urls':1,'confirm':True}, {'local_change_urls':True,'confirm':1}):
                with self.assertRaisesRegex(personal.PersonalError, '^confirmation_required$'):
                    self.export(PATTERN, **flags)
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_request$'):
                self.export(PATTERN, confirm=True, local_change_urls=True, change_urls=['PRIVATE'])
            with self.assertRaisesRegex(personal.PersonalError, '^invalid_template$'):
                self.export('{change_url}|{change_url}', confirm=True, local_change_urls=True)
            with self.assertRaisesRegex(personal.PersonalError, '^confirmation_required$'):
                self.export('{password}|{change_url}', confirm=True, local_change_urls=True)
            self.desk.handle('update', dict(ids=self.ids[1:], expires='2000-01-01'))
            data = self.export(PATTERN, confirm=True, local_change_urls=True)
            self.assertEqual(data, dict(filename='my-proxies.txt', skipped=1,
                              fragments=[dict(before='proxy.example|', after='|test%20note',
                                              id=self.ids[0], revision=1, storage='session')]))

    def test_confirmed_credential_export_is_independent_of_link_values(self):
        data = self.export('{password}|{change_url}', confirm=True, local_change_urls=True, include_credentials=True)
        self.assertEqual([r['before'] for r in data['fragments']], ['demo%40123|','|'])
        self.assertTrue(all(not r['after'] for r in data['fragments']))
        self.assertNotIn('change_url', json.dumps(data))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LocalLinkBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_links_stay_out_of_requests_and_shared_templates(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        ticket = desk.handle('preview', dict(text='one.invalid:8080\ntwo.invalid:8081'))['ticket']
        desk.handle('import', dict(ticket=ticket, storage='session', note='a|b'))
        page = self.page
        area = page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        rows = area.locator('tbody tr')
        expect(rows).to_have_count(2)
        # Reverse selection order to catch positional matching mistakes.
        rows.nth(1).locator('input[type=checkbox]').check()
        rows.nth(0).locator('input[type=checkbox]').check()
        self.button(area, 'Export').click()
        area.get_by_role('combobox', name='File format').select_option(value='template')
        pattern = area.get_by_role('textbox', name='Export template', exact=True)
        pattern.fill(PATTERN)
        expect(area).to_contain_text('proxy.example|https%3A%2F%2Fprovider.invalid%2Fexample|test%20note')
        sent = []
        page.on('request', lambda r: sent.append((r.url, r.post_data or '')))
        download = self.button(area, 'Download file')
        one = area.get_by_label('IP change link for row', exact=False)
        expect(one).to_have_count(2)
        links = {}
        for host in ('one.invalid', 'two.invalid'):
            field = area.locator('label').filter(has_text=host).locator('input[type=password]')
            link = 'https://owner.invalid/PRIVATE-' + host + '?ticket=a%2Bb&n=9'
            links[host] = link
            field.fill(link)
        with page.expect_download() as shared:
            self.button(area,'Download template as JSON').click()
        self.assertEqual(json.loads(shared.value.path().read_text()),dict(version=1,template=PATTERN))
        self.button(area, 'Add to library').click()
        expect(self.button(area,'Add to library')).to_be_disabled()
        self.assertNotIn('PRIVATE', (self.home/'export-templates.json').read_text())
        page.once('dialog',lambda dialog:dialog.dismiss())
        download.click()
        self.assertFalse(any(url.endswith('/export') for url,_ in sent))
        bad = one.nth(0)
        kept = bad.input_value()
        for unsafe in ('javascript:bad','http://owner.invalid/x','https://user:pw@owner.invalid/x','https://owner.invalid/#x'):
            bad.fill(unsafe)
            download.click()
            expect(bad).to_be_focused()
        bad.fill(kept)
        page.once('dialog',lambda dialog:dialog.accept())
        with page.expect_download() as file:
            download.click()
        data = file.value.path().read_text().splitlines()
        self.assertEqual(len(data), 2)
        for line in data:
            host, link, note = line.split('|')
            self.assertEqual((unquote(link),unquote(note)),(links[host],'a|b'))
        self.assertEqual({line.split('|')[0] for line in data},set(links))
        self.assertTrue(all('PRIVATE' not in url+payload and 'owner.invalid' not in url+payload for url,payload in sent))
        self.assertEqual([one.nth(i).input_value() for i in range(2)],['',''])
        self.assertNotIn('PRIVATE',area.inner_html())
        shared_text = shared.value.path().read_text()
        pattern.fill('{host}')
        area.locator('input[type=file][accept=".txt,.json"]').set_input_files(
            dict(name='template.json', mimeType='application/json', buffer=shared_text.encode()))
        expect(pattern).to_have_value(PATTERN)
        expect(one).to_have_count(2)
        self.assertTrue(all(not one.nth(i).input_value() for i in range(2)))
