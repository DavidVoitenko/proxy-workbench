# SPDX-License-Identifier: GPL-3.0-only
"""Regression checks for Android security audit findings."""

from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'native/android-vpn/src'


def read(rel: str) -> str:
    return (SRC / rel).read_text(encoding='utf-8')


class AndroidSecurityTest(unittest.TestCase):
    def test_main_activity_gates_internal_notice_actions(self):
        main = read('MainActivity.java')
        self.assertIn('AutoUpdate.fromNotice(this, intent)', main)
        self.assertIn('TunnelService.fromPauseNotice(intent)', main)
        self.assertLess(main.index('AutoUpdate.fromNotice(this, intent)'), main.index('new UpdateScreen(true)'))
        self.assertLess(main.index('TunnelService.fromPauseNotice(intent)'), main.index('PauseSheet.askNotificationPause(this)'))

    def test_pause_sheet_always_confirms_notification_pause(self):
        sheet = read('screens/PauseSheet.java')
        body = sheet[sheet.index('public static void askNotificationPause('):sheet.index('private static void pickPause(')]
        else_part = body[body.index('} else {'):]
        self.assertNotIn('PauseAlarm.pause(', else_part)
        self.assertIn('show(app);', else_part)

    def test_update_install_and_copy_verify_digest_and_abandon_on_error(self):
        auto = read('update/AutoUpdate.java')
        self.assertIn('ready_sha256', auto)
        self.assertIn('synchronized (AutoUpdate.class)', auto)
        self.assertIn('Updates.copyVerified(', auto)
        self.assertIn('session.abandon()', auto)
        self.assertIn('copy.delete()', auto)

        updates = read('update/Updates.java')
        self.assertIn('.part', updates)
        self.assertIn('ATOMIC_MOVE', updates)

    def test_beside_clears_suspended_resume_on_network_change(self):
        service = read('TunnelService.java')
        self.assertIn('private boolean switching;', service)
        check = service[service.index('private void checkBesideNow()'):service.index('private void pauseBeside()')]
        worker_part = check[check.index('new Thread(() -> {'):check.index('main.post(() -> {')]
        main_part = check[check.index('main.post(() -> {'):]
        self.assertIn('List<String> addresses = Beside.localAddresses();', worker_part)
        self.assertIn('beside.dropSuspendedIfUnavailable(addresses)', main_part)
        self.assertNotIn('Beside.localAddresses()', main_part)
        self.assertIn('wifiLinks.remove(network)', service)
        self.assertIn('!switching', service)
        self.assertIn('beside.hasPendingResume()', service)

    def test_signin_webview_blocks_subresource_ssrf_and_third_party_cookies(self):
        signin = read('screens/SignInScreen.java')
        self.assertIn('setAcceptThirdPartyCookies(view, false)', signin)
        self.assertIn('equalsIgnoreCase(scheme)', signin)
        self.assertIn('public WebResourceResponse shouldInterceptRequest(', signin)
        self.assertIn('a == 198 && (b == 18 || b == 19)', signin)
        self.assertIn('localhost', signin)


if __name__ == '__main__':
    unittest.main()
