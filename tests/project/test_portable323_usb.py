"""Extend the isolated two-guest FAT32 probe with CLI and Desktop profile reads."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest


GUEST = sys.platform == 'linux' and os.getenv('PWB_TEST_FAT216') == '1'
if GUEST:
    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from tests.desktop import test_portable216 as fat
else:
    from tests.desktop import test_portable216 as fat


@unittest.skipUnless(GUEST, 'requires the isolated FAT32 USB lab')
class GalleryTransfer(fat.FatTransfer):
    create_second = False

    def request(self, route, **payload):
        response = super().request(route, **payload)
        if route == 'api/personal/vault-lock':
            expected, = json.loads((self.image.parent / 'expected.json').read_text())['profiles']
            first = self.install('service-basic')
            self.assertEqual(first['action'], 'reuse')
            self.assertEqual(first['profile_id'], expected['profile_id'])
            print('CLI_TO_DESKTOP', first['profile_id'])
            if self.create_second:
                self.second = self.install('service-search')
                self.assertEqual(self.second['action'], 'create')
        return response

    def install(self, name):
        entry = Path('/lab') / (name + '.json')
        return self.request('api/profile-gallery', action='install', id=name, confirm=True,
                            sha256=hashlib.sha256(entry.read_bytes()).hexdigest())

    def test_move(self):
        super().test_move()
        if os.getenv('PWB_TEST_FAT_REFUSAL') or os.environ['PWB_TEST_USB215'] != 'B':
            return
        data = Path(str(self.image) + '.profile/data')
        old = self.image.parent / 'Previous copy'
        old.mkdir()
        database = shutil.copyfile(data / 'proxies.sqlite3', old / 'proxies.sqlite3')
        before = database.read_bytes()
        entry = Path('/lab/service-search.json')
        refused = subprocess.run([self.image, 'profile-gallery', 'install', entry, '--db', old,
                                  '--confirm-sha256', hashlib.sha256(entry.read_bytes()).hexdigest(), '--json'],
                                 capture_output=True, timeout=30)
        self.assertEqual(refused.returncode, 2)
        self.assertIn(b'--db', refused.stderr)
        self.assertIn(b'--print-paths', refused.stderr)
        self.assertFalse(refused.stdout)
        self.assertEqual(list(old.iterdir()), [database])
        self.assertEqual(database.read_bytes(), before)
        print('STALE_DB_REFUSED')

        self.create_second = True
        key = Path('/lab/key').read_text()
        self.desktop(key, hashlib.sha256(key.encode()).hexdigest(), create=False)
        rows = self.command('profile', 'list', '--json')
        self.assertEqual(len(rows), 2)
        saved, = [row for row in rows if row['profile_id'] == self.second['profile_id']]
        self.assertEqual(saved['digest'], json.loads(entry.read_bytes())['profile']['digest'])
        self.assertEqual(database.read_bytes(), before)
        self.assertEqual(list(Path.home().iterdir()), [])
        print('DESKTOP_TO_CLI', saved['profile_id'], saved['digest'])


if __name__ == '__main__':
    unittest.main()
