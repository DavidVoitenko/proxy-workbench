# SPDX-License-Identifier: GPL-3.0-only
"""What the phone may do, what may open it, and its texts beside those of the desktop."""
from functools import cache
from pathlib import Path
from runpy import run_path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'
UI = ROOT / 'proxy_workbench/ui'


def texts(language):
    language = 'in' if language == 'id' else language
    folder = 'values' if language == 'en' else 'values-' + language
    rows = [row for path in sorted((PHONE / 'res' / folder).glob('*.xml')) for row in ET.parse(path).getroot().findall('string')]
    return {row.get('name'): row.text.replace("\\'", "'").replace('\\"', '"') for row in rows}


@cache
def catalogs():
    return run_path(str(ROOT / 'packaging/locale_coverage.py'))['catalogs'](UI, include_partial=True)


def desktop(language):
    """Read plain and compressed dictionaries without executing JavaScript or using fallbacks."""
    prefix = 'workspace.unblock.'
    return {key.removeprefix(prefix): text for key, text in catalogs()[language][0].items() if key.startswith(prefix)}


class Manifest(unittest.TestCase):
    def setUp(self):
        self.root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        self.app = self.root.find('application')

    def test_permissions_are_the_reviewed_ones(self):
        # A new permission needs a reason in the manifest and in docs/phone/personal-vpn-android.md.
        self.assertEqual({row.get(NS + 'name').rsplit('.', 1)[1] for row in self.root.findall('uses-permission')},
                         {'INTERNET', 'ACCESS_NETWORK_STATE', 'FOREGROUND_SERVICE', 'FOREGROUND_SERVICE_SYSTEM_EXEMPTED',
                          'POST_NOTIFICATIONS', 'CAMERA', 'USE_BIOMETRIC', 'REQUEST_INSTALL_PACKAGES', 'RECEIVE_BOOT_COMPLETED',
                          'UPDATE_PACKAGES_WITHOUT_USER_ACTION'})
        for feature in self.root.findall('uses-feature'):
            self.assertEqual(feature.get(NS + 'required'), 'false', 'A phone without a camera must be able to install the app')

    def test_only_the_window_is_open_to_other_apps(self):
        exported = [row.get(NS + 'name') for row in self.app if row.get(NS + 'exported') == 'true']
        # Android itself binds the button of the quick settings, and nobody else may.
        self.assertEqual(exported, [
            '.MainActivity', '.DiscreetDefault', '.DiscreetCalc', '.DiscreetNotes',
            '.DiscreetWeather', '.DiscreetClock', '.QuickTile',
        ])
        for alias in self.app.findall('activity-alias'):
            self.assertEqual(alias.get(NS + 'targetActivity'), 'org.proxyworkbench.vpn.MainActivity')
        tile = next(row for row in self.app.findall('service') if row.get(NS + 'name') == '.QuickTile')
        self.assertEqual(tile.get(NS + 'permission'), 'android.permission.BIND_QUICK_SETTINGS_TILE')
        self.assertEqual([row.get(NS + 'name') for row in tile.iter('action')], ['android.service.quicksettings.action.QS_TILE'])
        self.assertEqual(self.app.get(NS + 'allowBackup'), 'false')
        # Only for the sign-in page of a cafe. No other class opens an address with Android or Java.
        self.assertEqual(self.app.get(NS + 'usesCleartextTraffic'), 'true')
        # A later Android reads only the file. It opens nothing else: no certificates of the person, no exceptions for a site.
        self.assertEqual(self.app.get(NS + 'networkSecurityConfig'), '@xml/network')
        network = ET.parse(PHONE / 'res/xml/network.xml').getroot()
        self.assertEqual([(row.tag, row.attrib, len(row)) for row in network], [('base-config', {'cleartextTrafficPermitted': 'true'}, 0)])
        used = {path.name for path in (PHONE / 'src').rglob('*.java')
                if re.search(r'WebView|URLConnection|openStream\(|DownloadManager|MediaPlayer|\.http\.', path.read_text(encoding='utf-8'))}
        self.assertEqual(used, {'SignInScreen.java'})
        settings = {item.get(NS + 'name'): item.get(NS + 'value') for item in self.app.findall('meta-data')}
        self.assertEqual(settings.get('android.webkit.WebView.MetricsOptOut'), 'true')
        self.assertEqual(settings.get('android.webkit.WebView.EnableSafeBrowsing'), 'false')

    def test_the_first_window_is_dark_on_every_phone(self):
        # Android draws it from the manifest before any code runs, so a style for the night would be white by day.
        self.assertEqual(self.app.get(NS + 'theme'), '@style/App')
        self.assertFalse((PHONE / 'res/values-night').exists())
        theme = (PHONE / 'res/values/theme.xml').read_text(encoding='utf-8')
        dark = theme[theme.index('name="App"'):theme.index('name="Light"')]
        self.assertIn('parent="@android:style/Theme.Material.NoActionBar"', dark)
        self.assertEqual(dark.count('@color/night'), 1)      # the window. The bars show what is below them
        self.assertEqual(theme.count('@android:color/transparent'), 4)
        self.assertNotIn('@color/paper', dark)
        self.assertIn('<color name="night">#080c12</color>', theme)
        source = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        self.assertLess(source.index('Theme.apply(this)'), source.index('super.onCreate(state)'))
        self.assertIn('getString("theme", "dark")', (PHONE / 'src/ui/Theme.java').read_text(encoding='utf-8'))

    def test_the_button_of_the_quick_settings_asks_before_it_touches_another_vpn(self):
        source = (PHONE / 'src/QuickTile.java').read_text(encoding='utf-8')
        self.assertRegex(source, r'!face\.on && !"vpn"\.equals\(Look\.link\(this\)\) && VpnService\.prepare\(this\) == null')
        self.assertEqual(source.count('VpnService.prepare('), 1)
        # A finder of a locked phone may hide its owner, and not expose him.
        self.assertIn('if (isLocked()) unlockAndRun(this::stop);', source)
        # Not an "active" tile: Android would show the last state of a process that it has ended, also after a restart.
        self.assertNotIn('ACTIVE_TILE', (PHONE / 'AndroidManifest.xml').read_text(encoding='utf-8'))

    def test_links_and_files_that_open_the_app(self):
        filters = self.app.find('activity').findall('intent-filter')
        schemes, browsable = set(), set()
        for item in filters:
            found = {row.get(NS + 'scheme') for row in item.findall('data')} - {None}
            schemes |= found
            if any(row.get(NS + 'name', '').endswith('.BROWSABLE') for row in item.findall('category')):
                browsable |= found
        self.assertEqual(browsable, {'pwb-entry', 'vless', 'vmess', 'trojan', 'ss', 'hysteria2', 'hy2', 'tuic', 'anytls', 'tt'})
        self.assertEqual(schemes - browsable, {'content'})     # no file:// and no https:// address
        rows = [{row.get(NS + 'mimeType') or row.get(NS + 'pathPattern') for row in item.findall('data')} for item in filters]
        self.assertTrue(any('application/x-openvpn-profile' in row for row in rows) and any('.*\\\\.ovpn' in row for row in rows))

    def test_the_window_stays_out_of_screenshots(self):
        source = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        self.assertRegex(source, r'getWindow\(\)\.addFlags\(WindowManager\.LayoutParams\.FLAG_SECURE\)')
        for path in (PHONE / 'src').rglob('*.java'):
            code = path.read_text(encoding='utf-8')
            self.assertNotRegex(code, r'clearFlags\([^)]*FLAG_SECURE', path.name)
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', path.name + ' writes to the log')

    def test_a_page_comes_back_after_android_stopped_the_app(self):
        # A page with somebody's keys must not, and every other one has to be in the list that restores them.
        restored = set(re.findall(r'case "(\w+)": return new \1\(', (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')))
        # The help has many answers, and the name says which one was open.
        restored |= set(re.findall(r'default: return (\w+)\.restored\(name\);', (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')))
        for path in (PHONE / 'src').rglob('*Screen.java'):
            code = path.read_text(encoding='utf-8')
            if path.stem in ('Screen', 'HomeScreen') or 'String saved() { return null; }' in code:
                self.assertNotIn(path.stem, restored)
            else:
                self.assertIn(path.stem, restored, path.name)

    def test_a_button_that_needs_a_field_never_stays_silent(self):
        # With an empty field a button that only returns looks broken.
        for path in (PHONE / 'src').rglob('*Screen.java'):
            code = path.read_text(encoding='utf-8')
            for check in re.findall(r'if \([^\n]*(?:isEmpty\(\)|length\(\) == 0|length == 0)\) (?:\w+\.requestFocus\(\)|return);', code):
                self.assertNotRegex(check, r'(?:text\.trim|typed|password)', f'{path.name}: {check}')

    def test_opening_a_page_never_takes_the_place_of_another_vpn(self):
        # VpnService.prepare() stops the VPN of another app that runs now.
        calls = {path.name for path in (PHONE / 'src').rglob('*.java') if re.search(r'\bprepare\(this\)', path.read_text(encoding='utf-8'))}
        self.assertEqual(calls, {'MainActivity.java', 'TunnelService.java', 'QuickTile.java'})
        source = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        self.assertEqual(source.count('VpnService.prepare(this)'), 1)
        self.assertGreater(source.index('VpnService.prepare(this)'), source.index('void start(VpnRequest request)'))


    def test_a_file_of_another_app_is_not_contacted_without_a_tap(self):
        # take(text, true) downloads a subscription at once. Only what the person has pasted or typed here may do that.
        source = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        opening = source[source.index('void openFile(Uri uri)'):source.index('private Object read(Uri uri)')]
        self.assertIn('take(', opening)
        self.assertNotIn(', true)', opening)

    def test_the_clipboard_never_blocks_the_window(self):
        # coerceToText() reads a copied file on the calling thread, and its owner may never answer.
        for path in (PHONE / 'src').rglob('*.java'):
            self.assertNotIn('coerceToText', path.read_text(encoding='utf-8'), path.name)

    def test_an_interrupted_check_is_not_an_answer_about_sites(self):
        source = (PHONE / 'src/screens/TestScreen.java').read_text(encoding='utf-8')
        self.assertRegex(source, r'result == Pool\.Check\.ERROR \|\| !same')
        self.assertLess(source.index('Pool.Check.ERROR'), source.index('sites = latest[0]'))

    def test_a_session_that_ended_is_no_success(self):
        source = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        self.assertRegex(source, r'if \(!TunnelService\.update\(store\.state\)\) \{[^}]*return false;')

    def test_a_failure_always_leaves_a_way_to_switch_the_vpn_off(self):
        # The VPN stays on and closes everything while no server hides the address. The big button is not on that page.
        source = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        page = source[source.index('private void trouble()'):]
        self.assertIn('if (now.on) ui.button(foot,t("home_turn_off"),Ui.SECONDARY,app::disconnect);', page)
        self.assertLess(page.index('bright.text()'), page.index('home_turn_off'))
        self.assertIn('+ now.on + ":" + shut() + ":"', source)     # part of what makes the page draw itself again
        # The reason is said only where it is true: ordinary sites may go past the VPN, or there is no network at all.
        self.assertRegex(source, r'now\.on && !TunnelService\.health\.ordinary && now\.reason != Trouble\.Reason\.NO_NETWORK && now\.reason != Trouble\.Reason\.NO_INTERNET')

    def test_what_matters_is_in_sight_on_a_low_screen(self):
        # A phone of 720 x 1520 leaves the app 660 dp. The warning about a stranger's server and the first button lay below its edge.
        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        page = home[home.index('private void connected('):home.index('private void services(')]
        order = [page.index(part) for part in ('country(', '.risk(foot,', 'exit(code);', 'graphs();')]
        self.assertEqual(order, sorted(order))
        self.assertIn('Parts.fit(page,picture,', (PHONE / 'src/screens/WelcomeScreen.java').read_text(encoding='utf-8'))

    def test_the_big_button_of_a_failure_is_the_thing_that_helps(self):
        # "Try again" stood there also for another VPN, damaged servers and no network, and the real help lay behind "Other ways".
        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        page = home[home.index('private void trouble()'):]
        self.assertIn('Trouble.bright(now.reason, now.help)', page)
        self.assertLess(page.index('for (Trouble.Help answer : answers)'), page.index('ui_other_ways'))
        # Android gave no window, or the person said no: the page says which of the two.
        model = (PHONE / 'src/state/Model.java').read_text(encoding='utf-8')
        self.assertIn('reason == Trouble.Reason.NOT_ALLOWED && !app.failure.isEmpty()) return app.failure;', model)

    def test_the_question_of_android_is_announced_where_everybody_sees_it(self):
        # It stood only in a tooltip and in the words for TalkBack.
        source = (PHONE / 'src/screens/FirstScreen.java').read_text(encoding='utf-8')
        self.assertIn('if (permission != null) ui.note(page,permission)', source)

    def test_an_empty_list_of_countries_says_why_and_its_button_does_what_it_says(self):
        source = (PHONE / 'src/screens/CountriesScreen.java').read_text(encoding='utf-8')
        self.assertIn('alone ? t("countries_alone") : Face.word("empty")', source)
        self.assertIn('alone ? t("add_key") : Face.word("discover")', source)
        self.assertIn('line.setHorizontalFadingEdgeEnabled(true);', source)

    def test_another_server_and_a_pause_come_before_the_traffic(self):
        home = (PHONE / 'src/screens/HomeScreen.java').read_text(encoding='utf-8')
        page = home[home.index('private void connected('):home.index('private void services(')]
        self.assertLess(page.index('quickActions();'), page.index('graphs();'))

    def test_ai_asks_first_which_services(self):
        source = (PHONE / 'src/screens/TaskScreen.java').read_text(encoding='utf-8')
        choose = source[source.index('private void choose('):]
        self.assertLess(choose.index('app.open(new ServicesScreen());'), choose.index('AutoRun.forTask(app, kind);'))

    def test_every_channel_hides_on_the_lock_screen_in_the_discreet_mode(self):
        for path in sorted((PHONE / 'src').rglob('*.java')):
            source = path.read_text(encoding='utf-8')
            self.assertEqual(source.count('new NotificationChannel('), source.count('channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET)'), path.name)

    def test_a_missing_consent_an_app_and_a_file_have_their_own_words(self):
        trouble = (PHONE / 'src/state/Trouble.java').read_text(encoding='utf-8')
        self.assertIn('case "consent_required": return Reason.CONSENT;', trouble)
        for name in ('GamesScreen', 'settings/AppsScreen'):
            source = (PHONE / f'src/screens/{name}.java').read_text(encoding='utf-8')
            self.assertIn('t("apps_cannot")', source)
            self.assertNotIn('t("error_generic")', source)
        self.assertNotIn('t("shows_address"), t("apps_only")', (PHONE / 'src/screens/GamesScreen.java').read_text(encoding='utf-8'))    # it asked "Check anyway?"
        for language in ('values', 'values-ru'):
            task = (PHONE / f'res/{language}/task.xml').read_text(encoding='utf-8')
            self.assertNotIn('UDP', task)

    def test_every_picture_that_the_code_names_is_there(self):
        # They are found by name while the app runs, and a name without a file ends the app on that page.
        drawable = {path.stem for path in (PHONE / 'res').glob('drawable*/*')}
        calls = {'ic_': r'\bui\.(?:image|icon)\("(\w+)"', 'line_': r'(?:\bui\.line\("|\bp\.(?:row|tile|emblem|hint|square|image|line)\([^"();]*?"|p\.new Field\(\w+, "|\bFace\.action\(ui,[^;]*?, *")(\w+)"',
                 'art_': r'(?:\bp\.art\(\w+, "|Parts\.picture\(ui, *"|\bp\.result\(\w+, ")(\w+)"', 'site_': r'\bp\.brand\("(\w+)"'}
        seen = 0
        for path in sorted((PHONE / 'src').rglob('*.java'), key=lambda path: path.name):
            source = path.read_text(encoding='utf-8')
            for prefix, pattern in calls.items():
                for name in re.findall(pattern, source):
                    seen += 1
                    self.assertIn(prefix + name, drawable, path.name)
        self.assertGreater(seen, 60)

    def test_the_page_of_the_check_never_ends_a_connection(self):
        # HomeScreen.press() switches off what runs. This page had that button also over a connection without a server and
        # over a search, under the word "Connect".
        page = (PHONE / 'src/screens/ConnectionScreen.java').read_text(encoding='utf-8')
        self.assertEqual(page.count('HomeScreen.press('), 1)
        self.assertIn('if (rests) HomeScreen.press(app);', page)
        self.assertIn('boolean resting() { return app.idle() && !AutoRun.view().running(); }', page)
        check = (PHONE / 'src/check/Checkup.java').read_text(encoding='utf-8')
        self.assertIn('return TunnelService.openSession() && TunnelService.health.good();', check)    # also without a server
        # The title of a server is a claim, and Moment falls back to it. Beside a result stands only what was seen.
        self.assertNotIn('Model.now(', check)

    def test_nothing_moves_a_view_for_ever(self):
        # A View that changes its place, its size or its alpha sends an event for TalkBack with every frame. What never ends may only draw.
        endless = 0
        for path in (PHONE / 'src').rglob('*.java'):
            source = path.read_text(encoding='utf-8')
            for name in re.findall(r'(\w+)\.setRepeatCount\((?:ValueAnimator\.)?INFINITE\)', source):
                endless += 1
                kinds = re.findall(rf'(?<!\w){name} = (\w+)\.of', source)
                self.assertTrue(kinds and set(kinds) == {'ValueAnimator'}, f'{path.name}: {name}')
        self.assertGreater(endless, 1)

    def test_the_first_question_has_only_answers(self):
        source = (PHONE / 'src/screens/FirstScreen.java').read_text(encoding='utf-8')
        self.assertNotRegex(source, r'RadioButton|setChecked|\.check\(')
        self.assertEqual(source.count('ui.button('), 1)      # inside card(), so there is no third one
        self.assertLess(source.index('t("vpn_permission")'), source.index('card("people"'))

    def test_notifications_have_the_sign_of_the_app(self):
        source = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertNotIn('android.R.drawable', source)
        self.assertEqual(source.count('setSmallIcon(icon('), 5)     # it runs, it has ended, it shows the address, it is closed, and it is closed because of a server
        self.assertEqual(source.count('new Notification.Builder('), 5)
        self.assertIn('.setSmallIcon(TunnelService.icon(context))', (PHONE / 'src/update/AutoUpdate.java').read_text(encoding='utf-8'))
        picture = (PHONE / 'res/drawable/ic_sign.xml').read_text(encoding='utf-8')
        self.assertEqual(set(re.findall(r'(?:fill|stroke)Color="([^"]+)"', picture)), {'#ffffffff'})

    def test_traffic_resets_baseline_on_day_change_and_writes_zero_speed(self):
        traffic = (PHONE / 'src/ui/Traffic.java').read_text(encoding='utf-8')
        # The card only shows the sums. Usage keeps them by days, and UsageTest turns its clock over midnight.
        self.assertIn('UsageStore.look(ui.activity, false);', traffic)
        self.assertIn('UsageStore.today(ui.activity)', traffic)
        self.assertNotIn('TrafficStats', traffic)
        self.assertIn('if (enteredActive)', traffic)
        self.assertIn('Ui.put(downVal, formatSpeed(curDown));', traffic)
        self.assertIn('Ui.put(upVal, formatSpeed(curUp));', traffic)
        self.assertIn('if (view.getText().length() == 0) Ui.put(view, formatSpeed(target));', traffic)


class Texts(unittest.TestCase):
    #: Words that belong to one country: its state services, operators, shops and the names of the country itself.
    ONE_COUNTRY = re.compile(
        r'госуслуг|держпослуг|\bросси|\bрф\b|\bсбер|яндекс|мтс\b|мегафон|билайн|теле2|rustore|вконтакте|russia|russland|rusia|russie|rosj|rusya|\bросі|ロシア|俄罗斯'
        r'|\biran|іран|иран|china\b|китай|türkiye|turkey|ایران|إيران|روسیه|روسيا|چین(?!ل)|الصين|ईरान|रूस|चीन|이란|러시아|중국|\btiongkok\b|trung quốc', re.I)

    def test_no_text_is_about_one_country(self):
        for language in self.languages():
            for name, text in texts(language).items():
                if not name.startswith('region_'):      # answers of a report, shown only after the person has chosen the country
                    self.assertNotRegex(text, self.ONE_COUNTRY, f'{language} {name}')

    def languages(self):
        """Those of the computer, for the words that both must share."""
        return ['en', 'ru'] + sorted(path.stem for path in (UI / 'i18n').glob('*.js') if path.stem != 'keys')

    def test_languages_of_the_desktop_and_twelve_more(self):
        phone = sorted(path.parent.name.partition('-')[2] or 'en' for path in (PHONE / 'res').glob('values*/strings.xml'))
        # Android names the Indonesian resources 'in'. The desktop now ships all twelve former phone-only languages.
        self.assertEqual(len(phone), 24)
        self.assertEqual(phone, sorted('in' if code == 'id' else code for code in self.languages()))
        codes = re.search(r'CODES = Arrays\.asList\(([^)]*)\)', (PHONE / 'src/state/Locales.java').read_text(encoding='utf-8'))[1]
        self.assertEqual(sorted(re.findall(r'"(\w+)"', codes)), phone)

    def test_main_buttons_have_the_words_of_the_desktop(self):
        # A person who reads one guide must find the same words on both screens.
        # Every name here is on a page of the phone, or in a guide of the desktop that leads through these pages.
        same = {'connect': 'connect', 'disconnect': 'disconnect', 'add_key': 'addKey', 'more': 'phone.app.more',
                'own_yours': 'auto.w.own', 'add_file': 'own.openFile',
                'review_add': 'addAndConnect', 'review_works': 'keys.works', 'keys_auto': 'keys.auto', 'routes_hide': 'auto.hideAlways',
                'site_title': 'home.site', 'site_blocked': 'why.here', 'site_visit': 'entry.site',
                'help_retry': 'home.again',
                'step_network': 'step.network', 'step_servers': 'step.servers', 'step_sites': 'step.open', 'give_page': 'handoff.wifi', 'give_stop': 'handoff.stop', 'receive_title': 'receive.title',
                'entry_title': 'entry.helpTitle', 'expert_title': 'ways.g.more', 'public_risk': 'pub.risk', 'password': 'handoff.password'}
        for language in self.languages():
            phone, computer = texts(language), desktop(language)
            for here, there in same.items():
                with self.subTest(language=language, text=here):
                    self.assertEqual(phone[here], computer[there], 'Bring native/android-vpn/res in line with the desktop')

    def test_the_theme_has_the_words_of_the_desktop(self):
        for language in self.languages():
            labels = catalogs()[language][0]
            for here, there in {'theme': 'themeLabel', 'theme_dark': 'themeDark', 'theme_light': 'themeLight'}.items():
                with self.subTest(language=language, text=here):
                    self.assertEqual(texts(language)[here], labels['shell.' + there], f'{language} {here}')

    def test_the_ai_services_have_the_words_of_the_desktop(self):
        for language in self.languages():
            phone, computer = texts(language), desktop(language)
            for here, there in {'ai_title': 'title', 'ai_few': 'few', 'service_works': 'c.works', 'service_country': 'c.country', 'service_refused': 'c.refused',
                                'service_human': 'c.human', 'service_silent': 'c.silent'}.items():
                with self.subTest(language=language, text=here):
                    self.assertEqual(phone[here], computer['ai.' + there], f'{language} {here}')


class ViewsHaveOneParent(unittest.TestCase):
    #: These put the view that they return into the parent that they are given.
    ADD = 'words|hint|note|lead|busy|row|deed|main|second|quiet|danger|code|section|type|label|heading|button|message|column|card|group|answer'

    def twice(self, text):
        """Views that a method puts somewhere a second time. Android throws, and the app closes: this ended "Games and calls"."""
        for found in re.finditer(r'(\w+) = (?:p|ui|parts|this)?\.?(?:%s)\((\w+(?:\.\w+)*),' % self.ADD, text):
            view, parent = found.groups()
            rest = text[found.end():].split('\n    }\n', 1)[0]
            if parent not in ('null', 'app', 'this') and re.search(rf'\baddView\({view}\b', rest) and f'removeView({view})' not in rest:
                yield view

    def test_no_view_is_added_twice(self):
        fault = '    void a() {\n        TextView line = p.words(card, text, 14, 500, color);\n        card.addView(line, Ui.wide(0));\n    }\n'
        self.assertEqual(list(self.twice(fault)), ['line'])
        for path in sorted((Path(__file__).resolve().parents[2] / 'native/android-vpn/src').rglob('*.java')):
            with self.subTest(path.name):
                self.assertEqual(list(self.twice(path.read_text('utf-8'))), [])


if __name__ == '__main__':
    unittest.main()
