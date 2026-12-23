"""Reconstruct the original v3.2.0 SHA256SUMS without downloading binaries."""
import hashlib
from pathlib import Path
import unittest

from tests.project.test_check_download import checker


class Release320Checksums(unittest.TestCase):
    def test_snapshot_matches_published_checksum_list(self):
        snapshot = Path(__file__).resolve().parents[2] / 'docs' / 'checksums-v3.2.0.txt'
        error, entries = checker._entries(snapshot.read_bytes())
        self.assertIsNone(error)
        self.assertEqual(len(entries), 12)
        # SHA256SUMS asset digest in the 18 December 2026 release metadata.
        published = 'bdd223616c2f907bed322f9be2f768ae6ff6420d29d83904b458976878c0dfad'
        self.assertEqual(entries.pop('SHA256SUMS'), published)
        original = ''.join(f'{entries[name]}  {name}\n' for name in sorted(entries))
        self.assertEqual(hashlib.sha256(original.encode('utf-8')).hexdigest(), published)
