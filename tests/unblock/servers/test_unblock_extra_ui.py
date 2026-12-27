"""The settings of the page Internet that go on working after the page is closed: notices, programs, ads."""
from tests.unblock.servers.test_unblock_ui import Desktop as Browser, node, passed


class ExtraTests(Browser):
    """The tests of the base class run in their own module."""

    def open_routes(self, **options):
        self.stub.state['auto'] = dict(asked=False, running=False, steps=[], code=None)
        self.stub.state['nodes'] = [node(1, last=passed(80))]
        self.stub.state['options'] = dict(mode='all', device=False, tell_lost=True) | options
        self.open()
        self.page.goto(self.url + '?ob=routes#unblock')
        self.until("document.querySelector('#ob-panel').open")

    def test_the_notice_about_a_lost_connection_is_a_choice(self):
        from playwright.sync_api import expect
        self.open_routes()
        box = self.page.locator('#ob-tell')
        expect(box).to_be_checked()
        box.uncheck()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_have_text('Saved.')
        self.assertIs(self.last('save_options')['tell_lost'], False)

    def networks(self, here, *marked, waits=False):
        self.stub.state['networks'] = dict(here=here, waits=waits, marked=[
            dict(id=f'{number} 2026-12-25', number=number, day='2026-12-25', here=now) for number, now in marked])

    def test_the_vpn_in_unfamiliar_networks_is_a_choice_and_saved_at_once(self):
        from playwright.sync_api import expect
        self.networks(None)

        def save(body):
            self.stub.state['options'].update({name: value for name, value in body.items() if name != 'action'})
            return dict(ok=True)

        def answer(action, *now, **more):
            self.stub.replies[action] = lambda body: self.stub.job(action, lambda: self.networks(*now, **more))
        self.stub.replies['save_options'] = save
        answer('networks.look', 'strange', waits=True)
        answer('networks.mine', 'mine', (1, True))
        answer('networks.forget', 'strange')
        self.open_routes(strange_on=False, home_off=False)
        box = self.page.locator('#ob-networks')
        expect(box.locator('#ob-networks-on')).not_to_be_checked()
        expect(box.locator('#ob-networks-more')).to_be_hidden()
        box.locator('#ob-networks-on').check()
        self.assertEqual(self.last('save_options'), dict(action='save_options', strange_on=True))
        expect(box.locator('#ob-networks-here')).to_contain_text('Here you turn the VPN on yourself')
        box.get_by_role('button', name='This network is mine').click()
        expect(box.locator('li')).to_contain_text('you are here')
        expect(box.locator('#ob-networks-here')).to_contain_text('your own network')
        expect(box.locator('#ob-networks-mine')).to_be_hidden()
        box.locator('#ob-networks-home').check()
        self.assertEqual(self.last('save_options'), dict(action='save_options', home_off=True))
        expect(box.locator('#ob-networks-home')).to_be_checked()
        box.locator('li').get_by_role('button').click()
        expect(box.locator('li')).to_have_count(0)
        self.assertEqual(self.last('networks.forget')['id'], '1 2026-12-25')

    def test_a_network_that_cannot_be_marked_says_why(self):
        from playwright.sync_api import expect
        self.networks('strange')
        self.stub.replies['networks.mine'] = lambda body: self.stub.job('networks.mine', lambda: None, code='sign_in_first')
        self.open_routes(strange_on=True, home_off=False)
        self.page.locator('#ob-networks-mine').click()
        expect(self.page.locator('#ob-networks-message')).to_have_text('First sign in to this Wi-Fi in the browser.')
        self.networks('unclear')
        expect(self.page.locator('#ob-networks-mine')).to_be_hidden()

    def test_an_older_service_shows_no_such_choice(self):
        from playwright.sync_api import expect
        self.open_routes()
        expect(self.page.locator('#ob-networks')).to_be_hidden()

    def rules(self, *paths, **changes):
        self.stub.state['saved'] = dict(address_link=False, cloud=[], programs={}, rules=dict(
            dict(names=0, waits=None, programs=[dict(path=path, name=path.rsplit('/')[-1], found=path != '/gone') for path in paths]), **changes))

    def test_a_program_is_chosen_and_removed(self):
        from playwright.sync_api import expect
        self.rules()
        self.stub.replies['programs.choose'] = lambda body: self.stub.job('programs.choose', lambda: None, dict(path='/opt/bank'))
        self.stub.replies['save_options'] = lambda body: self.rules(*body['direct_apps']) or dict(ok=True)
        self.open_routes()
        box = self.page.locator('#ob-programs')
        expect(box).to_contain_text('sites see your address')
        box.get_by_role('button', name='Choose a program').click()
        expect(box.locator('li')).to_have_count(1)
        expect(box.locator('li')).to_contain_text('/opt/bank')
        expect(self.page.locator('#ob-programs-message')).to_have_text('Saved.')
        self.assertEqual(self.last('programs.choose')['program'], 'direct')
        self.assertEqual(self.last('save_options'), dict(action='save_options', direct_apps=['/opt/bank']))
        box.get_by_role('button', name='Remove').click()
        expect(box.locator('li')).to_have_count(0)
        self.assertEqual(self.last('save_options')['direct_apps'], [])

    def test_the_list_of_programs_says_when_it_does_not_count(self):
        from playwright.sync_api import expect
        for waits, paths, text, button in (('system', (), 'This Mac does not tell programs apart', False),
                                           ('hide', ('/gone',), 'Always hide my address', True),
                                           ('chain', ('/gone',), 'double protection is on', True)):
            self.rules(*paths, waits=waits)
            self.open_routes()
            expect(self.page.locator('#ob-programs-wait')).to_contain_text(text)
            expect(self.page.locator('#ob-programs-add')).to_be_visible(visible=button)
            if paths:
                expect(self.page.locator('#ob-programs-list')).to_contain_text('not found')
                expect(self.page.locator('#ob-programs-hint')).to_be_hidden()     # They do not go directly now.

    def test_only_apps_mode_switch_hint_tun_notice_empty_button_and_macos(self):
        from playwright.sync_api import expect
        self.rules(apps_mode='direct', waits=None)
        self.stub.replies['save_options'] = lambda body: (
            self.stub.state['options'].update(body)
            or self.rules(*self.stub.state['options'].get('direct_apps', []),
                          apps_mode=self.stub.state['options'].get('apps_mode', 'direct'))
            or dict(ok=True)
        )
        self.open_routes(apps_mode='direct', direct_apps=[], device=False)
        box = self.page.locator('#ob-programs')
        # Two choices are visible on Windows/Linux.
        only_radio = box.get_by_role('radio', name='Only these programs through the VPN')
        direct_radio = box.get_by_role('radio', name='These programs without the VPN')
        expect(direct_radio).to_be_checked()
        only_radio.check()
        expect(self.page.locator('#ob-programs-message')).to_have_text('Saved.')
        self.assertEqual(self.last('save_options'), dict(action='save_options', apps_mode='only'))
        # One-line explanation and empty-list notice + TUN requirement notice.
        expect(self.page.locator('#ob-programs-hint')).to_contain_text('including its DNS')
        # A program that is not recognised is not on the list then, and must not be promised a hidden address.
        self.assertNotIn('stays hidden', self.page.locator('#ob-programs-linux').inner_text())
        expect(self.page.locator('#ob-programs-wait')).to_contain_text('Add at least one program')
        expect(self.page.locator('#ob-programs-device')).to_contain_text('Whole computer, every program (VPN)')
        expect(self.page.locator('#ob-programs-turn-device')).to_be_visible()
        # Home screen keeps Connect disabled and says what is missing.
        self.page.goto(self.url + '#unblock')
        self.until("!document.querySelector('#ob-panel').open")
        expect(self.page.locator('#ob-connect')).to_be_disabled()
        expect(self.page.locator('#ob-note')).to_contain_text('Only these programs through the VPN')
        # Turning on whole computer mode from the programs section saves device=True and hides the warning.
        self.page.goto(self.url + '?ob=routes#unblock')
        self.until("document.querySelector('#ob-panel').open")
        self.page.locator('#ob-programs-turn-device').click()
        expect(self.page.locator('#ob-programs-device')).to_be_hidden()
        self.assertEqual(self.last('save_options'), dict(action='save_options', device=True))
        # macOS hides the choice completely.
        self.rules(apps_mode='only', waits='system')
        self.open_routes(apps_mode='only', direct_apps=[], device=False)
        expect(self.page.locator('#ob-programs-mode')).to_be_hidden()
        expect(self.page.locator('#ob-programs-device')).to_be_hidden()
        expect(self.page.locator('#ob-programs-wait')).to_contain_text('This Mac does not tell programs apart')

    def test_ads_are_blocked_only_with_a_list(self):
        from playwright.sync_api import expect
        self.rules()
        self.stub.replies['ads.block'] = lambda body: self.stub.job('ads.block', lambda: None, code='subscription_failed')
        self.open_routes(block_ads=False)
        self.page.goto(self.url + '?ob=ways#unblock')
        switch = self.page.get_by_role('switch', name='Block ads and trackers')
        expect(switch).to_have_attribute('aria-checked', 'false')
        switch.click()
        expect(self.page.locator('#ob-ads-message')).to_contain_text('The list did not load. Connect and try again.')
        expect(switch).to_have_attribute('aria-checked', 'false')
        self.stub.replies['ads.block'] = lambda body: self.stub.job(
            'ads.block', lambda: self.stub.state['options'].update(block_ads=body['enabled']), dict(names=5))
        switch.click()
        expect(switch).to_have_attribute('aria-busy', 'false')
        expect(switch).to_have_attribute('aria-checked', 'true')
        self.assertEqual(self.last('ads.block'), dict(action='ads.block', enabled=True))
        switch.click()
        expect(switch).to_have_attribute('aria-checked', 'false')

    def test_a_page_that_is_opened_again_knows_that_the_list_is_on_its_way(self):
        from playwright.sync_api import expect
        self.rules()
        self.open_routes(block_ads=False)
        self.stub.steps = 10_000                                # The download does not end in this test.
        self.stub.job('ads.block', lambda: None)
        self.page.goto(self.url + '?ob=ways#unblock')
        switch = self.page.get_by_role('switch', name='Block ads and trackers')
        expect(switch).to_have_attribute('aria-busy', 'true')
        expect(self.page.locator('#ob-ads-hint')).to_have_text('Downloading the list…')
        switch.click()
        self.assertNotIn('ads.block', self.stub.actions())

    def test_a_search_without_the_avoided_countries_names_the_reason_and_the_way_out(self):
        from playwright.sync_api import expect
        self.stub.replies['save_options'] = lambda body: self.stub.state['options'].update(body) or dict(ok=True)
        self.stub.state['nodes'] = []
        self.stub.state['core'].update(installed=True)
        self.stub.state['options'] = dict(mode='all', device=False, allow_public=True, country='', avoid_countries=['FR'])
        self.stub.state['auto'] = dict(asked=True, running=False, code='nothing_worked', network='open', steps=[])
        self.stub.state['session'].update(phase='stopped', code='nothing_worked', reason='countries_avoided')
        self.open()
        expect(self.page.locator('#ob-note')).to_have_text('No working server was found outside the countries you chose to avoid.')
        expect(self.page.locator('#ob-help-network')).to_be_hidden()
        self.page.locator('#ob-help-avoid').click()
        self.page.locator('#ob-avoid-list button').first.click()
        self.page.locator('#ob-avoid-done').click()
        self.until("!document.querySelector('#ob-panel').open")
        expect(self.page.locator('#ob-again')).to_be_visible()
        self.assertEqual(self.last('save_options'), dict(action='save_options', avoid_countries=[]))
        self.stub.state['session'].update(reason=None)          # Nothing was left out: the list is not blamed.
        self.open()
        expect(self.page.locator('#ob-help-avoid')).to_be_hidden()
        expect(self.page.locator('#ob-help-network')).to_be_visible()

    def test_countries_to_avoid_are_marked_and_saved_on_the_way_out(self):
        from playwright.sync_api import expect
        self.stub.replies['countries'] = dict(ok=True, countries=[], usual=['NL'], chosen='')
        self.stub.replies['save_options'] = lambda body: self.stub.state['options'].update(body) or dict(ok=True)
        self.open_routes(avoid_countries=['FR'])
        self.page.goto(self.url + '?ob=countries#unblock')
        row = self.page.locator('#ob-avoid-open')
        expect(row.locator('.badge')).to_have_text('1')
        row.click()
        rows = self.page.locator('#ob-avoid-list button')
        expect(rows.first).to_contain_text('France')
        expect(rows.first).to_have_attribute('aria-pressed', 'true')
        self.page.locator('#ob-avoid-find').fill('japan')
        expect(rows).to_have_count(1)
        rows.click()
        expect(rows).to_have_attribute('aria-pressed', 'true')
        self.page.locator('#ob-avoid-find').fill('no such place')
        expect(self.page.locator('#ob-avoid-none')).to_be_visible()
        self.assertNotIn('save_options', self.stub.actions())       # One change, not one for each mark.
        self.page.locator('#ob-avoid-done').click()
        expect(self.page.locator('#ob-panel-title')).to_have_text('Countries')
        expect(row.locator('.badge')).to_have_text('2')
        self.assertEqual(self.last('save_options'), dict(action='save_options', avoid_countries=['FR', 'JP']))


for name in [name for name in dir(Browser) if name.startswith('test_')]:
    setattr(ExtraTests, name, None)         # Only the tests of this file.
del Browser
