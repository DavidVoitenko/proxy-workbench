# SPDX-License-Identifier: GPL-3.0-only
"""Rules of the VPN service on the phone that no test on the JVM can reach, because its class needs Android."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

PHONE = Path(__file__).resolve().parents[1] / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'


class Service(unittest.TestCase):
    def test_nobody_is_asked_for_a_star_where_it_could_harm(self):
        """The terminal, the page of the computer and the phone leave out the same places."""
        computer = PHONE.parents[1] / 'proxy_workbench/project_sign.py'
        if not computer.exists():
            self.skipTest('The sign of the project is not in this tree yet.')
        zones = re.search(r'_RESTRICTED = frozenset\("""(.*?)"""', computer.read_text('utf-8'), re.S)[1].split()
        java = (PHONE / 'src/Project.java').read_text('utf-8')
        phone = ''.join(re.findall(r'"([^"]*)"', re.search(r'EXPOSED = (.*?)\.split', java, re.S)[1])).split()
        self.assertEqual(sorted(phone), sorted(zones))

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
        self.assertRegex(self.method('private static boolean bare(Context context, OpenNodes state)'),
                         r'nodes\.isEmpty\(\) && \(state\.hide \|\| !"alone"\.equals')
        self.assertRegex(self.method('private VpnRequest again(boolean killed)'), r'if \(bare\(this, saved\.state\)\) \{\s+stopped = [^;]+;\s+return null;')
        # The button of the quick settings opens the window in the same case instead of ending without a word.
        self.assertIn('!bare(context, ', self.method('static boolean startable(Context context)'))
        # WARP and Tor have a consent of their own, and it may be gone since the last session.
        self.assertRegex(self.method('private VpnRequest again(boolean killed)'),
                         r'tor\(\) && !Tor\.on\(this\) \|\| saved\.state\.warp\(\) && !Warp\.accepted\(this\)')

    def test_the_vpn_comes_back_after_a_restart_of_the_phone_and_an_update(self):
        receiver = next(row for row in ET.parse(PHONE / 'AndroidManifest.xml').getroot().find('application').findall('receiver') if row.get(NS + 'name') == '.Restarted')
        self.assertEqual(receiver.get(NS + 'exported'), 'false')
        self.assertEqual({row.get(NS + 'name').rsplit('.', 1)[1] for row in receiver.iter('action')},
                         {'BOOT_COMPLETED', 'MY_PACKAGE_REPLACED'})
        told = self.method('static void restarted(Context context)')
        self.assertIn('memory.getBoolean("on", false)', told)
        self.assertIn('warn(', told)
        self.assertEqual(len(re.findall(r'start(?:Foreground)?Service', told)), 1)
        self.assertRegex(told, r'if \(open && !"vpn"\.equals\(Look\.link\(context\)\)\) \{\s+try \{\s+context\.startForegroundService')
        self.assertLess(told.index('memory.getBoolean("on", false)'), told.index('startForegroundService'))
        source = (PHONE / 'src/Restarted.java').read_text(encoding='utf-8')
        self.assertIn('boolean updated = Intent.ACTION_MY_PACKAGE_REPLACED.equals(action);', source)
        self.assertIn('if (updated || Intent.ACTION_BOOT_COMPLETED.equals(action)) TunnelService.restarted(context);', source)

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
        for part in ('IMPORTANCE_HIGH', 'Lang.t("note_visible")', 'Lang.t(why)', 'action(context, "disconnect", STOP)'):
            self.assertIn(part, note)
        # While nobody looks at the page nothing opens by itself, not even after a trial. A notice asks.
        self.assertIn('return saved.state.hide || hid && TunnelService.changed == null; }', run)
        self.assertIn('if (hid && TunnelService.changed == null && Trouble.servers(search.reason()) && !Look.portal(context)) {', run)
        asks = self.method('static void closed(Context context, boolean open)')
        self.assertIn('if (open) notice.addAction(action(context, "note_open", BARE));', asks)
        self.assertIn('action(context, "disconnect", STOP)', asks)
        self.assertIn('setOnlyAlertOnce(true)', asks)  # the search comes back every ten minutes, also at night
        self.assertIn('if (result != Pool.Check.PASSED || hide()) run.fail("bypass_fails");', run)

    def test_no_page_asks_a_site_past_the_server_without_a_question(self):
        """With "always hide my address" such a question would show the address of the phone. The app is outside its own VPN."""
        calls = {}
        for path in sorted((PHONE / 'src').glob('*.java')):
            source = path.read_text(encoding='utf-8')
            for name in ('site', 'allowed', 'services', 'entry'):
                if path.name != 'Look.java' and f'Look.{name}(' in source:
                    calls.setdefault(name, []).append(path.stem)
        # The search looks at the network itself (allowed), and an entry task is the question of another person.
        self.assertEqual(calls, {'site': ['WhyScreen'], 'allowed': ['AutoRun', 'WhyScreen'], 'services': ['ServiceDesk', 'WhyScreen'],
                                 'entry': ['EntryScreen']})
        why = (PHONE / 'src/WhyScreen.java').read_text(encoding='utf-8')
        self.assertIn('if (app.state().hide) app.confirm(t("shows_address"), t("check"), look);', why)
        self.assertIn('if (server == null || !covered(app.state(), host)) direct(() -> measure(host));', why)
        for name in ('measure', 'limits'):
            started = re.findall(rf'(?<!void )(?<!\w)(?:this::)?{name}(?:\(\w+\))?(?=[);])', why)
            self.assertTrue(started)
            self.assertEqual(len(re.findall(rf'direct\((?:\(\) -> |this::){name}\b', why)), len(started), name)
        desk = (PHONE / 'src/ServiceDesk.java').read_text(encoding='utf-8')
        self.assertIn('if (shows(app)) app.confirm(', desk)
        self.assertIn('return app.state().hide && server(app) == null;', desk)
        # Lists and strangers with a proxy see the server in use, or the person was told that they see the phone.
        page = (PHONE / 'src/ProxiesScreen.java').read_text(encoding='utf-8')
        self.assertIn('private OpenNodes.Node carrier() { return ServiceDesk.server(app); }', page)
        self.assertIn('if (carrier() == null) news.put("proxies_seen", t("proxies_seen"));', page)
        self.assertEqual((page.count('Look.proxies('), page.count('OpenNodes.Node carrier = carrier();')), (2, 2))
        page = (PHONE / 'src/ConnectionScreen.java').read_text(encoding='utf-8')
        self.assertIn('if (app.state().hide) app.confirm(t("shows_address"), t("check_start"), this::data);', page)
        self.assertEqual((page.count('Checkup.start('), page.count('this::start'), page.count('start();')), (1, 1, 1))
        self.assertIn('if (alone && app.state().hide && !agreed)', (PHONE / 'src/TestScreen.java').read_text(encoding='utf-8'))

    def test_every_connection_through_a_server_is_watched(self):
        run = (PHONE / 'src/AutoRun.java').read_text(encoding='utf-8')
        follow = run[run.index('private void follow(MainActivity app)'):run.index('/** Called with every message of the service.')]
        self.assertIn('search.watch(AutoWay.of(saved.state));', follow)
        self.assertNotIn('strangers(', follow)      # the consent stays a question
        self.assertIn('AutoRun.changed(this);', (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8'))

    def test_the_app_says_nothing_about_servers_that_nobody_has_checked(self):
        run = (PHONE / 'src/AutoRun.java').read_text(encoding='utf-8')
        # The network has gone in the middle of a search for calls: "none of the servers checked fits" would be a lie then.
        self.assertEqual(re.findall(r'callsMissed = calls[^;]*;', run), ['callsMissed = calls && Look.link(context) != null;'])
        # A site that goes past every server is no reason to refuse one.
        needed = run[run.index('static Set<String> needed('):run.index('/** What no server could do')]
        self.assertIn('wanted.removeIf(state::past);', needed)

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
