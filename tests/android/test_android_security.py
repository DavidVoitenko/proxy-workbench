# SPDX-License-Identifier: GPL-3.0-only
"""Regression checks for Android security audit findings."""

from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'native/android-vpn/src'


def read(rel: str) -> str:
    return (SRC / rel).read_text(encoding='utf-8')


class AndroidSecurityTest(unittest.TestCase):
    def test_device_transfer_and_cloud_backup_exclude_app_data(self):
        ns = '{http://schemas.android.com/apk/res/android}'
        app = ET.parse(SRC.parent / 'AndroidManifest.xml').find('application')
        self.assertEqual(app.get(ns + 'allowBackup'), 'false')
        self.assertEqual(app.get(ns + 'dataExtractionRules'), '@xml/data_extraction_rules')
        rules = ET.parse(SRC.parent / 'res/xml/data_extraction_rules.xml').getroot()
        self.assertEqual(rules.tag, 'data-extraction-rules')
        for transport in ('cloud-backup', 'device-transfer'):
            excludes = rules.findall(transport + '/exclude')
            self.assertEqual({row.get('domain') for row in excludes if row.get('path') == '.'},
                             {'root', 'file', 'database', 'sharedpref', 'external',
                              'device_root', 'device_file', 'device_database', 'device_sharedpref'})

    def test_clipboard_and_document_picker_only_open_content_uris(self):
        main = read('MainActivity.java')
        clipboard = main.split('public void clipboard(', 1)[1].split('private void pasted(', 1)[0]
        self.assertLess(clipboard.index('!document(item.getUri())'), clipboard.index('openInputStream('))
        self.assertIn('if (document(data.getData())) top().picked(data.getData());', main)
        self.assertIn('if (!document(uri))', main.split('public void openFile(', 1)[1])
        self.assertIn('"content".equals(uri.getScheme())', main.split('boolean document(Uri uri)', 1)[1])

    def test_notification_extras_are_inside_the_bad_parcel_guard(self):
        main = read('MainActivity.java').split('private void handle(Intent intent)', 1)[1]
        guard = main.split('try {', 1)[1].split('catch (RuntimeException', 1)[0]
        for check in ('AutoUpdate.fromNotice(this, intent)', 'TunnelService.fromPauseNotice(intent)'):
            self.assertIn(check, guard)

    def test_incoming_file_ownership_on_failure_and_cancellation(self):
        receive = read('ShareFiles.java').split('static SeekableByteChannel open(', 1)[1].split('static void clean(', 1)[0]
        self.assertLess(receive.index('try (FileInputStream input = source'), receive.index('create(context, "received.bin")'))
        main = read('MainActivity.java').split('public void openFile(Uri uri)', 1)[1].split('private Object read(', 1)[0]
        self.assertIn('setOnCancelListener(', main)
        # A .pwopen file and a kit own an open channel, and both are closed when nobody waits any more.
        self.assertIn('if (found instanceof java.io.Closeable) cancelled.setOnCancelListener(', main)
        self.assertIn('((java.io.Closeable) found).close()', main)
        for name in ('Handoff', 'KitFile'):
            self.assertIn(f'public final class {name} implements java.io.Closeable', read(f'servers/{name}.java'))
        self.assertIn('cancelled::cancel', main)

    def test_webview_checks_navigation_including_redirects_like_subresources(self):
        signin = read('screens/SignInScreen.java')
        self.assertIn('return blocked(request.getUrl());', signin)
        self.assertIn('if (blocked(request.getUrl()))', signin)
        self.assertIn('blockedHost(uri.getHost())', signin)
        self.assertIn('InetAddresses.parseNumericAddress(host)', signin)
        self.assertNotIn('InetAddress.getByName(', signin)

    def test_auto_install_rechecks_choice_and_abandons_session_on_commit_failure(self):
        auto = read('update/AutoUpdate.java')
        silent = auto.split('private static boolean silent(', 1)[1].split('private static void night(', 1)[0]
        self.assertIn('!on(context)', silent)
        give = auto.split('private static void give(', 1)[1].split('public static void answered(', 1)[0]
        self.assertLess(give.index('session.fsync('), give.index('automatic && !silent(context)'))
        self.assertLess(give.index('session.commit('), give.index('session.abandon()'))
        self.assertIn('installer.abandonSession(id)', give)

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
