"""Accessible labels, keyboard navigation and a synthetic offline first run."""
from html.parser import HTMLParser
import os
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit

from tests.support.offline_guard import offline_network
from tests.support.web_support import folded


UI = Path(__file__).resolve().parents[2] / 'proxy_workbench' / 'ui'


class Controls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.fields, self.buttons, self.elements = [], [], []
        self.labels, self.text = set(), {}
        self.prompts = {}
        self.label = self.button = None

    def handle_starttag(self, tag, attrs):
        element = dict(attrs)
        self.elements.append(element)
        if tag == 'label':
            self.label = element
            if 'for' in element:
                self.labels.add(element['for'])
        if tag == 'button':
            self.buttons.append(element)
            self.button = element
        if tag == 'span' and self.label is not None and 'id' in element:
            self.prompts[id(self.label)] = element['id']
        if tag in ('input', 'textarea', 'select') and element.get('type') != 'hidden':
            self.fields.append((element, self.label))

    def handle_data(self, data):
        for element in (self.label, self.button):
            if element is not None:
                self.text[id(element)] = self.text.get(id(element), '') + data

    def handle_endtag(self, tag):
        if tag == 'label':
            self.label = None
        if tag == 'button':
            self.button = None

    def named(self, element):
        return element.get('aria-label') or element.get('aria-labelledby') or self.text.get(id(element), '').strip()


class LabelTests(unittest.TestCase):
    def setUp(self):
        self.html = (UI / 'index.html').read_text(encoding='utf-8')
        self.controls = Controls()
        self.controls.feed(self.html)

    def test_control_names_and_focus_order(self):
        fields = self.controls
        self.assertGreater(len(fields.fields), 100)
        script = (UI / 'app.js').read_text(encoding='utf-8')
        for control, label in fields.fields:
            # Dialog prompts are filled with the selected line or count upon opening.
            prompt = fields.prompts.get(id(label))
            if prompt in {'fix-prompt', 'mark-batch-impact', 'marks-note-count'}:
                self.assertIn(f"$('{prompt}').textContent = t(", script)
                continue
            self.assertTrue(fields.named(control) or control.get('id') in fields.labels or
                            (label is not None and fields.named(label)), control)
        # These controls receive their names together with the dynamic count or action.
        dynamic = {'jobs-review-paused', 'fresh-file-save', 'compare-selected', 'view-submit', 'ob-level', 'ob-call-apps-switch'}
        for button in fields.buttons:
            if button.get('id') not in dynamic:
                name = fields.named(button)
                self.assertTrue(name and any(c.isalnum() for c in name), button)
        for element in fields.elements:
            self.assertLessEqual(int(element.get('tabindex', 0)), 0, element)

    def test_control_references_and_quiet_tables(self):
        elements = self.controls.elements
        indexed = {e['id']: e for e in elements if 'id' in e}
        self.assertEqual(len(indexed), sum('id' in e for e in elements))
        for element in elements:
            for attr in ('aria-labelledby', 'aria-controls', 'aria-describedby'):
                for name in element.get(attr, '').split():
                    self.assertIn(name, indexed, element)
            if 'data-tab' in element:
                self.assertEqual(element['aria-controls'], 'page-' + element['data-tab'])
        for name in ('result-table', 'result-rows', 'jobs-list', 'diag-funnel'):
            self.assertEqual(indexed[name].get('aria-live', 'off'), 'off')
        self.assertEqual(indexed['quick-status']['role'], 'status')
        self.assertEqual(indexed['phase']['role'], 'status')
        self.assertEqual(indexed['results-view-tabs']['role'], 'group')

    def test_no_heading_speaks_by_itself(self):
        # VoiceOver in Safari reads a live region inside of a heading with its old text, so "Not connected" was said on connecting.
        # The demo is a copy of the first page and gets its text when it is built.
        pages = [UI / 'index.html', *(page for page in sorted((UI.parents[1] / 'docs').rglob('*.html')) if page.name != 'demo.html')]
        self.assertGreater(len(pages), 20)
        for page in pages:
            for heading in re.findall(r'<h[1-6]\b.*?</h[1-6]>', page.read_text(encoding='utf-8'), re.S):
                self.assertIsNone(re.search(r'aria-live="(?!off)|role="(?:status|alert|log)"', heading), (page.name, heading[:200]))

    def test_generated_service_fields_have_localized_names(self):
        script = (UI / 'app.js').read_text(encoding='utf-8')
        for field in ('url', 'statuses'):
            source = re.search(r'<input data-field="' + field + r'"[^>]+', script).group()
            self.assertIn("attr('aria-label', 'target." + field + "')", source)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in local Chrome check')
class KeyboardBrowserTests(unittest.TestCase):
    def test_keyboard_start_and_copy(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web import app as gui

        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(folded())
        pw = self.enterContext(sync_playwright())
        browser = pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-component-update', '--disable-sync',
            '--host-resolver-rules=MAP * ~NOTFOUND', '--proxy-server=http://127.0.0.1:1'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block', viewport={'width': 1400, 'height': 980})
        self.addCleanup(context.close)
        context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async value => { window.fixtureCopy = value; }}
        });""")
        page = context.new_page()
        page.set_default_timeout(5000)
        settings = dict(gui.defaults(), sources=[], targets=[dict(name='Demo', method='GET',
                        url='http://127.0.0.1:1/', headers={}, statuses=[200])])
        fixture = 'http://127.0.0.1:32000'
        status = dict(running=False, job={}, progress={}, export={}, downloads=[], history=[], tags=[])
        starts, denied, errors = [], [], []
        page.on('pageerror', lambda error: errors.append(type(error).__name__))

        def handle(route):
            # No request is continued, including the first HTML navigation.
            address = urlsplit(route.request.url)
            path = address.path
            if address.scheme != 'http' or address.netloc != '127.0.0.1:31789':
                denied.append(route.request.resource_type)
                return route.abort()
            if path == '/':
                return route.fulfill(path=UI / 'index.html', content_type='text/html; charset=utf-8')
            if re.fullmatch(r'/[a-z-]+\.(js|css)', path):
                return route.fulfill(path=UI / path[1:])
            if path == '/api/start':
                starts.append(route.request.post_data_json.get('quick_start'))
                status.update(job=dict(id='fixture', exit_code=0), progress=dict(generation='test'),
                              export=dict(generation='test', published=True, available=1), downloads=['proxies.txt'])
                return route.fulfill(json={'id':'fixture'})
            if path == '/api/download/proxies.txt':
                return route.fulfill(body=fixture + '\n')
            body = {'/api/settings':settings, '/api/session':{'session':'fixture'},
                    '/api/state':status, '/api/collections':{'collections':[]}}.get(path, {})
            return route.fulfill(json=body)

        context.route('**/*', handle)
        page.goto('http://127.0.0.1:31789/')
        press = page.keyboard.press
        # The first launch asks one question. Its second answer is the proxy part.
        page.wait_for_selector('#first-run h1:focus')
        for key in ('Tab', 'Tab', 'Enter'):
            press(key)
        self.assertTrue(page.locator('#page-scan h1:focus').count())
        page.wait_for_selector('#quick-run')

        def tab_to(selector, steps=32, backwards=False):
            for _ in range(steps):
                if page.evaluate('(selector) => document.activeElement.matches(selector)', selector):
                    return
                press('Shift+Tab' if backwards else 'Tab')
            self.fail('Could not reach ' + selector)

        tab_to('[data-tab="scan"]', backwards=True)
        press('Enter')
        self.assertTrue(page.locator('#page-scan h1:focus').count())
        tab_to('#lang-toggle', backwards=True)
        press('Enter')
        press('ArrowDown')
        self.assertEqual(page.locator('.lang-menu-item:focus').get_attribute('data-code'), 'ru')
        press('Escape')
        self.assertTrue(page.locator('#lang-toggle:focus').count())
        tab_to('#quick-url')
        page.keyboard.type('http://127.0.0.1:1/')
        # The purpose stands behind "More settings", which opens from the keyboard too.
        tab_to('#shell-check-options > summary')
        press('Enter')
        tab_to('#quick-goal')
        press('m')  # Native select typeahead for "My website", including on macOS.
        tab_to('#quick-run', backwards=True)
        press('Enter')
        page.wait_for_selector('#quick-copy:focus')
        press('Enter')
        page.wait_for_function('window.fixtureCopy !== undefined')
        self.assertEqual(page.evaluate('window.fixtureCopy'), fixture)
        self.assertEqual(starts, [True])
        tab_to('#countries-typeahead', steps=60)
        press('ArrowDown')
        self.assertTrue(page.locator('#countries-search:focus').count())
        tab_to('#countries-list-scroll [role=option]')
        press('ArrowDown')
        press('Space')
        self.assertEqual(page.locator('[role=option]:focus').get_attribute('aria-selected'), 'true')
        self.assertEqual(page.locator('#countries-list-scroll [tabindex="0"]').count(), 1)
        press('Escape')
        self.assertTrue(page.locator('#countries-typeahead:focus').count())
        self.assertEqual(page.locator('#countries-typeahead').get_attribute('aria-expanded'), 'false')
        # Inspect actual accessible names, including fields added by app.js.
        for tab in ('scan', 'results', 'gateway', 'sources'):
            if tab != 'scan':
                page.locator(f'[data-tab="{tab}"]').press('Enter')
                self.assertEqual(page.locator(f'#page-{tab} h1:focus').count(), 1)
                page.locator(f'#shell-{tab}-more > summary').press('Enter')
                self.assertTrue(page.locator(f'#shell-{tab}-more').evaluate('fold => fold.open'))
            if tab == 'results':
                table = page.locator('#page-results .table-focus-card > .table-wrap')
                for axis in ('overflowY', 'overflowX'):
                    self.assertIn(table.evaluate('(el, axis) => getComputedStyle(el)[axis]', axis),
                                  ('auto', 'scroll'))
                hint = page.locator('[data-glossary="pac"]')
                hint.press('Enter')
                self.assertIn('PAC', page.locator('#term-description').inner_text())
                press('Escape')
                self.assertEqual(page.locator('[data-glossary="pac"]:focus').count(), 1)
            for role in ('button', 'textbox', 'combobox', 'searchbox', 'checkbox', 'spinbutton'):
                self.assertEqual(page.get_by_role(role, name='', exact=True).count(), 0, (tab, role))
        self.assertEqual(denied, [])
        self.assertEqual(errors, [])
