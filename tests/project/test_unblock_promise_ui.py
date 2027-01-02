"""What the page does when a wish would show the address: it asks first, or it says why not and what helps."""
import os
import time
import unittest

from tests.unblock.servers import test_unblock_ui as base


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PromiseTests(unittest.TestCase):
    setUp, route, until, last, home, way, open, section = (getattr(base.Desktop, name) for name in (
        'setUp', 'route', 'until', 'last', 'home', 'way', 'open', 'section'))

    def answers(self, *answers):
        """Each question of the browser, with the answers of the person in turn."""
        self.asked, left = [], list(answers)

        def answer(dialog):
            self.asked.append(dialog.message)
            dialog.accept() if left.pop(0) else dialog.dismiss()
        self.page.on('dialog', answer)

    def test_a_look_past_the_server_asks_first(self):
        from playwright.sync_api import expect
        looks = []

        def diagnose(body):
            looks.append(body.get('agree'))
            return dict(ok=True, code='open', confidence='high', evidence=[], advice=[]) if body.get('agree') is True else dict(ok=False, code='shows_address')
        self.stub.replies['diagnose'] = diagnose
        self.answers(False, True)
        self.home()
        self.way('why')
        self.page.locator('#ob-host').fill('news.test')
        self.page.locator('#ob-why-run').click()
        expect(self.page.locator('#ob-why-message')).to_contain_text('ancelled')
        self.assertEqual(looks, [None], 'after a no nothing is sent again')
        self.page.locator('#ob-why-run').click()
        self.until("!document.querySelector('#ob-why-run').disabled")
        for _ in range(60):
            if len(looks) > 2:
                break
            self.page.wait_for_timeout(50)
        self.assertEqual(looks, [None, None, True])
        self.assertEqual(len(self.asked), 2)
        self.assertIn('will see your address', self.asked[0])

    def test_one_yes_is_enough_to_find_a_way_and_to_switch_it_on(self):
        from playwright.sync_api import expect
        found, started = [], []

        def find(body):
            found.append(body.get('agree'))
            return dict(ok=True, code='found', strategy='split-first') if body.get('agree') is True else dict(ok=False, code='shows_address')

        def start(body):
            started.append(body.get('agree'))
            return dict(ok=True) if body.get('agree') is True else dict(ok=False, code='shows_address')
        self.answers(True)
        self.open()
        area = self.section('desync')
        self.stub.replies['desync.find'], self.stub.replies['desync.start'] = find, start
        self.stub.state['tools']['desync'] = dict(running=True, port=5555, strategy='split-first')
        area.locator('#ob-desync-host').fill('https://www.blocked.test/page')
        area.get_by_role('button', name='Find a way').click()
        expect(area.locator('#ob-desync-message').get_by_role('button', name='Use for the browser and most programs')).to_be_visible()
        for _ in range(100):
            if started:
                break
            self.page.wait_for_timeout(50)
        self.assertEqual((found, started, len(self.asked)), ([None, True], [True], 1))

    def test_after_a_refused_password_the_page_offers_the_press(self):
        """Nobody has pressed for that try, so the app does not ask the system again by itself."""
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [base.node(1, name='Mine', last=base.passed(20))]
        self.stub.state['truth'] = dict(sealed=True, goes_on=False, address=None, calls=None, other_vpn=False, partly=False)
        self.home()
        self.stub.state['options'].update(device=True, hide_address=True)
        self.stub.state['session'].update(running=True, phase='blocked', sites='closed', current=None, code='device_refused', way=None)
        self.page.reload()
        expect(self.page.locator('#ob-note')).to_contain_text('Connect again')
        expect(self.page.locator('#ob-open-anyway')).to_be_visible()
        self.page.locator('#ob-again').click()
        for _ in range(60):
            if {'start', 'auto.start'} & set(self.stub.actions()):
                break
            self.page.wait_for_timeout(50)
        self.assertTrue({'start', 'auto.start'} & set(self.stub.actions()))

    def test_every_closed_internet_has_the_same_way_out(self):
        """Whatever has closed it: the button that opens it again is in sight, and there is only one of it."""
        now = int(time.time())
        silent = dict(name='Home', at=now, waiting=False, why=None)
        guard = dict(seen={}, guards=True, stopped=dict(total=0, pages=[], kinds={}), opened=[], helpers=False, forged=0, left=None, silent=None)
        self.stub.state['nodes'] = [base.node(1, name='Mine', last=base.passed(20)), base.node(2, name='Free', source='public', last=base.passed(30))]
        self.home()
        self.stub.state['options'].update(hide_address=True)
        self.stub.state['truth'] = dict(sealed=True, goes_on=True, address=None, calls=None, other_vpn=False, partly=False)
        cases = [(code, {}) for code in (None, 'nothing_worked', 'no_working_node', 'no_nodes', 'sites_not_open', 'address_visible', 'address_unknown', 'no_pair',
                                         'no_first_server', 'tor_failed', 'core_crashed', 'offline', 'other_country', 'device_refused', 'cancelled', 'server_forged', 'auth')]
        cases += [('own_silent', dict(silent=silent)), ('own_silent', dict(silent=dict(silent, waiting=True))),
                  ('sites_not_open', dict(silent=dict(silent, why='sites'))), ('address_unknown', dict(silent=dict(silent, why='address')))]
        shown = False
        for width, height in ((1440, 900), (390, 844)):
            self.page.set_viewport_size(dict(width=width, height=height))
            for code, asks in cases:
                for level in ('one', 'two'):
                    with self.subTest(code=code, asks=asks, level=level, width=width):
                        self.stub.state['guard'] = dict(guard, **asks)
                        self.stub.state['shield'] = dict(level=level, now=None, pair=None, spare=0, own=0, own_place='', entry_country='', tor=True,
                                                         proving=False, walled=False, stage=None, done=0, total=None)
                        self.stub.state['auto'].update(running=False, code=code if code != 'cancelled' else None)
                        self.stub.state['session'].update(running=True, phase='blocked', sites='closed', current=None, code=code, way=None)
                        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                        self.page.wait_for_timeout(260 if shown else 1500)      # The first time the picture fades in.
                        shown = True
                        found = self.page.locator('#ob-hero button:visible').evaluate_all(
                            "rows => rows.filter(row => /^(Disconnect|Cancel)/.test(row.textContent.trim()) && row.checkVisibility({opacityProperty: true, visibilityProperty: true})).map(row => row.id || row.textContent.trim())")
                        self.assertEqual(found, ['ob-open-anyway'])

    def test_a_network_with_a_sign_in_page_says_how_to_get_there(self):
        """While the internet is closed only the sign-in page opens, in a window of its own, and the app goes on afterwards."""
        from playwright.sync_api import expect
        self.home()
        self.stub.state['truth'] = dict(sealed=True, goes_on=False, address=None, calls=None, other_vpn=False, partly=False)
        self.stub.state['auto'].update(running=False, code='nothing_worked')
        for sites, phase, words, other in (('closed', 'blocked', 'only that page opens', 'Press “Disconnect”'), ('direct', 'stopped', 'after that the search goes on by itself', 'only that page opens')):
            with self.subTest(sites=sites):
                self.stub.state['session'].update(running=sites == 'closed', phase=phase, sites=sites, current=None, code='nothing_worked', reason='sign_in_first', way=None)
                self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                note = self.page.locator('#ob-note')
                expect(note).to_contain_text(words)
                expect(note).not_to_contain_text(other)
                expect(self.page.locator('#ob-open-anyway')).to_be_visible(visible=sites == 'closed')

    def test_exceptions_say_when_they_do_not_count(self):
        from playwright.sync_api import expect
        self.stub.state['saved'] = dict(rules=dict(programs=[], waits=None, names=0, sites_wait='hide'))
        self.home()
        self.stub.state['options'].update(mode='except', direct_domains=['bank.test'], hide_address=True)
        self.page.reload()
        self.way('routes')
        expect(self.page.locator('#ob-sites-wait')).to_have_text('While your address is hidden, the exceptions do not count.')
        self.stub.state['saved']['rules']['sites_wait'] = None
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        expect(self.page.locator('#ob-sites-wait')).to_be_hidden()

    def test_a_start_without_a_server_says_what_it_would_break(self):
        from playwright.sync_api import expect
        self.open()
        area = base.Desktop.turn_on_without_a_server(self)
        use = area.locator('#ob-desync-message').get_by_role('button', name='Use for the browser and most programs')
        expect(use).to_be_visible()
        for code, words, field in (('address_visible', 'you chose to hide it always', 'ob-hide'),
                                   ('kill_switch_needs_server', 'You chose to stay offline', 'ob-kill'),
                                   ('device_needs_server', 'works only through a server', 'ob-hide')):
            with self.subTest(code=code):
                self.stub.replies['start'] = dict(ok=False, code=code)
                use.click()
                message = self.page.locator('#ob-main-message')
                expect(message).to_contain_text(words)
                expect(message.get_by_role('button', name='Connect through a server')).to_be_visible()
                message.get_by_role('button', name='Change the setting').click()
                expect(self.page.locator('#ob-routes')).to_have_attribute('open', '')


if __name__ == '__main__':
    unittest.main()
