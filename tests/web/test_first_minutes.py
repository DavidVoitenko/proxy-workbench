# SPDX-License-Identifier: GPL-3.0-only
"""What seven people stumbled over on their way through the program: what the window says, and the button beside it."""
import os
import unittest

from tests.unblock.servers import test_unblock_ui as ui


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class FirstMinutes(unittest.TestCase):
    route, until, last = ui.Desktop.route, ui.Desktop.until, ui.Desktop.last

    def setUp(self):
        ui.Desktop.setUp(self)
        state = self.stub.state
        state['auto'] = dict(asked=True, running=False, steps=[], code=None, network=None, installing=False, address_open=False)
        state['truth'] = dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False)
        state['capabilities'] = dict(device=True)
        state['options'] = dict(country='', must_open=[], device=False, allow_public=True, system_proxy=True, hide_address=False, kill_switch=False)
        state['shield'] = dict(level='one', now='one', order='auto', pair=None, proving=False, question=None, code=None)
        state['game'] = dict(enabled=False, active=False, nat=None, ping=None, baseline=None, silent=None, holds=False, unsuitable=[],
                             minecraft=dict(enabled=False, apps=[], servers=[], waits=None, active=False), invite=dict(running=False, peers=[]))

    def connected(self, **session):
        self.stub.state['nodes'] = [ui.node(1, name='x', source='public', last=ui.passed(94), country='NL', country_checked=True),
                                    ui.node(2, name='y', source='public', last=ui.passed(118), country='NL', country_checked=True)]
        self.stub.connected()
        self.stub.state['session'].update(dict(way='public', address_hidden=True, device=False, sites='connection', system_proxy=True,
                                               system_proxy_wanted=True, current=dict(self.stub.state['nodes'][0], latency_ms=94)), **session)

    def show(self, name='', lang='en', tab='unblock'):
        self.page.add_init_script(f"if (location.protocol !== 'about:') {{ localStorage.setItem('proxy-workbench-lang', '{lang}'); "
                                  "localStorage.setItem('proxy-workbench-advanced-v1', 'no'); }")
        self.page.goto('about:blank')
        self.page.goto(self.url + (f'?ob={name}#{tab}' if name else f'#{tab}'))
        if tab == 'unblock':
            self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")

    def saved(self):
        return [call for call in self.stub.calls if call['action'] == 'save_options']

    def test_the_first_page_says_how_far_the_vpn_reaches(self):
        from playwright.sync_api import expect
        scope = self.page.locator('#ob-scope')
        self.connected()
        self.show()
        expect(scope).to_contain_text('The browser and most programs go through the VPN. Games and calls may go past it.')
        scope.get_by_role('button', name='Turn on “Entire computer”').click()
        self.until("true")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('start')['device'], True)
        self.connected(device=True)
        self.show()
        expect(scope).to_contain_text('The whole computer goes through the VPN')
        expect(scope.get_by_role('button')).to_have_count(0)
        # Two VPNs break each other, so the whole computer would be refused: the button would be a dead end.
        self.stub.state['truth']['other_vpn'] = True
        self.connected(device=False)
        self.show()
        expect(scope).to_contain_text('Games and calls may go past it')
        expect(scope.get_by_role('button')).to_have_count(0)
        self.stub.state['truth']['other_vpn'] = False
        # Only some sites go through it, or all but some: that is said above, and this line would say something else.
        for rule in (dict(mode='blocked', domains=['example.org']), dict(mode='except', direct_domains=['bank.example'])):
            with self.subTest(**rule):
                self.connected(**rule)
                self.show()
                expect(scope).to_be_hidden()
        # One sentence stands on the page once.
        self.connected(mode='all', code='not_ready')
        self.show()
        hero = self.page.locator('#ob-hero').inner_text()
        self.assertEqual(hero.count('The browser and most programs go through the VPN'), 1, hero)

    def test_a_stronger_protection_does_not_look_complete_while_programs_go_past_it(self):
        from playwright.sync_api import expect
        pair = dict(entry=dict(country='FI'), exit=dict(country='NL'))
        for device, words in ((False, 'Calls in the browser and some programs'), (True, 'Sites see Netherlands, not you')):
            with self.subTest(device=device):
                self.connected(device=device)
                self.stub.state['shield'].update(level='two', now='two', pair=pair)
                self.show()
                expect(self.page.locator('#ob-address-state')).to_contain_text(words)
                self.assertEqual(self.page.evaluate("document.querySelector('#ob-shield').classList.contains('ob-open')"), not device)
                expect(self.page.get_by_role('button', name=words)).to_be_visible()     # A screen reader hears it, not only "button".

    def test_the_whole_computer_is_chosen_before_the_connection(self):
        from playwright.sync_api import expect
        self.show('ways')
        switch = self.page.locator('#ob-device-switch')
        expect(switch).to_have_attribute('aria-checked', 'false')
        switch.click()
        expect(switch).to_have_attribute('aria-checked', 'true')
        self.assertEqual([call['device'] for call in self.saved()], [True])
        self.assertNotIn('start', self.stub.actions())
        expect(self.page.locator('#ob-ways')).to_be_visible()          # Nothing begins, so the page stays where it is.
        # Nothing goes past a connection that is not there.
        self.stub.state['options'].update(device=False, hide_address=True)
        self.show('ways')
        expect(self.page.locator('#ob-device-sub')).to_have_text('Turn on for every program. The system will ask for your password')

    def test_a_refused_password_changes_nothing_for_who_hides_the_address(self):
        from playwright.sync_api import expect
        self.stub.replies['auto.start'] = lambda body: self.stub.job('auto.start', lambda: None, code='device_refused')
        for hides in (True, False):
            with self.subTest(hides=hides):
                self.stub.calls.clear()
                self.stub.state['options'].update(device=True, hide_address=hides)
                self.show()
                self.page.locator('#ob-connect').click()
                message = self.page.locator('#ob-main-message')
                expect(message).to_contain_text('It stays chosen' if hides else 'is chosen again')
                self.assertEqual([call['device'] for call in self.saved() if call.get('device') is False], [] if hides else [False])
                expect(message.get_by_role('button', name='Try again')).to_have_count(int(hides))
                expect(message.get_by_role('button', name='Connect the browser only')).to_be_visible()      # Less is the person's own press.
                if hides:
                    self.stub.calls.clear()
                    message.get_by_role('button', name='Try again').click()
                    self.page.wait_for_timeout(500)
                    self.assertEqual(self.last('auto.start')['action'], 'auto.start')      # Without a key it is the search once more.

    def test_a_browser_that_goes_past_the_vpn_has_one_button(self):
        from playwright.sync_api import expect
        self.connected(sites='direct', system_proxy=False, system_proxy_wanted=False)
        self.show()
        expect(self.page.locator('#ob-headline')).to_have_text('Your browser goes past the VPN')
        expect(self.page.locator('#ob-note')).not_to_contain_text('127.0.0.1')
        expect(self.page.locator('#ob-scope')).to_be_hidden()
        self.page.locator('#ob-past-fix').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('start')['system_proxy'], True)
        self.stub.calls.clear()
        self.show('guard')
        self.page.locator('.pw-guard-now').get_by_role('button', name='Use for the browser and most programs').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.last('start')['system_proxy'], True)
        expect(self.page.locator('#ob-panel')).to_be_hidden()
        # The ports of this very app hold the settings: the same press would fail again.
        self.connected(sites='direct', system_proxy=False, system_proxy_wanted=False, system_proxy_holder='gateway')
        self.show()
        expect(self.page.locator('#ob-note')).to_contain_text('Another part of this app')
        self.page.locator('#ob-past-fix').click()
        expect(self.page.locator('#page-gateway')).to_be_visible()
        # This desktop has no setting that the app could change. The same press would fail for ever, so there is another way.
        self.stub.state['events'] = [dict(at=1, code='system_proxy_failed', reason='system_proxy_unsupported')]
        for device in (True, False):
            with self.subTest(device=device):
                self.stub.calls.clear()
                self.stub.state['capabilities']['device'] = device
                self.connected(sites='direct', system_proxy=False, system_proxy_wanted=False, system_proxy_holder=None)
                self.show()
                expect(self.page.locator('#ob-note')).to_contain_text(f"where you set the address 127.0.0.1:{self.stub.state['session']['port']}")
                expect(self.page.locator('#ob-past-fix')).to_be_visible(visible=device)
                if device:
                    self.page.locator('#ob-past-fix').click()
                    self.page.wait_for_timeout(300)
                    self.assertEqual(self.last('start')['device'], True)
        self.stub.state['events'] = []
        # Whoever sets his programs up himself has no such news.
        self.stub.state['options']['system_proxy'] = False
        self.connected(sites='direct', system_proxy=False, system_proxy_wanted=False)
        self.show()
        expect(self.page.locator('#ob-headline')).to_have_text('Connected, but only for programs you set up yourself')
        expect(self.page.locator('#ob-past-fix')).to_be_hidden()

    def test_a_network_with_a_sign_in_offers_no_other_way(self):
        from playwright.sync_api import expect
        self.stub.state['options']['country'] = 'DE'
        self.stub.state['auto'].update(code='nothing_worked', country=dict(country='DE', known=12, left=3, more=True))
        self.stub.state['session'].update(code='nothing_worked', reason='sign_in_first')
        self.stub.replies['countries'] = dict(ok=True, countries=[dict(country='FI', count=5, own=0, working=3, latency_ms=40)], usual=[], chosen='DE')
        self.show()
        expect(self.page.locator('#ob-headline')).to_have_text('Sign in to the Wi-Fi first')
        expect(self.page.locator('#ob-helps')).to_be_hidden()
        expect(self.page.locator('#ob-tile-country')).to_be_hidden()
        expect(self.page.locator('#ob-again')).to_have_text('Try again')
        self.stub.state['session'].update(reason=None)
        self.show()
        expect(self.page.locator('#ob-headline')).to_have_text('Not yet')
        expect(self.page.locator('#ob-helps')).to_be_visible()

    def test_the_tile_for_sites_opens_their_field(self):
        from playwright.sync_api import expect
        self.connected()
        self.show('ways')
        self.page.locator('#ob-ways').get_by_role('button', name='Set which sites must open').click()
        expect(self.page.locator('#ob-must-list')).to_be_focused()
        names = self.page.locator('#ob-connection button:visible').all_inner_texts()
        self.assertEqual(names.count('Where the connection applies'), 1, names)

    def test_the_simple_view_keeps_the_way_to_everything_else(self):
        from playwright.sync_api import expect
        self.connected()
        self.show()
        self.page.locator('#ob-simple').click()
        expect(self.page.locator('#ob-home-ways')).to_be_visible()
        expect(self.page.locator('#ob-shield')).to_be_visible()
        for gone in ('#ob-home-own', '#ob-home-conf', '#ob-flow', '#ob-check-open'):
            expect(self.page.locator(gone)).to_be_hidden()

    def test_a_real_country_without_a_server_is_not_called_unknown(self):
        from playwright.sync_api import expect
        self.stub.replies['countries'] = dict(ok=True, countries=[dict(country='NL', count=30, own=0, working=8, latency_ms=94)], usual=[], chosen='')
        self.show('countries')
        area = self.page.locator('#ob-countries')
        expect(area).to_contain_text('8 working of 30')
        area.locator('#ob-country-find').fill('malta')
        expect(area).to_contain_text('no server in this country now')
        area.locator('#ob-country-find').fill('zzz')
        expect(area).to_contain_text('Nothing found by this name.')
        area.locator('#ob-country-find').fill('malta')
        area.get_by_role('button', name='I have my own proxy').click()
        expect(self.page.locator('#ob-text')).to_be_visible()

    def test_the_first_question_fits_the_protection(self):
        from playwright.sync_api import expect
        self.stub.state['options'].pop('allow_public')
        self.stub.state['auto']['asked'] = False
        for level, words in (('one', 'The owner sees which sites you open'), ('two', 'neither knows both'), ('sealed', 'does not see which sites you open')):
            with self.subTest(level=level):
                self.stub.state['shield'].update(level=level)
                self.show()
                self.page.locator('#ob-connect').click()
                expect(self.page.locator('#ob-find-risk')).to_contain_text(words)

    def test_one_button_accepts_the_terms_of_sealed_protection(self):
        from playwright.sync_api import expect
        for level, seen in (('sealed', ['ob-warp-accept']), ('one', ['ob-warp-run'])):
            with self.subTest(level=level):
                self.stub.state['shield'].update(level=level)
                self.show('warp')
                expect(self.page.locator('#' + seen[0])).to_be_visible()
                self.assertEqual(self.page.evaluate("['ob-warp-accept', 'ob-warp-run'].filter(id => document.getElementById(id).checkVisibility())"), seen)

    def test_games_say_what_was_measured_and_nothing_else(self):
        from playwright.sync_api import expect
        good = dict(ok=True, delay_ms=26, spread_ms=3, loss_pct=0)
        game = self.stub.state['game']
        game.update(nat=dict(nat_type='cone', udp=True, servers_replied=2, elapsed_ms=420, suitable=True),
                    ping=dict(verdict='unknown', before=good, after=None, delta_ms=None, before_source='live', direct_note=None))
        self.connected()
        self.show('game', 'ru')
        verdict, facts = self.page.locator('#ob-game-nat-verdict'), self.page.locator('#ob-game-ping-facts')
        expect(verdict).to_have_attribute('data-tone', 'warn')         # The server is fine, and games go past it.
        expect(verdict).to_contain_text('игра и голосовой чат могут идти мимо')
        expect(self.page.locator('#ob-game-nat-whole')).to_be_visible()
        expect(self.page.locator('#ob-game-ping-verdict')).to_contain_text('Задержка без VPN сохранена')
        expect(facts).to_contain_text('26 мс')
        expect(facts).not_to_contain_text('Изменение задержки')
        expect(self.page.locator('#ob-game-ping-other')).to_be_hidden()
        # Nobody has answered: nothing was saved.
        game.update(ping=dict(verdict='unknown', before=dict(ok=False, delay_ms=None, spread_ms=None, loss_pct=100), after=None, delta_ms=None,
                              before_source='live', direct_note=None))
        self.show('game', 'ru')
        expect(self.page.locator('#ob-game-ping-verdict')).not_to_contain_text('сохранена')
        # One answer of two is not yet "suits games", and a system that cannot take the whole computer gets no button for it.
        game['nat'].update(nat_type='unknown', servers_replied=1)
        self.show('game', 'ru')
        expect(verdict).to_contain_text('из двух проверочных серверов ответил только один')
        expect(verdict).not_to_contain_text('Сервер подходит')
        expect(self.page.locator('#ob-game-nat-whole')).to_be_visible()
        game['nat'].update(nat_type='cone', servers_replied=2)
        self.stub.state['capabilities']['device'] = False
        self.show('game', 'ru')
        expect(verdict).to_have_attribute('data-tone', 'warn')
        expect(verdict).to_contain_text('Игры и звонки могут идти мимо')
        expect(verdict).not_to_contain_text('Включите')
        expect(self.page.locator('#ob-game-nat-whole')).to_be_hidden()
        self.stub.state['capabilities']['device'] = True
        game.update(ping=dict(verdict='worse', before=None, after=dict(ok=True, delay_ms=118, spread_ms=None, loss_pct=6), delta_ms=92,
                              before_source='none', direct_note='device'))
        self.connected(device=True)
        self.show('game', 'ru')
        expect(verdict).to_have_attribute('data-tone', 'good')
        expect(self.page.locator('#ob-game-nat-whole')).to_be_hidden()
        expect(facts).to_contain_text('+92 мс')
        expect(facts).to_contain_text('прошлого замера нет')
        self.assertNotIn(' ms', facts.inner_text())
        self.page.locator('#ob-game-ping-other').click()
        expect(self.page.locator('#ob-countries')).to_be_visible()

    def test_a_site_that_opens_past_the_vpn_blames_the_server(self):
        from playwright.sync_api import expect
        self.stub.do_diagnose = lambda body: self.stub.job('diagnose', lambda: None, dict(code='ok', confidence='high', evidence=[], advice=[]))
        for on in (True, False):
            with self.subTest(on=on):
                if on:
                    self.connected()
                else:
                    self.stub.state['session'].update(running=False, phase='stopped', current=None)
                self.show('why')
                self.page.locator('#ob-host').fill('example.org')
                self.page.keyboard.press('Enter')
                answer = self.page.locator('#ob-why-result')
                expect(answer).to_contain_text('Without the VPN this site opens' if on else 'The site opens from here')
                expect(answer.get_by_role('button', name='Another server')).to_have_count(int(on))

    def test_the_repair_offers_to_disconnect_first(self):
        from playwright.sync_api import expect
        self.connected()
        self.stub.do_repair_inspect = lambda body: self.stub.job('repair.inspect', lambda: None, dict(rows=[], blocked='protected', conflicts=False))
        self.show('repair')
        expect(self.page.locator('#ob-repair-code')).to_be_hidden()    # Folded: it is for one system only.
        self.page.locator('#ob-repair-inspect').click()
        self.page.locator('#ob-repair-list').get_by_role('button', name='Disconnect').click()
        self.page.wait_for_timeout(400)
        self.assertIn('stop', self.stub.actions())

    def test_a_password_warning_only_for_a_server_of_ones_own(self):
        from playwright.sync_api import expect
        self.connected()
        self.show('handoff')
        expect(self.page.locator('#ob-handoff-key')).to_be_visible()
        expect(self.page.locator('#ob-handoff-stays')).to_be_hidden()
        self.stub.state['nodes'][0]['source'] = 'personal'
        self.show('handoff')
        expect(self.page.locator('#ob-handoff-stays')).to_be_visible()

    def test_a_key_of_hysteria_by_its_short_name_is_a_key(self):
        from playwright.sync_api import expect
        self.show('more-keys')
        for line, kind in (*((f'{name}://pass@friend.example.org:443#One', 'a server') for name in ('hy2', 'wg', 'anytls', 'mierus')), ('203.0.113.5:8080:login:pass', 'a proxy')):
            with self.subTest(line=line):
                self.page.locator('#ob-text').fill(line)
                expect(self.page.locator('#ob-paste-found')).to_contain_text(kind)

    def test_a_server_that_was_never_set_up_is_named_so(self):
        from playwright.sync_api import expect
        self.stub.do_server_status = lambda body: dict(ok=False, code='plan_not_found')
        self.show('own')
        self.page.locator('#ob-own-status').click()
        expect(self.page.locator('#ob-own-message')).to_contain_text('has not set this server up yet')

    def test_a_server_added_while_connected_is_one_press_away(self):
        from playwright.sync_api import expect
        self.connected()
        self.show('more-keys')
        self.page.locator('#ob-text').fill('hy2://pass@friend.example.org:443#One')
        self.page.locator('#ob-add-run').click()
        self.page.get_by_role('button', name='My servers', exact=True).first.click()
        expect(self.page.locator('#ob-keys')).to_be_visible()

    def test_the_phone_gets_the_server_that_was_just_set_up(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [ui.node(1, name='Of a friend', last=ui.passed(30))]
        self.stub.do_server_install = lambda body: self.stub.job('server.install', lambda: self.stub.state['nodes'].append(
            ui.node(700, name='My server', last=ui.passed(40))), dict(nodes=1, ids=[ui.node(700)['id']]))
        self.show('own')
        self.page.evaluate("document.querySelector('#ob-own-install').closest('[hidden]')?.removeAttribute('hidden')")
        self.page.locator('#ob-own-install').evaluate('item => { item.disabled = false; item.click(); }')
        self.page.locator('#ob-own-message').get_by_role('button', name='phone').click()
        expect(self.page.locator('#ob-phone-key')).to_have_value(ui.node(700)['id'])

    def test_a_cut_download_goes_on(self):
        from playwright.sync_api import expect
        self.stub.state['core'] = dict(self.stub.state['core'], installed=False, download_bytes=14_000_000)
        self.stub.replies['auto.start'] = lambda body: self.stub.job('auto.start', lambda: None, code='download_failed')
        self.show()
        self.page.locator('#ob-connect').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('the download goes on from there')
        expect(self.page.locator('#ob-again')).to_be_visible()

    def test_the_first_step_with_the_keyboard_leaves_no_empty_frame(self):
        """The focus goes to a heading that only screen readers hear. The ring around it was an empty box on the first page."""
        drawn = "(c => c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some(Boolean))(document.querySelector('.pw-focus-canvas'))"
        self.stub.state['auto']['asked'] = False
        self.page.goto(self.url)
        self.page.locator('#first-run-unblock').wait_for()
        self.page.keyboard.press('Tab')
        self.page.wait_for_timeout(500)
        self.assertTrue(self.page.evaluate(drawn))                     # A button keeps its ring.
        self.page.locator('#first-run-unblock').focus()
        self.page.keyboard.press('Enter')
        self.until("document.activeElement.closest('.ob-sr') !== null")
        self.page.wait_for_timeout(700)
        self.assertFalse(self.page.evaluate(drawn))

    def test_the_search_understands_what_people_call_things(self):
        """Before the page with all tools was opened once, the finder did not know what this system can do."""
        self.stub.state['networks'] = dict(known=[], current=None)
        self.stub.state['options'].update(strange_on=False, home_off=False, site_countries={})
        wanted = dict(
            en={'entire computer': 'Entire computer', 'hotel': 'Unfamiliar networks', 'laptop': 'Pass on the app', 'family': 'Connect a phone',
                'voice chat': 'For games', 'always hide': 'Always hide my address', 'samsung': 'TV and console', 'not working': 'How it works'},
            ru={'весь компьютер': 'Весь компьютер', 'гостиница': 'Чужие сети', 'ноутбук': 'Передать приложение', 'семья': 'Подключить телефон',
                'голосовой чат': 'Для игр', 'голос': 'Для игр', 'всегда скрывать': 'Всегда скрывать мой адрес', 'закрытая защита': 'Двойная защита',
                'справка': 'Как это работает'})
        for lang, words in wanted.items():
            self.show(lang=lang)
            self.page.keyboard.press('Control+k')
            self.until("typeof toolFacts === 'undefined' || toolFacts.device")
            for word, title in words.items():
                with self.subTest(lang=lang, word=word):
                    self.page.locator('#tool-finder-query').fill(word)
                    self.page.wait_for_timeout(60)
                    self.assertIn(title, self.page.locator('#tool-finder-results button > span:first-child').all_inner_texts()[:3])
            self.page.locator('#tool-finder-query').fill('семья' if lang == 'ru' else 'help a friend')
            self.page.wait_for_timeout(60)
            self.assertIn('Близкие' if lang == 'ru' else 'Family and friends',
                          self.page.locator('#tool-finder-results button > span:first-child').all_inner_texts())

    def test_the_page_with_help_begins_with_the_questions(self):
        self.show(tab='help')
        self.page.locator('#help-tree .faq-item').first.wait_for()
        tops = self.page.evaluate("['#help-tree', '.help-hero-banner', '#version-settings'].map(one => document.querySelector(one).getBoundingClientRect().top)")
        self.assertEqual(tops, sorted(tops))


class TrayOfTheVpn(unittest.TestCase):
    def test_who_uses_only_the_vpn_reads_nothing_about_the_check_of_proxies(self):
        from proxy_workbench.desktop import tray
        internet = dict(phase='stopped', ready=True, failed=False, stopping=False)

        def labels(available=0, running=False, internet=internet, job=None):
            run = dict(running=running, phase='scanning' if running else 'idle', progress={}, error=None, job=job or {})
            status = dict(language='en', run=run, url='http://127.0.0.1/', available_version=None, platform={}, vault=dict(state='ready'), migration=None,
                          headline='Checking' if running else '12 ready' if available else tray.words('en')('idle'),
                          pool=dict(available=available, total=available, in_use=0, expired=0), gateway=dict(lan=False), open_internet=internet,
                          autostart=dict(supported=True, enabled=False))
            return [item.get('label', '') for item in tray.tray_menu(status)]
        say = tray.words('en')
        check = {say('checkStart'), say('checkPause'), say('pool', count=0), say('idle')}
        self.assertEqual(check & set(labels()), set())
        self.assertIn(say('internetConnect'), labels())
        for other in (dict(running=True), dict(available=12), dict(internet=None), dict(job=dict(exit_code=0))):    # The last one found nothing.
            with self.subTest(**other):
                self.assertIn(say('checkStart'), labels(**other))


if __name__ == '__main__':
    unittest.main()
