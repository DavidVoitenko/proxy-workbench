"""README.md and its translations come from packaging/readme and stay true to the release."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import re
from runpy import run_path
import unittest

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery.release_provenance import asset_names


ROOT = Path(__file__).resolve().parents[2]
BUILD = run_path(str(ROOT / 'packaging' / 'readme' / 'build.py'))
COMMON, TEXTS = BUILD['catalog']()
ENGLISH = TEXTS['en']


def page(code, version, assets=None):
    return BUILD['render'](code, TEXTS[code], ENGLISH, COMMON, version, assets)


class ReadmeBuild(unittest.TestCase):
    def test_files_match_their_strings(self):
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            status = BUILD['main'](['--check'])
        self.assertEqual(status, 0, out.getvalue())
        self.assertEqual({path.name for path in ROOT.glob('README*.md')}, set(map(BUILD['readme_name'], TEXTS)))

    def test_every_page_has_two_entrances_with_three_steps_and_one_button(self):
        for code in TEXTS:
            text = page(code, PRODUCT_VERSION)
            with self.subTest(language=code):
                before, table = text.split('<table>', 1)
                self.assertIn(f'**{next(x["name"] for x in COMMON["languages"] if x["code"] == code)}**', before)
                self.assertEqual(len(re.findall(r'\]\(README[^)]*\.md\)', before)), len(TEXTS) - 1)
                entrances, after = table.split('</table>', 1)
                for cell in entrances.split('</td>')[:2]:
                    self.assertEqual(re.findall(r'^\*\*([123])\.\*\* \S', cell, re.M), ['1', '2', '3'])
                    self.assertEqual(len(re.findall(r'\]\(', cell)), 1)
                self.assertTrue(after.lstrip().startswith('**['), 'the download link stands right below')
                self.assertIn('](#download)', after)
                self.assertIn('<a id="download"></a>', text)
                for picture in re.findall(r'src="([^"]+)"', text):
                    self.assertTrue((ROOT / picture).is_file(), picture)

    def test_nothing_is_promised_before_its_release(self):
        since = COMMON['open_internet_since']
        added = {f'proxy-workbench-{since}-linux-{arch}.AppImage' for arch in ('x86_64', 'arm64')}
        for code, own in TEXTS.items():
            with self.subTest(language=code):
                mark = own.get('open.soon.mark', ENGLISH['open.soon.mark'])
                now, later = page(code, '3.3.3'), page(code, since, asset_names('v' + since) | added)
                # Strings of one state only: the headline, the notes and the button.
                for version, shown, hidden in (('3.3.3', now, later), (since, later, now)):
                    keys = [('intro.next', 'open.soon', 'open.button.soon', 'system.android.soon'),
                            ('intro.one', 'download.component')][shown is later]
                    for key in keys:
                        text = own.get(key, ENGLISH[key]).replace('{version}', version)
                        self.assertIn(text, shown, key)
                        self.assertNotIn(text, hidden, key)
                self.assertIn(f'({mark})', now)
                self.assertNotIn(f'({mark})', later)
                self.assertNotIn('3.3.3', later)
                self.assertNotIn('AppImage', now)
                self.assertEqual(later.count('.AppImage)'), 2)
                # What can be downloaded today comes first, and nobody is sent to a file without the function.
                titles = [f'### {own.get(key, ENGLISH[key])}' for key in ('open.title', 'proxies.title')]
                self.assertLess(now.index(titles[1]), now.index(titles[0]))
                self.assertLess(later.index(titles[0]), later.index(titles[1]))
                entrance = [text.split(titles[0], 1)[1].split('</td>', 1)[0] for text in (now, later)]
                self.assertNotIn('](#download)', entrance[0])
                self.assertIn('](#download)', entrance[1])

    def test_a_file_outside_the_release_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'has no file proxy-workbench-3.3.3-macos-arm64.dmg'):
            page('en', '3.3.3', asset_names('v3.3.3') - {'proxy-workbench-3.3.3-macos-arm64.dmg'})

    def test_translation_mistakes_are_named_and_a_missing_string_stays_english(self):
        own = {'download.title': 'Laden', 'privacy.others': '[Mehr](@privat)', 'features.title': ' ', 'extra': 'x'}
        found = '\n'.join(BUILD['problems']('de', own, ENGLISH, COMMON['links']))
        for line in ('download.title: other placeholders', 'privacy.others: other placeholders or links',
                     'privacy.others: no link @privat', 'features.title: empty', 'extra: not in en.yml'):
            self.assertIn(line, found)
        self.assertIn('features.title', BUILD['missing']({'en': ENGLISH, 'de': {}})['de'])
        text = BUILD['render']('de', {}, ENGLISH, COMMON, '3.3.3')
        self.assertIn(ENGLISH['features.title'], text)
        self.assertIn('](docs/manual.en.md)', text)

    def test_originals_are_complete_and_short(self):
        gaps = BUILD['missing'](TEXTS)
        for code in ('en', 'ru'):
            self.assertEqual(gaps[code], [])
            # Prose only: no comment, badges, language line, table, link targets or commands.
            text = re.sub(r'^(?:<!--.*|\[?!\[.*|\|.*|.*\]\(README\..*)$', '', page(code, '3.3.3'), flags=re.M)
            text = re.sub(r'\]\([^)]*\)|<[^>]+>|`[^`]*`', '', text)
            self.assertLessEqual(len(re.findall(r"\w[\w’'./-]*", text)), 825, code)
        self.assertIn('<!-- mcp-name: io.github.DavidVoitenko/proxy-workbench -->', page('en', '3.3.3'))

    def test_repository_card_fits_github_limits(self):
        card = BUILD['load']('repository.yml')
        self.assertLessEqual(max(len(card['description']), len(card['description_before'])), 350)
        self.assertLessEqual(len(card['topics']), 20)
        self.assertEqual(len(card['topics']), len(set(card['topics'])))
        for topic in card['topics']:
            self.assertRegex(topic, r'^[a-z0-9][a-z0-9-]{0,49}$')


if __name__ == '__main__':
    unittest.main()
