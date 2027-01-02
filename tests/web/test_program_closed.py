# SPDX-License-Identifier: GPL-3.0-only
"""The program is closed: the open page says so and comes back by itself, and a bookmark opens a page that helps."""
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from tests.support import web_support

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'proxy_workbench' / 'ui'
# A process of its own, so that a stop is a real one: open connections end with it, as they do for a person.
CHILD = '''
import sys
from pathlib import Path
from unittest import mock
from proxy_workbench.web import app
from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support.offline_guard import offline_network
with offline_network(), mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True):
    server = app.make_server(Path(sys.argv[1]), int(sys.argv[2]))
    print(server.server_port, flush=True)
    server.serve_forever(poll_interval=0.05)
'''


class Files(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = web_support.ServerFixture(self.home)
        self.addCleanup(self.server.close)

    def test_the_worker_and_its_script_need_no_session_and_are_never_stale(self):
        import httpx
        for name in ('program-closed-worker', 'program-closed-page'):
            reply = httpx.get(f'http://127.0.0.1:{self.server.server.server_port}/{name}.js', trust_env=False)
            self.assertEqual(reply.status_code, 200, name)
            self.assertIn('javascript', reply.headers['content-type'])
            self.assertIn('no-cache', reply.headers['cache-control'])

    def test_an_installed_program_has_both_files(self):
        listed = (ROOT / 'pyproject.toml').read_text('utf-8')
        for name in ('program-closed-worker', 'program-closed-page'):
            self.assertIn(f'"ui/{name}.js"', listed)

    def test_the_program_signs_its_answers_with_the_name_that_the_page_waits_for(self):
        reply = self.server.client.get('/bootstrap.js')        # Small, open to everybody and never an error.
        self.assertEqual(reply.status_code, 200)
        self.assertTrue(reply.headers['server'].startswith('ProxyWorkbench/'))
        for path in (ROOT / 'frontend/app/program-closed.js', UI / 'program-closed-page.js'):
            self.assertIn("startsWith('ProxyWorkbench/')", path.read_text('utf-8'))
            self.assertIn("fetch('/bootstrap.js'", path.read_text('utf-8'))
        # The worker never answers this question from its store: then a closed program would seem to run.
        self.assertNotIn('bootstrap', (UI / 'program-closed-worker.js').read_text('utf-8'))

    def test_the_worker_keeps_nothing_of_the_person(self):
        worker = (UI / 'program-closed-worker.js').read_text('utf-8')
        self.assertEqual(len(re.findall(r'store\.(?:put|add)\(', worker)), 3)      # The page, its style and its script.
        self.assertNotRegex(worker, r'/api/|localStorage|indexedDB')

    def test_every_rule_of_the_style_is_its_own(self):
        """The page of a bookmark gets only the rules with .gone, so a rule without it would be lost there."""
        style = re.sub(r'/\*.*?\*/', '', (ROOT / 'frontend/style/program-closed.css').read_text('utf-8'), flags=re.S)
        for rule in re.findall(r'(?:^|[}{;])\s*([^{}@;]+)\{', re.sub(r'@keyframes gone-\w+ \{[^}]*\} \}', '', style)):
            self.assertIn('.gone', rule)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.home, self.child = Path(self.enterContext(tempfile.TemporaryDirectory())), None
        self.port = self.start(0)
        self.addCleanup(self.stop)
        self.url = f'http://127.0.0.1:{self.port}/'
        playwright = self.enterContext(sync_playwright())
        name = os.environ.get('PROXY_WORKBENCH_TEST_BROWSER', 'chrome')
        browser = getattr(playwright, name).launch(headless=True) if name != 'chrome' else playwright.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        self.context = browser.new_context(locale='en-US', viewport=dict(width=1280, height=900))
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(20000)
        self.failures = []
        self.page.on('pageerror', lambda error: self.failures.append(str(error)))
        self.addCleanup(self.assertEqual, self.failures, [])

    def start(self, port):
        self.child = subprocess.Popen([sys.executable, '-c', CHILD, str(self.home), str(port)], cwd=ROOT, stdout=subprocess.PIPE, text=True,
                                      env={**os.environ, 'PYTHONPATH': str(ROOT)})
        line = self.child.stdout.readline()
        self.assertTrue(line.strip().isdigit(), line)
        return int(line)

    def stop(self):
        if self.child and self.child.poll() is None:
            self.child.send_signal(getattr(signal, 'SIGKILL', signal.SIGTERM))
            self.child.wait(20)
            self.child.stdout.close()

    def open(self, lang='en'):
        self.context.add_init_script(f"try {{ localStorage.getItem('proxy-workbench-lang') || localStorage.setItem('proxy-workbench-lang', '{lang}') }} catch {{}}")
        self.page.goto(self.url + '#help')
        self.page.locator('#page-help h1').first.wait_for()

    def kept(self):
        """The worker has its picture. A person gives it these seconds without noticing."""
        end = time.monotonic() + 20
        while time.monotonic() < end:
            if self.page.evaluate("caches.match('/program-closed', {cacheName: 'program-closed'}).then(found => Boolean(found))") \
                    and self.page.evaluate("caches.match('/program-closed-page.js', {cacheName: 'program-closed'}).then(found => Boolean(found))"):
                return
            self.page.wait_for_timeout(200)
        self.fail('The worker has kept nothing')

    def test_an_open_page_says_it_and_comes_back_by_itself(self):
        from playwright.sync_api import expect
        self.open()
        self.page.evaluate("window.before = true")
        self.stop()
        window = self.page.locator('dialog.gone')
        expect(window.locator('h1')).to_have_text('Proxy Workbench is closed')
        expect(window.locator('h1')).to_be_focused()
        expect(self.page).to_have_title('Proxy Workbench is closed')
        self.page.keyboard.press('Escape')                                   # Nothing behind it works, so it stays.
        expect(window).to_be_visible()
        self.assertEqual(self.start(self.port), self.port)
        expect(window).to_have_count(0)
        self.assertIsNone(self.page.evaluate('window.before ?? null'))        # A new start of the program means a new page,
        self.assertIn('#help', self.page.url)                                 # at the same place.

    def test_a_text_of_the_person_is_not_thrown_away(self):
        from playwright.sync_api import expect
        self.open()
        self.page.evaluate("showTab('unblock')")
        self.page.evaluate("document.querySelector('#page-help').hidden = true; const box = document.createElement('textarea'); box.id = 'mine'; document.querySelector('#page-unblock').prepend(box)")
        self.page.locator('#mine').press_sequentially('vless')
        self.stop()
        window = self.page.locator('dialog.gone')
        expect(window.locator('h1')).to_have_text('Proxy Workbench is closed')
        self.start(self.port)
        expect(window.locator('h1')).to_have_text('The program runs again')
        window.get_by_role('button', name='Copy the text first').click()
        expect(window).to_have_count(0)
        expect(self.page.locator('#mine')).to_have_value('vless')

    def test_a_bookmark_opens_a_page_that_helps_and_then_the_program(self):
        from playwright.sync_api import expect
        self.open('ar')
        self.kept()
        self.stop()
        other = self.context.new_page()
        other.goto(self.url + '#unblock')
        card = other.locator('body.gone .gone-card')
        expect(card).to_be_visible()
        self.assertEqual(other.evaluate('[document.documentElement.lang, document.documentElement.dir]'), ['ar', 'rtl'])
        self.assertEqual(other.evaluate("getComputedStyle(document.querySelector('.gone-card')).borderTopLeftRadius"), '30px')
        self.start(self.port)
        expect(other.locator('#page-unblock')).to_be_visible()
        self.assertIn('#unblock', other.url)

    def test_who_has_removed_the_program_does_not_meet_it_again(self):
        from playwright.sync_api import Error, expect
        self.open()
        self.kept()
        self.stop()
        other = self.context.new_page()
        other.goto(self.url)
        other.get_by_role('button', name='I have removed the program').click()
        expect(other.locator('.gone-card')).to_have_text('Done. You can close this tab and delete the bookmark.')
        self.assertEqual(other.evaluate('navigator.serviceWorker.getRegistrations().then(all => all.length)'), 0)
        self.assertEqual(other.evaluate('caches.keys()'), [])
        with self.assertRaises(Error):                                        # The ordinary page of the browser, as before.
            other.goto(self.url + '?again')

    def test_while_the_program_runs_nothing_is_answered_from_the_store(self):
        self.open()
        self.kept()
        reply = self.page.goto(self.url + '?once-more')
        self.assertEqual(reply.status, 200)
        self.assertIn('ProxyWorkbench/', reply.headers['server'])
        self.assertEqual(self.page.locator('.gone').count(), 0)


if __name__ == '__main__':
    unittest.main()
