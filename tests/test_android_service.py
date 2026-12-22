# SPDX-License-Identifier: GPL-3.0-only
"""Rules of the VPN service on the phone that no test on the JVM can reach, because its class needs Android."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

PHONE = Path(__file__).resolve().parents[1] / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'


class Service(unittest.TestCase):
    def setUp(self):
        self.source = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')

    def method(self, head):
        """The text of one method, up to the brace in its own column."""
        start = self.source.index(head)
        return self.source[start:self.source.index('\n    }\n', start)]

    def test_only_an_open_session_comes_back_after_android_stopped_the_app(self):
        # The private pool needs a review for every start, so Android must not start it again.
        self.assertEqual(self.source.count('START_STICKY'), 1)
        self.assertRegex(self.source, r'connection\.request\.open \? START_STICKY : START_NOT_STICKY')
        again = self.method('private VpnRequest again(boolean killed)')
        self.assertIn('VpnRequest.open(', again)
        self.assertIn('confirmOpen(', again)

    def test_a_restart_never_takes_the_place_of_another_vpn(self):
        again = self.method('private VpnRequest again(boolean killed)')
        self.assertRegex(again, r'if \(killed && "vpn"\.equals\(Look\.link\(this\)\)\) return null;')
        self.assertNotRegex(re.sub(r'//.*', '', again), r'(?<!\w)prepare\(')

    def test_the_end_of_the_vpn_is_told_when_nobody_looks(self):
        self.assertRegex(self.method('public void onDestroy()'), r'if \(changed == null && !stopped\[0\]\.equals\(IDLE\)\) \{[^}]*warn\(')

    def test_nothing_lets_an_app_leave_the_tunnel_by_itself(self):
        self.assertNotIn('allowBypass', self.source)
        self.assertNotIn('allowFamily', self.source)
        for route in ('addRoute("0.0.0.0", 0)', 'addRoute("::", 0)'):
            self.assertIn(route, self.source)

    def test_near_devices_are_outside_the_open_mode_and_never_the_private_pool(self):
        # A TV or a printer. Under "Block connections without VPN" Android would close what is outside.
        self.assertIn('if (request.open && !isLockdownEnabled()) TunnelRoutes.add(builder::addRoute);', self.source)

    def test_a_session_does_not_go_on_without_its_key(self):
        update = self.method('        boolean update(OpenNodes next) {'.lstrip())
        self.assertLess(update.index('nodes.exposed(next)'), update.index('nodes = next'))
        self.assertLess(update.index('return false'), update.index('nodes = next'))

    def test_android_may_start_the_open_mode_but_not_end_a_running_session(self):
        service = ET.parse(PHONE / 'AndroidManifest.xml').getroot().find('application').find('service')
        self.assertEqual({row.get(NS + 'name'): row.get(NS + 'value') for row in service.findall('meta-data')},
                         {'android.net.VpnService.SUPPORTS_ALWAYS_ON': 'true'})
        start = self.method('public int onStartCommand(')
        self.assertIn('SERVICE_INTERFACE.equals(action)', start)
        self.assertLess(start.index('connection != null || starting()'), start.index('again('))
        self.assertLess(start.index('connection != null || starting()'), start.index('closeTunnel()'))
        # Without keys the person's address may be shown only to somebody who has chosen that.
        self.assertRegex(self.method('private VpnRequest again(boolean killed)'),
                         r'nodes\.isEmpty\(\) && \(saved\.state\.hide \|\| !"alone"\.equals')

    def test_a_restart_of_the_phone_is_told_and_only_an_update_starts_the_vpn_again(self):
        receiver = next(row for row in ET.parse(PHONE / 'AndroidManifest.xml').getroot().find('application').findall('receiver') if row.get(NS + 'name') == '.Restarted')
        self.assertEqual(receiver.get(NS + 'exported'), 'false')
        self.assertEqual({row.get(NS + 'name').rsplit('.', 1)[1] for row in receiver.iter('action')},
                         {'BOOT_COMPLETED', 'MY_PACKAGE_REPLACED'})
        told = self.method('static void restarted(Context context, boolean updated)')
        self.assertIn('memory.getBoolean("on", false)', told)
        self.assertIn('warn(', told)
        self.assertEqual(len(re.findall(r'start(?:Foreground)?Service', told)), 1)
        self.assertRegex(told, r'if \(updated && open && !"vpn"\.equals\(Look\.link\(context\)\)\) \{\s+try \{\s+context\.startForegroundService')
        self.assertLess(told.index('memory.getBoolean("on", false)'), told.index('startForegroundService'))
        source = (PHONE / 'src/Restarted.java').read_text(encoding='utf-8')
        self.assertIn('boolean updated = Intent.ACTION_MY_PACKAGE_REPLACED.equals(action);', source)
        self.assertIn('TunnelService.restarted(context, updated);', source)

    def test_an_update_never_ends_a_connection_that_is_being_made(self):
        source = (PHONE / 'src/AutoUpdate.java').read_text(encoding='utf-8')
        self.assertIn('private static boolean connecting() { return TunnelService.starting() || AutoRun.view().running(); }', source)
        night = source[source.index('private static void night('):source.index('static void install(')]
        self.assertLess(night.index('connecting()'), night.index('install(context)'))
        page = (PHONE / 'src/UpdateScreen.java').read_text(encoding='utf-8')
        page = page[page.index('private void install() {'):]
        self.assertLess(page.index('app.starting() || AutoRun.view().running()'), page.index('AutoUpdate.install(owner)'))

    def test_the_address_is_never_shown_silently(self):
        run = (PHONE / 'src/AutoRun.java').read_text(encoding='utf-8')
        self.assertRegex(run, r'if \(hid && choice\.mode == OpenNodes\.Mode\.ALONE\) \{\s+hid = false;\s+shown\(true\);\s+TunnelService\.visible\(context\);')
        # The notification is gone after a restart of the phone, and the state is not.
        self.assertIn('if (state.mode == OpenNodes.Mode.ALONE && prefs(owner).getBoolean("shown", false)) TunnelService.visible(owner);', run)
        self.assertIn('if (way == Way.WITHOUT_SERVER && hid) trial(', run)
        self.assertIn('visible(context, "note_visible_more")', self.method('static void visible(Context context)'))
        note = self.method('private static void visible(Context context, String why)')
        for part in ('IMPORTANCE_HIGH', 'setAction(STOP)', 'Lang.t("note_visible")', 'Lang.t(why)', 'Lang.t("disconnect")'):
            self.assertIn(part, note)
        # Whoever has refused notifications would never learn of it, so nothing opens then, not even after a trial.
        tells = self.method('static boolean tells(Context context)')
        self.assertIn('areNotificationsEnabled()', tells)
        self.assertIn('getNotificationChannel(SEEN)', tells)
        self.assertIn('return saved.state.hide || Shield.level(context) == Shield.Level.TWO || hid && TunnelService.changed == null && !TunnelService.tells(context);', run)
        self.assertIn('if (result != Pool.Check.PASSED || hide()) run.fail("bypass_fails");', run)

    def test_one_server_never_takes_the_place_of_two(self):
        # The core refuses it, so a start that went past the search would only end in a failure.
        for path in (PHONE / 'src').glob('*.java'):
            if path.name not in ('MainActivity.java', 'AutoRun.java', 'Shield.java'):
                self.assertNotIn('app.connect()', path.read_text(encoding='utf-8'), path.name + ' has to use Shield.connect')
        self.assertIn('quest, descriptor == null ? null : open, Shield.doubled(context));', (PHONE / 'src/CoreSession.java').read_text(encoding='utf-8'))
        run = (PHONE / 'src/AutoRun.java').read_text(encoding='utf-8')
        self.assertRegex(run, r'if \(Shield\.doubled\(context\) && !Pairs\.chosen\(next\)\) \{\s+applied = null;\s+search\.resume\(\);')
        self.assertRegex(run, r'if \(Shield\.doubled\(context\)\) \{\s+pairs\(all, way, network, more\);\s+return;')
        # A test straight from the phone would tell a second server who is here. A new page that tests servers has to decide it too.
        for path in (PHONE / 'src').glob('*.java'):
            source = path.read_text(encoding='utf-8')
            if 'new CoreSession(' in source and path.name not in ('TunnelService.java', 'CheckPanel.java', 'TestScreen.java'):  # the session, the pool, a press on "Check"
                self.assertTrue(re.search(r'Shield\.doubled\(\w+\)', source), path.name)
        tested = (PHONE / 'src/TestScreen.java').read_text(encoding='utf-8')
        self.assertIn('OpenNodes single = Pairs.without(state)', tested)

    def test_a_download_does_not_contact_a_second_server(self):
        look = (PHONE / 'src/Look.java').read_text(encoding='utf-8')
        helpers = re.findall(r'for \(OpenNodes\.Node node : keys\.nodes\)\s+if \(.*', look)
        self.assertEqual(len(helpers), 2)
        for row in helpers:
            self.assertIn('Shield.direct(context, node)', row)
        rule = (PHONE / 'src/Shield.java').read_text(encoding='utf-8')
        self.assertIn('return !doubled(context) || Pairs.pair(node) || !Pairs.sealed(node.options, true) || !ownLater(context) && AutoRun.strangers(context);', rule)

    def test_the_consent_to_one_server_ends_with_the_connection(self):
        start = self.method('@Override public int onStartCommand(Intent intent, int flags, int startId)')
        self.assertLess(start.index('return kept(); // it runs already'), start.index('if (saved) Shield.again();'))
        self.assertLess(start.index('if (saved) Shield.again();'), start.index('again(intent == null)'))
        rule = (PHONE / 'src/Shield.java').read_text(encoding='utf-8')
        self.assertRegex(rule, r'static void connect\(MainActivity app\) \{\s+if \(app\.idle\(\)\) once = false;')

    def test_the_level_is_told_from_the_connection_and_never_from_a_name(self):
        rule = (PHONE / 'src/Shield.java').read_text(encoding='utf-8')
        self.assertIn('health.pair ? Pairs.codes(health.server) : null;', rule)
        self.assertIn('!health.pair);', rule)
        self.assertIn('TunnelService.health.state == Health.State.BYPASS;', rule)
        for path in (PHONE / 'src').glob('*.java'):
            if path.name not in ('Pairs.java', 'Shield.java', 'Flag.java'):
                self.assertNotIn('Pairs.codes(', path.read_text(encoding='utf-8'), path.name)

    def test_a_direct_look_at_a_site_is_asked_first(self):
        page = (PHONE / 'src/WhyScreen.java').read_text(encoding='utf-8')
        check = page[page.index('private void check() {'):page.index('private void network() {')]
        self.assertLess(check.index('if (!agreed && hidden()) {'), check.index('Look.site('))
        self.assertIn('Shield.level(app) == Shield.Level.TWO || state.hide', page)

    def test_every_connection_through_a_server_is_watched(self):
        run = (PHONE / 'src/AutoRun.java').read_text(encoding='utf-8')
        follow = run[run.index('private void follow(MainActivity app)'):run.index('/** Called with every message of the service.')]
        self.assertIn('search.watch(AutoWay.of(saved.state));', follow)
        self.assertNotIn('strangers(', follow)      # the consent stays a question
        self.assertIn('AutoRun.changed(this);', (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8'))

    def test_a_download_names_a_missing_network_and_a_foreign_vpn(self):
        look = (PHONE / 'src/Look.java').read_text(encoding='utf-8')
        fetch = look[look.index('Map<String, Object> fetch('):look.index('@Override public String redirect')]
        self.assertIn('look.ask(limitMs)', fetch)
        self.assertNotIn('catch', fetch)

    def test_another_app_cannot_enter_the_task(self):
        activity = ET.parse(PHONE / 'AndroidManifest.xml').getroot().find('application').find('activity')
        self.assertEqual(activity.get(NS + 'taskAffinity'), '')


if __name__ == '__main__':
    unittest.main()
