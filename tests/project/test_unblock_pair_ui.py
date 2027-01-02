"""Double protection and the country shown on the Internet page, against the desktop stub."""
import os
import re
import unittest

from tests.unblock.servers import test_unblock_ui as base


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PairPage(unittest.TestCase):
    setUp, route, until, last = base.Desktop.setUp, base.Desktop.route, base.Desktop.until, base.Desktop.last
    open, section, way = base.Desktop.open, base.Desktop.section, base.Desktop.way

    def paired(self, *numbers):
        self.stub.state.update(nodes=[base.node(index) for index in numbers], options=dict(chain=['n1', 'n2']),
                               auto=dict(asked=True, running=False, steps=[], code=None))
        self.open()

    def answer(self, accept):
        messages = []

        def respond(dialog):
            messages.append(dialog.message)
            dialog.accept() if accept else dialog.dismiss()
        self.page.once('dialog', respond)
        return messages

    def test_only_two_different_servers_or_two_empty_lists_can_be_saved(self):
        from playwright.sync_api import expect
        self.paired(1, 2)
        self.way('routes')
        self.page.locator('#ob-routes-more > summary').click()
        first, second = self.page.locator('#ob-chain-first'), self.page.locator('#ob-chain-second')
        save, message = self.page.locator('#ob-routes-save'), self.page.locator('#ob-routes-message')
        for left, right, focus in [('n1', '', second), ('', 'n2', first), ('n2', 'n2', second)]:
            first.select_option(left)
            second.select_option(right)
            save.click()
            expect(message).to_have_text('Choose the second server')
            expect(focus).to_be_focused()
            self.assertNotIn('save_options', self.stub.actions())
            self.assertNotIn('start', self.stub.actions())
            self.assertEqual(self.stub.state['options']['chain'], ['n1', 'n2'])
        for left, right, chain in [('n2', 'n1', ['n2', 'n1']), ('', '', [])]:
            first.select_option(left)
            second.select_option(right)
            save.click()
            expect(message).to_have_text('Saved.')
            self.assertEqual(self.last('save_options')['chain'], chain)

    def test_country_selection_waits_for_permission_to_turn_off_double_protection(self):
        from playwright.sync_api import expect
        self.stub.replies['countries'] = dict(ok=True, countries=[
            dict(country='NL', count=2, own=1, working=1, latency_ms=35)], usual=[], chosen='')
        self.paired(1, 2)
        self.page.locator('#ob-tile-country').click()
        country = self.page.locator('#ob-countries').get_by_role('button', name=re.compile('^Netherlands'))
        expect(country).to_be_visible()
        before = self.stub.actions()
        question = 'This turns off double protection. Continue?'
        messages = self.answer(False)
        country.click()
        self.assertEqual(messages, [question])
        self.assertEqual(self.stub.actions(), before)
        expect(country).to_be_visible()
        messages = self.answer(True)
        country.click()
        expect(self.page.locator('#ob-place')).to_be_visible()
        self.assertEqual(messages, [question])
        self.assertEqual((self.last('save_options')['chain'], self.last('save_options')['country']), ([], 'NL'))
        self.assertEqual(self.last('start')['chain'], [])

    def test_a_missing_server_can_be_replaced_from_connect(self):
        from playwright.sync_api import expect
        self.paired(1, 3)
        self.page.locator('#ob-connect').click()
        message = self.page.locator('#ob-main-message')
        expect(message).to_contain_text('A server needed for double protection is unavailable.')
        self.assertNotIn('start', self.stub.actions())
        message.get_by_role('button', name='Choose another server').click()
        expect(self.page.locator('#ob-chain-first')).to_have_value('n1')
        second = self.page.locator('#ob-chain-second')
        expect(second).to_be_focused()
        second.select_option('n3')
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_have_text('Saved.')
        self.assertEqual(self.last('save_options')['chain'], ['n1', 'n3'])
        self.page.keyboard.press('Escape')
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-place')).to_be_visible()
        self.assertEqual(self.last('start')['chain'], ['n1', 'n3'])

    def test_no_servers_left_does_not_start_a_search_or_clear_the_pair(self):
        from playwright.sync_api import expect
        self.paired()
        self.page.locator('#ob-connect').click()
        self.page.get_by_role('button', name='Choose another server').click()
        expect(self.page.locator('#ob-chain-first')).to_be_focused()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_have_text('Choose the second server')
        self.assertFalse({'save_options', 'start', 'auto.start'} & set(self.stub.actions()))
        self.assertEqual(self.stub.state['options']['chain'], ['n1', 'n2'])

    def test_removal_of_a_chosen_server_requires_a_specific_confirmation(self):
        from playwright.sync_api import expect
        self.stub.state.update(nodes=[base.node(1), base.node(2)], options=dict(chain=['n1', 'n2']))
        self.open()
        row = self.section('keys').locator('.ob-node').filter(has_text='Server 2')
        row.locator('details > summary').click()
        delete = row.get_by_role('button', name='Delete')
        messages = self.answer(False)
        delete.click()
        self.assertIn('Double protection', messages[0])
        self.assertNotIn('remove', self.stub.actions())
        messages = self.answer(True)
        delete.click()
        expect(row).to_have_count(0)
        self.assertIn('Double protection', messages[0])
        self.assertEqual(self.last('remove'), dict(action='remove', ids=['n2'], confirmed=True))
        self.assertEqual(self.stub.state['options']['chain'], ['n1', 'n2'])

    def test_only_the_country_checked_on_the_current_node_is_shown(self):
        from playwright.sync_api import expect
        self.stub.state.update(auto=dict(asked=True, running=False, steps=[]), options=dict(device=False))
        for source, checked, device, name, shield, place in [
                ('personal', None, False, 'Office', 'Sites in the browser do not see your address', 'Country by the name or address'),
                ('public', False, True, 'Free server', 'Your address is hidden', 'Country by the list'),
                ('personal', True, False, 'Netherlands', 'Sites see Netherlands, not you', 'Country checked')]:
            with self.subTest(source=source, checked=checked):
                row = base.node(1, name='Office', source=source, country='NL', last=base.passed(84))
                if checked is not None:
                    row['country_checked'] = checked
                self.stub.state['nodes'] = [row, base.node(2, country='DE', country_checked=True)]
                self.stub.connected()
                session = self.stub.state['session']
                session.update(way='public' if source == 'public' else 'key', sites='connection',
                               address_hidden=True, device=device)
                session['current'].update(country='DE', country_checked=True)
                self.open()
                expect(self.page.locator('#ob-place-name')).to_contain_text(name)
                # The speed in words and in numbers, and what a press does. Where the country comes from and when the server
                # was tested, see serverPlace, is told on pointing and in the list behind the card.
                pace = 'Fast connection' if checked else 'Country not checked yet'
                expect(self.page.locator('#ob-place-speed')).to_have_text(re.compile(rf'^{re.escape(pace)} · 84\sms$'))
                expect(self.page.locator('#ob-place')).to_contain_text('Change the country')
                self.assertRegex(self.page.locator('#ob-place').get_attribute('title'), rf' · {re.escape(place)} · Checked \S')
                expect(self.page.locator('#ob-address-state')).to_have_text(shield)
                expect(self.page.locator('#ob-check-open')).to_be_visible()
                controls = self.page.evaluate("""() => [...document.querySelectorAll(
                    '#ob-hero button, #ob-home button, #ob-home a')].filter(item => item.checkVisibility() && item.role !== 'radio' && !item.closest('#ob-purpose-bar')).map(item => item.id)""")
                self.assertEqual(controls, ['ob-connect', 'ob-place', 'ob-check-open', 'ob-sd-hero', 'ob-home-own', 'ob-home-conf', 'ob-home-ways'])
                self.page.goto('about:blank')
