"""The page of a release says what the app is, gives the files and folds the long list."""
from pathlib import Path
import re
from runpy import run_path
import unittest

from proxy_workbench.delivery.release_provenance import asset_names

ROOT = Path(__file__).resolve().parents[2]
TEXT = run_path(str(ROOT / 'packaging/community/release_text.py'))
LOAD = run_path(str(ROOT / 'packaging/readme/build.py'))['load']
STRINGS = {code: LOAD(f'{code}.yml') for code in ('en', 'ru')}
CHANGELOG = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')


class ReleaseText(unittest.TestCase):
    def page(self, tag, changelog=CHANGELOG, thanks=''):
        return TEXT['page'](tag, changelog, STRINGS, thanks)

    def test_a_long_version_is_folded_and_nothing_is_lost(self):
        page = self.page('v4.1.0', thanks='\n### Thanks\n\n@somebody\n')
        news = re.findall(r'^- .*$', TEXT['section'](CHANGELOG, '4.1.0'), re.M)
        self.assertGreater(len(news), 60)
        for line in news:
            self.assertIn(TEXT['whole'](line, 'v4.1.0'), page)
        self.assertEqual((page.count('<details>'), page.count('</details>')), (2, 2))
        self.assertTrue(page.rstrip().endswith('@somebody'))
        # The window of an update shows 8192 characters: both languages with their files, whatever follows.
        for part in (STRINGS['en']['intro.what'], STRINGS['ru']['intro.what'], '**Download:**', '**Скачать:**'):
            self.assertIn(part, page[:8192])

    def test_every_file_exists_in_a_release_and_no_link_is_relative(self):
        page = self.page('v4.1.0')
        files = re.findall(r'releases/download/v4\.1\.0/([^)]+)\)', page)
        self.assertEqual(len(files), 10)
        self.assertLessEqual(set(files), set(asset_names('v4.1.0')))
        self.assertEqual([link for link in re.findall(r'\]\(([^)]+)\)', page) if not link.startswith('https://')], [])
        for name in re.findall(r'v4\.1\.0/(docs/assets/[^"]+)"', page):
            self.assertTrue((ROOT / name).is_file(), name)

    def test_few_news_stay_open_and_a_short_part_goes_first(self):
        small = '## [9.0.0] — 2027-01-01\n\n- **Раз.** Текст с `code`, см. [файл](docs/a.md).\n\n- **One.** A text about [a file](docs/a.md).\n\n## [8.0.0]\n\n- old\n'
        page = self.page('v9.0.0', small)
        self.assertNotIn('<details>', page)
        self.assertNotIn('old', page)
        self.assertLess(page.index('What is new in 9.0.0'), page.index('- **One.**'))
        self.assertLess(page.index('Что нового в 9.0.0'), page.index('- **Раз.**'))
        self.assertIn('/blob/v9.0.0/docs/a.md', page)
        big = ('## [9.0.0]\n\n**Коротко**\n\n- Главное.\n\n**Остальное**\n\n- Мелочь.\n\n'
               '**In short**\n\n- The main thing.\n\n**The rest**\n\n- A small thing.\n')
        page = self.page('v9.0.0', big)
        self.assertLess(page.index('- The main thing.'), page.index('<details>'))
        self.assertLess(page.index('- Главное.'), page.index('<details>'))
        self.assertGreater(page.index('- A small thing.'), page.index('<details>'))
        self.assertGreater(page.index('- Мелочь.'), page.index('<details>'))

    def test_a_version_without_a_word_still_has_a_page(self):
        page = self.page('v9.0.0', '# Changelog\n')
        self.assertIn('**Download:**', page)
        self.assertNotIn('What is new', page)

    def test_4_1_1_keeps_main_news_open_and_folds_the_rest(self):
        page = self.page('v4.1.1')
        section = TEXT['section'](CHANGELOG, '4.1.1')
        bullets = re.findall(r'^- .*$', section, re.M)
        self.assertEqual(len(bullets), 30)
        for line in bullets:
            self.assertIn(TEXT['whole'](line, 'v4.1.1'), page)
        self.assertEqual((page.count('<details>'), page.count('</details>')), (2, 2))
        self.assertEqual([link for link in re.findall(r'\]\(([^)]+)\)', page) if not link.startswith('https://')], [])
        fold = page.index('<details>')
        for lead in ('**Repairs and a new website.**', '**Исправления и новый сайт.**'):
            self.assertLess(page.index(lead), fold)
        en_main = section.split('**The main things**\n\n', 1)[1].split('\n\n**The rest**', 1)[0]
        ru_main = section.split('**Главное**\n\n', 1)[1].split('\n\n**Остальное**', 1)[0]
        en_rest = section.split('**The rest**\n\n', 1)[1]
        ru_rest = section.split('**Остальное**\n\n', 1)[1].split('\n\n**Repairs and a new website.**', 1)[0]
        for line in re.findall(r'^- .*$', en_main + '\n' + ru_main, re.M):
            self.assertLess(page.index(TEXT['whole'](line, 'v4.1.1')), fold)
        for line in re.findall(r'^- .*$', en_rest + '\n' + ru_rest, re.M):
            self.assertGreater(page.index(TEXT['whole'](line, 'v4.1.1')), fold)
        for part in (STRINGS['en']['intro.what'], STRINGS['ru']['intro.what'], '**Download:**', '**Скачать:**'):
            self.assertIn(part, page[:8192])

    def test_the_release_uses_it(self):
        workflow = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        self.assertIn('release_text.py "$TAG" --thanks "$RUNNER_TEMP/thanks.md" > dist/notes.md', workflow)
        self.assertLess(workflow.index('thanks.py release "$TAG"'), workflow.index('release_text.py "$TAG"'))


if __name__ == '__main__':
    unittest.main()
