"""The page "Protection" and its line on the main page, against the stub of the Internet tab."""
import os
from pathlib import Path
import unittest

from tests.unblock.servers import test_unblock_ui as base


PAIR = dict(id='a:b', latency_ms=240, entry=dict(country='PL', own=False, name=None), exit=dict(country='JP', own=False, name=None))
PLACES = [dict(country=code, count=9, behind=3) for code in ('PL', 'JP', 'NL', 'DE')]
#: A folder for pictures of every state in both languages, when somebody wants to look at them.
PICTURES = os.environ.get('PROXY_WORKBENCH_TEST_PICTURES')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME'), 'needs Playwright and Chrome')
class ShieldTests(base.Desktop):
    """Only the tests of this file: the ones of the tab run with their own module."""

    def shielded(self, level='one', now=None, *, options=None, **changes):
        state = self.stub.state
        state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        state['core'].update(installed=True)
        state['options'] = dict(dict(country='', must_open=[], device=False, allow_public=True, shield=level, use_warp=False, checked_only=False), **(options or {}))
        state['shield'] = dict(dict(level=level, now=now, pair=PAIR if now in ('two', 'sealed') else None, spare=2 if now in ('two', 'sealed') else 0, proving=False,
                                    stage=None, done=0, total=0, entry_country='', own_place='', own=0, tor=False,
                                    warp=dict(consent=bool(state['options'].get('use_warp')), registered=False, via_server=False, direct=False)), **changes)
        self.stub.replies['shield.places'] = dict(ok=True, places=PLACES)

        def save(body):
            state['options'].update({key: value for key, value in body.items() if key != 'action'})
            for name in ('entry_country', 'own_place'):
                state['shield'][name] = body.get(name, state['shield'][name])
            state['shield']['level'] = body.get('shield', state['shield']['level'])
            if 'use_warp' in body:
                state['shield']['warp']['consent'] = bool(body['use_warp'])
            return dict(ok=True)
        self.stub.replies['save_options'] = save

        def start(body):
            def done():
                self.connect(state['shield']['level'])
            return self.stub.job('auto.start', done, dict(way='sealed' if state['shield']['level'] == 'sealed' else 'double'))
        self.stub.replies['auto.start'] = start
        if now:
            self.connect(now)

    def connect(self, now):
        self.stub.connected()
        self.stub.state['session'].update(way='sealed' if now == 'sealed' else 'double' if now == 'two' else 'public', mode='all', sites='connection', address_hidden=True, since=1,
                                          current=dict(id='p', name='Free VIP', latency_ms=240, source='public', tool=None, country='JP', identity='checked'))
        self.stub.state['shield'].update(now=now, pair=PAIR if now in ('two', 'sealed') else None, spare=2 if now in ('two', 'sealed') else 0)

    def guard(self):
        line = self.page.locator('#ob-level')
        if line.is_visible():
            line.click()
        else:                                                   # The usual protection has no line on the start page.
            self.page.locator('#ob-home-ways').click()
            self.page.locator('#ob-ways [data-ob-open=guard]').click()
        self.until("document.querySelector('#ob-panel').open")
        return self.page.locator('#ob-guard')

    def test_the_choice_is_saved_before_anything_starts(self):
        from playwright.sync_api import expect
        self.shielded()
        self.open()
        expect(self.page.locator('#ob-home-ways')).to_be_visible()
        expect(self.page.locator('#ob-level')).to_be_hidden()    # Nothing out of the ordinary, so nothing is said.
        area = self.guard()
        expect(area.get_by_role('radio')).to_have_count(4)
        expect(area.locator('#ob-guard-one')).to_have_attribute('aria-checked', 'true')
        expect(area.locator('#ob-guard-sealed')).to_have_attribute('aria-checked', 'false')
        expect(area.locator('#ob-guard-tor')).to_be_disabled()
        expect(area.locator('#ob-guard-pair')).to_be_hidden()
        area.locator('#ob-guard-two').click()
        expect(area.locator('#ob-guard-two')).to_have_attribute('aria-checked', 'true')
        self.assertEqual(self.last('save_options'), dict(action='save_options', shield='two'))
        self.assertNotIn('auto.start', self.stub.actions(), 'nothing runs yet, so the round button stays the one that starts')
        self.page.keyboard.press('Escape')
        expect(self.page.locator('#ob-level')).to_have_text('Protection: double')

    def test_both_flags_and_the_way_are_shown_while_connected(self):
        from playwright.sync_api import expect
        self.shielded('two', 'two')
        self.open()
        expect(self.page.locator('#ob-level')).to_have_text('Double protection: Poland → Japan')
        expect(self.page.locator('#ob-route .ob-sphere svg')).to_have_count(2)
        expect(self.page.locator('#ob-public-mark')).to_have_text('Double')
        expect(self.page.locator('#ob-public-mark')).to_have_class('badge warn')        # Two servers of strangers.
        expect(self.page.locator('#ob-place')).to_be_hidden()
        expect(self.page.locator('#ob-tile-country')).to_be_visible()
        # Calls and some programs still go past the two servers. Only the whole computer makes the shield green.
        expect(self.page.locator('#ob-address-state')).to_contain_text('Calls in the browser and some programs go past the connection')
        self.stub.state['session'].update(device=True)
        expect(self.page.locator('#ob-address-state')).to_have_text('Sites see Japan, not you')
        moving = "getComputedStyle(document.querySelector('#ob-route i')).animationName"
        self.assertEqual(self.page.evaluate(moving), 'ob-travel')
        self.page.emulate_media(reduced_motion='reduce')
        self.assertEqual(self.page.evaluate(moving), 'none')

    def proving(self, running):
        """Two servers carry the traffic, and nobody has looked at them in use yet."""
        self.shielded('two', 'two')
        self.stub.state['shield'].update(now=None, pair=None, spare=0, proving=True)
        self.stub.state['session'].update(address_hidden=None)
        self.stub.state['auto'].update(running=running, steps=[dict(way='double', state='trying', code=None)] if running else [])

    def test_before_the_proof_nothing_is_claimed(self):
        from playwright.sync_api import expect
        self.proving(True)
        self.open()
        self.until("document.querySelector('#ob-hero').dataset.lens === 'searching'")
        expect(self.page.locator('#ob-headline')).not_to_have_text('You are connected')
        self.proving(False)                     # Another pair of the core has taken over.
        self.page.reload()
        expect(self.page.locator('#ob-level')).to_have_text('Checking this pair of servers…')
        for name in ('place', 'shield', 'route'):
            expect(self.page.locator('#ob-' + name)).to_be_hidden()

    def test_a_chain_by_hand_is_not_called_double(self):
        from playwright.sync_api import expect
        for level in ('two', 'one'):
            self.shielded(level, 'two')
            self.stub.state['session'].update(way='chain')
            self.stub.state['shield'].update(now='chain', pair=None, spare=0, proving=False)
            self.open() if level == 'two' else self.page.reload()
            expect(self.page.locator('#ob-level')).to_have_text('Through your own chain of servers. The app has not checked it as a pair')
            expect(self.page.locator('#ob-level')).to_have_class('ob-level ob-open' if level == 'two' else 'ob-level')

    def test_a_second_server_that_may_know_the_address_is_named_so(self):
        from playwright.sync_api import expect
        self.shielded('two', 'two')
        self.stub.state['shield'].update(pair=dict(PAIR, met=True))
        self.open()
        expect(self.page.locator('#ob-note')).to_contain_text('may have seen your address')
        expect(self.guard().locator('#ob-guard-spare')).to_contain_text('may have seen your address')

    def test_a_change_while_connected_starts_the_search_and_a_weaker_state_is_told(self):
        from playwright.sync_api import expect
        self.shielded('one', 'one')
        self.open()
        self.guard().locator('#ob-guard-two').click()
        expect(self.page.locator('#ob-level')).to_have_text('Double protection: Poland → Japan', timeout=15000)
        self.assertNotIn('stop', self.stub.actions(), 'the old way works until the new one is there')
        self.connect('one')
        self.page.reload()
        expect(self.page.locator('#ob-level')).to_have_text('Only one server so far, not what you chose')
        expect(self.page.locator('#ob-level')).to_have_class('ob-level ob-open')

    def test_strangers_need_the_yes_first(self):
        from playwright.sync_api import expect
        self.shielded(options=dict(allow_public=False))
        self.stub.state['auto']['asked'] = False
        self.open()
        self.guard().locator('#ob-guard-two').click()
        expect(self.page.locator('#ob-find')).to_be_visible()
        self.assertNotIn('auto.start', self.stub.actions())
        self.page.locator('#ob-find-agree').click()
        expect(self.page.locator('#ob-level')).to_have_text('Double protection: Poland → Japan', timeout=15000)
        self.assertIs(self.last('auto.start')['allow_public'], True)

    def test_no_pair_asks_and_never_takes_one_server_itself(self):
        from playwright.sync_api import expect
        self.shielded('two')
        self.stub.state['auto'].update(code='no_pair', steps=[dict(way='double', state='failed', code='no_pair')])
        self.stub.state['session'].update(code='no_pair')
        self.open()
        expect(self.page.locator('#ob-note')).to_contain_text('No double protection yet')
        one = self.page.locator('#ob-level-one')
        expect(one).to_have_text('Connect through one server')
        self.assertEqual([name for name in self.stub.actions() if name in ('start', 'auto.start')], [])
        one.click()
        self.until("document.querySelector('#ob-hero').dataset.phase === 'connected'")
        self.assertEqual(self.last('save_options'), dict(action='save_options', shield='one'))
        # Whoever always hides the address is not asked at all.
        self.shielded('two', options=dict(hide_address=True))
        self.stub.state['auto'].update(code='no_pair', steps=[])
        self.stub.state['session'].update(running=False, phase='stopped', code='no_pair', current=None)
        self.page.reload()
        expect(self.page.locator('#ob-note')).to_contain_text('No double protection yet')
        expect(one).to_be_hidden()

    def test_the_pair_can_be_changed(self):
        from playwright.sync_api import expect
        self.shielded('two', 'two', own=1)
        self.stub.replies['shield.other'] = lambda body: self.stub.job('shield.other', lambda: None, None, 'no_pair')
        self.open()
        area = self.guard()
        expect(area.locator('#ob-guard-now-text')).to_have_text('Double protection: Poland → Japan')
        expect(area.locator('#ob-guard-spare')).to_have_text('Spare pairs: 2.')
        area.locator('#ob-guard-more > summary').click()
        area.locator('#ob-guard-exit').select_option('NL')
        self.until("!document.querySelector('#ob-panel').open")
        self.assertEqual(self.last('save_options'), dict(action='save_options', country='NL'))
        self.guard()
        self.assertNotIn('NL', area.locator('#ob-guard-entry option').evaluate_all('rows => rows.map(row => row.value)'), 'two countries, not one')
        area.locator('#ob-guard-own-place').select_option('exit')
        self.until("!document.querySelector('#ob-panel').open")
        self.assertEqual(self.last('save_options'), dict(action='save_options', own_place='exit'))
        self.guard()
        area.locator('#ob-guard-other').click()
        expect(self.page.locator('#ob-guard-message')).to_contain_text('There is no other pair now')
        self.assertIn('shield.other', self.stub.actions())

    def test_a_closed_connection_has_a_way_out(self):
        from playwright.sync_api import expect
        for device, text in ((False, 'The app looks for a new pair'), (True, 'press “Disconnect: sites will see your address”, then Connect')):
            self.shielded('two', 'two', options=dict(device=device, hide_address=True))
            self.stub.state['session'].update(phase='blocked', way=None, code='no_pair', current=None, sites='closed', kill_switch=True)
            self.stub.state['shield'].update(now=None, pair=None, walled=device)     # Inside a closed card nothing can be tested.
            self.stub.state['auto'].update(code='no_pair')
            self.open() if not device else self.page.reload()
            expect(self.page.locator('#ob-note')).to_contain_text(text)
            expect(self.page.locator('#ob-level-one')).to_be_hidden()
            expect(self.page.locator('#ob-again')).to_be_visible(visible=not device)
        self.page.locator('#ob-open-anyway').click()             # The same way out as from every closed connection.
        self.page.wait_for_function("() => document.querySelector('#ob-open-anyway').hidden")
        self.assertIn('stop', self.stub.actions())

    def test_a_single_own_server_is_refused_in_words(self):
        from playwright.sync_api import expect
        self.shielded('two', 'two')
        self.stub.state['nodes'] = [dict(id='mine', name='My server', source='personal', enabled=True, type='trojan', country='DE', last=dict(ok=True, latency_ms=50, code=None))]
        self.stub.replies['select'] = dict(ok=False, code='shield_on')
        self.stub.replies['countries'] = dict(ok=True, countries=[], usual=['DE'])
        self.open()
        self.page.locator('#ob-tile-country').click()
        self.page.locator('#ob-country-lists button', has_text='My server').click()
        expect(self.page.locator('#ob-guard-message')).to_contain_text('A stronger protection is chosen')
        expect(self.page.locator('#ob-guard-one')).to_be_visible()

    def test_without_the_yes_the_page_says_what_is_missing(self):
        from playwright.sync_api import expect
        self.shielded('two', options=dict(allow_public=False))
        self.stub.state['auto'].update(code='public_nodes_need_consent', steps=[dict(way='double', state='failed', code='public_nodes_need_consent')])
        self.stub.state['session'].update(code='public_nodes_need_consent')
        self.open()
        expect(self.page.locator('#ob-note')).to_contain_text('Double protection needs two servers')
        self.page.locator('#ob-again').click()
        expect(self.page.locator('#ob-find')).to_be_visible()
        self.assertNotIn('auto.start', self.stub.actions())

    def test_sealed_requires_terms_consent_never_auto_ticked(self):
        from playwright.sync_api import expect
        self.shielded('one', 'one', options=dict(use_warp=False))
        self.open()
        area = self.guard()
        area.locator('#ob-guard-sealed').click()
        expect(self.page.locator('#ob-warp')).to_be_visible()
        expect(self.page.locator('#ob-warp-agree')).not_to_be_checked()
        expect(self.page.locator('#ob-warp-accept')).to_be_visible()
        expect(self.page.locator('#ob-warp-accept')).to_be_disabled()
        expect(self.page.locator('#ob-warp-sealed-hint')).to_be_visible()
        self.assertEqual(self.last('save_options'), dict(action='save_options', shield='sealed'))
        self.assertNotIn('auto.start', self.stub.actions())
        self.page.locator('#ob-warp-agree').check()
        expect(self.page.locator('#ob-warp-accept')).to_be_enabled()
        self.page.locator('#ob-warp-accept').click()
        expect(self.page.locator('#ob-level')).to_have_text('Sealed protection: Poland → Japan (Cloudflare)', timeout=15000)
        self.assertTrue(self.stub.state['options']['use_warp'])

    def test_sealed_direct_key_warns_and_offers_reregister(self):
        from playwright.sync_api import expect
        self.shielded('sealed', 'sealed', options=dict(use_warp=True),
                      warp=dict(consent=True, registered=True, via_server=False, direct=True))
        self.stub.replies['warp.reregister'] = lambda body: self.stub.job('warp.reregister', lambda: self.stub.state['shield'].update(
            warp=dict(consent=True, registered=True, via_server=True, direct=False)), dict(registered=True))
        self.open()
        area = self.guard()
        expect(area.locator('#ob-guard-seal-direct')).to_be_visible()
        expect(area.locator('#ob-guard-seal-limits')).to_be_visible()
        area.locator('#ob-guard-seal-rereg').click()
        expect(self.page.locator('#ob-guard-message')).to_contain_text('new key was registered through a server', timeout=15000)
        expect(area.locator('#ob-guard-seal-direct')).to_be_hidden()
        self.assertIn('warp.reregister', self.stub.actions())

    def test_sealed_connected_route_spare_and_other_server(self):
        from playwright.sync_api import expect
        sealed_pair = dict(id='a:warp', latency_ms=210, entry=dict(country='PL', own=False, name=None), exit=dict(country='JP', own=False, name='WARP', warp=True))
        self.shielded('sealed', 'sealed', options=dict(use_warp=True), pair=sealed_pair, spare=1)
        self.stub.state['shield']['pair'] = sealed_pair
        self.stub.state['shield']['spare'] = 1
        self.stub.replies['shield.other'] = lambda body: self.stub.job('shield.other', lambda: None, None, 'no_pair')
        self.open()
        expect(self.page.locator('#ob-level')).to_have_text('Sealed protection: Poland → Japan (Cloudflare)')
        expect(self.page.locator('#ob-route .ob-sphere-warp')).to_have_count(1)
        expect(self.page.locator('#ob-public-mark')).to_have_text('Sealed')
        expect(self.page.locator('#ob-public-mark')).to_have_class('badge warn')
        expect(self.page.locator('#ob-address-state')).to_contain_text('Calls in the browser and some programs go past the connection')
        self.stub.state['session'].update(device=True)
        expect(self.page.locator('#ob-address-state')).to_have_text('Sites see Japan, not you')
        area = self.guard()
        expect(area.locator('#ob-guard-now-text')).to_have_text('Sealed protection: Poland → Japan (Cloudflare)')
        expect(area.locator('#ob-guard-spare')).to_have_text('Spare servers: 1.')
        expect(area.locator('#ob-guard-other')).to_have_text('Another first server')
        area.locator('#ob-guard-other').click()
        expect(self.page.locator('#ob-guard-message')).to_contain_text('There is no other working first server right now')
        self.assertIn('shield.other', self.stub.actions())

    def test_sealed_failure_has_no_fallback_and_respects_hide_address(self):
        from playwright.sync_api import expect
        self.shielded('sealed', options=dict(use_warp=True, hide_address=False))
        self.stub.state['auto'].update(code='no_pair', steps=[dict(way='sealed', state='failed', code='no_pair')])
        self.stub.state['session'].update(code='no_pair')
        self.open()
        expect(self.page.locator('#ob-note')).to_contain_text('No sealed protection yet')
        expect(self.page.locator('#ob-level-one')).to_be_visible()
        self.shielded('sealed', options=dict(use_warp=True, hide_address=True))
        self.stub.state['auto'].update(code='no_pair', steps=[dict(way='sealed', state='failed', code='no_pair')])
        self.stub.state['session'].update(running=False, phase='stopped', code='no_pair', current=None)
        self.page.reload()
        expect(self.page.locator('#ob-note')).to_contain_text('No sealed protection yet')
        expect(self.page.locator('#ob-level-one')).to_be_hidden()

    def test_server_identity_row_and_checked_only_switch(self):
        from playwright.sync_api import expect
        self.shielded('one', 'one')
        self.stub.state['guard'] = dict(seen=dict(server=dict(ok=True, at=1, quality='checked')), server_quality='checked', guards=False, helpers=True, forged=0)
        self.open()
        self.page.locator('#ob-home-ways').click()
        self.page.locator('#ob-ways [data-ob-open=connection]').click()
        self.until("document.querySelector('#ob-panel').open")
        expect(self.page.locator('#ob-connection-way')).to_be_visible()
        expect(self.page.locator('#ob-connection-way')).to_have_text('The way to the server is encrypted and its identity is checked')
        self.page.keyboard.press('Escape')
        self.until("!document.querySelector('#ob-panel').open")
        self.page.locator('#ob-ways [data-ob-open=guard]').click()
        self.until("document.querySelector('#ob-panel').open")
        area = self.page.locator('#ob-guard')
        expect(area.locator('#ob-guard-rows')).to_contain_text('The way to the server is encrypted and its identity is checked')
        self.stub.state['session']['current']['identity'] = 'unverified'
        self.stub.state['guard'] = dict(seen=dict(server=dict(ok=True, at=1, quality='unverified')), server_quality='unverified', guards=False, helpers=True, forged=0)
        self.page.keyboard.press('Escape')
        self.until("!document.querySelector('#ob-panel').open")
        self.page.reload()
        self.page.locator('#ob-ways [data-ob-open=connection]').click()
        self.until("document.querySelector('#ob-panel').open")
        expect(self.page.locator('#ob-connection-way')).to_be_visible()
        expect(self.page.locator('#ob-connection-way')).to_have_text('Encrypted, but the identity of the server is not checked')
        self.page.keyboard.press('Escape')
        self.until("!document.querySelector('#ob-panel').open")
        self.page.locator('#ob-ways [data-ob-open=guard]').click()
        self.until("document.querySelector('#ob-panel').open")
        area = self.page.locator('#ob-guard')
        expect(area.locator('#ob-guard-rows')).to_contain_text('Encrypted, but the identity of the server is not checked')
        area.locator('#ob-guard-all > summary').click()
        switch = area.locator('[data-guard="checkedOnly"]')
        expect(switch).to_have_attribute('aria-checked', 'false')
        switch.click()
        expect(switch).to_have_attribute('aria-checked', 'true')
        self.assertEqual(self.last('save_options'), dict(action='save_options', checked_only=True))

    @unittest.skipUnless(PICTURES, 'PROXY_WORKBENCH_TEST_PICTURES names a folder')
    def test_pictures(self):
        states = dict(home=('two', None, {}, None), pair=('two', 'two', {}, None), less=('two', 'one', {}, None), trouble=('two', None, {}, 'no_pair'),
                      met=('two', 'two', {}, None), chain=('two', 'two', {}, None), proving=('two', 'two', {}, None), start=('two', 'two', {}, None), whole=('two', 'two', {}, 'no_pair'))
        for lang in ('ru', 'en'):
            for width in (1440, 390):
                self.page.set_viewport_size(dict(width=width, height=900 if width > 500 else 844))
                for name, (level, now, more, code) in states.items():
                    self.stub.state['session'].update(running=False, phase='stopped', code=code, current=None)
                    self.shielded(level, now, **more)
                    self.stub.state['auto'].update(code=code)
                    if name == 'met':
                        self.stub.state['shield'].update(pair=dict(PAIR, met=True))
                    elif name == 'chain':
                        self.stub.state['session'].update(way='chain')
                        self.stub.state['shield'].update(now='chain', pair=None)
                    elif name in ('proving', 'start'):
                        self.proving(name == 'start')
                    elif name == 'whole':
                        self.stub.state['options'].update(device=True)
                        self.stub.state['session'].update(phase='blocked', way=None, code='no_pair', current=None, sites='closed', kill_switch=True)
                        self.stub.state['shield'].update(now=None, pair=None)
                    self.page.goto(self.url)
                    self.page.evaluate("lang => localStorage.setItem('proxy-workbench-lang', lang)", lang)
                    self.page.goto('about:blank')
                    self.open()
                    self.page.wait_for_timeout(900)
                    self.page.screenshot(path=Path(PICTURES) / f'{name}-{lang}-{width}.png')
                    if name in ('home', 'pair', 'met'):
                        self.guard()
                        self.page.wait_for_timeout(500)
                        self.page.locator('#ob-guard-more').evaluate('fold => { fold.open = true; }')
                        self.page.screenshot(path=Path(PICTURES) / f'guard-{name}-{lang}-{width}.png')


for name in [name for name in dir(base.Desktop) if name.startswith('test_')]:
    setattr(ShieldTests, name, None)

if __name__ == '__main__':
    unittest.main()
