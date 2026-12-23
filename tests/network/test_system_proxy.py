"""Model-only proxy switch tests. All settings and gateway observations are synthetic."""

import contextlib
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp
from tests.support.offline_guard import offline_network


PORT = 8899
HEALTHY = sp.Gateway('fixture-gateway', '127.0.0.1', PORT, 2, True, False)
PREVIOUS = {
    sp.MacOS: {'HTTPEnable': 1, 'HTTPProxy': 'office.invalid', 'HTTPPort': 8080, 'HTTPSEnable': 0},
    sp.Windows: {'ProxyEnable': 0, 'ProxyServer': 'https=office.invalid:443;http=office.invalid:8080'},
}


class FakeOperations:
    def __init__(self, adapter):
        self.state = sp.Snapshot('fixture-scope', PREVIOUS[adapter].copy(), False, False, False, False)
        self.exceptions = ['local.invalid']
        self.writes = []
        self.before_write = None
        self.after_write = None

    def read(self):
        return self.state

    def compare_exchange(self, expected, replacement):
        if self.before_write:
            self.before_write()
        if self.state != expected:
            return False
        self.state = replace(self.state, fields=replacement)
        self.writes.append(replacement)
        if self.after_write:
            self.after_write()
        return True


class Stop:
    def __init__(self, on_wait=lambda: None):
        self.on_wait = on_wait

    def is_set(self):
        return False

    def wait(self, seconds):
        self.on_wait()
        return True


def crash(directory, name):
    """Exit a disposable Python child at the commit boundary of a fake write."""
    adapter = sp.Windows if name == 'windows' else sp.MacOS
    backend = FakeOperations(adapter)

    def committed():
        (Path(directory) / 'fake-state').write_text(json.dumps(backend.state.fields), encoding='ascii')
        os._exit(47)

    backend.after_write = committed
    switch = sp.Switch(directory, adapter, backend)
    switch.run(PORT, probe=lambda port: HEALTHY, stop=Stop(), confirmed=True)


class SystemProxyTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.backend = FakeOperations(sp.Windows)
        self.switch = sp.Switch(self.directory, sp.Windows, self.backend)

    def start(self, *, stop=None, probe=lambda port: HEALTHY, confirmed=True, **options):
        self.switch.run(PORT, probe=probe, stop=stop or Stop(), confirmed=confirmed, **options)

    def test_only_preview_is_exposed_and_does_not_read_settings_or_start_a_process(self):
        with patch.object(sp, 'Switch') as switch, patch.object(subprocess, 'Popen') as process:
            for adapter in (sp.MacOS, sp.Windows):
                args = ['--platform', adapter.name, '--port', str(PORT)]
                stdout = io.StringIO()
                with contextlib.redirect_stdout(stdout):
                    self.assertEqual(sp.main(['--dry-run', *args]), 0)
                label, target = stdout.getvalue().splitlines()
                self.assertIn('Preview only', label)
                self.assertEqual(json.loads(target), adapter.target(PORT))
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    sp.main(args)
            switch.assert_not_called()
            process.assert_not_called()

    def test_both_models_keep_exclusions_and_exact_original_fields_including_absence(self):
        for adapter in (sp.MacOS, sp.Windows):
            for fields in (PREVIOUS[adapter], {}):
                backend = FakeOperations(adapter)
                backend.state = replace(backend.state, fields=fields.copy())
                switch = sp.Switch(self.directory, adapter, backend)

                def during():
                    self.assertEqual(backend.state.fields, adapter.target(PORT))
                    self.assertTrue(switch.journal.is_file())
                    self.assertNotIn(b'fixture-scope', switch.journal.read_bytes())
                    backend.exceptions.append('new.invalid')

                switch.run(PORT, confirmed=True, stop=Stop(during), probe=lambda port: HEALTHY)
                self.assertEqual(backend.writes, [adapter.target(PORT), fields])
                self.assertEqual(backend.exceptions, ['local.invalid', 'new.invalid'])
                self.assertFalse(switch.journal.exists())

    def test_explicit_consent_private_pool_and_loopback_required(self):
        for consent in (False, 1, 'yes'):
            with self.assertRaisesRegex(sp.ProxyError, 'switch_requires_consent'):
                self.start(confirmed=consent)
        for override in ({'host': '0.0.0.0'}, {'port': PORT + 1}, {'available': 0}, {'available': True},
                         {'requires_password': True}, {'personal': False}, {'instance': ''}):
            with self.assertRaises(sp.ProxyError):
                self.start(probe=lambda port: replace(HEALTHY, **override))
        self.assertFalse(self.backend.writes)
        self.assertFalse(self.switch.journal.exists())
        self.start(probe=lambda port: replace(HEALTHY, personal=False), allow_public=True)
        self.assertEqual(len(self.backend.writes), 2)

    def test_policy_pac_auto_discovery_password_and_unsupported_settings_are_never_written(self):
        original = self.backend.state
        for override in ({'managed': True}, {'pac': True}, {'auto_detect': True}, {'authenticated': True},
                         {'fields': {'ProxyServer': 'name:private@office.invalid:8080'}},
                         {'fields': {'ProxyServer': 'socks=office.invalid:1080'}},
                         {'fields': {'ProxyEnable': True}}, {'fields': {'ProxyOverride': 'exclude.invalid'}}):
            self.backend.state = replace(original, **override)
            # A configuration script has a code of its own: the owner can turn it off.
            code = 'pac_in_use' if 'pac' in override else 'unsupported_settings'
            with self.assertRaisesRegex(sp.ProxyError, f'^{code}$'):
                self.start()
        self.assertFalse(self.backend.writes)
        self.assertFalse(self.switch.journal.exists())

    def test_gateway_empties_or_changes_and_session_restores_even_before_next_wait(self):
        for override in ({'available': 0}, {'host': '0.0.0.0'}, {'instance': 'replacement'}):
            probes = iter((HEALTHY, HEALTHY, replace(HEALTHY, **override)))
            with self.assertRaises(sp.ProxyError):
                self.start(probe=lambda port: next(probes))
            self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])
            self.assertFalse(self.switch.journal.exists())
        self.assertEqual(len(self.backend.writes), 6)

    def test_preflight_race_and_failed_durable_save_never_overwrite_another_change(self):
        def change():
            self.backend.state = replace(self.backend.state, fields={'ProxyEnable': 0})

        with patch.object(sp, '_durable_file', side_effect=OSError):
            with self.assertRaisesRegex(sp.ProxyError, 'journal_write_failed'):
                self.start()
        self.assertFalse(self.backend.writes)
        self.switch.recover(confirmed=True)
        self.backend.before_write = change
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.start()
        self.assertEqual(self.backend.state.fields, {'ProxyEnable': 0})
        self.assertFalse(self.backend.writes)
        self.assertFalse(self.switch.journal.exists())

    def test_foreign_edits_and_moved_scope_block_automatic_and_manual_restore(self):
        def change():
            self.backend.state = replace(self.backend.state, fields={'ProxyEnable': 0})

        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.start(stop=Stop(change))
        with self.assertRaisesRegex(sp.ProxyError, 'recovery_pending'):
            self.start()
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.switch.recover(confirmed=True)
        self.backend.state = replace(self.backend.state, fields=sp.Windows.target(PORT), scope='other')
        with self.assertRaisesRegex(sp.ProxyError, 'scope_changed'):
            self.switch.recover(confirmed=True)
        self.assertEqual(len(self.backend.writes), 1)
        self.assertTrue(self.switch.journal.is_file())

    def test_interrupted_child_leaves_recoverable_journal_for_both_synthetic_backends(self):
        for adapter in (sp.Windows, sp.MacOS):
            result = subprocess.run([sys.executable, '-c',
                                     'from tests.network.test_system_proxy import crash; import sys; crash(*sys.argv[1:])',
                                     str(self.directory), adapter.name], timeout=20)
            self.assertEqual(result.returncode, 47)
            backend = FakeOperations(adapter)
            backend.state = replace(backend.state, fields=json.loads((self.directory / 'fake-state').read_text()))
            self.assertEqual(backend.state.fields, adapter.target(PORT))
            switch = sp.Switch(self.directory, adapter, backend)
            with self.assertRaisesRegex(sp.ProxyError, 'recovery_requires_consent'):
                switch.recover()
            self.assertFalse(backend.writes)
            switch.recover(confirmed=True)
            self.assertEqual(backend.writes, [PREVIOUS[adapter]])
            self.assertFalse(switch.journal.exists())

    def test_corrupt_record_and_unverified_restoration_block_further_writes(self):
        def undo_restore():
            if len(self.backend.writes) == 2:
                self.backend.state = replace(self.backend.state, fields=sp.Windows.target(PORT))

        self.backend.after_write = undo_restore
        with self.assertRaisesRegex(sp.ProxyError, 'restore_unverified'):
            self.start()
        raw = self.switch.journal.read_bytes()
        self.switch.journal.write_bytes(raw.replace(b'office', b'edited'))
        with self.assertRaisesRegex(sp.ProxyError, 'invalid_recovery_journal'):
            self.switch.recover(confirmed=True)
        self.assertEqual(len(self.backend.writes), 2)
        self.assertTrue(self.switch.journal.is_file())

    def test_lost_reply_and_ctrl_c_after_commit_restore_before_propagating(self):
        for error, expected in ((OSError('private-fixture'), sp.ProxyError), (KeyboardInterrupt(), KeyboardInterrupt)):
            def lost_reply():
                self.backend.after_write = None
                raise error

            self.backend.after_write = lost_reply
            with self.assertRaises(expected) as raised:
                self.start()
            self.assertNotIn('private-fixture', str(raised.exception))
            self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])
            self.assertFalse(self.switch.journal.exists())

    def test_active_session_excludes_second_recovery_and_stops_on_next_empty_check(self):
        class NextPoll(Stop):
            def wait(self, seconds):
                self.on_wait()
                return False

        def competing_recovery():
            other = sp.Switch(self.directory, sp.Windows, self.backend)
            with self.assertRaises(RuntimeError):
                other.recover(confirmed=True)
            self.assertEqual(self.backend.writes, [sp.Windows.target(PORT)])

        probes = iter((HEALTHY, HEALTHY, HEALTHY, replace(HEALTHY, available=0)))
        with self.assertRaisesRegex(sp.ProxyError, 'gateway_unavailable'):
            self.start(probe=lambda port: next(probes), stop=NextPoll(competing_recovery))
        self.assertEqual(self.backend.state.fields, PREVIOUS[sp.Windows])
        self.assertFalse(self.switch.journal.exists())
