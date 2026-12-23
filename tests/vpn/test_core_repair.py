"""Repair through the standard VPN CLI, using only private synthetic fixtures."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as app
from proxy_workbench.vpn import distribution as dist
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_distribution import BODY, UNIX, WIN, package, sha


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class CoreRepair(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected execution')))
        self.enterContext(patch.object(dist, 'HTTPSConnection', side_effect=AssertionError('unexpected network')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'PRIVATE-data'
        self.root = self.data / 'vpn-core'
        self.state = self.root / 'active.json'
        self.manifest = self.home / 'pins.json'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target', return_value=UNIX))
        self.archive = self.release()

    def release(self, version='v1.0.0', binary=BODY, previous=None):
        target = self.target.return_value
        member = f'mihomo-{target}.exe' if target == WIN else None
        raw = package(member) if member else gzip.compress(binary)
        archive = self.home / f'PRIVATE-{version}'
        archive.write_bytes(raw)
        name = f'mihomo-{target}-{version}.' + ('zip' if member else 'gz')
        info = dict(archive=name, archive_sha256=sha(raw), archive_size=len(raw),
                    sha256=sha(binary), size=len(binary), member=member)
        self.manifest.write_text(json.dumps(dict(version=version, targets={target: info}, previous=previous)))
        return archive

    def cli(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = app.main(['vpn', '--data', str(self.data), *map(str, args)])
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertEqual(code, 0 if report['ok'] else 1)
        for marker in ('PRIVATE', str(self.home), sha(BODY)):
            self.assertNotIn(marker, out.getvalue())
        return report

    def install(self, archive):
        self.assertTrue(self.cli('--archive', archive)['ok'])
        return dist.resolve(self.data)

    def update(self):
        old = self.install(self.archive)
        current = self.release('v2.0.0', b'new', json.loads(self.manifest.read_text()))
        return old, current, self.install(current)

    def damage(self, path):
        path.chmod(0o600)
        path.write_bytes(b'X' * path.stat().st_size)
        if os.name == 'posix':
            path.chmod(0o500)
        self.assertEqual(self.cli('--status')['code'], 'binary_mismatch')

    def test_repair_after_rollback_uses_only_selected_pin_and_is_idempotent(self):
        old, current, newer = self.update()
        self.assertEqual(self.cli('--rollback')['version'], 'v1.0.0')
        self.damage(old)
        record = self.state.read_bytes()
        self.assertEqual(self.cli('--repair', current)['code'], 'archive_mismatch')
        self.assertEqual(self.cli('--archive', current)['code'], 'binary_mismatch')
        result = self.cli('--repair', self.archive)
        self.assertEqual(result['version'], 'v1.0.0')
        self.assertFalse(result['rollback_available'])
        self.assertEqual(dist.resolve(self.data).read_bytes(), BODY)
        self.assertEqual(newer.read_bytes(), b'new')
        self.assertEqual(self.state.read_bytes(), record)
        with patch.object(dist.os, 'replace', side_effect=AssertionError('unnecessary write')):
            self.assertEqual(self.cli('--repair', self.archive), result)
            self.assertEqual(self.cli('--repair', current)['code'], 'archive_mismatch')

    def test_missing_selected_binary_and_interrupted_repair_preserve_rollback(self):
        old, current, selected = self.update()
        record = self.state.read_bytes()
        selected.unlink()
        with patch.object(dist.os, 'replace', side_effect=OSError('PRIVATE')):
            self.assertEqual(self.cli('--repair', current)['code'], 'storage_error')
        self.assertFalse(selected.exists())
        self.assertFalse(list(self.root.glob('.stage-*')))
        self.assertEqual(self.state.read_bytes(), record)
        self.assertEqual(old.read_bytes(), BODY)
        self.assertTrue(self.cli('--repair', current)['rollback_available'])
        self.assertEqual(dist.resolve(self.data).read_bytes(), b'new')
        self.assertEqual(self.state.read_bytes(), record)
        self.assertEqual(self.cli('--rollback')['version'], 'v1.0.0')

    def test_bad_archive_and_bad_binary_never_replace_selected_or_fallback(self):
        old, current, selected = self.update()
        self.damage(selected)
        record = self.state.read_bytes()
        current.write_bytes(b'X' * current.stat().st_size)
        for _ in range(2):
            self.assertEqual(self.cli('--repair', current)['code'], 'archive_mismatch')
        pins = json.loads(self.manifest.read_text())
        damaged = gzip.compress(b'bad')
        current.write_bytes(damaged)
        pins['targets'][UNIX].update(archive_size=len(damaged), archive_sha256=sha(damaged))
        self.manifest.write_text(json.dumps(pins))
        for _ in range(2):
            self.assertEqual(self.cli('--repair', current)['code'], 'binary_mismatch')
        self.assertEqual(self.state.read_bytes(), record)
        self.assertEqual(selected.read_bytes(), b'XXX')
        self.assertEqual(old.read_bytes(), BODY)
        self.assertFalse(list(self.root.glob('.stage-*')))
        self.assertTrue(self.cli('--rollback')['ok'])

    def test_no_selection_or_retired_selection_cannot_be_repaired(self):
        self.assertEqual(self.cli('--repair', self.archive)['code'], 'not_installed')
        self.assertFalse(self.data.exists())
        selected = self.install(self.archive)
        self.damage(selected)
        self.release('v2.0.0', b'new')
        self.assertEqual(self.cli('--repair', self.archive)['code'], 'untrusted_version')
        self.state.unlink()
        self.assertEqual(self.cli('--repair', self.archive)['code'], 'not_installed')
        self.assertFalse(self.state.exists())
        self.assertEqual(selected.read_bytes(), b'X' * len(BODY))

    def test_repair_windows_zip(self):
        self.target.return_value = WIN
        archive = self.release()
        selected = self.install(archive)
        self.damage(selected)
        self.assertEqual(self.cli('--repair', archive)['version'], 'v1.0.0')
        self.assertEqual(dist.resolve(self.data).read_bytes(), BODY)

    @unittest.skipUnless(os.name == 'posix', 'POSIX links')
    def test_links_are_refused_even_when_pointing_to_original_files(self):
        selected = self.install(self.archive)
        self.damage(selected)
        for path in (selected, self.archive, self.state, self.root / '.lock', self.root):
            original = path.with_suffix('.safe')
            path.rename(original)
            path.symlink_to(original)
            self.assertEqual(self.cli('--repair', self.archive)['code'], 'unsafe_path')
            self.assertTrue(path.is_symlink())
            path.unlink()
            original.rename(path)
        os.link(selected, self.home / 'duplicate')
        self.assertEqual(self.cli('--repair', self.archive)['code'], 'unsafe_path')
        self.assertEqual(selected.read_bytes(), b'X' * len(BODY))

    @unittest.skipUnless(os.name == 'posix', 'POSIX links')
    def test_destination_swap_during_unpack_never_overwrites_rollback(self):
        old, current, selected = self.update()
        self.damage(selected)
        unpack = dist._unpack

        def redirect(archive, pin, output):
            unpack(archive, pin, output)
            selected.rename(self.home / 'damaged')
            selected.symlink_to(old)

        with patch.object(dist, '_unpack', redirect):
            self.assertEqual(self.cli('--repair', current)['code'], 'unsafe_path')
        self.assertTrue(selected.is_symlink())
        self.assertEqual(old.read_bytes(), BODY)
        self.assertFalse(list(self.root.glob('.stage-*')))
        self.assertTrue(self.cli('--rollback')['ok'])

    def test_changed_selection_during_unpack_cancels_publication(self):
        old, current, selected = self.update()
        self.damage(selected)
        unpack = dist._unpack

        def change(archive, pin, output):
            unpack(archive, pin, output)
            self.state.write_text(json.dumps(dict(platform=UNIX, version='v1.0.0', previous=None)))

        with patch.object(dist, '_unpack', change):
            self.assertEqual(self.cli('--repair', current)['code'], 'changed_file')
        self.assertEqual(selected.read_bytes(), b'XXX')
        self.assertEqual(dist.resolve(self.data), old)
        self.assertFalse(list(self.root.glob('.stage-*')))

    def test_manifest_change_during_repair_and_damaged_staging_file(self):
        selected = self.install(self.archive)
        self.damage(selected)
        unpack = dist._unpack

        def corrupt(archive, pin, output):
            unpack(archive, pin, output)
            output.seek(0)
            output.write(b'!')

        def retire(archive, pin, output):
            unpack(archive, pin, output)
            self.release('v2.0.0', b'new')

        for callback, code in ((corrupt, 'binary_mismatch'), (retire, 'invalid_manifest')):
            with patch.object(dist, '_unpack', callback):
                self.assertEqual(self.cli('--repair', self.archive)['code'], code)
            self.assertEqual(selected.read_bytes(), b'X' * len(BODY))
            self.assertFalse(list(self.root.glob('.stage-*')))

    def test_repair_is_exclusive_and_needs_an_archive(self):
        for extra in ([], ['PRIVATE', '--download'], ['PRIVATE', '--rollback'], ['PRIVATE', '--archive', 'x']):
            with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as stopped:
                app.main(['vpn', '--data', str(self.data), '--repair', *extra])
            self.assertEqual(stopped.exception.code, 2)
            self.assertEqual(json.loads(err.getvalue()), dict(ok=False, code='invalid_arguments'))
        self.assertFalse(self.data.exists())
