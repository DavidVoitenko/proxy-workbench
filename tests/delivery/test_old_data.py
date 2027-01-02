"""Somebody updates: the data folder that a published version has written, opened by this source tree.

The folders come from packaging/upgrade/folder.py. Who changes how something is saved sees here what a person would lose.
The finished files of all systems do the same in .github/workflows/upgrade.yml, with the way back.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging' / 'upgrade'))
import folder  # noqa: E402
import person  # noqa: E402

FOLDERS = ROOT / 'tests' / 'fixtures' / 'old-data'


class OldData(unittest.TestCase):
    def update(self, version, *, linked=False):
        # The control socket of a Mac needs a short path.
        with tempfile.TemporaryDirectory(dir='/tmp' if os.name == 'posix' else None, ignore_cleanup_errors=True) as work:
            work = Path(work).resolve()
            kept = folder.unpack(FOLDERS / f'{version}.zip', work)
            self.assertEqual(kept['version'], version)
            if linked:
                (work / 'data').rename(work / 'other disk')
                (work / 'data').symlink_to(work / 'other disk', target_is_directory=True)
            # A link that was sent to somebody must go on working, without a word from either side. An invitation lasts only
            # minutes, so it is looked at with the clock of that day, and before the program runs.
            self.assertEqual(person.compare(kept['friends'], folder.friends(ROOT, work / 'data', 'read', kept['at'])), [])
            with folder.started(ROOT, work / 'data', work / 'home') as page:
                seen = person.see(page)
            self.assertEqual(person.lost(kept['seen'], seen), [], f'This is lost after an update from {version}')
            for who in ('friends', 'own devices at home'):
                self.assertEqual(person.compare(kept['friends'][who], folder.friends(ROOT, work / 'data', 'read', kept['at'])[who]), [])

    def test_nothing_is_lost_after_an_update_from_4_3(self):
        self.update('4.3.0')

    def test_nothing_is_lost_after_an_update_from_4_7(self):
        """Here the data folder is a link to another disk, as people do it when the first one is small."""
        self.update('4.7.0', linked=os.name == 'posix')


class Person(unittest.TestCase):
    def test_what_is_missing_has_a_name(self):
        before = dict(servers=dict(one=dict(port=1), two=dict(port=2)), connection=dict(mode='all', domains=['a']), views=[dict(a=1)])
        after = dict(servers=dict(one=dict(port=1, star=True)), connection=dict(mode='blocked', domains=['a'], new=1), views=[dict(a=2)])
        self.assertEqual(person.compare(before, before), [])
        self.assertEqual(person.compare(before, after), [
            '/servers/two: gone, was {"port": 2}', '/connection/mode: "all" -> "blocked"', '/views/0/a: 1 -> 2'])

    def test_what_the_old_version_cannot_know_is_no_loss_on_the_way_back(self):
        """packaging/upgrade/computer.py goes back to the old version after every new switch was used."""
        import computer
        before = dict(connection=dict(mode='all'), servers=dict(one=dict(port=1), two=dict(port=2)), pins='cannot be seen: unknown')
        later = dict(connection=dict(mode='blocked', brand_new=True), pins=dict(a='b'),
                     servers=dict(one=dict(port=1, mark='x'), two=dict(port=3), three=dict(port=4, mark='y')))
        known = computer.known_to(before, later)
        self.assertEqual(known['connection'], dict(mode='blocked'))
        self.assertEqual(known['servers'], dict(one=dict(port=1), two=dict(port=3), three=dict(port=4)))
        back = dict(connection=dict(mode='all'), servers=dict(one=dict(port=1), two=dict(port=3)), pins='cannot be seen: unknown')
        self.assertEqual(person.lost(known, back), [
            '/connection/mode: "blocked" -> "all"', '/servers/three: gone, was {"port": 4}'])

    def test_files_and_rows_that_are_gone_have_a_name(self):
        import computer
        before = {'a.json': dict(x=1, y=dict(z=1)), 'b.sqlite3': dict(jobs=3, marks=1), 'c.txt': 'is there'}
        self.assertEqual(computer.missing_files(before, before), [])
        self.assertEqual(computer.missing_files(before, {'a.json': dict(y={}), 'b.sqlite3': dict(jobs=4)}), [
            'a.json/x: gone', 'a.json/y/z: gone', 'b.sqlite3/marks: 1 rows, now None', 'c.txt: gone'])

    def test_every_choice_is_looked_at_afterwards(self):
        """A choice that nobody looks at could be lost without a word. The folder of 4.7.0 has all that need no key store."""
        import zipfile
        with zipfile.ZipFile(FOLDERS / '4.7.0.zip') as archive:
            kept = json.loads(archive.read('seen.json'))
        self.assertEqual(kept['refused'], [])
        seen = kept['seen']
        self.assertEqual({topic for topic, value in seen.items() if type(value) is str}, set())
        self.assertEqual({topic for topic, value in seen.items() if not value}, set())
        self.assertEqual(len(seen['servers']), len(person.KEYS.splitlines()) + 2)
        self.assertEqual(seen['servers']['the chosen server'], 'Home Reality')
        self.assertTrue(seen['servers']['server Hysteria']['star'])
        self.assertFalse(seen['servers']['server Old VMess']['enabled'])
        self.assertTrue(seen['connection']['kill_switch'] and seen['connection']['hide_address'])
        # And nothing in it begins by itself on the computer that runs this test.
        self.assertFalse(seen['connection']['strange_on'] or seen['connection']['auto'] or seen['clock']['watch_every'])
        self.assertFalse(any(row['enabled'] for row in seen['schedules'].values()))
        self.assertTrue(any(type(row) is dict and row.get('favorite') for row in seen['results'].values()))


if __name__ == '__main__':
    unittest.main()
