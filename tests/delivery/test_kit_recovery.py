"""Partial kit transfers with generated pins. Never install, run, or download a core."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as app
from proxy_workbench.delivery import offline_kit as kit
from proxy_workbench.vpn import distribution as dist
from tests.support.offline_guard import offline_network
from tests.delivery.test_offline_kit import VERSION, body, pack, sha


class KitRecovery(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.object(dist, 'install', side_effect=AssertionError('unexpected installation')))
        self.enterContext(patch.object(dist, 'HTTPSConnection', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected execution')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.folder = self.home / 'PRIVATE-kit'
        self.listing = self.folder / kit.LISTING
        self.manifest = self.home / 'pins.json'
        self.enterContext(patch.object(dist, '_MANIFEST', self.manifest))
        self.files = {}
        targets = {}
        for target in kit.PLATFORMS:
            data = pack(target)
            member = f'mihomo-{target}.exe' if target.startswith('windows-') else None
            name = f'mihomo-{target}-{VERSION}.' + ('zip' if member else 'gz')
            self.files[target] = self.folder / name
            targets[target] = dict(archive=name, archive_size=len(data), archive_sha256=sha(data),
                                   member=member, size=len(body(target)), sha256=sha(body(target)))
            (self.home / target).write_bytes(data)
        self.manifest.write_text(json.dumps(dict(version=VERSION, targets=targets)), encoding='utf-8')
        self.selected = ['darwin-arm64', 'linux-amd64', 'windows-amd64']
        kit.create(self.folder, [self.home / target for target in self.selected])

    def command(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = app.main(['offline-kit', *args, '--kit', str(self.folder)])
        self.assertEqual(err.getvalue(), '')
        report = json.loads(out.getvalue())
        self.assertEqual(status, 0 if report['ok'] else 1)
        for marker in ('PRIVATE', str(self.home), 'https://', 'mihomo-', 'simulated-binary'):
            self.assertNotIn(marker, out.getvalue())
        return report

    def refused(self, code):
        details = self.command('verify', '--details')
        self.assertFalse(details['ok'])
        self.assertEqual(details['code'], code)
        self.assertNotIn('platforms', details)
        expected = dict(ok=False, code=code)
        self.assertEqual(self.command('verify'), expected)
        self.assertEqual(self.command('install', '--data', str(self.home / 'data')), expected)
        self.assertFalse((self.home / 'data').exists())
        return details

    def test_subset_and_legacy_success(self):
        plain = dict(ok=True, code='ok', version=VERSION, platforms=self.selected)
        self.assertEqual(self.command('verify'), plain)
        self.assertEqual(self.command('verify', '--details'),
                         dict(plain, listing='canonical', listed_platforms=self.selected,
                              components=dict.fromkeys(self.selected, 'matches_pin')))

    def test_one_missing_one_damaged_and_one_intact(self):
        self.files['darwin-arm64'].unlink()
        archive = self.files['windows-amd64']
        raw = archive.read_bytes()
        archive.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
        before = {item.name: item.read_bytes() for item in self.folder.iterdir()}
        report = self.refused('archive_mismatch')
        self.assertEqual(report['listed_platforms'], self.selected)
        self.assertEqual(report['components'], {'darwin-arm64': 'missing', 'linux-amd64': 'matches_pin',
                                                'windows-amd64': 'archive_mismatch'})
        self.assertEqual(before, {item.name: item.read_bytes() for item in self.folder.iterdir()})

    def test_only_the_listing_survives(self):
        for target in self.selected:
            self.files[target].unlink()
        report = self.refused('empty_kit')
        self.assertEqual(report['components'], dict.fromkeys(self.selected, 'missing'))

    def test_bad_or_missing_listing_does_not_invent_missing_platforms(self):
        self.files['darwin-arm64'].unlink()
        report = self.refused('listing_mismatch')
        self.assertEqual(report['listing'], 'canonical')
        self.assertEqual(report['components']['darwin-arm64'], 'missing')
        self.listing.write_bytes(self.listing.read_bytes() + b'PRIVATE extra text')
        for code in ('listing_mismatch', 'listing_missing'):
            report = self.refused(code)
            self.assertIsNone(report['listed_platforms'])
            self.assertEqual(report['listing'], code)
            self.assertEqual(report['components'], dict.fromkeys(self.selected[1:], 'matches_pin'))
            if self.listing.exists():
                self.listing.unlink()

    def test_known_extra_and_unknown_private_file(self):
        extra = 'windows-arm64'
        self.files[extra].write_bytes((self.home / extra).read_bytes())
        report = self.refused('listing_mismatch')
        self.assertEqual(report['components'][extra], 'matches_pin')
        self.assertNotIn(extra, report['listed_platforms'])
        (self.folder / 'PRIVATE-name').write_text('PRIVATE contents', encoding='ascii')
        report = self.refused('unexpected_file')
        self.assertEqual(len(report['components']), 4)

    def test_binary_mismatch_even_when_archive_digest_matches(self):
        pins = json.loads(self.manifest.read_text())
        pins['targets']['linux-amd64']['sha256'] = '0' * 64
        self.manifest.write_text(json.dumps(pins))
        report = self.refused('binary_mismatch')
        self.assertEqual(report['components']['linux-amd64'], 'binary_mismatch')
        self.assertEqual(report['components']['windows-amd64'], 'matches_pin')
        self.assertIsNone(report['listed_platforms'])

    def test_link_cannot_pass_even_if_target_has_the_right_bytes(self):
        archive = self.files['linux-amd64']
        archive.unlink()
        try:
            archive.symlink_to(self.home / 'linux-amd64')
        except OSError:
            self.skipTest('requires symbolic links')
        report = self.refused('unexpected_file')
        self.assertEqual(report['components']['linux-amd64'], 'unsafe_path')

    def test_late_arrival_cannot_expand_the_verified_platform_set(self):
        target = 'linux-arm64'
        original = kit.verify

        def add_after_verification(folder):
            report = original(folder)
            self.files[target].write_bytes((self.home / target).read_bytes())
            return report

        with patch.object(kit, 'verify', side_effect=add_after_verification), \
                patch.object(dist, '_target', return_value=target):
            result = self.command('install', '--data', str(self.home / 'data'))
        self.assertEqual(result, dict(ok=False, code='platform_not_in_kit'))

    def test_replacement_after_read_discards_stale_results(self):
        original = kit._check_binary

        def replace(content, pin):
            original(content, pin)
            if pin.target == 'windows-amd64':
                path = self.files['darwin-arm64']
                temp = self.home / 'replacement'
                temp.write_bytes(path.read_bytes())
                temp.replace(path)

        with patch.object(kit, '_check_binary', side_effect=replace):
            self.assertEqual(self.refused('changed_file'), dict(ok=False, code='changed_file'))
