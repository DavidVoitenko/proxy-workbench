# SPDX-License-Identifier: GPL-3.0-only
"""The pictures of the phone: what puts the app into its states still finds everything there."""
from pathlib import Path
import re
from runpy import run_path
import unittest

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
TAKE = run_path(str(PHONE / 'tests/pictures/take.py'))
SHOW = (PHONE / 'tests/pictures/Show.java').read_text(encoding='utf-8')
#: The class of a field that Show.java fills by its name, and its file.
FILES = {'TunnelService': 'TunnelService', 'AutoWay': 'search/AutoWay', 'Progress': 'state/Progress', 'Known': 'search/Known', 'Model': 'state/Model'}


class PhonePictures(unittest.TestCase):
    def test_every_field_that_gets_an_invented_value_exists(self):
        """A renamed field would be noticed only after half an hour on an emulator otherwise."""
        fields = re.findall(r'put\((\w+)\.class, [^,]+, "(\w+)"', SHOW)
        self.assertGreater(len(fields), 8)
        self.assertEqual({owner for owner, _ in fields}, set(FILES))
        for owner, name in set(fields):
            source = (PHONE / f'src/{FILES[owner]}.java').read_text(encoding='utf-8')
            self.assertRegex(source, rf'(?m)^ {{4}}(?:private |public |static |volatile )+[\w.<>?, \[\]]*\b{name}\b', f'{owner}.{name}')

    def test_the_screens_and_the_languages_are_those_that_become_pictures(self):
        taken = re.findall(r'take\("([\w-]+)"\)', SHOW)
        self.assertEqual(tuple(taken), TAKE['STATES'])
        maker = (ROOT / 'packaging/readme/demo/phone.py').read_text(encoding='utf-8')
        named = {state for states in re.findall(r"\('([a-z0-9 -]+)', \d+\)", maker) for state in states.split()} | set(re.findall(r"screen\('([\w-]+)'\)", maker))
        self.assertLessEqual(named, set(taken))
        website = {path.stem for path in (ROOT / 'docs/_data/site').glob('*.yml')}
        self.assertEqual({TAKE['WEBSITE'].get(code, code) for code in TAKE['languages']()}, website)

    def test_nothing_real_is_in_the_pictures(self):
        invented = (PHONE / 'tests/pictures/Invented.java').read_text(encoding='utf-8')
        self.assertIn('ADDRESS = "192.0.2.30"', invented)          # RFC 5737, for documentation
        self.assertIn('".example.net"', invented)                  # RFC 2606
        take = (PHONE / 'tests/pictures/take.py').read_text(encoding='utf-8')
        self.assertIn('"iptables", "ip6tables"', take)             # not one packet leaves the phone
        self.assertLess(take.index('"REJECT"'), take.index('"install"'))
        self.assertIn('FLAG_TEST_ONLY', SHOW)
        self.assertNotIn('Show.java', (PHONE / 'build.sh').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
