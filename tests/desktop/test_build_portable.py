"""The Windows portable kit: what is packed, where the marker lands, and what is refused.

Every executable here is a few synthetic bytes with a PE header; nothing is run.
The unpacked folder is handed to ``desktop.resolve_layout`` as a frozen Windows
program, which is the logic the real program uses to pick its data folder.
"""
import hashlib
import json
from pathlib import Path
import stat
import struct
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging'))

import build_portable as bp
import check_download
from proxy_workbench.desktop import host as desktop
from tests.support.offline_guard import offline_network

VERSION = '3.1.0'
KIT, TOP = bp.kit_names(VERSION)


def pe(subsystem, machine=0x8664, filler=b''):
    """The smallest PE header ``package_managers.pe_info`` accepts, plus a body."""
    head = bytearray(0x200)
    head[:2] = b'MZ'
    struct.pack_into('<I', head, 0x3C, 0x80)
    head[0x80:0x84] = b'PE\0\0'
    struct.pack_into('<H', head, 0x84, machine)
    struct.pack_into('<H', head, 0x80 + 0x18, 0x20B)
    struct.pack_into('<H', head, 0x80 + 0x18 + 68, subsystem)
    return bytes(head) + filler


def sha(data):
    return hashlib.sha256(data).hexdigest()


CORE = 'mihomo-windows-amd64-v1.0.0.zip'
COMPONENT = {CORE: b'the archive of other authors', 'mihomo-LICENSE.txt': b'GNU GENERAL PUBLIC LICENSE',
             'mihomo-SOURCE.txt': b'where the source is'}


def pack(target, folder):
    """What `pack_core.pack` leaves behind, without a download."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in COMPONENT.items():
        (folder / name).write_bytes(content)


def pinned(case):
    case.enterContext(mock.patch.object(bp, 'pinned_core', lambda: (CORE, sha(COMPONENT[CORE]))))


def component(case, dist):
    """The network component of a build, synthetic and pinned for one test."""
    pinned(case)
    pack('windows-amd64', dist / bp.CORE_DIR)


class PortableKitTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pw-portable-test-'))).resolve()
        self.dist = self.tmp / 'dist'
        self.dist.mkdir()
        self.gui = pe(2, filler=b'gui body ' * 4000)
        self.cli = pe(3, filler=b'cli body ' * 3000)
        (self.dist / bp.GUI_EXE).write_bytes(self.gui)
        (self.dist / bp.CLI_EXE).write_bytes(self.cli)
        self.manifest = self.write_manifest()
        component(self, self.dist)
        # A build folder that has been used: everything a kit must never carry.
        (self.dist / 'data').mkdir()
        (self.dist / 'data' / 'proxies.sqlite3').write_bytes(b'SQLite format 3\0user rows')
        (self.dist / 'data' / 'desktop-journal.jsonl').write_text('{}\n', encoding='utf-8')
        (self.dist / 'cache').mkdir()
        (self.dist / 'logs').mkdir()
        (self.dist / 'gui-preferences.json').write_text('{"user": true}', encoding='utf-8')
        (self.dist / 'subscription.yaml').write_text('proxies: []\n', encoding='utf-8')
        (self.dist / 'wg0.conf').write_text('[Interface]\nPrivateKey = synthetic\n', encoding='utf-8')
        (self.dist / 'signing.pfx').write_bytes(b'synthetic key material')
        (self.dist / 'mihomo-windows-amd64.exe').write_bytes(pe(3, filler=b'core'))
        (self.dist / desktop.PORTABLE_MARKER_NAME).write_text('{"stale": true}', encoding='utf-8')
        (self.dist / f'{bp.PRODUCT}-{VERSION}-windows-x64-portable.zip').write_bytes(b'scoop zip')
        (self.dist / f'{bp.PRODUCT}-{VERSION}-windows-x64-setup.exe').write_bytes(pe(2))

    def write_manifest(self, **overrides):
        artifacts = [dict(name=bp.GUI_EXE, kind='windows-executable', bytes=len(self.gui), sha256=sha(self.gui),
                          signature=dict(signed=False, kind='unsigned', reason='synthetic')),
                     dict(name=bp.CLI_EXE, kind='windows-executable', bytes=len(self.cli), sha256=sha(self.cli),
                          signature=dict(signed=False, kind='unsigned', reason='synthetic'))]
        payload = dict(schema=1, product='proxy-workbench', version=VERSION, channel='stable',
                       built_at=1765000000.5, artifacts=artifacts,
                       subsystems={bp.GUI_EXE: 'windows-gui', bp.CLI_EXE: 'windows-console'},
                       verified=dict(launched=True, detail={}))
        payload.update(overrides)
        path = self.dist / f'{bp.PRODUCT}-{VERSION}-windows-x64.manifest.json'
        path.write_text(json.dumps(payload), encoding='utf-8')
        return path

    def build(self, out=None, **kwargs):
        out = out or Path(tempfile.mkdtemp(prefix='out-', dir=self.tmp))
        out.mkdir(exist_ok=True)
        return bp.build_kit(self.dist, out=out, cores=kwargs.pop('cores', ()), **kwargs)

    def refused(self, pattern, **kwargs):
        out = self.tmp / 'refused'
        out.mkdir(exist_ok=True)
        with self.assertRaisesRegex(bp.PortableError, pattern):
            bp.build_kit(self.dist, out=out, cores=kwargs.pop('cores', ()), **kwargs)
        self.assertEqual(sorted(path.name for path in out.iterdir()), [], 'a refused build left files behind')

    # ------------------------------------------------------------------
    # the archive
    # ------------------------------------------------------------------

    def test_kit_holds_exactly_the_program_note_marker_and_component_in_one_folder(self):
        result = self.build()
        self.assertEqual(result.path.name, KIT)
        with zipfile.ZipFile(result.path) as archive:
            names = sorted(archive.namelist())
            self.assertEqual(names, sorted(f'{TOP}/{name}' for name in
                                           (*bp.MEMBERS, *COMPONENT)))
            self.assertEqual({name: archive.read(f'{TOP}/{name}') for name in COMPONENT}, COMPONENT)
            self.assertEqual(archive.read(f'{TOP}/{bp.GUI_EXE}'), self.gui)
            self.assertEqual(archive.read(f'{TOP}/{bp.CLI_EXE}'), self.cli)
            marker = json.loads(archive.read(f'{TOP}/{desktop.PORTABLE_MARKER_NAME}'))
            for item in archive.infolist():
                self.assertFalse(stat.S_ISLNK(item.external_attr >> 16))
                self.assertEqual(item.date_time, bp.ZIP_TIME)
        self.assertEqual(marker['product'], 'proxy-workbench')
        self.assertEqual((marker['data'], marker['cache'], marker['logs']), ('data', 'cache', 'logs'))
        lowered = ' '.join(names).lower()
        for leaked in ('sqlite', 'journal', 'preferences', '.yaml', '.conf', '.pfx', 'amd64.exe', 'setup', 'data/'):
            self.assertNotIn(leaked, lowered)
        self.assertEqual(result.as_dict()['executables_signed_per_build_manifest'],
                         {bp.GUI_EXE: False, bp.CLI_EXE: False})
        self.assertFalse(result.as_dict()['archive_signed'])

    def test_checksum_is_reproducible_and_readable_by_the_download_check(self):
        first = self.build(self.tmp / 'one')
        second = self.build(self.tmp / 'two')
        self.assertEqual(first.sha256, second.sha256)
        self.assertEqual(first.path.read_bytes(), second.path.read_bytes())
        self.assertEqual(first.sha256, desktop.sha256_file(first.path))
        self.assertEqual(first.checksum_file.read_text(encoding='ascii'), f'{first.sha256}  {KIT}\n')
        self.assertTrue(check_download.check_download(first.path)['ok'])
        first.path.write_bytes(first.path.read_bytes() + b'x')
        self.assertEqual(check_download.check_download(first.path)['code'], 'mismatch')

    def test_verify_reports_members_and_compares_with_the_build(self):
        result = self.build()
        report = bp.verify_kit(result.path, expected={bp.GUI_EXE: sha(self.gui), bp.CLI_EXE: sha(self.cli)})
        self.assertTrue(report['ok'], report['problem'])
        self.assertEqual(report['sha256'], result.sha256)
        self.assertEqual(report['members'][bp.GUI_EXE]['sha256'], sha(self.gui))
        other = bp.verify_kit(result.path, expected={bp.GUI_EXE: '0' * 64})
        self.assertFalse(other['ok'])
        self.assertIn('differs from the verified build', other['problem'])

    # ------------------------------------------------------------------
    # unpacked: the real data-folder choice
    # ------------------------------------------------------------------

    def test_unpacked_kit_keeps_data_next_to_the_program(self):
        result = self.build()
        unit = bp.extract_kit(result.path, self.tmp / 'stick')
        self.assertEqual(sorted(path.name for path in unit.iterdir()),
                         sorted([*bp.MEMBERS, *COMPONENT]))
        program = unit / bp.GUI_EXE
        self.assertEqual(desktop.portable_root(program), unit)
        self.assertTrue(desktop.is_portable(unit))
        home = self.tmp / 'home'
        layout = desktop.resolve_layout({}, frozen_=True, executable=program, platform='win32', home=home)
        self.assertEqual(layout.mode, 'portable')
        self.assertEqual((layout.data, layout.cache, layout.logs), (unit / 'data', unit / 'cache', unit / 'logs'))
        desktop.ensure_layout(layout)
        self.assertTrue((unit / 'data').is_dir())
        self.assertFalse(home.exists(), 'portable mode touched the per-user folders')
        # The CLI sits in the same folder and makes the same choice.
        cli = desktop.resolve_layout({}, frozen_=True, executable=unit / bp.CLI_EXE, platform='win32', home=home)
        self.assertEqual(cli.data, layout.data)
        # An explicit data path still wins over the marker.
        override = desktop.resolve_layout({desktop.DATA_ENV: str(self.tmp / 'elsewhere')}, frozen_=True,
                                          executable=program, platform='win32', home=home)
        self.assertEqual(override.mode, 'environment')
        # Without the marker the same folder is an ordinary installed build.
        (unit / desktop.PORTABLE_MARKER_NAME).unlink()
        plain = desktop.resolve_layout({'LOCALAPPDATA': str(home / 'Local')}, frozen_=True,
                                       executable=program, platform='win32', home=home)
        self.assertEqual(plain.mode, 'per-user')
        self.assertEqual(plain.data, home / 'Local' / 'proxy-workbench')

    def test_a_standard_unzip_gives_the_same_folder(self):
        result = self.build()
        target = self.tmp / 'plain-unzip'
        with zipfile.ZipFile(result.path) as archive:
            archive.extractall(target)
        self.assertEqual([path.name for path in target.iterdir()], [TOP])
        layout = desktop.resolve_layout({}, frozen_=True, executable=target / TOP / bp.GUI_EXE,
                                        platform='win32', home=self.tmp / 'home')
        self.assertEqual(layout.mode, 'portable')
        self.assertEqual(layout.data, target / TOP / 'data')

    def test_extract_refuses_a_folder_that_is_not_empty_or_is_a_link(self):
        result = self.build()
        busy = self.tmp / 'busy'
        busy.mkdir()
        (busy / 'keep.txt').write_text('mine', encoding='utf-8')
        with self.assertRaisesRegex(bp.PortableError, 'not empty'):
            bp.extract_kit(result.path, busy)
        self.assertEqual((busy / 'keep.txt').read_text(encoding='utf-8'), 'mine')
        real = self.tmp / 'real'
        real.mkdir()
        link = self.tmp / 'link'
        link.symlink_to(real, target_is_directory=True)
        with self.assertRaisesRegex(bp.PortableError, 'is a link'):
            bp.extract_kit(result.path, link)
        self.assertEqual(list(real.iterdir()), [])

    # ------------------------------------------------------------------
    # input that is not a verified build
    # ------------------------------------------------------------------

    def test_refuses_an_unverified_or_incomplete_build(self):
        self.write_manifest(verified=dict(launched=False))
        self.refused('was not verified')
        self.write_manifest(subsystems={bp.GUI_EXE: 'windows-console', bp.CLI_EXE: 'windows-console'})
        self.refused('windowed GUI')
        self.write_manifest(version='../3.1.0')
        self.refused('invalid version')
        self.write_manifest()
        (self.dist / bp.CLI_EXE).unlink()
        self.refused('missing')

    def test_refuses_executables_changed_after_verification(self):
        (self.dist / bp.GUI_EXE).write_bytes(self.gui + b'tampered')
        self.refused('not the file the build verified')

    def test_refuses_a_program_with_the_wrong_header(self):
        self.gui = pe(3, filler=b'gui body')
        (self.dist / bp.GUI_EXE).write_bytes(self.gui)
        self.write_manifest()
        self.refused('not an x64 windows-gui program')
        self.gui = pe(2, machine=0x14C, filler=b'gui body')
        (self.dist / bp.GUI_EXE).write_bytes(self.gui)
        self.write_manifest()
        self.refused('not an x64 windows-gui program')

    def test_refuses_a_pinned_external_core_in_place_of_the_program(self):
        self.refused('external core', cores={sha(self.cli)})
        self.assertTrue(bp.pinned_core_digests(), 'vpn-cores.json pins were not read')

    def test_refuses_symlinked_inputs(self):
        real = self.tmp / 'elsewhere.exe'
        real.write_bytes(self.gui)
        (self.dist / bp.GUI_EXE).unlink()
        (self.dist / bp.GUI_EXE).symlink_to(real)
        self.refused('regular file')
        link = self.tmp / 'dist-link'
        link.symlink_to(self.dist, target_is_directory=True)
        with self.assertRaisesRegex(bp.PortableError, 'not a link'):
            bp.build_kit(link, out=self.tmp)

    def test_refuses_an_ambiguous_manifest(self):
        (self.dist / f'{bp.PRODUCT}-9.9.9-windows-x64.manifest.json').write_text('{}', encoding='utf-8')
        out = self.tmp / 'out'
        out.mkdir()
        with self.assertRaisesRegex(bp.PortableError, 'exactly one'):
            bp.build_kit(self.dist, out=out, cores=())
        self.assertTrue(bp.build_kit(self.dist, out=out, cores=(), manifest=self.manifest).path.is_file())

    # ------------------------------------------------------------------
    # output: nothing replaced, nothing followed
    # ------------------------------------------------------------------

    def test_never_overwrites_an_existing_kit_or_checksum(self):
        out = self.tmp / 'out'
        out.mkdir()
        for name in (KIT, f'{KIT}.sha256'):
            existing = out / name
            existing.write_bytes(b'previous release')
            with self.assertRaisesRegex(bp.PortableError, 'already exists'):
                bp.build_kit(self.dist, out=out, cores=())
            self.assertEqual(existing.read_bytes(), b'previous release')
            self.assertEqual(sorted(path.name for path in out.iterdir()), [name])
            existing.unlink()

    def test_never_writes_through_a_link(self):
        out = self.tmp / 'out'
        out.mkdir()
        victim = self.tmp / 'victim.txt'
        victim.write_text('untouched', encoding='utf-8')
        (out / KIT).symlink_to(victim)
        with self.assertRaisesRegex(bp.PortableError, 'already exists'):
            bp.build_kit(self.dist, out=out, cores=())
        self.assertEqual(victim.read_text(encoding='utf-8'), 'untouched')
        linked_out = self.tmp / 'out-link'
        linked_out.symlink_to(self.tmp / 'refused-target', target_is_directory=True)
        with self.assertRaisesRegex(bp.PortableError, 'not a link'):
            bp.build_kit(self.dist, out=linked_out, cores=())

    def test_a_failure_while_publishing_leaves_nothing_behind(self):
        out = self.tmp / 'out'
        out.mkdir()
        real = bp._publish

        def fail_on_checksum(temporary, final):
            if str(final).endswith('.sha256'):
                raise bp.PortableError('synthetic failure')
            real(temporary, final)

        with mock.patch.object(bp, '_publish', fail_on_checksum):
            with self.assertRaisesRegex(bp.PortableError, 'synthetic failure'):
                bp.build_kit(self.dist, out=out, cores=())
        self.assertEqual(list(out.iterdir()), [])

    # ------------------------------------------------------------------
    # archives a user might be handed
    # ------------------------------------------------------------------

    def forged(self, mutate):
        """Rewrite a good kit's members through ``mutate(list) -> list`` of (ZipInfo, bytes)."""
        good = self.build()
        with zipfile.ZipFile(good.path) as archive:
            members = [(item, archive.read(item)) for item in archive.infolist()]
        bad = Path(tempfile.mkdtemp(prefix='forged-', dir=self.tmp)) / KIT
        with zipfile.ZipFile(bad, 'w', zipfile.ZIP_DEFLATED) as archive:
            for item, data in mutate(members):
                archive.writestr(item, data)
        return bad

    def assert_rejected(self, path, pattern):
        report = bp.verify_kit(path)
        self.assertFalse(report['ok'])
        self.assertRegex(report['problem'], pattern)
        target = Path(tempfile.mkdtemp(prefix='unpack-', dir=self.tmp))
        with self.assertRaisesRegex(bp.PortableError, 'refusing to unpack'):
            bp.extract_kit(path, target)
        self.assertFalse(target.exists() and any(target.iterdir()))

    def rename(self, members, old, new):
        out = []
        for item, data in members:
            if item.filename == old:
                item = bp._zip_info(new, bp.TEXT_MODE)
            out.append((item, data))
        return out

    def test_rejects_extra_user_data(self):
        def add(members):
            return members[1:] + [(bp._zip_info(f'{TOP}/proxies.sqlite3', bp.TEXT_MODE), b'rows')]
        self.assert_rejected(self.forged(add), 'exactly')

        def nested(members):
            return members + [(bp._zip_info(f'{TOP}/data/proxies.sqlite3', bp.TEXT_MODE), b'rows')]
        self.assert_rejected(self.forged(nested), 'at most 7 files')

    def test_the_component_is_complete_and_pinned_or_the_kit_is_an_old_one(self):
        def without(*gone):
            return self.forged(lambda members: [row for row in members if row[0].filename.split('/')[1] not in gone])
        self.assertTrue(bp.verify_kit(without(*COMPONENT))['ok'], 'a kit of 3.3.3 has no component')
        for name in COMPONENT:
            self.assert_rejected(without(name), 'archive with its licence')
        archive = f'{TOP}/{CORE}'
        self.assert_rejected(self.forged(lambda members: [
            (item, b'changed' if item.filename == archive else data) for item, data in members]), 'not the pinned archive')
        self.assert_rejected(self.forged(lambda members: self.rename(members, archive, f'{TOP}/mihomo.exe')), 'archive with')
        # A kit of another version has another archive, and the trusted checksum of the whole kit covers it.
        self.assertTrue(bp.verify_kit(self.forged(lambda members: self.rename(
            members, archive, f'{TOP}/mihomo-windows-amd64-v0.9.0.zip')))['ok'])

    def test_a_build_without_the_right_component_is_refused(self):
        folder = self.dist / bp.CORE_DIR
        (folder / CORE).write_bytes(b'something else')
        self.refused('not the pinned archive')
        (folder / CORE).rename(folder / 'mihomo-windows-amd64-v0.9.0.zip')
        self.refused('must hold mihomo-windows-amd64-v1.0.0.zip')
        (folder / 'mihomo-windows-amd64-v0.9.0.zip').rename(folder / CORE)
        (folder / 'mihomo-LICENSE.txt').unlink()
        self.refused('its licence')
        for path in folder.iterdir():
            path.unlink()
        folder.rmdir()
        self.refused('network component must be an existing folder')

    def test_the_pin_of_this_version_names_a_windows_archive(self):
        mock.patch.stopall()
        import importlib
        real = importlib.util.spec_from_file_location('fresh_build_portable', bp.__file__)
        module = importlib.util.module_from_spec(real)
        sys.modules[real.name] = module
        self.addCleanup(sys.modules.pop, real.name)
        real.loader.exec_module(module)
        name, digest = module.pinned_core()
        self.assertRegex(name, r'^mihomo-windows-amd64-v[0-9.]+\.zip$')
        self.assertIn(digest, module.pinned_core_digests())

    def test_an_update_in_place_takes_the_old_component_away(self):
        target = self.tmp / 'stick'
        first = self.build()
        bp.install_kit(first.path, target, sha256=first.sha256)
        self.assertEqual({path.name for path in target.iterdir()}, {*bp.MEMBERS, *COMPONENT, bp.INSTALL_RECEIPT})
        (target / 'data').mkdir()
        (target / CORE).rename(target / 'mihomo-windows-amd64-v0.9.0.zip')
        bp.install_kit(first.path, target, sha256=first.sha256, update=True)
        self.assertEqual({path.name for path in target.iterdir()},
                         {*bp.MEMBERS, *COMPONENT, bp.INSTALL_RECEIPT, 'data'})
        # A failure in the last step brings every old file back.
        (target / CORE).rename(target / 'mihomo-windows-amd64-v0.9.0.zip')
        before = {path.name: path.read_bytes() for path in target.iterdir() if path.is_file()}
        with mock.patch.object(bp, '_hash_regular', side_effect=[first.sha256, first.sha256, 'wrong']), \
                self.assertRaisesRegex(bp.PortableError, 'verified bytes'):
            bp.install_kit(first.path, target, sha256=first.sha256, update=True)
        self.assertEqual({path.name: path.read_bytes() for path in target.iterdir() if path.is_file()}, before)

    def test_rejects_a_marker_in_the_wrong_place(self):
        marker = f'{TOP}/{desktop.PORTABLE_MARKER_NAME}'
        self.assert_rejected(self.forged(lambda m: self.rename(m, marker, f'{TOP}/data/x.json')),
                             'directly inside')
        self.assert_rejected(self.forged(lambda m: self.rename(m, marker, desktop.PORTABLE_MARKER_NAME)),
                             'directly inside')
        self.assert_rejected(self.forged(lambda m: self.rename(m, marker, f'other/{desktop.PORTABLE_MARKER_NAME}')),
                             'one folder')

    def test_rejects_path_traversal_and_platform_tricks(self):
        readme = f'{TOP}/{bp.PORTABLE_README}'
        for name in (f'{TOP}/../escape.txt', f'/{TOP}/x', f'{TOP}\\..\\x', f'C:/{TOP}/x', f'{TOP}/a/../b',
                     f'{TOP}/ x'):
            self.assert_rejected(self.forged(lambda m, name=name: self.rename(m, readme, name)),
                                 'unsafe member name|not a file directly inside')

    def test_rejects_links_duplicates_and_encryption(self):
        readme = f'{TOP}/{bp.PORTABLE_README}'

        def link(members):
            out = []
            for item, data in members:
                if item.filename == readme:
                    item.external_attr = (stat.S_IFLNK | 0o777) << 16
                out.append((item, data))
            return out
        self.assert_rejected(self.forged(link), 'plain')

        def duplicate(members):
            return self.rename(members, readme, f'{TOP}/{bp.GUI_EXE.upper()}')
        self.assert_rejected(self.forged(duplicate), 'twice')

        good = self.build(self.tmp / 'enc')
        raw = bytearray(good.path.read_bytes())
        # Set the "encrypted" bit in every central directory header.
        offset = raw.find(b'PK\x01\x02')
        while offset != -1:
            struct.pack_into('<H', raw, offset + 8, struct.unpack_from('<H', raw, offset + 8)[0] | 1)
            offset = raw.find(b'PK\x01\x02', offset + 4)
        encrypted = self.tmp / 'enc2' / KIT
        encrypted.parent.mkdir()
        encrypted.write_bytes(bytes(raw))
        self.assert_rejected(encrypted, 'unencrypted')

    def test_rejects_a_foreign_marker_and_a_wrong_program(self):
        marker = f'{TOP}/{desktop.PORTABLE_MARKER_NAME}'

        def foreign(members):
            return [(item, json.dumps(dict(schema=1, product='proxy-workbench', data='C:/Users',
                                           cache='cache', logs='logs')).encode() if item.filename == marker else data)
                    for item, data in members]
        self.assert_rejected(self.forged(foreign), 'portable marker')

        def swapped(members):
            return [(item, pe(3) if item.filename.endswith(bp.GUI_EXE) else data) for item, data in members]
        self.assert_rejected(self.forged(swapped), 'windows-gui')

    def test_rejects_a_renamed_kit_and_oversized_members(self):
        good = self.build()
        renamed = self.tmp / 'renamed' / f'{bp.PRODUCT}-9.9.9-windows-x64-portable-kit.zip'
        renamed.parent.mkdir()
        renamed.write_bytes(good.path.read_bytes())
        self.assert_rejected(renamed, 'does not match')
        with mock.patch.object(bp, 'MAX_MEMBER_BYTES', 1024):
            self.assert_rejected(good.path, 'too large')
        not_zip = self.tmp / 'bad' / KIT
        not_zip.parent.mkdir()
        not_zip.write_bytes(b'not a zip at all')
        self.assert_rejected(not_zip, 'ZIP')

    def test_command_line(self):
        out = self.tmp / 'cli-out'
        out.mkdir()
        with mock.patch('sys.stdout'):
            self.assertEqual(bp.main(['build', '--dist', str(self.dist), '--out', str(out)]), 0)
            self.assertEqual(bp.main(['verify', str(out / KIT), '--manifest', str(self.manifest)]), 0)
        with mock.patch('sys.stderr'):
            self.assertEqual(bp.main(['build', '--dist', str(self.dist), '--out', str(out)]), 2)
        (out / KIT).write_bytes(b'broken')
        with mock.patch('sys.stdout'):
            self.assertEqual(bp.main(['verify', str(out / KIT)]), 1)


if __name__ == '__main__':
    unittest.main()
