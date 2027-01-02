"""One-click travel kit builder: offline planning, building, verification and tamper rejection."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery import offline_pack as pack, release_provenance as origin
from proxy_workbench.unblock.nodes import signed_list
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.sharing import handoff, trip_kit
from tests.delivery.test_sign_update import dmg, pe
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
COUNTRY = 'DE'
VERSION = PRODUCT_VERSION


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _signed_body(list_key: Ed25519PrivateKey, rel_path: str, body: bytes, stamp: int = NOW - 60) -> bytes:
    date = datetime.fromtimestamp(stamp, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return signed_list.head(rel_path, body, date, list_key.sign) + body


def _make_nodes_body(country: str = COUNTRY) -> bytes:
    lines = [
        f'trojan://pw1@one.example.org:443?sni=one.example.org#{country}%20One',
        f'trojan://pw2@two.example.org:443?sni=two.example.org#{country}%20Two',
        'trojan://pw3@three.example.org:443?sni=three.example.org#NL%20Three',
    ]
    return ('\n'.join(lines) + '\n').encode('utf-8')


class TripKitTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.cache = self.home / 'cache'
        self.cache.mkdir()
        self.list_key = Ed25519PrivateKey.generate()
        self.pub_list_hex = self.list_key.public_key().public_bytes_raw().hex()
        self.enterContext(patch.object(signed_list, 'KEYS', (self.pub_list_hex,)))
        self.enterContext(patch.object(pack, '_now', return_value=NOW))

        self.win_name = f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        self.win_bytes = pe()
        self.mac_name = f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        self.mac_bytes = dmg()
        self.apk_name = f'workbench-vpn-{VERSION}-android-arm64.apk'
        self.apk_bytes = b'PK\x03\x04' + bytes(64)
        self.appimage_name = origin.appimage_name(VERSION, 'x86_64')
        self.appimage_bytes = b'\x7fELF' + bytes(64)

        self.sums_bytes = origin.checksum_bytes({
            self.win_name: _sha(self.win_bytes),
            self.mac_name: _sha(self.mac_bytes),
            self.apk_name: _sha(self.apk_bytes),
            self.appimage_name: _sha(self.appimage_bytes),
        })
        self.country_list = _signed_body(
            self.list_key,
            f'servers/{COUNTRY}.txt',
            (
                f'trojan://pw1@one.example.org:443?sni=one.example.org#{COUNTRY}%20One\n'
                f'trojan://pw2@two.example.org:443?sni=two.example.org#{COUNTRY}%20Two\n'
            ).encode('utf-8'),
        )
        self.fresh_list = _signed_body(
            self.list_key,
            'fresh.txt',
            (
                f'trojan://pw1@one.example.org:443?sni=one.example.org#{COUNTRY}%20One\n'
                'trojan://pw3@three.example.org:443?sni=three.example.org#NL%20Three\n'
            ).encode('utf-8'),
        )
        self.sources = handoff.mirrors(VERSION)

        self.calls: list[str] = []

        def fake_fetch(url: str) -> bytes:
            self.calls.append(url)
            if url.endswith(f'servers/{COUNTRY}.txt'):
                return self.country_list
            if url.endswith('/fresh.txt'):
                return self.fresh_list
            if url.endswith('/SHA256SUMS'):
                return self.sums_bytes
            if url.endswith(self.win_name):
                return self.win_bytes
            if url.endswith(self.mac_name):
                return self.mac_bytes
            raise UnblockError('source_not_found')

        self.fetch = fake_fetch

    def _build_pack(self) -> tuple[Path, Path]:
        pack_key = Ed25519PrivateKey.generate()
        pub_path = self.home / 'publisher.pub'
        pub_path.write_text(pack_key.public_key().public_bytes_raw().hex(), encoding='ascii')
        apps = {
            self.win_name: self.win_bytes,
            self.mac_name: self.mac_bytes,
            self.appimage_name: self.appimage_bytes,
            self.apk_name: self.apk_bytes,
        }
        files = {'fresh.txt': dict(size=len(self.fresh_list), sha256=_sha(self.fresh_list))}
        for name, raw in apps.items():
            files[name] = dict(size=len(raw), sha256=_sha(raw))
        stamp = NOW - 60
        doc = dict(version=VERSION, expires=stamp + signed_list.FRESH, files=files)
        line, _ = pack._inventory(doc)
        sig = pack_key.sign(pack.DOMAIN + line)
        pack_path = self.home / 'offline.pwpack'
        with pack_path.open('wb') as stream:
            stream.write(line + sig + self.fresh_list)
            for name in sorted(apps):
                stream.write(apps[name])
        return pack_path, pub_path

    def test_plan_shows_size_without_downloading_installers(self):
        result = asyncio.run(trip_kit.plan(
            COUNTRY,
            platforms=('windows-x64',),
            include_iphone=True,
            output_format='zip',
            language='ru',
            cache_dir=self.cache,
            fetch=self.fetch,
            head_fetch=lambda url: len(self.win_bytes) if url.endswith(self.win_name) else None,
            sources=self.sources,
        ))
        self.assertEqual(result['country'], COUNTRY)
        self.assertEqual(result['format'], 'zip')
        self.assertEqual(result['language'], 'ru')
        self.assertGreater(result['total_bytes'], 0)
        self.assertGreater(result['download_bytes'], 0)
        win_row = next(r for r in result['items'] if r.get('platform') == 'windows-x64')
        self.assertEqual(win_row['bytes'], len(self.win_bytes))
        self.assertFalse(win_row['cached'])
        self.assertFalse(any(url.endswith(self.win_name) for url in self.calls))

    def test_plan_reuses_cached_verified_installer_and_pwpack_header(self):
        # Cache verified installer using handoff checksums.
        checksums_file = self.cache / self.win_name
        checksums_file.write_bytes(self.win_bytes)
        with patch.object(handoff, '_listed', {(VERSION, self.win_name): _sha(self.win_bytes)}):
            cached_plan = asyncio.run(trip_kit.plan(
                COUNTRY,
                platforms=('windows-x64',),
                cache_dir=self.cache,
                sources=self.sources,
            ))
        win_row = next(r for r in cached_plan['items'] if r.get('platform') == 'windows-x64')
        self.assertTrue(win_row['cached'])
        self.assertEqual(win_row['download_bytes'], 0)

        pack_path, pub_path = self._build_pack()
        pack_plan = asyncio.run(trip_kit.plan(
            COUNTRY,
            platforms=('windows-x64',),
            pack_path=pack_path,
            public_key_file=pub_path,
        ))
        self.assertEqual(pack_plan['verification'], 'pwpack+ed25519+sha256')
        self.assertEqual(pack_plan['download_bytes'], 0)
        self.assertTrue(all(r['cached'] for r in pack_plan['items'] if r['kind'] in ('servers', 'installer')))

    def test_build_and_verify_folder_and_zip(self):
        for fmt, lang in (('folder', 'ru'), ('zip', 'en'), ('zip', 'ar')):
            with self.subTest(fmt=fmt, lang=lang):
                dest = self.home / (f'kit-{fmt}-{lang}' + ('.zip' if fmt == 'zip' else ''))
                built = asyncio.run(trip_kit.build(
                    COUNTRY,
                    dest,
                    platforms=('windows-x64',),
                    include_iphone=True,
                    output_format=fmt,
                    language=lang,
                    cache_dir=self.cache / f'c-{fmt}-{lang}',
                    fetch=self.fetch,
                    sources=self.sources,
                    clock=lambda: NOW,
                ))
                self.assertTrue(built['ok'])
                self.assertTrue(built['verified'])
                self.assertTrue(dest.exists())
                self.assertEqual(built['country'], COUNTRY)
                self.assertEqual(built['country_servers'], 2)
                self.assertGreaterEqual(built['servers'], 3)
                self.assertTrue(built['has_iphone'])
                password = built['password']
                self.assertTrue(password)

                # Password must NOT appear anywhere inside the kit files.
                if fmt == 'folder':
                    for file in dest.rglob('*'):
                        if file.is_file():
                            self.assertNotIn(password.encode(), file.read_bytes(), file.name)
                    readme_html = (dest / f'README-{lang}.html').read_text(encoding='utf-8')
                    self.assertTrue((dest / 'servers' / f'trip-{COUNTRY.lower()}.pwopen').is_file())
                    self.assertTrue((dest / 'installers' / self.win_name).is_file())
                    self.assertTrue((dest / 'iphone' / f'iphone-{COUNTRY.lower()}-singbox.json').is_file())
                    self.assertTrue((dest / 'iphone' / f'iphone-{COUNTRY.lower()}-clash.yaml').is_file())
                else:
                    with zipfile.ZipFile(dest, 'r') as zf:
                        for name in zf.namelist():
                            self.assertNotIn(password.encode(), zf.read(name), name)
                        readme_html = zf.read(f'README-{lang}.html').decode('utf-8')
                if lang == 'ar':
                    self.assertIn('dir="rtl"', readme_html)

                checked = trip_kit.verify_kit(dest, password=password, clock=lambda: NOW)
                self.assertTrue(checked['ok'])
                self.assertGreaterEqual(checked['servers_verified'], 2)
                self.assertEqual(checked['installers_verified'], 1)
                self.assertEqual(checked['iphone_verified'], 2)

                # Offline verify without password still checks manifests, signatures and checksums.
                checked_no_pw = trip_kit.verify_kit(dest, clock=lambda: NOW)
                self.assertTrue(checked_no_pw['ok'])

    def test_build_from_verified_pwpack(self):
        pack_path, pub_path = self._build_pack()
        dest = self.home / 'kit-from-pack.zip'
        built = asyncio.run(trip_kit.build(
            'NL',
            dest,
            platforms=('windows-x64', 'macos-arm64'),
            include_iphone=True,
            output_format='zip',
            language='ru',
            pack_path=pack_path,
            public_key_file=pub_path,
            clock=lambda: NOW,
        ))
        self.assertTrue(built['verified'])
        self.assertEqual(built['installers'], [self.win_name, self.mac_name])
        checked = trip_kit.verify_kit(dest, password=built['password'], clock=lambda: NOW)
        self.assertTrue(checked['ok'])
        self.assertEqual(checked['installers_verified'], 2)

    def test_verify_rejects_tampering_expiry_extra_files_and_bad_signature(self):
        dest = self.home / 'tamper-kit'
        built = asyncio.run(trip_kit.build(
            COUNTRY,
            dest,
            platforms=('windows-x64',),
            include_iphone=True,
            output_format='folder',
            language='en',
            fetch=self.fetch,
            sources=self.sources,
            clock=lambda: NOW,
        ))

        # 1. Expired list rejected
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(dest, clock=lambda: NOW + signed_list.FRESH + 10)
        self.assertEqual(ctx.exception.code, 'expired_or_incomplete_list')

        # 2. Tampered file rejected
        readme = dest / 'README-en.txt'
        original = readme.read_bytes()
        readme.write_bytes(original + b'tampered')
        with self.assertRaises(UnblockError):
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        readme.write_bytes(original)

        # 3. Extra unexpected file rejected
        extra = dest / 'extra.txt'
        extra.write_text('surprise', encoding='utf-8')
        with self.assertRaises(UnblockError):
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        extra.unlink()

        # 4. Tampered SHA256SUMS.txt rejected
        sums = dest / trip_kit.SUMS
        orig_sums = sums.read_bytes()
        sums.write_bytes(orig_sums.replace(b'README-en.txt', b'README-xx.txt'))
        with self.assertRaises(UnblockError):
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        sums.write_bytes(orig_sums)

        # 5. Forged Ed25519 signature rejected at build time
        other_key = Ed25519PrivateKey.generate()
        bad_list = _signed_body(other_key, f'servers/{COUNTRY}.txt', _make_nodes_body(COUNTRY))
        with self.assertRaises(UnblockError) as ctx:
            asyncio.run(trip_kit.build(
                COUNTRY,
                self.home / 'bad-sig.zip',
                fetch=lambda url: bad_list,
                clock=lambda: NOW,
            ))
        self.assertEqual(ctx.exception.code, 'tripkit_no_servers')

        # 6. Refuses to overwrite existing destination
        with self.assertRaises(UnblockError) as ctx:
            asyncio.run(trip_kit.build(
                COUNTRY,
                dest,
                output_format='folder',
                fetch=self.fetch,
                sources=self.sources,
                clock=lambda: NOW,
            ))
        self.assertEqual(ctx.exception.code, 'destination_exists')

        # 7. Invalid country rejected
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.clean_country('ZZ')
        self.assertEqual(ctx.exception.code, 'invalid_country')
        self.assertTrue(built['password'])

    def test_verify_rejects_bad_installer_name_manifest_mismatch_forged_expiry_missing_pwopen(self):
        dest = self.home / 'strict-kit'
        asyncio.run(trip_kit.build(
            COUNTRY,
            dest,
            platforms=('windows-x64',),
            include_iphone=True,
            output_format='folder',
            language='ru',
            fetch=self.fetch,
            sources=self.sources,
            clock=lambda: NOW,
        ))
        def _resign_sums_and_manifest(folder: Path, manifest_edits: dict | None = None):
            payload = {}
            for p in sorted(folder.rglob('*')):
                if p.is_file() and p.name not in (trip_kit.SUMS, trip_kit.MANIFEST):
                    payload[p.relative_to(folder).as_posix()] = p.read_bytes()
            sums = trip_kit._sums_bytes(payload)
            (folder / trip_kit.SUMS).write_bytes(sums)
            all_files = dict(payload)
            all_files[trip_kit.SUMS] = sums
            manifest = json.loads((folder / trip_kit.MANIFEST).read_text(encoding='utf-8'))
            if manifest_edits:
                manifest.update(manifest_edits)
            manifest['files'] = [
                dict(path=rel, size=len(all_files[rel]), sha256=_sha(all_files[rel]))
                for rel in sorted(all_files)
            ]
            (folder / trip_kit.MANIFEST).write_bytes(trip_kit._canonical_json(manifest))

        orig_manifest = (dest / trip_kit.MANIFEST).read_bytes()
        orig_sums = (dest / trip_kit.SUMS).read_bytes()

        # 1. Forged future expires
        _resign_sums_and_manifest(dest, {'expires': NOW + 30 * 86400})
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'invalid_kit')
        (dest / trip_kit.MANIFEST).write_bytes(orig_manifest)
        (dest / trip_kit.SUMS).write_bytes(orig_sums)

        # 2. Mismatched manifest['installers']
        _resign_sums_and_manifest(dest, {'installers': []})
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'file_mismatch')
        (dest / trip_kit.MANIFEST).write_bytes(orig_manifest)
        (dest / trip_kit.SUMS).write_bytes(orig_sums)

        # 3. Mismatched has_iphone
        _resign_sums_and_manifest(dest, {'has_iphone': False})
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'file_mismatch')
        (dest / trip_kit.MANIFEST).write_bytes(orig_manifest)
        (dest / trip_kit.SUMS).write_bytes(orig_sums)

        # 4. Arbitrary non-platform installer name
        evil = dest / 'installers' / 'evil.exe'
        evil.write_bytes(self.win_bytes)
        _resign_sums_and_manifest(dest, {'installers': [self.win_name, 'evil.exe']})
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'unexpected_file')
        evil.unlink()
        (dest / trip_kit.MANIFEST).write_bytes(orig_manifest)
        (dest / trip_kit.SUMS).write_bytes(orig_sums)

        # 5. Missing .pwopen file
        pwopen_path = dest / 'servers' / f'trip-{COUNTRY.lower()}.pwopen'
        pwopen_bytes = pwopen_path.read_bytes()
        pwopen_path.unlink()
        _resign_sums_and_manifest(dest)
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'invalid_kit')

        # 6. A .pwopen file of which only the first bytes are left
        pwopen_path.write_bytes(pwopen_bytes[:5])
        _resign_sums_and_manifest(dest)
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(dest, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'bundle_damaged')
        pwopen_path.write_bytes(pwopen_bytes)
        (dest / trip_kit.MANIFEST).write_bytes(orig_manifest)
        (dest / trip_kit.SUMS).write_bytes(orig_sums)

    def test_verify_rejects_zip_case_collision_and_spoofed_size(self):
        # Case collision
        bad_case = self.home / 'case-collision.zip'
        with zipfile.ZipFile(bad_case, 'w') as zf:
            zf.writestr('README-en.txt', b'a')
            zf.writestr('readme-en.txt', b'b')
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(bad_case, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'unsafe_path')

        # Spoofed file_size header (zip bomb defense)
        valid_zip = self.home / 'valid.zip'
        asyncio.run(trip_kit.build(COUNTRY, valid_zip, include_iphone=False, language='en', fetch=self.fetch, sources=self.sources, clock=lambda: NOW))
        with zipfile.ZipFile(valid_zip, 'r') as src:
            first = src.infolist()[0]
            data = src.read(first)
        spoofed = self.home / 'spoofed.zip'
        with zipfile.ZipFile(spoofed, 'w', compression=zipfile.ZIP_DEFLATED) as dst:
            info = zipfile.ZipInfo(first.filename)
            info.compress_type = zipfile.ZIP_DEFLATED
            dst.writestr(info, data)
        raw = bytearray(spoofed.read_bytes())
        # Zero out the uncompressed size field in the central directory record so declared < actual
        cd_idx = raw.rfind(b'PK\x01\x02')
        raw[cd_idx + 24:cd_idx + 28] = b'\x01\x00\x00\x00'
        spoofed.write_bytes(raw)
        with self.assertRaises(UnblockError) as ctx:
            trip_kit.verify_kit(spoofed, clock=lambda: NOW)
        self.assertEqual(ctx.exception.code, 'invalid_kit')

    def test_pack_missing_platform_refuses_offline_and_corrupt_cache_does_not_fail_build(self):
        pack_path, pub_path = self._build_pack()
        net_called = []
        with self.assertRaises(UnblockError) as ctx:
            asyncio.run(trip_kit.build(
                COUNTRY,
                self.home / 'pack-missing.zip',
                platforms=('linux-arm64',),
                pack_path=pack_path,
                public_key_file=pub_path,
                fetch=lambda url: net_called.append(url),
                clock=lambda: NOW,
            ))
        self.assertEqual(ctx.exception.code, 'missing_or_unknown_file')
        self.assertEqual(net_called, [])

        with self.assertRaises(UnblockError) as ctx:
            asyncio.run(trip_kit.plan(
                COUNTRY,
                platforms=('linux-arm64',),
                pack_path=pack_path,
                public_key_file=pub_path,
                fetch=lambda url: net_called.append(url),
            ))
        self.assertEqual(ctx.exception.code, 'missing_or_unknown_file')
        self.assertEqual(net_called, [])

        # Pre-populate cache_dir with a corrupted file under the same installer name
        corrupt_cache = self.home / 'corrupt-cache'
        corrupt_cache.mkdir()
        (corrupt_cache / self.win_name).write_bytes(b'corrupted-bytes')
        dest = self.home / 'after-corrupt-cache.zip'
        built = asyncio.run(trip_kit.build(
            COUNTRY,
            dest,
            platforms=('windows-x64',),
            cache_dir=corrupt_cache,
            fetch=self.fetch,
            sources=self.sources,
            clock=lambda: NOW,
        ))
        self.assertTrue(built['verified'])

    def test_memo_without_installers_and_localized_headers(self):
        for lang, col_file, col_bytes in (('ru', 'Файл', 'Байты'), ('ar', 'الملف', 'بايت')):
            txt, page = trip_kit._render_memo(
                lang, COUNTRY, NOW, NOW + signed_list.FRESH, 3, 2, [], ['iphone/a.json'],
                [dict(path='servers/fresh.txt', size=100, sha256='0' * 64)],
            )
            txt_s = txt.decode('utf-8')
            page_s = page.decode('utf-8')
            # No installer step when no installers selected; steps stay numbered 1, 2, 3
            self.assertIn('  1. ', txt_s)
            self.assertIn('  2. ', txt_s)
            self.assertIn('  3. ', txt_s)
            self.assertNotIn('  4. ', txt_s)
            self.assertNotIn('installers/', txt_s)
            self.assertIn('<ol>', page_s)
            self.assertIn(f'<th>{col_file}</th><th>{col_bytes}</th>', page_s)
            if lang == 'ar':
                self.assertIn('dir="rtl"', page_s)


if __name__ == '__main__':
    unittest.main()
