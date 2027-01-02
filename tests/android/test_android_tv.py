# SPDX-License-Identifier: GPL-3.0-only
"""A television and a remote control with five keys: what the arrows reach, what the edge of the picture hides, what nobody has to type.

The numbers are tested in native/android-vpn/tests/unit/state/TelevisionTest.java, the page for a phone in LocalPageTest.java. On an
emulator tests/device/remote.py opens every page with the keys, see android-tv.yml.
"""
import importlib.util
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'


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


class Arrows(unittest.TestCase):
    def setUp(self):
        self.remote = read('src/ui/Remote.java')
        self.main = read('src/MainActivity.java')

    def test_the_arrows_reach_the_buttons_inside_a_row(self):
        keys = method(self.main, 'public boolean dispatchKeyEvent(')
        self.assertLess(keys.index('remote.early(event)'), keys.index('remote.aside(event)'))
        self.assertLess(keys.index('remote.aside(event)'), keys.index('super.dispatchKeyEvent(event)'))
        aside = method(self.remote, 'public boolean aside(')
        self.assertIn('Television.inside(buttons.size(), at, on)', aside)
        # The cursor of a field moves with the same arrows.
        self.assertIn('now instanceof EditText', aside)
        # A row that is pressed as a whole would keep the arrows out of the buttons that stand below each other in it.
        card = method(read('src/screens/HomeScreen.java'), 'private void sessionSummaryCard()')
        self.assertLess(card.index('ui.touch(card, dismiss)'), card.index('card.setFocusable(false)'))

    def test_the_light_stays_on_the_same_row_while_its_words_change(self):
        servers = read('src/screens/CountryScreen.java')
        for sign in ('"server " + key', '"star " + key', '"about " + key'):
            self.assertIn(sign, servers)
        self.assertIn('Remote.mark(row,"country " + code)', read('src/screens/CountriesScreen.java'))
        find = method(self.remote, 'private boolean find(')
        # Each row has a star of the same name, so the one at the same place comes before the first one of the page.
        self.assertLess(find.index('before.key != null'), find.index('all.get(before.index)'))
        self.assertLess(find.index('all.get(before.index)'), find.index('before.name.equals(name(view))'))

    def test_whoever_reads_a_long_text_is_not_taken_back(self):
        drawn = method(self.remote, 'public boolean onPreDraw()')
        self.assertLess(drawn.index('now instanceof ScrollView && last != null && there(last)'), drawn.index('move(before)'))

    def test_show_more_leads_to_the_first_new_row(self):
        for name, list_ in (('settings/AppsScreen', 'group'), ('GamesScreen', 'group'), ('keys/KeysScreen', 'list')):
            source = read(f'src/screens/{name}.java')
            press = source[source.index('t("keys_show_more")'):]
            self.assertLess(press.index(f'int from = {list_}.getChildCount();'), press.index(f'app.more({list_}, from);'), name)
            if 'removeView(more[0])' in press:      # with the button the light would go to the next one of its name, at the new end
                self.assertLess(press.index(f'app.more({list_}, from);'), press.index('removeView(more[0])'), name)

    def test_no_text_catches_the_arrows_on_a_television(self):
        # A text that can be selected takes the focus, and the arrows move a cursor through every line of it.
        for path in sorted((PHONE / 'src').rglob('*.java')):
            for line in path.read_text(encoding='utf-8').splitlines():
                if 'setTextIsSelectable(' in line and 'setTextIsSelectable(false)' not in line:
                    self.assertIn('!ui.tv', line, path.name)

    def test_a_page_opens_at_its_beginning(self):
        self.assertIn('opening = before == null;', self.remote)
        # A list that is still being read has nothing to press. The light waits on its own tab, and not on the one of the main page.
        self.assertIn('((Navigation) view.getParent()).here() == view', method(self.remote, 'private void first()'))
        self.assertIn('if (event.getAction() == KeyEvent.ACTION_DOWN) waiting = false;', method(self.remote, 'public boolean aside('))
        begin = method(self.remote, 'private void begin()')
        self.assertLess(begin.index('scroll.scrollTo(0, 0)'), begin.index('start.requestFocus()'))

    def test_every_window_above_the_pages_has_the_light(self):
        self.assertIn('Remote.light(ui, window);', method(self.main, 'public void shown(AlertDialog window)'))
        self.assertIn('shown(window);', method(self.main, 'public AlertDialog window('))
        self.assertIn('Remote.light(ui, frame);', read('src/AppLock.java'))
        window = method(self.remote, 'public static void light(Ui ui, Dialog window)')
        self.assertIn('ok(event) && event.getEventTime() - opened < EARLY_MS', window)     # not "Delete" with a second press
        # Every window that the app opens by itself is named there, or it would stay without a light.
        for path in sorted((PHONE / 'src').rglob('*.java')):
            source = path.read_text(encoding='utf-8')
            if '.create()' in source and 'AlertDialog' in source:
                self.assertIn('shown(window)', source, path.name)


class Picture(unittest.TestCase):
    def test_the_margin_and_the_letters_have_one_source(self):
        main = read('src/MainActivity.java')
        self.assertIn('ui.dp(Television.SAFE_X), y = ui.dp(Television.SAFE_Y)', main)
        self.assertIn('tv ? 2 * dp(Television.SAFE_X) : 0', read('src/ui/Ui.java'))
        parts = read('src/ui/Parts.java')
        self.assertIn('view.setTextSize(Television.letters(size, ui.tv));', parts)
        for path in sorted((PHONE / 'src').rglob('*.java')):
            for size in re.findall(r'\.setTextSize\((\d+)f?\)', path.read_text(encoding='utf-8')):
                self.assertGreaterEqual(int(size), 16, f'{path.name}: letters of {size} sp are not read from three metres')

    def test_a_wide_screen_does_not_squeeze_a_sheet_or_the_first_page(self):
        sheet = read('src/ui/Sheet.java')
        self.assertIn('ui.edge(width)', sheet)
        self.assertNotIn('ui.edge()', sheet)
        self.assertIn('wide ? ui.edge(ui.room() - art.width) : ui.edge()', read('src/screens/WelcomeScreen.java'))
        foot = method(sheet, 'public void foot(int bar)')
        self.assertIn('if (ui.tv)', foot)
        self.assertIn('place.bottomMargin = bar;', foot)


class OtherDevice(unittest.TestCase):
    """A phone holds only its own package. The one for a TV box comes by a tap and with the checks of the updates."""

    def setUp(self):
        self.page = read('src/screens/keys/GiveScreen.java')
        self.files = read('src/update/ApkFiles.java')

    def test_whoever_chooses_nothing_gets_the_file_of_this_device_as_before(self):
        self.assertIn('private OtherDevice.Kind kind = OtherDevice.here();', self.page)
        self.assertIn('if (kind == null || kind == OtherDevice.here()) return file();', self.files)
        self.assertIn('if (kind == OtherDevice.here()) {', method(self.page, 'private void checked('))
        # A store signs the package itself, so a file of the project beside it could not be updated by that store.
        self.assertIn('if (!Delivery.STORE && !device(p)) return;', self.page)

    def test_the_other_file_comes_only_by_a_tap_and_says_what_it_needs(self):
        self.assertEqual(self.page.count('.fetch(wanted, network)'), 1)
        self.assertIn('() -> UpdateScreen.agreed(app, this::fetch)', self.page)
        device = method(self.page, 'private boolean device(')
        self.assertLess(device.index('Look.link(app) == null'), device.index('give_other_get'))
        self.assertLess(device.index('files.roomFor(about)'), device.index('give_other_get'))
        self.assertIn('t("give_space"', device)

    def test_a_fetched_file_is_checked_again_before_it_leaves(self):
        self.assertIn('OtherDevice.genuine(found, kind, own(), this)', method(self.files, 'public File checked('))
        self.assertIn('checked(() -> app.launch(', method(self.page, 'private void sendApp('))
        self.assertIn('checked(() ->', method(self.page, 'private void page('))
        core = read('src/update/OtherDevice.java')
        fits = method(core, 'static boolean fits(')
        self.assertIn('Updates.judge(own, file) == Updates.Verdict.OTHER_DEVICE && file.code == own.code', fits)
        self.assertIn('update.OtherDeviceTest', read('build.sh'))

    def test_switching_device_cancels_pending_check(self):
        device = method(self.page, 'private boolean device(')
        self.assertLess(device.index('leave();'), device.index('kind = one;'))
        checked = method(self.page, 'private void checked(')
        self.assertIn('if (kind != wanted) return;', checked)
        self.assertGreaterEqual(checked.count('if (kind != wanted) return;'), 2)

    def test_the_files_go_with_the_version(self):
        self.assertIn('new ApkFiles(context).clean();', read('src/Restarted.java'))

    def test_fetch_passes_withdrawn_and_replay_floor(self):
        fetch = method(self.files, 'public File fetch(')
        self.assertIn('AutoUpdate.savedWithdrawn(context)', fetch)
        self.assertIn('AutoUpdate.savedSpareMade(context)', fetch)
        self.assertIn('AutoUpdate.rememberSpare(context,', fetch)

    def test_share_files_rejects_unrecognized_app_names(self):
        find = method(read('src/ShareFiles.java'), 'private File find(')
        self.assertIn('OtherDevice.Kind kind = OtherDevice.of(path.get(1));', find)
        self.assertIn('kind == null ? null : new ApkFiles(context).file(kind)', find)

    def test_the_page_names_the_device_and_no_processor(self):
        for folder in ('values', 'values-ru'):
            words = {row.get('name'): row.text for row in ET.parse(PHONE / 'res' / folder / 'strings.xml').getroot()}
            self.assertNotRegex(words['page_app'], '(?i)arm|x86')


class Typing(unittest.TestCase):
    def test_the_keyboard_does_not_lead_to_the_cross_that_empties_the_field(self):
        ui = read('src/ui/Ui.java')
        self.assertIn('if (tv)', method(ui, 'void done(EditText field)'))
        self.assertIn('EditorInfo.IME_ACTION_DONE', method(ui, 'void done(EditText field)'))
        self.assertIn('if (!lines) ui.done(edit);', read('src/ui/Parts.java'))
        # "Go" and "Done" share a bit, so the old answer has to be taken out first.
        self.assertIn('& ~EditorInfo.IME_MASK_ACTION | EditorInfo.IME_ACTION_GO', read('src/screens/WhyScreen.java'))

    def test_a_server_comes_from_a_phone_and_is_not_saved_without_a_question(self):
        add = method(read('src/screens/keys/AddScreen.java'), 'public void build()')
        self.assertLess(add.index('if (ui.tv)'), add.index('new TypeScreen()'))
        page = read('src/screens/keys/TypeScreen.java')
        self.assertIn('app.take(text, true);', method(page, 'private void taken('))
        self.assertNotIn('app.save(', page)
        self.assertIn('t("tv_phone_safe")', page)
        # Another page, or the app in the background, ends it.
        self.assertIn('last.close();', method(page, 'public void leave()'))
        self.assertIn('LocalPage.LIMIT_MS', page)

    def test_the_page_answers_before_the_television_closes_it(self):
        answer = method(read('src/servers/LocalPage.java'), 'private void answer(')
        post = answer[answer.index('if (request[1].equals(path) && sent)'):]
        self.assertLess(post.index('write(output'), post.index('taker.take(text)'))

    def test_a_link_without_a_browser_becomes_a_code(self):
        self.assertIn('if (request < 0 && Pages.instead(this, intent)) return true;', method(read('src/MainActivity.java'), 'public boolean launch('))
        self.assertIn('Remote.opens(app, page)', method(read('src/screens/Pages.java'), 'public static void open('))
        opens = method(read('src/ui/Remote.java'), 'public static boolean opens(')
        self.assertIn('if (!tv(context)) return true;', opens)      # a phone is not asked

    def test_texts_and_guides_name_the_same_buttons(self):
        folders = sorted((PHONE / 'res').glob('values*/television.xml'))
        self.assertEqual(len(folders), 24)
        names = None
        for file in folders:
            rows = {row.get('name'): row.text for row in ET.parse(file).iter('string')}
            names = names or set(rows)
            self.assertEqual(set(rows), names, file)
        for guide, folder in (('android-tv.md', 'values'), ('android-tv.ru.md', 'values-ru')):
            text = (ROOT / 'docs/start' / guide).read_text(encoding='utf-8')
            words = {row.get('name'): row.text for file in (PHONE / 'res' / folder).glob('*.xml') for row in ET.parse(file).iter('string')}
            self.assertIn(f"**{words['more']} → {words['help_own_server']} → {words['tv_phone']}**", text)
            self.assertIn(f"**{words['tv_phone_send']}**", text)


class Walk(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('tv_remote', PHONE / 'tests/device/remote.py')
        self.walk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.walk)

    def node(self, bounds, text='', desc=''):
        return ET.Element('node', {'bounds': bounds, 'text': text, 'content-desc': desc})

    def test_the_walk_sees_what_a_television_cuts_off(self):
        inside = self.node('[96,54][1824,1026]', 'Inside')
        for bounds in ('[95,60][500,120]', '[94,60][500,120]'):
            self.assertEqual(bool(self.walk.cut([inside, self.node(bounds, 'Left')], 1920, 1080)), bounds.startswith('[94'))
        for bounds in ('[100,40][500,120]', '[100,60][1900,120]', '[100,1000][500,1040]'):
            self.assertEqual(len(self.walk.cut([inside, self.node(bounds, desc='Cut')], 1920, 1080)), 1, bounds)
        # The shade behind a question covers everything, and a picture without words says nothing.
        self.assertEqual(self.walk.cut([self.node('[0,0][1920,1080]', desc='Close'), self.node('[0,0][300,300]')], 1920, 1080), [])

    def test_the_walk_knows_the_names_of_the_buttons_it_presses(self):
        source = read('tests/device/remote.py')
        for name in set(re.findall(r'(?:reach\(\w+, |wait\(|shown\()"([^"]+)"', source)):
            self.assertTrue(self.walk.shown(name), name)

    def test_the_workflow_walks_on_televisions(self):
        workflow = (ROOT / '.github/workflows/android-tv.yml').read_text(encoding='utf-8')
        self.assertGreaterEqual(workflow.count('options: --tv'), 2)


if __name__ == '__main__':
    unittest.main()
