"""What the page does when a wish would show the address: it asks first, or it says why not and what helps."""
import os
import unittest

from tests import test_unblock_ui as base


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
