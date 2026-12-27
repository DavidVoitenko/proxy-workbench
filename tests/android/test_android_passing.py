# SPDX-License-Identifier: GPL-3.0-only
"""What a VPN breaks on a phone: who may go past it by itself, and that a stronger choice always takes it back.

The rules themselves are tested in native/android-vpn/tests/unit/state/PassingTest.java and in engine/sites_test.go.
"""
import importlib.util
import json
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

from proxy_workbench.vpn import sensitive

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'


def read(name):
    return (PHONE / name).read_text(encoding='utf-8')


def method(source, head):
    """The body of a method, up to the end of its own block."""
    start = source.index(head)
    depth = 0
    for at in range(source.index('{', start), len(source)):
        depth += {'{': 1, '}': -1}.get(source[at], 0)
        if depth == 0:
            return source[start:at + 1]
    raise AssertionError(head)


class Apps(unittest.TestCase):
    def setUp(self):
        self.rules = read('src/state/Passing.java')
        self.service = read('src/TunnelService.java')

    def names(self, name):
        found = re.search(rf'{name} = (?:Collections\.\w+\()+(.*?)\);', self.rules, re.S)
        self.assertIsNotNone(found, name)
        return re.findall(r'"([\w.]+)"', found[1])

    def test_only_the_phone_itself_and_android_auto_are_on_the_list(self):
        self.assertEqual(self.names('CAR'), ['com.google.android.projection.gearhead'])
        calls, messengers = self.names('CALLS'), self.names('MESSENGERS')
        self.assertEqual(len(calls), len(set(calls)))
        self.assertIn('com.google.android.apps.messaging', calls)
        self.assertIn('com.google.android.ims', calls)
        # The services of Google would take the sign-in and the place of every other app along, and these are browsers and messengers.
        for name in ('com.google.android.gms', 'com.google.android.gsf', 'com.android.chrome', 'org.mozilla.firefox', 'com.sec.android.app.sbrowser',
                     'com.android.browser', 'com.google.android.googlequicksearchbox', 'com.android.vending', 'android', *messengers):
            self.assertNotIn(name, calls)

    def test_a_number_that_apps_share_never_leaves_the_vpn_except_the_telephony(self):
        apps = read('src/session/AndroidApps.java')
        self.assertIn('info.sharedUserId != null && !(telephony && app.uid % USER == Process.PHONE_UID)', apps)
        self.assertIn('Installed find(String name) throws Exception { return find(name, false); }', apps)   # what the person chooses

    def test_a_stronger_choice_takes_back_at_once_what_goes_past(self):
        update = method(self.service, 'boolean update(OpenNodes next)')
        self.assertLess(update.index('nodes = next;'), update.index('if (reopened()) return live != null;'))
        self.assertLess(update.index('reopened()'), update.index('renew()'))
        choose = method(read('src/search/Shield.java'), 'public static void choose(')
        self.assertLess(choose.index('putString("level"'), choose.index('TunnelService.settle();'))
        self.assertLess(choose.index('TunnelService.settle();'), choose.index('renew(app);'))

    def test_every_start_asks_the_same_rules(self):
        for name, count in (('src/TunnelService.java', 2), ('src/MainActivity.java', 1)):
            source = read(name)
            self.assertEqual(source.count('VpnRequest.open('), count, name)
            self.assertEqual(len(re.findall(r'SystemClock\.elapsedRealtime\(\)\)\.passing\(', source)), count, name)
        opening = method(self.service, 'private void establish(')
        # Outside the VPN Android would close these apps then.
        self.assertIn('if (isLockdownEnabled()) request.keepInside();', opening)
        self.assertLess(opening.index('request.keepInside()'), opening.index('builder::addDisallowedApplication'))

    def test_blocking_without_a_vpn_is_noticed_during_a_connection(self):
        # Android calls nobody when the person changes that setting. The apps outside would then have no internet at all, or
        # Android Auto would stay inside after the person has turned the setting off for it.
        start = method(read('src/MainActivity.java'), 'protected void onStart()')
        self.assertLess(start.index('TunnelService.settle();'), start.index('refresh();'))
        check = method(self.service, 'void recheck()')
        self.assertLess(check.index('blocked = now;'), check.index('main.post(TunnelService::settle);'))    # one try for every change
        screen = self.service[self.service.index('BroadcastReceiver screenState'):self.service.index('@Override public void onCreate()')]
        self.assertIn('connection.recheck();', screen[screen.index('ACTION_SCREEN_ON'):])
        reconcile = self.service[self.service.index('Runnable reconcile = () -> {'):self.service.index('private void reconsider(boolean checkBeside)')]
        self.assertIn('recheck();', reconcile)
        self.assertIn('recheck();', method(self.service, 'public void status(int index, String... words)'))
        self.assertIn('request.outdated(PassingStore.apps(TunnelService.this, nodes), isLockdownEnabled())', self.service)

    def test_sharing_with_a_television_survives_a_new_interface(self):
        again = method(self.service, 'void restart(VpnRequest next)')
        order = [again.index(part) for part in ('switching = ', 'beside.suspendForSwitch();', 'closeTunnel();', 'establish(next, false);', 'notifyBesideChanged();')]
        self.assertEqual(order, sorted(order))
        self.assertIn('if (connection == null || !connection.switching) resetBeside();', method(self.service, 'private void closeTunnel()'))
        self.assertIn('if (!switching && (beside.snapshot()', method(self.service, 'public void cancelWorker()'))

    def test_an_exception_ends_with_the_choice_that_it_was_made_from(self):
        # The rule is in PassingTest. Here: every place that changes a strong choice asks it.
        for name, head, after in (('src/search/Shield.java', 'public static void choose(', 'putString("level"'),
                                  ('src/search/Shield.java', 'public static void resetToOne(', 'putString("level"'),
                                  ('src/MainActivity.java', 'private boolean write(', 'OpenStore.save(')):
            body = method(read(name), head)
            self.assertLess(body.index(after), body.index('PassingStore.expire('), head)
        for path in (PHONE / 'src').rglob('*.java'):
            if path.name not in ('Shield.java', 'MoveStore.java'):      # nobody else writes the level
                self.assertNotIn('getSharedPreferences("guard"', path.read_text(encoding='utf-8'), path.name)

    def test_the_answers_move_to_another_phone(self):
        # The file and the rules are in PhoneMoveTest. Here: both phones really read and write them.
        store = read('src/state/MoveStore.java')
        self.assertIn('PassingStore.answers(app, state)', method(store, 'public static PhoneMove.Snapshot capture('))
        apply = method(store, 'public static Applied apply(')
        self.assertLess(apply.index('guard.commit();'), apply.index('PassingStore.answers(app, saved.state, merged.passing);'))

    def test_a_new_interface_takes_over_before_the_old_one_closes(self):
        again = method(self.service, 'void restart(VpnRequest next)')
        order = [again.index(part) for part in ('ParcelFileDescriptor before = tun;', 'tun = null;', 'closeTunnel();', 'establish(next, false);',
                                                'finally { TunnelService.close(before); }')]
        self.assertEqual(order, sorted(order))
        # And a VPN without a server for names would send the questions about them to the network.
        self.assertRegex(method(self.service, 'private void establish('), r'\.addDnsServer\(request\.open \? CORE_DNS : account\.dns\)')

    def test_the_main_page_asks_once_and_never_on_a_television(self):
        home = read('src/screens/HomeScreen.java')
        self.assertIn('on && !pool && !Remote.tv(app) ? PassingStore.offered(app, app.state(), now.others)', home)
        self.assertIn('if (now.state != Model.State.CONNECTED || !TunnelService.canShare() || Remote.tv(app)) return null;', home)
        page = method(home, 'private void connected(')
        # What matters on a low screen stays above: these two come after the traffic and the usual buttons.
        self.assertLess(page.index('quickActions();'), page.index('new ShareVpnScreen()'))
        self.assertLess(page.index('new ShareVpnScreen()'), page.index('letPast(offered)'))
        ask = method(home, 'private void letPast(')
        self.assertIn('Passing.Answer.YES', ask)
        self.assertIn('Passing.Answer.NO', ask)

    def test_an_exception_from_a_strong_choice_needs_a_question(self):
        line = read('src/screens/settings/PassingLine.java')
        self.assertLess(line.index('if (!mode.strict())'), line.index('app.confirm(Lang.t("past_ask")'))
        self.assertIn('sites && app.state().hide || !sites && TunnelService.lockdown()', line)


class ListOfApps(unittest.TestCase):
    def test_android_shows_every_app_without_the_permission_for_all_packages(self):
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        self.assertNotIn('android.permission.QUERY_ALL_PACKAGES', {row.get(NS + 'name') for row in root.findall('uses-permission')})
        asked = [([row.get(NS + 'name') for row in item.findall('action')], [row.get(NS + 'name') for row in item.findall('category')])
                 for item in root.find('queries').findall('intent')]
        self.assertEqual(asked, [(['android.intent.action.MAIN'], ['android.intent.category.LAUNCHER']),
                                 (['android.intent.action.MAIN'], ['android.intent.category.LEANBACK_LAUNCHER']), (['*'], [])])

    def test_the_page_reads_all_apps_and_finds_the_hidden_ones_by_name(self):
        page = read('src/screens/settings/AppsScreen.java')
        self.assertIn('manager.getInstalledApplications(0)', page)
        self.assertIn('if (wanted.isEmpty() && !system && row.getValue().system() && !selected().contains(row.getKey())) continue;', page)
        self.assertIn('t("apps_system")', page)
        self.assertIn('t("apps_none_more")', page)


class Languages(unittest.TestCase):
    #: The word "address" in every language, as the old warning about a gap had it.
    ADDRESS = dict(ar='عنوان', az='ünvan', bn='ঠিকানা', de='Adresse', en='address', es='direcci', fa='آدرس', fr='adresse', hi='पता', it='indirizzo',
                   ja='アドレス', kk='мекенжай', ko='주소', my='လိပ်စာ', pl='adres', pt='endereço', ru='адрес', tr='adres', uk='адрес', ur='پتہ',
                   uz='manzil', vi='địa chỉ', zh='地址') | {'in': 'alamat'}

    def test_no_language_says_that_a_reconnection_shows_the_address(self):
        # The new interface takes over from the old one, so the warning would frighten people away from "Reconnect now".
        folders = {path.parent.name.partition('-')[2] or 'en': path for path in (PHONE / 'res').glob('values*/apps.xml')}
        self.assertEqual(set(folders), set(self.ADDRESS))
        for language, path in folders.items():
            rows = {row.get('name'): row.text for row in ET.parse(path).getroot().findall('string')}
            self.assertNotIn(self.ADDRESS[language], rows['apps_gap'], language)
            self.assertIn(self.ADDRESS[language], rows['apps_only_hint'], language)     # so the word above is the right one

    def test_the_lines_name_the_switches_as_their_pages_do(self):
        for folder in (PHONE / 'res').glob('values*'):
            rows = {row.get('name'): row.text for path in folder.glob('*.xml') for row in ET.parse(path).getroot().findall('string')}
            self.assertIn(rows['more'], rows['past_offer_more'], folder.name)
            self.assertIn(rows['routes_hide'], rows['past_sites_hide'], folder.name)


class Sites(unittest.TestCase):
    def test_the_phone_has_the_list_of_the_computer(self):
        spec = importlib.util.spec_from_file_location('direct_sites', PHONE / 'release/direct_sites.py')
        script = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(script)
        document = json.loads(script.text())
        self.assertEqual(document, dict(schema=1, sites=list(sensitive.past_strangers())))
        self.assertLessEqual(len(document['sites']), 1024)      # the limit of openRequest.valid()
        build = read('build.sh')
        self.assertIn('release/direct_sites.py "$out/direct_sites.json"', build)
        self.assertIn('"direct_sites.json"', build[build.index('zipfile.ZipFile(apk, "a"'):])
        self.assertIn('String FILE = "direct_sites.json"', read('src/state/Passing.java'))
        self.assertIn('state.PassingTest', build)

    def test_the_running_core_gets_the_list_and_drops_it_with_always_hide(self):
        self.assertIn('if (!spared.isEmpty()) base.put("Spared", spared);', read('src/session/CoreSession.java'))
        self.assertIn('r.Everything, r.Direct, r.Spared = true, nil, nil', read('engine/hide.go'))

    def test_the_switch_stands_where_the_warning_about_strangers_leads(self):
        for name in ('src/screens/RiskScreen.java', 'src/screens/settings/RoutesScreen.java'):
            self.assertIn('PassingLine.add(this, p, page, Passing.Who.SITES);', read(name), name)


if __name__ == '__main__':
    unittest.main()
