# SPDX-License-Identifier: GPL-3.0-only
"""Where functions of the phone meet: every test on the JVM is started, a text of another app stays one, and the words fit the package."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'
UNIT = PHONE / 'tests/unit'

#: Tests that need a file made by the desktop, and who starts them with it.
ELSEWHERE = {'servers.PoolFileTest': 'tests/vpn/clients/test_androidpool160.py'}


def method(source, head):
    """The body of a method, up to the end of its own block."""
    start = source.index(head)
    depth = 0
    for at in range(source.index('{', start), len(source)):
        depth += {'{': 1, '}': -1}.get(source[at], 0)
        if depth == 0:
            return source[start:at + 1]
    raise AssertionError(head)


def texts(name):
    """One text in every language, by its folder."""
    found = {}
    for path in sorted((PHONE / 'res').glob('values*/*.xml')):
        for row in ET.parse(path).getroot().findall('string'):
            if row.get('name') == name:
                found[path.parent.name] = row.text
    return found


class Tests(unittest.TestCase):
    def test_the_build_starts_every_test_of_the_jvm(self):
        build = (PHONE / 'build.sh').read_text(encoding='utf-8')
        for path in sorted(UNIT.rglob('*Test.java')):
            name = '.'.join(path.relative_to(UNIT).with_suffix('').parts)
            if name in ELSEWHERE:
                self.assertIn(name, (ROOT / ELSEWHERE[name]).read_text(encoding='utf-8'))
            else:
                self.assertRegex(build, rf'(?<![\w.]){re.escape(name)}\b|vpn\.{re.escape(name)}\b', name)

    def test_the_tests_use_only_what_other_packages_may_see(self):
        # PhoneTest is in another package than Updates. With a method of the package alone build.sh ends at javac.
        updates = (PHONE / 'src/update/Updates.java').read_text(encoding='utf-8')
        for name in re.findall(r'Updates\.[A-Z]+\.(\w+)\(', (UNIT / 'state/PhoneTest.java').read_text(encoding='utf-8')):
            self.assertRegex(updates, rf'public String {name}\(', name)


class Origin(unittest.TestCase):
    def test_a_page_that_takes_a_text_from_the_person_forgets_it_when_it_is_left(self):
        # ReviewScreen contacts the servers of a text at once only when the person has given it. The next one may come from another app.
        pages = 0
        for path in sorted((PHONE / 'src/screens').rglob('*.java')):
            source = path.read_text(encoding='utf-8')
            if path.name == 'LoadScreen.java' or not re.search(r'AddScreen\.paste\(|AddScreen\.given(?: = [\w.]+)* = true', source):
                continue
            pages += 1
            self.assertRegex(method(source, 'public void leave()'), r'AddScreen\.given(?: = [\w.]+)* = false;', path.name)
        self.assertGreaterEqual(pages, 5)


class Words(unittest.TestCase):
    def test_the_page_for_a_phone_beside_this_one_names_the_oldest_android(self):
        oldest = {'26': '8'}[ET.parse(PHONE / 'AndroidManifest.xml').getroot().find('uses-sdk').get(
            '{http://schemas.android.com/apk/res/android}minSdkVersion')]
        for name in ('page_app', 'share_app_hint'):
            found = texts(name)
            self.assertEqual(len(found), 24, name)
            for folder, text in found.items():
                numbers = [str(int(number)) for number in re.findall(r'(?<![A-Za-z0-9])\d+', text)]
                self.assertEqual(numbers, [oldest], f'{folder} {name}')

    def test_no_text_has_a_break_that_android_drops(self):
        # Android makes one space of every real line break. Only the two signs \n begin a new line.
        for path in sorted((PHONE / 'res').glob('values*/*.xml')):
            for row in ET.parse(path).getroot().findall('string'):
                self.assertNotIn('\n', ''.join(row.itertext()), f'{path.parent.name} {row.get("name")}')

    def test_a_count_down_to_one_reads_well_in_english(self):
        self.assertNotRegex(texts('family_left')['values'], r'%\d\$s \w+s\b')


if __name__ == '__main__':
    unittest.main()
