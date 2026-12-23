"""Offline kit with synthetic pins and bytes only. Nothing is downloaded or executed."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench.delivery import offline_kit as kit
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network


VERSION = 'v1.2.3'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def body(target):
    return f'PRIVATE-simulated-binary-{target}'.encode('ascii')


def pack(target, binary=None):
    binary = body(target) if binary is None else binary
    if target.startswith('windows-'):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as archive:
            archive.writestr(f'mihomo-{target}.exe', binary)
        return stream.getvalue()
    return gzip.compress(binary, mtime=0)


def add_compatible(manifest, directory):
    data = json.loads(manifest.read_bytes())
    pins = data['compatible'] = {}
    paths = {}
    for target in dist.COMPATIBLE_TARGETS:
        raw = pack(target)
        binary = body(target)
        member = f'mihomo-{target}.exe' if target.startswith('windows-') else None
        name = f'mihomo-{target}-{VERSION}.' + ('zip' if member else 'gz')
        pins[target] = dict(archive=name, archive_size=len(raw), archive_sha256=sha(raw),
                            member=member, size=len(binary), sha256=sha(binary))
        paths[target] = directory / f'download-{target}.bin'
        paths[target].write_bytes(raw)
    manifest.write_text(json.dumps(data), encoding='utf-8')
    return paths


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class OfflineKit(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.manifest = self.home / 'pins.json'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target', return_value='linux-amd64'))
        self.http = self.enterContext(patch.object(dist, 'HTTPSConnection', side_effect=AssertionError('network')))
        # Nothing in this feature may start a process.
        for name in ('system', 'execv', 'execve', 'posix_spawn', 'startfile'):
            if hasattr(os, name):
                self.enterContext(patch.object(os, name, side_effect=AssertionError('execute')))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('execute')))
        self.downloads = self.home / 'PRIVATE-downloads'
        self.downloads.mkdir()
        self.archives = {}
        self.pins(**{target: pack(target) for target in kit.PLATFORMS})
        self.kit = self.home / 'PRIVATE-kit'

    def pins(self, binaries=None, **contents):
        targets = {}
        for target in kit.PLATFORMS:
            content = contents[target]
            member = f'mihomo-{target}.exe' if target.startswith('windows-') else None
            name = f'mihomo-{target}-{VERSION}.' + ('zip' if member else 'gz')
            binary = (binaries or {}).get(target, body(target))
            targets[target] = dict(archive=name, archive_size=len(content), archive_sha256=sha(content),
                                   size=len(binary), sha256=sha(binary), member=member)
            # The owner's file name does not matter; identification is by size and hash.
            path = self.downloads / f'download-{target}.bin'
            path.write_bytes(content)
            self.archives[target] = path
        self.manifest.write_text(json.dumps(dict(version=VERSION, targets=targets)), encoding='utf-8')
        return targets

    def cli(self, *args):
        output = io.StringIO()
        with redirect_stdout(output):
            code = kit.main([*map(str, args)])
        text = output.getvalue()
        result = json.loads(text)
        self.assertEqual(code, 0 if result['ok'] else 1)
        for marker in ('PRIVATE', str(self.home)):
            self.assertNotIn(marker, text)
        return result

    def make(self, *targets):
        return kit.create(self.kit, [self.archives[t] for t in targets])

    def assertRefused(self, code):
        with self.assertRaises(VpnError) as caught:
            kit.verify(self.kit)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(self.cli('verify', '--kit', self.kit), dict(ok=False, code=code))

    def test_kit_holds_exact_archive_copies_and_a_listing_built_from_trusted_pins(self):
        result = self.cli('create', '--kit', self.kit, self.archives['windows-amd64'], self.archives['linux-amd64'])
        self.assertEqual(result, dict(ok=True, code='ok', version=VERSION,
                                      platforms=['linux-amd64', 'windows-amd64']))
        names = sorted(p.name for p in self.kit.iterdir())
        self.assertEqual(names, [kit.LISTING, f'mihomo-linux-amd64-{VERSION}.gz',
                                 f'mihomo-windows-amd64-{VERSION}.zip'])
        for target in ('linux-amd64', 'windows-amd64'):
            name = f'mihomo-{target}-{VERSION}.' + ('zip' if target.startswith('windows') else 'gz')
            self.assertEqual((self.kit / name).read_bytes(), self.archives[target].read_bytes())
        listing = (self.kit / kit.LISTING).read_text(encoding='ascii')
        for expected in (f'https://github.com/MetaCubeX/mihomo/tree/{VERSION}',
                         f'https://github.com/MetaCubeX/mihomo/blob/{VERSION}/LICENSE',
                         f'https://github.com/MetaCubeX/mihomo/releases/download/{VERSION}/'
                         f'mihomo-windows-amd64-{VERSION}.zip',
                         sha(self.archives['linux-amd64'].read_bytes()),
                         sha(body('windows-amd64')), 'GNU General Public License v3'):
            self.assertIn(expected, listing)
        for private in ('PRIVATE', str(self.home), 'download-'):
            self.assertNotIn(private, listing)
        self.assertEqual(self.cli('verify', '--kit', self.kit), result)

    def test_existing_destination_is_never_overwritten(self):
        self.kit.mkdir()
        self.assertEqual(self.cli('create', '--kit', self.kit, self.archives['linux-amd64']),
                         dict(ok=False, code='kit_exists'))
        self.assertEqual(list(self.kit.iterdir()), [])
        self.kit.rmdir()
        self.kit.write_bytes(b'keep')
        with self.assertRaisesRegex(VpnError, 'kit_exists'):
            self.make('linux-amd64')
        self.assertEqual(self.kit.read_bytes(), b'keep')

    def test_unknown_changed_or_duplicate_sources_are_refused_before_any_output(self):
        good = self.archives['linux-amd64'].read_bytes()
        stranger = self.downloads / 'config.yaml'
        for content in (b'proxies: []\n', good[:-1] + b'x', good + b'x', b''):
            stranger.write_bytes(content)
            self.assertEqual(self.cli('create', '--kit', self.kit, stranger)['code'], 'archive_mismatch')
        self.assertEqual(self.cli('create', '--kit', self.kit, self.archives['linux-amd64'],
                                  self.archives['linux-amd64'])['code'], 'duplicate_platform')
        self.assertEqual(self.cli('create', '--kit', self.kit, self.downloads / 'missing.gz')['code'],
                         'archive_unavailable')
        with self.assertRaisesRegex(VpnError, 'choose_archives'):
            kit.create(self.kit, [])
        self.assertFalse(self.kit.exists())

    def test_a_desktop_package_gives_its_own_archive(self):
        asked = []
        with patch.object(dist, 'packed', side_effect=lambda name: asked.append(name) or self.archives['linux-amd64']):
            self.assertEqual(self.cli('create', '--kit', self.kit)['platforms'], ['linux-amd64'])
        self.assertEqual(set(asked), {f'mihomo-linux-amd64-{VERSION}.gz'})

    def test_archive_whose_program_does_not_match_the_pin_is_refused(self):
        self.pins(binaries={'linux-arm64': b'other'}, **{target: pack(target) for target in kit.PLATFORMS})
        self.assertEqual(self.cli('create', '--kit', self.kit, self.archives['linux-arm64'])['code'],
                         'binary_mismatch')
        self.assertFalse(self.kit.exists())

    def test_extra_files_folders_and_renames_are_refused(self):
        self.make('linux-amd64', 'darwin-arm64')
        intruders = [('config.yaml', b'proxies: []'), ('.DS_Store', b''), ('mihomo.exe', b'MZ'),
                     (f'mihomo-linux-amd64-{VERSION}.gz.part', b'')]
        for name, content in intruders:
            (self.kit / name).write_bytes(content)
            self.assertRefused('unexpected_file')
            (self.kit / name).unlink()
        (self.kit / 'data').mkdir()
        self.assertRefused('unexpected_file')
        (self.kit / 'data').rmdir()
        archive = self.kit / f'mihomo-darwin-arm64-{VERSION}.gz'
        archive.rename(self.kit / 'renamed.gz')
        self.assertRefused('unexpected_file')
        (self.kit / 'renamed.gz').rename(archive)
        self.assertTrue(kit.verify(self.kit)['ok'])

    def test_hashes_come_from_the_packaged_manifest_not_the_listing(self):
        self.make('linux-amd64')
        archive = self.kit / f'mihomo-linux-amd64-{VERSION}.gz'
        listing = self.kit / kit.LISTING
        original = listing.read_bytes()
        forged = pack('linux-amd64', b'PRIVATE-forged-binary')
        archive.write_bytes(forged)
        # Even a listing rewritten to the forged hash cannot make the archive acceptable.
        listing.write_bytes(original.replace(sha(self.archives['linux-amd64'].read_bytes()).encode(),
                                             sha(forged).encode()))
        self.assertRefused('archive_mismatch')
        archive.write_bytes(self.archives['linux-amd64'].read_bytes())
        self.assertRefused('listing_mismatch')
        listing.write_bytes(original.replace(b'https://github.com/MetaCubeX', b'https://example.invalid/x'))
        self.assertRefused('listing_mismatch')
        listing.unlink()
        self.assertRefused('listing_missing')
        archive.unlink()
        self.assertRefused('empty_kit')
        self.kit.rmdir()
        self.assertRefused('kit_unavailable')

    @unittest.skipUnless(os.name == 'posix', 'POSIX links')
    def test_links_are_refused(self):
        self.make('linux-amd64')
        archive = self.kit / f'mihomo-linux-amd64-{VERSION}.gz'
        archive.rename(self.home / 'outside.gz')
        archive.symlink_to(self.home / 'outside.gz')
        self.assertRefused('unexpected_file')
        archive.unlink()
        os.link(self.home / 'outside.gz', archive)
        self.assertRefused('unsafe_path')
        archive.unlink()
        (self.home / 'outside.gz').rename(archive)
        alias = self.home / 'alias'
        alias.symlink_to(self.kit, target_is_directory=True)
        self.assertEqual(self.cli('verify', '--kit', alias)['code'], 'unsafe_path')
        self.assertEqual(self.cli('create', '--kit', alias / 'nested', self.archives['linux-amd64'])['code'],
                         'unsafe_path')
        self.assertFalse((self.kit / 'nested').exists())

    def test_failed_write_leaves_no_partial_kit(self):
        fsync = os.fsync
        calls = []

        def fail_second(fd):
            calls.append(fd)
            if len(calls) == 2:
                raise OSError('PRIVATE-disk-full')
            return fsync(fd)

        with patch.object(kit.os, 'fsync', fail_second):
            self.assertEqual(self.cli('create', '--kit', self.kit, self.archives['linux-amd64'],
                                      self.archives['windows-arm64'])['code'], 'storage_error')
        self.assertFalse(self.kit.exists())

    def test_install_uses_only_a_verified_kit_and_this_computers_archive(self):
        self.make('linux-amd64', 'windows-arm64')
        data = self.home / 'PRIVATE-data'
        result = self.cli('install', '--kit', self.kit, '--data', data)
        self.assertEqual((result['ok'], result['platform'], result['version']), (True, 'linux-amd64', VERSION))
        self.assertEqual(dist.resolve(data).read_bytes(), body('linux-amd64'))
        self.target.return_value = 'darwin-amd64'
        self.assertEqual(self.cli('install', '--kit', self.kit, '--data', data)['code'], 'platform_not_in_kit')
        self.target.return_value = 'linux-amd64'
        (self.kit / 'notes.txt').write_text('x', encoding='ascii')
        with patch.object(dist, 'install', side_effect=AssertionError('unverified kit')):
            self.assertEqual(self.cli('install', '--kit', self.kit, '--data', data)['code'], 'unexpected_file')
        self.http.assert_not_called()

    def test_mixed_kit_selects_exact_build_and_preserves_existing_choice(self):
        self.archives.update(add_compatible(self.manifest, self.downloads))
        made = self.cli('create', '--kit', self.kit, *reversed(self.archives.values()))
        self.assertEqual(made['platforms'], list(kit.PLATFORMS + dist.COMPATIBLE_TARGETS))
        self.assertEqual(self.cli('verify', '--kit', self.kit), made)
        for target in dist.COMPATIBLE_TARGETS:
            base = self.target.return_value = target.removesuffix('-compatible')
            data = self.home / base
            args = ('install', '--kit', self.kit, '--data', data)
            self.assertTrue(self.cli(*args)['ok'])
            self.assertEqual(dist.resolve(data).read_bytes(), body(base))
            chosen = self.cli(*args, '--cpu', 'compatible')
            self.assertEqual((chosen['platform'], chosen['cpu']), (base, 'compatible'))
            self.assertEqual(dist.resolve(data).read_bytes(), body(target))
            self.assertEqual(self.cli(*args)['cpu'], 'compatible')
            self.assertEqual(dist.resolve(data).read_bytes(), body(target))
            self.assertTrue(self.cli(*args, '--cpu', 'standard')['ok'])
            self.assertEqual(dist.resolve(data).read_bytes(), body(base))

    def test_compatible_kit_requires_matching_platform_and_choice(self):
        extra = add_compatible(self.manifest, self.downloads)
        source = extra['linux-amd64-compatible']
        self.assertEqual(self.cli('create', '--kit', self.kit, source, source)['code'], 'duplicate_platform')
        self.assertTrue(self.cli('create', '--kit', self.kit, source)['ok'])
        data = self.home / 'data'
        args = ('install', '--kit', self.kit, '--data', data)
        with patch.object(dist, 'install', side_effect=AssertionError('wrong archive')):
            self.assertEqual(self.cli(*args)['code'], 'platform_not_in_kit')
            self.assertEqual(self.cli(*args, '--cpu', 'standard')['code'], 'platform_not_in_kit')
            self.target.return_value = 'darwin-amd64'
            self.assertEqual(self.cli(*args, '--cpu', 'compatible')['code'], 'platform_not_in_kit')
            self.target.return_value = 'linux-arm64'
            self.assertEqual(self.cli(*args, '--cpu', 'compatible')['code'], 'unsupported_platform')
        self.assertFalse(data.exists())
        self.target.return_value = 'linux-amd64'
        self.assertEqual(self.cli(*args, '--cpu', 'compatible')['cpu'], 'compatible')
        standard = self.home / 'standard-only'
        self.assertTrue(self.cli('create', '--kit', standard, self.archives['linux-amd64'])['ok'])
        self.assertEqual(self.cli('install', '--kit', standard, '--data', data)['code'], 'platform_not_in_kit')
        self.assertEqual(dist.resolve(data).read_bytes(), body('linux-amd64-compatible'))

    def test_ambiguous_packaged_archive_or_wrong_program_stops_creation(self):
        extra = add_compatible(self.manifest, self.downloads)
        target = 'linux-amd64-compatible'
        data = json.loads(self.manifest.read_bytes())
        pin = data['compatible'][target]
        pin['sha256'] = '0' * 64
        self.manifest.write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(self.cli('create', '--kit', self.kit, extra[target])['code'], 'binary_mismatch')
        pin['archive_sha256'] = data['targets']['linux-amd64']['archive_sha256']
        self.manifest.write_text(json.dumps(data), encoding='utf-8')
        self.assertEqual(self.cli('create', '--kit', self.kit, extra[target])['code'], 'invalid_manifest')
        self.assertFalse(self.kit.exists())

    def test_platform_whitelist_and_invalid_arguments(self):
        targets = json.loads(self.manifest.read_text(encoding='utf-8'))
        targets['targets'].pop('windows-arm64')
        self.manifest.write_text(json.dumps(targets), encoding='utf-8')
        with self.assertRaisesRegex(VpnError, 'invalid_manifest'):
            kit.verify(self.kit)
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors), self.assertRaises(SystemExit) as caught:
            kit.main(['create', '--kit', str(self.kit)])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(output.getvalue(), '')
        self.assertNotIn('PRIVATE', errors.getvalue())


class PackagedManifest(unittest.TestCase):
    def test_real_manifest_yields_a_listing_for_every_supported_platform(self):
        with offline_network() as guard:
            pins = kit._current()
            self.assertEqual(tuple(pins), kit.PLATFORMS)
            listing = kit._listing(list(pins.values())).decode('ascii')
            version = pins['linux-amd64'].version
            self.assertIn(f'https://github.com/MetaCubeX/mihomo/tree/{version}', listing)
            for pin in pins.values():
                self.assertIn(pin.archive_sha256, listing)
            self.assertEqual(guard, [])


if __name__ == '__main__':
    unittest.main()
