"""The window "What opens and what is wrong with a site": its words, and each of its answers in Chrome."""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import re
from runpy import run_path
import tempfile
import unittest
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node, passed


ROOT = web_support.ROOT
UI = ROOT / 'proxy_workbench' / 'ui'
JS, HTML = ROOT / 'frontend' / 'app' / 'site-doctor.js', ROOT / 'frontend' / 'index' / 'site-doctor.html'
USUAL = ('youtube.com', 'instagram.com', 'tiktok.com', 'facebook.com', 'x.com', 'web.telegram.org', 'web.whatsapp.com', 'discord.com')
AI = ('chatgpt.com', 'claude.ai', 'gemini.google.com', 'copilot.microsoft.com')


class Sources(unittest.TestCase):
    def test_nothing_of_a_stranger_becomes_markup(self):
        source = JS.read_text('utf-8') + HTML.read_text('utf-8')
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'style='):
            self.assertNotIn(sink, source)
        ids = Counter(re.findall(r'\sid="([^"]+)"', (UI / 'index.html').read_text('utf-8')))
        self.assertEqual([name for name, count in ids.items() if count > 1], [])

    def test_every_word_exists_in_both_languages_with_the_same_places(self):
        found = run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))['catalogs'](UI)
        words = {code: {key: text for key, text in found[code][0].items() if key.startswith('workspace.siteDoctor.')} for code in ('en', 'ru')}
        self.assertEqual(set(words['en']), set(words['ru']))
        for key, text in words['en'].items():
            with self.subTest(key=key):
                self.assertEqual(set(re.findall(r'{(\w+)}', text)), set(re.findall(r'{(\w+)}', words['ru'][key])))
                self.assertNotIn('\u2014', text + words['ru'][key])
        source = JS.read_text('utf-8') + HTML.read_text('utf-8')
        wanted = {key for key in re.findall(r"say\('([\w.]+\w)'[,)]", source) + re.findall(r'siteDoctor\.([\w.]+)"', source)}
        self.assertEqual({key for key in wanted if 'workspace.siteDoctor.' + key not in words['en']}, set())

    def test_the_list_is_the_one_of_the_phone(self):
        phone = (ROOT / 'native/android-vpn/src/check/ServiceDesk.java').read_text('utf-8')
        names = re.findall(r'\{"([\w.]+)", "([\w ]+)"\}', phone[phone.index('USUAL = '):].split(';')[0])
        self.assertEqual(tuple(host for host, _ in names), USUAL)
        source = JS.read_text('utf-8')
        for host, name in names:
            self.assertIn(f"['{host}', '{name}']", source)

    def test_the_service_gives_back_the_names_that_the_page_asks(self):
        from proxy_workbench.unblock.service import sites
        self.assertEqual(sites.clean([*USUAL, *AI]), [*USUAL, *AI])
        self.assertEqual(sites.MAX_SITES, 8)


WAIT = 40_000                       # Only a failure takes long. A busy machine is not one.


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Window(unittest.TestCase):
    LANG, WIDTH, HEIGHT = 'en', 1280, 900

    def setUp(self):
        from playwright.sync_api import expect, sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin
        self.expect = expect
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub, self.codes, self.slow = Stub(), {}, dict(code='ok', status=200, site_ms=120, reference_ms=80)
        state = self.stub.state
        state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        state['nodes'] = [node(1, name='Alpha', last=passed(42)), node(2, name='Beta', last=passed(70))]
        state['session'].update(running=True, phase='connected', mode='all', port=17890, way='key', since=1790000000, sites='connection',
                                current=dict(id='n1', name='Alpha', latency_ms=42, tool=None, source='personal'))
        state['options'].update(mode='all', strategy='auto', must_open=['own.example', 'www.youtube.com'], hide_address=False, shield='one')
        state['pins'] = dict(enabled=False, paused=None, items=[], waiting=[])
        self.stub.replies.update({'sites.check': self.check, 'sites.slow': self.ask_slow, 'sites.retry': self.retry, 'media.check': self.media,
                                  'site.pin': self.pin, 'site.unpin': self.unpin, 'site.pin.answer': self.answer})
        self.errors, self.questions = [], []
        play = self.enterContext(sync_playwright())
        browser = play.chromium.launch(headless=True, channel='chrome')
        self.addCleanup(browser.close)
        self.page = page = browser.new_page(viewport=dict(width=self.WIDTH, height=self.HEIGHT), locale='en-US')
        page.set_default_navigation_timeout(90_000)
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.on('dialog', lambda dialog: (self.questions.append(dialog.message), dialog.accept()))

        def route(found):
            url = found.request.url
            if url.startswith(self.url + 'api/unblock'):
                body = self.stub.handle(found.request.post_data_json or {})
            elif re.match(re.escape(self.url) + 'api/(settings|state|collections|desktop)', url):
                body = dict(ok=True, running=False, collections=[], autostart=dict(supported=False, enabled=False))
            elif url.startswith(self.url):
                return found.continue_()
            else:
                return found.abort()
            found.fulfill(status=200, content_type='application/json', body=json.dumps(body))
        page.route('**/*', route)

    # What the service would say

    def check(self, body):
        running = self.stub.state['session']['running']
        if self.stub.state['options']['hide_address'] and not running and not body.get('agree'):
            return dict(ok=False, code='shows_address')
        rows = [dict(site=site, ok=site not in self.codes, code=self.codes.get(site)) for site in body['sites']]
        return self.stub.job('sites.check', self.after_check, dict(through=running, country='NL', checks=rows))

    def after_check(self):
        pass

    def ask_slow(self, body):
        return self.stub.job('sites.slow', lambda: None, dict(dict(other_ms=90, peers=1, bytes=2048), **self.slow))

    def retry(self, body):
        def moved():
            self.stub.state['session']['current'] = dict(id='n2', name='Beta', latency_ms=70, tool=None, source='personal')
        return self.stub.job('sites.retry', moved, dict(site=body['site'], previous='n1', before='site_refused', current='n2', changed=True, code=None))

    def media(self, body):
        return self.stub.job('media.check', lambda: None, dict(through=True, country='NL', checks=[
            dict(site='www.capcut.com', ok=False, code='site_country', part='/templates', service='capcut'),
            dict(site='www.youtube.com', ok=True, code=None, part='/watch?v=jNQXAC9IVRw', service='youtube')]))

    def pin(self, body):
        pins = self.stub.state['pins']
        pins['items'] = [*pins['items'], dict(site=body['site'], server=body.get('id') or 'n1', name='Alpha', state='paused' if pins['paused'] else 'active')]
        return dict(ok=True, **pins)

    def unpin(self, body):
        pins = self.stub.state['pins']
        pins['items'] = [row for row in pins['items'] if row['site'] != body['site']]
        return dict(ok=True, **pins)

    def answer(self, body):
        pins = self.stub.state['pins']
        row = next(row for row in pins['waiting'] if row['site'] == body['site'])
        if body['choice'] == 'wait':
            row['waiting'] = True
        else:
            pins['waiting'].remove(row)
        return dict(ok=True, **pins)

    def gone(self):
        self.stub.state['pins'].update(
            enabled=True, items=[dict(site='claude.ai', server='n9', name='Gamma', state='waiting', reason='node_unavailable')],
            waiting=[dict(site='claude.ai', server='n9', name='Gamma', reason='node_unavailable', waiting=False, choices=['wait', 'switch', 'unpin'])])

    # The page

    def open(self, *, window=True):
        self.page.goto(self.url + '#unblock', wait_until='domcontentloaded')
        self.page.evaluate('code => localStorage.setItem("proxy-workbench-lang", code)', self.LANG)
        self.page.reload(wait_until='domcontentloaded')
        self.page.wait_for_selector('#page-unblock.ob-ready', timeout=60000)
        self.panel = self.page.locator('#ob-site-doctor')
        if window:
            self.page.evaluate('() => document.querySelector("#ob-sd-ways").click()')
            self.expect(self.panel).to_be_visible()
        return self.panel

    def sent(self, action):
        return [{key: value for key, value in call.items() if key not in ('action', 'async')} for call in self.stub.calls if call['action'] == action]

    def see(self, part, text):
        self.expect(self.panel.locator('#ob-sd-' + part)).to_contain_text(text, timeout=WAIT)

    def row(self, site):
        return self.panel.locator(f'#ob-sd-opens-list [data-site="{site}"]')

    def done(self):
        self.assertEqual((self.errors, self.stub.refused), ([], []))

    # The first card

    def test_what_opens_and_another_server_for_a_closed_site(self):
        self.open(window=False)
        self.page.locator('#ob-sd-hero').click()                        # The way from the main screen.
        self.expect(self.panel).to_be_visible()
        self.see('opens-way', 'through the server')
        self.assertEqual(self.panel.locator('#ob-sd-opens-list .ob-sd-row').count(), 13, 'YouTube is there once')
        self.assertEqual(self.panel.locator('#ob-sd-opens-list .ob-sd-badge').count(), 0)
        self.codes = {'instagram.com': 'site_refused', 'chatgpt.com': 'site_captcha', 'x.com': 'site_country'}
        self.panel.locator('#ob-sd-opens-run').click()
        self.see('opens-state', '10 of 13 open')
        self.assertEqual(self.sent('sites.check'), [dict(sites=[*USUAL, *AI]), dict(sites=['own.example'])])
        for site, text in (('youtube.com', 'Opens'), ('instagram.com', 'Does not open'), ('chatgpt.com', 'Wants to see that you are a human')):
            self.expect(self.row(site).locator('.ob-sd-badge')).to_have_text(text)
        self.expect(self.row('instagram.com')).to_contain_text('refuses this address')
        self.expect(self.row('x.com')).to_contain_text('closed for this country')
        first = self.panel.locator('#ob-sd-opens-list .ob-sd-row').evaluate_all('rows => rows.slice(0, 3).map(row => row.dataset.site)')
        self.assertEqual(first, ['instagram.com', 'x.com', 'chatgpt.com'])
        self.assertEqual(self.row('youtube.com').locator('button').count(), 0)
        self.row('instagram.com').locator('button').click()
        self.see('opens-note', 'Beta')
        self.assertEqual(self.sent('sites.retry'), [dict(site='instagram.com')])
        self.expect(self.row('instagram.com').locator('.ob-sd-badge')).to_have_text('Opens')
        # What the old server opened says nothing about the new one.
        self.assertEqual(self.panel.locator('#ob-sd-opens-list .ob-sd-badge').count(), 1)
        self.done()

    def test_answers_of_another_server_are_never_shown_as_those_of_this_one(self):
        panel = self.open()

        def moved():
            self.stub.state['session']['current'] = dict(id='n2', name='Beta', latency_ms=70, tool=None, source='personal')
        self.after_check = moved
        panel.locator('#ob-sd-opens-run').click()
        self.see('opens-note', 'The server changed during the check')
        self.assertEqual(panel.locator('#ob-sd-opens-list .ob-sd-badge').count(), 0)
        self.after_check = lambda: None
        panel.locator('#ob-sd-opens-run').click()
        self.see('opens-state', '13 of 13')
        self.stub.state['session']['current'] = dict(id='n1', name='Alpha', latency_ms=42, tool=None, source='personal')
        self.expect(panel.locator('#ob-sd-opens-list .ob-sd-badge')).to_have_count(0, timeout=WAIT)
        self.done()

    def test_a_direct_check_says_who_sees_what_and_asks_once(self):
        state = self.stub.state
        state['session'].update(running=False, phase='stopped', current=None, port=None, way=None, since=None)
        state['options'].update(hide_address=True, must_open=[f's{number}.example' for number in range(8)])
        self.codes = {'x.com': 'site_unreachable'}
        panel = self.open()
        self.see('opens-way', 'the sites see your usual address')
        panel.locator('#ob-sd-opens-run').click()
        self.see('opens-state', '19 of 20')
        self.assertEqual(len(self.questions), 1, self.questions)
        self.assertEqual([call.get('agree') for call in self.sent('sites.check')], [None, True, True])
        self.see('opens-hint', 'Connect first')
        self.assertEqual(self.row('x.com').locator('button').count(), 0)
        # The other card needs a server. It does not pretend, and it knows who helps without one.
        self.expect(panel.locator('#ob-sd-ask')).to_be_hidden()
        self.see('offline-text', 'only through a server')
        panel.locator('#ob-sd-offline-other').click()
        self.expect(self.page.locator('#ob-why')).to_be_visible()
        self.done()

    def test_where_only_some_sites_use_the_server_nothing_else_is_said(self):
        self.stub.state['session'].update(mode='blocked')
        self.codes = {'x.com': 'site_unreachable'}
        panel = self.open()
        self.see('opens-way', 'through the server or directly')
        panel.locator('#ob-sd-opens-run').click()
        self.see('opens-hint', 'when all sites go through the server')
        self.assertEqual(self.row('x.com').locator('button').count(), 0)
        self.see('offline-text', 'when all sites go through the server')
        self.stub.state['session'].update(mode='all', way='without_server', current=None)
        self.see('opens-way', 'without a server')
        self.stub.state['session'].update(way='key', selected=True, current=dict(id='n1', name='Alpha', latency_ms=42, tool=None, source='personal'))
        self.see('opens-way', 'Alpha')
        self.assertNotIn('go past the connection', panel.locator('#ob-sd-opens-way').inner_text())
        self.stub.state['session']['sites'] = 'direct'                  # Connected, but the computer does not use it.
        self.see('opens-way', 'go past the connection now')
        panel.locator('#ob-sd-opens-run').click()
        self.see('opens-hint', 'You have chosen the server yourself')
        self.done()

    def test_a_check_can_be_stopped(self):
        self.stub.steps = 10_000
        self.stub.replies['cancel'] = lambda body: next(
            row.update(state='cancelled', code='cancelled') for row in self.stub.state['jobs'] if row['id'] == body['job']) or dict(ok=True)
        panel = self.open()
        panel.locator('#ob-sd-opens-run').click()
        self.see('opens-state', 'Checked sites')
        panel.locator('#ob-sd-opens-stop').click()
        self.see('opens-note', 'Cancelled')
        self.expect(panel.locator('#ob-sd-opens-run')).to_be_enabled()
        self.assertEqual(len(self.sent('sites.check')), 1)
        self.done()

    # The second card

    def test_each_cause_has_its_sentence_and_the_step_that_helps(self):
        panel = self.open()
        for slow, title, text, other in (
                (dict(code='site', status=403, site_ms=90, reference_ms=80), 'It is the site', 'does not accept the address', True),
                (dict(code='site', status=429, site_ms=90, reference_ms=80), 'It is the site', 'does not accept the address', True),
                (dict(code='site', status=0, site_ms=3000, reference_ms=80), 'It is the site', 'does not answer through this server', True),
                (dict(code='site', status=200, site_ms=1900, reference_ms=80), 'It is the site', 'answers slowly', True),
                (dict(code='site', status=200, site_ms=200, reference_ms=80), 'It is the site', 'robot check', True),
                (dict(code='site', status=503, site_ms=200, reference_ms=80), 'It is the site', 'error 503', False),
                (dict(code='server', status=0, site_ms=3000, reference_ms=3000), 'It is the server', 'another server was fast', True),
                (dict(code='network', status=200, site_ms=2000, reference_ms=1900), 'It is your internet', 'Several servers are slow', False),
                (dict(code='ok', status=200, site_ms=200, reference_ms=90), 'answer quickly', 'shop.example is fine', False),
                (dict(code='unknown', status=0, site_ms=10, reference_ms=90), 'not clear', 'Repeat it', True)):
            with self.subTest(slow=slow):
                self.slow = slow
                panel.locator('#ob-sd-host').fill('https://me:secret@Shop.Example:443/login?token=secret#part')
                panel.locator('#ob-sd-why-run').click()
                self.see('answer-title', title)
                self.see('answer-text', text)
                self.assertEqual('primary' in panel.locator('#ob-sd-retry').get_attribute('class'), other)
                self.assertEqual('no answer' in panel.locator('#ob-sd-facts').inner_text(), not slow['status'])
        # Only the name goes to the service and stays on the page.
        self.assertEqual({call['site'] for call in self.sent('sites.slow')}, {'shop.example'})
        self.expect(panel.locator('#ob-sd-host')).to_have_value('shop.example')
        self.expect(panel.locator('#ob-sd-media')).to_be_hidden()       # That is not a place for videos.
        panel.locator('#ob-sd-retry').click()
        self.see('why-note', 'Beta')
        panel.locator('#ob-sd-chips button', has_text='Video services').click()
        self.see('videos-list', 'CapCut')
        self.see('videos-list', 'closed for this country')
        self.assertEqual(self.sent('media.check'), [dict(targets=['video'])])
        self.assertNotIn('jNQXAC9IVRw', panel.inner_text())
        self.done()

    def test_a_site_with_a_server_of_its_own_is_not_compared_again_and_again(self):
        self.stub.state['pins']['items'] = [dict(site='shop.example', server='n2', name='Beta', state='active')]
        panel = self.open()
        for status, text in ((200, 'answers through the server'), (0, 'does not open through the server')):
            self.slow = dict(code='unknown', status=status, site_ms=200, reference_ms=90)
            panel.locator('#ob-sd-host').fill('www.shop.example')
            panel.locator('#ob-sd-why-run').click()
            self.see('answer-title', 'a server of its own')
            self.see('answer-text', text)
            self.assertNotIn('primary', panel.locator('#ob-sd-retry').get_attribute('class'))
        self.done()

    def test_a_refusal_of_the_service_is_said_in_words(self):
        panel = self.open()
        for code, text in (('shield_on', 'The chosen protection'), ('invalid_selection', 'You have chosen the server yourself'),
                           ('busy', 'previous action is still running'), ('invalid_domain', 'for example example.org'),
                           ('local_server', 'a program on your computer'), ('not_running', 'First connect this computer'),
                           ('cancelled', 'The server changed during the check')):
            self.stub.replies['sites.retry'] = dict(ok=False, code=code)
            panel.locator('#ob-sd-host').fill('shop.example')
            panel.locator('#ob-sd-retry').click()
            self.see('why-note', text)
        self.stub.state['pins']['items'] = [dict(site='shop.example', server='n1', name='Alpha', state='active')]
        self.stub.replies['sites.retry'] = dict(ok=False, code='shield_on')
        panel.locator('#ob-sd-retry').click()
        self.see('why-note', 'already chosen a server or a country for shop.example')
        self.done()

    def test_pinning_a_site_and_taking_it_back(self):
        self.stub.state['nodes'].append(node(3, name='Helper', server='127.0.0.1', last=passed(5)))
        panel = self.open()
        panel.locator('#ob-sd-host').fill('chatgpt')
        self.assertEqual(panel.locator('#ob-sd-server option').all_inner_texts(), ['Present server: \u2068Alpha\u2069', '\u2068Beta\u2069'])
        panel.locator('#ob-sd-server').select_option('n2')
        panel.locator('#ob-sd-pin').click()
        self.see('why-note', 'now opens only through the chosen server')
        self.see('pins-list', 'Works')
        panel.locator('#ob-sd-pins-list button').click()
        self.expect(panel.locator('#ob-sd-pins')).to_be_hidden(timeout=WAIT)
        self.assertEqual((self.sent('site.pin'), self.sent('site.unpin')), ([dict(site='chatgpt', id='n2')], [dict(site='chatgpt')]))
        # Protection comes first, and the page does not promise anything else.
        self.stub.state['pins']['paused'] = 'shield_on'
        panel.locator('#ob-sd-pin').click()
        self.see('why-note', 'it does not work now')
        self.see('pins-paused', 'Protection comes first')
        self.see('pins-list', 'Paused')
        self.done()

    def test_the_question_about_a_server_that_has_gone(self):
        self.gone()
        self.open(window=False)
        box = self.page.locator('#ob-sd-hero-gone')
        self.expect(box).to_contain_text('is closed until you decide', timeout=WAIT)
        # The button names the server that will get the site, and that one works now.
        box.locator('button', has_text='Change to').click()
        self.expect(box).to_be_hidden(timeout=WAIT)
        self.assertEqual(self.sent('site.pin.answer'), [dict(site='claude.ai', choice='switch', id='n1')])
        self.gone()
        self.expect(box).to_be_visible(timeout=WAIT)
        box.locator('button', has_text='Wait').click()
        self.expect(box).to_be_hidden(timeout=WAIT)                    # It was answered. The window still shows it.
        self.page.evaluate('() => document.querySelector("#ob-sd-ways").click()')
        self.see('gone-list', 'Waiting for the server')
        self.panel.locator('#ob-sd-gone-list select').select_option('n2')
        self.panel.locator('#ob-sd-gone-list button', has_text='Change the server').click()
        self.expect(self.panel.locator('#ob-sd-gone')).to_be_hidden(timeout=WAIT)
        self.assertEqual(self.sent('site.pin.answer')[1:], [dict(site='claude.ai', choice='wait'), dict(site='claude.ai', choice='switch', id='n2')])
        self.done()

    def test_an_answer_that_fails_on_the_main_screen_says_why(self):
        self.gone()
        self.stub.replies['site.pin.answer'] = dict(ok=False, code='node_unavailable')
        self.open(window=False)
        self.page.locator('#ob-sd-hero-gone button', has_text='Change to').click()
        self.expect(self.panel).to_be_visible(timeout=WAIT)
        self.assertGreater(len(self.panel.locator('#ob-sd-pins-note').inner_text()), 20)
        self.done()

    def test_a_long_public_list_stays_short_and_quick_here(self):
        self.stub.state['nodes'] += [node(number, name=f'Public {number}', source='public', last=passed(number) if number % 2 else None)
                                     for number in range(10, 4010)]
        panel = self.open()
        panel.locator('#ob-sd-host').fill('shop.example')
        names = panel.locator('#ob-sd-server option').all_inner_texts()
        self.assertEqual((len(names), 'Beta' in names[1], 'Public 11' in names[2]), (51, True, True))
        # A letter in the field draws the whole card anew.
        spent = self.page.locator('#ob-sd-host').evaluate('''field => { const start = performance.now();
            for (let turn = 0; turn < 20; turn++) field.dispatchEvent(new Event('input')); return (performance.now() - start) / 20; }''')
        self.assertLess(spent, 40)
        self.done()

    def test_the_way_from_the_help(self):
        self.open(window=False)
        self.page.evaluate('() => showTab("help")')
        self.page.locator('#help-tree details[data-help="computer"] > summary').click()
        self.page.locator('#help-tree details[data-help="nothing"] > summary').click()
        self.page.locator('#help-tree .ob-sd-help').click()
        self.expect(self.panel).to_be_visible()
        self.done()


class Narrow(Window):
    """The same answers on a phone, from right to left."""
    LANG, WIDTH, HEIGHT = 'en', 375, 812

    def done(self):
        for direction in ('ltr', 'rtl'):
            self.page.evaluate('way => { document.documentElement.dir = way; }', direction)
            self.assertFalse(self.page.evaluate('() => document.documentElement.scrollWidth > innerWidth'))
            # A window that has just been opened is still sliding in.
            self.page.wait_for_function('''() => ![...document.querySelectorAll("#ob-site-doctor *, #ob-sd-hero-gone *")].some(item => {
                const box = item.getBoundingClientRect();
                return box.width && (box.left < -1 || box.right > innerWidth + 1);
            })''', timeout=WAIT)
        super().done()


if __name__ == '__main__':
    unittest.main()
