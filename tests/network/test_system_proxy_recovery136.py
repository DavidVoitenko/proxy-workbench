"""Fault injection only. The session owns a temporary journal and in-memory fields."""
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import Mock

from proxy_workbench.network import system_proxy as sp
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import FakeOperations, HEALTHY, PORT, PREVIOUS, Stop


class RecoveryBoundary(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.backend = FakeOperations(sp.Windows)
        self.switch = sp.Switch(self.home, sp.Windows, self.backend)

    def start(self, *, probe=lambda port: HEALTHY, stop=None, on_active=None):
        self.switch.run(PORT, confirmed=True, probe=probe, stop=stop or Stop(), on_active=on_active)

    def test_notification_under_lock_once_after_verification_before_wait(self):
        probe = Mock(return_value=HEALTHY)
        readings = []
        self.backend.read = lambda: readings.append(self.backend.state) or self.backend.state
        stop = Mock()
        stop.is_set.return_value = False
        stop.wait.side_effect = [False, True]

        def active():
            self.assertEqual(probe.call_count, 3)
            self.assertEqual(readings[-1].fields, sp.Windows.target(PORT))
            stop.wait.assert_not_called()
            self.assertTrue(self.switch.journal.is_file())
            with self.assertRaises(RuntimeError):
                sp.Switch(self.home, sp.Windows, self.backend).recover(confirmed=True)

        notify = Mock(side_effect=active)
        self.start(probe=probe, stop=stop, on_active=notify)
        notify.assert_called_once_with()
        self.assertEqual(stop.wait.call_count, 2)
        self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])
        self.assertFalse(self.switch.journal.exists())

    def test_activation_notification_error_restores_and_suppresses_private_text(self):
        stop = Mock()
        stop.is_set.return_value = False
        notify = Mock(side_effect=OSError('private-fixture'))
        with self.assertRaisesRegex(sp.ProxyError, '^activation_callback_failed$'):
            self.start(stop=stop, on_active=notify)
        notify.assert_called_once_with()
        stop.wait.assert_not_called()
        self.assertEqual(self.backend.writes, [sp.Windows.target(PORT), PREVIOUS[sp.Windows]])
        self.assertFalse(self.switch.journal.exists())

    def test_lost_restore_ack_requires_exact_readback_and_unblocks_next_session(self):
        for adapter in (sp.MacOS, sp.Windows):
            with self.subTest(adapter=adapter.name):
                backend = FakeOperations(adapter)
                switch = sp.Switch(self.home, adapter, backend)

                def lose_ack():
                    if len(backend.writes) == 2:
                        raise TimeoutError('private-fixture')

                backend.after_write = lose_ack
                switch.run(PORT, confirmed=True, stop=Stop(), probe=lambda _: HEALTHY)
                self.assertEqual(backend.writes, [adapter.target(PORT), PREVIOUS[adapter]])
                self.assertFalse(switch.journal.exists())
                sp.Switch(self.home, adapter, backend).run(PORT, confirmed=True, stop=Stop(), probe=lambda _: HEALTHY)
                self.assertEqual(len(backend.writes), 4)

    def test_unconfirmed_write_never_announces_activation_even_if_committed(self):
        def lose_ack():
            self.backend.after_write = None
            raise OSError('private-fixture')

        self.backend.after_write = lose_ack
        notify = Mock()
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            self.start(on_active=notify)
        notify.assert_not_called()
        self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])
        self.assertFalse(self.switch.journal.exists())

    def test_lost_restore_ack_with_concurrent_edit_keeps_recovery_pending(self):
        def race():
            if len(self.backend.writes) == 2:
                self.backend.state = replace(self.backend.state, fields={'ProxyEnable': 0})
                raise TimeoutError('private-fixture')

        self.backend.after_write = race
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            self.start()
        self.assertTrue(self.switch.journal.exists())
        restart = sp.Switch(self.home, sp.Windows, self.backend)
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            restart.recover(confirmed=True)
        self.assertEqual(self.backend.state.fields, {'ProxyEnable': 0})
        self.assertEqual(len(self.backend.writes), 2)
        self.assertTrue(self.switch.journal.exists())

    def test_restore_cas_cannot_overwrite_concurrent_owner_and_recovers_on_restart(self):
        def other_owner():
            if self.backend.writes:
                self.backend.state = replace(self.backend.state, fields={'ProxyEnable': 0})

        self.backend.before_write = other_owner
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.start()
        self.assertEqual(self.backend.writes, [sp.Windows.target(PORT)])
        self.assertTrue(self.switch.journal.exists())
        self.backend.state = replace(self.backend.state, fields=sp.Windows.target(PORT))
        self.backend.before_write = None
        self.backend.after_write = Mock(side_effect=OSError('private-fixture'))
        sp.Switch(self.home, sp.Windows, self.backend).recover(confirmed=True)
        self.assertFalse(self.switch.journal.exists())
        self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])

    def test_probe_race_and_cancellation_suppress_activation(self):
        notify = Mock()
        stop = threading.Event()

        def cancel(_):
            if self.backend.writes:
                stop.set()
            return HEALTHY

        self.start(probe=cancel, stop=stop, on_active=notify)
        notify.assert_not_called()
        self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])

        def edit_during_probe(_):
            if len(self.backend.writes) == 3:
                self.backend.state = replace(self.backend.state, fields={'ProxyEnable': 0})
            return HEALTHY

        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.start(probe=edit_during_probe, on_active=notify)
        notify.assert_not_called()
        self.assertTrue(self.switch.journal.exists())
        self.assertEqual(self.backend.state.fields, {'ProxyEnable': 0})

    def test_damaged_journal_during_preflight_prevents_write(self):
        def damage(_):
            if self.switch.journal.exists():
                self.switch.journal.write_bytes(b'broken')
            return HEALTHY

        notify = Mock()
        with self.assertRaisesRegex(sp.ProxyError, 'invalid_recovery_journal'):
            self.start(probe=damage, on_active=notify)
        notify.assert_not_called()
        self.assertEqual(self.backend.writes, [])
        self.assertEqual(self.switch.journal.read_bytes(), b'broken')
