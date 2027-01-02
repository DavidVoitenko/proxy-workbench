"""Linux desktops where some browser goes past the connection: what the service finds and what the page says."""
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.gateway import launch_browser
from proxy_workbench.network import system_proxy_gnome as gnome
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.service import ports
from proxy_workbench.unblock.service.checkup import desktop_way
from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node, passed

FIREFOX = ('Mozilla/5.0 (X11; Linux x86_64; rv:161.0) Gecko/20100101 Firefox/161.0')


class Service(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.browsers, self.settings = {}, True
        desktop_way._settings.cache_clear()
        self.addCleanup(desktop_way._settings.cache_clear)
        for change in (mock.patch.object(desktop_way, 'sys', SimpleNamespace(platform='linux')),
                       mock.patch.object(launch_browser, 'installed', side_effect=lambda: dict(self.browsers)),
                       mock.patch.object(gnome, 'desktop_operations', side_effect=lambda: SimpleNamespace(write_supported=self.settings)),
                       mock.patch.dict(os.environ, clear=True)):
            self.enterContext(change)

    def browser(self, kind='chrome', body=b'#!/bin/bash\nexec /opt/google/chrome/chrome "$@"\n'):
        path = self.folder / kind
        path.write_bytes(body)
        self.browsers[kind] = str(path)
        return str(path)

    def see(self, desktop, **more):
        with mock.patch.dict(os.environ, XDG_CURRENT_DESKTOP=desktop, **more):
            return desktop_way.view()

    def test_which_browsers_go_past(self):
        self.browser()
        for desktop in ('ubuntu:GNOME', 'X-Cinnamon', 'KDE', 'Pantheon'):
            self.assertIsNone(self.see(desktop), desktop)
        self.assertIsNone(self.see('MATE', DESKTOP_SESSION='mate'))
        self.assertEqual(self.see('XFCE'), dict(firefox=True, chrome=False, window='Google Chrome'))
        desktop_way._settings.cache_clear()
        self.settings = False                   # Nothing of GNOME is installed. KDE has settings of its own.
        self.assertEqual(self.see('KDE'), dict(firefox=False, chrome=True, window=None))
        self.assertEqual(self.see('GNOME'), dict(firefox=False, chrome=False, window='Google Chrome'))
        self.assertIsNone(self.see(''))         # A server without a screen.
        with mock.patch.object(desktop_way, 'sys', SimpleNamespace(platform='darwin')):
            self.assertIsNone(self.see('XFCE'))

    def test_a_browser_from_a_snap_is_not_offered(self):
        """It may not read a folder of ours, and its window would only show an error."""
        self.browser('chromium', b'#!/bin/sh\nexec /snap/bin/chromium "$@"\n')
        self.assertEqual(self.see('XFCE'), dict(firefox=True, chrome=False, window=None))

    def test_the_window_uses_only_the_connection(self):
        program, started = self.browser(), []
        session = SimpleNamespace(port=17890, open_port=True, serving=lambda: True)
        service = SimpleNamespace(folder=self.folder / 'unblock', connection=SimpleNamespace(session=session))
        with mock.patch.object(ports, '_start', side_effect=started.append):
            desktop_way.window(service)
            own = self.folder / 'unblock/browsers/connection'
            self.assertEqual((started[0][0], own.is_dir()), (program, True))
            self.assertLessEqual({f'--user-data-dir={own}', '--proxy-server=http://127.0.0.1:17890', '--proxy-bypass-list=<-loopback>'}, set(started[0]))
            for change, code in ((dict(open_port=False), 'system_proxy_needs_open_port'), (dict(serving=lambda: False), 'not_running')):
                with self.subTest(code), mock.patch.multiple(session, **change), self.assertRaises(UnblockError) as wrong:
                    desktop_way.window(service)
                self.assertEqual(wrong.exception.code, code)
            self.browsers.clear()
            with self.assertRaises(UnblockError) as wrong:
                desktop_way.window(service)
            self.assertEqual((wrong.exception.code, len(started)), ('browser_missing', 1))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Page(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub, self.failures = Stub(), []
        self.addCleanup(lambda: self.assertEqual((self.failures, self.stub.refused), ([], [])))
        self.stub.state['nodes'] = [node(1, name='Mine', last=passed(20))]
        self.stub.state.update(
            capabilities=dict(device=True), auto=dict(asked=True, running=False, steps=[], code=None),
            options=dict(mode='all', strategy='auto', domains=[], direct_domains=[], chain=[], system_proxy=True, kill_switch=False,
                         allow_public=False, use_desync=False, hide_address=False, device=False, shield='one'))
        self.stub.connected()
        self.stub.state['session'].update(sites='connection', system_proxy=True, device=False, way='key', address_hidden=True)
        self.stub.state['desktop_way'] = dict(firefox=True, chrome=False, window='Google Chrome')
        playwright = self.enterContext(sync_playwright())
        self.chrome = playwright.chromium.launch(channel='chrome', headless=True, args=['--no-proxy-server'])
        self.addCleanup(self.chrome.close)

    def open(self, agent=None, language='en', width=1280, scheme='light'):
        from playwright.sync_api import expect
        context = self.chrome.new_context(locale='en-US', service_workers='block', user_agent=agent, color_scheme=scheme,
                                          viewport=dict(width=width, height=900))
        self.addCleanup(context.close)
        context.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{language}'); localStorage.setItem('proxy-workbench-theme', '{scheme}')")
        context.route(self.url + 'api/unblock', lambda route: route.fulfill(json=self.stub.handle(route.request.post_data_json)))
        page = context.new_page()
        page.set_default_timeout(15000)
        page.on('pageerror', lambda error: self.failures.append(str(error)))
        page.goto(self.url + '#unblock')
        expect(page.locator('#ob-hero')).to_have_attribute('data-phase', 'connected', timeout=20000)
        return page, page.locator('#ob-desktop-way'), expect

    def test_the_page_speaks_about_its_own_browser(self):
        page, card, expect = self.open()                # Chrome on XFCE: this very browser goes past.
        expect(card).to_contain_text('the VPN works by itself only in \u2068Firefox\u2069.')
        expect(page.locator('#ob-address-state')).to_have_text('The browser goes past the connection now, and sites see your address')
        card.get_by_role('button', name='Google Chrome').click()
        expect(card.get_by_role('button', name='Google Chrome')).to_be_enabled()
        self.assertIn('desktop.window', self.stub.actions())
        # The same desktop in Firefox: the page is right about itself, and names the other browser.
        page, card, expect = self.open(FIREFOX)
        expect(card).to_contain_text('Google Chrome\u2069 goes past the VPN on this desktop.')
        expect(page.locator('#ob-address-state')).not_to_contain_text('goes past')
        card.get_by_role('button', name='Entire computer').click()
        page.wait_for_timeout(300)
        self.assertTrue(any(call.get('device') is True for call in self.stub.calls))

    def test_nothing_is_said_where_nobody_goes_past(self):
        for state, session in ((dict(firefox=True, chrome=False, window=None), {}), (None, {}),
                               (dict(firefox=True, chrome=False, window='Google Chrome'), dict(device=True))):
            with self.subTest(state=state, session=session):
                self.stub.state['desktop_way'] = state
                self.stub.state['session'].update(dict(device=False) | session)
                page, card, expect = self.open(FIREFOX)
                expect(page.locator('#ob-shield')).to_be_visible()
                expect(card).to_be_hidden()
                self.assertNotIn('goes past', page.locator('#ob-hero').inner_text())

    def test_a_desktop_without_any_settings(self):
        self.stub.state['session'].update(sites='direct', system_proxy=False)
        for firefox in (False, True):           # There are none, or somebody has set a proxy of his own in them.
            self.stub.state['desktop_way'] = dict(firefox=firefox, chrome=False, window=None)
            page, card, expect = self.open(FIREFOX)
            expect(card).to_contain_text('The proxy settings of this desktop did not take effect')
            expect(card.get_by_role('button')).to_have_count(1)

    def test_how_it_looks(self):
        """With PWB_SHOTS=folder the pictures stay there."""
        folder = os.environ.get('PWB_SHOTS')
        for language, width, scheme in [(language, width, scheme) for language in ('ru', 'ar') for width in (390, 1280)
                                        for scheme in ('light', 'dark')]:
            with self.subTest(language=language, width=width, scheme=scheme):
                page, card, expect = self.open(language=language, width=width, scheme=scheme)
                expect(card).to_be_visible()
                self.assertEqual(page.evaluate('document.documentElement.scrollWidth - innerWidth'), 0)
                box, outer = card.bounding_box(), page.locator('#ob-hero').bounding_box()
                self.assertGreaterEqual(box['x'], outer['x'])
                self.assertLessEqual(box['x'] + box['width'], outer['x'] + outer['width'] + 1)
                if folder:
                    card.scroll_into_view_if_needed()
                    page.screenshot(path=f'{folder}/desktop-way-{language}-{width}-{scheme}.png')


if __name__ == '__main__':
    unittest.main()
