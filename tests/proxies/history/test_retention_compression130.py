"""Lossless cold history compression through the public offline CLI."""
from contextlib import closing
import gzip
import hashlib
import json
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.history import compression as history_compression, partition as history
from tests.proxies.history import test_history_job_partition as fixture
from tests.proxies.history import test_retention_128 as active

PACK = '--compress-cold'


class CompressedHistory(unittest.TestCase):
    def setUp(self):
        harness = active.SupersededChecks()
        self.addCleanup(harness.doCleanups)
        harness.setUp()  # Synthetic closed copy with offline_network.
        self.cli, self.case = harness.cli, harness.case

    def partition(self, directory, *flags, token=None, expected=0):
        if token is None:
            token = self.cli('--dry-run', *flags)['partition_preview']
        return self.cli(*flags, '--offline-copy', '--partition-into', directory, '--confirm', token,
                        expected=expected)

    def restore(self, directory, *, expected=0):
        snapshot = fixture._snapshot(directory)
        target = self.case.root / ('restored-' + directory.name + '.sqlite3')
        result = self.cli('--offline-copy', '--restore-partition-into', target, home=directory, expected=expected)
        self.assertEqual(fixture._snapshot(directory), snapshot)
        if expected:
            self.assertFalse(target.exists())
        else:
            self.assertTrue(result['verified'])
            with fixture._reader(self.case.path) as source, fixture._reader(target) as recovered:
                self.assertEqual(history._full_snapshot_digest(source), history._full_snapshot_digest(recovered))
        self.assertFalse(list(self.case.root.glob('.pwb-unpack-*')))

    def test_compressed_jobs_save_bytes_and_keep_the_plain_format_reversible(self):
        case = self.case
        with closing(db.connect(case.path)) as conn:
            for age in range(120, 100, -1):
                case._check(conn, age, (fixture.A, fixture.B, fixture.LIVE))
            case._check(conn, 1, (fixture.A, fixture.B, fixture.LIVE))
        source = fixture._snapshot(case.home)
        plain = case.root / 'plain'
        default = self.cli(*active.FLAGS)['partition_preview']
        token = self.cli(*active.FLAGS, PACK)['partition_preview']
        self.assertNotEqual(token, default)
        self.partition(case.part, *active.FLAGS, token=token, expected=2)
        self.partition(case.part, *active.FLAGS, PACK, token=default, expected=2)
        self.assertFalse(case.part.exists())
        original = self.partition(plain, *active.FLAGS, token=default)
        saved = self.partition(case.part, *active.FLAGS, PACK, token=token)
        raw = (plain / history.COLD_DB_FILENAME).read_bytes()
        packed = (case.part / history.COMPRESSED_COLD).read_bytes()
        self.assertGreater(len(raw), history_compression._CHUNK)
        self.assertEqual(gzip.decompress(packed), raw)
        self.assertEqual(len(raw), original['cold_database_bytes'])
        self.assertEqual(len(packed), saved['cold_database_bytes'])
        self.assertEqual(len(raw) - len(packed), saved['cold_bytes_saved'])
        self.assertGreater(saved['cold_bytes_saved'], 0)
        self.assertEqual((plain / db.DB_FILENAME).read_bytes(), (case.part / db.DB_FILENAME).read_bytes())
        self.assertFalse((case.part / history.COLD_DB_FILENAME).exists())
        print('Cold bytes (plain, gzip), verified jobs', len(raw), len(packed), saved['moved_jobs'])
        self.restore(case.part)
        self.restore(plain)
        self.assertEqual(source, fixture._snapshot(case.home))

    def test_v1_restore_and_refusal_of_modified_or_excess_streams(self):
        case = self.case
        with closing(db.connect(case.path)) as conn:
            case._measure(conn, case.now - 170 * fixture.DAY, fixture.A, None)
            conn.commit()
        self.partition(case.part, PACK)
        self.restore(case.part)
        for mode in ('modified', 'bad_crc', 'truncated', 'trailing', 'second_member', 'too_large', 'too_small',
                     'unsupported', 'wrong_digest', 'ambiguous'):
            with self.subTest(mode=mode):
                folder = shutil.copytree(case.part, case.root / mode)
                file = folder / history.COMPRESSED_COLD
                manifest = folder / history.MANIFEST_FILENAME
                doc = json.loads(manifest.read_text())
                info = doc['cold']
                content = file.read_bytes()
                if mode == 'modified':
                    file.write_bytes(bytes([content[0] ^ 1]) + content[1:])
                elif mode in ('bad_crc', 'truncated', 'trailing', 'second_member'):
                    replacement = {
                        'bad_crc': content[:-8] + bytes([content[-8] ^ 1]) + content[-7:],
                        'truncated': content[:-1], 'trailing': content + b'!',
                        'second_member': content + gzip.compress(b''),
                    }[mode]
                    file.write_bytes(replacement)
                    info.update(bytes=len(replacement), sha256=hashlib.sha256(replacement).hexdigest())
                elif mode == 'too_large':
                    info['uncompressed_bytes'] = history_compression.MAX_RAW_BYTES + 1
                elif mode == 'too_small':
                    info['uncompressed_bytes'] -= 1
                elif mode == 'unsupported':
                    info['compression'] = 'future'
                elif mode == 'wrong_digest':
                    info['uncompressed_sha256'] = '0' * 64
                else:
                    (folder / history.COLD_DB_FILENAME).write_bytes(gzip.decompress(content))
                manifest.write_text(json.dumps(doc))
                self.restore(folder, expected=2)

    def test_refused_compression_never_publishes_a_partial_archive(self):
        case = self.case
        before = fixture._snapshot(case.home)
        with patch.object(history_compression, 'MAX_RAW_BYTES', 1):
            self.partition(case.part, fixture.INCLUDE, PACK, expected=2)
        self.assertFalse(case.part.exists())
        self.assertEqual(before, fixture._snapshot(case.home))
