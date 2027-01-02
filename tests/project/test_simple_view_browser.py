"""Opt-in Chrome checks of the simple view: the Internet page inside the common frame, and the card of a proxy.

Several people change the style sheets of these pages. What one of them writes for a common
class can move the parts of another page, which only a real browser shows.
"""
import base64
import os
import re
import time
import unittest

from tests.proxies.checks import test_personal_browser as personal
from tests.unblock.servers import test_unblock_ui as internet
from tests.support.gateway_support import write_export
from tests.support.web_support import folded

RESULTS = re.compile(r'/api/(results|result-detail)(?:/query)?(?:\?.*)?$')
CHROME = unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
# The lowest contrast between the words and what lies behind them. The words are hidden for the picture.
CONTRAST = """async ([picture, color]) => {
    const image = new Image();
    image.src = 'data:image/png;base64,' + picture;
    await image.decode();
    const canvas = document.createElement('canvas');
    canvas.width = image.width; canvas.height = image.height;
    const draw = canvas.getContext('2d');
    const light = rgb => rgb.map(v => v / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)
        .reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
    draw.fillStyle = color;
    draw.fillRect(0, 0, 1, 1);
    const words = light([...draw.getImageData(0, 0, 1, 1).data].slice(0, 3));
    draw.drawImage(image, 0, 0);
    const pixels = draw.getImageData(0, 0, image.width, image.height).data;
    let lowest = 21;
    for (let i = 0; i < pixels.length; i += 4) {
        const back = light([pixels[i], pixels[i + 1], pixels[i + 2]]);
        lowest = Math.min(lowest, (Math.max(words, back) + .05) / (Math.min(words, back) + .05));
    }
    return lowest;
}"""


@CHROME
class InternetPageInTheFrame(unittest.TestCase):
    route, until = internet.Desktop.route, internet.Desktop.until

    def setUp(self):
        self.enterContext(folded())
        internet.Desktop.setUp(self)

    def show(self, theme, connected):
        nodes = [internet.node(1, name='Italy 1', last=internet.passed(84), country='IT')] if connected else []
        self.stub.state.update(nodes=nodes, capabilities=dict(device=True),
                               auto=dict(asked=connected, running=False, steps=[], code=None))
        self.stub.state['session'].update(
            running=connected, phase='connected' if connected else 'stopped', port=17890 if connected else None,
            way='key' if connected else None, sites='connection' if connected else 'direct', device=False,
            address_hidden=connected, since=time.time() - 767 if connected else None,
            current=dict(id='n1', name='Italy 1', country='IT', latency_ms=84, source='personal', tool=None) if connected else None)
        self.page.goto('about:blank')
        self.page.goto(self.url)
        self.page.evaluate("""theme => {
            localStorage.setItem('proxy-workbench-theme', theme);
            localStorage.setItem('proxy-workbench-advanced-v1', 'no');
            localStorage.setItem('proxy-workbench-start-tab-v1', 'unblock');
        }""", theme)
        self.page.goto('about:blank')
        self.page.goto(self.url + '#unblock')
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.until("document.querySelectorAll('#ob-home .ob-home-links .ob-link').length > 1")
        self.page.wait_for_timeout(1500)

    def test_the_start_page_is_one_button_and_fits_the_window(self):
        self.page.set_viewport_size(dict(width=1440, height=900))
        for theme in ('dark', 'light'):
            for connected in (False, True):
                with self.subTest(theme=theme, connected=connected):
                    self.show(theme, connected)
                    shown = self.page.locator('#ob-hero, #ob-home').locator('button:visible:not([role=radio][tabindex="-1"]), a:visible').evaluate_all("""items => items.map(item => {
                        const {left, top, right, bottom} = item.getBoundingClientRect(); return [item.id, left, top, right, bottom]; })""")
                    names = [row[0] for row in shown if row[0]]           # The five choices of "What for" are one row without names.
                    self.assertEqual(names[0], 'ob-connect')
                    self.assertIn('ob-place' if connected else 'ob-tile-country', names)        # The country, always at the same place.
                    self.assertEqual(names[-3:], ['ob-home-own', 'ob-home-conf', 'ob-home-ways'])
                    # "What for" is one choice. Connected, two lines lead on: what opens now, and the whole computer while only the
                    # browser goes through the VPN.
                    self.assertLessEqual(len(names), 9 if connected else 6, names)
                    for name, left, top, right, bottom in shown:
                        self.assertTrue(0 <= left and right <= 1440 and 0 <= top and bottom <= 900, (name, left, top, right, bottom))

    def test_words_on_the_scene_can_be_read(self):
        self.page.set_viewport_size(dict(width=1440, height=900))
        for theme in ('dark', 'light'):
            with self.subTest(theme=theme):
                self.show(theme, True)
                colors = {place: self.page.locator(place).evaluate('item => getComputedStyle(item).color')
                          for place in ('#ob-place-speed', '.ob-place-change', '#ob-scope-text')}
                # Also what stands on the same line, or its letters would be taken for the picture.
                self.page.locator('#ob-place small, #ob-scope-text, #ob-scope-whole').evaluate_all(
                    "items => items.forEach(item => item.style.setProperty('color', 'transparent', 'important'))")
                for place, color in colors.items():
                    picture = base64.b64encode(self.page.locator(place).screenshot()).decode()
                    self.assertGreaterEqual(self.page.evaluate(CONTRAST, [picture, color]), 4.5, place)


@CHROME
class ProxyCard(unittest.TestCase):
    def setUp(self):
        self.enterContext(folded())
        personal.PersonalBrowser.setUp(self)

    def show(self, exit_country=None):
        row = dict(proxy='http://192.0.2.1:80', protocol='http', country='DE', latency_ms=42, score=90, freshness='fresh',
                   min_target_reliability=1, anonymity=dict(level='anonymous'), detail_token='one')
        detail = dict(row, exit_country=exit_country, checked_at=time.time() - 300, speed=dict(mbps=48.2),
                      samples=[dict(target=0, attempt=1, ok=True, status=200, ms=42)], attempt_outcomes=['passed'])
        counts = dict(fresh=1, stale=0, failed=0, rejected=0, unknown=0, all=1)
        answers = {'results': dict(rows=[row], total=1, offset=0, targets=[dict(name='Demo', url='https://demo.example/')],
                                   profile='default', scope_digest='one', published=True, counts=counts),
                   'result-detail': detail}
        self.page.unroute(RESULTS)
        self.page.route(RESULTS, lambda route: route.fulfill(json=answers[RESULTS.search(route.request.url)[1]]))
        self.page.evaluate("localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
        self.page.goto('about:blank')
        self.page.goto(f'http://127.0.0.1:{self.server.server.server_port}/#results')

    def test_the_card_says_four_things_and_keeps_the_rest_behind_one_line(self):
        from playwright.sync_api import expect
        self.show()
        self.page.locator('.shell-proxy-main').click()
        card, more = self.page.locator('#shell-detail'), self.page.locator('#shell-detail-more')
        expect(card.locator('strong')).to_have_text('Germany')
        expect(card.locator('dt')).to_have_text(['Speed', 'Hides your address', 'Works for', 'Last check'])
        expect(card.locator('dd').nth(0)).to_have_text('48 Mbit/s')
        expect(card.locator('dd').nth(1)).to_have_text('partly')
        expect(card.locator('dd').nth(2)).to_have_text('Demo')
        expect(card.locator('dd').nth(3)).to_have_text('5 minutes ago')
        expect(card).not_to_contain_text('Sites see')
        # The measurements are one step away, and the advanced mode shows them at once.
        expect(self.page.locator('#attempt-view')).to_be_hidden()
        more.locator('> summary').click()
        expect(self.page.locator('#attempt-view')).to_be_visible()
        expect(self.page.locator('#detail-editor > summary')).to_be_visible()
        self.page.locator('#close-details').click()
        self.page.locator('#workspace-mode').click()
        self.page.locator('#result-rows [data-details]').first.click()
        expect(self.page.locator('#attempt-view')).to_be_visible()
        expect(card).to_be_hidden()
        expect(more.locator('> summary')).to_be_hidden()

    def test_a_flag_is_drawn_and_never_a_pair_of_letters(self):
        # Windows has no flag signs: it shows "DE" where other systems show a flag.
        self.show()
        flag = self.page.locator('.shell-proxy-main .flag-round')
        flag.wait_for()
        self.assertEqual(flag.evaluate('item => [item.offsetWidth, getComputedStyle(item).borderRadius, item.textContent]'), [48, '50%', ''])
        self.assertGreaterEqual(flag.locator('svg rect').count(), 3)
        self.page.locator('.shell-proxy-main').click()
        self.page.locator('#shell-detail .flag-round svg rect').first.wait_for()
        signs = """() => [...document.querySelectorAll('body *')].filter(item => /[\\u{1F1E6}-\\u{1F1FF}]/u.test(item.textContent) && !item.children.length).length"""
        self.assertEqual(self.page.evaluate(signs), 0)
        self.assertIn('is-globe', self.page.evaluate("getCountryFlag('')"))

    def test_a_second_country_is_named_only_when_the_exit_is_known_and_differs(self):
        from playwright.sync_api import expect
        for exit_country, words in (('NL', 'Sites see: Netherlands'), ('DE', None)):
            with self.subTest(exit_country=exit_country):
                self.show(exit_country)
                self.page.locator('.shell-proxy-main').click()
                card = self.page.locator('#shell-detail')
                expect(card.locator('dd').nth(3)).to_have_text('5 minutes ago')
                expect(card.locator('strong')).to_have_text('Germany')
                if words:
                    expect(card).to_contain_text(words)
                else:
                    expect(card).not_to_contain_text('Sites see')


@CHROME
class GatewayAndSources(unittest.TestCase):
    def setUp(self):
        self.enterContext(folded())
        personal.PersonalBrowser.setUp(self)
    # What a person sees of the card in one moment.
    CARD = """() => {
        const word = [...document.querySelectorAll('#shell-gateway-state .pw-state-layer')].filter(item => item.style.opacity !== '0').map(item => item.textContent);
        const button = document.querySelector('#shell-gateway-switch-row .pw-switch');
        const knob = button?.querySelector('.pw-switch-thumb'), track = button?.querySelector('.pw-switch-track');
        return {waiting: document.querySelector('#shell-gateway').classList.contains('waiting'), word: word.join('|'),
                hint: document.querySelector('#shell-gateway-hint').textContent, on: button?.getAttribute('aria-checked') || null,
                right: button ? knob.getBoundingClientRect().left - track.getBoundingClientRect().left > 12 : null};
    }"""

    def show(self, tab):
        self.page.evaluate("localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
        self.page.goto('about:blank')
        self.page.goto(f'http://127.0.0.1:{self.server.server.server_port}/#{tab}')

    def test_switches_have_no_plate_of_their_own(self):
        for tab in ('gateway', 'sources'):
            with self.subTest(tab=tab):
                self.show(tab)
                switches = self.page.locator(f'#shell-{tab} .pw-switch')
                switches.first.wait_for()
                for look in switches.evaluate_all("""items => items.map(item => {
                        const style = getComputedStyle(item), track = item.querySelector('.pw-switch-track');
                        return [style.backgroundColor, style.backgroundImage, track.offsetWidth, track.offsetHeight];
                    })"""):
                    self.assertEqual(look, ['rgba(0, 0, 0, 0)', 'none', 50, 28])

    def test_the_gateway_card_says_nothing_until_it_knows_and_then_one_thing(self):
        write_export(self.home, ['http://192.0.2.1:80'])
        self.server.app.gateway_bind = dict(host='127.0.0.1', port=0)
        self.server.client.post('/api/gateway/start', json={}).raise_for_status()
        held, open_now = [], []
        states = re.compile(r'/api/state(/stream)?(\?.*)?$')
        self.page.route(states, lambda route: route.continue_() if open_now else held.append(route))
        self.show('gateway')
        self.page.locator('#shell-gateway.waiting').wait_for()
        seen = self.page.evaluate(self.CARD)
        self.assertEqual((seen['waiting'], seen['on'], seen['word']), (True, None, ''))
        self.page.wait_for_timeout(600)
        open_now.append(True)
        for route in held:
            route.continue_()
        self.page.locator('#shell-gateway:not(.waiting)').wait_for()
        ready = dict(waiting=False, word='On', hint='Ready for apps and browsers', on='true', right=True)
        for _ in range(8):                       # The first answer is final: nothing moves to it.
            self.assertEqual(self.page.evaluate(self.CARD), ready)
            self.page.wait_for_timeout(100)

    def test_the_groups_of_lists_add_up_to_the_number_in_the_headline(self):
        from playwright.sync_api import expect
        numbers = """() => ({total: parseInt(document.querySelector('#shell-sources-summary').textContent),
            rows: [...document.querySelectorAll('.shell-group-copy small')].map(item => item.textContent.match(/\\d+/g).map(Number))})"""
        self.show('sources')
        self.page.locator('.shell-group-row').nth(3).wait_for()
        rows = self.server.client.get('/api/source-catalog?limit=500').json()['sources']
        active = [row for row in rows if row['collectable'] and row['selected'] and not row['download_disabled']]
        seen = self.page.evaluate(numbers)
        whole, *groups = seen['rows']
        self.assertEqual(seen['total'], len(active))
        self.assertEqual(whole, [len(active), sum(row['collectable'] for row in rows)])
        self.assertEqual([sum(column) for column in zip(*groups)], whole)
        self.assertIn('\u00a0', self.page.locator('#shell-sources-summary').text_content())
        # A group is switched as a whole and leaves the other groups alone.
        self.page.locator('.shell-group-row .pw-switch').nth(1).click()
        off = groups[0][0]
        expect(self.page.locator('#shell-sources-summary')).to_have_text(f'{len(active) - off}\u00a0lists on')
        after = self.page.evaluate(numbers)['rows'][1:]
        self.assertEqual(after, [[0, groups[0][1]], *groups[1:]])
        self.page.locator('.shell-group-row .pw-switch').nth(1).click()
        expect(self.page.locator('#shell-sources-summary')).to_have_text(f'{len(active) - off + groups[0][1]}\u00a0lists on')


if __name__ == '__main__':
    unittest.main()
