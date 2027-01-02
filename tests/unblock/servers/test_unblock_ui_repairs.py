"""The Internet page does what its words say, in places where a reader of the guides or a second look found a difference."""
import os
import re
import unittest

from tests.unblock.servers import test_unblock_ui as base
from tests.unblock.servers.test_unblock_ui import node, passed


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Repairs(unittest.TestCase):
    setUp, route, open, until, section, last, fold = (
        base.Desktop.setUp, base.Desktop.route, base.Desktop.open, base.Desktop.until, base.Desktop.section, base.Desktop.last, base.Desktop.fold)
    home, way, lend = base.Desktop.home, base.Desktop.way, base.Desktop.lend

    def reopen(self, place):
        self.page.goto(self.url + f'?ob={place}#unblock')
        self.page.reload()
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")

    def see(self, ident, text):
        from playwright.sync_api import expect
        expect(self.page.locator('#ob-' + ident)).to_contain_text(text)

    def test_ways_through_helpers_name_the_real_reason_and_offer_only_what_fits(self):
        from playwright.sync_api import expect
        hysteria = node(2, name='Fast', kind='hysteria2', transport='udp', security='tls')
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20)), hysteria]
        self.open()
        self.section('last')
        self.page.locator('#ob-turn > summary').click()
        turn = self.page.locator('#ob-turn')
        expect(turn.locator('#ob-turn-node option')).to_have_text(['Fast'])
        for code, said in (('turn_auth_failed', 'did not accept this'), ('turn_lost', 'does not answer'), ('turn_dns_failed', 'no site with this address')):
            self.stub.replies['turn.start'] = lambda body, code=code: dict(ok=False, code=code)
            turn.locator('#ob-turn-url').fill('turn:turn.test:3478')
            turn.get_by_role('button', name='Turn on').click()
            self.see('turn-message', said)
        self.page.locator('#ob-tunnel > summary').click()
        expect(self.page.locator('#ob-tunnel-node option')).to_have_text([re.compile('.'), 'Mine'])
        # Without a server over UDP the reason is said, and nothing is asked.
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        expect(turn.locator('#ob-turn-node option')).to_have_count(0)
        asked = self.stub.actions().count('turn.start')
        turn.get_by_role('button', name='Turn on').click()
        self.see('turn-message', 'works over UDP')
        self.assertEqual(self.stub.actions().count('turn.start'), asked)

    def test_warp_under_a_hidden_address_promises_no_server(self):
        self.stub.replies['warp.register'] = lambda body: self.stub.job('warp.register', lambda: None, dict(kind='free', via_server=True))
        self.open()
        warp = self.section('warp')
        warp.locator('#ob-warp-agree').check()
        warp.locator('#ob-warp-run').click()
        self.see('warp-message', 'The registration is saved')
        self.stub.replies['warp.register'] = lambda body: self.stub.job('warp.register', lambda: None, dict(id='n9', kind='free'))
        warp.locator('#ob-warp-run').click()
        self.see('warp-message', 'The key is added')

    def test_changes_of_an_address_end_with_their_own_words(self):
        self.stub.records = [dict(id='r1', provider='scaleway', place='fr-par-1', at=1790000000)]
        self.stub.replies['modem.change'] = lambda body: self.stub.job('modem.change', lambda: None, dict(state='same_ip', old='198.51.100.7', new=None))
        self.open()
        modem = self.fold('ip', 'modem')
        modem.locator('#ob-modem-kind').select_option('keenetic')
        modem.locator('#ob-modem-interface').fill('UsbLte0')
        modem.locator('#ob-modem-password').fill('router-pass')
        modem.get_by_role('button', name='See what will change').click()
        modem.locator('#ob-modem-agree').check()
        modem.locator('#ob-modem-run').click()
        self.see('modem-message', 'the address is the same')
        # The form above names another provider than the unfinished change.
        self.page.locator('#ob-cloud > summary').click()
        cloud = self.page.locator('#ob-cloud')
        cloud.locator('#ob-cloud-provider').select_option('hetzner')
        cloud.get_by_role('button', name='Finish it').click()
        self.until("document.querySelector('#ob-cloud-unfinished').hidden")
        self.assertEqual(self.last('cloud.recover'), dict(action='cloud.recover', provider='scaleway', place='fr-par-1'))

    def test_only_servers_behind_a_big_service_get_the_button_for_another_address(self):
        rows = dict(Anna=dict(transport='ws'), Boris=dict(transport='grpc', kind='trojan'), Clara=dict(transport='httpupgrade', kind='vmess'),
                    Dora=dict(transport='xhttp'), Emil=dict(transport='h2'), Fritz=dict(transport='xhttp', kind='trojan'), Gerda=dict(transport='ws', security='none'))
        self.stub.state['nodes'] = [node(at, name=name, **(dict(security='tls') | row)) for at, (name, row) in enumerate(rows.items(), 1)]
        self.open()
        keys, offered = self.section('keys'), []
        for name in rows:
            row = keys.locator('#ob-nodes > li').filter(has=self.page.get_by_text(name, exact=True))
            row.locator('details').first.evaluate('fold => { fold.open = true; }')
            row.locator('dl').wait_for()
            if row.get_by_role('button', name='Find a working address').is_visible():
                offered.append(name)
        self.assertEqual(offered, ['Anna', 'Boris', 'Clara', 'Dora'])

    def test_encrypted_dns_for_a_part_of_the_connections_is_no_switched_off_dns(self):
        from playwright.sync_api import expect
        self.stub.dns = 'partial'
        self.open()
        self.section('dns')
        self.see('dns-message', 'not for every connection')
        expect(self.page.locator('#ob-dns-switch')).to_be_checked()
        expect(self.page.locator('#ob-dns-restore')).to_be_visible()

    def test_forms_of_sharing_begin_with_the_last_choice(self):
        from playwright.sync_api import expect
        self.stub.replies['sharing.saved'] = dict(ok=True, settings=dict(limit_mb=500, days=7, guests=3))
        self.stub.replies['volunteer.saved'] = dict(ok=True, settings=dict(capacity=9, hours='22:00-06:30', daily_mb=None, on_battery=True, on_metered=False))
        self.open()
        self.section('help')
        for name, value in dict(limit='500', days='7', guests='3').items():
            expect(self.page.locator('#ob-help-' + name)).to_have_value(value)
        self.section('volunteer')
        for name, value in {'capacity': '9', 'daily': '', 'from': '22:00', 'to': '06:30'}.items():
            expect(self.page.locator('#ob-volunteer-' + name)).to_have_value(value)
        expect(self.page.locator('#ob-volunteer-battery')).to_be_checked()
        expect(self.page.locator('#ob-volunteer-metered')).not_to_be_checked()

    def test_proxies_are_offered_while_they_are_kept(self):
        from playwright.sync_api import expect
        rows = [[dict(id=1, proxy='socks5://203.0.113.5:1080')], [dict(id=1, proxy='socks5://203.0.113.5:1080'), dict(id=2, proxy='http://203.0.113.6:80')]]
        self.stub.replies['proxies.own'] = lambda body: dict(ok=True, rows=rows[0] if len(rows) == 1 else rows.pop(0))
        self.stub.replies['proxies.addresses'] = lambda body: dict(ok=True, addresses=[], with_login=2)
        self.stub.state['tools']['proxies'] = dict(usable=4, checked_at=1790000000)
        self.stub.state['nodes'] = [node(1, kind='socks5', source='public', group='found')]
        self.stub.state['options'] = dict(allow_public=True)
        self.open()
        proxies = self.section('proxies')
        for name in ('copy', 'clear'):
            expect(proxies.locator('#ob-proxies-' + name)).to_be_visible()
        proxies.locator('#ob-proxies-copy').click()
        self.see('proxies-message', 'These proxies have a password')
        self.assertEqual(proxies.get_by_role('button', name='Copy with passwords').count(), 0)       # The service gives those only for the own ones.
        # What is written for a new search does not stop the connection through proxies that are checked already.
        proxies.locator('#ob-proxies-site').fill('no site at all')
        proxies.locator('#ob-proxies-reuse').click()
        self.until("!document.querySelector('#ob-proxies-message').textContent.includes('site address')")
        self.assertIn('proxies.use', self.stub.actions())
        self.stub.do_stop({})
        self.stub.state['nodes'] = []
        self.reopen('ways/proxies')
        for name in ('copy', 'clear'):
            expect(proxies.locator('#ob-proxies-' + name)).to_be_hidden()
        # Own proxies change on another page of the app, and their addresses are copied in the same window.
        self.stub.state.update(nodes=[node(1, kind='socks5')], auto=dict(asked=True, running=False, steps=[], code=None))
        self.reopen('more-keys')
        for count in (2, 3):
            expect(self.page.locator('#ob-mine-rows option')).to_have_count(count)
            if count == 2:
                self.page.keyboard.press('Escape')
                self.page.locator('#ob-home-own').click()
        self.page.locator('#ob-own-else').evaluate('fold => { fold.open = true; }')
        expect(self.page.locator('#ob-own-else #ob-mine-copy')).to_be_visible()

    def test_pasted_proxies_are_looked_at_also_beside_another_server(self):
        self.stub.state.update(nodes=[node(1, name='Mine', last=passed(20))], auto=dict(asked=True, running=False, steps=[], code=None))

        def add(body):
            self.stub.state['nodes'].append(node(2, name='Bought', kind='socks5'))
            job = self.stub.job('proxies.detect', lambda: None, dict(added=1, unknown=[], ids=['n2']))
            return dict(ok=True, added=0, duplicates=0, subscriptions=[], skipped=[], detecting=job['job'])
        row = dict(id='n2', name='Bought', ok=False, code='timeout', country=None, latency_ms=None)
        self.stub.replies.update({'add': add, 'proxies.check': lambda body: self.stub.job('proxies.check', lambda: None, dict(rows=[row], mine=None))})
        self.reopen('more-keys')
        self.page.locator('#ob-text').fill('203.0.113.5:1080:login:secret-pass')
        self.page.locator('#ob-add-run').click()
        # The look names what it has found, and the other server still connects.
        self.until("document.querySelector('#ob-state').textContent.includes('Connected')")
        self.assertEqual(self.last('proxies.check'), dict(action='proxies.check', ids=['n2']))

    def test_devices_of_the_home_are_told_what_passes_and_stand_in_the_list(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.home()
        self.stub.connected()
        self.way('phone')
        area, phone = self.page.locator('#ob-phone'), dict(address='192.168.1.20', state='working', by='code', says='iPhone')
        area.get_by_role('button', name='TV and console').click()
        area.locator('#ob-tv-address').click()
        self.lend(asking=[dict(address='192.168.1.23', says='Windows')], sites_only=True)
        expect(area.locator('#ob-tv-state')).to_contain_text('Only sites and Telegram pass now')
        expect(area.locator('#ob-home-asks')).to_contain_text('Is it yours?')
        self.lend(devices=[phone])
        expect(area.locator('#ob-tv-state')).not_to_contain_text('Only sites')
        # The phone of the profile "Home Wi-Fi" came through a card of its own, not through the code below.
        area.get_by_role('button', name='Another way').click()
        self.page.locator('#ob-phone-os-ios').click()
        expect(area.locator('#ob-home-members')).to_be_visible()
        expect(area.locator('#ob-home-members')).to_contain_text('iPhone')
        self.lend()
        expect(area.locator('#ob-home-list')).to_be_hidden()

    def test_a_search_for_the_country_of_a_site_names_the_wish_that_holds_it(self):
        self.stub.state.update(auto=dict(asked=True, running=False, steps=[], code=None), nodes=[node(1, name='Mine', last=passed(20))],
                               saved=dict(rules=dict(site_countries=[dict(site='shop.test', country='DE', state='missing')], site_countries_waits=None)))
        self.stub.state['options'] = dict(kill_switch=True, site_countries={'shop.test': 'DE'})
        self.stub.replies['site_countries.find'] = lambda body: self.stub.job('site_countries.find', lambda: None, code='not_allowed')
        for device in (False, True):                # Nothing looks past a connection that carries the whole computer either.
            if device:
                self.stub.state['options']['kill_switch'] = False
                self.stub.connected()
                self.stub.state['session']['device'] = True
            self.reopen('ways/routes')
            find = self.page.locator('#ob-site-countries-list').get_by_role('button', name='Find server')
            self.assertGreater(find.bounding_box()['width'], find.bounding_box()['height'])        # It stood there letter below letter.
            find.click()
            self.see('site-countries-message', 'The search waits while “Entire computer” or “Stay offline if the connection drops” is on')

    def test_telegram_opens_at_the_first_press_after_the_page_was_loaded_anew(self):
        from playwright.sync_api import expect
        self.stub.state['tools']['telegram'] = dict(running=True, port=1443)
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.page.add_init_script("HTMLAnchorElement.prototype.click = function () { (window.opened ??= []).push(this.href); };")
        self.reopen('ways/telegram')
        telegram = self.page.locator('#ob-telegram')
        expect(telegram.locator('#ob-tg-copy')).to_be_visible()
        telegram.locator('#ob-tg-copy').click()
        self.until("(window.fixtureCopy || '').startsWith('tg://proxy?')")
        self.reopen('ways/telegram')
        telegram.locator('#ob-tg-open').click()
        self.until("(window.opened || []).some(link => link.startsWith('tg://proxy?'))")

    def test_the_certificate_is_explained_beside_the_answer(self):
        self.stub.replies['diagnose'] = lambda body: self.stub.job('diagnose', lambda: None, dict(
            code='unknown', confidence='low', evidence=[], advice=[], certificate=dict(issue='clock', advice='Check the date of this computer.')))
        self.open()
        why = self.section('why')
        why.locator('#ob-host').fill('example.org')
        why.locator('#ob-host').press('Enter')
        self.see('why-result', 'Certificates: Device clock looks wrong. Check the date of this computer.')
        # A service that speaks Russian beside an English page: the reason stands there in the language of the page.
        self.stub.replies['diagnose'] = lambda body: self.stub.job('diagnose', lambda: None, dict(
            code='unknown', confidence='low', evidence=[], advice=[], certificate=dict(issue='dates', advice='Сверьте часы.')))
        why.locator('#ob-host').press('Enter')
        self.see('why-result', 'Certificates: Certificate dates are invalid.')
        self.assertNotIn('Сверьте', self.page.locator('#ob-why-result').inner_text())

    def test_tor_is_used_by_the_button_below_its_message(self):
        self.stub.state['tools']['tor'] = dict(available=True, running=True, progress=100)
        # A proxy of the person with the same name and place, for example the one of Tor Browser.
        self.stub.state['nodes'] = [node(1, name='Tor', kind='socks5', server='127.0.0.1')]
        self.open()
        tor = self.section('tor')
        self.assertEqual(tor.locator('#ob-tor-message').inner_text(), '')       # It joins the list a moment later.
        self.stub.state['nodes'].append(node(2, name='Tor', kind='socks5', server='127.0.0.1'))
        self.stub.state['tools']['tor']['id'] = 'n2'
        tor.locator('#ob-tor-message').get_by_role('button', name='Connect').click()
        self.until("document.querySelector('#ob-state').textContent.includes('Connected')")
        self.assertEqual(self.last('select')['id'], 'n2')


if __name__ == '__main__':
    unittest.main()
