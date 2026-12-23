"""Mirrored pause snapshots, using synthetic evidence and loopback only."""
from contextlib import closing
import hashlib
import os
import struct
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import exit_pauses, exit_screen, group_ports
from tests.gateway import test_exitscreen208 as checks, test_exitscreen220 as previous, test_group_ports as ports


class Restart(unittest.TestCase):
    setUp = checks.ScreenTests.setUp
    response = checks.ScreenTests.response
    upstream = checks.ScreenTests.upstream
    request = checks.ScreenTests.request
    publish = checks.ScreenTests.publish
    reply = checks.ScreenTests.reply
    post = checks.ScreenTests.post
    token = checks.ScreenTests.token
    listeners = previous.OtherProcess.listeners

    def test_restart_repairs_torn_primary_and_observes_original_deadline(self):
        a, b = self.upstream(b'a'), self.upstream(b'b')
        self.publish([(a, checks.EXIT), (b, '::ffff:' + checks.EXIT)])
        with closing(group_ports.GroupPorts(self.home)) as groups:
            groups.action(dict(action='save', name='Lab', port=ports.free_port(), country='DE'))
        self.answers.append(self.reply(proxy=True, compromised=True))
        self.assertTrue(self.post('risk-exit', consent=True, token=self.token())['paused'])
        path = self.home / '.exit-pauses' / 'active'
        original = path.read_bytes()
        path.write_bytes(original[:-1])
        self.tick += 3599
        with self.listeners() as (common, group):
            self.assertIsNone(group)
            self.assertIn(b' 502 ', self.request(common))
            self.assertEqual(path.read_bytes(), original)
        path.with_name('backup').unlink()
        self.tick += 1
        with self.listeners() as listeners:
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port))
        self.assertEqual(len(self.calls), 1)

    def test_both_publications_must_succeed_before_acknowledgement(self):
        self.publish([(self.upstream(b'a'), checks.EXIT)])
        real = exit_pauses._publish

        def drop_primary(path, *args):
            if path.name != 'active':
                real(path, *args)

        self.answers.append(self.reply(proxy=True, compromised=True))
        with patch.object(exit_pauses, '_publish', side_effect=drop_primary):
            result = self.post('risk-exit', consent=True, token=self.token())
        self.assertEqual(result, dict(ok=False, code='unavailable'))
        self.assertEqual(len(self.calls), 1)


class Recovery(unittest.TestCase):
    def setUp(self):
        previous.Storage.setUp(self)
        self.backup = self.path.with_name('backup')

    def restart(self):
        return exit_screen.Screen(self.home).snapshot()

    def test_private_complete_copies_and_no_refresh_reads_on_unchanged_state(self):
        self.screen._pause(checks.EXIT)
        self.tick += 10
        self.screen._pause(checks.OTHER)
        self.assertFalse(self.path.samefile(self.backup))
        self.assertEqual(self.path.read_bytes(), self.backup.read_bytes())
        for path in (self.path, self.backup):
            raw = path.read_bytes()
            for marker in (checks.EXIT, checks.OTHER, 'proxy', 'compromised', 'flagged', 'lookup'):
                self.assertNotIn(marker.encode(), raw)
            if os.name == 'posix':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            path.unlink()
            state = self.restart()
            self.assertIn(checks.EXIT, state)
            self.assertIn(checks.OTHER, state)
            self.assertEqual(path.read_bytes(), raw)
        state = self.screen.snapshot()
        with patch.object(exit_pauses, '_read', side_effect=AssertionError):
            self.assertIs(self.screen.snapshot(), state)
            with patch.object(exit_pauses, '_stamps', side_effect=AssertionError):
                self.assertIn(checks.EXIT, self.screen.blocked)

    def test_newer_generation_wins_in_either_position_despite_clock_rollback(self):
        self.screen._pause(checks.EXIT)
        old = self.path.read_bytes()
        self.tick += 20
        self.wall -= 10000
        self.screen._pause(checks.OTHER)
        current = self.path.read_bytes()
        self.tick += 3580
        for path in (self.path, self.backup):
            path.write_bytes(old)
            state = self.restart()
            self.assertNotIn(checks.EXIT, state)
            self.assertIn(checks.OTHER, state)
            self.assertEqual(path.read_bytes(), current)
        self.tick += 20
        self.path.write_bytes(b'broken')
        self.assertFalse(self.restart())
        self.assertEqual(self.path.read_bytes(), b'broken')

    def test_write_merges_from_backup_and_does_not_restart_old_pause(self):
        self.screen._pause(checks.EXIT)
        self.tick += 3599
        self.path.write_bytes(b'bad')
        exit_screen.Screen(self.home)._pause(checks.OTHER)
        self.assertIn(checks.EXIT, self.restart())
        self.assertIn(checks.OTHER, self.restart())
        self.tick += 1
        self.assertNotIn(checks.EXIT, self.restart())
        self.assertIn(checks.OTHER, self.restart())

    def test_other_folder_and_bad_checksum_are_never_accepted_as_fallback(self):
        self.screen._pause(checks.EXIT)
        other = self.home / 'other'
        other.mkdir()
        exit_screen.Screen(other)._pause(checks.OTHER)
        self.path.unlink()
        raw = self.backup.read_bytes()
        for invalid in ((other / '.exit-pauses' / 'backup').read_bytes(),
                        raw[:-1] + bytes([raw[-1] ^ 1]), raw * 1024):
            self.backup.write_bytes(invalid)
            self.assertFalse(self.restart())
            self.assertFalse(self.path.exists())
            self.assertIn(checks.EXIT, self.screen.snapshot())
            with self.assertRaises(ValueError):
                exit_screen.Screen(self.home)._pause(checks.OTHER)

    def test_reader_rechecks_if_a_publisher_wins_the_repair_lock(self):
        self.screen._pause(checks.EXIT)
        self.path.unlink()
        writer = exit_pauses._writer

        def race(folder, scope):
            with patch.object(exit_pauses, '_writer', writer):
                self.screen._pause(checks.OTHER)
            return writer(folder, scope)

        with patch.object(exit_pauses, '_writer', side_effect=race):
            state = self.restart()
        self.assertIn(checks.EXIT, state)
        self.assertIn(checks.OTHER, state)
        self.assertEqual(self.path.read_bytes(), self.backup.read_bytes())
        self.assertIn(checks.OTHER, self.restart())

    def test_failed_repair_retains_verified_pause_and_retries(self):
        self.screen._pause(checks.EXIT)
        self.path.unlink()
        new = exit_screen.Screen(self.home)
        with patch.object(exit_pauses, '_publish', side_effect=OSError):
            self.assertIn(checks.EXIT, new.snapshot())
        self.assertFalse(self.path.exists())
        self.assertIn(checks.EXIT, new.snapshot())
        self.assertEqual(self.path.read_bytes(), self.backup.read_bytes())

    @unittest.skipUnless(os.name == 'posix', 'POSIX link safety')
    def test_unsafe_copy_never_read_repaired_or_overwritten(self):
        self.screen._pause(checks.EXIT)
        outside = self.home / 'outside'
        outside.write_bytes(b'outside')
        outside.chmod(0o600)
        for path in (self.path, self.backup):
            path.unlink()
            for link in (path.hardlink_to, path.symlink_to):
                link(outside)
                self.assertIn(checks.EXIT, self.restart())
                with self.assertRaises(ValueError):
                    self.screen._pause(checks.OTHER)
                self.assertTrue(path.samefile(outside))
                self.assertEqual(outside.read_bytes(), b'outside')
                path.unlink()
            self.assertIn(checks.EXIT, self.restart())

    def test_legacy_single_snapshot_can_be_recovered_and_updated(self):
        self.path.parent.mkdir(mode=0o700)
        info = self.home.stat()
        scope = repr((info.st_dev, info.st_ino)).encode('ascii')
        salt = bytes(range(16))
        digest = hashlib.sha256(salt + checks.EXIT.encode('ascii')).digest()
        body = struct.pack('!4s16s32sdd', b'PWB1', salt, digest, self.wall, self.tick)
        self.path.write_bytes(hashlib.sha256(scope + body).digest() + body)
        self.path.chmod(0o600)
        self.assertIn(checks.EXIT, self.restart())
        self.assertEqual(self.path.read_bytes(), self.backup.read_bytes())
        self.path.unlink()
        self.screen._pause(checks.OTHER)
        self.assertIn(checks.EXIT, self.restart())
        self.assertIn(checks.OTHER, self.restart())
