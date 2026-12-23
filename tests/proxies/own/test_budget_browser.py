"""Use the normal Sources controls with temporary local stores only."""
import os
import unittest
from tests.proxies.checks import test_personal_browser as browser


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME')=='1', 'Chrome tests are opt-in')
class BudgetBrowser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_select_provider_review_and_remove_without_rounding_or_storage_crossover(self):
        from playwright.sync_api import expect
        desk = self.server.app.personal
        def add(label, text):
            ticket = desk.handle('preview',dict(text=text))['ticket']
            desk.handle('import',dict(ticket=ticket,provider=label,storage='session'))

        add('Alpha', 'http://user:Private-Marker@one.invalid:8080')
        add('alpha', 'http://user:Private-Marker@two.invalid:8080')
        add('Beta', 'http://user:Private-Marker@three.invalid:8080')
        area = self.page.locator('#personal-providers')
        self.button(area,'Provider traffic budget').click()
        provider = area.get_by_role('combobox',name='Provider',exact=True)
        expect(provider.locator('option')).to_have_count(2)
        provider.select_option(label='Alpha')
        amount = area.locator('[name=provider-limit-gb]')
        expect(amount).to_be_visible()
        expect(area).to_contain_text('No shared budget set')
        expected = dict(provider='Alpha',storage='session')
        def read(**fields):
            return desk.handle('provider-budget',dict(expected,**fields))['budget']
        save = self.button(area,'Save traffic budget')
        remove = self.button(area,'Disable traffic budget')
        for bad in ['0.0000000001', '1e3', '-1', '9007199.254740992']:
            amount.fill(bad)
            save.click()
            expect(area).to_contain_text('9 decimal places')
            self.assertIsNone(read())
        amount.fill('0,000000301')
        area.get_by_role('combobox',name='Billing period',exact=True).select_option('month')
        self.page.once('dialog',lambda dialog:dialog.dismiss())
        save.click()
        self.assertIsNone(read())
        self.page.on('dialog',lambda dialog:dialog.accept())
        save.click()
        expect(remove).to_be_enabled()
        expect(amount).to_have_value('0.000000301')
        self.assertEqual((read()['limit_bytes'],read()['period']),(301,'month'))
        self.assertIsNone(read(provider='Beta'))
        self.assertIsNone(read(storage='system'))
        provider.select_option(label='Beta')
        expect(remove).to_be_disabled()
        expect(amount).to_have_value('')
        amount.fill('0')
        save.click()
        expect(area).to_contain_text('The traffic limit has been reached')
        self.assertTrue(read(provider='Beta')['exhausted'])
        provider.select_option(label='Alpha')
        expect(amount).to_have_value('0.000000301')
        remove.click()
        expect(area).to_contain_text('No shared budget set')
        self.assertIsNone(read())
        self.assertTrue(read(provider='Beta')['exhausted'])
        for marker in ('Private-Marker','one.invalid','two.invalid','three.invalid'):
            self.assertNotIn(marker,area.inner_html())
        self.page.locator('button.nav[data-tab=gateway]').click()
        expect(area.locator('#provider-budget-form')).to_have_count(0)
        self.assertNotIn('Alpha',area.inner_html())

    def test_saver_requires_confirmation_and_updates_block_count_without_billing(self):
        import socket
        from unittest.mock import patch
        from playwright.sync_api import expect
        from proxy_workbench.proxies.own import check as personal_check
        from tests.proxies.own.test_provider_limits import PASSED, TARGET

        desk = self.server.app.personal
        upstream = self.enterContext(socket.socket())
        upstream.bind(('127.0.0.1', 0))
        upstream.listen()
        upstream.settimeout(4)
        port = upstream.getsockname()[1]
        ticket = desk.handle('preview', dict(text=f'http://user:Private-Marker@one.invalid:{port}'))['ticket']
        item, = desk.handle('import', dict(ticket=ticket, provider='Alpha', storage='session'))['items']
        with patch.object(personal_check, 'check_one', return_value=PASSED):
            desk.handle('check', dict(ids=[item['id']], target=TARGET))
            desk.worker.join(3)
        self.assertFalse(desk.running)
        desk.handle('provider-budget', dict(storage='session', provider='Alpha', confirm=True,
                                            period='month', limit_bytes=8))
        area = self.page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        area.locator('tbody input[type=checkbox]').first.check()
        switch = area.get_by_role('checkbox', name='Save traffic for this session')
        start = self.button(area, 'Start private gateway')
        expect(switch).not_to_be_checked()
        names = area.get_by_label('Media hosts to block on all protocols')
        expect(names).not_to_be_visible()
        switch.check()
        for bad in ['https://site.invalid/', 'site.invalid\nSITE.INVALID.', 'a.*', '127.0.0.1']:
            names.fill(bad)
            start.click()
            expect(names).to_be_focused()
            self.assertIsNone(desk.listener)
        names.fill('MEDIA.invalid.')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        start.click()
        self.assertIsNone(desk.listener)
        self.page.once('dialog', lambda dialog: dialog.accept())
        start.click()
        expect(area).to_contain_text('Traffic saving is on')
        expect(area).to_contain_text('Blocked host names1')
        expect(area).to_contain_text('Blocked requests0')
        expect(names).to_have_count(0)
        self.assertNotIn('media.invalid', area.inner_html().lower())
        with socket.create_connection(('127.0.0.1', desk.listener.port), timeout=3) as client:
            client.sendall(b'CONNECT media.invalid:443 HTTP/1.1\r\nHost: media.invalid:443\r\n\r\n')
            self.assertTrue(client.recv(512).startswith(b'HTTP/1.1 403'))
        self.button(area, 'Refresh').click()
        expect(area).to_contain_text('Blocked requests1')
        self.assertEqual(desk.listener.info()['provider_budget']['remaining_bytes'], 8)
        with patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'):
            with socket.create_connection(('127.0.0.1', desk.listener.port), timeout=3) as client:
                client.sendall(b'GET http://page.invalid/index HTTP/1.1\r\nHost: page.invalid\r\n\r\n')
                with upstream.accept()[0] as peer:
                    peer.settimeout(3)
                    with peer.makefile('rb') as stream:
                        self.assertEqual(len(stream.read()), 8)
        expect(area).to_contain_text('The traffic limit has been reached', timeout=8500)
        self.assertTrue(desk.listener.info()['provider_budget']['exhausted'])
        self.assertNotIn('Private-Marker', area.inner_html())
        self.button(area, 'Stop private gateway').click()
        expect(switch).not_to_be_checked()
        switch.check()
        expect(names).to_have_value('')
