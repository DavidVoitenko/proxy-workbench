"""Opt-in Chrome checks of "Speed and cleanliness": the panel of the page Internet and the signs in the list of proxies."""
import os
import re
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from tests.proxies.checks import test_personal_browser as personal
from tests.project.test_simple_pages_browser import RESULTS, STATE
from tests.unblock.servers.test_unblock_ui import Stub, node, passed
from tests.support.web_support import folded

DONE = dict(state='done')
SPEED = dict(DONE, delay_ms=84, down=48.3, down_least=False, up=11.2, up_least=False, good='4k')
ADDRESS = dict(DONE, address='203.0.113.77', country='IT', provider='Example Hosting', kind='hosting', signs=['vpn'],
               verdict='clean', lists=[], asked=4, known=True)
LEAKS = dict(DONE, rows=dict(address='ok', dns='ok', ipv6='ok', webrtc='ok'), resolvers=['Example DNS'], device=False, verdict='ok')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class LineCheck(unittest.TestCase):
    def setUp(self):
        self.enterContext(folded())
        self.enterContext(mock.patch('proxy_workbench.web.panels.OwnerPanelsMixin._unblock_enabled', lambda handler: True))
        personal.PersonalBrowser.setUp(self)
        self.page.evaluate("localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
        self.server.app._unblock = SimpleNamespace(close=lambda: None, host=SimpleNamespace(server=None))      # The state names the service.
        self.stub = Stub()
        self.stub.state['core']['installed'] = True
        self.stub.state['capabilities'] = dict(device=True)
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['nodes'] = [node(1, last=passed(84), country='IT'), node(2, last=passed(42), country='NL')]
        self.page.route('**/api/unblock', lambda route: route.fulfill(json=self.stub.handle(route.request.post_data_json)))

    def connect(self, ident='n1'):
        self.stub.state['session'].update(running=True, phase='connected', way='key', mode='all', sites='connection', device=False,
                                          system_proxy=True, address_hidden=True, since=int(time.time()) - 60, port=17890,
                                          current=dict(id=ident, name='Server', latency_ms=84, source='personal', tool=None))

    def line(self, way='server', running=False, **parts):
        self.stub.replies['check.line'] = dict(ok=True, job='j1')
        self.stub.replies['check.now'] = dict(ok=True, proxies=None, line=dict(
            dict(running=running, way=way, at=int(time.time()), moved=False, speed=SPEED, address=ADDRESS, leaks=LEAKS), **parts))

    def show(self, tab, width=1440, height=900):
        self.page.set_viewport_size(dict(width=width, height=height))
        self.page.goto('about:blank')
        self.page.goto(f'http://127.0.0.1:{self.server.server.server_port}/#{tab}')

    def panel(self):
        """Open the panel, which starts nothing by itself."""
        pill = self.page.locator('#ob-check-open')
        self.page.locator('#ob-home-ways').wait_for()
        if pill.is_visible():
            return pill.click()
        self.page.locator('#ob-home-ways').click()               # Without a connection the start page has no button for it.
        self.page.locator('#ob-ways [data-ob-open=check]').click()

    def begin(self):
        self.panel()
        self.page.get_by_role('button', name='Check speed and cleanliness').click()

    def asked(self, action):
        return [call for call in self.stub.calls if call['action'] == action]

    def test_the_panel_names_the_price_and_who_is_asked_before_it_begins(self):
        from playwright.sync_api import expect
        self.connect()
        self.line()
        for width, height in ((1440, 900), (412, 915)):
            with self.subTest(width=width):
                self.show('unblock', width, height)
                self.panel()
                start = self.page.locator('#ob-check-again')
                expect(start).to_have_text(re.compile('Check speed and cleanliness.*Up to 25 MB', re.S))
                expect(start).to_be_in_viewport()
                expect(self.page.locator('#ob-check-who')).to_contain_text('Cloudflare')
                expect(self.page.locator('#ob-check-who p')).to_be_visible()
                self.page.wait_for_timeout(700)
                self.assertEqual(self.asked('check.line'), [])

    def test_one_press_fills_three_cards(self):
        from playwright.sync_api import expect
        self.connect()
        self.line()
        for width, height in ((1440, 900), (412, 915), (360, 800)):
            with self.subTest(width=width):
                self.show('unblock', width, height)
                self.begin()
                expect(self.page.locator('#ob-check-speed .ob-check-word')).to_have_text('Excellent', timeout=9000)
                expect(self.page.locator('#ob-check-speed')).to_contain_text('Enough for 4K video')
                # On no list, and still no ordinary address: that is not called clean.
                expect(self.page.locator('#ob-check-address .ob-check-word')).to_have_text('Seen as VPN')
                expect(self.page.locator('#ob-check-address')).to_have_attribute('data-tone', 'warn')
                expect(self.page.locator('#ob-check-address')).to_contain_text('Example Hosting')
                expect(self.page.locator('#ob-check-leaks .ob-check-word')).to_have_text('No leaks')
                self.assertEqual(self.page.locator('.ob-check-act:visible').count(), 0)
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertLessEqual(self.page.locator('#ob-panel').evaluate('item => item.scrollWidth - item.clientWidth'), 0)
                self.page.locator('#ob-close').click()
                expect(self.page.locator('#ob-check-last')).to_have_text('48 Mbit/s · seen as VPN')
        self.assertEqual(self.stub.refused, [])

    def test_a_running_check_shows_the_speed_of_this_moment_and_can_be_stopped(self):
        from playwright.sync_api import expect
        self.connect()
        waiting = dict(state='waiting')
        self.stub.replies['cancel'] = dict(ok=True)
        self.line(running=True, speed=dict(state='running', part='down', now=37.4, delay_ms=84), address=waiting, leaks=waiting)
        self.show('unblock')
        self.begin()
        expect(self.page.locator('#ob-check-now')).to_have_text('37', timeout=9000)
        expect(self.page.locator('#ob-check-phase')).to_have_text('download, Mbit/s')
        expect(self.page.locator('#ob-check-address .ob-check-word')).to_have_text('In a moment')
        expect(self.page.locator('#ob-check-again')).to_be_hidden()
        self.page.locator('#ob-check-stop').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.asked('cancel')[-1]['job'], 'j1')

    def test_stop_in_the_first_moment_asks_nobody(self):
        from playwright.sync_api import expect
        self.connect()
        self.line()
        self.stub.replies['cancel'] = dict(ok=True)
        # The question to the browser takes its time: nothing answers it here.
        self.page.add_init_script('window.RTCPeerConnection = class { createDataChannel() {} createOffer() { return new Promise(() => {}); } close() {} }')
        self.show('unblock')
        self.begin()
        self.page.locator('#ob-check-stop').click()
        expect(self.page.locator('#ob-check-stop')).to_be_hidden()
        expect(self.page.locator('#ob-check-again')).to_be_visible(timeout=9000)
        self.assertEqual(self.asked('check.line'), [])
        expect(self.page.locator('#ob-check-speed .ob-check-word')).to_have_text('not checked')
        self.page.locator('#ob-check-again').click()
        expect(self.page.locator('#ob-check-speed .ob-check-word')).to_have_text('Excellent', timeout=9000)

    def test_an_old_result_is_not_taken_for_the_new_one(self):
        from playwright.sync_api import expect
        self.connect()
        self.line()
        old = dict(self.stub.replies['check.now']['line'], job='j0', speed=dict(SPEED, good='slow', down=.3))
        new, looks = dict(self.stub.replies['check.now']['line'], job='j1'), []

        def now(body):
            looks.append(1)
            return dict(ok=True, proxies=None, line=old if len(looks) < 4 else new)
        self.stub.replies['check.now'] = now
        self.show('unblock')
        self.begin()
        expect(self.page.locator('#ob-check-speed .ob-check-word')).to_have_text('Excellent', timeout=9000)

    def test_a_connection_that_is_not_ready_is_named(self):
        from playwright.sync_api import expect
        self.connect()
        stopped = dict(state='stopped')
        self.line(code='not_ready', speed=stopped, address=stopped, leaks=stopped)
        self.show('unblock')
        self.begin()
        expect(self.page.locator('#ob-check-note')).to_contain_text('not ready yet', timeout=9000)
        self.assertEqual(self.page.locator('#ob-check .ob-check-word').all_text_contents(), ['not checked'] * 3)

    def test_who_always_hides_the_address_is_asked_before_the_real_one_is_shown(self):
        from playwright.sync_api import expect
        self.line('none', leaks=dict(LEAKS, rows=dict(address='open', dns='open', ipv6='none', webrtc='open'), verdict='open'))
        self.stub.state['options']['hide_address'] = True
        self.show('unblock', 360, 800)
        self.panel()
        expect(self.page.locator('#ob-check-note')).to_contain_text('your real address')
        self.page.wait_for_timeout(500)
        self.assertEqual(self.asked('check.line'), [])
        self.page.on('dialog', lambda dialog: dialog.accept())
        self.page.get_by_role('button', name='Check speed and cleanliness').click()
        expect(self.page.locator('#ob-check-leaks .ob-check-word')).to_have_text('You are visible', timeout=9000)
        self.assertEqual([call.get('agree') for call in self.asked('check.line')], [True])

    def test_nothing_goes_out_before_the_yes_whatever_keeps_the_address_hidden(self):
        """The browser asked a STUN server for its address first, and the question came after that."""
        from playwright.sync_api import expect
        self.line('none')
        self.page.add_init_script("window.asked = 0; window.RTCPeerConnection = class { constructor() { window.asked += 1; } createDataChannel() {} "
                                  "createOffer() { return Promise.reject(); } close() {} }")
        dialogs = []
        self.page.on('dialog', lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
        for wish in (dict(hide_address=True), dict(kill_switch=True), dict(shield='two')):
            with self.subTest(wish=wish):
                dialogs.clear()
                self.stub.state['options'] = {key: value for key, value in wish.items() if key != 'shield'}
                self.stub.state['shield'] = dict(level=wish.get('shield', 'one'), now='one', order='auto', pair=None)
                self.show('unblock')
                self.panel()
                expect(self.page.locator('#ob-check-note')).to_contain_text('your real address')
                self.page.locator('#ob-check-again').click()
                self.page.wait_for_timeout(600)
                self.assertEqual(len(dialogs), 1)
                self.assertEqual(self.page.evaluate('window.asked'), 0)
                self.assertEqual(self.asked('check.line'), [])

    def test_a_server_that_does_not_answer_leads_to_another_one(self):
        from playwright.sync_api import expect
        self.connect()
        silent = dict(state='failed')
        self.line(speed=silent, address=silent, leaks=silent)
        self.show('unblock')
        self.begin()
        for name in ('speed', 'address', 'leaks'):
            card = self.page.locator('#ob-check-' + name)
            expect(card).to_contain_text('No answer through this server', timeout=9000)
            expect(card.get_by_role('button', name='Another server')).to_be_visible()
        # Without the VPN there is no other server to take.
        self.stub.state['session'].update(running=False, phase='stopped', current=None)
        self.line('none', speed=silent, address=silent, leaks=silent)
        self.show('unblock')
        self.begin()
        expect(self.page.locator('#ob-check-speed')).to_contain_text('did not answer', timeout=9000)
        expect(self.page.locator('#ob-check-speed').get_by_role('button', name='Another server')).to_be_hidden()

    def test_a_bad_card_offers_another_server_and_checks_it(self):
        from playwright.sync_api import expect
        self.connect()
        self.line(address=dict(ADDRESS, verdict='listed', lists=['DroneBL']))
        self.show('unblock')
        self.begin()
        card = self.page.locator('#ob-check-address')
        expect(card.locator('.ob-check-word')).to_have_text('On a blocklist', timeout=9000)
        expect(card).to_contain_text('DroneBL')

        def select(body):
            self.connect(body['id'])
            self.line()
            return dict(ok=True)
        self.stub.replies['select'] = select
        card.get_by_role('button', name='Another server').click()
        expect(card.locator('.ob-check-word')).to_have_text('Seen as VPN', timeout=12000)
        self.assertEqual([call['id'] for call in self.asked('select')], ['n2'])
        self.assertEqual(len(self.asked('check.line')), 2)

    def test_a_server_that_cannot_be_taken_is_said_in_the_panel(self):
        from playwright.sync_api import expect
        self.connect()
        self.line(address=dict(ADDRESS, verdict='listed', lists=['DroneBL']))
        self.stub.replies['select'] = dict(ok=False, code='no_working_node')
        self.show('unblock')
        self.begin()
        self.page.locator('#ob-check-address').get_by_role('button', name='Another server').click(timeout=15000)
        expect(self.page.locator('#ob-check-note')).to_contain_text('could not move to another server', timeout=15000)
        expect(self.page.locator('#ob-check-again')).to_be_visible()
        self.assertEqual(len(self.asked('check.line')), 1)

    def test_a_check_of_another_window_is_taken_over(self):
        from playwright.sync_api import expect
        self.connect()
        self.line(running=True, job='j7', speed=dict(state='running', part='down', now=37.4, delay_ms=84), address=dict(state='waiting'), leaks=dict(state='waiting'))
        self.stub.replies['check.line'] = dict(ok=False, code='busy')
        self.stub.replies['cancel'] = dict(ok=True)
        self.show('unblock')
        self.begin()
        expect(self.page.locator('#ob-check-now')).to_have_text('37', timeout=15000)
        self.page.locator('#ob-check-stop').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.asked('cancel')[-1]['job'], 'j7')

    def test_no_answer_is_said_and_never_shown_as_good(self):
        from playwright.sync_api import expect
        self.connect()
        self.line(speed=dict(state='failed'), address=dict(ADDRESS, verdict='unknown', asked=0, known=False, kind=None, signs=[]),
                  leaks=dict(LEAKS, rows=dict(address='ok', dns='unknown', ipv6='ok', webrtc='unknown'), verdict='partly'))
        self.show('unblock')
        self.begin()
        expect(self.page.locator('#ob-check-speed .ob-check-word')).to_have_text('Did not work', timeout=9000)
        expect(self.page.locator('#ob-check-now')).to_have_text('—')
        expect(self.page.locator('#ob-check-address .ob-check-word')).to_have_text('Not clear')
        expect(self.page.locator('#ob-check-address-facts')).to_contain_text('not checked')
        expect(self.page.locator('#ob-check-leaks .ob-check-word')).to_have_text('Not all was checked')
        self.assertEqual(self.page.locator('#ob-check .ob-check-card[data-tone=good]').count(), 0)

    def test_without_a_connection_it_offers_to_connect(self):
        from playwright.sync_api import expect
        self.line('none', leaks=dict(LEAKS, rows=dict(address='open', dns='open', ipv6='none', webrtc='open'), verdict='open'))
        self.show('unblock')
        self.begin()
        expect(self.page.locator('#ob-check-what')).to_contain_text('You are not connected')
        card = self.page.locator('#ob-check-leaks')
        expect(card.locator('.ob-check-word')).to_have_text('You are visible', timeout=9000)
        expect(card).to_contain_text('seen by Example DNS')
        expect(card.get_by_role('button', name='Connect')).to_be_visible()

    def proxies(self):
        rows = [dict(proxy=f'http://192.0.2.{n}:80', protocol='http', country='DE', latency_ms=40 * n, score=90, freshness='fresh',
                     min_target_reliability=1, detail_token=str(n)) for n in range(1, 4)]
        self.page.route(RESULTS, lambda route: route.fulfill(json=dict(
            rows=rows, total=3, offset=0, targets=[], profile='default', scope_digest='one', published=True,
            counts=dict(fresh=3, stale=0, failed=0, rejected=0, unknown=0, all=3))))
        return [row['proxy'] for row in rows]

    def test_proxies_get_signs_filters_and_an_order(self):
        from playwright.sync_api import expect
        names = self.proxies()
        found = {names[0]: dict(at=1, tried=True, mbps=7.5, clean='clean', lists=[], tor=False),
                 names[1]: dict(at=1, tried=True, mbps=31.0, least=True, clean='listed', lists=['DroneBL'], tor=False),
                 names[2]: dict(at=1, tried=True, mbps=None, clean='unknown', lists=[], tor=False, silent=True)}
        self.stub.replies['check.known'] = dict(ok=True, rows={}, fast=5.0)
        self.stub.replies['check.now'] = dict(ok=True, line=None, proxies=None)
        self.show('results')
        cards = self.page.locator('.shell-proxy')
        expect(cards).to_have_count(3)
        self.assertEqual(self.page.locator('.shell-sign').count(), 0)
        expect(self.page.locator('#shell-check-clean')).to_be_hidden()          # Nothing to choose from before the first check.

        def start(body):
            self.stub.replies['check.now'] = dict(ok=True, line=None, proxies=dict(job='p1', state='done', done=3, total=3, rows=found))
            return dict(ok=True, job='p1')
        self.stub.replies['check.proxies'] = start
        self.page.locator('#shell-check-run').click()
        expect(cards.nth(1)).to_contain_text('on a blocklist', timeout=9000)
        self.assertEqual(self.asked('check.proxies')[0]['proxies'], names)
        expect(cards.nth(0)).to_contain_text('clean')
        expect(cards.nth(2).locator('.shell-sign')).to_have_text(['did not answer'])
        self.page.locator('#shell-check-first').click()
        expect(cards.nth(0)).to_contain_text('192.0.2.2')
        expect(cards.nth(0)).to_contain_text('> 31 Mbit/s')
        self.assertEqual(self.page.evaluate("pwbCheck.cleanText({tried: true, mbps: 9, clean: null})"), 'not checked')
        self.page.locator('#shell-check-clean').click()
        expect(cards).to_have_count(1)
        expect(cards).to_contain_text('192.0.2.1')
        self.page.locator('#shell-check-clean').click()
        self.page.locator('#shell-check-fast').click()
        expect(cards).to_have_count(2)
        self.assertEqual(self.stub.refused, [])

    def test_the_bar_appears_also_when_the_list_comes_last(self):
        from playwright.sync_api import expect
        self.proxies()
        self.stub.replies['check.known'] = dict(ok=True, rows={}, fast=5.0)
        self.show('results')
        bar = self.page.locator('#shell-check')
        expect(bar).to_be_visible()
        # First without a list, as on a slow computer, then with one. Nothing else draws the page in between.
        self.assertTrue(self.page.evaluate('''async () => {
            const bar = document.getElementById('shell-check'), next = () => new Promise(done => setTimeout(done));
            pwbCheck.arrange([]); await next();
            const away = bar.hidden;
            pwbCheck.arrange([{proxy: 'http://192.0.2.1:80'}]); await next();
            return away && !bar.hidden; }'''))

    def test_a_check_of_proxies_that_failed_is_said(self):
        from playwright.sync_api import expect
        self.proxies()
        self.stub.replies['check.known'] = dict(ok=True, rows={}, fast=5.0)
        self.stub.replies['check.proxies'] = dict(ok=True, job='p1')
        self.stub.replies['check.now'] = dict(ok=True, line=None, proxies=dict(job='p1', state='failed', done=0, total=None, rows={}))
        self.show('results')
        self.page.locator('#shell-check-run').click()
        expect(self.page.locator('#pw-toaster')).to_contain_text('did not answer', timeout=15000)
        expect(self.page.locator('#shell-check-run')).to_be_visible()
        self.assertEqual(self.page.evaluate('''['http://192.0.2.1:80', 'socks5://a.example:1080', 'http://[2001:db8::1]:80', 'http://user:pass@192.0.2.1:80', '10.0.0.1:80', 'http://10.0.0.1:80'].map(pwbCheck.can)'''),
                         [True, True, True, False, False, False])

    def test_a_search_for_fast_and_clean_ones_measures_what_it_found(self):
        from playwright.sync_api import expect
        names = [f'http://192.0.2.{n}:80' for n in range(1, 5)]
        found = {name: dict(at=1, tried=True, mbps=speed, clean=sign, lists=[], tor=False)
                 for name, speed, sign in zip(names, (6.0, 30.0, 40.0, 1.0), ('clean', 'clean', 'listed', 'clean'))}
        self.stub.replies['check.known'] = dict(ok=True, rows={}, fast=5.0)
        self.stub.replies['check.now'] = dict(ok=True, line=None, proxies=None)

        def measure(body):
            self.stub.replies['check.now'] = dict(ok=True, line=None, proxies=dict(job='p1', state='done', done=4, total=4, rows=found))
            return dict(ok=True, job='p1')
        self.stub.replies['check.proxies'] = measure
        answer, started = self.server.client.get('/api/state').json(), []

        def start(route):
            started.append(route.request.post_data_json)
            answer.update(running=False, job=dict(id='s1', action='run', exit_code=0), progress=dict(generation='g1', phase='complete', found=4),
                          export=dict(answer.get('export') or {}, generation='g1', published=True, stale=False, available=4), downloads=['proxies.txt'])
            route.fulfill(json=dict(id='s1'))
        self.page.route(STATE, lambda route: route.fulfill(json=answer) if 'stream' not in route.request.url else route.abort())
        self.page.route('**/api/start', start)
        self.page.route('**/api/download/proxies.txt', lambda route: route.fulfill(body='\n'.join(names)))
        self.show('scan')
        hint = self.page.locator('#shell-need-hint')
        expect(hint).to_be_hidden()
        self.page.locator('#shell-need-fast').check()
        self.page.locator('#shell-need-clean').check()
        expect(hint).to_contain_text('takes longer')
        self.page.locator('#quick-run').click()
        expect(self.page.locator('#quick-status')).to_have_text('2 of 4 found ones fit', timeout=12000)
        expect(self.page.locator('#quick-list')).to_have_value('\n'.join([names[1], names[0]]))      # The fastest first.
        self.assertEqual(started[0]['settings']['want'], 60)      # Twenty are wanted, and many will not pass.
        self.assertEqual(self.asked('check.proxies')[0], dict(action='check.proxies', proxies=names, speed=True, clean=True))

    def test_without_the_service_the_list_stays_as_it_was(self):
        from playwright.sync_api import expect
        self.proxies()
        self.server.app._unblock = None
        self.show('results')
        expect(self.page.locator('.shell-proxy')).to_have_count(3)
        expect(self.page.locator('#shell-check')).to_be_hidden()
        self.assertEqual(self.asked('check.known'), [])


if __name__ == '__main__':
    unittest.main()
