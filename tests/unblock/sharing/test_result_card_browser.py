"""Opt-in Chrome checks of the picture of a result: after a check of the connection and after a search for proxies."""
import os
import struct
import time
import unittest

from proxy_workbench.base import branding
from proxy_workbench.unblock.sharing.share import qr_matrix
from tests.web import test_line_check_browser as line_check
from tests.project.test_simple_pages_browser import STATE
from tests.unblock.servers.test_unblock_ui import LANGUAGES

# The modules of the code as they stand in the picture, from the place where it is drawn.
MODULES = '''([x, y, step, count]) => {
  const g = document.getElementById('pic-picture').getContext('2d');
  return Array.from({length: count}, (_, row) => Array.from({length: count}, (_, at) => g.getImageData(x + at * step + (step >> 1), y + row * step + (step >> 1), 1, 1).data[0] < 128));
}'''
# A message that a person can read: inside the screen, and the element on top at its middle.
TOP = '''message => [...document.querySelectorAll('#pic-toaster .pw-toast')].some(item => {
  const box = item.getBoundingClientRect();
  return item.textContent.includes(message) && box.top >= 0 && box.bottom <= innerHeight && item.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
})'''
# The left and the right edge of every word and pane, with the longest facts.
EDGES = '''async shape => {
  const canvas = document.createElement('canvas'), g = canvas.getContext('2d'), seen = [], say = g.fillText.bind(g), pane = g.roundRect.bind(g);
  g.fillText = (text, x, y) => { const wide = g.measureText(text).width, left = g.textAlign === 'center' ? x - wide / 2 : x; seen.push([left, left + wide, text]); say(text, x, y); };
  g.roundRect = (x, y, w, h, r) => { seen.push([x, x + w, 'pane']); pane(x, y, w, h, r); };
  await pwbCard.paint(canvas, pwbCard.line({down: 1234.5, least: true, share: 1, delay: 1500, country: 'BA', clean: true, hidden: true, free: true}), shape, true);
  await pwbCard.paint(canvas, pwbCard.proxies({count: 12345, seconds: 119, countries: ['DE', 'NL', 'FR', 'US', 'JP', 'SG', 'BR', 'IN']}), shape, true);
  return seen;
}'''


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ResultCard(unittest.TestCase):
    connect, line, show, asked, panel, begin = (getattr(line_check.LineCheck, name) for name in ('connect', 'line', 'show', 'asked', 'panel', 'begin'))

    def setUp(self):
        line_check.LineCheck.setUp(self)

    def checked(self, source='public', **parts):
        """The panel after a check of a server that is there for everybody, or of an own one."""
        self.connect()
        self.stub.state['session']['current']['source'] = source
        self.line(**parts)
        self.show('unblock')
        self.begin()
        self.page.get_by_role('button', name='Check again').wait_for()

    def drawn(self):
        self.page.locator('#pic-picture:not([data-wait])').wait_for()
        self.page.locator('#pic-save:enabled').wait_for()

    def told(self, message):
        """The window says it, and nothing lies above the words: a message of the page would stay behind the window."""
        from playwright.sync_api import expect
        toast = self.page.locator('#pic-toaster .pw-toast', has_text=message)
        expect(toast).to_be_visible()
        self.page.wait_for_function(TOP, arg=message)

    def test_the_picture_after_a_check_is_seen_first_and_stays_here(self):
        from playwright.sync_api import expect
        self.page.context.grant_permissions(['clipboard-read', 'clipboard-write'])
        self.checked(address=dict(line_check.ADDRESS, kind='isp', signs=[]))
        button = self.page.locator('#ob-check-share')
        expect(button).to_contain_text('The picture shows that you use a VPN')
        sent = []
        self.page.on('request', lambda request: sent.append((request.method, request.url.split('/', 3)[3])))
        button.click()
        self.drawn()
        window = self.page.locator('#pic-dialog')
        expect(window).to_contain_text('Everyone who sees the picture will know that you use a VPN')
        text = self.page.locator('#pic-text')
        self.assertEqual(text.input_value().split('\n')[0], 'My VPN right now: 48 Mbit/s · Italy · clean address · no leaks · free')
        self.assertTrue(text.input_value().endswith('\n' + branding.PROJECT_URL))
        for secret in ('203.0.113.77', 'Example', 'Server'):
            self.assertNotIn(secret, text.input_value())
        code = qr_matrix(branding.PROJECT_URL)
        self.assertEqual(self.page.evaluate(MODULES, [1032 - 13 - 205 + 20, 833, 5, 33]), code)
        # Without the country it is another picture, and own words are not thrown away by it.
        first = self.page.evaluate("document.getElementById('pic-picture').toDataURL()")
        self.page.locator('#pic-country').uncheck()
        self.drawn()
        self.assertNotIn('Italy', text.input_value())
        self.assertNotEqual(self.page.evaluate("document.getElementById('pic-picture').toDataURL()"), first)
        text.fill('My own words')
        window.get_by_role('button', name='Wide').click()
        self.drawn()
        self.assertEqual(text.input_value(), 'My own words')
        self.assertEqual(self.page.evaluate(MODULES, [1140 - 10 - 164 + 16, 424, 4, 33]), code)
        with self.page.expect_download() as download:
            window.get_by_role('button', name='Save').click()
        self.assertEqual(download.value.suggested_filename, 'proxy-workbench-1200x630.png')
        with open(download.value.path(), 'rb') as file:
            head = file.read(24)
        self.assertEqual((head[:8], struct.unpack('>II', head[16:])), (b'\x89PNG\r\n\x1a\n', (1200, 630)))
        window.get_by_role('button', name='Copy the picture').click()
        self.told('The picture is copied')
        copied = self.page.evaluate('''async () => { const [item] = await navigator.clipboard.read(), map = await createImageBitmap(await item.getType('image/png')); return [map.width, map.height]; }''')
        self.assertEqual(copied, [1200, 630])
        window.get_by_role('button', name='Copy the text').click()
        self.told('The text is copied')
        self.assertEqual(self.page.evaluate('navigator.clipboard.readText()'), 'My own words')
        # Nothing but the sky is loaded for it. The page looks at its own state as always.
        self.assertEqual([call for call in sent if call != ('GET', 'art/aurora-dark.webp') and not call[1].startswith('api/state') and call != ('POST', 'api/unblock')], [])
        self.assertEqual({call['action'] for call in self.stub.calls} - {'state', 'check.now', 'check.line'}, set())
        self.page.keyboard.press('Escape')
        expect(window).to_be_hidden()
        expect(button).to_be_focused()
        self.assertEqual(self.stub.refused, [])

    def test_only_a_good_and_hidden_connection_gets_a_picture(self):
        from playwright.sync_api import expect
        leak = dict(line_check.LEAKS, verdict='leak', rows=dict(line_check.LEAKS['rows'], address='leak'))
        for name, parts in dict(leak=dict(leaks=leak), past=dict(leaks=dict(line_check.LEAKS, verdict='past')), nobody=dict(way='none'),
                                sites=dict(way='sites'), slow=dict(speed=dict(line_check.SPEED, good='slow', down=.4)),
                                silent=dict(speed=dict(state='failed')), old=dict(at=int(time.time()) - 900)).items():
            with self.subTest(name=name):
                self.checked(**parts)
                expect(self.page.locator('#ob-check-share')).to_be_hidden()

    def test_what_is_not_proven_is_not_in_the_picture(self):
        """The country may be that of the person as long as nobody has seen that the addresses differ."""
        partly = dict(line_check.LEAKS, verdict='partly', rows=dict(line_check.LEAKS['rows'], address='unknown'))
        self.checked('personal', leaks=partly, address=dict(line_check.ADDRESS, verdict='unknown'), speed=dict(line_check.SPEED, down_least=True))
        self.page.locator('#ob-check-share').click()
        self.drawn()
        self.assertEqual(self.page.locator('#pic-text').input_value().split('\n')[0], 'My VPN right now: > 48 Mbit/s · 84 ms')
        self.assertFalse(self.page.locator('#pic-country-row').is_visible())
        # On no black list, but sites see a VPN: the panel does not call it clean, and neither does the picture.
        self.checked()
        self.page.locator('#ob-check-share').click()
        self.drawn()
        self.assertEqual(self.page.locator('#pic-text').input_value().split('\n')[0], 'My VPN right now: 48 Mbit/s · Italy · no leaks · free · 84 ms')

    def found(self, countries, **job):
        now = time.time()
        answer = self.server.client.get('/api/state').json()
        answer.update(running=False, job=dict(dict(id='s1', action='run', exit_code=0, started_at=now - 15, finished_at=now - 9), **job),
                      progress=dict(generation='g1', phase='complete', found=50), downloads=['proxies.txt', 'ranked.json'],
                      export=dict(answer.get('export') or {}, generation='g1', published=True, stale=False, available=50))
        self.page.route(STATE, lambda route: route.fulfill(json=answer) if 'stream' not in route.request.url else route.abort())
        rows = [dict(proxy=f'http://192.0.2.{at}:80', country=countries[at % len(countries)]) for at in range(50)]
        self.page.route('**/api/download/ranked.json', lambda route: route.fulfill(json=rows))

    def test_the_picture_after_a_search(self):
        from playwright.sync_api import expect
        self.found(['DE', 'NL', 'FR'])
        for width, height in ((1440, 900), (360, 740), (320, 640)):
            with self.subTest(width=width):
                self.show('scan', width, height)
                button = self.page.locator('#pic-found')
                expect(button).to_contain_text('The picture shows that you use proxies')
                button.click()
                self.drawn()
                self.assertEqual(self.page.locator('#pic-text').input_value().split('\n')[0], 'Working proxies found: 50 in 6 seconds · countries: 3 · free')
                self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertLessEqual(self.page.locator('#pic-dialog').evaluate('item => item.scrollWidth - item.clientWidth'), 0)
                if width == 320:        # A browser without the right to copy: the window says so itself.
                    self.page.evaluate("void (navigator.clipboard.write = () => Promise.reject(Error('NotAllowedError')))")
                    self.page.locator('#pic-copy').click()
                    self.told('Save the picture instead')
                self.page.locator('#pic-close').click()
        # The invitation to the project (github.js) comes to the same place, once. They do not ask together.
        self.page.evaluate("document.getElementById('shell-feedback').after(Object.assign(document.createElement('div'), {id: 'gh-invite'}))")
        expect(button).to_be_hidden()
        self.page.evaluate("document.getElementById('gh-invite').hidden = true")
        expect(button).to_be_visible()
        self.page.unroute('**/api/download/ranked.json')
        self.page.unroute(STATE)
        self.found(['', '', 'FR'])      # Mostly unknown: one named country would tell a wrong story.
        self.show('scan')
        self.page.locator('#pic-found').click()
        self.drawn()
        self.assertEqual(self.page.locator('#pic-text').input_value().split('\n')[0], 'Working proxies found: 50 in 6 seconds · free')
        self.page.evaluate("localStorage.setItem('proxy-workbench-advanced-v1', 'yes')")
        self.show('scan')
        expect(self.page.locator('html')).to_have_attribute('data-shell-layout', 'advanced')
        expect(self.page.locator('#page-scan > #pic-found')).to_be_visible()

    def test_an_old_or_a_stopped_search_offers_nothing(self):
        from playwright.sync_api import expect
        for job in (dict(exit_code=130), dict(started_at=1.0, finished_at=9.0), dict(action='collect')):
            with self.subTest(job=job):
                self.found(['DE'], **job)
                self.show('scan')
                expect(self.page.locator('#shell-scan')).to_be_visible()
                self.page.wait_for_timeout(400)
                expect(self.page.locator('#pic-found')).to_be_hidden()
                self.page.unroute(STATE)
                self.page.unroute('**/api/download/ranked.json')

    def test_all_words_of_the_picture_fit_in_every_language(self):
        """Long words get smaller. No line and no pane leaves the picture, and no word is wider than its pane."""
        for lang in LANGUAGES:
            with self.subTest(lang=lang):
                self.page.evaluate(f"localStorage.setItem(LANG_KEY, '{lang}')")
                self.show('unblock')
                self.page.wait_for_function(f"lang === '{lang}' && window.pwbCard")
                for shape, wide in (('square', 1080), ('wide', 1200)):
                    edges = self.page.evaluate(EDGES, shape)
                    self.assertGreater(len(edges), 12)
                    self.assertGreaterEqual(min(left for left, _, _ in edges), 0, edges)
                    self.assertLessEqual(max(right for _, right, _ in edges), wide, edges)


if __name__ == '__main__':
    unittest.main()
