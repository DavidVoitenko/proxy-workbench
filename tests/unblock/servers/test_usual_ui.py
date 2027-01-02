# SPDX-License-Identifier: GPL-3.0-only
"""The page "What you have changed": its rows, the way back, the undo, and the line beside "Not yet"."""
import os
import unittest

from tests.unblock.servers import test_unblock_ui as ui


def row(name, place, **more):
    fields = dict(name=name, open=place, promise=False, alone=False, value=None, count=None, back=None, now=None)
    return fields | more


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Usual(unittest.TestCase):
    route, until, last = ui.Desktop.route, ui.Desktop.until, ui.Desktop.last

    def setUp(self):
        ui.Desktop.setUp(self)
        self.stub.state.update(auto=dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False),
                               truth=dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False), capabilities=dict(device=True))
        country = dict(back=dict(action='save_options', country=''), now=dict(action='save_options', country='DE'))
        silent = dict(back=dict(action='save_options', tell_lost=True), now=dict(action='save_options', tell_lost=False))
        device = dict(back=dict(action='save_options', device=False, system_proxy=True), now=dict(action='save_options', device=True, system_proxy=False))
        self.all = [row('country', 'countries', value='DE', **country), row('device', 'routes', alone=True, **device), row('silent', 'routes', **silent),
                    row('hide', 'guard', promise=True)]
        self.left = list(self.all)
        self.stub.state['options'] = dict(country='DE', tell_lost=False, device=True, hide_address=True)
        self.stub.replies['usual'] = lambda body: dict(ok=True, rows=self.left)

        def save(body):
            changes = {key: value for key, value in body.items() if key not in ('action', 'remember')}
            self.stub.state['options'] = self.stub.state['options'] | changes
            self.left = [item for item in self.all if item['promise'] or any(
                self.stub.state['options'].get(key) != value for key, value in item['back'].items() if key != 'action' and key != 'system_proxy')]
            return dict(ok=True)
        self.stub.replies['save_options'] = self.stub.replies['start'] = save

    def open(self, place='?ob=usual', lang='en'):
        self.page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}')")
        self.page.goto(self.url + place + '#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        return self.page.locator('#ob-usual')

    def test_the_rows_say_what_is_changed_and_what_is_usual(self):
        from playwright.sync_api import expect
        sheet = self.open()
        rows = sheet.locator('#ob-usual-list li')
        expect(rows).to_have_count(3)
        expect(rows.nth(0)).to_contain_text('Country: Germany')
        expect(rows.nth(0)).to_contain_text('Usually: the fastest one')
        expect(rows.nth(1)).to_contain_text('sites see your address')
        kept = sheet.locator('#ob-usual-promises li')
        expect(kept).to_have_count(1)
        expect(kept.get_by_role('button')).to_have_count(1)                      # Only "Show": a promise is not taken back here.
        kept.get_by_role('button').click()
        expect(self.page.locator('#ob-guard')).to_be_visible()

    def test_together_leaves_the_protection_and_the_undo_brings_it_back(self):
        from playwright.sync_api import expect
        sheet = self.open()
        sheet.get_by_role('button', name='Back to the usual settings').click()
        expect(sheet.locator('#ob-usual-list li')).to_have_count(1)
        expect(sheet.locator('#ob-usual-message')).to_contain_text('The usual settings are back.')
        self.assertEqual([self.stub.state['options'][name] for name in ('country', 'tell_lost', 'device', 'hide_address')], ['', True, True, True])
        self.assertEqual(self.stub.actions().count('start'), 0)
        sheet.get_by_role('button', name='Undo').click()
        expect(sheet.locator('#ob-usual-list li')).to_have_count(3)
        self.assertEqual(self.stub.state['options']['country'], 'DE')

    def test_a_running_connection_gets_the_setting_at_once(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [ui.node(1, last=ui.passed(20))]
        self.stub.connected()
        sheet = self.open()
        sheet.locator('#ob-usual-list li').nth(0).get_by_role('button', name='Back to usual').click()
        expect(sheet.locator('#ob-usual-list li')).to_have_count(2)
        self.assertEqual(self.last('start'), dict(action='start', country=''))

    def test_nothing_changed_says_so(self):
        from playwright.sync_api import expect
        self.left = []
        sheet = self.open()
        expect(sheet.locator('#ob-usual-lead')).to_have_text('Everything is as usual. You have changed nothing here.')
        for name in ('all', 'copy', 'stays', 'kept'):
            expect(sheet.locator('#ob-usual-' + name)).to_be_hidden()

    def test_the_list_can_be_copied_in_the_language_of_the_page(self):
        sheet = self.open(lang='ru')
        sheet.locator('#ob-usual-copy').click()
        self.until('typeof window.fixtureCopy === "string"')
        self.assertEqual(self.page.evaluate('window.fixtureCopy').splitlines(),
                         ['– Страна: Германия', '– VPN работает для всего компьютера', '– О пропавшем VPN программа не сообщает', '– Ваш адрес всегда скрыт'])

    def test_not_yet_reminds_of_forgotten_settings_and_asks_once(self):
        from playwright.sync_api import expect
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code='nothing_worked', network=None, installing=False, address_open=False)
        self.open('')
        line = self.page.locator('#ob-help-usual')
        expect(line).to_contain_text('Settings that differ: 4')
        self.assertEqual(self.stub.actions().count('usual'), 1)
        line.click()
        expect(self.page.locator('#ob-usual')).to_be_visible()

    def test_the_page_is_found_among_all_ways(self):
        from playwright.sync_api import expect
        self.open('?ob=ways')
        self.page.locator('#ob-usual-tile').click()
        expect(self.page.locator('#ob-usual')).to_be_visible()


if __name__ == '__main__':
    unittest.main()
