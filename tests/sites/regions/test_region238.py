"""Offline CLI review and exact-file approval of signed country catalogs."""
import hashlib
import json
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.sites.regions import presets
from tests.sites.regions import test_region236 as batch


class RegionPreviewTests(unittest.TestCase):
    setUp = batch.BatchRegionTests.setUp
    release = batch.BatchRegionTests.release
    catalog = batch.BatchRegionTests.catalog
    cli = batch.BatchRegionTests.cli
    countries = batch.BatchRegionTests.countries

    def test_review_uses_the_same_country_filter_and_leaves_no_store(self):
        raw = self.catalog(3, codes=('NL', 'DE', 'FR')).read_bytes()
        self.catalog(4, 'missing.json', codes=('DE',))
        self.catalog(5, 'untrusted.json', signer=Ed25519PrivateKey.generate())
        self.catalog(6, 'expired.json', expires_at=self.now)
        review = self.cli('--preview', *self.countries, '--country', 'nl')
        self.assertEqual((review['status'], review['revision'], review['rejected']), ('preview', 3, 3))
        self.assertEqual(review['required_countries'], ['DE', 'NL'])
        self.assertEqual(review['added'], ['DE', 'FR', 'NL'])
        self.assertIsNone(review['previous_revision'])
        self.assertIsNone(review['changes']['NL']['before'])
        self.assertEqual(review['changes']['NL']['after']['rate'], 10)
        digest = review['release_sha256']
        self.assertEqual(digest, hashlib.sha256(raw).hexdigest())
        self.cli('--sha256', digest, *self.countries, error='confirmation_required')
        self.cli('--confirm', '--sha256', digest, error='release_digest_mismatch')
        self.assertFalse(self.data.exists())
        args = (*self.countries, '--confirm', '--sha256', digest.upper())
        self.assertEqual(self.cli(*args)['status'], 'installed')
        self.assertEqual(presets._latest(self.data / 'region-presets').read_bytes(), raw)
        self.assertEqual(self.cli('--preview', *self.countries)['changes'], {})
        self.assertEqual(self.cli(*args)['status'], 'unchanged')

    def test_full_diff_includes_removals_and_redacts_free_text_and_profile_names(self):
        old = self.catalog(5, codes=('DE', 'NL', 'FR', 'IT', 'GB')).read_bytes()
        self.cli('--confirm')
        countries = json.loads(old)['countries']
        countries['ES'] = countries.pop('FR')
        countries['DE']['options']['workers'] = 9
        countries['NL']['warning']['ru'] = 'PRIVATE'
        countries['GB']['dns_lab'] = dict(profile='secret-office', transport='doh')
        self.release(6, countries=countries)
        result = self.cli('--preview', *self.countries)
        self.assertNotIn('secret-office', json.dumps(result))
        self.assertEqual((result['previous_revision'], result['revision']), (5, 6))
        self.assertEqual((result['added'], result['removed']), (['ES'], ['FR']))
        self.assertEqual(result['changed'], ['DE', 'GB', 'NL'])
        changes = result['changes']
        self.assertNotIn('IT', changes)
        self.assertEqual(changes['DE']['before']['workers'], 2)
        self.assertEqual(changes['DE']['after']['workers'], 9)
        self.assertTrue(changes['GB']['dns_lab_changed'])
        self.assertTrue(changes['NL']['warning_changed'])
        self.assertIsNone(changes['FR']['after'])
        self.assertEqual(changes['FR']['before'], changes['ES']['after'])
        self.assertEqual(presets._latest(self.data / 'region-presets').read_bytes(), old)

    def test_approval_rechecks_winner_exact_bytes_and_time(self):
        path = self.catalog(3)
        raw = path.read_bytes()
        digest = self.cli('--preview')['release_sha256']
        args = ('--confirm', '--sha256', digest)
        path.write_bytes(raw + b'\n')
        self.cli(*args, error='release_digest_mismatch')
        path.write_bytes(raw)
        with patch.object(presets, '_clock', side_effect=[self.now, self.now + 600]):
            self.cli('--preview', error='expired')
        self.catalog(4, 'winner.json')
        self.cli(*args, error='release_digest_mismatch')
        self.catalog(4, 'conflict.json', rate=51)
        self.cli('--preview', error='revision_conflict')
        self.assertFalse(self.data.exists())

    def test_preview_and_pinned_install_both_respect_the_revision_floor(self):
        old = self.catalog(7, expires_at=self.now)
        presets.install(self.data, old, self.key, confirmed=True, now=self.now - 1)
        for revision, error in ((6, 'revision_not_newer'), (7, 'revision_conflict')):
            digest = hashlib.sha256(self.catalog(revision).read_bytes()).hexdigest()
            self.cli('--preview', error=error)
            self.cli('--confirm', '--sha256', digest, error=error)
        self.catalog(8)
        self.assertEqual(self.cli('--preview')['previous_revision'], 7)
        presets._latest(self.data / 'region-presets').write_bytes(b'{}')
        self.cli('--preview', error='invalid_package')

    def test_mirror_requires_download_consent_and_watch_keeps_its_existing_contract(self):
        self.command = ['region-presets', 'update', '--mirror', 'gcs:bucket-a',
                        '--data', str(self.data), '--public-key', self.key]
        args = (*self.countries, '--allow-download')
        with patch('proxy_workbench.delivery.catalog.releases._Mirrors.get') as get:
            self.cli('--preview', error='download_confirmation_required')
            for flags in [('--preview', '--confirm'), ('--preview', '--watch', '60'),
                          ('--preview', '--sha256', '0' * 64), ('--confirm', '--sha256', '0' * 64, '--watch', '60')]:
                self.cli(*args, *flags, error='invalid_arguments')
            self.cli(*args, '--confirm', '--sha256', 'PRIVATE', error='release_digest_mismatch')
            get.assert_not_called()
            get.return_value = self.catalog(4, codes=('DE',)).read_bytes()
            self.cli(*args, '--preview', error='no_matching_release')
            get.return_value = self.catalog(5).read_bytes()
            digest = self.cli(*args, '--preview')['release_sha256']
            get.return_value = self.catalog(6).read_bytes()
            self.cli(*args, '--confirm', '--sha256', digest, error='release_digest_mismatch')
            self.assertFalse(self.data.exists())
            with patch.object(presets, 'threading') as threads:
                threads.Event.return_value.is_set.side_effect = [False, True]
                result = self.cli(*args, '--confirm', '--watch', '60')
            self.assertEqual((result['status'], result['revision']), ('installed', 6))
