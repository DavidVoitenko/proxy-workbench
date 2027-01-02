"""Opt-in Chrome checks of "Is everything all right?" and the three pages behind it. `PW_PICTURES` saves them."""
from __future__ import annotations

import os
from pathlib import Path
import time
import unittest

from tests.unblock.servers import test_unblock_ui as ui

LEVELS = dict(internet='ok', clock='ok', network='ok', other_vpn='ok', lists='attention', core='ok', disk_space='ok', version='ok')
CODES = dict(internet='ok', clock='ok', network='ordinary', other_vpn='ok', lists='stale', core='ready', disk_space='ok', version='ok')


def answer(**more):
    """What the service says: `more` is {item: (level, code, action)}."""
    rows = [dict(item=item, level=LEVELS[item], code=CODES[item], action='refresh_lists' if item == 'lists' else '', extra={})
            for item in LEVELS]
    for row in rows:
        if row['item'] == 'version':
            row['extra'] = dict(version='4.8.0')
        if row['item'] in more:
            row.update(zip(('level', 'code', 'action', 'extra'), (*more[row['item']], {})))
    worst = next((level for level in ('problem', 'attention') if any(row['level'] == level for row in rows)), 'ok')
    first = next((row for row in rows if row['level'] == worst), None) if worst != 'ok' else None
    return dict(ok=True, rows=rows, level=worst, first=first, hidden=False, report='Workbench self-check 1\nversion = 4.8.0\n')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class HealthPage(unittest.TestCase):
    route, until = ui.Desktop.route, ui.Desktop.until

    def setUp(self):
        from playwright.sync_api import expect
        expect.set_options(timeout=30000)       # A busy computer draws late.
        self.addCleanup(expect.set_options, timeout=5000)
        ui.Desktop.setUp(self)
        self.page.emulate_media(reduced_motion='reduce')
        self.page.set_default_timeout(90000)
        self.stub.state['options'] = dict(allow_public=True, hide_address=False, kill_switch=False, shield='one', direct_apps=[], device=False)
        self.stub.state['capabilities'] = dict(device=True)
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.replies.update({'health.check': answer(), 'sign_in.status': dict(ok=True, state='idle', active=False, asked=[])})

    def show(self, place='health', lang='en', width=1280, theme='light'):
        self.page.set_viewport_size(dict(width=width, height=900 if width > 500 else 844))
        self.page.emulate_media(color_scheme=theme, reduced_motion='reduce')
        self.page.goto('about:blank')
        self.page.add_init_script(f"try {{ localStorage.setItem('proxy-workbench-lang', '{lang}'); localStorage.setItem('proxy-workbench-theme', '{theme}'); }} catch {{}}")
        self.page.goto(f'{self.url}?ob={place}#unblock')
        self.page.locator('#ob-hero:not([data-phase=loading])').wait_for(state='attached')

    def picture(self, name):
        if folder := os.environ.get('PW_PICTURES'):
            self.page.wait_for_timeout(500)
            self.page.screenshot(path=str(Path(folder) / f'{name}.png'))
        wide = self.page.evaluate("Math.max(document.documentElement.scrollWidth - innerWidth, ...[...document.querySelectorAll('#ob-panel-body, #ob-panel')].map(item => item.scrollWidth - item.clientWidth))")
        self.assertLessEqual(wide, 1, name)

    def sent(self, action):
        return [call for call in self.stub.calls if call['action'] == action]

    def test_nothing_begins_by_itself_and_one_button_repairs(self):
        from playwright.sync_api import expect
        self.show()
        run = self.page.locator('#ob-health-run')
        expect(run).to_be_visible()
        self.page.wait_for_timeout(1500)
        self.assertEqual(self.stub.actions(), [], 'nobody is asked before a press')
        run.click()
        first = self.page.locator('#ob-health-first')
        expect(first).to_contain_text('Begin with this: Servers')
        expect(self.page.locator('#ob-health-rows li')).to_have_count(8)
        self.assertEqual(self.sent('health.check'), [dict(action='health.check')])
        # A new state of the service does not take the focus of the keyboard away.
        first.get_by_role('button').focus()
        before = len(self.sent('state'))
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")     # What a return to the tab does.
        end = time.monotonic() + 20
        while len(self.sent('state')) == before and time.monotonic() < end:
            self.page.wait_for_timeout(100)
        self.assertGreater(len(self.sent('state')), before)
        self.page.wait_for_timeout(500)
        self.assertEqual(self.page.evaluate('document.activeElement.textContent'), 'Download fresh lists')
        # The button does its work, waits for the end of it, and only then is everything looked at again.
        order, self.stub.steps = self.stub.calls, 2
        self.stub.replies['public.collect'] = lambda body: self.stub.job('public.collect', lambda: self.stub.replies.update({'health.check': answer(lists=('ok', 'fresh', ''))}))
        first.get_by_role('button', name='Download fresh lists').click()
        expect(first).to_contain_text('Everything is all right')
        expect(first.get_by_role('button')).to_have_count(0)
        self.assertEqual(self.sent('public.collect'), [dict(action='public.collect', consent=True)])
        self.assertEqual([call['action'] for call in order if call['action'] != 'state' and call['action'] != 'sign_in.status'],
                         ['health.check', 'public.collect', 'health.check'])
        self.page.locator('#ob-health-report > summary').click()
        self.page.locator('#ob-health-copy').click()
        self.assertEqual(self.page.evaluate('window.fixtureCopy'), answer()['report'])

    def test_a_hidden_address_is_shown_only_after_a_press(self):
        from playwright.sync_api import expect
        self.stub.replies['health.check'] = lambda body: answer() if body.get('agree') else dict(
            answer(internet=('attention', 'skipped_hidden', 'check_network_consent')), hidden=True)
        self.show()
        self.page.locator('#ob-health-run').click()
        expect(self.page.locator('#ob-health-hidden')).to_contain_text('the sites of the check will see your address')
        self.page.locator('#ob-health-agree').click()
        expect(self.page.locator('#ob-health-hidden')).to_be_hidden()
        self.assertEqual(self.sent('health.check'), [dict(action='health.check'), dict(action='health.check', agree=True)])

    def test_every_repair_leads_to_its_place(self):
        from playwright.sync_api import expect
        places = dict(open_repair='#ob-repair', open_closed_net='#ob-entry', open_keys='#ob-more-keys', open_guard='#ob-guard',
                      open_storage='#help-storage', open_updates='#version-settings', start_connection='#ob-connect')
        for action, place in places.items():
            with self.subTest(action=action):
                self.stub.replies['health.check'] = answer(core=('problem', 'stopped', action))
                self.show()
                self.page.locator('#ob-health-run').click()
                self.page.locator('#ob-health-first button').click()
                expect(self.page.locator(place)).to_be_visible()
                expect(self.page.locator('#ob-health')).to_be_hidden()

    def test_the_entrances(self):
        from playwright.sync_api import expect
        self.stub.state['auto'].update(code='nothing_worked')
        self.show('')
        expect(self.page.locator('#ob-help-health')).to_be_visible()
        self.assertFalse(self.page.locator('#ob-health').is_visible(), 'the panel stays behind its entrance')
        self.picture('not-yet')
        for lang, width in (('ru', 390), ('ru', 1280), ('ar', 390)):
            self.show('', lang, width, 'dark' if lang == 'ar' else 'light')
            self.page.locator('#ob-help-health').scroll_into_view_if_needed()
            self.picture(f'not-yet-{lang}-{width}')
        self.stub.state['session'].update(reason='sign_in_first')
        self.show('')
        door = self.page.locator('#ob-wifi-door')
        expect(door).to_be_visible()
        expect(self.page.locator('#ob-help-health')).to_be_hidden()
        self.stub.replies['sign_in.start'] = dict(ok=True, state='running', active=True, left=590, own=False, asked=[], goes_on=False)
        door.click()
        expect(self.page.locator('#ob-wifi-state')).to_contain_text('up to 10 min left')
        self.show('ways')
        self.page.locator('#ob-health-tile').click()
        expect(self.page.locator('#ob-health-run')).to_be_visible()
        self.page.goto('about:blank')
        self.page.goto(self.url + '#help')
        self.page.locator('#help-health-open').click()
        expect(self.page.locator('#ob-health-first')).to_contain_text('Begin with this')

    def test_the_sign_in_is_followed_to_its_end(self):
        from playwright.sync_api import expect
        state = dict(ok=True, state='running', active=True, left=300, own=False, asked=[], goes_on=False)
        self.stub.replies.update({'sign_in.start': lambda body: state if body.get('agree') else dict(ok=False, code='shows_address'),
                                  'sign_in.status': lambda _: state if self.sent('sign_in.start') else dict(ok=True, state='idle', active=False, asked=[]),
                                  'sign_in.allow': lambda body: state.update(asked=[]) or state})
        self.show('wifi')
        asked = []
        self.page.on('dialog', lambda dialog: (asked.append(dialog.message), dialog.accept()))
        self.page.locator('#ob-wifi-open').click()
        said = self.page.locator('#ob-wifi-state')
        expect(said).to_contain_text('up to 5 min left')
        self.assertIn('nobody else does', asked[0])
        state['asked'] = ['cdn.example']
        self.page.get_by_role('button', name='cdn.example').click()
        expect(self.page.locator('#ob-wifi-asked')).to_be_hidden()
        self.assertEqual(self.sent('sign_in.allow'), [dict(action='sign_in.allow', host='cdn.example')])
        state.update(state='signed_in', active=False, goes_on=True)
        expect(said).to_contain_text('The app goes on connecting')
        before = len(self.sent('sign_in.status'))
        # The page behind sees by itself that the search goes on, without a press and without another tab.
        self.assertFalse(self.page.evaluate("document.querySelector('#ob-hero').dataset.phase === 'checking'"))
        self.stub.state['session'].update(phase='checking')
        self.stub.state['auto'].update(running=True)
        self.until("document.querySelector('#ob-hero').dataset.phase === 'checking'")
        self.page.wait_for_timeout(2000)
        self.assertEqual(len(self.sent('sign_in.status')), before, 'nobody has to be asked any more')
        state.update(goes_on=False)
        for name in ('open', 'no_answer', 'no_browser', 'whole', 'closed', 'stopped', 'timeout', 'signed_in'):
            state.update(state=name)
            self.page.locator('#ob-wifi-open').click()
            self.page.wait_for_timeout(150)
            self.assertNotIn('workspace.', said.inner_text(), name)

    def test_a_break_and_what_closes_it(self):
        from playwright.sync_api import expect
        self.show('break')
        for reply, words in (
                (dict(ok=False, code='not_running'), 'Connect through a server first'),
                (dict(ok=True, status='closed', fixes=[], channels=dict(ipv4='closed', ipv6='unavailable', dns='closed'), restored=True), 'No attempt got past the VPN'),
                (dict(ok=True, status='later', fixes=['kill_switch'], channels=dict(ipv4='closed', ipv6='closed', dns='closed'), restored=True), 'In a longer break'),
                (dict(ok=True, status='chosen', fixes=[], channels={}, restored=True), 'only some sites or programs'),
                (dict(ok=True, status='leaked', fixes=['device'], browser=True, channels=dict(ipv4='leaked', ipv6='unavailable', dns='leaked'), restored=False), 'stay closed in a break')):
            self.stub.replies['check.break'] = reply
            self.page.locator('#ob-break-run').click()
            expect(self.page.locator('#ob-break-state')).to_contain_text(words)
        self.assertEqual({str(call) for call in self.sent('check.break')}, {str(dict(action='check.break', confirm=True))})
        expect(self.page.locator('#ob-break-state')).to_contain_text('not back yet')
        self.page.get_by_role('button', name='Turn on “Whole computer (VPN)”').click()
        expect(self.page.locator('#ob-reach-device')).to_be_visible()

    def test_programs_past_the_vpn(self):
        from playwright.sync_api import expect
        self.show('outside')
        said, names = self.page.locator('#ob-outside-state'), self.page.locator('#ob-outside-list b')
        self.stub.replies['outside.check'] = dict(ok=True, on=False, device=False, can_device=True, programs=[])
        self.page.locator('#ob-outside-run').click()
        expect(said).to_contain_text('The VPN is off')
        self.stub.replies['outside.check'] = dict(ok=True, on=True, device=False, can_device=True, programs=[dict(name='Chat', path='/opt/chat', rule=None)])
        self.page.locator('#ob-outside-run').click()
        expect(names).to_have_text(['Chat'])
        expect(self.page.locator('#ob-outside-whole')).to_be_visible()
        self.stub.state['options']['direct_apps'] = ['/opt/mail', '/opt/chat']
        self.stub.replies['outside.check'] = dict(ok=True, on=True, device=True, can_device=True, programs=[dict(name='Chat', path='/opt/chat', rule='remove')])
        self.page.locator('#ob-outside-run').click()
        expect(said).to_contain_text('although “Whole computer” is on')
        expect(self.page.locator('#ob-outside-whole')).to_be_hidden()
        self.page.get_by_role('button', name='Do not send past the VPN any more').click()
        expect(said).to_contain_text('although “Whole computer” is on')
        end = time.monotonic() + 20
        while len(self.sent('outside.check')) < 4 and time.monotonic() < end:       # It looks again after the change.
            self.page.wait_for_timeout(100)
        self.assertEqual(self.sent('save_options'), [dict(action='save_options', direct_apps=['/opt/mail'])])

    def test_pictures(self):
        """Russian and Arabic, narrow and wide, light and dark."""
        rows = answer(other_vpn=('problem', 'active', 'open_repair'), disk_space=('attention', 'low', 'open_storage', dict(free=64)))
        self.stub.replies.update({
            'health.check': dict(rows, hidden=True),
            'check.break': dict(ok=True, status='leaked', fixes=['device'], channels=dict(ipv4='leaked', ipv6='unavailable', dns='leaked'), restored=True),
            'outside.check': dict(ok=True, on=True, device=False, can_device=True, programs=[dict(name=name, path='/' + name, rule=None) for name in ('Chat', 'Game Launcher', 'Safari (WebKit)')]),
            'sign_in.start': dict(ok=True, state='running', active=True, left=540, own=False, asked=['cdn.harbor.example', 'login.provider.example'], goes_on=False),
            'sign_in.status': dict(ok=True, state='idle', active=False, asked=[])})
        for lang in ('ru', 'ar'):
            for width in (390, 1280):
                for theme in ('light', 'dark'):
                    for place, button in (('health', 'health-run'), ('wifi', 'wifi-open'), ('break', 'break-run'), ('outside', 'outside-run')):
                        with self.subTest(lang=lang, width=width, theme=theme, place=place):
                            self.stub.replies['sign_in.status'] = dict(ok=True, state='idle', active=False, asked=[])
                            self.show(place, lang, width, theme)
                            self.page.locator('#ob-' + button).click()
                            self.page.wait_for_timeout(700)
                            self.stub.replies['sign_in.status'] = self.stub.replies['sign_in.start'] if place == 'wifi' else self.stub.replies['sign_in.status']
                            self.picture(f'{place}-{lang}-{width}-{theme}')
                            if place == 'health':
                                self.page.locator('#ob-panel-body [data-ob-open=outside]').scroll_into_view_if_needed()
                                self.picture(f'{place}-end-{lang}-{width}-{theme}')


if __name__ == '__main__':
    unittest.main()
