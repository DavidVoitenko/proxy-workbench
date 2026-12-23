"""Multiple country requirements on one signed catalog, with no network access."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.sites.regions import options as region_options, presets
from tests.sites.regions import test_region_update147 as local


class BatchRegionTests(unittest.TestCase):
    setUp = local.RegionUpdateTests.setUp
    release = local.RegionUpdateTests.release
    cli = local.RegionUpdateTests.cli
    countries = ('--country', 'de', '--country', 'NL')

    def catalog(self, revision, name='release.json', *, codes=('DE', 'NL'), rate=10, **kwargs):
        countries = {}
        for i, code in enumerate(codes):
            options = dict(timeout=4, rate=rate + i, workers=2, max_bytes=65536, request_profile='standard')
            countries[code] = dict(warning=dict(en='Review.', ru='Проверьте.'), options=options)
        return self.release(revision, name, countries=countries, **kwargs)

    def test_one_confirmation_installs_highest_complete_release_and_requires_fresh_review(self):
        self.catalog(3)
        self.cli('--confirm', '--country', 'DE')
        desktop = SimpleNamespace(data=self.data)
        request = dict(action='apply', country='DE', public_key=self.key, revision=3, confirm=True)
        self.assertEqual(region_options.action(desktop, request)['options']['rate'], 10)
        raw = self.catalog(6, codes=('DE', 'NL', 'FR'), rate=20).read_bytes()
        self.catalog(7, 'later.json', codes=('DE',))
        self.catalog(8, 'latest.json', codes=('NL',))
        self.cli(*self.countries, error='confirmation_required')
        self.assertEqual(region_options.action(desktop, request)['revision'], 3)
        result = self.cli(*self.countries, '--country', 'nl', '--confirm')
        self.assertEqual((result['status'], result['revision'], result['rejected']), ('installed', 6, 2))
        self.assertEqual(result['countries'], ['DE', 'FR', 'NL'])
        self.assertEqual(presets._latest(self.data / 'region-presets').read_bytes(), raw)
        self.assertEqual(self.cli(*self.countries, '--confirm')['status'], 'unchanged')
        with self.assertRaisesRegex(presets.PresetError, '^revision_changed$'):
            region_options.action(desktop, request)
        current = region_options.action(desktop, dict(request, revision=6))
        self.assertEqual((current['country'], current['options']['rate']), ('DE', 20))
        self.assertEqual(presets.show(self.data, 'NL', self.key)['options']['rate'], 21)

    def test_no_partial_install_on_missing_country_bad_key_stale_or_failed_release(self):
        args = (*self.countries, '--confirm')
        previous = self.catalog(5).read_bytes()
        self.cli(*args)
        self.catalog(7, codes=('NL',))
        self.catalog(8, 'other.json', codes=('DE',))
        self.cli(*args, error='no_matching_release')
        self.cli('--country', 'ZZ', *args, error='invalid_country')
        self.catalog(4)
        self.cli(*args, error='revision_not_newer')
        self.catalog(5, rate=14)
        self.cli(*args, error='revision_conflict')
        other = Ed25519PrivateKey.generate()
        self.catalog(9, signer=other)
        self.cli(*args, error='no_matching_release')
        with self.assertRaisesRegex(presets.PresetError, '^invalid_signature$'):
            presets.update(self.data, self.source, other.public_key().public_bytes_raw().hex(),
                           country=['DE', 'NL'], confirmed=True)
        self.catalog(9, expires_at=self.now + 10)
        with patch.object(presets, '_clock', side_effect=[self.now, self.now + 10]):
            self.cli(*args, error='expired')
        self.catalog(10)
        with patch.object(presets.os, 'replace', side_effect=OSError):
            self.cli(*args, error='storage_error')
        self.assertEqual([p.read_bytes() for p in (self.data / 'region-presets').glob('*.json')], [previous])
        for country in ('DE', 'NL'):
            self.assertEqual(presets.show(self.data, country, self.key)['revision'], 5)

    def test_same_filter_on_existing_mirror_uses_one_catalog_per_pass(self):
        self.command = ['region-presets', 'update', '--mirror', 'gcs:bucket-a',
                        '--data', str(self.data), '--public-key', self.key]
        with patch('proxy_workbench.delivery.catalog.releases._Mirrors.get') as get:
            self.cli(*self.countries, '--confirm', error='download_confirmation_required')
            args = (*self.countries, '--confirm', '--allow-download')
            self.cli('--country', 'ZZ', *args, error='invalid_country')
            get.assert_not_called()
            get.return_value = self.catalog(6, codes=('NL',)).read_bytes()
            self.cli(*args, error='no_matching_release')
            self.assertFalse(self.data.exists())
            get.return_value = self.catalog(7).read_bytes()
            self.assertEqual(self.cli(*args)['revision'], 7)
            self.assertEqual(get.call_count, 2)
