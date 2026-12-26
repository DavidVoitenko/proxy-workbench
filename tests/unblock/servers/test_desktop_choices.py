"""Desktop choices against the shipped page, with a local service double."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node, passed


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Choices(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub = Stub()
        self.stub.state.update(auto=dict(asked=False, running=False, steps=[], code=None),
                               options=dict(mode='all', domains=[], direct_domains=[], hide_address=False, device=False))
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        playwright = self.enterContext(sync_playwright())
        browser = playwright.chromium.launch(headless=True, args=[
            '--single-process', '--disable-gpu', '--disable-background-networking', '--disable-sync'])
        self.addCleanup(browser.close)
        self.page = browser.new_page(locale='en-US', service_workers='block', viewport=dict(width=1440, height=900))
        self.page.set_default_timeout(8000)
        self.page.route('**/*', self.route)
        errors = []
        self.page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])

    def route(self, route):
        request = route.request
        if not request.url.startswith(self.url):
            return route.abort()
        if request.url != self.url + 'api/unblock':
            return route.continue_()
        body = request.post_data_json
        self.assertNotIn(body['action'], ('start', 'auto.start'))
        route.fulfill(json=self.stub.handle(body))

    def open(self, sheet=''):
        self.page.goto(self.url + ('?ob=' + sheet if sheet else '') + '#unblock')
        self.page.locator('#ob-' + (sheet or 'home')).wait_for()

    def test_simple_view_returns_without_changing_the_connection(self):
        from playwright.sync_api import expect
        self.page.goto(self.url)
        self.page.locator('#first-run-unblock').click()
        toggle = self.page.locator('#ob-simple')
        expect(toggle).to_be_visible()
        toggle.click()
        expect(self.page.locator('#ob-connect')).to_be_visible()
        expect(self.page.locator('#ob-tile-country')).to_be_hidden()
        self.page.reload()
        expect(toggle).to_have_text('Full view')
        toggle.click()
        expect(self.page.locator('#ob-tile-country')).to_be_visible()
        expect(self.page.locator('#ob-home-ways')).to_be_visible()
        self.assertEqual(self.stub.actions(), [])
