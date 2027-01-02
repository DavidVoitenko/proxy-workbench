"""Drive the private watch pipe between two disposable Python processes."""
from dataclasses import asdict, replace
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.network import system_proxy as sp, system_proxy_watch as watch
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import HEALTHY, PORT, PREVIOUS, Stop


_popen = subprocess.Popen


class FileOperations:
    """Only the fake fields cross the process boundary. The session lock serializes access."""

    def __init__(self, root, role, *, drop_write=False, orphan=False):
        self.state = root / 'state'
        self.events = root / 'events'
        self.role = role
        self.drop_write, self.orphan = drop_write, orphan

    def log(self, event):
        with self.events.open('a', encoding='ascii') as stream:
            print(self.role, event, file=stream)

    def current(self):
        return sp.Snapshot(**json.loads(self.state.read_text(encoding='ascii')))

    def save(self, snapshot):
        self.state.write_text(json.dumps(asdict(snapshot)), encoding='ascii')

    def read(self):
        self.log('read')
        return self.current()

    def compare_exchange(self, expected, replacement):
        self.log('exchange')
        if self.current() != expected:
            return False
        if self.orphan:
            # The change is a command of its own, like `gdbus` on GNOME. It goes on without the program that is killed now.
            _popen([sys.executable, '-c', 'import sys, time; time.sleep(.8); open(sys.argv[1], "w").write(sys.argv[2])',
                              str(self.state), json.dumps(asdict(replace(expected, fields=replacement)))])
            os._exit(47)
        if not self.drop_write:
            self.save(replace(expected, fields=replacement))
        return True


def _command(role, root, adapter, case):
    return [sys.executable, '-c', 'from tests.network.test_system_proxy_watch150 import _fixture; _fixture()',
            role, str(root), adapter.name, case]


def _fixture():
    # These guards run in disposable children only, before runtime imports.
    for name in ('proxy_workbench.network.system_proxy_macos', 'proxy_workbench.network.system_proxy_windows',
                 'proxy_workbench.network.system_proxy_gnome', 'proxy_workbench.network.system_proxy_gateway'):
        sys.modules[name] = None

    def no_network(event, args):
        if event.startswith('socket.'):
            raise AssertionError(event)

    sys.addaudithook(no_network)
    role, folder, name, case = sys.argv[1:]
    root = Path(folder)
    adapter = {'macos': sp.MacOS, 'windows': sp.Windows}[name]
    ops = FileOperations(root, role, drop_write=role == 'watch' and case == 'unverified',
                         orphan=role == 'parent' and case == 'orphan')
    directory = root / 'journal'
    if role == 'watch':
        from proxy_workbench.network import system_proxy_runtime as runtime
        from proxy_workbench.__main__ import main
        runtime.default_dir = lambda: directory
        runtime.native = lambda: (adapter, ops)
        # Exercise the same pipe on Linux CI, including containers running as root.
        if sys.platform not in ('darwin', 'win32'):
            watch.sys = SimpleNamespace(platform='darwin')
        if os.name == 'posix' and os.geteuid() == 0:
            os.geteuid = lambda: 1000
        result = main(['--system-proxy-watch'])
        (root / f'exit-{result}').touch()
        raise SystemExit(result)

    switch = sp.Switch(directory, adapter, ops)
    popen, arm, children = subprocess.Popen, watch._arm, []

    def spawn(command, **options):
        # Keep _spawn's real pipe descriptors, buffering and process flags.
        # Replace the entry point before launch so a failed import cannot
        # ever fall back to a real platform adapter.
        if command != [sys.executable, '-m', 'proxy_workbench.system_proxy_watch']:
            raise AssertionError('unexpected watch command')
        children.append(popen(_command('watch', root, adapter, case), **options))
        return children[-1]

    def handshake(child, record, proof):
        if case == 'proof':
            proof = bytes([proof[0] ^ 1]) + proof[1:]
        if case == 'digest':
            record = dict(record, port=PORT + 1)
        arm(child, record, proof)

    def active():
        (root / 'active').write_bytes(ops.state.read_bytes())
        if case == 'stop':
            return
        if case == 'replaced':
            children[0].kill()              # Somebody ends it while the session goes on.
            return
        if case == 'journal':
            # Replace the session while preserving scope, port and original fields.
            record = dict(switch._load(), watch='0' * 64)
            switch.journal.write_bytes(sp._encode(record))
        if case == 'settings':
            ops.save(replace(ops.current(), fields=adapter.target(PORT + 1)))
        if case == 'scope':
            ops.save(replace(ops.current(), scope='other'))
        (root / 'at-exit').write_bytes(switch.journal.read_bytes())
        os._exit(47)  # No context-manager cleanup, disarm byte or normal restore.

    def probe(_):
        """Once a second. The session ends like a crash as soon as another process stands by."""
        if case == 'replaced' and len(children) > 1 and watch.standing_by(directory):
            (root / 'at-exit').write_bytes(switch.journal.read_bytes())
            os._exit(47)
        return HEALTHY

    stop = SimpleNamespace(is_set=lambda: False, wait=lambda seconds: time.sleep(.05)) if case == 'replaced' else Stop()
    with patch.object(subprocess, 'Popen', spawn), patch.object(watch, '_arm', handshake):
        try:
            switch.run(PORT, probe=probe, stop=stop, confirmed=True,
                       watch=watch.watch, on_active=active)
        except sp.ProxyError as exc:
            if str(exc) != 'watch_failed':
                raise
            raise SystemExit(48)


class WatchProcess(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)

    def session(self, adapter, case, parent_code, watch_code):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ops = FileOperations(root, 'test')
        before = sp.Snapshot('fixture', PREVIOUS[adapter], False, False, False, False)
        ops.save(before)
        result = subprocess.run(_command('parent', root, adapter, case), timeout=20,
                                cwd=watch.paths.PACKAGE.parent, capture_output=True,
                                env=dict(os.environ, HOME=str(root), USERPROFILE=str(root)))
        self.assertEqual(result.returncode, parent_code, result.stderr)
        self.assertEqual(result.stdout, b'')
        deadline = time.monotonic() + 10
        while not any(root.glob('exit-*')) and time.monotonic() < deadline:
            time.sleep(0.02)
        self.assertTrue((root / f'exit-{watch_code}').exists(), case)
        active = root / 'active'
        if parent_code == 48 or case == 'orphan':
            self.assertFalse(active.exists())
        else:
            self.assertEqual(sp.Snapshot(**json.loads(active.read_bytes())),
                             replace(before, fields=adapter.target(PORT)))
        journal = sp.Switch(root / 'journal', adapter, ops).journal
        if parent_code == 47 and watch_code:
            self.assertEqual(journal.read_bytes(), (root / 'at-exit').read_bytes())
        else:
            self.assertFalse(journal.exists())
        return before, ops.current(), ops.events.read_text(encoding='ascii').splitlines()

    def test_crash_restores_exact_snapshot_and_verifies_it(self):
        for adapter in (sp.MacOS, sp.Windows):
            with self.subTest(adapter=adapter.name):
                before, after, events = self.session(adapter, 'crash', 47, 0)
                self.assertEqual(after, before)
                self.assertEqual(events, ['parent read', 'parent exchange', 'parent read',
                                          'watch read', 'watch exchange', 'watch read'])

    def test_stale_session_or_route_is_left_for_review(self):
        for case in ('journal', 'settings', 'scope'):
            with self.subTest(case=case):
                before, after, events = self.session(sp.Windows, case, 47, 1)
                self.assertEqual(after, replace(before, scope='other' if case == 'scope' else before.scope,
                                                fields=sp.Windows.target(PORT + int(case == 'settings'))))
                self.assertEqual(events, ['parent read', 'parent exchange', 'parent read']
                                 + ([] if case == 'journal' else ['watch read']))

    def test_normal_stop_disarms_without_second_restore(self):
        before, after, events = self.session(sp.MacOS, 'stop', 0, 0)
        self.assertEqual(after, before)
        self.assertEqual(events, ['parent read', 'parent exchange', 'parent read',
                                  'parent read', 'parent exchange', 'parent read'])

    def test_unverified_restore_keeps_journal_without_repeating_write(self):
        before, after, events = self.session(sp.MacOS, 'unverified', 47, 1)
        self.assertEqual(after, replace(before, fields=sp.MacOS.target(PORT)))
        self.assertEqual(events, ['parent read', 'parent exchange', 'parent read',
                                  'watch read', 'watch exchange', 'watch read'])

    def test_wrong_proof_or_wrong_record_prevents_first_write(self):
        for case in ('proof', 'digest'):
            with self.subTest(case=case):
                before, after, events = self.session(sp.MacOS, case, 48, 1)
                self.assertEqual(after, before)
                self.assertEqual(events, ['parent read'])

    def test_another_one_takes_the_place_of_a_process_that_was_ended(self):
        """Giving the settings back for that would send the browser past a connection that works."""
        for adapter in (sp.MacOS, sp.Windows):
            with self.subTest(adapter=adapter.name):
                before, after, events = self.session(adapter, 'replaced', 47, 0)
                self.assertEqual(after, before)
                # The session itself has written once. Only the new process gives the settings back.
                self.assertEqual([event for event in events if 'exchange' in event], ['parent exchange', 'watch exchange'])

    def test_a_command_that_outlives_the_killed_program_is_put_back_too(self):
        """Every browser of a GNOME desktop stayed on a dead port for good when the program died while it connected."""
        for adapter in (sp.MacOS, sp.Windows):
            with self.subTest(adapter=adapter.name):
                before, after, events = self.session(adapter, 'orphan', 47, 0)
                self.assertEqual(after, before)
                self.assertEqual([event for event in events if 'exchange' in event], ['parent exchange', 'watch exchange'])

    def test_a_program_that_has_written_nothing_leaves_nothing_behind(self):
        """It was killed before the change. The record waits for a late command and is closed then."""
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ops = FileOperations(root, 'test')
        ops.save(sp.Snapshot('fixture', PREVIOUS[sp.MacOS], False, False, False, False))
        switch = sp.Switch(root / 'journal', sp.MacOS, ops)
        with switch._guard():
            record = switch._record(ops.current(), PORT)
            switch._save(record)
        begun, free = time.monotonic(), Mock()
        with patch.object(watch, 'OUTLIVES', .6):
            self.assertEqual(watch._recover(switch, record, free), 0)
        free.assert_called()                    # The next start of the program does not wait for a process like this one.
        self.assertGreater(time.monotonic() - begun, .5)
        self.assertFalse(switch.journal.exists())
        self.assertNotIn('test exchange', ops.events.read_text(encoding='ascii'))
        # The next start was quicker. Its own record is none of our business.
        with switch._guard():
            switch._save(dict(record, port=PORT + 1))
        begun = time.monotonic()
        self.assertEqual(watch._recover(switch, record), 1)
        self.assertLess(time.monotonic() - begun, 3)

    def test_who_stands_by_is_known_from_outside(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertFalse(watch.standing_by(folder))             # There has never been one.
            with watch.exclusive_lock(Path(folder) / watch.WATCHES):
                self.assertTrue(watch.standing_by(folder))
            self.assertFalse(watch.standing_by(folder))             # It was killed, or the power was cut.

    def test_a_process_that_never_stays_ends_the_session(self):
        alive, dead = Mock(), Mock()
        alive.poll.return_value, dead.poll.return_value = None, -9
        answers = [alive, dead, OSError(), dead]
        with (patch.object(watch, '_spawn', side_effect=answers) as spawn, patch.object(watch, '_arm'),
              patch.object(watch.Standby, 'TRIES', 3), watch.watch({}, b'') as check):
            check()
            self.assertEqual(spawn.call_count, 1)
            alive.poll.return_value = -9
            with self.assertRaisesRegex(sp.ProxyError, '^watch_failed$'):
                for _ in range(200):
                    check()
                    time.sleep(.01)
            self.assertEqual(spawn.call_count, 4)
        self.assertTrue(alive.stdout.close.called and dead.stdout.close.called)

    def test_the_end_of_the_session_does_not_wait_for_a_process_that_is_still_starting(self):
        first, second, hold = Mock(), Mock(), threading.Event()
        first.poll.return_value = second.poll.return_value = None
        second.kill.side_effect = second.stdin.close.side_effect = hold.set

        def arm(child, *_):
            if child is second and (hold.wait(20) or True):
                raise sp.ProxyError('watch_failed')
        with patch.object(watch, '_spawn', side_effect=[first, second]), patch.object(watch, '_arm', arm):
            with watch.watch({}, b'') as check:
                first.poll.return_value = -9
                check()
                for _ in range(200):
                    if second.stdin.close.called or threading.active_count() > 1:
                        break
                    time.sleep(.01)
                begun = time.monotonic()
            self.assertLess(time.monotonic() - begun, 5)
        second.stdout.close.assert_called()

    def test_stuck_startup_is_reaped_without_entering_session(self):
        child = Mock()
        child.wait.side_effect = [subprocess.TimeoutExpired('fixture', 1), -1]
        with patch.object(watch, '_spawn', return_value=child), patch.object(watch, '_arm', side_effect=OSError):
            with self.assertRaisesRegex(sp.ProxyError, '^watch_failed$'), watch.watch({}, b''):
                self.fail('unexpected activation')
        child.kill.assert_called_once_with()
        self.assertEqual(child.wait.call_count, 2)
        child.stdin.close.assert_called_once_with()
        child.stdout.close.assert_called_once_with()


class SlowStart(unittest.TestCase):
    def test_a_watcher_that_begins_slowly_is_waited_for(self):
        """A packed program on a busy Windows needed more than eight seconds, and nobody got the system proxy there."""
        def child(answer, pause):
            return SimpleNamespace(stdin=SimpleNamespace(write=len), stdout=SimpleNamespace(
                read=lambda count: time.sleep(pause) or answer))
        self.assertGreaterEqual(watch.BEGINS, 45)
        with patch.object(watch, '_fingerprint', return_value=b'f' * 64):
            watch._arm(child(b'R', .3), {}, b'p' * 32)
            with patch.object(watch, 'BEGINS', .05), self.assertRaises(sp.ProxyError):
                watch._arm(child(b'R', .3), {}, b'p' * 32)
            begun = time.monotonic()
            with self.assertRaises(sp.ProxyError):
                watch._arm(child(b'', 0), {}, b'p' * 32)        # It has ended: no reason to wait.
            self.assertLess(time.monotonic() - begun, 10)
