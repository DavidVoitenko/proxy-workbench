"""The page while the application exchanges itself: it waits for the new one and opens again by itself."""
import json
from pathlib import Path
import unittest

UI = Path(__file__).resolve().parents[1] / 'proxy_workbench/ui'
PAGE = """<!doctype html><title>Page</title><span id=version-notice hidden></span><div id=version-settings></div>
<script>
  let currentTab = 'help';
  const showTab = () => {}, t = key => key, uiLabel = (key, values) => key + ' ' + Object.values(values || {}).join(' ');
  const api = async (path, body) => (await fetch('/ask', {method: 'POST', body: JSON.stringify(body || {})})).json();
</script><script src="/version-notice.js"></script>"""


class UpdatePage(unittest.TestCase):
    def setUp(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is not installed')
        self.instance, self.phases, self.loads = 'old', ['available'], 0
        try:
            chromium = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        except Exception as exc:
            self.skipTest(f'Chrome is not installed: {type(exc).__name__}')
        self.addCleanup(chromium.close)
        self.page = chromium.new_page()
        self.page.route('**/*', self.answer)

    def answer(self, route):
        path = route.request.url.split('page.test')[1]
        if path == '/version-notice.js':
            return route.fulfill(content_type='text/javascript', body=(UI / 'version-notice.js').read_text('utf-8'))
        if self.instance is None:
            return route.abort()
        if path != '/ask':
            self.loads += route.request.method == 'GET'
            return route.fulfill(content_type='text/html', headers={'X-Workbench-Instance': self.instance}, body=PAGE)
        phase = self.phases.pop(0) if len(self.phases) > 1 else self.phases[0]
        new = self.instance == 'new'
        if json.loads(route.request.post_data) == {'action': 'self-install'} and self.phases == ['gone']:
            self.instance = None                # It answers once more, and before the next question it has left.
        return route.fulfill(content_type='application/json', body=json.dumps(dict(own=dict(
            kind='appimage', can_install=True, auto=True, phase='current' if new else phase, version='' if new else '4.0.1',
            current='4.0.1' if new else '4.0.0', code='', notes='', url='https://page.test/', command='', updated=''))))

    def test_a_program_that_leaves_before_the_second_question_is_waited_for(self):
        """The file came so fast that the page had only seen `looking`. It stayed there with the buttons of the old program."""
        from playwright.sync_api import expect
        self.phases = ['available', 'looking', 'gone']
        self.page.goto('https://page.test/')
        self.page.get_by_role('button', name='selfUpdate.now', exact=True).click()
        dialog = self.page.locator('#version-details')
        expect(dialog).to_contain_text('selfUpdate.restarting 4.0.1', timeout=8000)
        self.assertEqual(self.loads, 1)
        self.instance = 'new'
        expect(self.page.locator('#version-settings h3')).to_contain_text('4.0.1', timeout=8000)
        self.assertEqual(self.loads, 2)
        expect(dialog).to_be_hidden()


if __name__ == '__main__':
    unittest.main()
