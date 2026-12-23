"""Reopen a moved profile while its original copy is still writable."""
import os
from pathlib import Path
import shutil
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_profile
from tests.desktop.updates import test_portable_acceptance150 as fixture


class GalleryDestination(unittest.TestCase):
    setUp = fixture.PortableAcceptance.setUp
    launch = fixture.PortableAcceptance.launch

    def test_windows_kit(self):
        self.linux = False
        desktop.write_portable_marker(self.first)
        self.check_move(Path('.'))

    @unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'unprivileged POSIX launcher')
    def test_linux_image(self):
        self.linux = True
        self.image = 'Proxy Workbench.AppImage'
        (self.first / self.image).touch()
        self.mount = self.work / 'mount'
        program = self.mount / 'usr/bin/proxy-workbench'
        program.parent.mkdir(parents=True)
        program.touch()
        self.check_move(Path(self.image + '.profile'))

    def check_move(self, relative):
        old = self.first / relative / 'data'
        new = self.second / relative / 'data'
        self.assertEqual(self.launch(self.first, 'profile', 'list', '--json'), [])
        shutil.copytree(self.first, self.second, dirs_exist_ok=True)
        entry = fixture.ROOT / 'examples/gallery/service-basic.json'
        install = ('profile-gallery', 'install', entry, '--confirm-sha256',
                   fixture.sha(entry.read_bytes()), '--json')
        before = fixture.snapshot(self.work)
        self.launch(self.second, *install, '--db', old, expected=2)
        self.launch(self.second, *install, f'--db={old / db.DB_FILENAME}', expected=2)
        self.assertEqual(fixture.snapshot(self.work), before)
        saved = self.launch(self.second, *install, f'--db={new / db.DB_FILENAME}')['result']
        self.assertEqual(Path(self.launch(self.second)['data']), new)
        row, = self.launch(self.second, 'profile', 'list', '--json')
        self.assertEqual({key: row[key] for key in saved}, saved)
        self.assertEqual(self.launch(self.first, 'profile', 'list', '--json'), [])

    def test_db_arguments(self):
        data = self.first / 'data'
        old = self.second / 'data'
        for verb in (['profile-gallery', 'install'], ['profile-gallery', 'sync'],
                     ['gallery-bundle', 'install'], ['gallery-bundle', 'plan']):
            for args in (['--db', str(old)], [f'--db={old}'], ['--db', str(data), f'--db={data}'],
                         ['--db', str(data / '..' / 'data')], ['--db='], ['--db'], ['--d', str(old)]):
                with self.subTest(verb=verb, args=args), self.assertRaises(ValueError):
                    portable_profile._validate_args(verb + args, data)
            portable_profile._validate_args(verb + ['--db', str(data)], data)
            portable_profile._validate_args(verb + [f'--db={data / db.DB_FILENAME}'], data)
        portable_profile._validate_args(['gallery-bundle', 'install', '--temp'], data)
        portable_profile._validate_args(['profile-gallery', 'export', '--db', str(old)], data)
        portable_profile._validate_args(['research-report', '--db', str(old)], data)
