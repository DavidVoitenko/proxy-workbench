"""Desktop publishes the GUI address after starting the Windows/Linux tray."""
import os
from types import SimpleNamespace
import unittest

from proxy_workbench.desktop import host as desktop
from tests.desktop.test_platform_tray import FakeBackend, TrayTestCase, wait_for


@unittest.skipIf(os.name == 'nt', 'uses a private Unix control socket')
class LoginMenu(TrayTestCase):
    def test_publishing_the_interface_wakes_an_already_visible_tray(self):
        host = desktop.DesktopHost(self.layout, ['--background'], platform='linux', tray=False)
        self.assertTrue(host.claim())
        self.addCleanup(host.release)
        backend = FakeBackend()
        # A normal poll cannot satisfy the assertion within the test deadline.
        host.tray = self.make(backend, host.control.address, host.token, poll_s=60)
        self.assertTrue(host.tray.start(wait_s=5)['running'])

        def can_open():
            return any(item['action'] == 'activate' and item['enabled'] for item in backend.items)

        self.assertFalse(can_open())
        host.adopt(SimpleNamespace(server_port=8123, app=None))
        self.assertTrue(wait_for(can_open))
        self.assertEqual(host.tray.last_status['url'], host.url)

    def test_address_published_during_icon_registration_is_not_lost(self):
        class LatePanel(FakeBackend):
            confirm_icon = None

            def run(self, image, title, items, dispatch, ready):
                self.confirm_icon = ready
                super().run(image, title, items, dispatch, ready)

        host = desktop.DesktopHost(self.layout, ['--background'], platform='linux', tray=False)
        self.assertTrue(host.claim())
        self.addCleanup(host.release)
        backend = LatePanel(confirm=False)
        host.tray = self.make(backend, host.control.address, host.token, poll_s=60, ready_timeout=60)
        host.tray.start()
        self.assertTrue(wait_for(lambda: backend.items))
        host.adopt(SimpleNamespace(server_port=8123, app=None))
        backend.confirm_icon(dict(status_item=True))
        self.assertTrue(wait_for(lambda: backend.updates))
        self.assertTrue(any(item['action'] == 'activate' and item['enabled'] for item in backend.items))
