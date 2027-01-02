"""The names of countries in Azerbaijani, Kazakh, Burmese and Uzbek, which Chrome and Edge do not know."""
from pathlib import Path
import re
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
NAMES = ROOT / 'frontend/app/region-names.js'


class RegionNames(unittest.TestCase):
    def test_every_country_has_a_name_in_the_four_languages(self):
        source = NAMES.read_text(encoding='utf-8')
        rows = dict(re.findall(r"^ +(\w\w): '([^']+)'", source, re.M))
        self.assertEqual(set(rows), {'az', 'kk', 'my', 'uz'})
        for language, text in rows.items():
            names = {row[:2]: row[2:] for row in text.split('|')}
            self.assertGreater(len(names), 245, language)
            self.assertTrue(all(re.fullmatch('[A-Z]{2}', code) and name.strip() for code, name in names.items()), language)
        self.assertIn('NLНидерланд|', rows['kk'])
        self.assertIn('NLNiderlandiya|', rows['uz'])
        self.assertLess((ROOT / 'frontend/app/entry.js').read_text(encoding='utf-8').index('@include region-names.js'),
                        (ROOT / 'frontend/app/entry.js').read_text(encoding='utf-8').index('@include navigation-and-targets.js'))

    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def test_the_other_languages_and_kinds_stay_as_the_browser_has_them(self):
        code = NAMES.read_text(encoding='utf-8') + """
          const name = (language, code, type = 'region') => new Intl.DisplayNames([language], {type}).of(code);
          console.log([name('kk', 'NL'), name('uz-UZ', 'nl'), name('ru', 'NL'), name('en', 'DE'), name('en', 'de', 'language'), name('az', 'QO')].join('|'));"""
        said = subprocess.run(['node', '-e', code], capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip().split('|')
        self.assertEqual(said[:5], ['Нидерланд', 'Niderlandiya', 'Нидерланды', 'Germany', 'German'])
        self.assertEqual(len(said), 6)


if __name__ == '__main__':
    unittest.main()
