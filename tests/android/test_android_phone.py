# SPDX-License-Identifier: GPL-3.0-only
"""Android wiring for the phone settings. State transitions run in tests/unit on the JVM."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

PHONE = Path(__file__).resolve().parents[2] / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'


def source(name):
    return (PHONE / 'src' / (name + '.java')).read_text(encoding='utf-8')


class PhoneSettings(unittest.TestCase):
    def test_automatic_lists_wait_for_protected_session_even_before_first_connection(self):
        look = source('check/Look')
        route = look.split('private boolean protectedRoute()', 1)[1].split('public Download through(', 1)[0]
        for choice in ('keys.hide', 'keys.tor()', 'Shield.doubled(context)', 'Pairs.chosen(keys)'):
            self.assertIn(choice, route)
        guard = look.split('private void protect()', 1)[1].split('private Map<String, Object> fetch(', 1)[0]
        self.assertIn('if ((automatic || TunnelService.openSession()) && protectedRoute()) requireSession = true;', guard)
        self.assertLess(guard.index('requireSession = true'), guard.index('requireSession && !TunnelService.openSession()'))
        self.assertIn('only = true', guard)
        for kind in ('fetch', 'lists'):
            self.assertRegex(look, rf'protect\(\);\s*Look look = new Look\(context, "{kind}"\)')

    def test_background_lists_and_probes_recheck_saved_protection(self):
        look = source('check/Look')
        route = look.split('private boolean protectedRoute()', 1)[1].split('public Download through(', 1)[0]
        self.assertIn('automatic && avoidDirect(context)', route)
        self.assertIn('OpenStore.load(context).state', route)
        self.assertIn('catch (Exception unreadable) { return true; }', route)
        for name in ('search/Known', 'search/ReserveKeeper'):
            self.assertIn('Look.Download.avoidDirect(context)', source(name))

    def test_automatic_direct_retry_stops_if_protection_was_turned_on(self):
        look = source('check/Look')
        self.assertIn('automaticDownload && !onlyThroughServer && Download.avoidDirect(context)', look)
        self.assertIn('look.onlyThroughServer = only', look.split('new Look(context, "lists")', 1)[1])
        self.assertIn('look.onlyThroughServer = only', look.split('new Look(context, "fetch")', 1)[1].split('return look.ask', 1)[0])
        bind = look.split('CoreProcess.bind(', 1)[1].split('continue;', 1)[0]
        self.assertIn('directBlocked()', bind)
        dns = look.split("tag == 'D'", 1)[1].split('resolve(channel,', 1)[0]
        self.assertIn('directBlocked()', dns)

    def test_download_threads_read_each_session_reference_once(self):
        session = source('TunnelService').split('static boolean openSession()', 1)[1].split('}', 1)[0]
        for field in ('live', 'queued'):
            self.assertEqual(len(re.findall(rf'\b{field}\b', session)), 1, field)

    def test_manual_updates_warn_for_saved_pairs_and_reserve_probes(self):
        for name in ('screens/settings/UpdateScreen', 'screens/settings/PhoneScreen', 'screens/ClosedNetScreen'):
            screen = source(name)
            self.assertIn('Pairs.chosen(app.state())', screen, name)
            self.assertIn('app.state().tor()', screen, name)
            self.assertIn('Shield.unseen(app)', screen, name)
            self.assertRegex(screen, r'app\.confirm\((?:Lang\.)?t\("shows_address"\)', name)

    def test_a_selected_pair_is_protected_even_while_switching_levels(self):
        self.assertIn('Pairs.chosen(state)', source('PhoneOptions'))
        guard = source('TunnelService').split('boolean protectsSession(', 1)[1].split('static void reconnect(', 1)[0]
        self.assertIn('Pairs.chosen(current.nodes)', guard)

    def test_malformed_options_and_tasker_extras_fail_closed(self):
        options = source('PhoneOptions')
        self.assertIn('catch (ClassCastException', options)
        where = source('search/Where')
        self.assertIn('catch (ClassCastException', where)
        tasker = source('TaskerControl')
        self.assertIn('catch (ClassCastException', tasker)
        self.assertLess(tasker.index('extras.get("key") instanceof String'), tasker.index('extras.getString("key")'))

    def test_silent_update_cannot_interrupt_protected_vpn(self):
        update = source('update/AutoUpdate')
        silent = update.split('private static boolean silent(', 1)[1].split('private static void night(', 1)[0]
        self.assertIn('TunnelService.protectsSession(context)', silent)
        self.assertIn('TunnelService.health.pair', silent)
        give = update.split('private static void give(', 1)[1].split('session.commit(', 1)[0]
        self.assertIn('if (automatic && !silent(context))', give)

    def test_tasker_command_is_bound_to_the_current_grant_until_delivery(self):
        control = source('TaskerControl')
        service = source('TunnelService')
        self.assertIn('TaskerControl.consume(this, intent)', service)
        disable = control.split('void disable(Context context)', 1)[1].split('void restore(', 1)[0]
        self.assertIn('queued = null', disable)
        self.assertIn('!AutoRun.view().running()', control)
        self.assertNotRegex(control, r'putExtra\([^)]*(?:digest|value)|\bLog\.')
        self.assertIn('Ui.secret(code)', source('screens/settings/PhoneScreen'))
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        self.assertEqual(root.find('application').get(NS + 'allowBackup'), 'false')

    def test_guest_approval_belongs_to_the_listener_shown_on_screen(self):
        service = source('TunnelService')
        self.assertIn('beside.allowCommand(address, shown)', service)
        self.assertIn('TunnelService.allowBeside(addr, snap)', source('screens/ShareVpnScreen'))
        self.assertIn('Beside.link(host)', service)
        self.assertIn('beside.resumeCommand(java.util.Collections.singletonList(host),', service)
        core = (PHONE / 'engine/beside.go').read_text(encoding='utf-8')
        self.assertIn('h.listener != ln || !h.onLinkLocked()', core)
        self.assertIn('h.allowed[peer] && h.onLinkLocked()', core)

    def test_road_does_not_activate_pending_manual_exclusions_or_survive_a_halt(self):
        service = source('TunnelService')
        reopen = service.split('private boolean reopened()', 1)[1].split('private boolean moved()', 1)[0]
        self.assertIn('request.packageNames()', reopen)
        self.assertNotIn(': saved.state.packages()', reopen)
        freeze = service.split('private void freeze()', 1)[1].split('private boolean reopened()', 1)[0]
        self.assertIn('blockRoad()', freeze)
        establish = service.split('private void establish(', 1)[1].split('private void failedStart(', 1)[0]
        self.assertLess(establish.index('request.retainPassing('), establish.index('request.configure('))
        simple = source('screens/HomeScreen').split('private void simple()', 1)[1].split('public void refresh()', 1)[0]
        self.assertIn('TunnelService.blockedScope()', simple)

    def test_protected_download_cannot_go_direct_after_disconnect_or_with_tor(self):
        look = source('check/Look')
        guard = look.split('private void protect()', 1)[1].split('private Map<String, Object> fetch(', 1)[0]
        self.assertIn('requireSession && !TunnelService.openSession()', guard)
        self.assertIn('keys.tor()', guard)
        known = source('search/Known')
        ready = known.split('private static void ready(', 1)[1].split('private static void test(', 1)[0]
        self.assertIn('saved.tor()', ready)
        self.assertIn('app.state().tor()', source('screens/settings/PhoneScreen'))
        self.assertIn('app.state().tor()', source('screens/settings/UpdateScreen'))

    def test_network_memory_erases_before_reenable_and_has_a_bounded_queue(self):
        where = source('search/Where')
        switch = where.split('void remember(Context context, boolean enabled)', 1)[1].split('void carried(', 1)[0]
        self.assertIn('putString("learned", all.save())', switch)
        self.assertNotIn('newSingleThreadExecutor', where)
        self.assertIn('ArrayBlockingQueue<>(1)', where)
        self.assertIn('if (!remember(context)) loaded.forgetServers()', where)

    def test_new_choices_are_local_off_and_cleared(self):
        options = source('PhoneOptions')
        for name in ('road', 'saving', 'simple'):
            self.assertIn(f'getBoolean("{name}", false)', options)
        self.assertIn('getBoolean("byNetwork", false)', source('search/Where'))
        clear = source('servers/OpenStore').split('static void clear(Context context)', 1)[1]
        self.assertIn('PhoneOptions.cleared(context)', clear)
        self.assertIn('Where.cleared(context)', clear)
        self.assertIn('TaskerControl.disable(context)', options)
        self.assertNotIn('PhoneOptions', source('state/PhoneMove'))
        self.assertNotIn('TaskerControl', source('state/PhoneMove'))

    def test_simple_view_has_a_scalable_control_and_one_press_back(self):
        more = source('screens/MoreScreen')
        self.assertIn('app.open(new PhoneScreen())', more)
        self.assertIn('case "PhoneScreen": return new PhoneScreen();', more)
        self.assertIn('if (on) app.home("", Ui.IDLE)', source('screens/settings/PhoneScreen'))
        home = source('screens/HomeScreen')
        simple = home.split('if (PhoneOptions.simple(app))', 1)[1].split('FrameLayout stage', 1)[0]
        self.assertEqual(simple.count('Ui.PRIMARY'), 1)
        self.assertIn('press(app)', simple)
        self.assertIn('simpleButton.setSingleLine(false)', simple)
        self.assertIn('simpleButton.setFocusedByDefault(true)', simple)
        self.assertIn('ACCESSIBILITY_LIVE_REGION_POLITE', simple)
        self.assertRegex(simple, r'PhoneOptions.simple\(app, false\);\s*redraw\(\)')
        self.assertIn('screen instanceof HomeScreen && PhoneOptions.simple(this)', source('MainActivity'))
        self.assertIn('if (simpleButton != null) { simple(); return; }', home)
        self.assertIn('if (lens != null) lens.active(true)', home)
        self.assertIn('state.serverless ? t("address_visible")', home)
        self.assertIn('t("apps_only_hint")', home.split('private void simple()', 1)[1].split('public void refresh()', 1)[0])

    def test_memory_follows_the_working_link_and_only_reorders_allowed_choices(self):
        where = source('search/Where')
        self.assertIn('network.equals(cm.getActiveNetwork())', where)
        self.assertIn('old.carried(server.key', where)
        self.assertIn('all.forgetServers()', where)
        self.assertIn('nodes.mode != OpenNodes.Mode.AUTO', where)
        self.assertIn('Shield.doubled(context)', where)
        run = source('search/AutoRun')
        self.assertRegex(run, r'Known.ordered\([^;]+\).first\(preferred\)')
        self.assertIn('avoid == null && tapped == null', run)
        self.assertIn('run.remember(Where.preferred(', run)
        service = source('TunnelService')
        self.assertIn('Where.carried(TunnelService.this, asked, nodes, current)', service)
        self.assertIn('Where.preferred(TunnelService.this, nodes, lastKey)', service)

    def test_road_overlays_the_existing_app_selection(self):
        self.assertIn('found.addAll(PhoneOptions.outside(context, state))', source('PassingStore'))
        options = source('PhoneOptions')
        self.assertIn('Phone.allowed(PassingStore.mode(context, state), state.only, state.tor())', options)
        self.assertIn('apps.find(name)', options)
        screen = source('screens/settings/PhoneScreen')
        self.assertIn('Phone.names(Phone.ROAD.keySet())', screen)
        self.assertIn('PassingStore.changed(app)', screen)
        self.assertNotIn('saveApps(', screen)
        service = source('TunnelService')
        self.assertIn('Phone.names(live.request.passing())', service)
        self.assertIn('saved.state.only ? String.join(",", request.packageNames())', service)
        self.assertIn('!nodes.only || !Phone.names(request.passing()).isEmpty()', service)
        self.assertGreaterEqual(source('screens/HomeScreen').count('t("phone_outside"'), 2)

    def test_app_switches_show_the_road_rule_without_changing_the_manual_list(self):
        screen = source('screens/settings/AppsScreen')
        self.assertIn('road = PhoneOptions.outside(app,', screen)
        self.assertIn('state.apps(only, state.outside, state.inside)', screen)
        self.assertIn('!road.contains(name)', screen)
        self.assertIn('t("past_row", t("phone_road"))', screen)
        self.assertIn('new PhoneScreen()', screen)
        self.assertIn('if (app.below(PhoneScreen.class)) app.onBackPressed()', screen)
        self.assertIn('Phone.names(live.request.passing(), live.request.packageNames())', source('TunnelService'))
        self.assertNotIn('outside.addAll(road)', screen)

    def test_erase_takes_effect_before_another_status_or_option_change(self):
        clear = source('search/Where').split('void cleared(Context context)', 1)[1]
        self.assertIn('memory(context).edit().clear().apply()', clear)
        self.assertNotIn('FILES.execute(() -> memory(app).edit().clear()', clear)

    def test_automatic_downloads_wait_and_buttons_keep_manual_access(self):
        update = source('update/AutoUpdate')
        self.assertIn('if (!asked && PhoneOptions.defer(context)) return null;', update)
        self.assertIn('if (!asked) network.automatic()', update)
        self.assertIn('.addTransportType(NetworkCapabilities.TRANSPORT_WIFI)', update)
        self.assertIn('else job.setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)', update)
        self.assertIn('PhoneOptions.saving(context)) base.put("BlockAds", true)', source('session/CoreSession'))
        self.assertIn('if (!allowGeneral) task.automatic()', source('search/ReserveKeeper'))
        lists = source('search/Known')
        self.assertIn('if (!manual) task.automatic()', lists)
        self.assertIn('app.state(), false, true)', lists)
        self.assertIn('if (manual || at == null || now - at > HOUR_MS)', lists)
        self.assertIn('sources = left(context, limited, manual)', lists)
        self.assertIn('Known.updateNow(app)', source('screens/settings/PhoneScreen'))
        self.assertIn('Known.updateStatus()', source('screens/settings/PhoneScreen'))
        self.assertIn('refreshed ? "phone_lists_done" : "proxies_no_lists"', lists)
        self.assertIn('AutoUpdate.network(owner, 60_000, true, null)', source('screens/settings/UpdateScreen'))
        look = source('check/Look')
        self.assertEqual(look.count('look.automaticDownload = automatic;'), 2)
        self.assertIn('if (automaticDownload && org.proxyworkbench.vpn.PhoneOptions.defer(context))', look)
        self.assertIn('expired() || automaticDownload && org.proxyworkbench.vpn.PhoneOptions.defer(context)', look)
        self.assertIn('keys.tor() && !Tor.on(context)', look)
        self.assertIn('for (OpenNodes.Node candidate : keys.used())', look)
        self.assertIn('saved.hide || Shield.doubled(context) || saved.tor()', update)

    def test_grant_is_private_and_checks_both_identity_and_consent(self):
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        providers = root.find('application').findall('provider')
        self.assertEqual(len({p.get(NS + 'authorities') for p in providers}), len(providers))
        provider = next(p for p in providers if p.get(NS + 'name') == '.TaskerControl')
        self.assertEqual(provider.get(NS + 'exported'), 'false')
        self.assertEqual(provider.get(NS + 'grantUriPermissions'), 'true')
        control = source('TaskerControl')
        self.assertIn('grantUriPermission(Phone.TASKER, address(context), READ)', control)
        self.assertIn('revokeUriPermission(Phone.TASKER, address(context), READ)', control)
        self.assertIn('info.applicationInfo.uid != Binder.getCallingUid()', control)
        self.assertIn('Phone.accepts(getCallingPackage(), method, digest, extras.getString("key"))', control)
        self.assertIn('MessageDigest.isEqual(', source('state/Phone'))
        self.assertLess(control.index('VpnService.prepare(context) == null'), control.index('context.startForegroundService('))
        self.assertIn('!TunnelService.protectsSession(context)', control)
        self.assertIn('STOP.equals(action) && protectsSession(this)', source('TunnelService'))
        self.assertIn('!TunnelService.health.good()', control)
        self.assertIn('STOP.equals(action) && !health.good()', source('TunnelService'))
        self.assertNotIn('putExtra("key"', control)
        self.assertNotIn('app.copy(', source('screens/settings/PhoneScreen'))

    def test_sharing_survives_screen_off_and_waits_for_a_real_carrier(self):
        service = source('TunnelService')
        dark = service.split('Intent.ACTION_SCREEN_OFF.equals(action)', 1)[1].split('Intent.ACTION_SCREEN_ON', 1)[0]
        self.assertIn('sharingAwake = sharing()', dark)
        self.assertIn('connection.session.screen(sharingAwake)', dark)
        self.assertIn('scheduleBeside()', dark)
        self.assertNotIn('removeCallbacks(besideTick)', dark)
        self.assertIn('live == Connection.this && sharingHotspot == null', service)
        self.assertIn('beside.hotspotChanged(address)', service)
        self.assertIn('if (!beside.hasPendingResume() || !canShare()', service)
        self.assertIn('!sharing() || checkingBeside', service)
        self.assertIn('snap.waiting', source('screens/ShareVpnScreen'))
        self.assertIn('if (generation == sharingGeneration)', service)
        self.assertIn('instance != this || worker.isShutdown() || revoked || !sharing()', service)
        self.assertIn('beside.startTimedOut(', service)
        self.assertIn('beside.hotspotChanged(null)', service)
        self.assertIn('TunnelService.sharing()', source('screens/settings/RotateScreen'))
        self.assertIn('if (TunnelService.sharing()) return false;', source('update/AutoUpdate'))
        watch = source('AutoNetWatch')
        self.assertIn('if (TunnelService.sharing()) return;', watch.split('case DISCONNECT_AUTO:', 1)[1])
        self.assertIn('if (TunnelService.sharing()) return false;', watch.split('boolean stillAtHome(', 1)[1])
        core = (PHONE / 'engine/beside.go').read_text(encoding='utf-8')
        self.assertIn('h.listenerLost(ln)', core)
        self.assertIn('current := h.listener == ln', core)
        self.assertIn('h.closeListener("listener_lost")', core)

    def test_phone_words_in_both_languages(self):
        def words(suffix):
            rows = ET.parse(PHONE / f'res/values{suffix}/phone.xml').getroot().findall('string')
            result = {}
            for row in rows:
                name = row.get('name')
                self.assertNotIn(name, result)
                self.assertNotIn('—', row.text)
                self.assertTrue(row.text.strip())
                result[name] = sorted(re.findall(r'%\d+\$s', row.text))
            return result
        self.assertEqual(words(''), words('-ru'))
        self.assertIn('state.PhoneOptionsTest', (PHONE / 'build.sh').read_text(encoding='utf-8'))

    def test_tasker_rejected_foreground_start_cancels_cleanly(self):
        service = source('TunnelService')
        block = service.split('intent.getBooleanExtra("tasker", false)', 1)[1].split('if (STOP.equals(action))', 1)[0]
        self.assertIn('AGAIN.equals(action)', block)
        self.assertIn('stopCancelledStart()', block)
        self.assertLess(block.index('stopCancelledStart()'), block.index('stopSelf(startId)'))

    def test_block_road_ignores_uninstalled_excluded_apps(self):
        service = source('TunnelService')
        block = service.split('private void blockRoad()', 1)[1].split('private void freeze()', 1)[0]
        self.assertEqual(len(re.findall(r'try\s*\{\s*builder\.addDisallowedApplication\(name\);\s*\}\s*catch', block)), 2)

    def test_beside_clears_guests_on_listener_or_port_loss_and_checks_udp_link(self):
        beside = source('session/Beside')
        lost = beside.split('if ("listener_lost".equals(code)', 1)[1].split('if (EVENT_ASK.equals(kind))', 1)[0]
        self.assertIn('hotspotChanged(null)', lost)
        err = beside.split('if (CODE_PORT_UNAVAILABLE.equals(code) || CODE_NO_CARRIER.equals(code))', 1)[1].split('phase = Phase.OFF;', 1)[0]
        self.assertIn('CODE_PORT_UNAVAILABLE', err)
        self.assertIn('hotspotChanged(null)', err)
        udp = (PHONE / 'engine/beside_udp.go').read_text(encoding='utf-8')
        allow = udp.split('func (h *besideHub) allowUDPTarget(', 1)[1].split('if _, ok := a.targets[targetKey]', 1)[0]
        self.assertIn('h.onLinkLocked()', allow)
        serve = udp.split('func (h *besideHub) serveSocks5UDP(', 1)[1].split('defer assoc.close()', 1)[0]
        self.assertGreaterEqual(serve.count('h.onLinkLocked()'), 2)

    def test_network_memory_skips_service_and_pair_preferences(self):
        where = source('search/Where')
        pref = where.split('static String preferred(Context context, OpenNodes nodes, boolean hide, String fallback)', 1)[1].split('private static synchronized void change(', 1)[0]
        self.assertIn('nodes.service != null', pref)
        self.assertIn('Pairs.chosen(nodes)', pref)
