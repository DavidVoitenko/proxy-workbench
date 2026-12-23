"""Many own proxies on the shipped pages: a new address by the clock, a port per profile and the check by the clock."""
import json
import os
import time
import unittest
from unittest import mock

from proxy_workbench.gateway.rotation import settings as rotation_settings
from tests.unblock.servers import test_unblock_ui as base


SHOTS = os.environ.get('PROXY_WORKBENCH_SHOTS')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class OwnProxies(base.Desktop):
    def setUp(self):
        super().setUp()
        self.many = dict(
            turn=dict(minutes=0, among=0, why=None, at=None),
            watch=dict(minutes=0, least=0, running=False, done=0, total=0, offline=False, messages=True, last=None, next=None),
            ports=dict(rows=[], most=20, browser=True))
        self.stub.state['many'] = self.many
        self.stub.state['nodes'] = [base.node(number, name=f'192.0.2.{number}:8080', kind='http', group=None, last=base.passed(80))
                                    for number in range(1, 5)] + [base.node(9, name='Stranger', source='public', group='found')]
        self.stub.replies['many.state'] = lambda body: dict(ok=True, many=self.many)
        self.stub.replies['address.every'] = self.every
        self.stub.replies['watch.every'] = self.watch
        self.stub.replies['port.add'] = self.port
        self.stub.replies['port.remove'] = lambda body: self.many['ports'].update(rows=[]) or dict(ok=True)

    def every(self, body):
        self.many['turn'].update(minutes=body['minutes'], among=4, at=int(time.time()) + 60 * body['minutes'])
        return dict(ok=True)

    def watch(self, body):
        now = int(time.time())
        self.many['watch'].update(minutes=body['minutes'], least=body.get('least', 5), next=now + 3600,
                                  last=dict(at=now, working=412, total=500, skipped=3, low=False))
        return dict(ok=True)

    def port(self, body):
        self.many['ports']['rows'].append(dict(id=body['id'], port=19101, address='127.0.0.1:19101', name='192.0.2.1:8080',
                                               country='NL', state='on', ok=True))
        return dict(ok=True, port=19101, address='127.0.0.1:19101')

    def shot(self, name):
        if SHOTS:
            for width in (1440, 390):
                self.page.set_viewport_size(dict(width=width, height=900))
                self.page.wait_for_timeout(500)
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width)
                language = self.page.evaluate('document.documentElement.lang')
                self.page.screenshot(path=f'{SHOTS}/{name}.{language}.{width}.png')
            self.page.set_viewport_size(dict(width=1280, height=900))

    def test_a_new_address_by_the_clock(self):
        from playwright.sync_api import expect
        self.open()
        area = self.section('ip')
        area.locator('#ob-every-minutes').fill('15')
        area.get_by_role('button', name='Turn on', exact=True).click()
        expect(area.locator('#ob-every')).to_contain_text('Servers in turn: 4.')
        self.assertEqual(self.last('address.every')['minutes'], 15)
        self.shot('every')
        self.many['turn'].update(why='one_server', at=None)
        expect(area.locator('#ob-every')).to_contain_text('one more working server')
        area.get_by_role('button', name='Turn off', exact=True).click()
        expect(area.get_by_role('button', name='Turn on', exact=True)).to_be_visible()

    def test_a_separate_address_for_a_profile(self):
        from playwright.sync_api import expect
        self.open()
        area = self.section('ports')
        expect(area.locator('#ob-ports-server option')).to_have_count(4)        # No stranger is offered for an account.
        area.get_by_role('button', name='Give it an address').click()
        row = area.locator('.own-ports > li')
        expect(row).to_contain_text('127.0.0.1:19101')
        expect(area.locator('#ob-ports-server option')).to_have_count(3)
        row.get_by_role('button', name='Copy the address').click()
        self.until("window.fixtureCopy === '127.0.0.1:19101'")
        self.shot('ports')
        row.get_by_role('button', name='Open a browser').click()
        self.until("document.querySelector('#ob-ports-message') !== null")
        self.assertEqual(self.last('port.browser')['id'], 'n1')
        self.stub.replies['port.move'] = lambda body: self.many['ports']['rows'][0].update(id=body['id'], name='192.0.2.3:8080') or dict(ok=True)
        row.get_by_role('button', name='Change the server').click()
        change = row.locator('.own-move')
        expect(change.locator('select')).to_be_focused()
        change.locator('select').select_option('n3')
        self.shot('move')
        change.get_by_role('button', name='Save').click()
        expect(row).to_contain_text('192.0.2.3:8080')
        expect(change).to_have_count(0)
        self.assertEqual({name: self.last('port.move')[name] for name in ('port', 'id')}, dict(port=19101, id='n3'))
        self.many['ports']['rows'][0].update(ok=False)
        expect(row).to_contain_text('does not answer')
        self.page.on('dialog', lambda dialog: dialog.accept())
        row.get_by_role('button', name='Remove').click()
        expect(row).to_have_count(0)

    def test_one_button_for_the_check(self):
        from playwright.sync_api import expect
        self.context.add_init_script("localStorage.setItem('proxy-workbench-advanced-v1', 'yes')")
        self.page.goto(self.url + '#pools')
        card = self.page.locator('#own-watch')
        card.locator('#own-watch-least').fill('50')
        card.get_by_role('button', name='Turn on', exact=True).click()
        expect(card).to_contain_text('412 of 500 work')
        expect(card).to_contain_text('Not checked: 3.')
        self.assertEqual({name: self.last('watch.every')[name] for name in ('minutes', 'least')}, dict(minutes=60, least=50))
        self.shot('watch')
        card.locator('#own-watch-minutes').fill('30')
        card.get_by_role('button', name='Save', exact=True).click()
        self.until("true")
        expect(card.get_by_role('button', name='Save', exact=True)).to_be_hidden()
        card.get_by_role('button', name='Turn off', exact=True).click()
        expect(card.get_by_role('button', name='Turn on', exact=True)).to_be_visible()

    def test_a_slow_look_in_the_background_takes_no_press_away(self):
        from playwright.sync_api import expect
        self.context.add_init_script("localStorage.setItem('proxy-workbench-advanced-v1', 'yes')")
        self.page.goto(self.url + '#pools')
        card = self.page.locator('#own-watch')
        button = card.get_by_role('button', name='Turn on', exact=True)
        expect(button).to_be_visible()
        looks = []

        def slow(body):
            looks.append(1)
            old = json.loads(json.dumps(self.many))
            time.sleep(1.5)
            return dict(ok=True, many=old)
        self.stub.replies['many.state'] = slow
        end = time.monotonic() + 20
        while not looks and time.monotonic() < end:
            self.page.wait_for_timeout(50)
        self.assertTrue(button.is_enabled())
        button.click(timeout=1000)
        expect(card).to_contain_text('412 of 500 work')
        expect(card.get_by_role('button', name='Turn off', exact=True)).to_be_visible()

    def test_the_check_is_also_a_panel_of_the_internet_page(self):
        from playwright.sync_api import expect
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['options'] = dict(country='', must_open=[], device=False, allow_public=True)
        self.page.goto(self.url + '?ob=ways/watch#unblock')
        card = self.page.locator('#ob-watch-body')
        card.get_by_role('button', name='Turn on', exact=True).click()
        expect(card).to_contain_text('412 of 500 work')

    def test_all_five_hundred_own_proxies_are_used(self):
        from playwright.sync_api import expect
        self.stub.replies['proxies.own'] = dict(ok=True, rows=[
            dict(id=f'acc{number}', proxy=f'http://192.0.2.1:{number}', login=True, status='passed') for number in range(1, 501)])
        self.stub.replies['proxies.use'] = lambda body: self.stub.job('proxies.use', lambda: None, dict(added=500, tested=500, working=412))
        self.stub.state['tools']['proxies'] = dict(usable=0)
        self.open()
        area = self.section('mine-proxy')
        expect(area.locator('#ob-mine-rows option').first).to_contain_text('500')
        area.locator('#ob-mine-use').click()
        expect(area.locator('#ob-mine-proxy-message')).to_contain_text('412')
        self.assertEqual(len(self.last('proxies.use')['ids']), 500)

    def test_the_gateway_names_own_proxies_first(self):
        from playwright.sync_api import expect
        self.context.add_init_script("localStorage.setItem('proxy-workbench-advanced-v1', 'yes')")
        with mock.patch.object(rotation_settings.Desk, '_mine', return_value=True):
            self.page.goto(self.url + '#gateway')
            card = self.page.locator('#exit-rotation')
            expect(card.locator('#exit-rotation-state')).to_contain_text('only your own proxies')
            self.assertEqual(card.locator('#exit-rotation-order').input_value(), 'personal')
            card.scroll_into_view_if_needed()
            self.shot('gateway')

    def test_the_same_pages_in_russian(self):
        if not SHOTS:
            self.skipTest('pictures')
        self.context.add_init_script("try { localStorage.setItem('proxy-workbench-lang', 'ru'); localStorage.setItem('proxy-workbench-advanced-v1', 'yes'); } catch {}")
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['options'] = dict(country='', must_open=[], device=False, allow_public=True)
        self.port(dict(id='n1'))
        self.many['ports']['rows'][0].update(name='Мой очень длинный адрес для рабочего аккаунта в магазине ' + 'x' * 60, ok=False)
        self.stub.state['nodes'][1]['name'] = 'residential-gateway-with-a-very-long-name.provider.example:10000 ' + 'y' * 40
        self.every(dict(minutes=15))
        self.watch(dict(minutes=60, least=50))
        self.open()
        for name in ('ip', 'ports', 'watch'):
            self.page.goto('about:blank')
            self.page.goto(self.url + f'?ob=ways/{name}#unblock')
            self.page.wait_for_timeout(700)
            self.shot(name)
            if name == 'ports':
                self.page.get_by_role('button', name='Сменить сервер').click()
                self.shot('move')
        self.page.goto('about:blank')
        self.page.goto(self.url + '#pools')
        self.page.wait_for_timeout(700)
        self.shot('pools')


for name in [name for name in dir(base.Desktop) if name.startswith('test_')]:       # Only the fixture is wanted here.
    setattr(OwnProxies, name, None)


if __name__ == '__main__':
    unittest.main()
