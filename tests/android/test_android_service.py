# SPDX-License-Identifier: GPL-3.0-only
"""Rules of the VPN service on the phone that no test on the JVM can reach, because its class needs Android."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

PHONE = Path(__file__).resolve().parents[2] / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'


class Service(unittest.TestCase):
    def test_always_hide_and_a_way_that_shows_the_address_never_meet(self):
        run = (PHONE / 'src/session/CoreSession.java').read_text('utf-8')
        request = run[run.index('private byte[] request()'):run.index('@Override public void run()')]
        self.assertIn('if (descriptor != null && open.broken()) throw new IOException();', request)
        self.assertLess(request.index('open.broken()'), request.index('open.request('))
        back = (PHONE / 'src/search/AutoRun.java').read_text('utf-8')
        self.assertIn('|| origin.broken()) return null;', back)
        for name in ('WhyScreen', 'TestScreen'):
            page = next((PHONE / 'src').rglob(f'{name}.java')).read_text('utf-8')
            for start in re.finditer(r'app\.save\(app\.state\(\)\.choose\(OpenNodes\.Mode\.ALONE', page):
                self.assertIn('if (Shield.unseen(app) || !', page[start.start() - 40:start.start()], name)
        # A search for proxies tells no server that may be the second of two who is here.
        look = (PHONE / 'src/check/Look.java').read_text('utf-8')
        proxies = look[look.index('static Look proxies('):]
        self.assertIn('Shield.direct(context, node)', proxies[:proxies.index('look.servers(state, nodes);')])
        heard = (PHONE / 'src/check/Safety.java').read_text('utf-8')
        heard = heard[heard.index('static void heard('):heard.index('private static void tell(')]
        self.assertNotIn('nodes.nodes', heard)
        self.assertLess(heard.index('node == OpenNodes.TOR'), heard.index('condemn('))

    def test_the_core_itself_keeps_the_address_hidden(self):
        """Whoever starts a core, an always-on VPN or a page, it begins closed. No path of the app has to remember it."""
        nodes = (PHONE / 'src/servers/OpenNodes.java').read_text('utf-8')
        self.assertIn('if (hide && !check) request.put("Hide", true);', nodes)
        session = (PHONE / 'src/session/CoreSession.java').read_text('utf-8')
        self.assertIn('own && Where.trusts(context, node.key)', session)
        policy = (PHONE / 'engine/policy.go').read_text('utf-8')
        for start in ('func (r relay) follow(', 'func (r relay) ListenPacketContext('):
            body = policy[policy.index(start):]
            body = body[:body.index('\n}\n')]
            self.assertLess(body.index('v.passes(r.current()'), body.index('ward.Load().'))
            self.assertIn('!v.through(conn.Chains()', body)
        dial = policy[policy.index('func (r relay) DialContext('):]
        dial = dial[:dial.index('\n}\n')]
        self.assertIn('r.follow(ctx, target)', dial)
        self.assertNotIn('ward.Load()', dial)  # no way past the check
        way = (PHONE / 'src/search/AutoWay.java').read_text('utf-8')
        self.assertIn('void hold() { held = true; }', way)
        run = (PHONE / 'src/search/AutoRun.java').read_text('utf-8')
        refuse = run[run.index('private void refuse() {'):]
        self.assertLess(refuse.index('search.hold();'), refuse.index('use(search.current())'))
        self.assertEqual(run.count('run.hiding();'), 2)  # single servers and pairs

    def test_nobody_is_asked_for_a_star_where_it_could_harm(self):
        """The terminal, the page of the computer and the phone leave out the same places."""
        computer = PHONE.parents[1] / 'proxy_workbench/base/project_sign.py'
        if not computer.exists():
            self.skipTest('The sign of the project is not in this tree yet.')
        zones = re.search(r'_RESTRICTED = frozenset\("""(.*?)"""', computer.read_text('utf-8'), re.S)[1].split()
        java = (PHONE / 'src/state/Project.java').read_text('utf-8')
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
        self.assertIn('if (request.open && !locks()) TunnelRoutes.add(builder::addRoute);', self.source)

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
        source = (PHONE / 'src/update/AutoUpdate.java').read_text(encoding='utf-8')
        self.assertIn('private static boolean connecting() { return TunnelService.starting() || AutoRun.view().running(); }', source)
        night = source[source.index('private static void night('):source.index('static void install(')]
        self.assertLess(night.index('connecting()'), night.index('install(context)'))
        page = (PHONE / 'src/screens/settings/UpdateScreen.java').read_text(encoding='utf-8')
        page = page[page.index('private void install() {'):]
        self.assertLess(page.index('app.starting() || AutoRun.view().running()'), page.index('AutoUpdate.install(owner)'))

    def test_the_address_is_never_shown_silently(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertRegex(run, r'if \(hid && choice\.mode == OpenNodes\.Mode\.ALONE\) \{\s+hid = false;\s+shown\(true\);\s+TunnelService\.visible\(context\);')
        # The notification is gone after a restart of the phone, and the state is not.
        self.assertIn('if (state.mode == OpenNodes.Mode.ALONE && prefs(owner).getBoolean("shown", false)) TunnelService.visible(owner);', run)
        self.assertIn('if (way == Way.WITHOUT_SERVER && hid) trial(', run)
        self.assertIn('visible(context, "note_visible_more")', self.method('static void visible(Context context)'))
        note = self.method('private static void visible(Context context, String why)')
        for part in ('IMPORTANCE_HIGH', 'Lang.t("note_visible")', 'Lang.t(why)', 'action(context, "disconnect", STOP)'):
            self.assertIn(part, note)
        # While nobody looks at the page nothing opens by itself, not even after a trial. A notice asks.
        self.assertIn('return saved.state.hide || Shield.level(context) == Shield.Level.TWO || hid && TunnelService.changed == null;\n', run)
        self.assertIn('if (hid && TunnelService.changed == null && Trouble.servers(search.reason()) && !search.reason().equals(AutoWay.UNPROVEN) && !Look.portal(context)) {', run)
        asks = self.method('static void closed(Context context, boolean open)')
        self.assertIn('if (open) notice.addAction(action(context, "note_open", BARE));', asks)
        self.assertIn('action(context, "disconnect", STOP)', asks)
        self.assertIn('setOnlyAlertOnce(true)', asks)  # the search comes back every ten minutes, also at night
        # While the own server is silent and nobody has answered, neither a stranger's server nor the way without one opens.
        self.assertIn('public boolean strangersAllowed() { return strangers(context) && !asks(); }', run)
        self.assertIn('if (asks()) return true;', run)
        self.assertIn('if (result != Pool.Check.PASSED || hide()) run.fail("bypass_fails");', run)
        # The answer counts for one search and its connection. In the next one the own server is the first again.
        self.assertIn('public boolean freshKeys() { return Safety.asking(context) ||', run)
        self.assertIn('if (search.chosen() == Way.OWN) Safety.over();', run)
        # A stranger's server that the last connection has left in the saved choice is no answer. Only a connection that goes on
        # without a press, or a server that the person picks by hand, needs no question.
        safety = (PHONE / 'src/check/Safety.java').read_text(encoding='utf-8')
        self.assertIn('return !agreed && AutoWay.hasOwn(state) && asking(context);', safety)
        self.assertIn('agreed = false;', safety[safety.index('static void ended('):safety.index('static void heard(')])
        self.assertIn('Safety.resumed(saved.state);', self.method('private VpnRequest again(boolean killed)'))
        self.assertIn('app.state().strangers.contains(key)) Safety.agree();', (PHONE / 'src/screens/keys/KeyScreen.java').read_text(encoding='utf-8'))
        back = run[run.index('@Override public Way back()'):run.index('@Override public void stop()')]
        self.assertIn('if (applied == Way.OWN) Safety.over();', back)
        # A server that the person has added is never thrown out because a stranger's list had it as well.
        self.assertIn('!(list.strangers.contains(node.key) && Safety.bad(context, node))', run)

    def test_page_and_core_know_the_same_watched_sites(self):
        core = (PHONE / 'engine/guard.go').read_text(encoding='utf-8')
        page = (PHONE / 'src/check/Proof.java').read_text(encoding='utf-8')
        sites = re.findall(r'"([^"]+)"', re.search(r'watchedSites = \[\]string\{(.*?)\}', core).group(1))
        names = re.findall(r'"([^"]+)"', re.search(r'WATCHED = \{(.*?)\}', page).group(1))
        self.assertEqual([site.removeprefix('www.').rsplit('.', 1)[0] for site in sites], [name.lower() for name in names])
        for guide in ('privacy-technical.md', 'privacy-technical.ru.md'):
            text = (PHONE.parents[1] / 'docs' / guide).read_text(encoding='utf-8')
            for site in sites:
                self.assertIn(f'`{site}`', text)

    def test_safety_uses_only_the_current_measurements(self):
        safety = (PHONE / 'src/check/Safety.java').read_text(encoding='utf-8')
        # A new core can have the same server after a crash or network change.
        begins = safety[safety.index('static void begins()'):safety.index('static void state(')]
        for part in ('about("");', 'certificates = null;', 'opened = null;', 'address = plainClosed = null;'):
            self.assertIn(part, begins)
        heard = safety[safety.index('static void heard('):safety.index('private static void tell(')]
        self.assertNotIn('equals("silent")', heard)
        self.assertIn('certificates = new Fact<>(proof)', heard)
        self.assertEqual(safety.count('certificates.value.genuine()'), 2)  # main page and the protection page
        self.assertIn('int apart = TunnelService.apart();', safety)
        self.assertIn('Lang.t("pool_apps_outside")', safety)
        self.assertIn('Lang.number(apart)', safety)
        end = safety[safety.index('static void ended('):safety.index('static void heard(')]
        self.assertIn('lockdown = null;', end)
        self.assertIn('connection++;', end)
        screen = (PHONE / 'src/ui/Guard.java').read_text(encoding='utf-8')
        self.assertIn('stranger() && connection == Safety.connection()', screen)
        self.assertIn('Model.everything(app) ? "safe_own_hint" : "health_ordinary_open"', screen)
        self.assertIn('everything ? "safe_own_silent_more" : "health_ordinary_open"', safety)
        self.assertIn('Safety.silent(context, saved.state.everything)', (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8'))

    def test_no_saved_choice_can_override_consent_or_a_ban(self):
        safety = (PHONE / 'src/check/Safety.java').read_text(encoding='utf-8')
        self.assertIn('!AutoRun.strangers(context) || !check && AutoRun.asks(context, nodes)', safety)
        self.assertIn('if (Safety.continuing(this, saved.state)) Safety.resumed(saved.state);', self.method('private VpnRequest again(boolean killed)'))
        self.assertIn('state.picked.substring(0, 16).equals(memory(context).getString(RESUME, ""))', safety)
        for method in ('ended', 'revoked'):
            start = safety.index('static void ' + method + '(')
            self.assertIn('remove(RESUME)', safety[start:safety.index('\n    }', start)])
        self.assertIn('Safety.revoked(context);', (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8'))
        core = (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8')
        # Checks have a null descriptor but still use the same bans and DNS protection as the VPN.
        self.assertIn('output.write(open == null ? request() : Safety.guarded(context, open, request(), descriptor == null))', core)
        self.assertIn('catch (IOException ended) { core.kill(); }', core[core.index('synchronized void plain('):core.index('private synchronized void control(')])
        look = (PHONE / 'src/check/Look.java').read_text(encoding='utf-8')
        self.assertEqual(look.count('look.servers(keys, nodes);'), 2)  # fetch and lists
        self.assertIn('look.servers(app.state(), java.util.Collections.singletonList(node))', look)
        self.assertIn('Proof.carriers(request, source, selected,', look)
        self.assertIn('AutoRun.strangers(context) && !Safety.bad(context, node) && !AutoRun.asks(context, source)', look)
        self.assertEqual((PHONE / 'engine/look.go').read_text().count('Strangers: r.Strangers'), 1)  # one request for every kind of look
        update = (PHONE / 'src/update/AutoUpdate.java').read_text(encoding='utf-8')
        self.assertRegex(update, r'catch \(Exception unreadable\) \{\s+if \(!asked\) return null;')

    def test_a_switch_that_was_turned_while_the_core_started_reaches_it(self):
        run = (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8')
        run = run[run.index('@Override public void run()'):]
        places = [run.index(text) for text in ('allowed = Safety.plain()', 'Safety.guarded(context, open, request(), descriptor == null)', 'control(output);',
                                               '!heeds && allowed != Safety.plain()) plain(!allowed);', 'heeds = true;')]
        self.assertEqual(places, sorted(places))

    def test_notifications_do_not_replace_each_other(self):
        numbers = []
        for name in ('TunnelService', 'AutoUpdate', 'Safety'):
            source = next((PHONE / 'src').rglob(f'{name}.java')).read_text(encoding='utf-8')
            words = dict(re.findall(r'\b([A-Z]+) = (\d+)', source))
            used = set(re.findall(r'\b(?:notify|tell)\((?:context, )?(\d+|[A-Z]+),', source))
            self.assertTrue(used, name)
            numbers += sorted(words.get(item, item) for item in used)
        self.assertEqual(len(numbers), len(set(numbers)), numbers)
        safety = (PHONE / 'src/check/Safety.java').read_text(encoding='utf-8')
        # "Your server does not answer" goes when it answers again and when the connection ends.
        for method in ('static void state(', 'static void ended('):
            body = safety[safety.index(method):]
            self.assertIn('untell(context);', body[:body.index('\n    }\n')])

    def test_no_page_asks_a_site_past_the_server_without_a_question(self):
        """With "always hide my address" such a question would show the address of the phone. The app is outside its own VPN."""
        calls = {}
        for path in sorted((PHONE / 'src').rglob('*.java'), key=lambda path: path.name):
            source = path.read_text(encoding='utf-8')
            for name in ('site', 'allowed', 'services', 'entry'):
                if path.name != 'Look.java' and f'Look.{name}(' in source:
                    calls.setdefault(name, []).append(path.stem)
        # The search looks at the network itself (allowed), and an entry task is the question of another person.
        self.assertEqual(calls, {'site': ['WhyScreen'], 'allowed': ['AutoRun', 'WhyScreen'], 'services': ['ServiceDesk', 'WhyScreen'],
                                 'entry': ['EntryScreen']})
        why = (PHONE / 'src/screens/WhyScreen.java').read_text(encoding='utf-8')
        self.assertIn('if (hidden()) app.confirm(t("site_direct_ask"), t("check"),', why)
        self.assertIn('if (server == null || !covered(app.state(), host)) direct(() -> measure(host));', why)
        for name in ('measure', 'limits'):
            started = re.findall(rf'(?<!void )(?<!\w)(?:this::)?{name}(?:\(\w+\))?(?=[);])', why)
            self.assertTrue(started)
            self.assertEqual(len(re.findall(rf'direct\((?:\(\) -> |this::){name}\b', why)), len(started), name)
        desk = (PHONE / 'src/check/ServiceDesk.java').read_text(encoding='utf-8')
        self.assertIn('if (shows(app)) app.confirm(', desk)
        self.assertIn('return server(app) == null && (Shield.unseen(app) || TunnelService.openSession() && !TunnelService.alone());', desk)
        # Lists and strangers with a proxy see the server in use, or the person was told that they see the phone.
        page = (PHONE / 'src/screens/ProxiesScreen.java').read_text(encoding='utf-8')
        self.assertIn('private OpenNodes.Node carrier() { return ServiceDesk.server(app); }', page)
        self.assertIn('if (carrier() == null) news.put("proxies_seen", t("proxies_seen"));', page)
        self.assertEqual((page.count('Look.proxies('), page.count('OpenNodes.Node carrier = carrier();')), (2, 2))
        page = (PHONE / 'src/screens/ConnectionScreen.java').read_text(encoding='utf-8')
        self.assertIn('if (app.state().hide) app.confirm(t("shows_address"), t("check_start"), this::data);', page)
        self.assertIn('HomeScreen.canSwitch(app, TunnelService.alone())', page)
        self.assertIn('HomeScreen.switchServer(app);', page)
        self.assertIn('p.main(page, t("health_btn_countries"), () -> app.tab(1));', page)
        self.assertEqual((page.count('Checkup.start('), page.count('this::start'), page.count('start();')), (1, 1, 1))
        self.assertIn('if (alone && Shield.unseen(app) && !agreed)', (PHONE / 'src/screens/TestScreen.java').read_text(encoding='utf-8'))

    def test_one_server_never_takes_the_place_of_two(self):
        # The core refuses it, so a start that went past the search would only end in a failure.
        for path in (PHONE / 'src').rglob('*.java'):
            if path.name not in ('MainActivity.java', 'AutoRun.java', 'Shield.java'):
                self.assertNotIn('app.connect()', path.read_text(encoding='utf-8'), path.name + ' has to use Shield.connect')
        self.assertIn('quest, descriptor == null ? null : open, Shield.doubled(context));', (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8'))
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertRegex(run, r'if \(Shield\.doubled\(context\) && !Pairs\.chosen\(next\)\) \{\s+applied = null;\s+search\.resume\(\);')
        self.assertRegex(run, r'if \(Shield\.doubled\(context\)\) \{\s+pairs\(all, way, network, more\);\s+return;')
        # A test straight from the phone would tell a second server who is here. A new page that tests servers has to decide it too.
        for path in (PHONE / 'src').rglob('*.java'):
            source = path.read_text(encoding='utf-8')
            if 'new CoreSession(' in source and path.name not in ('TunnelService.java', 'CheckPanel.java', 'TestScreen.java'):  # the session, the pool, a press on "Check"
                self.assertTrue(re.search(r'Shield\.doubled\(\w+\)', source), path.name)
        tested = (PHONE / 'src/screens/TestScreen.java').read_text(encoding='utf-8')
        self.assertIn('OpenNodes single = Pairs.without(state)', tested)

    def test_a_download_does_not_contact_a_second_server(self):
        look = (PHONE / 'src/check/Look.java').read_text(encoding='utf-8')
        helpers = re.findall(r'for \(OpenNodes\.Node node : keys\.nodes\)\s+if \(.*', look)
        self.assertEqual(len(helpers), 2)
        for row in helpers:
            self.assertIn('Shield.direct(context, node)', row)
        rule = (PHONE / 'src/search/Shield.java').read_text(encoding='utf-8')
        self.assertIn('return !doubled(context) || Pairs.pair(node) || !Pairs.sealed(node.options, true) || !ownLater(context) && AutoRun.strangers(context);', rule)

    def test_with_two_servers_the_phone_asks_nobody_who_also_answers_through_them(self):
        look = (PHONE / 'src/check/Look.java').read_text(encoding='utf-8')
        ask = look[look.index('private Map<String, Object> ask(long limitMs)'):]
        self.assertLess(ask.index('request.put("Apart", Shield.doubled(context));'), ask.index('core.launch()'))
        # A pair whose second server is one of the person carries downloads as well, or they would go out directly.
        self.assertEqual(look.count('request.put("Own", Pairs.ownLater(source, selected.get(0)));'), 1)
        engine = (PHONE / 'engine/look.go').read_text(encoding='utf-8')
        answer = engine[engine.index('func runLook('):engine.index('// addresses finds one public IPv4')]
        self.assertLess(answer.index('guard(conn, true, questions)'), answer.index('r.open()'))
        self.assertNotIn('openRequest{', answer)
        start = (PHONE / 'engine/policy.go').read_text(encoding='utf-8')
        start = start[start.index('func runOpen('):]
        self.assertLess(start.index('r.settle()'), start.index('r.serve(conn, fd)'))

    def test_servers_that_heard_from_the_phone_are_remembered_before_they_are_asked(self):
        run = (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8')
        self.assertLess(run.index('Known.contacted(context, Pairs.contacts(open, quest));'), run.index('output.write(open == null'))
        known = (PHONE / 'src/search/Known.java').read_text(encoding='utf-8')
        cleared = known[known.index('static void cleared(Context context)'):]
        self.assertIn('met(context).edit().clear().apply();', cleared[:cleared.index('\n    }')])

    def test_consent_is_checked_again_before_starting_the_core(self):
        run = (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8')
        request = run[run.index('private byte[] request()'):run.index('@Override public void run()')]
        self.assertIn('boolean allowed = AutoRun.strangers(context);', request)
        self.assertRegex(request, r'patient\(\), allowed,\s+descriptor == null \? java\.util\.Collections\.emptySet\(\) : AwayStore\.refused\(context, open\), more\(\)\)')
        self.assertIn('quest != null && !allowed', request)

    def test_downloads_stay_with_the_current_pair(self):
        for field in ('volatile Health health', 'volatile Connection live', 'volatile VpnRequest queued', 'volatile String lastKey'):
            self.assertIn(field, self.source)
        look = (PHONE / 'src/check/Look.java').read_text(encoding='utf-8')
        self.assertIn('only = alone || server != null && Pairs.pair(server);', look)
        self.assertEqual(look.count('protect();'), 2)
        protect = look[look.index('private void protect()'):look.index('private Map<String, Object> fetch(')]
        self.assertIn('TunnelService.lastKey()', protect)
        self.assertIn('!AutoRun.strangers(context)', protect)
        self.assertIn('throw new IOException()', protect)
        self.assertIn('if (only) task.put("Only", true);', look)

    def test_only_a_complete_pair_check_on_this_network_can_be_used(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        seek = run[run.index('private void seek('):run.index('private void check(OpenNodes list, Way way,')]
        use = seek.index('Pairs.choice(')
        self.assertLess(seek.index('CoreSession.current(networks, network, false)'), use)
        self.assertLess(seek.index('result == Pool.Check.PASSED'), use)
        self.assertIn('Pairs.secondHosts(state)', run)
        status = self.method('@Override public void status(int index, String... words)')
        self.assertIn('nodes.used().get(report.now)', status)
        self.assertIn('Pairs.publicContact(nodes,', status)
        self.assertIn('Known.worked(', status)

    def test_double_has_no_silent_split_route(self):
        model = (PHONE / 'src/state/Model.java').read_text(encoding='utf-8')
        choice = model[model.index('static boolean everything(MainActivity app, boolean all)'):model.index('static boolean alwaysHide(')]
        self.assertLess(choice.index('!all && Shield.level(app) == Shield.Level.TWO'), choice.index('app.save('))
        self.assertIn('guard_all_sites', choice)

    def test_no_tick_before_sites_see_a_server(self):
        # A choice proves nothing. The line about the level only says what is missing, and the shield with its tick stands beside
        # the address that sites have seen.
        page = (PHONE / 'src/screens/settings/ShieldScreen.java').read_text(encoding='utf-8')
        line = page[page.index('static void line(MainActivity app, Ui ui, LinearLayout foot) {'):]
        line = line[:line.index('/** The way of the connection')]
        self.assertNotIn('"shield"', line)
        self.assertIn('if (!single && !(', line)
        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        seen = home[home.index('private void exit(String code) {'):]
        self.assertIn('boolean hidden = now.hidden && all;', seen)
        self.assertIn('ui.icon(hidden ? "shield" : "globe"', seen)
        moment = (PHONE / 'src/state/Moment.java').read_text(encoding='utf-8')
        self.assertIn('exit != null && Boolean.TRUE.equals(exit.hidden);', moment)

    def test_a_search_in_vain_for_another_pair_is_told(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        back = run[run.index('@Override public Way back() {'):run.index('@Override public void stop() {')]
        self.assertIn('kept = pressed && Shield.doubled(context) && Pairs.chosen(saved.state);', back)
        better = run[run.index('private void peeked(Boolean active) {'):run.index('search.better();')]
        self.assertIn('pressed = kept = false;', better)

    def test_the_consent_to_one_server_ends_with_the_connection(self):
        start = self.method('@Override public int onStartCommand(Intent intent, int flags, int startId)')
        self.assertLess(start.index('return kept(); // it runs already'), start.index('if (saved) Shield.again();'))
        self.assertLess(start.index('if (saved) Shield.again();'), start.index('again(intent == null)'))
        rule = (PHONE / 'src/search/Shield.java').read_text(encoding='utf-8')
        self.assertRegex(rule, r'static void connect\(MainActivity app\) \{\s+if \(app\.idle\(\)\) once = false;')
        lower = rule[rule.index('static void lower('):rule.index('static void renew(')]
        self.assertLess(lower.index('app.state().hide || level(app) != Level.TWO'), lower.index('once = true;'))

    def test_the_level_is_told_from_the_connection_and_never_from_a_name(self):
        rule = (PHONE / 'src/search/Shield.java').read_text(encoding='utf-8')
        self.assertIn('health.pair ? Pairs.codes(health.server) : null;', rule)
        self.assertIn('return Pairs.route(codes, TunnelService.exit);', rule)
        self.assertIn('!health.pair);', rule)
        self.assertIn('TunnelService.health.state == Health.State.BYPASS;', rule)
        for path in (PHONE / 'src').rglob('*.java'):
            if path.name not in ('Pairs.java', 'Shield.java', 'Flag.java'):
                self.assertNotIn('Pairs.codes(', path.read_text(encoding='utf-8'), path.name)

    def test_a_direct_look_at_a_site_is_asked_first(self):
        page = (PHONE / 'src/screens/WhyScreen.java').read_text(encoding='utf-8')
        check = page[page.index('private void check() {'):page.index('private void network() {')]
        self.assertLess(check.index('if (hidden()) app.confirm(t("site_direct_ask"), t("check"),'), check.index('Look.site('))
        self.assertIn('return Shield.unseen(app) || TunnelService.openSession() && state.mode != OpenNodes.Mode.ALONE;', page)
        shield = (PHONE / 'src/search/Shield.java').read_text(encoding='utf-8')
        self.assertIn('return app.state().hide || level(app) == Level.TWO;', shield)

    def test_direct_consent_belongs_to_one_check_of_one_site(self):
        page = (PHONE / 'src/screens/WhyScreen.java').read_text(encoding='utf-8')
        check = page[page.index('private void check() {'):page.index('private void network() {')]
        self.assertNotIn('private boolean agreed;', page)
        self.assertIn('direct(() -> measure(host));', check)  # every check asks anew
        self.assertIn('Look.site(app, host,', check)
        self.assertEqual(page.count('Look.site('), 1)

    def test_tick_requires_full_coverage(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        self.assertIn('RUN.presentExit == TunnelService.exit ? RUN.presentExit : null', run)
        page = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        whole = page[page.index('private void exit(String code) {'):]
        whole = whole[whole.index('boolean all = '):].split(';', 1)[0]
        for guard in ('Model.everything(app)', 'Model.apart(app)==0', 'TunnelService.apart()==0', '!now.serverless'):
            self.assertIn(guard, whole)

    def test_pair_messages_are_available_in_english_and_russian(self):
        for folder in ('values', 'values-ru'):
            texts = {e.attrib['name']: e.text for e in ET.parse(PHONE / 'res' / folder / 'strings.xml').findall('string')}
            for name in ('guard_finding', 'trouble_pair_kept', 'guard_route_unknown', 'guard_all_sites', 'site_direct_ask'):
                self.assertTrue(texts[name].strip())
            for name in ('guard_two_limits', 'guard_two_own_limits'):
                self.assertIn('1.1.1.1', texts[name])
                self.assertIn('Cloudflare', texts[name])
        circle = (PHONE / 'src/ui/ConnectView.java').read_text(encoding='utf-8')
        self.assertIn('pair ? Lang.t("guard_finding")', circle)

    def test_one_server_consent_does_not_survive_a_failed_start(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        stop = run[run.index('@Override public void stop() {'):run.index('private void disconnect() {')]
        self.assertIn('Shield.again();', stop)
        self.assertIn('"no_pair"', run[run.index('private static final Set<String> NETWORK'):run.index('private void awaitNetwork()')])

    def test_every_connection_through_a_server_is_watched(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        follow = run[run.index('private void follow(MainActivity app)'):run.index('/** Called with every message of the service.')]
        self.assertIn('search.watch(AutoWay.of(saved.state));', follow)
        self.assertNotIn('strangers(', follow)      # the consent stays a question
        self.assertIn('AutoRun.changed(this);', (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8'))

    def test_the_app_says_nothing_about_servers_that_nobody_has_checked(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        # The network has gone in the middle of a search for calls: "none of the servers checked fits" would be a lie then.
        self.assertEqual(re.findall(r'callsMissed = calls[^;]*;', run), ['callsMissed = calls && Look.link(context) != null;'])
        # A site that goes past every server is no reason to refuse one.
        needed = run[run.index('static Set<String> needed('):run.index('/** What no server could do')]
        self.assertIn('wanted.removeIf(state::past);', needed)

    def test_a_download_names_a_missing_network_and_a_foreign_vpn(self):
        look = (PHONE / 'src/check/Look.java').read_text(encoding='utf-8')
        fetch = look[look.index('Map<String, Object> fetch('):look.index('@Override public String redirect')]
        self.assertIn('look.ask(limitMs)', fetch)
        self.assertNotIn('catch', fetch)

    def test_another_app_cannot_enter_the_task(self):
        activity = ET.parse(PHONE / 'AndroidManifest.xml').getroot().find('application').find('activity')
        self.assertEqual(activity.get(NS + 'taskAffinity'), '')

    def test_known_sample_handles_all_filtered_strangers(self):
        known = (PHONE / 'src/search/Known.java').read_text(encoding='utf-8')
        sample = known[known.index('private static OpenNodes sample('):known.index('// ---- What was learned')]
        self.assertIn('strange = OpenNodes.strangers(all)', sample)
        self.assertIn('strange.nodes.isEmpty()', sample)
        self.assertNotIn('OpenNodes.parse(OpenNodes.strangers(all).export())', sample)

    def test_network_capabilities_checked_once_without_npe(self):
        known = (PHONE / 'src/search/Known.java').read_text(encoding='utf-8')
        ready = known[known.index('private static void ready('):known.index('private static void test(')]
        self.assertNotIn('networks.getNetworkCapabilities(network).hasCapability(', ready)
        self.assertLess(ready.index('CoreSession.eligible(caps, false)'), ready.index('caps.hasCapability('))
        keeper = (PHONE / 'src/search/ReserveKeeper.java').read_text(encoding='utf-8')
        consider = keeper[keeper.index('public static void consider('):keeper.index('static void stop()')]
        self.assertIn('CoreSession.eligible(caps, false)', consider)
        self.assertNotIn('CoreSession.current(networks, network, false)', consider)

    def test_another_server_avoids_current_and_reserve_respects_bans(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        use = run[run.index('@Override public void use(Way way)'):run.index('private OpenNodes untried(')]
        self.assertIn('pinnedByHand(context, state) && !bare.contains(state.picked) && !state.picked.equals(avoid)', use)
        hunt = run[run.index('public static void hunt('):run.index('public static String reading()')]
        self.assertIn('TunnelService.lastKey()', hunt)
        there = run[run.index('private OpenNodes there(OpenNodes list)'):run.index('private void finishRotate(')]
        self.assertIn('Known.welcome(context,', there)
        pairs = run[run.index('private void pairs('):run.index('private void seek(')]
        self.assertIn('Known.welcome(context,', pairs)

    def test_search_checks_active_network_and_foreign_vpn_after_core_exit(self):
        run = (PHONE / 'src/search/AutoRun.java').read_text(encoding='utf-8')
        helper = run[run.index('private boolean lostNetwork('):run.index('private void trial(')]
        self.assertIn('CoreSession.current(networks, before, false)', helper)
        self.assertIn('"vpn".equals(Look.link(context)) ? "vpn_is_on" : "no_network"', helper)
        trial = run[run.index('private void trial('):run.index('private void warping(')]
        self.assertIn('lostNetwork(network,', trial)
        tor = run[run.index('private void tor('):run.index('private Runnable settleFor')]
        self.assertIn('lostNetwork(network,', tor)
        seek = run[run.index('private void seek('):run.index('private void check(OpenNodes list,')]
        self.assertIn('lostNetwork(network,', seek)
        check = run[run.index('private void check(OpenNodes list,'):run.index('private void take(')]
        self.assertIn('lostNetwork(network,', check)

    def test_known_streams_atlas_merges_without_json_and_batches_seen(self):
        known = (PHONE / 'src/search/Known.java').read_text(encoding='utf-8')
        gather = known[known.index('static boolean gather('):known.index('/** For the page Countries:')]
        self.assertNotIn('List<String> texts', gather)
        self.assertIn('maker.add(text);', gather)
        merge = known[known.index('static OpenNodes merge('):known.index('/** "Delete all keys"')]
        self.assertNotIn('OpenNodes.parse(second.export())', merge)
        sample = known[known.index('private static OpenNodes sample('):known.index('// ---- What was learned')]
        self.assertNotIn('OpenNodes.parse(OpenNodes.strangers(all).export())', sample)
        shown = known[known.index('void look(OpenNodes.Report report)'):known.index('void end()')]
        self.assertNotIn('found(context, node, place, row.getValue());', shown)
        self.assertIn('seen(context, batch);', shown)
        cleared = known[known.index('public static void cleared('):known.index('// ---- For the page Countries')]
        self.assertIn('named.clear();', cleared)

    def body(self, file, begin):
        source = (PHONE / 'src' / file).read_text(encoding='utf-8')
        return source[source.index(begin):].split('\n    }\n', 1)[0]

    def test_a_start_without_the_window_is_watched(self):
        """Always-on VPN and the button of a notice after "Disconnect" or a pause: a dead server is replaced all the same."""
        resume = self.body('search/AutoRun.java', 'public static void resume(Application owner')
        self.assertLess(resume.index('mode = "watch";'), resume.index('if (mode == null && !elsewhere && !refused) return;'))
        # Without an answer to the question about strangers the watch would switch the VPN off.
        self.assertIn('!state.tor() && !(AutoWay.strange(AutoWay.of(state)) && asks(owner, state))', resume)

    def test_a_question_about_a_silent_half_of_a_pair_ends_nothing_and_lasts_one_round(self):
        self.assertIn('return mute ? Way.OWN : AutoWay.of(saved.state);', self.body('search/AutoRun.java', '@Override public Way session()'))
        for begin in ('@Override public void look()', '@Override public Way back()'):
            self.assertIn('mute = false;', self.body('search/AutoRun.java', begin))

    def test_the_page_of_updates_asks_who_never_wants_to_be_seen(self):
        page = (PHONE / 'src/screens/settings/UpdateScreen.java').read_text(encoding='utf-8')
        self.assertEqual((page.count('agreed(this::check)'), page.count('agreed(this::download)')), (2, 1))
        self.assertNotRegex(page, r'\) (check|download)\(\); \}\)')
        self.assertIn('if (Shield.unseen(app) && !TunnelService.openSession()) app.confirm(', self.body('screens/settings/UpdateScreen.java', 'public static void agreed('))

    def test_a_long_sleep_and_another_network_are_noticed(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        woken = service[service.index('Intent.ACTION_SCREEN_ON.equals(action)'):service.index('AutoRun.screenOn();')]
        self.assertIn('SystemClock.elapsedRealtime() - darkSince >= SLEPT_MS) look();', woken)       # The clock that goes on in a sleep.
        self.assertIn('RUN.schedule();', self.body('search/AutoRun.java', 'public static void screenOn()'))
        lost = self.body('search/AutoRun.java', 'private boolean lostNetwork(')
        self.assertLess(lost.index('search.elsewhere();'), lost.index('retry.accept(next);'))
        self.assertIn('fresh.nodes.isEmpty() && lostNetwork(before, next -> download(first))', self.body('search/AutoRun.java', 'private void download(boolean first)'))


if __name__ == '__main__':
    unittest.main()
