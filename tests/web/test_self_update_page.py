"""The page while the application exchanges itself: it waits for the new one and opens again by itself."""
import json
from pathlib import Path
import unittest

UI = Path(__file__).resolve().parents[2] / 'proxy_workbench/ui'
PAGE = """<!doctype html><title>Page</title><span id=version-notice hidden></span><div id=version-settings></div>
<script>
  let currentTab = 'help';
  const showTab = () => {}, t = key => key, uiLabel = (key, values) => key + ' ' + Object.values(values || {}).join(' ');
  const told = [], toast = (text, error) => told.push([text.trim(), error]);
  const patience = {};
  const api = async (path, body, options) => { if (options) patience[body.action] = options.timeoutMs; return (await fetch('/ask', {method: 'POST', body: JSON.stringify(body || {})})).json(); };
</script><script src="/version-notice.js"></script>"""


class UpdatePage(unittest.TestCase):
    def setUp(self):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            self.skipTest('Playwright is not installed')
        self.instance, self.phases, self.loads, self.code = 'old', ['available'], 0, ''
        self.keep, self.supported, self.asked = False, True, []
        try:
            chromium = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True)
        except Exception as exc:
            self.skipTest(f'Chrome is not installed: {type(exc).__name__}')
        self.addCleanup(chromium.close)
        self.page = chromium.new_page()
        self.kind = 'appimage'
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
        self.asked.append(json.loads(route.request.post_data))
        if self.asked[-1].get('action') == 'self-keep-connection':
            self.keep = self.asked[-1]['enabled']
        if json.loads(route.request.post_data) == {'action': 'self-install'} and self.phases == ['gone']:
            self.instance = None                # It answers once more, and before the next question it has left.
        return route.fulfill(content_type='application/json', body=json.dumps(dict(own=dict(
            kind=self.kind, can_install=True, auto=True, phase='current' if new else phase, version='' if new else '4.0.1',
            current='4.0.1' if new else '4.0.0', code=self.code, failed='4.0.1' if self.code else '', notes='',
            url='https://page.test/', command='', updated='4.0.0' if new else '',
            keep_connection=self.keep, handover_supported=self.supported))))

    def test_each_reason_of_an_update_that_failed_has_its_own_sentence(self):
        """Nothing was downloaded yet when a signature or an address is wrong, so nothing could be "deleted" either."""
        from playwright.sync_api import expect
        for self.code, key in (('wrong_checksum', 'wrong'), ('not_signed', 'untrusted'), ('unsafe_address', 'untrusted'), ('bad_release', 'untrusted'),
                               ('in_use', 'inUse'), ('no_space', 'space'), ('not_writable', 'failed'), ('offline', 'offline')):
            with self.subTest(code=self.code):
                self.page.goto('https://page.test/')
                expect(self.page.locator('#self-update-status')).to_contain_text('selfUpdate.' + key + ' ')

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
        self.assertEqual(self.page.evaluate('told'), [['selfUpdate.done 4.0.1', False]])
        self.page.reload()
        expect(self.page.locator('#version-settings h3')).to_contain_text('4.0.1')
        self.assertEqual(self.page.evaluate('told'), [], 'once is enough')

    def test_a_version_out_of_a_file_without_internet_is_installed_like_every_other(self):
        """open-kit.js has saved and checked the file. Here it is taken, and then the same press and the same wait follow."""
        from playwright.sync_api import expect
        self.phases = ['current', 'ready', 'installing', 'gone']
        self.page.goto('https://page.test/')
        expect(self.page.locator('#self-update-status')).to_be_visible()
        self.assertTrue(self.page.evaluate('pwbKitUpdate.can()'))
        self.assertEqual(self.page.evaluate("pwbKitUpdate.run('4.0.1')"), 'ready')
        expect(self.page.locator('#version-details')).to_contain_text('selfUpdate.restarting 4.0.1', timeout=8000)
        self.assertEqual([item for item in self.asked if item], [dict(action='self-kit', version='4.0.1'), dict(action='self-install')])

    def test_a_program_that_does_not_leave_is_not_called_updated(self):
        """It has said no to the press, or the file did not open. The page of the file then offers the file itself."""
        for phases in (['current', 'ready', 'ready'], ['current', 'by_hand', 'available']):
            with self.subTest(phases):
                self.phases = list(phases)
                self.page.goto('https://page.test/')
                self.page.wait_for_selector('#self-update-status')
                self.assertEqual(self.page.evaluate("pwbKitUpdate.run('4.0.1')"), '')
                self.assertIn(dict(action='self-install'), self.asked)
        self.phases = ['current', 'by_hand', 'by_hand']
        self.page.goto('https://page.test/')
        self.page.wait_for_selector('#self-update-status')
        self.assertEqual(self.page.evaluate("pwbKitUpdate.run('4.0.1')"), 'by_hand')

    def test_an_old_disk_has_time_to_copy_the_file(self):
        self.phases = ['current', 'ready', 'ready']
        self.page.goto('https://page.test/')
        self.page.wait_for_selector('#self-update-status')
        self.page.evaluate("pwbKitUpdate.run('4.0.1')")
        self.assertEqual(self.page.evaluate('patience'), {'self-kit': 600000})

    def test_a_file_that_was_not_taken_installs_nothing(self):
        self.phases = ['current']
        self.page.goto('https://page.test/')
        self.page.wait_for_selector('#self-update-status')
        self.assertEqual(self.page.evaluate("pwbKitUpdate.run('4.0.2')"), '')
        self.assertNotIn(dict(action='self-install'), self.asked)

    def test_the_connection_is_kept_only_after_a_choice(self):
        from playwright.sync_api import expect
        self.phases = ['current']
        self.page.goto('https://page.test/')
        keep = self.page.get_by_role('checkbox', name='selfUpdate.keep')
        expect(keep).not_to_be_checked()
        keep.check()
        expect(keep).to_be_checked()
        self.assertIn(dict(action='self-keep-connection', enabled=True), self.asked)
        self.page.reload()
        expect(keep).to_be_checked()
        self.supported = False                  # Windows: nothing is offered that cannot work.
        self.page.reload()
        expect(self.page.locator('#self-update-status')).to_be_visible()
        expect(keep).to_have_count(0)

    def test_a_package_of_linux_promises_nothing_that_needs_a_password(self):
        from playwright.sync_api import expect
        self.kind, self.phases = 'deb', ['available']
        self.page.goto('https://page.test/')
        settings = self.page.locator('#version-settings')
        expect(settings).to_contain_text('selfUpdate.newsHint')
        self.assertNotIn('selfUpdate.hint', settings.inner_text())
        expect(self.page.get_by_role('checkbox', name='selfUpdate.news')).to_be_visible()
        expect(self.page.get_by_role('checkbox', name='selfUpdate.keep')).to_have_count(0)
        expect(settings.get_by_role('button', name='selfUpdate.now', exact=True)).to_be_visible()
        self.phases = ['by_hand']
        self.page.reload()
        expect(settings.get_by_role('button', name='selfUpdate.open', exact=True)).to_be_visible()

    def test_the_way_back_is_said_in_one_sentence(self):
        from playwright.sync_api import expect
        self.code, self.phases = 'does_not_start', ['current']
        self.page.goto('https://page.test/')
        expect(self.page.locator('#self-update-status')).to_contain_text('selfUpdate.failed')
        self.assertEqual(self.page.evaluate('told'), [['selfUpdate.failed', True]])
        self.page.reload()
        expect(self.page.locator('#self-update-status')).to_contain_text('selfUpdate.failed')
        self.assertEqual(self.page.evaluate('told'), [])


if __name__ == '__main__':
    unittest.main()
