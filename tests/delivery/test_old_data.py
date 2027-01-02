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
    def update(self, version):
        # The control socket of a Mac needs a short path.
        with tempfile.TemporaryDirectory(dir='/tmp' if os.name == 'posix' else None, ignore_cleanup_errors=True) as work:
            work = Path(work).resolve()
            kept = folder.unpack(FOLDERS / f'{version}.zip', work)
            self.assertEqual(kept['version'], version)
            with folder.started(ROOT, work / 'data', work / 'home') as page:
                seen = person.see(page)
            self.assertEqual(person.compare(known(kept['seen']), seen), [], f'This is lost after an update from {version}')
            # A link that was sent to somebody must go on working, without a word from either side.
            self.assertEqual(person.compare(kept['friends'], folder.friends(ROOT, work / 'data', 'read', kept['at'])), [])

    def test_nothing_is_lost_after_an_update_from_4_3(self):
        self.update('4.3.0')

    def test_nothing_is_lost_after_an_update_from_4_7(self):
        self.update('4.7.0')


class Person(unittest.TestCase):
    def test_what_is_missing_has_a_name(self):
        before = dict(servers=dict(one=dict(port=1), two=dict(port=2)), connection=dict(mode='all', domains=['a']), views=[dict(a=1)])
        after = dict(servers=dict(one=dict(port=1, star=True)), connection=dict(mode='blocked', domains=['a'], new=1), views=[dict(a=2)])
        self.assertEqual(person.compare(before, before), [])
        self.assertEqual(person.compare(before, after), [
            '/servers/two: gone, was {"port": 2}', '/connection/mode: "all" -> "blocked"', '/views/0/a: 1 -> 2'])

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
        self.assertTrue(any(type(row) is dict and row.get('favorite') for row in seen['results'].values()))


def known(seen):
    """Without the topics that the old version did not have."""
    return {topic: value for topic, value in seen.items() if type(value) is not str}


if __name__ == '__main__':
    unittest.main()
