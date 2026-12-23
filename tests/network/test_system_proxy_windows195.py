"""Simulate delayed WinINet replies independently of the transacted registry."""
from contextlib import nullcontext
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.network import system_proxy_watch as watch, system_proxy_windows as win
from tests.network.test_system_proxy_windows136 import GATEWAY, PORT, TARGET, SyntheticDLLs, encode


class DelayedDLLs(SyntheticDLLs):
    stale = None
    remaining = 0
    after_commit = 0

    def commit(self, handle):
        prior = self.values
        result = super().commit(handle)
        if result and self.after_commit:
            self.stale, self.remaining = prior, self.after_commit
        return result

    def get_option(self, *args):
        if self.remaining:
            self.remaining -= 1
            with patch.object(self, 'values', self.stale):
                return super().get_option(*args)
        return super().get_option(*args)


class WindowsReadback(unittest.TestCase):
    def setUp(self):
        self.dll = DelayedDLLs()
        self.dll.values.update(ProxyEnable=encode(1), ProxyServer=encode('office.invalid:8080'))
        self.before = dict(self.dll.values)
        self.enterContext(patch.object(win, '_Native', return_value=self.dll))
        self.delays = []
        self.enterContext(patch.object(win, 'time', SimpleNamespace(sleep=self.delay)))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'system-proxy'
        self.enterContext(patch.object(watch, 'watch', return_value=nullcontext()))
        self.enterContext(patch.object(runtime, 'os', SimpleNamespace(name='nt')))
        self.manager = runtime.Manager(None, folder, sp.Windows, win.Operations())
        self.addCleanup(self.manager.close)
        self.switch = self.manager.switch

    def delay(self, seconds):
        self.assertFalse(self.dll.handles)
        self.assertIsNone(self.dll.pending)
        self.delays.append(seconds)

    def wait_for(self, manager, state):
        deadline = time.monotonic() + 3
        while manager.status()['state'] != state:
            if time.monotonic() >= deadline:
                self.fail(manager.status())
            time.sleep(0.01)

    def launch(self, probe):
        choice = SimpleNamespace(port=PORT, personal=True, probe=probe)
        with patch.object(runtime, 'select', return_value=choice):
            review = self.manager.action(dict(action='prepare', allow_public=False))
            self.manager.action(dict(action='start', allow_public=False, confirm=True, review=review['review']))

    def test_precommit_mismatch_aborts_without_retrying_exchange(self):
        operations = self.switch.operations
        expected = operations.read()
        self.dll.stale, self.dll.remaining = {}, 1
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            operations.compare_exchange(expected, TARGET)
        self.assertEqual(self.dll.values, self.before)
        self.assertFalse(self.dll.events)
        self.assertFalse(self.delays)

    def test_listener_loss_while_wininet_still_reports_previous_server(self):
        def probe(port):
            if self.dll.events:
                self.dll.stale, self.dll.remaining = self.before, 1
                return None
            return GATEWAY

        self.launch(probe)
        self.wait_for(self.manager, 'error')
        self.assertEqual(self.manager.status()['code'], 'gateway_unavailable')
        self.assertEqual(self.dll.values, self.before)
        self.assertEqual(self.dll.events, ['commit', 39, 37] * 2)
        self.assertFalse(self.switch.journal.exists())

    def test_stop_waits_for_matching_readback_without_rewriting(self):
        self.launch(lambda port: GATEWAY)
        self.wait_for(self.manager, 'active')
        self.dll.after_commit = 2
        self.manager.action({'action': 'stop'})
        self.wait_for(self.manager, 'off')
        self.assertEqual(len(self.delays), 2)
        self.assertEqual(self.dll.values, self.before)
        self.assertEqual(self.dll.events, ['commit', 39, 37] * 2)
        self.assertFalse(self.switch.journal.exists())

    def interrupted(self):
        snapshot = self.switch.operations.read()
        record = self.switch._record(snapshot, PORT, watch='a' * 64)
        with self.switch._guard():
            self.switch._save(record)
            self.assertTrue(self.switch.operations.compare_exchange(snapshot, TARGET))
        self.dll.events.clear()
        return record

    def test_watcher_checks_delayed_restore_once_after_interruption(self):
        record = self.interrupted()
        self.dll.after_commit = 2
        self.assertEqual(watch._recover(self.switch, record), 0)
        self.assertEqual(self.dll.values, self.before)
        self.assertEqual(self.dll.events, ['commit', 39, 37])
        self.assertFalse(self.switch.journal.exists())

    def test_permanent_mismatch_keeps_journal_for_confirmed_restart(self):
        self.interrupted()
        self.dll.after_commit = 100
        restart = sp.Switch(self.switch.directory, sp.Windows, win.Operations())
        with self.assertRaisesRegex(sp.ProxyError, '^read_failed$'):
            restart.recover(confirmed=True)
        self.assertTrue(restart.journal.exists())
        self.assertEqual(self.dll.values, self.before)
        self.assertLessEqual(sum(self.delays), 1)
        self.dll.remaining = 0
        manager = runtime.Manager(None, self.switch.directory, sp.Windows, win.Operations(), enabled=False)
        self.addCleanup(manager.close)
        self.assertEqual(manager.status()['state'], 'recovery')
        manager.action({'action': 'recover', 'confirm': True})
        self.wait_for(manager, 'off')
        self.assertFalse(restart.journal.exists())
        self.assertEqual(self.dll.events, ['commit', 39, 37])

    def test_changed_registry_during_delay_preserves_foreign_edit_and_journal(self):
        self.interrupted()
        pending = self.switch.journal.read_bytes()
        self.dll.stale, self.dll.remaining = {}, 1

        def edit(seconds):
            self.delay(seconds)
            self.dll.values['ProxyServer'] = encode('replacement.invalid:80')

        with patch.object(win.time, 'sleep', edit), self.assertRaisesRegex(sp.ProxyError, '^read_failed$'):
            self.switch.recover(confirmed=True)
        self.assertEqual(len(self.delays), 1)
        self.assertEqual(self.dll.values['ProxyServer'], encode('replacement.invalid:80'))
        with self.assertRaisesRegex(sp.ProxyError, '^settings_changed$'):
            self.switch.recover(confirmed=True)
        self.assertEqual(self.switch.journal.read_bytes(), pending)
        self.assertFalse(self.dll.events)

    def test_failed_second_write_preserves_route_until_confirmed_recovery(self):
        self.dll.values['ProxyEnable'] = encode(0)
        before = dict(self.dll.values)
        self.interrupted()
        route = dict(self.dll.values)
        self.dll.fail_second = True
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            self.switch.recover(confirmed=True)
        self.assertEqual(self.dll.values, route)
        self.assertFalse(self.dll.events)
        self.assertTrue(self.switch.journal.exists())
        self.dll.fail_second = False
        self.dll.after_commit = 2
        self.switch.recover(confirmed=True)
        self.assertEqual(self.dll.values, before)
        self.assertEqual(self.dll.events, ['commit', 39, 37])
        self.assertFalse(self.switch.journal.exists())
