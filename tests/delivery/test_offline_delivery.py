"""Portable offline delivery folder tests using synthetic files only. Nothing is downloaded or run."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
import html
import io
import json
import os
import shlex
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from proxy_workbench import __main__ as app
from proxy_workbench.delivery import offline_delivery as delivery_mod
from proxy_workbench.delivery import offline_kit as kit
from proxy_workbench.delivery import portable_verify
from proxy_workbench.vpn import distribution as dist
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.vpn.exits import VpnError
from tests.support.offline_guard import offline_network
from tests.delivery.test_offline_kit import VERSION, add_compatible, body, pack, sha


def make_dmg(size=2048):
    assert size > 512
    payload = bytearray(b'SYNTH-DMG-' + b'A' * (size - 10))
    trailer = bytearray(512)
    trailer[:4] = b'koly'
    trailer[8:12] = (512).to_bytes(4, 'big')
    payload[-512:] = trailer
    return bytes(payload)


def make_pe():
    stub = bytearray(256)
    stub[:2] = b'MZ'
    stub[60] = 64
    stub[64:70] = b'PE\0\0L\1'
    stub[86] = 2
    stub[88:90] = b'\x0b\x01'
    return bytes(stub)


def make_zip():
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('ProxyWorkbench.txt', b'synthetic-zip-payload')
    return stream.getvalue()


def make_targz():
    return gzip.compress(b'synthetic-tar-payload', mtime=0)


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class OfflineDeliveryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.manifest = self.home / 'pins.json'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.target = self.enterContext(patch.object(dist, '_target', return_value='linux-amd64'))
        self.http = self.enterContext(patch.object(dist, 'HTTPSConnection', side_effect=AssertionError('network')))
        for name in ('system', 'execv', 'execve', 'posix_spawn', 'startfile'):
            if hasattr(os, name):
                self.enterContext(patch.object(os, name, side_effect=AssertionError('execute')))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('execute')))
        self.enterContext(patch('subprocess.run', side_effect=AssertionError('execute')))

        self.downloads = self.home / 'PRIVATE-downloads'
        self.downloads.mkdir()
        self.archives = {}
        targets = {}
        for target in kit.PLATFORMS:
            content = pack(target)
            member = f'mihomo-{target}.exe' if target.startswith('windows-') else None
            name = f'mihomo-{target}-{VERSION}.' + ('zip' if member else 'gz')
            binary = body(target)
            targets[target] = dict(
                archive=name,
                archive_size=len(content),
                archive_sha256=sha(content),
                size=len(binary),
                sha256=sha(binary),
                member=member,
            )
            archive_path = self.downloads / f'download-{target}.bin'
            archive_path.write_bytes(content)
            self.archives[target] = archive_path
        self.manifest.write_text(json.dumps(dict(version=VERSION, targets=targets)), encoding='utf-8')

        self.app_name = f'proxy-workbench-{PRODUCT_VERSION}-macos-arm64.dmg'
        self.app_bytes = make_dmg()
        self.app_path = self.downloads / self.app_name
        self.app_path.write_bytes(self.app_bytes)
        self.app_sha = sha(self.app_bytes)
        self.delivery = self.home / 'PRIVATE-delivery'

    def cli(self, *args, via_app=False):
        out, err = io.StringIO(), io.StringIO()
        argv = ['offline-kit', *map(str, args)] if via_app else [*map(str, args)]
        with redirect_stdout(out), redirect_stderr(err):
            code = app.main(argv) if via_app else kit.main(argv)
        self.assertEqual(err.getvalue(), '')
        text = out.getvalue()
        result = json.loads(text)
        self.assertEqual(code, 0 if result['ok'] else 1)
        for marker in ('PRIVATE', str(self.home)):
            self.assertNotIn(marker, text)
        return result

    def create_sample(self, *targets, via_app=False):
        targets = targets or ('linux-amd64', 'windows-amd64')
        return self.cli(
            'create-delivery',
            '--delivery', self.delivery,
            '--app', self.app_path,
            '--app-sha256', self.app_sha,
            '--app-version', PRODUCT_VERSION,
            *[self.archives[t] for t in targets],
            via_app=via_app,
        )

    def assert_verify_refused(self, code, *, sha256=None, details_check=True):
        trusted = self.app_sha if sha256 is None else sha256
        with self.assertRaises(VpnError) as caught:
            delivery_mod.verify_delivery(self.delivery, app_sha256=trusted)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(
            self.cli('verify-delivery', '--delivery', self.delivery, '--app-sha256', trusted),
            dict(ok=False, code=code),
        )
        if details_check:
            detailed = self.cli(
                'verify-delivery', '--delivery', self.delivery, '--app-sha256', trusted, '--details'
            )
            self.assertFalse(detailed['ok'])
            self.assertEqual(detailed['code'], code)
            self.assertIn('components', detailed)
            return detailed
        return None

    def test_happy_path_and_interoperability_with_existing_offline_kit(self):
        created = self.create_sample('windows-amd64', 'linux-amd64', via_app=True)
        self.assertTrue(created['ok'])
        self.assertEqual(created['format'], 1)
        self.assertEqual(created['app']['filename'], self.app_name)
        self.assertEqual(created['app']['kind'], 'macos-dmg')
        self.assertEqual(created['app']['size'], len(self.app_bytes))
        self.assertEqual(created['app']['sha256'], self.app_sha)
        self.assertEqual(created['app']['version'], PRODUCT_VERSION)
        self.assertEqual(created['cores']['platforms'], ['linux-amd64', 'windows-amd64'])
        self.assertFalse(created['warnings']['code_signature_verified'])
        self.assertFalse(created['warnings']['notarization_verified'])

        verified = self.cli(
            'verify-delivery', '--delivery', self.delivery,
            '--app-sha256', self.app_sha.upper(),
            '--app-version', PRODUCT_VERSION,
            '--app-name', self.app_name,
            '--details',
            via_app=True,
        )
        self.assertTrue(verified['ok'])
        self.assertEqual(verified['components']['app'], 'matches_trusted_sha256')
        self.assertEqual(verified['components']['manifest'], 'canonical')
        self.assertEqual(verified['components']['guide_html'], 'canonical')
        self.assertEqual(verified['components']['guide_text'], 'canonical')
        self.assertEqual(verified['components']['core_listing'], 'canonical')
        self.assertEqual(verified['components']['cores'], {
            'linux-amd64': 'matches_pin',
            'windows-amd64': 'matches_pin',
        })

        # Existing offline_kit.verify and offline_kit.install work unchanged on cores/
        cores_dir = self.delivery / delivery_mod.CORES_DIR
        self.assertEqual(
            kit.verify(cores_dir),
            dict(ok=True, code='ok', version=VERSION, platforms=['linux-amd64', 'windows-amd64']),
        )
        data = self.home / 'PRIVATE-data'
        installed = kit.install(cores_dir, data)
        self.assertTrue(installed['ok'])
        self.assertEqual(dist.resolve(data).read_bytes(), body('linux-amd64'))

        # Inspect manifest and guides (RU + EN, warnings, licenses, CSP, no secrets/local paths)
        manifest_text = (self.delivery / delivery_mod.MANIFEST).read_text(encoding='utf-8')
        manifest_json = json.loads(manifest_text)
        self.assertEqual(manifest_json['app']['sha256'], self.app_sha)
        self.assertEqual(manifest_json['app']['size'], len(self.app_bytes))
        self.assertFalse(manifest_json['signature_warning']['code_signature_verified'])
        self.assertEqual(manifest_json['license_notice']['app']['license'], 'AGPL-3.0-only')
        self.assertEqual(manifest_json['license_notice']['cores']['license'], 'GNU General Public License v3')

        guide_html = (self.delivery / delivery_mod.GUIDE_HTML).read_text(encoding='utf-8')
        guide_txt = (self.delivery / delivery_mod.GUIDE_TEXT).read_text(encoding='utf-8')
        for doc in (guide_html, guide_txt):
            self.assertIn(self.app_name, doc)
            self.assertIn(self.app_sha, doc)
            self.assertIn(PRODUCT_VERSION, doc)
            self.assertIn('AGPL-3.0-only', doc)
            self.assertIn('GNU General Public License v3', doc)
            self.assertIn('verify_release.py', doc)
            self.assertIn('update_preflight', doc)
            self.assertIn('Предупреждение о подписи', doc)
            self.assertIn('Signature Warning', doc)
            self.assertIn('Русская инструкция' if doc is guide_html else '[RU]', doc)
            self.assertIn('English Guide' if doc is guide_html else '[EN]', doc)
            for forbidden in ('PRIVATE', str(self.home), 'download-', '<script', 'client.apk'):
                self.assertNotIn(forbidden, doc)
        self.assertIn("default-src 'none'", guide_html)

    def test_compatible_delivery_guides_and_verification_bind_every_variant(self):
        self.archives.update(add_compatible(self.manifest, self.downloads))
        made = self.create_sample(*reversed(self.archives), via_app=True)
        self.assertEqual(made['cores']['platforms'], list(kit.PLATFORMS + dist.COMPATIBLE_TARGETS))
        report = self.cli('verify-delivery', '--delivery', self.delivery, '--app-sha256', self.app_sha,
                          '--details', via_app=True)
        self.assertTrue(report['ok'])
        self.assertEqual(report['components']['cores'], {key: 'matches_pin' for key in self.archives})
        for name in (delivery_mod.GUIDE_TEXT, delivery_mod.GUIDE_HTML):
            text = html.unescape((self.delivery / name).read_text(encoding='utf-8'))
            self.assertEqual(text.count('delivery-signature verify'), 2)
            self.assertEqual(text.count('--cpu standard'), 2)
            self.assertEqual(text.count('vpn --cpu compatible'), 6)
            for target in dist.COMPATIBLE_TARGETS:
                archive = kit._kit_pins()[target].archive
                self.assertEqual(text.count(f'--archive "<delivery-dir>/cores/{archive}"'), 2)
        cores = self.delivery / 'cores'
        archive = cores / f'mihomo-linux-amd64-compatible-{VERSION}.gz'
        archive.write_bytes(self.archives['linux-amd64'].read_bytes())
        result = self.assert_verify_refused('archive_mismatch')
        self.assertEqual(result['components']['cores']['linux-amd64-compatible'], 'archive_mismatch')
        with patch.object(dist, 'install', side_effect=AssertionError('incomplete kit')):
            self.assertEqual(self.cli('install', '--kit', cores, '--data', self.home / 'data',
                                      '--cpu', 'standard', via_app=True)['code'], 'archive_mismatch')
        archive.unlink()
        result = self.assert_verify_refused('listing_mismatch')
        self.assertEqual(result['components']['cores']['linux-amd64-compatible'], 'missing')

    def test_only_compatible_guide_offers_no_standard_install(self):
        self.archives.update(add_compatible(self.manifest, self.downloads))
        target = 'windows-amd64-compatible'
        self.assertTrue(self.create_sample(target, via_app=True)['ok'])
        for name in (delivery_mod.GUIDE_TEXT, delivery_mod.GUIDE_HTML):
            text = html.unescape((self.delivery / name).read_text(encoding='utf-8'))
            self.assertEqual(text.count('vpn --cpu compatible'), 2)
            self.assertNotIn('install --kit', text)
            self.assertNotIn('linux-amd64', text)
        self.target.return_value = 'windows-amd64'
        data = self.home / 'data'
        line = next(line for line in text.splitlines() if 'vpn --cpu compatible' in line)
        argv = shlex.split(line)
        self.assertEqual(argv[:4], ['python', '-m', 'proxy_workbench', 'vpn'])
        paths = {'<delivery-dir>': self.delivery, '<data-dir>': data}
        for placeholder, path in paths.items():
            argv = [arg.replace(placeholder, str(path)) for arg in argv]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(app.main(argv[3:]), 0)
        self.assertEqual(json.loads(output.getvalue())['cpu'], 'compatible')
        self.assertEqual(dist.resolve(data).read_bytes(), body(target))
        data = self.home / 'offline install'
        result = self.cli('install', '--kit', self.delivery / 'cores', '--data', data,
                          '--cpu', 'compatible', via_app=True)
        self.assertTrue(result['ok'])
        self.assertEqual(dist.resolve(data).read_bytes(), body(target))

    def test_independent_cli_sha256_is_sole_trust_anchor(self):
        self.create_sample('linux-amd64')
        # Missing/malformed SHA-256
        for bad in ('', 'abc', 'g' * 64):
            self.assert_verify_refused('trusted_app_sha256_required', sha256=bad, details_check=False)
        # Wrong SHA-256
        self.assert_verify_refused('app_mismatch', sha256='0' * 64)

        # Even if attacker replaces the app AND rewrites OFFLINE-DELIVERY.json to match,
        # verification against the owner's trusted CLI SHA-256 still refuses.
        forged_bytes = make_dmg(1536)
        forged_sha = sha(forged_bytes)
        (self.delivery / delivery_mod.APP_DIR / self.app_name).write_bytes(forged_bytes)
        manifest_path = self.delivery / delivery_mod.MANIFEST
        manifest_data = json.loads(manifest_path.read_text(encoding='utf-8'))
        manifest_data['app']['sha256'] = forged_sha
        manifest_data['app']['size'] = len(forged_bytes)
        manifest_path.write_text(json.dumps(manifest_data), encoding='utf-8')
        report = self.assert_verify_refused('app_mismatch')
        self.assertEqual(report['components']['app'], 'app_mismatch')

    def test_supported_containers_and_forbidden_app_formats(self):
        valid_cases = [
            ('proxy-workbench-3.1.0-windows-x64-setup.exe', make_pe(), 'windows-executable'),
            ('proxy-workbench-3.1.0-windows-x64-portable-kit.zip', make_zip(), 'archive-zip'),
            ('proxy_workbench-3.1.0-py3-none-any.whl', make_zip(), 'wheel'),
            ('proxy-workbench-3.1.0.tar.gz', make_targz(), 'source-archive'),
        ]
        for index, (filename, content, expected_kind) in enumerate(valid_cases):
            src = self.downloads / filename
            src.write_bytes(content)
            out_dir = self.home / f'delivery-{index}'
            res = self.cli(
                'create-delivery', '--delivery', out_dir,
                '--app', src, '--app-sha256', sha(content),
                self.archives['linux-amd64'],
            )
            self.assertEqual(res['app']['kind'], expected_kind)

        # Format-swapped containers
        for filename, bogus in (
            ('fake.dmg', b'not-a-dmg' * 100),
            ('fake.exe', b'not-an-exe' * 100),
            ('fake.zip', b'not-a-zip' * 10),
        ):
            src = self.downloads / filename
            src.write_bytes(bogus)
            res = self.cli(
                'create-delivery', '--delivery', self.home / f'bad-{filename}',
                '--app', src, '--app-sha256', sha(bogus),
                self.archives['linux-amd64'],
            )
            self.assertEqual(res, dict(ok=False, code='unexpected_container'))

        # Forbidden file types (.env, .yaml, .json, .apk, .txt)
        for filename in ('secret.env', 'config.yaml', 'state.json', 'mobile-client.apk', 'notes.txt'):
            src = self.downloads / filename
            src.write_bytes(b'payload')
            res = self.cli(
                'create-delivery', '--delivery', self.home / f'forbid-{filename}',
                '--app', src, '--app-sha256', sha(b'payload'),
                self.archives['linux-amd64'],
            )
            self.assertEqual(res, dict(ok=False, code='unsupported_app_format'))

        # Passing a pinned mihomo archive as --app is refused
        core_bytes = self.archives['windows-amd64'].read_bytes()
        core_named = self.downloads / 'renamed.zip'
        core_named.write_bytes(core_bytes)
        res = self.cli(
            'create-delivery', '--delivery', self.home / 'core-as-app',
            '--app', core_named, '--app-sha256', sha(core_bytes),
            self.archives['linux-amd64'],
        )
        self.assertEqual(res, dict(ok=False, code='app_matches_core'))

    def test_streaming_chunked_copy_and_verify(self):
        large_dmg = make_dmg(10240)
        large_app = self.downloads / f'proxy-workbench-{PRODUCT_VERSION}-macos-x86_64.dmg'
        large_app.write_bytes(large_dmg)
        with patch.object(dist, '_CHUNK', 64):
            created = self.cli(
                'create-delivery', '--delivery', self.delivery,
                '--app', large_app, '--app-sha256', sha(large_dmg),
                self.archives['linux-amd64'],
            )
            self.assertTrue(created['ok'])
            verified = self.cli(
                'verify-delivery', '--delivery', self.delivery,
                '--app-sha256', sha(large_dmg), '--details',
            )
            self.assertTrue(verified['ok'])
        self.assertEqual((self.delivery / delivery_mod.APP_DIR / large_app.name).read_bytes(), large_dmg)

    def test_tampering_extra_files_and_missing_components(self):
        self.create_sample('linux-amd64', 'darwin-arm64')

        # Extra file in root, app/, cores/, and extra directory
        for extra_path in (
            self.delivery / 'stray.txt',
            self.delivery / delivery_mod.APP_DIR / 'stray.dmg',
            self.delivery / delivery_mod.CORES_DIR / '.DS_Store',
        ):
            extra_path.write_bytes(b'x')
            self.assert_verify_refused('unexpected_file')
            extra_path.unlink()
        (self.delivery / 'extra-dir').mkdir()
        self.assert_verify_refused('unexpected_file')
        (self.delivery / 'extra-dir').rmdir()

        # App version and name mismatches
        self.assertEqual(
            self.cli('verify-delivery', '--delivery', self.delivery, '--app-sha256', self.app_sha,
                     '--app-version', '9.9.9')['code'],
            'version_mismatch',
        )
        self.assertEqual(
            self.cli('verify-delivery', '--delivery', self.delivery, '--app-sha256', self.app_sha,
                     '--app-name', 'other.dmg')['code'],
            'app_name_mismatch',
        )

        # Tamper HTML guide, text guide, manifest, core listing, core archive
        html_path = self.delivery / delivery_mod.GUIDE_HTML
        html_orig = html_path.read_bytes()
        html_path.write_bytes(html_orig.replace(b'Signature Warning', b'Modified Warning'))
        self.assertEqual(self.assert_verify_refused('guide_mismatch')['components']['guide_html'], 'guide_mismatch')
        html_path.write_bytes(html_orig)

        txt_path = self.delivery / delivery_mod.GUIDE_TEXT
        txt_orig = txt_path.read_bytes()
        txt_path.write_bytes(txt_orig + b'\nextra')
        self.assertEqual(self.assert_verify_refused('guide_mismatch')['components']['guide_text'], 'guide_mismatch')
        txt_path.write_bytes(txt_orig)

        manifest_path = self.delivery / delivery_mod.MANIFEST
        manifest_orig = manifest_path.read_bytes()
        manifest_path.write_bytes(manifest_orig.replace(b'"format": 1', b'"format": 2'))
        self.assertEqual(self.assert_verify_refused('manifest_mismatch')['components']['manifest'], 'manifest_mismatch')
        manifest_path.write_bytes(manifest_orig)

        listing_path = self.delivery / delivery_mod.CORES_DIR / kit.LISTING
        listing_orig = listing_path.read_bytes()
        listing_path.write_bytes(listing_orig + b'tamper')
        self.assertEqual(
            self.assert_verify_refused('listing_mismatch')['components']['core_listing'],
            'listing_mismatch',
        )
        listing_path.write_bytes(listing_orig)

        core_path = self.delivery / delivery_mod.CORES_DIR / f'mihomo-linux-amd64-{VERSION}.gz'
        core_orig = core_path.read_bytes()
        core_path.write_bytes(bytes([core_orig[0] ^ 1]) + core_orig[1:])
        self.assertEqual(
            self.assert_verify_refused('archive_mismatch')['components']['cores']['linux-amd64'],
            'archive_mismatch',
        )
        core_path.write_bytes(core_orig)

        # Missing components
        manifest_path.unlink()
        self.assert_verify_refused('manifest_missing')
        manifest_path.write_bytes(manifest_orig)

        html_path.unlink()
        self.assert_verify_refused('guide_missing')
        html_path.write_bytes(html_orig)

        app_file = self.delivery / delivery_mod.APP_DIR / self.app_name
        app_file.unlink()
        self.assert_verify_refused('app_missing')

    @unittest.skipUnless(os.name == 'posix', 'POSIX links')
    def test_symlinks_hardlinks_and_unsafe_paths_are_refused(self):
        self.create_sample('linux-amd64')
        alias = self.home / 'alias'
        alias.symlink_to(self.delivery, target_is_directory=True)
        self.assertEqual(
            self.cli('verify-delivery', '--delivery', alias, '--app-sha256', self.app_sha)['code'],
            'unsafe_path',
        )
        self.assertEqual(
            self.cli('create-delivery', '--delivery', alias / 'nested',
                     '--app', self.app_path, '--app-sha256', self.app_sha,
                     self.archives['linux-amd64'])['code'],
            'unsafe_path',
        )
        self.assertFalse((self.delivery / 'nested').exists())

        # Hardlink and symlink inside app/
        app_file = self.delivery / delivery_mod.APP_DIR / self.app_name
        outside = self.home / 'outside.dmg'
        app_file.rename(outside)
        os.link(outside, app_file)
        self.assert_verify_refused('unsafe_path')
        app_file.unlink()
        app_file.symlink_to(outside)
        self.assertEqual(self.assert_verify_refused('unexpected_file')['components']['app'], 'unsafe_path')
        app_file.unlink()
        outside.rename(app_file)

        # Symlinked guide
        guide = self.delivery / delivery_mod.GUIDE_TEXT
        guide_bak = self.home / 'guide.txt'
        guide.rename(guide_bak)
        guide.symlink_to(guide_bak)
        self.assert_verify_refused('unexpected_file')
        guide.unlink()
        guide_bak.rename(guide)

        # Traversal in path
        self.assertEqual(
            self.cli('verify-delivery', '--delivery', self.delivery / '..' / 'PRIVATE-delivery',
                     '--app-sha256', self.app_sha)['code'],
            'unsafe_path',
        )

    def test_no_overwrite_and_atomic_cleanup_on_failure(self):
        self.delivery.mkdir()
        (self.delivery / 'keep.txt').write_text('keep', encoding='ascii')
        self.assertEqual(self.create_sample('linux-amd64'), dict(ok=False, code='delivery_exists'))
        self.assertEqual((self.delivery / 'keep.txt').read_text(encoding='ascii'), 'keep')
        (self.delivery / 'keep.txt').unlink()
        self.delivery.rmdir()

        self.delivery.write_bytes(b'keep-file')
        self.assertEqual(self.create_sample('linux-amd64'), dict(ok=False, code='delivery_exists'))
        self.assertEqual(self.delivery.read_bytes(), b'keep-file')
        self.delivery.unlink()

        # Simulated fsync error mid-creation leaves no partial folder
        real_fsync = os.fsync
        calls = []

        def fail_third(fd):
            calls.append(fd)
            if len(calls) == 3:
                raise OSError('PRIVATE-disk-full')
            return real_fsync(fd)

        with patch.object(delivery_mod.os, 'fsync', fail_third):
            res = self.create_sample('linux-amd64', 'windows-arm64')
        self.assertEqual(res, dict(ok=False, code='storage_error'))
        self.assertFalse(self.delivery.exists())

    def test_toctou_mutation_during_verify_and_create(self):
        self.create_sample('linux-amd64')
        original_check = delivery_mod._verify_core_archive_in_kit

        def mutate_app_during_verify(path, pin):
            original_check(path, pin)
            app_file = self.delivery / delivery_mod.APP_DIR / self.app_name
            tmp = self.home / 'swap.dmg'
            tmp.write_bytes(app_file.read_bytes())
            tmp.replace(app_file)

        with patch.object(delivery_mod, '_verify_core_archive_in_kit', side_effect=mutate_app_during_verify):
            self.assert_verify_refused('changed_file', details_check=False)
            with self.assertRaises(VpnError) as caught:
                delivery_mod.verify_delivery(self.delivery, app_sha256=self.app_sha, details=True)
            self.assertEqual(caught.exception.code, 'changed_file')
            self.assertEqual(
                self.cli('verify-delivery', '--delivery', self.delivery, '--app-sha256', self.app_sha, '--details'),
                dict(ok=False, code='changed_file'),
            )

        # Mutation between create pre-verify and stream-copy leaves no partial delivery
        self.delivery = self.home / 'PRIVATE-delivery-toctou'
        original_verify = delivery_mod._verify_app_file

        def mutate_source(path, expected_sha256):
            result = original_verify(path, expected_sha256)
            tmp = self.home / 'src-swap.dmg'
            tmp.write_bytes(self.app_bytes)
            tmp.replace(self.app_path)
            return result

        with patch.object(delivery_mod, '_verify_app_file', side_effect=mutate_source):
            res = self.create_sample('linux-amd64')
        self.assertEqual(res, dict(ok=False, code='changed_file'))
        self.assertFalse(self.delivery.exists())

    def test_atomic_publication_loses_race_without_overwriting_other_folder(self):
        publish = kit.corporate_bundle._publish

        def race(parent, source, target):
            self.assertFalse(self.delivery.exists())
            self.assertTrue((self.home / source / delivery_mod.MANIFEST).is_file())
            self.delivery.mkdir()
            (self.delivery / 'other.txt').write_bytes(b'other')
            publish(parent, source, target)

        with patch.object(kit.corporate_bundle, '_publish', side_effect=race):
            self.assertEqual(self.create_sample(), dict(ok=False, code='delivery_exists'))
        self.assertEqual((self.delivery / 'other.txt').read_bytes(), b'other')
        self.assertEqual(list(self.home.glob('.pwb-kit-*')), [])

    def test_cleanup_keeps_replaced_file_in_staging_folder(self):
        competing = []

        def replace_then_fail(folder, **kwargs):
            path = folder / delivery_mod.APP_DIR / self.app_name
            tmp = self.home / 'replacement'
            tmp.write_bytes(b'other')
            tmp.replace(path)
            competing.append(path)
            raise VpnError('changed_file')

        with patch.object(delivery_mod, 'verify_delivery', side_effect=replace_then_fail):
            self.assertEqual(self.create_sample(), dict(ok=False, code='changed_file'))
        self.assertFalse(self.delivery.exists())
        self.assertEqual(competing[0].read_bytes(), b'other')

    @unittest.skipUnless(os.name == 'posix', 'POSIX links')
    def test_cleanup_never_follows_replaced_parent(self):
        outside = self.home / 'separate'
        outside.mkdir()
        protected = outside / self.app_name
        protected.write_bytes(b'other')

        def replace_then_fail(folder, **kwargs):
            app_dir = folder / delivery_mod.APP_DIR
            app_dir.rename(self.home / 'moved')
            app_dir.symlink_to(outside, target_is_directory=True)
            raise VpnError('changed_file')

        with patch.object(delivery_mod, 'verify_delivery', side_effect=replace_then_fail):
            self.assertEqual(self.create_sample(), dict(ok=False, code='changed_file'))
        self.assertFalse(self.delivery.exists())
        self.assertEqual(protected.read_bytes(), b'other')

    def test_parent_replaced_during_source_hashing_is_refused(self):
        original = delivery_mod._verify_app_file
        parent = self.home / 'destination'
        parent.mkdir()
        self.delivery = parent / 'kit'

        def swap(path, trusted):
            info = original(path, trusted)
            parent.rename(self.home / 'moved')
            parent.mkdir()
            return info

        with patch.object(delivery_mod, '_verify_app_file', side_effect=swap):
            self.assertEqual(self.create_sample(), dict(ok=False, code='changed_file'))
        self.assertEqual(list(parent.iterdir()), [])

    def test_app_changed_after_final_verification_is_never_published(self):
        verify = delivery_mod.verify_delivery

        def mutate(folder, **kwargs):
            result = verify(folder, **kwargs)
            (folder / delivery_mod.APP_DIR / self.app_name).write_bytes(b'changed')
            return result

        with patch.object(delivery_mod, 'verify_delivery', side_effect=mutate):
            self.assertEqual(self.create_sample(), dict(ok=False, code='changed_file'))
        self.assertFalse(self.delivery.exists())

    def test_refuses_credential_filenames_and_known_core_binary_as_app(self):
        self.app_path = self.downloads / ('pwk_' + 'X' * 12 + '_PRIVATE.dmg')
        self.app_path.write_bytes(self.app_bytes)
        self.assertEqual(self.create_sample(), dict(ok=False, code='invalid_app_name'))
        self.app_path = self.downloads / 'renamed.exe'
        binary = body('windows-amd64')
        self.app_path.write_bytes(binary)
        self.app_sha = sha(binary)
        self.assertEqual(self.create_sample(), dict(ok=False, code='app_matches_core'))
        self.assertFalse(self.delivery.exists())

    def test_refuses_core_with_trusted_archive_hash_but_wrong_binary(self):
        manifest = json.loads(self.manifest.read_text())
        manifest['targets']['linux-amd64']['sha256'] = '0' * 64
        self.manifest.write_text(json.dumps(manifest), encoding='utf-8')
        self.assertEqual(self.create_sample('linux-amd64'), dict(ok=False, code='binary_mismatch'))
        self.assertFalse(self.delivery.exists())

    def test_portable_delivery_uses_external_digest_without_changing_format(self):
        files = {name: b'fixture' for name in portable_verify.REQUIRED}
        files[portable_verify.MANIFEST] = portable_verify.manifest_for(files)
        package = portable_verify.archive_bytes(files)
        app_path = self.downloads / 'Workbench portable.zip'
        app_path.write_bytes(package)
        digest = sha(package)
        args = ('--delivery', self.delivery, '--app-sha256', digest.upper(), '--portable-zip')
        made = self.cli('create-delivery', *args, '--app', app_path, self.archives['linux-amd64'], via_app=True)
        self.assertEqual(made['format'], 1)
        self.assertEqual(made['portable_zip']['zip_sha256'], digest)
        self.assertEqual(made['portable_zip']['manifest_sha256'], sha(files[portable_verify.MANIFEST]))
        app_path.unlink()
        check = self.cli('verify-delivery', *args, '--details', via_app=True)
        self.assertTrue(check['ok'])
        self.assertEqual(check['portable_zip'], made['portable_zip'])
        self.assertEqual(check['components']['portable_zip'], 'canonical')
        legacy = self.cli('verify-delivery', '--delivery', self.delivery, '--app-sha256', digest)
        self.assertTrue(legacy['ok'])
        self.assertNotIn('portable_zip', legacy)

        copy = self.delivery / 'app' / app_path.name
        files['LICENSE'] = b'changed'
        copy.write_bytes(portable_verify.archive_bytes(files))
        self.assertEqual(self.cli('verify-delivery', *args)['code'], 'app_mismatch')
        copy.unlink()
        missing = self.cli('verify-delivery', *args, '--details')
        self.assertEqual(missing['code'], 'app_missing')
        self.assertEqual(missing['components']['portable_zip'], 'not_checked')

    def test_portable_mode_refuses_other_zips_even_with_matching_hash(self):
        app_path = self.downloads / 'sample.zip'
        files = {name: b'fixture' for name in portable_verify.REQUIRED}
        files[portable_verify.MANIFEST] = portable_verify.manifest_for(files)
        files.pop('proxy_workbench/__main__.py')
        for data in (portable_verify.archive_bytes(files), make_zip()):
            app_path.write_bytes(data)
            args = ('--app', app_path, '--app-sha256', sha(data))
            self.assertEqual(self.cli('verify-portable', *args)['code'], 'invalid_portable_zip')
            self.assertEqual(self.cli('create-delivery', '--delivery', self.delivery, '--portable-zip',
                                      *args, self.archives['linux-amd64'])['code'], 'invalid_portable_zip')
            self.assertFalse(self.delivery.exists())
        self.assertEqual(self.cli('verify-portable', '--app', app_path, '--app-sha256', 'bad')['code'],
                         'trusted_app_sha256_required')
        self.assertTrue(self.cli('create-delivery', '--delivery', self.delivery, *args,
                                 self.archives['linux-amd64'])['ok'])
        strict = self.cli('verify-delivery', '--delivery', self.delivery, '--app-sha256', sha(data),
                          '--portable-zip', '--details')
        self.assertFalse(strict['ok'])
        self.assertEqual(strict['components']['portable_zip'], 'invalid_portable_zip')
        self.assertEqual(strict['components']['app'], 'matches_trusted_sha256')
        app_path.unlink()
        self.assertEqual(self.cli('verify-portable', *args)['code'], 'app_unavailable')

    def test_parser_exposes_existing_and_delivery_subcommands(self):
        parser = kit._parser()
        subparsers = next(a for a in parser._actions if hasattr(a, 'choices') and a.choices)
        self.assertEqual(
            set(subparsers.choices),
            {'create', 'verify', 'install', 'verify-portable', 'create-delivery', 'verify-delivery'},
        )
        output, errors = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(errors), self.assertRaises(SystemExit) as caught:
            kit.main(['verify-delivery', '--delivery', str(self.delivery)])
        self.assertEqual(caught.exception.code, 2)
        self.assertEqual(output.getvalue(), '')
        self.assertNotIn('PRIVATE', errors.getvalue())


if __name__ == '__main__':
    unittest.main()
