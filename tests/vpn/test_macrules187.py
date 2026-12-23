"""Opt-in Mac application diagnostics from the Desktop browser session, without a tunnel."""
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.vpn.clients import app_routes_probe as probe
from proxy_workbench.vpn import distribution as vpn_distribution, preview as vpn_preview
from proxy_workbench.vpn.exits import VpnError
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture

_ACTION = 'check-mac-apps'
_BUTTON = 'Check application rules on this Mac'
_ARCHIVE = os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE')
_CORE = dict(ok=True, platform='darwin-arm64', version='v1.19.35')
_BODY = dict(action=_ACTION, confirm=True, version=_CORE['version'], platform=_CORE['platform'],
             cpu=None, delivery_revision=None)


class MacAction(unittest.TestCase):
    setUp = fixture.DesktopPreview.setUp
    start = fixture.DesktopPreview.start

    def test_owner_session_exact_arguments_host_and_installed_release(self):
        client = self.start()
        controller = self.server.app.vpn_preview
        with patch.object(probe, 'check_macos', side_effect=AssertionError('unexpected process')):
            self.assertEqual(client.post(fixture.URL, json=_BODY).status_code, 403)
            with self.assertRaises(personal.PersonalError), patch.object(vpn_preview.sys, 'platform', 'linux'):
                controller.action(_BODY)
            with (patch.object(vpn_preview.sys, 'platform', 'darwin'),
                  patch.object(vpn_distribution, 'status', return_value=_CORE)):
                for change in (dict(confirm=1), dict(confirm=False), dict(platform='darwin-amd64'),
                               dict(version='v2'), dict(cpu='standard'), dict(path='untrusted'),
                               dict(delivery_revision='old'), dict(app='curl')):
                    with self.subTest(change=change), self.assertRaises(personal.PersonalError):
                        controller.action(dict(_BODY, **change))
                with controller._mac_check, self.assertRaises(personal.PersonalError) as error:
                    controller.action(_BODY)
                self.assertEqual(error.exception.code, 'busy')

    def test_no_owner_lock_or_details_during_check_and_changes_cancel_the_result(self):
        self.start()
        controller = self.server.app.vpn_preview
        def run(folder):
            self.assertEqual(folder, self.desk.path.parent)
            self.assertTrue(controller.lock.acquire(blocking=False))
            controller.lock.release()
            return dict(version=_CORE['version'], native=dict(supported=False), run_mac=dict(supported=True),
                        private='unused')
        with (patch.object(vpn_preview.sys, 'platform', 'darwin'),
              patch.object(vpn_distribution, 'status', return_value=_CORE) as read,
              patch.object(probe, 'check_macos', side_effect=run) as check):
            for _ in range(2):
                reply = controller.action(_BODY)
                self.assertEqual(reply, dict(version=_CORE['version'], process_name=False, launcher=True))
            read.side_effect = [_CORE, dict(_CORE, ok=False)]
            with self.assertRaises(personal.PersonalError) as stale:
                controller.action(_BODY)
            self.assertEqual(stale.exception.code, 'preview_expired')
            read.side_effect = None
            check.side_effect = VpnError('private')
            with self.assertRaises(personal.PersonalError) as lost:
                controller.action(_BODY)
            self.assertEqual(lost.exception.code, 'unavailable')
            self.assertFalse(controller._mac_check.locked())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_other_platforms_offer_no_mac_launcher(self):
        from playwright.sync_api import expect
        with patch.object(vpn_distribution, 'status', return_value=dict(_CORE, platform='linux-arm64')):
            panel = self.page.locator('#vpn-preview')
            self.button(panel, 'VPN setup').click()
            expect(self.button(panel, 'Check component files')).to_be_visible()
            expect(self.button(panel, _BUTTON)).to_have_count(0)

    @unittest.skipUnless(sys.platform == 'darwin' and _ARCHIVE, 'requires pinned Mac core')
    def test_installed_mac_core_loopback_probe_after_browser_confirmation(self):
        from playwright.sync_api import expect
        installed = vpn_distribution.install(self.home, archive=Path(_ARCHIVE))
        panel = self.page.locator('#vpn-preview')
        with patch.object(probe, 'check_macos', wraps=probe.check_macos) as run:
            self.button(panel, 'VPN setup').click()
            button = self.button(panel, _BUTTON)
            expect(button).to_be_visible()
            self.page.once('dialog', lambda d: d.dismiss())
            button.click()
            run.assert_not_called()
            self.page.once('dialog', lambda d: d.accept())
            with self.page.expect_response(lambda r: r.url.endswith(fixture.URL) and
                                           r.request.post_data_json.get('action') == _ACTION,
                                           timeout=90000) as captured:
                button.click()
            self.assertEqual(captured.value.status, 200)
            result = captured.value.json()
            self.assertEqual(set(result), {'version', 'process_name', 'launcher'})
            self.assertTrue(result['launcher'])
            self.assertEqual(result['version'], installed['version'])
            text = 'Mihomo identified curl and nc' if result['process_name'] else 'Mihomo could not identify'
            expect(panel).to_contain_text(text)
            expect(button).to_be_enabled()
            run.assert_called_once_with(self.home)
            self.assertFalse((self.home / 'vpn-grants').exists())
