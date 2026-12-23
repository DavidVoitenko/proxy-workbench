"""Resume signed Desktop packages through the CLI using only in-memory replies."""
import json
import os
import sys
import unittest

from tests.delivery import test_update_mirrors170 as desktop
from tests.delivery.test_update_mirrors170 import Reply


_TAG = '"PRIVATE-etag"'


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'private Windows mkdir required')
class InstallerResume(unittest.TestCase):
    def setUp(self):
        self.fx = fx = desktop.UpdateMirrors()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        self.body = fx.assets[fx.name]
        self.total = len(self.body)

    def short(self, end=13, tag=_TAG, ranges='bytes'):
        return Reply(self.body[:end], ETag=tag, **{'Content-Length': str(self.total), 'Accept-Ranges': ranges})

    def tail(self, start=13, end=None, tag=_TAG):
        return Reply(self.body[start:end], 206, ETag=tag,
                     **{'Content-Range': f'bytes {start}-{self.total-1}/{self.total}'})

    def fetch(self, expected, *replies):
        fx = self.fx
        fx.transport.side_effect = [Reply(fx.catalog), *replies]
        self.assertEqual(fx.fetch()['code'], expected)
        calls = fx.transport.call_args_list
        self.assertEqual(len(calls), 1 + len(replies))
        self.assertTrue(calls[0].args[1].endswith('/updates.json'))
        self.assertEqual(calls[0].kwargs, {})
        self.assertEqual(fx.target.exists(), expected == 'update_fetched')
        if expected == 'update_fetched':
            self.assertEqual((fx.target / fx.name).read_bytes(), self.body)
        return [call.kwargs for call in calls[1:]]

    def interrupt(self, **options):
        self.fetch('download_failed', self.short(**options), Reply(status=503))
        self.part, = self.fx.cache.glob('*.part')
        self.saved = self.part.with_suffix('.resume')
        return json.loads(self.saved.read_text())

    def test_conditional_resume_twice_and_cleanup(self):
        record = self.interrupt()
        self.assertEqual((record['size'], record['sha256']), (13, desktop.digest(self.body[:13])))
        self.assertRegex(record['source'], '^[a-f0-9]{64}$')
        self.assertNotIn('test-first', self.saved.read_text())
        for path in (self.saved, self.part):
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        calls = self.fetch('download_failed', self.tail(end=25), Reply(status=503))
        self.assertEqual(calls, [dict(offset=13, if_range=_TAG), dict(offset=25)])
        self.assertEqual(self.fetch('update_fetched', self.tail(25)), [dict(offset=25, if_range=_TAG)])
        self.assertFalse(self.part.exists() or self.saved.exists())

    def test_reject_locally_changed_prefix_and_malformed_state_before_installer_request(self):
        for change in ('bytes', 'truncate', 'grow', 'tag', 'source', 'installer', 'duplicate', 'oversize'):
            with self.subTest(change=change):
                record = self.interrupt()
                if change in ('bytes', 'truncate', 'grow'):
                    self.part.write_bytes(b'X' * dict(bytes=13, truncate=12, grow=14)[change])
                elif change == 'duplicate':
                    self.saved.write_text('{"size":13,' + self.saved.read_text()[1:])
                elif change == 'oversize':
                    self.saved.write_text(self.saved.read_text().ljust(2049))
                else:
                    record[change] = dict(tag='"bad\r\nheader"', source='bucket', installer='0' * 64)[change]
                    self.saved.write_text(json.dumps(record))
                self.fetch('artifact_mismatch')
                self.assertFalse(self.part.exists() or self.saved.exists())

    def test_changed_missing_or_weak_response_validator_stops_without_failover(self):
        for tag in ('"changed"', None, 'W/' + _TAG):
            self.interrupt()
            self.fetch('artifact_mismatch', self.tail(tag=tag))
            self.assertFalse(self.part.exists() or self.saved.exists())

    def test_backup_suffix_drops_original_validator_and_cannot_supply_a_new_one(self):
        self.interrupt()
        calls = self.fetch('download_failed', Reply(status=503), self.tail(end=29, tag='"backup"'))
        self.assertEqual(calls, [dict(offset=13, if_range=_TAG), dict(offset=13)])
        self.assertIsNone(json.loads(self.saved.read_text())['tag'])
        self.assertEqual(self.fetch('update_fetched', self.tail(29)), [dict(offset=29)])

    def test_empty_backup_keeps_validator_for_original_prefix(self):
        self.interrupt()
        self.fetch('download_failed', Reply(status=503), self.tail(end=13, tag='"backup"'))
        self.assertEqual(self.fetch('update_fetched', self.tail()), [dict(offset=13, if_range=_TAG)])

    def test_keyboard_interrupt_leaves_a_checked_prefix(self):
        class Cancel(Reply):
            def read(self, size):
                if self.tell():
                    raise KeyboardInterrupt
                return super().read(size)

        fx = self.fx
        fx.transport.side_effect = [Reply(fx.catalog), Cancel(self.body[:13], ETag=_TAG, **{'Accept-Ranges': 'bytes'})]
        with self.assertRaises(KeyboardInterrupt):
            fx.fetch()
        self.assertFalse(fx.target.exists())
        self.assertEqual(self.fetch('update_fetched', self.tail()), [dict(offset=13, if_range=_TAG)])

    def test_backup_with_corrupt_suffix_fails_full_signed_hash(self):
        self.interrupt()
        bad = self.tail(tag='"backup"')
        bad.write(bytes([self.body[13] ^ 1]))
        bad.seek(0)
        calls = self.fetch('artifact_mismatch', Reply(status=503), bad)
        self.assertEqual(calls, [dict(offset=13, if_range=_TAG), dict(offset=13)])

    def test_full_restart_rebinds_validator_to_backup_only(self):
        self.interrupt()
        self.fetch('download_failed', Reply(status=503), self.short(9, tag='"backup"'))
        calls = self.fetch('update_fetched', Reply(status=503), self.tail(9, tag='"backup"'))
        self.assertEqual(calls, [dict(offset=9), dict(offset=9, if_range='"backup"')])

    def test_unusable_etags_never_sent(self):
        for tag, ranges in (('W/' + _TAG, 'bytes'), (_TAG, 'none'), (_TAG + ', "second"', 'bytes')):
            self.assertIsNone(self.interrupt(tag=tag, ranges=ranges)['tag'])
            calls = self.fetch('artifact_mismatch', Reply(status=416, **{'Content-Range': 'bytes */1'}))
            self.assertEqual(calls, [dict(offset=13)])

    def test_unsatisfied_range_retries_once_with_no_validator(self):
        self.interrupt()
        calls = self.fetch('artifact_mismatch', Reply(status=416), Reply(status=416))
        self.assertEqual(calls, [dict(offset=13, if_range=_TAG), {}])
        self.interrupt()
        self.fetch('update_fetched', Reply(status=416, **{'Content-Range': f'bytes */{self.total}'}), Reply(self.body))

    def test_legacy_partial_has_no_validator(self):
        self.interrupt()
        self.saved.unlink()
        self.assertEqual(self.fetch('update_fetched', self.tail()), [dict(offset=13)])

    def test_complete_crash_residue_needs_only_catalog_and_signed_hash(self):
        self.interrupt()
        self.saved.rename(self.fx.cache / ('.pwb-write-' + 'a' * 32))
        self.part.write_bytes(bytes(self.total))
        self.fetch('artifact_mismatch')
        self.interrupt()
        self.saved.unlink()
        self.part.write_bytes(self.body)
        self.fetch('update_fetched')

    def test_checkpoint_hardlink_stops_before_catalog(self):
        self.interrupt()
        linked = self.fx.home / 'linked'
        os.link(self.saved, linked)
        before = linked.read_bytes()
        self.assertEqual(self.fx.fetch()['code'], 'unsafe_path')
        self.fx.transport.assert_not_called()
        self.assertEqual(linked.read_bytes(), before)
