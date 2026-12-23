"""Real listeners in a separate process, with synthetic exit evidence only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
import multiprocessing
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import exit_pauses, exit_screen, server as gateway, group_ports
from tests.gateway import test_exitscreen208 as checks, test_group_ports as ports
from tests.support.offline_guard import offline_network


def _serve(home, tick, pipe):
    with pipe, offline_network() as attempts, patch.object(
            exit_screen, 'time', SimpleNamespace(monotonic=lambda: tick)):
        with closing(gateway.Background(home, port=0)) as common, closing(group_ports.GroupPorts(home)) as groups:
            group, = groups.status()['groups']
            try:
                groups.action(dict(action='start', id=group['id']))
            except group_ports.GroupPortError as exc:
                if str(exc) != 'empty_group':
                    raise
                group = None
            pipe.send((common.port, group and group['port']))
            pipe.recv()
        if attempts:
            raise AssertionError(attempts)


class OtherProcess(unittest.TestCase):
    setUp = checks.ScreenTests.setUp
    response = checks.ScreenTests.response
    upstream = checks.ScreenTests.upstream
    request = checks.ScreenTests.request
    publish = checks.ScreenTests.publish
    reply = checks.ScreenTests.reply
    post = checks.ScreenTests.post
    token = checks.ScreenTests.token

    @contextmanager
    def listeners(self):
        ctx = multiprocessing.get_context('spawn')
        parent, child = ctx.Pipe()
        process = ctx.Process(target=_serve, args=(self.home, self.tick, child))
        process.start()
        child.close()
        with parent:
            try:
                self.assertTrue(parent.poll(15))
                yield parent.recv()
                parent.send('stop')
            finally:
                process.join(5)
                if process.is_alive():
                    process.terminate()
                    process.join(5)
            self.assertEqual(process.exitcode, 0)

    def test_live_group_refresh_and_restart_before_first_connection(self):
        a, b = self.upstream(b'a'), self.upstream(b'b')
        self.publish([(a, checks.EXIT), (b, '::ffff:' + checks.EXIT)])
        with closing(group_ports.GroupPorts(self.home)) as groups:
            groups.action(dict(action='save', name='Lab', port=ports.free_port(), country='DE'))
        with self.listeners() as (common, group):
            for port in (common, group):
                self.assertIn(b' 200 ', self.request(port))
            self.assertFalse((self.home / '.exit-pauses').exists())
            self.answers.append(self.reply(proxy=True, compromised=True))
            self.assertTrue(self.post('risk-exit', consent=True, token=self.token())['paused'])
            # Group refresh runs independently, before a common gateway refresh.
            self.assertIn(b' 200 ', self.request(group, '/status'))
            for port in (group, common):
                self.assertIn(b' 502 ', self.request(port))
        with self.listeners() as (common, group):
            self.assertIsNone(group)
            self.assertIn(b' 502 ', self.request(common))
        self.tick += 3600
        with self.listeners() as listeners:
            for port in listeners:
                self.assertIn(b' 200 ', self.request(port))
        self.assertEqual(len(self.calls), 1)

    def test_no_false_acknowledgement_when_storage_fails(self):
        self.publish([(self.upstream(b'a'), checks.EXIT)])
        self.answers.append(self.reply(proxy=True, compromised=True))
        with patch.object(exit_pauses, '_publish', side_effect=OSError):
            result = self.post('risk-exit', consent=True, token=self.token())
        self.assertEqual(result, dict(ok=False, code='unavailable'))
        self.assertFalse(self.post('risk-page', page=0)['items'][0]['paused'])
        self.assertEqual(len(self.calls), 1)


class Storage(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / '.exit-pauses' / 'active'
        self.tick, self.wall = 12345, 1800000000
        self.enterContext(patch.object(exit_screen, 'time', SimpleNamespace(monotonic=lambda: self.tick)))
        self.enterContext(patch.object(exit_pauses, 'time', SimpleNamespace(time=lambda: self.wall)))
        self.screen = exit_screen.Screen(self.home)

    def test_concurrent_writers_private_state_and_clock_rollback(self):
        with ThreadPoolExecutor(2) as executor:
            def write(ip):
                exit_screen.Screen(self.home)._pause(ip)
            list(executor.map(write, (checks.EXIT, checks.OTHER)))
        raw = self.path.read_bytes()
        for marker in (checks.EXIT, checks.OTHER, 'proxy', 'compromised', 'flagged', 'lookup'):
            self.assertNotIn(marker.encode(), raw)
        if os.name == 'posix':
            self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.wall -= 100000
        self.tick += 3599
        state = self.screen.snapshot()
        for ip in (checks.EXIT, checks.OTHER):
            self.assertIn(ip, state)
        with patch.object(exit_pauses, '_read', side_effect=AssertionError):
            self.assertIs(self.screen.snapshot(), state)
        self.tick += 1
        self.assertFalse(self.screen.snapshot())
        self.assertFalse(exit_screen.Screen(self.home).snapshot())

    def test_copied_corrupt_and_missing_files_cannot_revoke_a_cached_pause(self):
        self.screen._pause(checks.EXIT)
        raw = self.path.read_bytes()
        other = self.home / 'other'
        target = other / '.exit-pauses' / 'active'
        other.mkdir()
        target.parent.mkdir(mode=0o700)
        target.write_bytes(raw)
        target.chmod(0o600)
        self.assertFalse(exit_screen.Screen(other).snapshot())
        # Neither independently checked copy is usable here.
        for path in (self.path, self.path.with_name('backup')):
            path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        self.assertFalse(exit_screen.Screen(self.home).snapshot())
        with self.assertRaises(ValueError):
            self.screen._pause(checks.OTHER)
        self.assertIn(checks.EXIT, self.screen.snapshot())
        self.path.unlink()
        self.path.with_name('backup').unlink()
        self.assertIn(checks.EXIT, self.screen.snapshot())
        self.tick += 3600
        self.assertFalse(self.screen.snapshot())

    @unittest.skipUnless(os.name == 'posix', 'POSIX links and permissions')
    def test_unsafe_links_rejected_and_failed_replace_keeps_prior_state(self):
        self.screen._pause(checks.EXIT)
        original = self.path.read_bytes()
        with patch.object(exit_pauses.os, 'replace', side_effect=OSError), self.assertRaises(OSError):
            self.screen._pause(checks.OTHER)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertIn(checks.EXIT, exit_screen.Screen(self.home).snapshot())
        outside = self.home / 'outside'
        self.path.rename(outside)
        self.path.with_name('backup').unlink()
        for link in (self.path.symlink_to, self.path.hardlink_to):
            link(outside)
            with self.assertRaises(ValueError):
                self.screen._pause(checks.OTHER)
            self.assertFalse(exit_screen.Screen(self.home).snapshot())
            self.path.unlink()
        self.assertEqual(outside.read_bytes(), original)
