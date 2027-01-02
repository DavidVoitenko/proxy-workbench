# SPDX-License-Identifier: GPL-3.0-only
"""A shared site, countries that are left out, the previous server, what happened, and traffic by days."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
SRC = PHONE / 'src'


def read(name):
    return (SRC / name).read_text(encoding='utf-8')


def part(text, start, end='\n    }\n'):
    """One method, from its first line to its last bracket."""
    at = text.index(start)
    return text[at:text.index(end, at)]


def texts(folder):
    return {row.get('name'): row.text for row in ET.parse(PHONE / 'res' / folder / 'daily.xml').getroot().findall('string')}


class Words(unittest.TestCase):
    def test_both_languages_have_the_same_clean_texts(self):
        english, russian = texts('values'), texts('values-ru')
        self.assertEqual(set(english), set(russian))
        for table in (english, russian):
            for name, text in table.items():
                with self.subTest(name=name):
                    self.assertEqual(text, text.strip())
                    self.assertNotRegex(text, r'(?i)\bkeys?\b|не проверено|not tested|!|  ')
                    self.assertEqual(sorted(re.findall(r'%\d\$s', text)), sorted(re.findall(r'%\d\$s', english[name])))

    def test_latin_letters_at_the_beginning_turn_no_line_around(self):
        # Lang.t() takes care of a whole text. These two are put together afterwards, and stood from left to right in Arabic.
        self.assertIn('ui.rtl() ? "\\n\\u200F" : "\\n"', read('screens/TrafficScreen.java'))
        self.assertIn('(ui.rtl() ? "\\u200F" + Lang.quoted(time) : time)', read('screens/EventsScreen.java'))

    def test_each_text_is_shown_somewhere(self):
        code = '\n'.join(path.read_text(encoding='utf-8') for path in SRC.rglob('*.java'))
        for name in texts('values'):
            shown = f'"{name}"' in code or name.startswith(('trouble_', 'help_')) and name.partition('_')[2].upper() in code
            self.assertTrue(shown, name)


class SharedSite(unittest.TestCase):
    def test_nothing_begins_without_a_tap_and_only_the_name_goes_on(self):
        window = read('MainActivity.java')
        self.assertIn('else take(text, false, Intent.ACTION_SEND.equals(intent.getAction()));', window)
        self.assertIn('if (shared && (kind == Incoming.SUBSCRIPTION || kind == Incoming.PAGE || kind == Incoming.UNKNOWN))', window)
        screen = read('screens/SharedSiteScreen.java')
        self.assertIn('@Override public String saved() { return null; }', screen)
        for call in ('new WhyScreen(site)', 'WhyScreen.seek(app, site)', 'new LoadScreen(list, true)'):
            self.assertRegex(screen, r'\(\) -> [^;]*' + re.escape(call))
        # The whole address is there for one thing only: a list of servers.
        self.assertEqual(len(re.findall(r'\blist\b(?=[,)])', part(screen, 'public void build()'))), 1)

    def test_the_lock_of_the_app_comes_first(self):
        window = read('MainActivity.java')
        self.assertIn('if (appLock.locked()) appLock.deferIfLocked(getIntent());', window)
        self.assertIn('appLock.deferIfLocked(intent);', part(window, 'protected void onNewIntent(Intent intent)'))

    def test_a_site_can_be_looked_for_beside_a_connection(self):
        self.assertIn('if (site == null && !app.idle() || app.starting())', read('screens/FirstScreen.java'))

    def test_spared_only_applies_without_own_servers_and_seek_uses_cover(self):
        why = read('screens/WhyScreen.java')
        spared = part(why, 'static boolean spared(MainActivity app, String host) {')
        self.assertIn('if (!Model.others(app) || Model.ownServers(app) > 0) return false;', spared)
        seek = part(why, 'static void seek(MainActivity app, String host) {')
        self.assertIn('state.cover(host)', seek)


class Countries(unittest.TestCase):
    def setUp(self):
        self.run_ = read('search/AutoRun.java')

    def test_every_kind_of_search_leaves_them_out(self):
        there = part(self.run_, 'private OpenNodes there(OpenNodes list) {')
        self.assertIn('Away.without(Known.welcome(context, list), away(),', there)
        for search in ('private void pairs(OpenNodes some,', 'private void sealedPairs(OpenNodes some,'):
            self.assertEqual(part(self.run_, search).count('closed(away, node)'), 2, search)
        self.assertIn('Away.pairs(report.couples, away)', self.run_)
        self.assertIn('if (wanted != null || !away.isEmpty()) run.places();', self.run_)
        self.assertIn('AwayStore.left(context, found)', read('search/ReserveKeeper.java'))
        self.assertIn('AwayStore.refused(context, open)', read('session/CoreSession.java'))

    def test_a_connection_that_is_left_by_itself_never_shows_the_address(self):
        hide = part(self.run_, '@Override public boolean hide() {')
        self.assertLess(hide.index('if (leaving || returning != null) return true;'), hide.index('if (asks()) return true;'))
        self.assertRegex(self.run_, r'public boolean tor\(\) \{ return [^}]*&& !leaving; \}')

    def test_without_such_a_choice_nothing_is_asked(self):
        store = read('search/AwayStore.java')
        self.assertIn('if (away.isEmpty() || state.mode != OpenNodes.Mode.AUTO) return Collections.emptySet();', store)
        self.assertIn('return away.isEmpty() || list.nodes.isEmpty() ? list :', read('search/Away.java'))

    def test_the_look_at_the_connection_is_not_taken_away_again(self):
        # refresh() removes the next look while a connection works. An emulator stayed in a country that was left out because of it.
        for name in ('public static void awayChanged(MainActivity app) {', 'public static void leaveAgain(MainActivity app) {'):
            method = part(self.run_, name)
            self.assertLess(method.index('RUN.refresh();'), method.index(' changed(app);'), name)

    def test_a_change_of_countries_is_no_answer_about_the_servers_of_strangers(self):
        method = part(self.run_, 'public static void awayChanged(MainActivity app) {')
        self.assertLess(method.index('boolean asked = asked(app);'), method.index('RUN.begin('))
        self.assertLess(method.index('RUN.begin('), method.index('if (!asked) prefs(app).edit().remove("strangers").apply();'))

    def test_the_connection_from_before_comes_back_with_its_own_server(self):
        # The free choice among several servers would begin again without the one that is left out since then, and take any other.
        back = part(self.run_, '@Override public Way back() {')
        self.assertLess(back.index('origin = itself(origin);'), back.index('app.save(origin)'))
        self.assertIn('if (choosing ||', part(self.run_, 'private void leaveAway() {'))

    def test_a_first_server_of_two_says_nothing_about_one_server(self):
        # Chosen for two servers in a row once, that country was allowed again for every connection, while its page said it was left out.
        self.assertIn('return Shield.doubled(context) ? Away.chosen(all, Shield.first(context)) : all;', part(self.run_, 'private Set<String> away() {'))

    def test_the_notice_about_such_a_country_goes_when_it_is_no_longer_true(self):
        service = read('TunnelService.java')
        self.assertIn('visible(context, AWAY, "daily_away_kept", "trouble_avoided")', service)
        self.assertNotRegex(service, r'int AWAY = [1-36];')     # hidden() takes the third one away after every good message
        self.assertEqual(part(service, 'private static void visible(Context context, int id,').count('manager.notify(id,'), 1)
        for method in ('public static void awayChanged(MainActivity app) {', 'private void taken(OpenNodes next) {', '@Override public void stop() {',
                       '@Override public void onActivityStarted(Activity activity) {'):
            self.assertIn('awayTold(null);', part(self.run_, method), method)
        self.assertIn('if (unmet != Trouble.Reason.AVOIDED) awayTold(null);', part(self.run_, 'private void update() {'))

    def test_they_move_to_another_phone(self):
        store = read('state/MoveStore.java')
        self.assertIn('AwayStore.of(app)', store)
        self.assertIn('AwayStore.moved(app,', store)

    def test_cache_pair_first_hop_and_screen_exit(self):
        store = read('search/AwayStore.java')
        self.assertIn('private static final class Cache', store)
        self.assertNotIn('volatile String read;', store)
        self.assertNotIn('volatile Set<String> cached', store)
        leave = part(self.run_, 'private void leaveAway() {')
        self.assertIn('Shield.activePlaces()', leave)
        self.assertIn('Away.seen(away, route, place)', leave)
        leads = part(self.run_, 'private static boolean leadsAway(Context context, OpenNodes state) {')
        self.assertIn('Shield.pairPlaces(node)', leads)
        self.assertIn('Away.seen(', leads)
        chosen = part(self.run_, 'public static void chosen() {')
        self.assertIn('changed();', chosen)
        screen = read('screens/AwayScreen.java')
        self.assertIn('AwayStore.version(app)', screen)
        self.assertNotIn('private boolean changed;', screen)
        shield = read('search/Shield.java')
        self.assertIn('Pairs.codes(', part(shield, 'static String[] activePlaces() {'))
        self.assertIn('Pairs.codes(', part(shield, 'static String[] pairPlaces(OpenNodes.Node node) {'))
        first = part(shield, 'public static void first(MainActivity app, String code) {')
        self.assertIn('AwayStore.ask(', first)
        version = part(shield, 'public static String version(Context context) {')
        self.assertIn('first(context)', version)


class PreviousServer(unittest.TestCase):
    def test_it_is_offered_only_where_it_fits(self):
        run = read('search/AutoRun.java')
        fits = part(run, 'private boolean fits(Context context, Previous last) {')
        for rule in ('deleted since then', '!Shield.doubled(context)', 'AwayStore.closed(', 'Safety.bad(', 'strangers(context)', 'Known.welcome(', 'Safety.checkedOnly('):
            self.assertIn(rule, fits)
        self.assertIn('last = pressed && former != null && returning == null ?', run)     # never after a change by itself

    def test_its_arrow_turns_with_the_language(self):
        self.assertIn('icon.setAutoMirrored(iconName.equals("back"));', read('screens/HomeScreen.java'))

    def test_the_notification_asks_for_the_lock_of_the_phone(self):
        service = read('TunnelService.java')
        self.assertIn('if (!quiet && AutoRun.previousLeft(this) > 0) builder.addAction(action(this, "daily_back", BACK));', service)
        self.assertNotIn('BACK.equals(name)', part(service, 'private static Notification.Action action('))


class WhatHappened(unittest.TestCase):
    def test_there_is_no_place_for_a_name_or_an_address(self):
        event = part(read('state/Events.java'), 'public static final class Event {', '\n    }\n\n')
        self.assertEqual(re.findall(r'public final (\w+) (\w+);', event), [('long', 'at'), ('What', 'what'), ('Why', 'why'), ('String', 'country')])
        self.assertIn('Flag.country(country) ? country : null', event)

    def test_it_is_written_only_after_a_yes_and_goes_with_everything_else(self):
        store = read('state/EventsStore.java')
        self.assertIn('getBoolean(KEEP, false)', store)
        self.assertIn('if (keeps(context)) memory(context).edit()', store)
        quiet = read('DiscreetStore.java')
        self.assertIn('if (target.disguised()) EventsStore.forget(context);', quiet)
        self.assertRegex(quiet, r'KNOWN_PREFS = \{[^}]*"events"')

    def test_nothing_is_remembered_over_a_disguise(self):
        # Its end is not seen, so a list that only lost its lines took the next connection for a change of the server.
        self.assertIn('events = null;', part(read('state/EventsStore.java'), 'public static void forget(Context context) {'))

    def test_back_sets_cause_only_when_origin_was_restored(self):
        back = part(read('search/AutoRun.java'), '@Override public Way back() {')
        self.assertIn('boolean switched = !saved.state.save().equals(origin.save());', back)
        self.assertIn('cause = switched ? Events.Why.BACK : Events.Why.SILENT;', back)


class TrafficByDays(unittest.TestCase):
    def test_nothing_wakes_the_phone_for_it_and_nothing_is_switched_off(self):
        store = read('session/UsageStore.java') + read('session/Usage.java')
        for word in ('AlarmManager', 'JobScheduler', 'postDelayed', 'WakeLock', 'stopService', 'disconnect('):
            self.assertNotIn(word, store)
        self.assertIn('getLong(LIMIT, 0)', store)      # no limit until the person sets one

    def test_the_page_says_when_no_notice_would_come(self):
        self.assertIn('if (UsageStore.silent(app)) p.row(', part(read('screens/TrafficScreen.java'), 'private void limit(Parts p) {'))
        self.assertIn('areNotificationsEnabled()', read('session/UsageStore.java'))

    def test_the_network_before_gets_what_went_through_it(self):
        service = read('TunnelService.java')
        look = service.index('UsageStore.look(TunnelService.this, false); // what has gone through')
        self.assertLess(look, service.index('selectDefault();', look))

    def test_limit_parsing_and_silent_erase(self):
        self.assertIn('Usage.parseLimit(', read('screens/TrafficScreen.java'))
        erase = part(read('session/UsageStore.java'), 'public static void erase(Context context) {')
        self.assertNotIn('look(', erase)
        self.assertNotIn('tell(', erase)
        self.assertIn('cancel(NOTICE)', erase)


class Guides(unittest.TestCase):
    def test_both_guides_explain_all_of_it(self):
        for name, words in (('phone-android.md', texts('values')), ('phone-android.ru.md', texts('values-ru'))):
            guide = (ROOT / 'docs/start' / name).read_text(encoding='utf-8')
            for anchor in ('share-a-site', 'leave-countries-out', 'what-happened', 'traffic'):
                self.assertIn(f'<a id="{anchor}"></a>', guide)
                self.assertIn(f'(#{anchor})', guide)
            for button in ('daily_share_why', 'daily_share_find', 'daily_share_list', 'daily_away_title', 'daily_back', 'daily_ev_title', 'daily_ev_keep',
                           'daily_erase', 'daily_use_title', 'daily_use_own', 'help_countries'):
                self.assertIn(f'**{words[button]}**', guide, button)


if __name__ == '__main__':
    unittest.main()
