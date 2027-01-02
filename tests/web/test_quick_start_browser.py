"""Offline acceptance of the desktop UI, CLI worker and published Quick Start files."""
import asyncio
from contextlib import asynccontextmanager, closing
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as core
from proxy_workbench.proxies.sources import abandoned, catalog as source_catalog
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture, folded, unfold


ENDPOINTS = [f'http://192.0.2.{i}:8080' for i in range(1, 25)]
PRESET = 'https://www.youtube.com/generate_204'
SHORT = 'https://small.invalid/ready'
OUTAGE = 'https://unavailable.invalid/ready'


def fixture_worker(argv):
    """Run the actual worker. Only fixture input admission and network I/O differ."""
    home = Path(argv[argv.index('--data') + 1])
    target, = json.loads((home / 'gui-targets.json').read_text())['targets']
    url = target['url']
    if url not in (PRESET, SHORT, OUTAGE):
        raise AssertionError('Unexpected fixture service')
    calls, feeds = [], []
    sources = json.loads((home / 'gui-sources.json').read_text())
    formats = {address: kind for kind, address in map(core.source_spec, sources)}
    feed_url = next(address for address, kind in formats.items() if kind == 'http')
    empty_page = json.dumps({'data': [], 'page': 1, 'total': 0})
    empty_feeds = {'geonode': empty_page, 'page-json': empty_page, 'json-records': '[]'}

    @asynccontextmanager
    async def feed(client, current, *args, **kwargs):
        feeds.append(current)
        body = '\n'.join(ENDPOINTS) if current == feed_url else empty_feeds.get(formats[current], '')
        yield httpx.Response(200, content=body.encode(), request=httpx.Request('GET', current))

    async def reachable(proxy, timeout):
        return proxy in ENDPOINTS

    def transport(proxy, config):
        async def answer(request):
            if proxy not in ENDPOINTS or str(request.url) != url:
                raise AssertionError('Unexpected network request')
            calls.append(proxy)
            if url == OUTAGE:
                return httpx.Response(503, headers={'Retry-After': '60'})
            if url == SHORT:
                return httpx.Response(200 if proxy in ENDPOINTS[:3] else 404)
            # Pause only the synthetic responses. The UI must see a real
            # intermediate count from the worker before the rest can complete.
            if len(calls) > 7:
                async with asyncio.timeout(30):
                    while not (home / 'continue-fixture').exists():
                        await asyncio.sleep(.05)
            return httpx.Response(204)
        return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

    async def no_dates():
        return b''                  # The table with the dates of the lists is one more file of GitHub.

    with offline_network() as guard, patch.object(core, '_source_stream', feed), \
            patch.object(abandoned, '_download_dates', no_dates), \
            patch.object(core, 'normalize', core.normalize_custom), patch.object(core, 'reachable', reachable), \
            patch.object(core, 'proxy_client', transport):
        code = __main__.main(argv)
        guard.collect_children()
        if guard:
            raise AssertionError('External request attempted')
    evidence = dict(feed=feed_url in feeds, calls=calls, status=code)
    (home / 'fixture.json').write_text(json.dumps(evidence), encoding='utf-8')
    return code


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class QuickStartFixture(unittest.TestCase):
    newcomer = False    # True: the page as it opens for the first time, with its further tools folded

    def setUp(self):
        from playwright.sync_api import sync_playwright
        if self.newcomer:
            self.enterContext(folded())
        # Playwright may be supplied on a separate PYTHONPATH. The CLI needs
        # its own environment, this checkout and the guard's sitecustomize.
        self.enterContext(patch.dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[2])))
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        # As in the desktop application: without its host there is no first choice to make.
        self.enterContext(patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        self.app = self.server.app
        self.app.personal._factory = lambda: None
        self.app.personal.schedule.background = False
        self.base = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.enterContext(patch.dict(gui.CHILD_ENV, PYTHONPATH=os.environ['PYTHONPATH'],
                                     WORKBENCH_TEST_OFFLINE_LOG=str(guard.log)))
        pw = self.enterContext(sync_playwright())
        chrome = self.enterContext(closing(pw.chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])))
        context = self.enterContext(closing(chrome.new_context(locale='en-US', service_workers='block',
                                                              accept_downloads=True)))
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(self.base)
                      else route.abort())
        context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async text => {window.copied = text;}}
        });
        window.clicks = [];
        document.addEventListener('click', event => {
            if (event.isTrusted) window.clicks.push(event.target.id);
        }, true);""")
        self.page = context.new_page()
        self.page.set_default_timeout(20000)
        private_requests = []
        self.page.on('request', lambda request: private_requests.append(request.method)
                     if request.url.startswith(self.base + 'api/collection-find') else None)
        self.addCleanup(self.assertEqual, private_requests, [])
        errors = []
        self.page.on('pageerror', lambda error: errors.append(type(error).__name__))
        self.addCleanup(self.assertEqual, errors, [])
        self.status = self.page.locator('#quick-status')
        self.rows = self.page.locator('#quick-list')
        self.goal = self.page.locator('#quick-goal')
        self.run_button = self.page.locator('#quick-run')

    def open(self, asked=True):
        from playwright.sync_api import expect
        self.page.goto(self.base)
        # An empty workspace first asks what the person came for.
        if asked:
            self.page.locator('#first-run-scan').click(timeout=15000)
        else:                       # Saved settings belong to somebody who has worked here already.
            expect(self.page.locator('#first-run-scan')).to_be_hidden()
        # At first there is one field and one button. The other choices are one step away.
        expect(self.page.locator('#quick-url')).to_be_visible(timeout=15000)
        expect(self.run_button).to_be_visible()
        if self.newcomer:
            expect(self.goal).to_be_hidden()
        unfold(self.page, 'scan')
        expect(self.goal).to_be_visible(timeout=15000)
        expect(self.page.locator('#quick-count')).to_have_value('20')
        expect(self.page.locator('#quick-countries')).to_have_value('')
        expect(self.run_button).to_be_enabled()
        expect(self.page.locator('#quick-private')).to_be_visible()
        expect(self.page.locator('#collection-find')).to_have_js_property('open', False)


class QuickStartBrowser(QuickStartFixture):
    newcomer = True

    def setUp(self):
        super().setUp()
        self.commands = []

        def command(*args):
            result = [sys.executable, '-B', '-m', 'tests.web.test_quick_start_browser', '--fixture', *args]
            self.commands.append(result)
            return result

        self.enterContext(patch.object(gui.paths, 'worker_command', command))
        self.addCleanup(self.release)

    def release(self):
        (self.home / 'continue-fixture').touch()

    def submit(self, url):
        self.goal.select_option('youtube' if url == PRESET else 'site')
        if url != PRESET:
            self.page.locator('#quick-url').fill(url)
        with self.page.expect_response(self.base + 'api/start') as started:
            self.run_button.click()
        self.assertEqual(started.value.status, 200)
        body = started.value.request.post_data_json
        self.assertTrue(body['quick_start'])
        self.assertFalse(body['quick_all_sources'])
        self.assertEqual(body['settings']['targets'][0]['url'], url)
        args = self.commands[-1]
        self.assertIn('--check-as-collected', args)
        self.assertIn('--cancel-on-goal', args)
        sources = json.loads((self.home / 'gui-sources.json').read_text())
        settings = gui.defaults()
        selection = dict(settings['source_selection'], selected_ids=list(source_catalog.DEFAULT_QUICK))
        quick = source_catalog.migrate_settings(dict(settings, source_selection=selection))
        self.assertCountEqual(sources, quick['sources'])
        for flag, value in (('--want', '20'), ('--top', '20'), ('--watch', '0'), ('--deadline', '180')):
            self.assertEqual(args[args.index(flag) + 1], value)

    def complete(self, code=0):
        self.app._wait_thread.join(30)
        self.assertFalse(self.app._wait_thread.is_alive())
        self.assertEqual(self.app.job['exit_code'], code)
        fixture = json.loads((self.home / 'fixture.json').read_text())
        self.assertTrue(fixture['feed'])
        self.assertEqual(fixture['status'], code)
        return fixture['calls']

    def test_first_run_goal_progress_publication_and_copy(self):
        from playwright.sync_api import expect
        self.open()
        self.submit(PRESET)
        try:
            expect(self.status).to_have_text('Found 7 / 20', timeout=15000)
            expect(self.page.locator('#quick-stop')).to_be_visible()
        finally:
            self.release()
        calls = self.complete()
        expect(self.status).to_have_text('Found 20 / 20', timeout=15000)
        expect(self.rows).to_be_visible(timeout=15000)
        shown = self.rows.input_value().splitlines()
        self.assertEqual(len(shown), 20)
        self.assertEqual(len(set(shown)), 20)
        self.assertTrue(set(shown) <= set(calls))
        state = self.app.state()
        self.assertEqual(state['progress']['generation'], state['export']['generation'])
        self.assertEqual(state['export']['available'], 20)
        published = self.server.client.get('/api/download/proxies.txt')
        self.assertEqual(published.status_code, 200)
        self.assertEqual(published.text.splitlines(), shown)
        self.page.locator('#quick-copy').click()
        expect(self.page.locator('#pw-toaster .pw-toast-msg')).to_have_text('Copied')
        self.assertEqual(self.page.evaluate('window.copied'), '\n'.join(shown))
        self.assertEqual(self.rows.input_value(), '\n'.join(shown))
        # select_option dispatches change directly. Budget two physical clicks
        # for opening the native picker and choosing the preset. The click without
        # a name opens "More settings", which an own address does not need.
        clicks = self.page.evaluate('window.clicks')
        self.assertEqual(clicks, ['first-run-scan', '', 'quick-run', 'quick-copy'])
        self.assertLessEqual(len(clicks) + 2, 6)
        self.assertFalse((self.home / 'gui-settings.json').exists())
        self.assertEqual(len(self.commands), 1)

    def languages(self, *, outage=False):
        from playwright.sync_api import expect
        titles = dict(en='Quick start', ru='Быстрый старт', uk='Швидкий старт', de='Schnellstart',
                      es='Inicio rápido', fr='Démarrage rapide', pt='Início rápido', it='Avvio rapido',
                      pl='Szybki start', tr='Hızlı başlangıç', zh='快速开始', ja='クイックスタート')
        english = self.status.inner_text()
        for code, title in titles.items():
            with self.subTest(lang=code, outage=outage):
                self.page.locator('#sidebar-lang-toggle').click()
                self.page.locator(f'#lang-menu [data-code="{code}"]').click()
                expect(self.page.locator('html')).to_have_attribute('lang', code)
                expect(self.page.locator('#quick-heading')).to_have_text(title)
                message = self.status.inner_text()
                self.assertIn('0 / 20' if outage else '3 / 20', message)
                self.assertTrue(message.partition(' · ')[2])
                if code != 'en':
                    self.assertNotEqual(message.partition(' · ')[2], english.partition(' · ')[2])
                    self.assertNotIn('Found ', message)
                if outage:
                    expect(self.rows).to_be_hidden()
                else:
                    expect(self.rows).to_be_visible()
                    self.assertIn('Clash', self.page.locator('#quick-connect').inner_text())
                    self.assertTrue(self.page.locator('#quick-copy').inner_text().strip())
                self.assertTrue(self.page.locator('#quick-hint').inner_text().strip())
                self.assertTrue(self.page.locator('#quick-countries').get_attribute('placeholder'))
                for selector in ('#quick-purpose', '#quick-site', '#quick-extract', '#quick-customize',
                                 '#quick-all-label', '#quick-run', '#quick-stop', '#quick-results'):
                    value = self.page.locator(selector).text_content()
                    self.assertTrue(value.strip() and 'workspace.' not in value)
        self.page.locator('#sidebar-lang-toggle').click()
        self.page.locator('#lang-menu [data-code="en"]').click()
        expect(self.status).to_have_text(english)

    def test_short_list_then_outage_preserve_settings_and_translate_outcomes(self):
        from playwright.sync_api import expect
        self.app.save(dict(gui.defaults(), watch=60, workers=3, want=12, denylist='192.0.2.87:8000'))
        files = [self.home / name for name in ('gui-settings.json', 'denylist.txt')]
        original = [file.read_bytes() for file in files]
        self.open(asked=False)
        self.submit(SHORT)
        calls = self.complete()
        self.assertCountEqual(calls, ENDPOINTS)
        expect(self.status).to_have_text('Found 3 / 20 · Try more countries or sources, or keep these results.',
                                         timeout=15000)
        expect(self.rows).to_be_visible(timeout=15000)
        short_list = self.rows.input_value()
        self.assertCountEqual(short_list.splitlines(), ENDPOINTS[:3])
        self.assertEqual([file.read_bytes() for file in files], original)
        self.page.evaluate("""() => {
            navigator.clipboard.writeText = async () => { throw new DOMException('Denied', 'NotAllowedError'); };
        }""")
        self.page.locator('#quick-copy').click()
        expect(self.page.locator('#pw-toaster [data-tone=trouble] .pw-toast-msg')).to_have_text('The browser blocked clipboard access.')
        expect(self.rows).to_be_focused()
        self.assertEqual(self.rows.evaluate('el => el.value.slice(el.selectionStart, el.selectionEnd)'), short_list)
        self.assertIsNone(self.page.evaluate('window.copied'))
        self.languages()
        published = (self.home / 'exports' / 'current.json').read_bytes()
        self.submit(OUTAGE)
        attempts = self.complete(code=1)
        self.assertTrue(0 < len(attempts) < len(ENDPOINTS))
        expect(self.status).to_have_text(
            'Found 0 / 20 · Service unavailable. Check the URL and try again later.', timeout=15000)
        expect(self.rows).to_have_value('')
        expect(self.page.locator('#quick-output')).to_be_hidden()
        self.languages(outage=True)
        self.assertEqual([file.read_bytes() for file in files], original)
        self.assertEqual((self.home / 'exports' / 'current.json').read_bytes(), published)
        self.assertEqual(len(self.commands), 2)
        self.page.locator('#quick-customize').click()
        expect(self.page.locator('#quick-goal')).to_be_hidden()
        expect(self.page.locator('#targets select[data-field=protocol]').first).to_have_value('https://')
        expect(self.page.locator('#targets input[data-field=url]').first).to_have_value(OUTAGE.removeprefix('https://'))
        expect(self.page.locator('#want')).to_have_value('20')
        self.assertEqual([file.read_bytes() for file in files], original)


if __name__ == '__main__' and sys.argv[1:2] == ['--fixture']:
    raise SystemExit(fixture_worker(sys.argv[2:]))
