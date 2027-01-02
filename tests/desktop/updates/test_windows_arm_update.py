"""A computer with an ARM processor gets the programs that are made for it, and the x64 ones where a place has no others."""
import hashlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.delivery import release_provenance as origin
from proxy_workbench.desktop.updates import self_install as install, self_release as release, self_update
from proxy_workbench.unblock.sharing import trip_kit
from proxy_workbench.vpn import distribution

NEW = '4.9.0'
ARM, X64 = (f'proxy-workbench-{NEW}-windows-{arch}-setup.exe' for arch in ('arm64', 'x64'))


class Copies(unittest.TestCase):
    def found(self, machine, *files, running='win-amd64'):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp).resolve()
            for name in (install.GUI, *files):
                (folder / name).write_bytes(b'')
            with (patch.object(install, 'sys', SimpleNamespace(platform='win32', executable=str(folder / install.GUI))),
                  patch.object(install.desktop, 'frozen', return_value=True),
                  patch.object(install.sysconfig, 'get_platform', return_value=running),
                  patch.object(distribution, '_windows_machine', return_value=machine)):
                return install.detect()

    def test_the_processor_and_not_the_running_copy_decides(self):
        for machine, setup, archive in (('amd64', [X64], ['x64']), (None, [X64], ['x64']),
                                        ('arm64', [ARM, X64], ['arm64', 'x64'])):
            with self.subTest(machine=machine):
                place = self.found(machine, 'unins000.exe')
                self.assertEqual((place.kind, place.files(NEW)), ('windows-setup', setup))
                place = self.found(machine)
                self.assertEqual((place.kind, place.files(NEW)), (
                    'windows-portable', [f'proxy-workbench-{NEW}-windows-{arch}-portable.zip' for arch in archive]))

    def test_a_copy_on_a_stick_keeps_its_processor(self):
        """It was updated on a laptop with ARM, and the next computer with an ordinary processor could not open it."""
        mark = install.desktop.PORTABLE_MARKER_NAME
        for machine, running, archive in (('arm64', 'win-amd64', ['x64']), ('amd64', 'win-amd64', ['x64']),
                                          ('arm64', 'win-arm64', ['arm64', 'x64'])):
            with self.subTest(machine=machine, running=running):
                place = self.found(machine, mark, running=running)
                self.assertEqual((place.kind, place.files(NEW)), (
                    'windows-portable', [f'proxy-workbench-{NEW}-windows-{arch}-portable.zip' for arch in archive]))

    def test_every_name_belongs_to_a_release_and_other_systems_have_one(self):
        place = self.found('arm64', 'unins000.exe')
        self.assertLessEqual(set(place.files(NEW)), origin.asset_names('v' + NEW))
        self.assertEqual(install.Installation('appimage', Path('x'), 'linux-arm64.AppImage').files(NEW),
                         [f'proxy-workbench-{NEW}-linux-arm64.AppImage'])
        self.assertEqual(install.Installation('pip').files(NEW), [])
        for name in trip_kit.PLATFORMS.values():
            self.assertIn(name.format(v='4.8.0'), origin.asset_names('v4.8.0'))


class Source:
    """The answers of a release or of a spare place."""

    def __init__(self, *names, signed=None):
        self.sums = {name: hashlib.sha256(name.encode()).hexdigest() for name in names}
        self.allowed, self.fetched = signed, []

    def digests(self, version, proxy=None):
        return self.sums

    def signed(self, version, name, digest, proxy=None):
        if self.allowed is not None and name not in self.allowed:
            raise release.Problem('not_signed')

    def fetch(self, version, name, digest, folder, **options):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(name.encode())
        self.fetched.append(name)
        return folder / name


class Choice(unittest.TestCase):
    def fetched(self, *names, signed=None, files=('windows-arm64-setup.exe', 'windows-x64-setup.exe')):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve()
            (home / install.GUI).write_bytes(b'')
            source = Source(*names, signed=signed)
            updater = self_update.SelfUpdate(home / 'data', home / 'cache', source=source, current='4.8.0',
                                             place=install.Installation('windows-setup', home / install.GUI, *files))
            try:
                (home / 'data').mkdir(exist_ok=True)
                updater._fetch(NEW, None)
                self.assertEqual(updater.status()['version'] or NEW, NEW)
                self.assertEqual(updater._state['ready']['file'], source.fetched[-1])
            finally:
                updater.close()
            return source.fetched

    def test_the_best_file_that_the_place_really_has(self):
        self.assertEqual(self.fetched(ARM, X64), [ARM])
        self.assertEqual(self.fetched(X64), [X64])
        # A signed catalog without the file for ARM: the signature is wanted all the same.
        self.assertEqual(self.fetched(ARM, X64, signed={X64}), [X64])
        self.assertEqual(self.fetched(ARM, X64, signed={ARM}), [ARM])
        for names, signed, code in (((), None, 'not_ready'), ((ARM, X64), set(), 'not_signed')):
            with self.assertRaises(release.Problem) as caught:
                self.fetched(*names, signed=signed)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(release.Problem) as caught:      # An x64 computer never takes the other one.
            self.fetched(ARM, files=('windows-x64-setup.exe',))
        self.assertEqual(caught.exception.code, 'not_ready')


if __name__ == '__main__':
    unittest.main()
