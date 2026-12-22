"""Opt-in Chrome checks of the simple view: the Internet page inside the common frame, and the card of a proxy.

Several people change the style sheets of these pages. What one of them writes for a common
class can move the parts of another page, which only a real browser shows.
"""
import base64
import os
import re
import time
import unittest

from tests import test_personal_browser as personal, test_unblock_ui as internet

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
    setUp, route, until = internet.Desktop.setUp, internet.Desktop.route, internet.Desktop.until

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
        self.until("document.querySelectorAll('#ob-home .ob-tiles button').length > 2")
        self.page.wait_for_timeout(1500)

    def test_tiles_stand_in_one_row_and_the_links_fit_the_window(self):
        self.page.set_viewport_size(dict(width=1440, height=900))
        for theme in ('dark', 'light'):
            for connected in (False, True):
                with self.subTest(theme=theme, connected=connected):
                    self.show(theme, connected)
                    tiles, links = (self.page.locator(selector).evaluate_all("""items => items
                        .filter(item => item.checkVisibility()).map(item => {
                            const box = node => { const r = node.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
                            return {box: box(item), icon: item.querySelector('.ob-chip') && box(item.querySelector('.ob-chip')),
                                    text: item.querySelector('.ob-tile-text') && box(item.querySelector('.ob-tile-text'))};
                        })""") for selector in ('#ob-home .ob-tiles button', '#ob-home .ob-home-links .ob-link'))
                    # While connected the AI services are a tile, before that a link.
                    self.assertEqual((len(tiles), len(links)), (3, 2 if connected else 3))
                    self.assertEqual(len({round(tile['box'][1]) for tile in tiles}), 1, tiles)
                    for tile in tiles:
                        left, top, right, bottom = tile['box']
                        self.assertLessEqual(bottom - top, 140)
                        self.assertLess(tile['icon'][2], tile['text'][0])     # The picture stands beside the words.
                        self.assertTrue(top < tile['icon'][1] and tile['icon'][3] < bottom, tile)
                    for item in tiles + links:
                        left, top, right, bottom = item['box']
                        self.assertTrue(0 <= left and right <= 1440 and 0 <= top and bottom <= 900, item)

    def test_words_on_the_scene_can_be_read(self):
        self.page.set_viewport_size(dict(width=1440, height=900))
        for theme in ('dark', 'light'):
            with self.subTest(theme=theme):
                self.show(theme, True)
                words = self.page.locator('#ob-device-sub')
                color = words.evaluate('item => getComputedStyle(item).color')
                words.evaluate("item => item.style.setProperty('color', 'transparent', 'important')")
                picture = base64.b64encode(words.screenshot()).decode()
                self.assertGreaterEqual(self.page.evaluate(CONTRAST, [picture, color]), 4.5)


@CHROME
class ProxyCard(unittest.TestCase):
    setUp = personal.PersonalBrowser.setUp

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


if __name__ == '__main__':
    unittest.main()
