"""Installing and updating a portable folder from an archive that already exists.

Everything is synthetic: the programs are a PE header plus filler bytes, the
archives are built in a temporary folder on the internal disk, nothing is run
and nothing leaves the machine.  The installed folder is handed to
``desktop.resolve_layout`` as a frozen Windows program to show where data goes.
"""
import io
import json
import os
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'packaging'))

import build_portable as bp
from proxy_workbench.desktop import host as desktop
from tests.support.offline_guard import offline_network
from tests.desktop.test_build_portable import COMPONENT, component, pe, sha

MARKER = desktop.PORTABLE_MARKER_NAME
PROGRAM = sorted([*bp.MEMBERS, *COMPONENT, bp.INSTALL_RECEIPT])


def snapshot(folder):
    """Every entry under ``folder``: kind and content (or link target), without following links."""
    found = {}
    for current, dirs, files in os.walk(folder, followlinks=False):
        for name in dirs + files:
            path = Path(current) / name
            info = os.lstat(path)
            key = str(path.relative_to(folder))
            if stat.S_ISLNK(info.st_mode):
                found[key] = ('link', os.readlink(path))
            elif stat.S_ISDIR(info.st_mode):
                found[key] = ('dir', None)
            else:
                found[key] = ('file', path.read_bytes(), info.st_mtime_ns)
    return found


class PortableInstallTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='pw-install-test-'))).resolve()

    # ------------------------------------------------------------------
    # synthetic releases
    # ------------------------------------------------------------------

    def programs(self, version):
        return (pe(2, filler=f'gui {version} '.encode() * 900), pe(3, filler=f'cli {version} '.encode() * 700))

    def kit(self, version='3.1.0'):
        gui, cli = self.programs(version)
        dist = self.tmp / f'dist-{version}'
        dist.mkdir()
        (dist / bp.GUI_EXE).write_bytes(gui)
        (dist / bp.CLI_EXE).write_bytes(cli)
        artifacts = [dict(name=bp.GUI_EXE, bytes=len(gui), sha256=sha(gui)),
                     dict(name=bp.CLI_EXE, bytes=len(cli), sha256=sha(cli))]
        manifest = dist / f'{bp.PRODUCT}-{version}-windows-x64.manifest.json'
        manifest.write_text(json.dumps(dict(
            schema=1, product=bp.PRODUCT, version=version, built_at=1765000000, artifacts=artifacts,
            subsystems={bp.GUI_EXE: 'windows-gui', bp.CLI_EXE: 'windows-console'},
            verified=dict(launched=True))), encoding='utf-8')
        out = self.tmp / f'kit-{version}'
        out.mkdir()
        component(self, dist)
        result = bp.build_kit(dist, out=out, cores=())
        return result.path, result.sha256, manifest

    def legacy(self, version='3.0.0', members=None):
        """The older Scoop ``-portable.zip``: two programs and the opt-in note at the root.

        Without ``members`` it is made the way ``build_windows.make_portable_zip``
        makes it, with ``shutil.make_archive`` over a staging folder.
        """
        folder = Path(tempfile.mkdtemp(prefix='legacy-', dir=self.tmp))
        path = folder / f'{bp.PRODUCT}-{version}-windows-x64-portable.zip'
        if members is None:
            gui, cli = self.programs(version)
            staging = folder / 'staging'
            staging.mkdir()
            (staging / bp.GUI_EXE).write_bytes(gui)
            (staging / bp.CLI_EXE).write_bytes(cli)
            (staging / bp.PORTABLE_README).write_text('Portable mode is opt-in.\n', encoding='utf-8')
            shutil.make_archive(str(path.with_suffix('')), 'zip', root_dir=staging)
            return path, desktop.sha256_file(path)
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, data in members:
                if not isinstance(name, zipfile.ZipInfo):
                    name = zipfile.ZipInfo(name)
                    name.external_attr = (stat.S_IFREG | 0o644) << 16
                archive.writestr(name, data)
        return path, desktop.sha256_file(path)

    def installed(self, version='3.0.0', name='stick'):
        """A portable folder in use: an older kit installed, then data written by the program."""
        path, digest, _ = self.kit(version)
        target = self.tmp / name
        bp.install_kit(path, target, sha256=digest)
        (target / 'data').mkdir()
        (target / 'data' / 'proxies.sqlite3').write_bytes(b'SQLite format 3\0user rows')
        (target / 'data' / 'profiles').mkdir()
        (target / 'data' / 'profiles' / 'wg0.conf').write_text('[Interface]\nPrivateKey = synthetic\n')
        (target / 'cache').mkdir()
        (target / 'cache' / 'geo.bin').write_bytes(b'cache')
        (target / 'logs').mkdir()
        (target / 'logs' / 'desktop.log').write_text('started\n')
        return target

    def refused(self, pattern, archive, target, digest, **kwargs):
        before = snapshot(target) if target.exists() else None
        with self.assertRaisesRegex(bp.PortableError, pattern):
            bp.install_kit(archive, target, sha256=digest, **kwargs)
        if before is None:
            self.assertFalse(os.path.lexists(target), 'a refused install created the folder')
        else:
            self.assertEqual(snapshot(target), before, 'a refused install changed the folder')

    # ------------------------------------------------------------------
    # fresh install
    # ------------------------------------------------------------------

    def test_fresh_install_into_a_new_folder_keeps_data_next_to_the_program(self):
        path, digest, _ = self.kit()
        target = self.tmp / 'stick'
        plan = bp.install_kit(path, target, sha256=digest.upper())
        self.assertEqual((plan['action'], plan['version'], plan['format'], plan['marker']),
                         ('install', '3.1.0', 'kit', 'installed'))
        self.assertEqual(sorted(p.name for p in target.iterdir()), PROGRAM)
        gui, cli = self.programs('3.1.0')
        self.assertEqual((target / bp.GUI_EXE).read_bytes(), gui)
        self.assertEqual((target / bp.CLI_EXE).read_bytes(), cli)
        receipt = json.loads((target / bp.INSTALL_RECEIPT).read_text(encoding='utf-8'))
        self.assertEqual((receipt['version'], receipt['archive_sha256'], receipt['format']), ('3.1.0', digest, 'kit'))
        self.assertEqual(receipt['files'][bp.GUI_EXE]['sha256'], sha(gui))
        layout = desktop.resolve_layout({}, frozen_=True, executable=target / bp.GUI_EXE, platform='win32',
                                        home=self.tmp / 'home')
        self.assertEqual((layout.mode, layout.data), ('portable', target / 'data'))

    def test_fresh_install_accepts_an_existing_empty_folder_and_needs_an_existing_parent(self):
        path, digest, _ = self.kit()
        empty = self.tmp / 'empty'
        empty.mkdir()
        bp.install_kit(path, empty, sha256=digest)
        self.assertEqual(sorted(p.name for p in empty.iterdir()), PROGRAM)
        self.refused('parent folder', path, self.tmp / 'missing' / 'stick', digest)

    def test_dry_run_checks_everything_and_writes_nothing(self):
        path, digest, _ = self.kit()
        target = self.tmp / 'stick'
        plan = bp.install_kit(path, target, sha256=digest, dry_run=True)
        self.assertTrue(plan['dry_run'])
        self.assertEqual(plan['written'], sorted([bp.CLI_EXE, bp.GUI_EXE, bp.PORTABLE_README, MARKER, *COMPONENT,
                                                  bp.INSTALL_RECEIPT]))
        self.assertFalse(target.exists())
        self.refused('trusted SHA-256', path, target, '0' * 64, dry_run=True)

    # ------------------------------------------------------------------
    # the trusted hash and the archive content
    # ------------------------------------------------------------------

    def test_a_wrong_trusted_hash_refuses_before_the_archive_is_opened(self):
        path, digest, _ = self.kit()
        target = self.tmp / 'stick'
        with mock.patch.object(bp, 'verify_kit') as verify:
            self.refused('does not match the trusted SHA-256', path, target, '1' * 64)
        verify.assert_not_called()
        for bad in ('', 'abc', digest[:-1] + 'g', digest + '0'):
            self.refused('64 hexadecimal', path, target, bad)

    def test_a_forged_archive_with_its_own_hash_is_still_refused(self):
        path, _, manifest = self.kit()
        with zipfile.ZipFile(path) as archive:
            items = [(item, archive.read(item)) for item in archive.infolist()]
        forged = self.tmp / 'forged' / path.name
        forged.parent.mkdir()
        with zipfile.ZipFile(forged, 'w', zipfile.ZIP_DEFLATED) as archive:
            for item, data in items:
                archive.writestr(item, pe(3) if item.filename.endswith(bp.GUI_EXE) else data)
            archive.writestr(f'{item.filename.split("/")[0]}/../escape.txt', b'x')
        self.refused('at most 7 files', forged, self.tmp / 'stick', desktop.sha256_file(forged))

    def test_manifest_comparison_rejects_other_programs(self):
        path, digest, _ = self.kit('3.1.0')
        expected = {bp.GUI_EXE: sha(b'another build'), bp.CLI_EXE: sha(b'another build')}
        self.refused('differs from the verified build', path, self.tmp / 'stick', digest, expected=expected)

    def test_refuses_a_linked_or_unknown_archive(self):
        path, digest, _ = self.kit()
        link = self.tmp / 'links' / path.name
        link.parent.mkdir()
        link.symlink_to(path)
        self.refused('regular file', link, self.tmp / 'stick', digest)
        renamed = self.tmp / 'links' / 'download.zip'
        renamed.write_bytes(path.read_bytes())
        self.refused('neither a portable kit', renamed, self.tmp / 'stick', digest)

    # ------------------------------------------------------------------
    # update in place
    # ------------------------------------------------------------------

    def test_update_replaces_only_the_program_and_keeps_data_and_marker(self):
        target = self.installed('3.0.0')
        marker = (target / MARKER).read_bytes()
        data = {key: value for key, value in snapshot(target).items()
                if key.split(os.sep)[0] in bp.DATA_DIRS}
        path, digest, _ = self.kit('3.1.0')
        plan = bp.install_kit(path, target, sha256=digest, update=True)
        self.assertEqual((plan['action'], plan['previous_version'], plan['version'], plan['marker']),
                         ('update', '3.0.0', '3.1.0', 'kept'))
        self.assertEqual(plan['data_folders_kept'], ['cache', 'data', 'logs'])
        self.assertNotIn(MARKER, plan['written'])
        after = snapshot(target)
        self.assertEqual({key: value for key, value in after.items() if key.split(os.sep)[0] in bp.DATA_DIRS}, data)
        self.assertEqual((target / MARKER).read_bytes(), marker)
        self.assertEqual((target / bp.GUI_EXE).read_bytes(), self.programs('3.1.0')[0])
        self.assertEqual(json.loads((target / bp.INSTALL_RECEIPT).read_text())['version'], '3.1.0')
        self.assertEqual(sorted(p.name for p in target.iterdir()), sorted(PROGRAM + list(bp.DATA_DIRS)))

    def test_update_uses_lstat_identity_when_scandir_stat_omits_inode(self):
        """Windows DirEntry.stat(follow_symlinks=False) returns st_dev=0 and st_ino=0."""
        target = self.installed('3.0.0')
        path, digest, _ = self.kit('3.1.0')
        real_scandir = os.scandir

        class _WindowsLikeEntry:
            def __init__(self, entry):
                self._entry = entry
                self.name = entry.name
                self.path = entry.path

            def stat(self, *, follow_symlinks=True):
                info = self._entry.stat(follow_symlinks=follow_symlinks)
                fields = list(info)
                fields[1] = 0  # st_ino
                fields[2] = 0  # st_dev
                return os.stat_result(fields)

        class _ScandirContext:
            def __init__(self, directory):
                self._ctx = real_scandir(directory)

            def __enter__(self):
                return [_WindowsLikeEntry(entry) for entry in self._ctx.__enter__()]

            def __exit__(self, *exc):
                return self._ctx.__exit__(*exc)

        with mock.patch.object(bp.os, 'scandir', _ScandirContext):
            plan = bp.install_kit(path, target, sha256=digest, update=True)
        self.assertEqual((plan['action'], plan['previous_version'], plan['version']), ('update', '3.0.0', '3.1.0'))
        self.assertEqual((target / bp.GUI_EXE).read_bytes(), self.programs('3.1.0')[0])

    def test_update_keeps_a_deliberately_deleted_marker_deleted(self):
        target = self.installed('3.0.0')
        (target / MARKER).unlink()
        path, digest, _ = self.kit('3.1.0')
        plan = bp.install_kit(path, target, sha256=digest, update=True)
        self.assertEqual(plan['marker'], 'absent')
        self.assertFalse((target / MARKER).exists())

    def test_update_refuses_without_writing(self):
        target = self.installed('3.0.0')
        path, digest, _ = self.kit('3.1.0')
        self.refused('pass --update', path, target, digest)
        self.refused('no portable installation', path, self.tmp / 'new', digest, update=True)
        (self.tmp / 'blank').mkdir()
        self.refused('no portable installation', path, self.tmp / 'blank', digest, update=True)

        (target / 'notes.txt').write_text('mine')
        self.refused("unexpected entry 'notes.txt'", path, target, digest, update=True)
        (target / 'notes.txt').unlink()

        (target / 'backup').mkdir()
        self.refused("unexpected entry 'backup'", path, target, digest, update=True)
        (target / 'backup').rmdir()

        leftover = target / f'{bp.STAGE_PREFIX}abc-{bp.GUI_EXE}'
        leftover.write_bytes(b'partial')
        self.refused('interrupted install', path, target, digest, update=True)
        leftover.unlink()

        (target / MARKER).write_text(json.dumps(dict(schema=1, product=bp.PRODUCT, data='C:/Users',
                                                     cache='cache', logs='logs')))
        self.refused('portable marker', path, target, digest, update=True)

    def test_update_refuses_links_in_the_folder(self):
        target = self.installed('3.0.0')
        path, digest, _ = self.kit('3.1.0')
        outside = self.tmp / 'outside'
        outside.mkdir()
        (outside / 'victim.txt').write_text('untouched')
        os.rename(target / 'logs', self.tmp / 'logs-moved')
        (target / 'logs').symlink_to(outside, target_is_directory=True)
        self.refused('logs .* is a link', path, target, digest, update=True)
        (target / 'logs').unlink()
        os.rename(self.tmp / 'logs-moved', target / 'logs')

        real = self.tmp / 'real-readme.txt'
        real.write_text('elsewhere')
        (target / bp.PORTABLE_README).unlink()
        (target / bp.PORTABLE_README).symlink_to(real)
        self.refused('is a link', path, target, digest, update=True)
        self.assertEqual(real.read_text(), 'elsewhere')
        self.assertEqual((outside / 'victim.txt').read_text(), 'untouched')

        link = self.tmp / 'stick-link'
        link.symlink_to(target, target_is_directory=True)
        (target / bp.PORTABLE_README).unlink()
        (target / bp.PORTABLE_README).write_text('note')
        self.refused('not a link', path, link, digest, update=True)

    def test_update_refuses_a_folder_that_is_not_a_portable_program(self):
        target = self.installed('3.0.0')
        path, digest, _ = self.kit('3.1.0')
        (target / bp.GUI_EXE).write_bytes(b'not a program')
        self.refused('not an x64 windows-gui program', path, target, digest, update=True)
        (target / bp.GUI_EXE).unlink()
        self.refused(f'no {bp.GUI_EXE}', path, target, digest, update=True)

    def test_update_refuses_a_downgrade_and_a_foreign_receipt(self):
        target = self.installed('3.1.0')
        path, digest, _ = self.kit('3.0.0')
        self.refused('older 3.0.0', path, target, digest, update=True)
        # Reinstalling the same version repairs the program files.
        same = next((self.tmp / 'kit-3.1.0').glob('*-kit.zip'))
        (target / bp.CLI_EXE).write_bytes(pe(3, filler=b'damaged'))
        plan = bp.install_kit(same, target, sha256=desktop.sha256_file(same), update=True)
        self.assertEqual((plan['previous_version'], plan['version']), ('3.1.0', '3.1.0'))
        self.assertEqual((target / bp.CLI_EXE).read_bytes(), self.programs('3.1.0')[1])
        (target / bp.INSTALL_RECEIPT).write_text('{"product": "other"}')
        self.refused('install receipt', path, target, digest, update=True)

    def test_a_failure_while_replacing_restores_the_previous_program(self):
        target = self.installed('3.0.0')
        before = snapshot(target)
        path, digest, _ = self.kit('3.1.0')
        real = os.rename
        calls = []

        def flaky(source, destination):
            calls.append(destination)
            if len(calls) == 4:
                raise OSError(28, 'No space left on device (synthetic)')
            return real(source, destination)

        with mock.patch.object(bp.os, 'rename', flaky):
            with self.assertRaisesRegex(bp.PortableError, 'rolled back'):
                bp.install_kit(path, target, sha256=digest, update=True)
        after = snapshot(target)
        self.assertEqual({k: v[:2] for k, v in after.items()}, {k: v[:2] for k, v in before.items()})
        self.assertFalse([p for p in target.iterdir() if p.name.startswith(bp.STAGE_PREFIX)])

    def test_a_member_that_changes_while_unpacked_leaves_nothing_behind(self):
        target = self.installed('3.0.0')
        before = snapshot(target)
        path, digest, _ = self.kit('3.1.0')
        real = bp.inspect_archive

        def lying(*args, **kwargs):
            source = real(*args, **kwargs)
            source['members'][bp.CLI_EXE] = dict(source['members'][bp.CLI_EXE], sha256='0' * 64)
            return source

        with mock.patch.object(bp, 'inspect_archive', lying):
            with self.assertRaisesRegex(bp.PortableError, 'changed while it was unpacked'):
                bp.install_kit(path, target, sha256=digest, update=True)
        self.assertEqual(snapshot(target), before)

    def test_a_failed_fresh_install_leaves_no_folder(self):
        path, digest, _ = self.kit()
        target = self.tmp / 'stick'
        with mock.patch.object(bp, '_hash_regular', side_effect=[digest, digest, 'f' * 64]):
            with self.assertRaisesRegex(bp.PortableError, 'verified bytes'):
                bp.install_kit(path, target, sha256=digest)
        self.assertFalse(target.exists())

    # ------------------------------------------------------------------
    # the older portable zip
    # ------------------------------------------------------------------

    def test_older_portable_zip_installs_without_turning_portable_mode_on(self):
        path, digest = self.legacy('3.0.0')
        target = self.tmp / 'scoop-like'
        plan = bp.install_kit(path, target, sha256=digest)
        self.assertEqual((plan['format'], plan['version'], plan['marker']), ('legacy-zip', '3.0.0', 'absent'))
        self.assertEqual(sorted(p.name for p in target.iterdir()),
                         sorted([bp.CLI_EXE, bp.GUI_EXE, bp.PORTABLE_README, bp.INSTALL_RECEIPT]))
        layout = desktop.resolve_layout({'LOCALAPPDATA': str(self.tmp / 'local')}, frozen_=True,
                                        executable=target / bp.GUI_EXE, platform='win32', home=self.tmp / 'home')
        self.assertEqual(layout.mode, 'per-user')

    def test_older_portable_zip_updates_a_kit_folder_and_keeps_its_marker(self):
        target = self.installed('2.9.0')
        marker = (target / MARKER).read_bytes()
        path, digest = self.legacy('3.0.0')
        plan = bp.install_kit(path, target, sha256=digest, update=True)
        self.assertEqual((plan['marker'], plan['previous_version']), ('kept', '2.9.0'))
        self.assertEqual((target / MARKER).read_bytes(), marker)
        self.assertEqual((target / 'data' / 'proxies.sqlite3').read_bytes(), b'SQLite format 3\0user rows')
        # And a folder unpacked from the older zip, without a receipt, can take the new kit.
        legacy_target = self.tmp / 'old-scoop'
        bp.install_kit(path, legacy_target, sha256=digest)
        (legacy_target / bp.INSTALL_RECEIPT).unlink()
        kit, kit_digest, _ = self.kit('3.1.0')
        self.assertEqual(bp.install_kit(kit, legacy_target, sha256=kit_digest, update=True)['marker'], 'absent')

    def test_older_portable_zip_with_unexpected_members_is_refused(self):
        gui, cli = self.programs('3.0.0')
        cases = {
            'must hold exactly': [(bp.GUI_EXE, gui), (bp.CLI_EXE, cli), (bp.PORTABLE_README, b'n'), ('data.sqlite3', b'x')],
            'unsafe member name': [(bp.GUI_EXE, gui), (bp.CLI_EXE, cli), ('../portable-README.txt', b'n')],
            'appears twice': [(bp.GUI_EXE, gui), (bp.CLI_EXE, cli), (bp.GUI_EXE.upper(), b'n')],
            'windows-gui': [(bp.GUI_EXE, cli), (bp.CLI_EXE, cli), (bp.PORTABLE_README, b'n')],
        }
        link = zipfile.ZipInfo(bp.PORTABLE_README)
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        cases['plain'] = [(bp.GUI_EXE, gui), (bp.CLI_EXE, cli), (link, b'/etc/passwd')]
        for pattern, members in cases.items():
            with self.subTest(pattern):
                path, digest = self.legacy('3.0.0', members)
                self.refused(pattern, path, self.tmp / 'stick', digest)

    # ------------------------------------------------------------------
    # command line
    # ------------------------------------------------------------------

    def test_command_line(self):
        path, digest, manifest = self.kit('3.1.0')
        target = self.tmp / 'cli-stick'
        out = io.StringIO()
        with mock.patch('sys.stdout', out):
            self.assertEqual(bp.main(['install', str(path), '--into', str(target), '--sha256', digest,
                                      '--manifest', str(manifest), '--dry-run']), 0)
        self.assertTrue(json.loads(out.getvalue())['dry_run'])
        self.assertFalse(target.exists())
        with mock.patch('sys.stdout', io.StringIO()):
            self.assertEqual(bp.main(['install', str(path), '--into', str(target), '--sha256', digest]), 0)
        err = io.StringIO()
        with mock.patch('sys.stderr', err):
            self.assertEqual(bp.main(['install', str(path), '--into', str(target), '--sha256', digest]), 2)
            self.assertEqual(bp.main(['install', str(path), '--into', str(self.tmp / 'x'), '--sha256', 'f' * 64]), 2)
        self.assertIn('portable install refused', err.getvalue())
        with mock.patch('sys.stdout', io.StringIO()) as printed:
            self.assertEqual(bp.main(['install', str(path), '--into', str(target), '--sha256', digest,
                                      '--update']), 0)
        self.assertEqual(json.loads(printed.getvalue())['action'], 'update')


if __name__ == '__main__':
    unittest.main()
