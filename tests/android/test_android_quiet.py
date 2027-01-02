# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for discreet app mode, launcher aliases, platform lock, erase everything, texts, and docs."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
NS = '{http://schemas.android.com/apk/res/android}'

ONE_COUNTRY = re.compile(
    r'госуслуг|держпослуг|\bросси|\bрф\b|\bсбер|яндекс|мтс\b|мегафон|билайн|теле2|rustore|вконтакте|russia|\biran|иран|china\b|китай|türkiye|turkey',
    re.I,
)
KEY_WORD = re.compile(r'(?iu)\bkeys?\b|(?<![а-яіїє])ключ(?!ен|а?ть|и(?:те|ть|л))')
NOT_TESTED = re.compile(r'not tested|не тестировал|не проверялся на|не проверено', re.I)
PLACEHOLDER = re.compile(r'%(.)(\$s)?')

NEUTRAL_KEYS = (
    'discreet_channel',
    'discreet_note_on',
    'discreet_note_wait',
    'discreet_note_check',
    'discreet_note_off',
    'discreet_state_off',
    'discreet_state_on',
    'discreet_state_paused',
    'discreet_act_start',
    'discreet_act_stop',
    'discreet_act_next',
    'discreet_locked_title',
    'discreet_locked_hint',
    'discreet_unlock',
    'discreet_update_title',
    'discreet_update_note',
)


def load_xml(folder):
    path = PHONE / 'res' / folder / 'quiet_app.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class QuietTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_xml('values')
        self.ru = load_xml('values-ru')

    def test_both_files_have_identical_clean_keys(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertGreaterEqual(len(self.en), 35)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('discreet_'), f'{name} must start with discreet_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn('\u2014', text)
                    self.assertNotIn('\u2013', text)
                    self.assertNotIn("'", text)
                    self.assertNotIn('"', text)
                    self.assertNotIn('  ', text)
                    self.assertNotRegex(text, ONE_COUNTRY)
                    self.assertNotRegex(text, KEY_WORD)
                    self.assertNotRegex(text, NOT_TESTED)
                    en_ph = sorted(m.group(1) for m in PLACEHOLDER.finditer(self.en[name]))
                    ph = []
                    for m in PLACEHOLDER.finditer(text):
                        self.assertIsNotNone(m.group(2), f'Unnumbered placeholder in {lang} {name}: {text}')
                        ph.append(m.group(1))
                    self.assertEqual(sorted(ph), en_ph)

    def test_exact_labels_and_neutral_strings(self):
        self.assertEqual(self.en['discreet_title'], 'An app that does not stand out')
        self.assertEqual(self.ru['discreet_title'], 'Незаметное приложение')
        self.assertEqual(self.en['discreet_erase_button'], 'Erase everything')
        self.assertEqual(self.ru['discreet_erase_button'], 'Стереть всё')
        for key in NEUTRAL_KEYS:
            for lang, table in (('en', self.en), ('ru', self.ru)):
                value = table[key].lower()
                self.assertNotIn('vpn', value, f'{lang} {key}: {value}')
                self.assertNotIn('workbench', value, f'{lang} {key}: {value}')
                self.assertNotIn('server', value, f'{lang} {key}: {value}')
                self.assertNotIn('сервер', value, f'{lang} {key}: {value}')

    def test_all_discreet_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(discreet_[a-z0-9_]+)"', java_text))
        self.assertEqual(set(self.en) - used, set())


class QuietManifestAndDrawables(unittest.TestCase):
    def test_aliases_permissions_and_filters(self):
        root = ET.parse(PHONE / 'AndroidManifest.xml').getroot()
        perms = {row.get(NS + 'name').rsplit('.', 1)[1] for row in root.findall('uses-permission')}
        self.assertIn('USE_BIOMETRIC', perms)

        app = root.find('application')
        main = app.find('activity')
        main_cats = {row.get(NS + 'name').rsplit('.', 1)[1] for row in main.iter('category')}
        self.assertNotIn('LAUNCHER', main_cats)
        self.assertNotIn('LEANBACK_LAUNCHER', main_cats)
        main_actions = {row.get(NS + 'name').rsplit('.', 1)[1] for row in main.iter('action')}
        self.assertIn('VIEW', main_actions)
        self.assertIn('SEND', main_actions)

        aliases = app.findall('activity-alias')
        self.assertEqual(len(aliases), 5)
        enabled = [row.get(NS + 'name') for row in aliases if row.get(NS + 'enabled') == 'true']
        self.assertEqual(enabled, ['.DiscreetDefault'])
        for alias in aliases:
            self.assertEqual(alias.get(NS + 'targetActivity'), 'org.proxyworkbench.vpn.MainActivity')
            self.assertEqual(alias.get(NS + 'exported'), 'true')
            cats = {row.get(NS + 'name').rsplit('.', 1)[1] for row in alias.iter('category')}
            self.assertEqual(cats, {'LAUNCHER', 'LEANBACK_LAUNCHER'})

    def test_discreet_drawables_and_adaptive_icons_exist(self):
        self.assertTrue((PHONE / 'res/drawable/ic_discreet.xml').is_file())
        for kind in ('calc', 'notes', 'weather', 'clock'):
            for rel in (
                f'res/drawable/discreet_bg_{kind}.xml',
                f'res/drawable/discreet_fg_{kind}.xml',
                f'res/drawable/discreet_mono_{kind}.xml',
                f'res/drawable/banner_{kind}.xml',
                f'res/mipmap-anydpi-v26/discreet_{kind}.xml',
                f'res/mipmap-anydpi-v33/discreet_{kind}.xml',
            ):
                self.assertTrue((PHONE / rel).is_file(), rel)


class QuietPurityAndWiring(unittest.TestCase):
    def test_a_page_that_is_drawn_anew_never_takes_the_lock_away(self):
        lock, window = ((PHONE / 'src' / name).read_text('utf-8') for name in ('AppLock.java', 'MainActivity.java'))
        self.assertIn('root.removeAllViews();', window)         # so the cover has to stand outside of it
        show = lock[lock.index('private void showCover('):lock.index('private void hideCover(')]
        self.assertIn('ViewGroup above = root.getParent() instanceof ViewGroup ? (ViewGroup) root.getParent() : root;', show)
        self.assertIn('above.addView(frame,', show)
        self.assertNotIn('root.addView(frame', show)
        self.assertLess(window.index('setContentView(root);'), window.index('appLock.prepareOnCreate('))
        stop = lock[lock.index('public void onStop()'):lock.index('public void deferIfLocked(')]
        self.assertLess(stop.index('backgroundedAt = '), stop.index('if (awaitingResult) return;'))

    def test_the_list_of_recent_apps_and_the_erased_folder_tell_nothing(self):
        store, window = ((PHONE / 'src' / name).read_text('utf-8') for name in ('DiscreetStore.java', 'MainActivity.java'))
        self.assertIn('DiscreetStore.nameTask(this);', window)
        self.assertIn('DiscreetStore.nameTask(app);', (PHONE / 'src/screens/settings/QuietScreen.java').read_text('utf-8'))
        erase = store[store.index('public static void eraseAll('):store.index('private static void clearAllPreferences(')]
        self.assertIn('app.getDataDir().listFiles()', erase)

    def test_no_question_stays_above_the_locked_page(self):
        lock = (PHONE / 'src/AppLock.java').read_text('utf-8')
        self.assertLess(lock.index('app.closeWindows();'), lock.index('if (cover != null) {'))
        for file in sorted((PHONE / 'src').rglob('*.java')):
            text = file.read_text('utf-8')
            with self.subTest(file=file.name):
                self.assertEqual(text.count('.create();'), len(re.findall(r'(?<!void )\bshown\(window\);', text)))

    def test_every_notice_is_neutral_in_disguise(self):
        """Whoever adds a notice has to think of the person whose phone somebody else looks at."""
        for file in sorted((PHONE / 'src').rglob('*.java')):
            text = file.read_text('utf-8')
            for match in re.finditer(r'new Notification\.Builder\(', text):
                start = max(text.rfind('\n    }\n', 0, match.start()), 0)
                end = text.index('\n    }\n', match.start())
                with self.subTest(file=file.name, at=text.count('\n', 0, match.start()) + 1):
                    self.assertIn('DiscreetStore.disguised(', text[start:end])
                    self.assertIn('VISIBILITY_SECRET', text[start:end])

    def test_pure_class_is_java8_without_android(self):
        src = (PHONE / 'src/state/Discreet.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        for forbidden in ('List.of(', 'Set.of(', 'Map.of(', '.isBlank('):
            self.assertNotIn(forbidden, src)

    def test_wiring_across_classes(self):
        more = (PHONE / 'src/screens/MoreScreen.java').read_text(encoding='utf-8')
        self.assertIn('case "QuietScreen": return new QuietScreen();', more)
        self.assertIn('discreet_title', more)

        quiet = (PHONE / 'src/screens/settings/QuietScreen.java').read_text(encoding='utf-8')
        self.assertIn('DiscreetStore.setAppearance(', quiet)
        self.assertIn('AppLock.isDeviceSecure(', quiet)
        self.assertIn('app.verifyLock(', quiet)
        self.assertIn('DiscreetStore.eraseAll(', quiet)

        main = (PHONE / 'src/MainActivity.java').read_text(encoding='utf-8')
        self.assertIn('DiscreetStore.reconcile(this);', main)
        self.assertIn('appLock.prepareOnCreate(', main)
        self.assertIn('appLock.onStart(', main)
        self.assertIn('appLock.onStop();', main)
        self.assertIn('appLock.onActivityResult(', main)
        self.assertIn('appLock.deferIfLocked(', main)
        self.assertIn('FLAG_SECURE', main)

        restarted = (PHONE / 'src/Restarted.java').read_text(encoding='utf-8')
        self.assertIn('DiscreetStore.reconcile(context);', restarted)

        tunnel = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('ic_discreet', tunnel)
        self.assertIn('VISIBILITY_SECRET', tunnel)
        self.assertIn('refreshDiscreet(', tunnel)
        self.assertIn('eraseStop(', tunnel)
        refresh = tunnel[tunnel.index('static void refreshDiscreet('):tunnel.index('static void eraseStop(')]
        for chan in ('LOST', 'SEEN', '"autonet"', '"safety"', '"data"', '"update"'):
            self.assertIn(chan, refresh)
        safety = (PHONE / 'src/check/Safety.java').read_text(encoding='utf-8')
        self.assertIn('channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);', safety)
        autonet = (PHONE / 'src/AutoNetWatch.java').read_text(encoding='utf-8')
        self.assertIn('channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);', autonet)

        tile = (PHONE / 'src/QuickTile.java').read_text(encoding='utf-8')
        self.assertIn('Discreet.neutralTileKey(', tile)

        widget = (PHONE / 'src/Widget.java').read_text(encoding='utf-8')
        self.assertIn('Discreet.neutralWidgetKey(', widget)
        self.assertIn('DiscreetStore.widgetIcon(', widget)

        update = (PHONE / 'src/update/AutoUpdate.java').read_text(encoding='utf-8')
        self.assertIn('VISIBILITY_SECRET', update)
        self.assertIn('discreet_update_title', update)

        lock = (PHONE / 'src/AppLock.java').read_text(encoding='utf-8')
        self.assertIn('BiometricPrompt', lock)
        self.assertIn('setAllowedAuthenticators(', lock)
        self.assertIn('setDeviceCredentialAllowed(true)', lock)
        self.assertIn('createConfirmDeviceCredentialIntent(', lock)

        store = (PHONE / 'src/DiscreetStore.java').read_text(encoding='utf-8')
        self.assertIn('OpenStore.clear(', store)
        self.assertIn('Vault.clear(', store)
        self.assertIn('deleteSharedPreferences(', store)
        self.assertIn('finishAndRemoveTask()', store)

    def test_build_and_api_levels_checks(self):
        self.assertIn('state.DiscreetTest', (PHONE / 'build.sh').read_text(encoding='utf-8'))
        self.assertIn("('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt$Builder.setAllowedAuthenticators')",
                      (PHONE / 'tests/levels/check.py').read_text(encoding='utf-8'))

    def test_no_forbidden_logging(self):
        for rel in (
            'src/state/Discreet.java',
            'src/DiscreetStore.java',
            'src/AppLock.java',
            'src/screens/settings/QuietScreen.java',
            'src/MainActivity.java',
            'src/Restarted.java',
            'src/TunnelService.java',
            'src/QuickTile.java',
            'src/Widget.java',
            'src/update/AutoUpdate.java',
        ):
            code = (PHONE / rel).read_text(encoding='utf-8')
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', rel)

    def test_docs_cover_discreet_mode(self):
        phone_en = (ROOT / 'docs/start/phone-android.md').read_text(encoding='utf-8')
        phone_ru = (ROOT / 'docs/start/phone-android.ru.md').read_text(encoding='utf-8')
        safe_en = (ROOT / 'docs/start/is-it-safe.md').read_text(encoding='utf-8')
        safe_ru = (ROOT / 'docs/start/is-it-safe.ru.md').read_text(encoding='utf-8')
        self.assertIn('An app that does not stand out', phone_en)
        self.assertIn('Quick Settings tile and widget pickers', phone_en)
        self.assertIn('Незаметное приложение', phone_ru)
        self.assertIn('плитки быстрых настроек и виджета', phone_ru)
        self.assertIn('Erase everything', safe_en)
        self.assertIn('Стереть всё', safe_ru)
        for text in (phone_en, phone_ru, safe_en, safe_ru):
            self.assertNotRegex(text, NOT_TESTED)


if __name__ == '__main__':
    unittest.main()
